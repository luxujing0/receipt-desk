"use strict";
const byId = id => document.getElementById(id);
const input = JSON.parse(byId("evidence").textContent);
const esc = text => String(text).replace(/[&<>"']/g, ch => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[ch]);
const money = (amount, unit) => {
  const n = unit === "sats" ? 0 : 2;
  return (amount / (10 ** n)).toLocaleString("en-US", {minimumFractionDigits:n, maximumFractionDigits:n});
};
const pct = (n, d) => (100 * n / d).toFixed(2) + "%";
const table = (heads, rows) => `<div class="scroll"><table><thead><tr>${heads.map(t=>`<th scope="col">${t}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const tr = (cells, main = false, fields = []) => `<tr class="${main?"em":""}">${cells.map((s,i)=>`<td${fields[i]?` data-label="${esc(fields[i])}"`:""}>${s}</td>`).join("")}</tr>`;
const badge = (text, bad=false) => `<span class="pill${bad?" bad":""}">${esc(text)}</span>`;
const delta = (value,u) => value ? badge((value>0?"+":"−")+money(Math.abs(value),u),true) : "0";
const groupTitle = {all:"全部",zh:"中文",en:"英文",first:"前半",second:"后半"};
const tests = {coverage:"逐单覆盖",labels:"通知分类",routes:"核账分流",no_false_match:"错误判相符",duplicates:"完全重复行",
  amounts:"逐单匹配金额",totals:"四币合计",match_recall:"相符召回率"};
const names = {MATCH:"相符",REVIEW:"复核",CLOSED:"关闭",WAIT:"等待"};
const modes = ["原版","新版"];
const labels = {SENT:"通知称已付",APPROVED:"验收或承诺",REVIEW:"待审核",DECLINED:"拒收或拒付",UNCLEAR:"不明确"};
let selected = 0;
function overview(data) {
  const [v1, v2] = data.versions;
  const blind = data.size === 60, m = v2.controls.full, hits = data.matches - m.missing.length;
  const matches = data.rows.filter(r=>r.truth.route==="MATCH");
  byId("hero").innerHTML = `<div>
    ${badge("未达到全部预设标准",true)}
    <h1>${blind?"4 笔漏配，差在哪儿？":"一次失真的摘录，改变了分流"}</h1>
    <p>${blind?"应当相符的 17 笔中，新版找到了 13 笔，漏掉的 4 笔合计 1,746 元。两笔没读懂已经付款，两笔读对了，却被旧时间线误拦。":"原版在 N31 返回了通知里没有的文字。新版只让模型分类，原文由程序保留，分流正确数从 41 单提高到 46 单。仍有两笔漏配。这组参与选型，不能充当最终盲测。"}</p>
    <div class="links">${blind?'<a href="../second-look/index.html">亲手试判 7 笔 →</a>':''}<a href="#cases">查逐笔证据 ↓</a></div></div>
    <div class="matrix"><div><strong>${hits} / ${data.matches}</strong>　新版相符召回率 ${pct(hits,data.matches)}</div>
    <div class="tiles">${matches.map(r=>{
      const missed = m.missing.includes(r.job);
      return `<button class="${missed?"miss":""}" data-open="${r.job}" aria-label="查看 ${r.job}，新版${missed?"漏配":"相符"}">${r.job}</button>`;
    }).join("")}</div>
    <p class="small">每格是一笔应相符订单。虚线框表示漏配，点击可查。<br>原版找回 ${v1.controls.full.n} 笔，两版在本组均未误列相符。</p></div>`;
  byId("groups").innerHTML = `<h2>哪些判断进步了？</h2><p class="hint">表内是正确笔数。分类和核账是两个不同的步骤。</p>`+
    table(["分组","单数","分类 · 原 → 新","分流 · 原 → 新","误列 · 原 → 新"],Object.keys(groupTitle).map(k=>{
      const a=v1.groups[k], b=v2.groups[k];
      return tr([`${groupTitle[k]}<span class="compact">${a.n} 单</span>`,a.n,...["labels","routes","wrong_match"].map(f=>`${a[f]} → ${b[f]}`)],k==="all",["","","分类 · 原 → 新","分流 · 原 → 新","误列 · 原 → 新"]);
    }))+`<p class="note">原版要求标签与摘录。新版只生成标签，程序附上通知全文。账务判断使用同一份规则。</p>`;
  byId("totals").innerHTML = `<h2>分币核对</h2><p class="hint">差额为各版预测减参考值。各币种分别核算。</p>`+
    table(["单位","参考","原版","原版差","新版","新版差"],Object.entries(data.totals).map(([u,t])=>{
      const [a,b]=data.versions.map(v=>v.metrics.totals[u]);
      return tr([`${esc(u)}<span class="compact">参考 ${money(t,u)}</span>`,money(t,u),money(a,u),delta(a-t,u),money(b,u),delta(b-t,u)],false,["","","原版","原版差额","新版","新版差额"]);
    }))+`<p class="note">两版均识别 ${data.duplicates} 行完全重复的流水。相符标记只用于对照，不触发任何资金操作。</p>`;
  const targets={coverage:data.size,labels:blind?"≥ 54":"≥ 44",routes:blind?"≥ 54":"≥ 46",no_false_match:0,
      duplicates:data.duplicates,amounts:"全部相符",totals:"4 / 4",match_recall:"≥ 85%"};
  function metric(v,k) {
    const c=v.controls.full, g=v.groups.all, n=data.size;
    const incorrect=data.rows.filter(r=>r.runs[data.versions.indexOf(v)].matched!==r.truth.matched).length;
    return {coverage:v.metrics.messages,labels:g.labels+" / "+n,routes:g.routes+" / "+n,no_false_match:g.wrong_match,
      duplicates:v.duplicates,amounts:(n-incorrect)+" / "+n,totals:Object.keys(data.totals).filter(u=>data.totals[u]===v.metrics.totals[u]).length+" / 4",
      match_recall:pct(data.matches-c.missing.length,data.matches)}[k];
  }
  byId("tests").innerHTML=table(["项目","预设","原版","新版"],Object.keys(v2.checks).map(k=>
    tr([tests[k],targets[k],...data.versions.map(v=>badge((v.checks[k]?"✓ ":"× ")+metric(v,k),!v.checks[k]))])))+
    `<p>通过须同时满足全部条件。按未舍入值计算，表中百分比仅供显示。下方逐笔对照可筛出漏配、分流及分类偏差。</p>
    <details><summary>展开封存规程全文</summary><pre>${esc(data.rules)}</pre></details>`;
}
function evidence(row, expanded) {
  const {runs, truth, unit, job} = row, b = runs[1];
  const missed = truth.route==="MATCH" && b.route!=="MATCH";
  const labelError = b.label !== truth.label;
  const decision = missed ? (labelError?"通知漏判":"规则拦截") : b.route!==truth.route?"分流偏差":labelError?"分类偏差":"新版吻合";
  const cash = v => money(v,unit);
  const compare = [...runs,truth].map((item,i)=>tr([
    modes[i]||"参考",
    labels[item.label]+(item.label===truth.label?"":" ×"),
    names[item.route]+(item.route===truth.route?"":" ×"),
    cash(item.matched),delta(item.matched-truth.matched,unit)
  ],i===2));
  const traces = runs.map((v,i)=>`<div><div class="caption">${modes[i]} · ${v.ms} ms</div><pre>${esc(v.raw)}</pre>
    <p class="small">${v.grounded?(i?"程序保留通知全文":"摘录可在通知中找到"):"摘录不在通知中，已拦截"}</p></div>`).join("");
  return `<details class="case" id="case-${job}" ${expanded?"open":""}><summary>
    <span class="casehead"><span><strong>${job}</strong>${esc(row.title)}</span><span class="tools">${cash(row.due)} ${esc(unit)} ${badge(decision,decision!=="新版吻合")}</span></span></summary>
    <div class="casebody"><div class="caption">${row.message} · 通知原文</div><blockquote>${esc(row.text)}</blockquote>
    <div class="two"><div><h3>原始流水</h3>
      ${row.bank.length?row.bank.map(line=>`<div class="tape">${esc(line.ref)} · ${money(line.amount,line.unit)} ${esc(line.unit)} · ${esc(line.status)}</div>`).join(""):'<p class="small">没有对应流水</p>'}
      <p class="note">这里保留了原始行。相同编号且内容一致的流水只计一次，冲突或跨单编号需复核。</p>
    </div><div><h3>判定与相符金额 · ${esc(unit)}</h3>${table(["版本","通知","分流","计入","差额"],compare)}</div></div>
    <p class="callout">新版依据为“${esc(b.reason)}”。建议${esc(b.action)}。</p>
    ${/^H[0-9]{2}$/.test(job)?`<p class="note"><a href="../batch/example.html#${job}">在跟进表上打开 ${job}，写下下一步 →</a></p>`:""}
    <details><summary>两版模型原始输出与用时</summary><div class="two">${traces}</div><p class="small">原版分流理由为“${esc(runs[0].reason)}”。</p></details>
    </div></details>`;
}
function cases() {
  const mode=byId("filter").value, text=byId("search").value.toLowerCase().trim();
  const data=input.sets[selected];
  const results = data.rows.filter(row=>{
    const {truth, runs:[a,b]}=row;
    const hit={miss:truth.route==="MATCH"&&b.route!=="MATCH", route:truth.route!==b.route,
      label:truth.label!==b.label, old:truth.label!==a.label||truth.route!==a.route||!a.grounded,
      changed:a.label!==b.label||a.route!==b.route, all:true}[mode];
    return hit && (!text || [row.job,row.message,row.text,row.title,row.unit,...row.bank.map(line=>line.ref)].join(" ").toLowerCase().includes(text));
  });
  byId("count").textContent=`显示 ${results.length} / ${data.size} 单`;
  byId("rows").innerHTML=results.length?results.map((r,i)=>evidence(r,i===0)).join(""):'<p class="callout">当前条件下没有记录。可以清空搜索，或选择「查看全部」。</p>';
}
function showOne(job) {
  const which=input.sets.findIndex(s=>s.rows.some(r=>r.job===job));
  if(which<0) return;
  if(selected!==which) display(which);
  byId("filter").value="all";
  byId("search").value=job;
  cases();
  byId("cases").focus();
  byId("cases").scrollIntoView({block:"start"});
}
function controls(d) {
  const [a,b]=d.versions;
  const tests=[
    ["只采信新版“已付”",b.controls.notice],
    ["只看无冲突的足额流水",b.controls.bank],
    ["一律标已付，再跑规则",b.controls.forced],
    ["原版模型 + 规则",a.controls.full],
    ["新版模型 + 规则",b.controls.full]
  ];
  byId("controls").innerHTML=`<div class="eyebrow">CONTROL</div><h2>只有流水，够不够？</h2>
    <p>当同币种、无冲突的入账恰好等于应收，仍有 ${b.controls.bank.extra.length} 笔按预设规则需要复核。对照拒付、撤回和争议等通知，才能看出原因。</p>
    ${table(["判断方式","判相符","误列","漏配"],tests.map(([label,c],i)=>tr([label,c.n,c.extra.length,c.missing.length],i===4)))}
    <p class="note">前三行是对同一组输入重新计数的对照。第三行把每条通知强制标为已付，保留原文和核账规则，分流正确 ${b.baselineRoutes} / ${d.size}。这三行没有另跑模型。两次本地实测对照见后两行。</p>
    <details><summary>查每种对照误列或漏配的订单号</summary>
    ${tests.map(([label,c])=>`<h3>${label}</h3><p class="small">误列　${c.extra.join("、")||"无"}<br>漏配　${c.missing.join("、")||"无"}</p>`).join("")}</details>`;
  const hi=d.versions.map((v,i)=>Math.max(...d.rows.map(r=>r.runs[i].ms)));
  byId("params").innerHTML=`<p>先用 48 单评估原版，再尝试四个只输出标签的方案。最终选用 context 方案，保留原始通知。其后才用另一名 AI 独立编写、封存的 60 单做两版对照。两组不合并计算。</p>
  <p>两个版本都在相同模型、量化、推理运行时、硬件、参数和订单顺序下运行，改变了指令和输出结构。模型每次只见一条通知，正式答案不进入推理目录。SparkACEHarness 对文件访问进行授权并执行固定核对程序。</p>
  ${table(["48 单选型 · 只输出标签","分类正确","分流正确","误列"],input.trials.map(t=>tr([esc(t.name),t.group.labels,t.group.routes,t.group.wrong_match],t.name==="context")))}
  <p>原版另要求摘录，不属于上面四个方案。48 单挑选提示词后的成绩只用于开发对照。60 单中的后 30 单涉及更正、转述等复杂情况。没有针对这些封存答案继续改模型。</p>
  <h3>当前组 · ${d.size} 笔逐条请求</h3>
  ${table(["版本","中位数","P95","最慢一条","输出词元"],d.versions.map((v,i)=>tr([modes[i],v.metrics.median_ms+" ms",v.metrics.p95_ms+" ms",hi[i]+" ms",v.metrics.output_tokens])))}
  <p class="note">只计本机逐条请求耗时，保留异常长的请求。启动、存表和人工核对用时另计。仅有一次配对，不承诺换设备或换任务后仍有同样速度。</p>
  <div class="two">${d.versions.map((v,i)=>`<details><summary>${modes[i]} · 提示、硬件、模型与参数</summary><pre>${esc(JSON.stringify(v.config,null,2))}</pre></details>`).join("")}</div>
  <details><summary>展开四条开发指令</summary>${input.trials.map(t=>`<h3>${esc(t.name)}</h3><pre>${esc(t.instruction)}</pre>`).join("")}</details>`;
  byId("books").innerHTML=`<h2>拿走两版原始工作簿</h2><p class="hint">当前为 ${d.size} 单。每本含概览、核对明细和通知证据。下载的是本地实测时的静态结果，不受页面筛选、搜索或练习改判影响。</p>
    <div class="links">${d.versions.map((v,i)=>`<a class="linkbtn" download="receipt-desk-${d.size}-v${i+1}.xlsx" href="data:application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;base64,${v.book}">下载 ${modes[i]} Excel ↓</a>`).join("")}</div>
    <details><summary>检查工作簿 SHA-256</summary><pre>${d.versions.map((v,i)=>modes[i]+" "+v.bookSha).join("\n")}</pre></details>`;
}
function display(index) {
  selected=index;
  byId("blind").setAttribute("aria-pressed",String(index===0));
  byId("dev").setAttribute("aria-pressed",String(index===1));
  byId("filter").value="miss";
  byId("search").value="";
  const d=input.sets[index];
  document.title=`${d.size} 单实测 · Receipt Desk 回款核对台`;
  overview(d);
  cases();
  controls(d);
}
byId("blind").addEventListener("click",()=>display(0));
byId("dev").addEventListener("click",()=>display(1));
byId("filter").addEventListener("change",cases);
byId("search").addEventListener("input",()=>{
  if(byId("search").value.trim()) byId("filter").value="all";
  cases();
});
byId("clear").addEventListener("click",()=>{
  byId("filter").value="all"; byId("search").value=""; cases();
});
byId("hero").addEventListener("click",e=>{
  const target=e.target.closest("[data-open]");
  if(target) showOne(target.dataset.open);
});
function openHash() {
  const hash=location.hash.slice(1);
  if(/^[VH]\d{2}$/.test(hash)) showOne(hash);
  if(hash==="dev") display(1);
}
display(0);
openHash();
window.addEventListener("hashchange",openHash);
