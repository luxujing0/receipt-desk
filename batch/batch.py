"""Offline Receipt Desk CSV adapter for fictional single-payee batches."""
import argparse
import csv
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
ENGINE = runpy.run_path(str(ROOT / "skill/reconcile.py"))
HEADERS = {
    "orders": ("job", "title", "unit", "due"),
    "messages": ("id", "job", "at", "text"),
    "statement": ("ref", "job", "unit", "amount", "status"),
    "labels": ("id", "label"),
}


def safe(value):
    text = str(value)
    for char in text:
        if char.isspace() or unicodedata.category(char) in ("Cc", "Cf"):
            continue
        if char in "=+-@＝＋－＠":
            return "'" + text
        break
    return text


def write(path, columns, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
        writer.writerow(columns)
        for row in rows:
            writer.writerow(safe(row[key]) for key in columns)


def example(dest):
    def fixture(name):
        return json.loads((ROOT / "fixtures" / (name + ".json")).read_text(encoding="utf-8"))
    rows = fixture("inbox")
    rows["statement"] = fixture("statement")
    rows["labels"] = [{"id": key, "label": value} for key, value in fixture("expected")["labels"].items()]
    dest.mkdir()
    for name, columns in HEADERS.items():
        write(dest / (name + ".csv"), columns, rows[name])


def read(folder, name):
    path = folder / (name + ".csv")
    result = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if tuple(next(reader, [])) != HEADERS[name]:
            raise ValueError(f"{path.name}: expected header {','.join(HEADERS[name])}")
        for fields in reader:
            where = f"{path.name}, line {reader.line_num}"
            if len(result) >= 10000 or len(fields) != len(HEADERS[name]):
                raise ValueError(where + ": too many rows or wrong field count")
            row = dict(zip(HEADERS[name], fields))
            for key, value in row.items():
                if not value.strip() or "\x00" in value:
                    raise ValueError(f"{where}: empty or invalid {key}")
                if key in ("due", "amount"):
                    if not re.fullmatch("[1-9][0-9]{0,12}", value) or int(value) > 10**12:
                        raise ValueError(f"{where}: expected positive minor units for {key}")
                    row[key] = int(value)
            result.append(row)
    return result


def inputs(folder, manual):
    inbox = {key: read(folder, key) for key in ("orders", "messages")}
    statement = read(folder, "statement")
    texts = ENGINE["index"](inbox["messages"], "id")
    labels = {key: "UNCLEAR" for key in texts}
    if manual:
        labels = {key: row["label"] for key, row in ENGINE["index"](read(folder, "labels"), "id").items()}
        if texts.keys() != labels.keys() or not set(labels.values()).issubset(ENGINE["LABELS"]):
            raise ValueError("labels.csv: assign one valid label to each message ID")
    signals = [dict(id=key, label=value, quote=texts[key]["text"]) for key, value in labels.items()]
    report = ENGINE["compare"](inbox, statement, signals)
    return inbox, statement, report


def stage(folder, inbox, statement):
    measure = runpy.run_path(str(ROOT / "validation/measure.py"))
    measure["freeze"](pins={})
    host = runpy.run_path(str(ROOT / "validation/candidate.py"))["classifier_host"]
    (folder / "skill").mkdir()
    (folder / "fixtures").mkdir()
    for name in measure["HOST"]:
        source = ROOT / name
        (folder / name).write_bytes(host(source) if name == "run.mjs" else source.read_bytes())
    for name, value in (("inbox", inbox), ("statement", statement), ("expected", {})):
        (folder / "fixtures" / (name + ".json")).write_text(
            json.dumps(value, ensure_ascii=False), encoding="utf-8")


def money(amount, unit):
    return str(amount) if unit == "sats" else f"{amount // 100}.{amount % 100:02d}"


def followup_page(dest, columns, rows):
    """Embed only the CSV fields. The browser renders untrusted cells as text."""
    template = Path(__file__).with_name("followup.template.html").read_text(encoding="utf-8")
    payload = {"columns": columns, "rows": [{key: row[key] for key in columns} for row in rows]}
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    with (dest / "followup.html").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(template.replace("__DATA__", data))


def export(dest, inbox, report, source):
    times = {m["id"]: m["at"] for m in inbox["messages"]}
    rows = []
    for item in report["rows"]:
        row = dict(item, source=source, at=times[item["message"]], refs=" | ".join(item["refs"]), notes="")
        for key in ("due", "evidence", "matched"):
            row[key] = money(item[key], item["unit"])
        rows.append(row)
    columns = ("state", "job", "title", "unit", "due", "evidence", "matched", "reason", "action",
               "notes", "message", "at", "text", "signal", "refs", "source")
    write(dest / "followup.csv", columns, rows)
    write(dest / "totals.csv", ("unit", "matched", "source"),
          (dict(unit=unit, matched=money(value, unit), source=source)
           for unit, value in report["totals"].items()))
    followup_page(dest, columns, rows)
    print(f"{len(rows)} jobs, {report['message_count']} messages, "
          f"{report['duplicates']} duplicate statement rows ignored ({source})")


def run(folder, dest, *, node=None, lab=None):
    inbox, statement, report = inputs(folder, manual=lab is None)
    if lab is None:
        dest.mkdir()
        export(dest, inbox, report, "manual")
        return
    node, lab = node.resolve(strict=True), lab.resolve(strict=True)
    if not node.is_file() or not lab.is_dir():
        raise ValueError("Select a trusted Node executable and local Spark lab directory")
    dest.mkdir()
    out = dest.absolute() / "inference"
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        stage(Path(tmp), inbox, statement)
        subprocess.run([str(node), "run.mjs", str(lab), str(out)], cwd=tmp, check=True)
    signals = json.loads((out / "signals.json").read_text(encoding="utf-8"))
    report = ENGINE["compare"](inbox, statement, signals)
    if report != json.loads((out / "queue.json").read_text(encoding="utf-8")):
        raise ValueError("Local inference queue failed cross-check")
    export(dest, inbox, report, "spark-v2")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("example").add_argument("output", type=Path)
    for mode in ("manual", "spark"):
        command = modes.add_parser(mode)
        command.add_argument("input", type=Path)
        command.add_argument("output", type=Path)
        if mode == "spark":
            command.add_argument("--node", required=True, type=Path)
            command.add_argument("--lab", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "example":
            example(args.output)
        elif args.mode == "manual":
            run(args.input, args.output)
        else:
            run(args.input, args.output, node=args.node, lab=args.lab)
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Batch stopped. Review input or environment: {exc}\n")


if __name__ == "__main__":
    main()
