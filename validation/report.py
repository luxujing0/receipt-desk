"""Build a self-contained report from independently checked files. No requests."""
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "holdout"))
from paired import paired
from score import score
from verify import check, read


def panel(folder, results):
    truth, bank = read(folder / "expected.json"), read(folder / "statement.json")
    inbox = read(folder / "inbox.json")
    orders = {o["job"]: o for o in inbox["orders"]}
    versions, entries = [], []
    for version, summary in results.items():
        path = folder / version
        run, queue = read(path / "run.json"), read(path / "queue.json")
        data = (path / "receipt-desk.xlsx").read_bytes()
        versions.append({
            "passed": summary["passed"], "checks": summary["checks"], "groups": summary["groups"],
            "controls": summary["controls"], "baselineRoutes": summary["baseline_routes"],
            "metrics": summary["metrics"], "duplicates": queue["duplicates"],
            "config": {k: run[k] for k in ("started", "model", "weights", "revision", "sha256",
                       "harness", "runtime", "requestConfig", "instruction", "system", "host")},
            "book": base64.b64encode(data).decode("ascii"), "bookSha": hashlib.sha256(data).hexdigest(),
        })
        signals = {s["id"]: s for s in read(path / "signals.json")}
        entries.append({r["job"]: dict(label=signals[r["message"]]["label"], raw=signals[r["message"]]["raw"],
                        ms=signals[r["message"]]["ms"], route=r["state"], matched=r["matched"],
                        reason=r["reason"], action=r["action"], grounded=r["grounded"]) for r in queue["rows"]})
    rows = []
    for m in inbox["messages"]:
        job, mid = m["job"], m["id"]
        order = orders[job]
        versions_for_order = [e[job] for e in entries]
        rows.append({**order, "message": mid, "text": m["text"], "runs": versions_for_order,
                     "bank": [e for e in bank if e["job"] == job],
                     "truth": {"label": truth["labels"][mid], "route": truth["routes"][job],
                               "matched": truth["matched_minor"].get(job, 0)}})
    return {"versions": versions, "rows": rows, "totals": truth["totals"],
            "duplicates": truth["duplicates"], "size": len(rows), "matches": len(truth["matched_minor"]),
            "rules": (folder / "PROTOCOL.md").read_text(encoding="utf8")}


def dataset():
    blind = panel(ROOT / "holdout", paired())
    dev = panel(HERE, {k: score(HERE / k, candidate=k == "revised") for k in ("results", "revised")})
    # The explanatory copy concerns these historical runs, never silently reuse it for a new run.
    check([v["controls"]["full"]["missing"] for v in blind["versions"]] ==
          [["H01", "H19", "H31", "H34", "H59"], ["H01", "H19", "H31", "H59"]], "Check 60-order commentary")
    check(dev["versions"][1]["controls"]["full"]["missing"] == ["V27", "V39"], "Check 48-order commentary")
    check(dev["versions"][0]["metrics"]["unsupported_quotes"] == ["N31"], "Check quotation failure")
    for part in [blind, dev]:
        for v in part["versions"]:
            check(not v["passed"] and not v["controls"]["full"]["extra"], "Check success criteria")
            check(v["metrics"]["workbook_checked"], "Missing workbook verification")
    return {"sets": [blind, dev], "trials": [
        {"name": t["name"], "group": t["group"]["all"], "instruction": t["instruction"]}
        for t in read(HERE / "selection.json")
    ]}


def build():
    data = json.dumps(dataset(), ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    fields = {"DATA": data, "CSS": (HERE / "report.css").read_text(encoding="utf8"),
              "JS": (HERE / "report.js").read_text(encoding="utf8")}
    page = re.sub(r"__([A-Z]+)__", lambda m: fields[m[1]], (HERE / "report.template.html").read_text(encoding="utf8"))
    (HERE / "report.html").write_text(page, encoding="utf8", newline="\n")
    print("report.html", len(page.encode("utf8")), "bytes")


if __name__ == "__main__":
    build()
