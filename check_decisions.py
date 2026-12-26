"""Post-submission comparison on the same synthetic fixtures. No new inference."""
import runpy
from pathlib import Path

from verify import check, read, verify

ROOT = Path(__file__).resolve().parent
logic = runpy.run_path(str(ROOT / "skill/reconcile.py"))


def evaluate(folder):
    report = verify(folder)
    check(report["workbook_checked"] and report["exact_totals"], "Workbook mismatch")
    inbox, bank, predictions = [read(folder / name) for name in ("inbox.json", "statement.json", "signals.json")]
    truth = read(ROOT / "fixtures/expected.json")
    expected = set(truth["matched_minor"])
    orders = {r["job"]: r for r in inbox["orders"]}
    receipts, _ = logic["statement_rows"](orders, bank)
    amounts = {j for j, row in receipts.items() if not row["issues"] and row["amount"] == orders[j]["due"]}
    # Force a positive label for every message. This is a diagnostic control,
    # not Spark output. Leave the full-text veto and all receipt checks on.
    forced = [{"id": m["id"], "label": "SENT", "quote": m["text"]} for m in inbox["messages"]]
    def routes(signals):
        return {row["job"]: row["state"] for row in logic["compare"](inbox, bank, signals)["rows"]}
    ablated, observed = routes(forced), routes(predictions)
    groups = {
        "notice_only": set(report["seen_as_sent"]),
        "statement_only": amounts,
        "forced_SENT_with_text_veto": {j for j, v in ablated.items() if v == "MATCH"},
        "recorded_Spark_with_checks": {j for j, v in observed.items() if v == "MATCH"},
    }
    for mode, got in groups.items():
        print(mode, "candidates", len(got), "extra", sorted(got - expected), "missing", sorted(expected - got))
    differences = {j: (ablated[j], observed[j]) for j in orders if ablated[j] != observed[j]}
    print("route changes (forced, recorded)", differences)
    print("model label errors", report["label_errors"])
    check(observed == truth["routes"], "Recorded routes changed")
    check(groups["notice_only"] == expected | {"J04", "J06", "J08", "J11", "J16"}, "Unexpected notices")
    check(amounts == expected | {"J14"}, "Unexpected receipts")
    check(groups["forced_SENT_with_text_veto"] == expected, "Control changed")
    check(differences == {"J01": ("REVIEW", "WAIT"), "J03": ("REVIEW", "WAIT"),
                          "J07": ("REVIEW", "CLOSED")}, "Routing comparison changed")
    return [p["raw"] for p in predictions], read(folder / "queue.json")


if __name__ == "__main__":
    first = evaluate(ROOT / "results")
    second = evaluate(ROOT / "repeat")
    check(first == second, "Runs have different raw outputs or queues")
    print("Same synthetic sample, two saved runs. No live payments or new model run.")
