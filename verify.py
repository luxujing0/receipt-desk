"""Offline verifier. Only the standard library is needed to inspect a saved run."""
import hashlib
import json
import math
import runpy
import statistics
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(test, message):
    if not test:
        raise ValueError(message)


def read_sheet(archive, number):
    tree = ET.fromstring(archive.read(f"xl/worksheets/sheet{number}.xml"))
    check(tree.find(".//{*}f") is None and tree.find(".//{*}hyperlink") is None, "Unexpected formula or link")
    cells = {}
    for cell in tree.findall(".//{*}c"):
        if cell.get("t") == "inlineStr":
            value = "".join(t.text or "" for t in cell.findall(".//{*}t"))
        else:
            value = cell.findtext("{*}v")
        cells[cell.get("r")] = value
    return cells


def minor(text, currency):
    scale = 1 if currency == "sats" else 100
    n = Decimal(text) * scale
    check(n.is_finite() and 0 <= n < 10**15, "Invalid worksheet amount")
    whole = round(n)
    # openpyxl writes numeric values with %.16g. Only accept an exact integer
    # or that specific serialization of the very same cent (95.99 is one case).
    check(n == whole or (scale == 100 and text == format(whole / scale, ".16g")),
          "Fractional minor amount")
    return whole


def audit_book(path, report):
    with ZipFile(path) as file:
        check(file.testzip() is None, "Damaged workbook")
        check(not any("externalLinks/" in name or name.endswith(".bin") for name in file.namelist()), "External content")
        xml = ET.fromstring(file.read("xl/workbook.xml"))
        check([s.get("name") for s in xml.findall(".//{*}sheet")] == ["回款概览", "核对明细", "通知证据"], "Sheets")
        overview, detail, quotes = [read_sheet(file, n) for n in range(1, 4)]
    check("A"+str(5+len(report["rows"])) not in detail, "Unexpected extra row")
    for n, row in enumerate(report["rows"], 5):
        check(detail[f"A{n}"] == quotes[f"A{n}"] == row["job"], "Job mismatch")
        check(detail[f"L{n}"] == row["state"] and quotes[f"G{n}"] == row["signal"], "State mismatch")
        check(quotes[f"E{n}"] == row["text"] and quotes[f"D{n}"] == (row["quote"] or "—"), "Evidence text")
        check(detail[f"C{n}"] == row["unit"], "Currency mismatch")
        for col, field in (("D", "due"), ("E", "evidence"), ("F", "matched")):
            check(minor(detail[f"{col}{n}"], row["unit"]) == row[field], "Worksheet amount mismatch")
    summary = {overview[f"A{n}"]: minor(overview[f"E{n}"], overview[f"A{n}"]) for n in range(8, 12)}
    check(summary == report["totals"], "Worksheet total mismatch")


def verify(folder, *, fixtures=None, classifier=None):
    held_out = fixtures is not None
    fixtures = fixtures or HERE / "fixtures"
    run = read(folder / "run.json")
    receipt = run["receipt"]
    check(run["mode"] in ("local-inference", "replay"), "Unknown run mode")
    if run["mode"] == "local-inference":
        check(run["model"] == "XHToken/Spark-X2.6-1.7B-GGUF" and run["bytes"] == 1768720512
              and run["sha256"] == "7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7",
              "Unexpected model metadata")
        host = classifier if classifier is not None else (HERE / "run.mjs").read_bytes()
        check(hashlib.sha256(host).hexdigest() == run["hostSha256"], "Host code changed")
        check(run.get("evidenceSource") == ("host-full-message" if classifier is not None else None),
              "Wrong evidence source")
    check(run["grants"] == [{"tool": "read", "files": [name]} for name in
                            ("inbox.json", "statement.json", "signals.json")] +
          [{"tool": "write", "files": ["receipt-desk.xlsx", "queue.json"]}], "Unexpected file access list")
    check(receipt["mutations"] == 0 and receipt["operation"] == "compare", "Unexpected operation")
    check(run["refused"]["error"] == "INVALID_ARGUMENTS" and run["refused"]["path"] == ["book"], "Negative control")
    check(run["gates"] == {"deliverableProblem": None, "spreadsheetArithmeticProblem": None}, "Delivery check")
    for base, hashes, names in [
        (fixtures, run["fixtureHashes"], {"inbox.json", "statement.json", "expected.json"}),
        (folder, receipt["inputs"], {"inbox.json", "statement.json", "signals.json"}),
        (folder, receipt["outputs"], {"queue.json", "receipt-desk.xlsx"}),
        (HERE / "skill", receipt["executor"], {"operations.json", "reconcile.py", "workbook.py"}),
    ]:
        # Only the local files named here are read, even if run.json contains extra keys.
        for name in names:
            data = (base / name).read_bytes()
            if held_out and name == "expected.json":
                # The 48-case host receives only a JSON string containing the answer-key digest.
                data = json.dumps(hashlib.sha256(data).hexdigest()).encode()
            check(hashlib.sha256(data).hexdigest() == hashes[name], "Digest mismatch in " + name)
    for name in ("inbox.json", "statement.json"):
        check(receipt["inputs"][name] == run["fixtureHashes"][name], "Fixture changed")
    expected = read(fixtures / "expected.json")
    inbox = read(folder / "inbox.json")
    statement = read(folder / "statement.json")
    report = read(folder / "queue.json")
    signals = read(folder / "signals.json")
    compare = runpy.run_path(str(HERE / "skill/reconcile.py"))["compare"]
    check(report == compare(inbox, statement, signals), "Saved queue differs from original inputs")
    messages = {m["id"]: m for m in inbox["messages"]}
    check(len(signals) == len(messages) and {s["id"] for s in signals} == messages.keys(), "Message coverage")
    rows = report["rows"]
    check(len(rows) == len(expected["routes"]) and {r["job"] for r in rows} == expected["routes"].keys(), "Job coverage")
    check(report["duplicates"] == expected["duplicates"], "Duplicate count")
    check(report["message_count"] == len(messages) and report["source_count"] == len(statement), "Source counts")
    format_errors = []
    for s in signals:
        if run["mode"] == "local-inference":
            try:
                parsed = json.loads(s["raw"])
            except json.JSONDecodeError:
                parsed = {}
            if classifier is not None and isinstance(parsed, dict) and set(parsed) == {"label"}:
                parsed["quote"] = messages[s["id"]]["text"]
            elif classifier is not None:
                parsed = {}
            if not isinstance(parsed, dict) or parsed.get("label") not in ("REVIEW","APPROVED","DECLINED","SENT","UNCLEAR") or not isinstance(parsed.get("quote"), str):
                format_errors.append(s["id"])
                parsed = {"label":"UNCLEAR", "quote":""}
            check((parsed["label"], parsed["quote"]) == (s["label"], s["quote"]), "Output differs from raw text")
    for r in rows:
        # Independent check on the original statement: never use model text as money.
        job = r["job"]
        check(r["text"] == messages[r["message"]]["text"] and job == messages[r["message"]]["job"], "Missing source")
        if r["state"] != "MATCH":
            check(r["matched"] == 0, "Unexpected matched amount")
            continue
        parts = [p for p in statement if p["job"] == job]
        refs = {p["ref"] for p in parts}
        check(parts and refs == set(r["refs"]) and r["signal"] == "SENT" and r["grounded"], "Missing support")
        check(all(p["unit"] == r["unit"] and p["status"] == "CREDIT" for p in parts), "Unsafe receipt")
        for ref in refs:
            group = [p for p in statement if p["ref"] == ref]
            check(all(p == group[0] for p in group), "Contradictory receipt")
        unique = {p["ref"]: p["amount"] for p in parts}
        check(sum(unique.values()) == r["matched"] == r["due"], "Invalid amount")
    sums = {u:sum(r["matched"] for r in rows if r["unit"] == u) for u in expected["totals"]}
    check(report["totals"] == sums, "Mixed or inconsistent totals")
    audit_book(folder / "receipt-desk.xlsx", report)
    labels = [s["id"] for s in signals if s["id"] in format_errors or s["label"] != expected["labels"][s["id"]]]
    quotes = [s["id"] for s in signals if not s["quote"].strip() or s["quote"] not in messages[s["id"]]["text"]]
    routes = [r["job"] for r in rows if r["state"] != expected["routes"][r["job"]]]
    matches = {r["job"]:r["matched"] for r in rows if r["state"] == "MATCH"}
    extras = [j for j in matches if matches[j] != expected["matched_minor"].get(j)]
    if not held_out:
        check(not extras, "Unexpectedly matched jobs: " + str(extras))
    raw_labels = {s["id"]:s["label"] for s in signals}
    claims = [r["job"] for r in rows if raw_labels[r["message"]] == "SENT"]
    result = {
        "mode":run["mode"], "messages":len(signals), "jobs":len(rows), "label_errors":labels,
        "format_errors":format_errors, "unsupported_quotes":quotes, "route_errors":routes, "unsafe_matches":extras,
        "seen_as_sent":claims, "protected":[j for j in claims if j not in matches],
        "states":dict(Counter(r["state"] for r in rows)), "matched_minor":matches,
        "totals":sums, "exact_totals":sums == expected["totals"], "workbook_checked":True
    }
    if run["mode"] == "local-inference":
        times = sorted(s["ms"] for s in signals)
        result.update(median_ms=statistics.median(times), p95_ms=times[math.ceil(len(times)*.95)-1],
                      request_ms=sum(times), output_tokens=sum(s["completion"] for s in signals))
    return result


if __name__ == "__main__":
    result = verify(Path(sys.argv[1]) if len(sys.argv)>1 else HERE / "results")
    print(json.dumps(result, ensure_ascii=False, indent=2))
