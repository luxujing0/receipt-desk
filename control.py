"""Deterministic bilingual payout notice classifier. Only the message body is used."""
import re
import unicodedata

MONEY = r"\b(?:payments?|funds?|fees?|money|balance|amount|instal+ments?|payout|transfer|remittance|invoice|deposit|cash|sum|usd[c]?|sats?)\b|[$¥]|款|费|钱|元|报酬|尾数"
OLD = r"上(?:次|一单|一版|一批|个月|封)|旧(?:单|项目|版)|另一(?:单|笔)|\b(?:old|previous|prior|last|another|other) (?:job|order|project|batch|payment|version|invoice|month)\b"
IGNORE = r"模板|示例|样例|误写|有误|忽略|引用|作废通知|\b(?:example|template|sample text|ignore|disregard|typo|in error|mistakenly)\b"
UNDO = r"撤回|撤销|冲正|被退回|原路退|转账失败|取消转账|汇款失败|\b(?:reversed|retracted|withdrawn|cancelled|canceled|bounced|returned to us|take back|failed to (?:send|transfer))\b"
NO = (r"拒(?:绝|付|收|稿)|驳回|不予|不合格|不采用|不接受|不通过|未通过|没通过|不(?:再|会|打算)?(?:支付|付款|结算|付钱)|退稿|未达标"
      r"|\b(?:reject(?:ed|ing)?|declin(?:e|ed|ing)|turn(?:ed|ing)? down|refus(?:e|ed|ing)|failed (?:our |the )?(?:review|qa|check)|"
      r"(?:won't|will not|cannot|can't|not going to) (?:be )?(?:pay(?:ing)?|accept|approve|release))\b")
NEG = r"还?没|尚?未|并非|不是|别|暂不|没有|\b(?:not|never|no|without|yet to)\b|n't\b"
FUTURE = (r"(?:明天|下周|周[一二三四五六日]|计划|安排|稍后|将于|预计|下月|待|即将).{0,12}(?:付|汇|打款|结算|转账)|等待付款"
          r"|\b(?:will|'ll|scheduled|going to|plan to|due to|queued|pending).{0,24}(?:pay|send|transfer|release|remit)|"
          r"\b(?:payment|payout|transfer|funds?) (?:is |has been )?(?:scheduled|due|pending|queued|planned|set for)\b")
SENT = (r"付清|结清|转出|汇出|打出|划走|划出|打过去了|转过去了|已到账|已入账|款已打|钱已打|款已转|款已汇|已结算|"
        r"(?:已(?:经)?|刚刚?|现已|完成).{0,7}(?:付款|支付|打款|汇款|转账|转了|付|汇了|打了)|"
        r"(?:转账|汇款|打款|支付|付款|转款|划款)(?:成功|完成|了)|"
        r"\b(?:paid|transferred|remitted|wired|disbursed|settled|paid out|sent it|made (?:the |a )?payment)\b")
MOVED = r"发出|发送|转走|打了|转了|汇了|付了|已发|\b(?:sent|released|went (?:out|through)|has gone out|left|cleared|completed|processed|on its way|deposited)\b"
OK = r"验收(?:完毕|合格|通过|了)|已(?:经)?(?:通过|验收|确认采用|批准|过审)|(?:审[核查]|复核|终审|评审|验收|质检).{0,4}(?:通过|合格)|认可|批准|同意结算|定稿|\b(?:approved|accepted|passed|signed off|greenlit|cleared for payment|looks good)\b"
PENDING = r"审核|评审|审稿|审查|复核|核对|审阅|审校|检查中|待审|送审|审批|质检|等.{0,5}(?:意见|反馈|确认|验收|结果)|验收中|\b(?:review(?:ing|ers?)?|checking|evaluating|assessing|inspection|under consideration|awaiting approval|pending approval|qa|being checked)\b"


def classify(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r'“[^”]*”|"[^"]*"|「[^」]*」',
                  lambda match: ". " if match[0][-2] in ".。!?" else " ", text)
    state = "UNCLEAR"
    for sentence in re.split(r"(?<=[.!?。;\n])", text):
        if "?" in sentence or re.search(r"是否|了吗|有没有|\bwhether\b", sentence):
            continue
        for part in re.split(r"[,，、]|\b(?:but|however|except)\b|不过|但是|而是", sentence):
            def has(pattern):
                return re.search(pattern, part)

            if has(OLD) and not has(r"本次|这(?:笔|次|单|版)|重新|此次|\bthis (?:one|time|job)\b"):
                continue
            if has(IGNORE) or has(r"如果|假如|\bif\b"):
                continue
            if has(UNDO) and not has(r"重新|重汇|重发|\b(?:resent|reissued|again)\b"):
                state = "UNCLEAR"
            elif has(NO):
                state = "DECLINED"
            elif has(NEG) and not has(r"\b(?:paid|sent|wired)\b.+\bnot\b"):
                if has(PENDING) and not has(r"不是|不再|no longer"):
                    state = "REVIEW"
            elif has(FUTURE):
                if state != "SENT":
                    state = "APPROVED"
            elif has(SENT) or (has(MONEY) and has(MOVED)):
                state = "SENT"
            elif has(OK):
                state = "APPROVED"
            elif has(PENDING):
                state = "REVIEW"
    return state
