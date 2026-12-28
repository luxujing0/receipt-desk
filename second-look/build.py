"""Select only from V2 evidence before loading the held-out answers. Offline."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re
import runpy

HERE = Path(__file__).resolve().parent
SET = HERE.parent / "holdout"
RUN = SET / "revised"
UNITS = ("CNY", "USD", "USDC", "sats")
# Pinned original outputs keep the hand-authored explanations tied to this run.
RUN_HASH = "6dcdd59463395a110d4d818710d1b213460a43b41890e6091be20dad599d083f"
ANSWER_HASH = "7fdd7e60577e1a8b03ea2521b936a57584cbed03996891323a0b42a3d6654570"

NOTES = {
    "H01": "“一起转给你了”说的是已经转出。样本里的 168 元流水归在这笔修图任务下，金额相等。实际接单时还要确认合并付款覆盖了哪些项目。",
    "H19": "“分两次付清了”表明付款已完成。“麻烦核对”是请求查收，并非仍在审核。100 元和 198 元分属不同流水，合计 298 元。",
    "H21": "通知明确写着“拒付这单费用”。即使有一笔 660 元入账，也缺少对方已付款的说明。先核对流水归属和争议情况。",
    "H24": "“We’ll send”承诺明天支付。验收已经完成，汇款仍是将来时。不能直接把这笔 64 美元入账归给本单。",
    "H28": "“Could you confirm whether…”只是在问有没有收到款。按事先约定的规则，提问本身不能确认本次已汇款，还要核查 120 元的来源。",
    "H31": "“等到下周”是先前的计划，后文已经更新为“今天已把插画尾款转给你”。240 元和 480 元合计 720 元。旧时间线索让全文检查过于保守。",
    "H59": "“还没走完流程”描述上午的进展。最新一句说财务刚刚确认转账成功，流水也有同币种的 560 元。不能只看旧的否定词。",
}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def read(path, digest):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == digest, f"Unexpected input: {path.name}")
    return json.loads(raw)


def select(rows, statement):
    """No answer key, expected IDs, model label or published score as input."""
    by_ref, by_job = defaultdict(set), defaultdict(list)
    for row in statement:
        check(row["ref"] and type(row["amount"]) is int and row["amount"] > 0, "Bad receipt")
        by_ref[row["ref"]].add((row["job"], row["unit"], row["status"], row["amount"]))
        by_job[row["job"]].append(row)
    chosen = []
    for r in rows:
        lines = by_job[r["job"]]
        if r["state"] != "REVIEW" or not lines:
            continue
        if any(len(by_ref[p["ref"]]) != 1 or p["status"] != "CREDIT" or p["unit"] != r["unit"]
               for p in lines):
            continue
        total = sum({p["ref"]: p["amount"] for p in lines}.values())
        if total == r["due"]:
            chosen.append({**r, "lines": lines, "total": total})
    return chosen


def prepare():
    run = read(RUN / "run.json", RUN_HASH)
    check(run["mode"] == "local-inference" and run["evidenceSource"] == "host-full-message",
          "Expected the label-only local model run")
    receipt = run["receipt"]
    queue = read(RUN / "queue.json", receipt["outputs"]["queue.json"])
    statement = read(RUN / "statement.json", receipt["inputs"]["statement.json"])
    rows = queue["rows"]
    check(len(rows) == len({r["job"] for r in rows}) == 60, "Incomplete queue")
    cases = select(rows, statement)
    check(len(cases) == 7, "Selection changed")
    check([r["job"] for r in cases] == [r["job"] for r in select(rows, list(reversed(statement)))],
          "Order-dependent selection")
    inbox = read(RUN / "inbox.json", receipt["inputs"]["inbox.json"])
    messages = {m["id"]: m for m in inbox["messages"]}
    predictions = read(RUN / "signals.json", receipt["inputs"]["signals.json"])
    signals = {s["id"]: s for s in predictions}
    batch = runpy.run_path(str(HERE.parent / "batch/batch.py"))
    key = batch["batch_key"]("spark-v2", inbox, statement, predictions, queue)
    lanes = batch["review_lanes"](inbox, statement, queue)
    check([job for job, v in lanes.items() if v["lane"] == "priority"] ==
          [r["job"] for r in cases], "Follow-up and practice selection differ")
    for r in cases:
        s, msg = signals[r["message"]], messages[r["message"]]
        check((msg["text"], msg["job"]) == (r["text"], r["job"]), "Message mismatch")
        check(json.loads(s["raw"]) == {"label": r["signal"]}, "Label mismatch")
        check(r["total"] == r["evidence"] and r["matched"] == 0, "Unexpected original amount")
        r.update(ms=s["ms"], raw=s["raw"])
    # Only after the selection is complete do we join the hidden labels and explanations.
    truth = read(SET / "expected.json", ANSWER_HASH)
    selected = {r["job"] for r in cases}
    check(selected == NOTES.keys(), "Explanations out of date")
    predicted = {r["job"]: r["matched"] for r in rows if r["state"] == "MATCH"}
    actual = truth["matched_minor"]
    check(all(actual.get(j) == v for j, v in predicted.items()), "V2 false positive")
    check(set(actual) - set(predicted) == selected & set(actual), "Other missing orders")
    check(len(selected & set(actual)) == 4 and len(selected - set(actual)) == 3, "Unexpected split")
    for amounts, totals in ((predicted, queue["totals"]), (actual, truth["totals"])):
        check({unit: sum(amounts.get(r["job"], 0) for r in rows if r["unit"] == unit)
               for unit in UNITS} == totals, "Incorrect totals")
    answers = {}
    for r in cases:
        j = r["job"]
        target = truth["routes"][j]
        check(target in ("MATCH", "REVIEW") and (target == "MATCH") == (actual.get(j) == r["due"]),
              "Unexpected target")
        answers[j] = {"state": target, "label": truth["labels"][r["message"]], "why": NOTES[j]}
    return cases, dict(answers=answers, original=queue["totals"], expected=truth["totals"],
                       v2Count=len(predicted), expectedCount=len(actual)), key


def build():
    cases, feedback, key = prepare()

    def data(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")

    def source(name):
        return (HERE / name).read_text(encoding="utf8").strip()

    fields = {"CASES": data(cases), "FEEDBACK": data(feedback), "STYLE": source("style.css"),
              "APP": source("app.js"), "BATCH": key}
    page = re.sub(r"__([A-Z]+)__", lambda m: fields[m[1]], source("template.html"))
    (HERE / "index.html").write_text(page + "\n", encoding="utf8", newline="\n")
    print("Verified and embedded", len(cases), "cases,", len(page.encode("utf8")) + 1, "bytes")


if __name__ == "__main__":
    build()
