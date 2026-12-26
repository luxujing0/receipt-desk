"""Rebuild the offline review desk from the two original, verified sample runs."""
import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

STUDIO = Path(__file__).resolve().parent
ROOT = STUDIO.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from check_decisions import evaluate
from verify import check, read, read_sheet, verify


def bundle():
    first, second = ROOT / "results", ROOT / "repeat"
    check(evaluate(first) == evaluate(second), "The two saved runs differ")
    data = {k: read(first / (k + ".json")) for k in ("run", "signals", "queue", "statement", "inbox")}
    data["metrics"] = verify(first)
    data["repeat"] = verify(second)
    data["repeatStartup"] = read(second / "run.json")["startupMs"]
    data["expected"] = read(ROOT / "fixtures/expected.json")
    check(all(d["mode"] == "local-inference" for d in [data["metrics"], data["repeat"]]), "Not an inference run")
    check([r["job"] for r in data["queue"]["rows"]] == [f"J{n:02}" for n in range(1, 17)], "Wrong sample set")
    check(data["metrics"]["label_errors"] == ["M16"], "Review case changed")
    workbook = first / "receipt-desk.xlsx"
    with ZipFile(workbook) as f:
        detail, notice = read_sheet(f, 2), read_sheet(f, 3)
        data["sheet"] = {}
        for n, row in enumerate(data["queue"]["rows"], 5):
            check(detail[f"H{n}"] == row["action"] and detail[f"I{n}"] == row["reason"], "Action mismatch")
            data["sheet"][row["job"]] = dict(row=n, detail={c: detail[f"{c}{n}"] for c in "ABCDEFGHIJKL"},
                                             notice={c: notice[f"{c}{n}"] for c in "ABCDEFG"})
    return data, base64.b64encode(workbook.read_bytes()).decode("ascii")


def build(validation=""):
    if validation and not re.fullmatch(r"(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9_-]+\.html", validation):
        raise ValueError("Use a relative link to a local HTML report")
    data, book = bundle()

    def source(name):
        return (STUDIO / name).read_text(encoding="utf8").strip()

    report = (
        '<div class="report-links"><a href="../second-look/index.html">试判 7 笔难单 →</a>'
        f'<a href="{html.escape(validation)}">查 60 单盲测报告 →</a></div>'
        if validation else ""
    )
    fields = {
        "STYLE": source("style.css"), "DECISIONS": source("decisions.js"), "APP": source("workbench.js"),
        "BOOK": book, "DATA": json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c"),
        "REPORT": report,
    }
    final = re.sub(r"__([A-Z]+)__", lambda m: fields[m[1]], source("template.html"))
    (STUDIO / "index.html").write_text(final + "\n", encoding="utf8", newline="\n")
    print(f"index.html · {len(final.encode('utf8')) + 1:,} bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--validation", default="../validation/report.html", help="Relative link to the local report")
    build(cli.parse_args().validation)
