"use strict";
// All money and original states come from the verified snapshot. Session edits
// affect follow-up language only, never the historical run or any amount.
const labels = { REVIEW:"审核中", APPROVED:"已验收，待付款", SENT:"声称已付", DECLINED:"未通过", UNCLEAR:"无法确定" };
const routes = { REVIEW:"待复核", WAIT:"待跟进", MATCH:"相符", CLOSED:"已关闭" };
const statuses = { CREDIT:"已入账", PENDING:"处理中", REVERSED:"已冲正", DEBIT:"支出" };
const order = ["J14","J04","J08","J06","J11","J12","J13","J16","J10","J01","J03","J07","J05","J02","J09","J15"];
// Authored for the demonstration, not model responses. No message is sent.
const guidance = {
  J14:["先问清这笔 100 美元属于哪一单","通知明确说已验收、尚未放款。银行虽有同额入账，也不能据此确认这单已付。","Your message says the funds have not been released. I see a USD 100 credit. Could you confirm whether it belongs to this job and share the payment reference?"],
  J04:["先核对币种，再核对转账凭证","约定支付的是 USDC，现有流水是 USD。金额数字一样，币种却不同。","我们约定的是 18 USDC，我目前只看到 18 USD 的流水。请确认转出币种和对应交易编号。"],
  J08:["先问清少了的 2 美元","约定 75 USD，现有入账 73 USD。还需确认是手续费、分期还是少付。","I can reconcile USD 73 of the agreed USD 75. Could you confirm whether the remaining USD 2 was a fee or will be paid separately?"],
  J06:["先核实汇款凭证","通知称已转出 60 USD，模拟流水没有这笔记录。可能存在到账延迟。","I haven’t located the USD 60 credit yet. Could you confirm the payment reference and the expected settlement date?"],
  J11:["先确认 BANK-07 对应哪一单","这条流水同时出现在演示页面和投放插图中。两单都暂缓确认。","请帮我核对 160 元这笔款的对应项目，是演示页面还是投放插图？如分别转账，请提供各自的流水号。"],
  J12:["先确认 BANK-07 对应哪一单","插图付款排在下周，同号凭据还关联了演示页面。两单都暂缓确认。","插图原计划下周结算，我看到另一单也关联了这笔 160 元的凭据。麻烦确认各自的付款编号。"],
  J13:["追问冲正后的补付安排","之前的付款已被银行冲正，不能沿用旧通知确认收款。","我看到 900 聪的付款已冲正。请问后续会重新付款吗？如已补付，请提供新的回执。"],
  J16:["等银行处理完再核查","转账仍在处理中。先核对银行状态，避免要求对方重复付款。","稍后重查 BANK-11 的最终状态。如果仍在处理中，再向付款方核实。"],
  J10:["先问清本次付款进度","“已付款”说的是上月截图。当前这笔没有明确的付款说明。","请问这次校对清单的 30 USDC 目前处于哪个结算阶段？若已转出，请提供本次交易编号。"],
  J01:["周五核对结算进度","已验收，付款方明确约定周五处理。先记录结算日，无需现在催款。","周五核查接口文档的 120 元是否到账。若还没有对应流水，再联系付款方。"],
  J03:["等待评审结果","奖励金额已知，作品仍在评审。先等验收结果，再谈结算。","跟进运行报告评审结果。确认通过后，再核对 1,000 聪的结算条件。"],
  J07:["核对申诉期限，先不催款","对方明确说验收未通过且不结算。保留通知和交付记录。","核对试稿验收标准和申诉期限。如有异议，先准备交付证明。"],
  J02:["同一笔 45 美元只算一次","BANK-01 两行完全相同，去重后只保留一笔。最新通知取代了此前的付款承诺。","核实 BANK-01 的收款账户与付款来源，只保留一笔 45 USD 的有效凭据。"],
  J05:["两笔入账合计 299 元","99 元加 200 元与约定相符。两条流水编号不同，分别保留。","将 BANK-03、BANK-04 与产品本地化的收款账户和付款人逐一核对。"],
  J09:["核对 2,000 聪的付款来源","通知和有效凭据金额相符。仍需收款人确认来源和归属。","核对 TEST-06 对应的付款来源和收款账户，确认与术语表续译任务一致。"],
  J15:["核对 7.50 USDC 的付款来源","转账币种与约定一致，提取到的凭据金额也相符。","核实 TEST-10 的付款来源、收款账户和最终到账状态。"]
};
function money(value, unit) {
  const places = unit === "sats" ? 0 : 2;
  return (value / (places ? 100 : 1)).toLocaleString("en-US", {minimumFractionDigits:places,maximumFractionDigits:places});
}
function csvAmount(value, unit) {
  return unit === "sats" ? String(value) : (value / 100).toFixed(2);
}
function followUp(row, edit) {
  if (!edit) return guidance[row.job][2];
  return edit.next;
}
function checkEdit(row, input) {
  const label = input.label, reason = String(input.reason || "").trim(), next = String(input.next || "").trim();
  if (!Object.hasOwn(labels, label)) throw new Error("请选择这条通知实际表达的状态。");
  if (!reason || reason.length > 240) throw new Error("请写下复核理由，最多 240 字。");
  if (!next || next.length > 500) throw new Error("请填写下一步跟进文字，最多 500 字。");
  return {label, reason, next, changed: label !== row.signal};
}
function exportRows(rows, edits, mode) {
  return rows.filter(r => mode === "all" || edits.has(r.job) ||
    (mode === "pending" && ["REVIEW","WAIT"].includes(r.state)));
}
function csvCell(value) {
  // Escape delimiter/newline breakout and neutralize formulas after hidden
  // whitespace, control characters or non-printing Unicode characters.
  let s = String(value ?? "").replace(/[\r\n\t\u0000-\u001f\u007f]/g," ");
  if (/^[\p{Z}\p{C}\s]*[=+\-@＝＋－＠]/u.test(s)) s = "'" + s;
  return '"' + s.replace(/"/g,'""') + '"';
}
function makeCSV(rows, data, edits) {
  const lines = [["虚构任务编号","任务","通知编号","通知原文","Spark 原判","预设分类","人工复核","复核理由","下一步跟进文字","原始分流","原始核对依据","币种","约定金额","同币有效凭据","原始相符金额（非实收）","流水号","核对明细行号"]];
  for (const r of rows) {
    const edit = edits.get(r.job);
    lines.push([r.job,r.title,r.message,r.text,labels[r.signal],labels[data.expected.labels[r.message]],
      edit ? labels[edit.label] : "",edit?.reason || "",followUp(r,edit),routes[r.state],r.reason,r.unit,
      ...[r.due,r.evidence,r.matched].map(n=>csvAmount(n,r.unit)),r.refs.join(" / "),data.sheet[r.job].row]);
  }
  return "\ufeff" + lines.map(line => line.map(csvCell).join(",")).join("\r\n") + "\r\n";
}
