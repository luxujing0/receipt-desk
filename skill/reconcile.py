"""Conservative review queues for synthetic, single-payee statement exports.

Amounts are minor units. The model can suggest a route, never an amount or a journal entry.
"""
from collections import defaultdict
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re


UNITS = ("CNY", "USD", "USDC", "sats")
LABELS = ("REVIEW", "APPROVED", "SENT", "DECLINED", "UNCLEAR")
# An authentic excerpt can still omit a negation. These cues can veto a match,
# never establish one. Ambiguous cases belong in the human queue.
CONFLICT = re.compile(
    r"[?？]|冲正|撤回|撤销|退回|退款|尚未|还没|未(?:曾|能|有)?(?:支付|付款|打款|汇出|转出|转账|到账)"
    r"|没有(?:支付|付款|打款|汇出|转出|转账|到账)|待(?:支付|付款|打款)|下周|明天"
    r"|\b(?:no|not|never|unpaid|pending|reversed|reversal|refunded|cancelled|canceled|will)\b|n['’]t\b",
    re.IGNORECASE,
)


def require(test, message):
    if not test:
        raise ValueError(message)


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Z0-9][A-Z0-9-]{0,35}", value)


def check_amount(row, field):
    require(row["unit"] in UNITS and type(row[field]) is int and 0 < row[field] <= 10**12,
            "Use a supported currency and a positive integer number of minor units")


def index(rows, key):
    require(isinstance(rows, list) and 0 < len(rows) <= 10000, "Empty or oversized input")
    result = {}
    for row in rows:
        value = row[key]
        require(identifier(value) and value not in result, f"Missing or repeated {key}")
        result[value] = row
    return result


def newest(orders, messages, signals):
    """Use the newest timestamp per job even if the inbox arrives in reverse order."""
    events = index(messages, "id")
    predictions = index(signals, "id")
    require(set(events) == set(predictions), "Every message needs exactly one prediction")
    by_job = defaultdict(dict)
    for mid, message in events.items():
        job, text = message["job"], message["text"]
        require(job in orders and isinstance(text, str) and 0 < len(text) <= 2000, "Invalid message")
        at = datetime.fromisoformat(message["at"])
        require(at.tzinfo and at not in by_job[job], "Ambiguous event time")
        pred = predictions[mid]
        label, quote = pred.get("label"), pred.get("quote")
        valid = label in LABELS and isinstance(quote, str) and bool(quote.strip()) and quote in text
        by_job[job][at] = {"signal": label if valid else "UNCLEAR", "quote": quote if valid else "",
                           "text": text, "message": mid, "grounded": valid}
    require(by_job.keys() == orders.keys(), "Missing notification")
    return {job: values[max(values)] for job, values in by_job.items()}


def statement_rows(orders, statement):
    """Consider all occurrences before matching. A shared key puts every affected job on hold."""
    require(isinstance(statement, list) and len(statement) <= 10000, "Invalid statement")
    by_ref = defaultdict(set)
    for line in statement:
        ref, job, status = line["ref"], line["job"], line["status"]
        require(identifier(ref) and job in orders, "Unassigned receipt or invalid ID")
        require(status in ("CREDIT", "PENDING", "REVERSED", "DEBIT"), "Unsupported bank status")
        check_amount(line, "amount")
        by_ref[ref].add((job, line["unit"], line["amount"], status))
    duplicates = len(statement) - sum(map(len, by_ref.values()))
    evidence = {job: {"refs": set(), "amount": 0, "issues": set()} for job in orders}
    for ref, unique in by_ref.items():
        for job, unit, amount, status in unique:
            entry = evidence[job]
            entry["refs"].add(ref)
            if len(unique) > 1:
                entry["issues"].add("同一流水号关联了互相冲突的记录")
            elif orders[job]["unit"] != unit:
                entry["issues"].add("币种不一致，流水为 " + unit)
            elif status != "CREDIT":
                entry["issues"].add({"PENDING": "银行仍在处理", "REVERSED": "转账已冲正",
                                     "DEBIT": "记录为支出"}[status])
            else:
                entry["amount"] += amount
    return evidence, duplicates


def decision(notice, evidence, due):
    signal = notice["signal"]
    if evidence["issues"]:
        return "REVIEW", "、".join(sorted(evidence["issues"])), "核查原始流水，暂不确认"
    if not notice["grounded"]:
        return "REVIEW", "模型输出缺失或引文不在原文中", "请人工查看完整通知"
    if evidence["amount"]:
        if evidence["amount"] != due:
            return "REVIEW", "到账凭据与约定金额不符", "核对分期、费用和差额"
        if signal != "SENT":
            return "REVIEW", "款项与通知状态不一致", "向付款方确认流水归属"
        if CONFLICT.search(notice["text"]):
            return "REVIEW", "付款判断与通知全文可能冲突", "核对否定、疑问、付款时间及冲正记录"
        return "MATCH", "同币种有效入账与约定金额相符", "核实收款账户和来源后再记账"
    routes = {
        "SENT": ("REVIEW", "通知称已付，未见对应入账", "索取交易凭证或检查到账延迟"),
        "APPROVED": ("WAIT", "已验收，尚无到账凭据", "按约定结算日跟进"),
        "REVIEW": ("WAIT", "仍在评审", "等验收结果"),
        "DECLINED": ("CLOSED", "通知称未通过，未见入账", "核对拒绝原因和申诉期限"),
        "UNCLEAR": ("REVIEW", "无法确认本次付款状态", "核对原文及对应任务编号"),
    }
    return routes[signal]


def compare(inbox, statement, signals):
    orders = index(inbox["orders"], "job")
    for row in orders.values():
        check_amount(row, "due")
        require(isinstance(row["title"], str) and 0 < len(row["title"]) <= 120, "Invalid title")
    current = newest(orders, inbox["messages"], signals)
    evidence, duplicates = statement_rows(orders, statement)
    rows, totals = [], dict.fromkeys(UNITS, 0)
    for job, order in orders.items():
        notice, entry = current[job], evidence[job]
        state, reason, action = decision(notice, entry, order["due"])
        matched = entry["amount"] if state == "MATCH" else 0
        totals[order["unit"]] += matched
        rows.append({**order, **notice, "state": state, "reason": reason, "action": action,
                     "refs": sorted(entry["refs"]), "evidence": entry["amount"], "matched": matched})
    return {"rows": rows, "totals": totals, "duplicates": duplicates,
            "message_count": len(inbox["messages"]), "source_count": len(statement)}


def deliver(inbox, statement, signals, book):
    require(book == "receipt-desk.xlsx", "Unexpected output")
    report = compare(inbox, statement, signals)
    spec = spec_from_file_location("receipt_workbook", Path(__file__).with_name("workbook.py"))
    workbook = module_from_spec(spec)
    spec.loader.exec_module(workbook)
    workbook.write_book(book, report)
    return report
