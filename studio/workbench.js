"use strict";
const $ = id => document.getElementById(id);
const data = JSON.parse($("dataset").textContent);
const {run, metrics, queue, expected, inbox, statement, signals, sheet} = data;
const byId = new Map(queue.rows.map(r => [r.job, r]));
const rows = order.map(k => byId.get(k));
const edits = new Map();
let selected = "J14", filter = "ALL", compare = false, mode = "desk", toastClock;
const esc = value => String(value ?? "").replace(/[&<>"']/g,c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const chip = r => `<span class="pill ${r.state}">${routes[r.state]}</span>`;
const cash = (amount,unit) => `<strong>${money(amount,unit)}</strong> <span class="unit">${esc(unit)}</span>`;
const narrow = matchMedia("(max-width: 800px)");
const found = () => {
  const q = $("query").value.trim().toLowerCase();
  return rows.filter(r => [r.job,r.title,r.unit,r.message,r.text,r.reason,...r.refs].join(" ").toLowerCase().includes(q));
};
const visible = list => list.filter(r => filter === "ALL" || filter === r.state || (filter === "EDIT" && edits.has(r.job)));
const evidenceOf = r => statement.filter(entry => r.refs.includes(entry.ref));
function toast(text) {
  clearTimeout(toastClock);
  $("toast").hidden = false;
  $("toast").textContent = text;
  toastClock = setTimeout(() => { $("toast").hidden = true; }, 3700);
}
function jobLink(id, text) {
  return `<button class="jump" data-pick="${id}">${esc(text || id)}</button>`;
}
function setQueue(open) {
  $("queueBody").hidden = !open && narrow.matches;
  $("toggleList").setAttribute("aria-expanded",String(!$("queueBody").hidden));
  $("toggleList").textContent = $("queueBody").hidden ? "切换任务 ⌄" : "收起队列 ⌃";
}
function showList() {
  const matches = found(), items = visible(matches);
  if (!items.some(r=>r.job===selected)) selected=items[0]?.job;
  $("amended").hidden = !edits.size;
  $("amended").textContent = `已复核 ${edits.size}`;
  $("amended").setAttribute("aria-pressed",String(filter === "EDIT"));
  $("reset").disabled = !edits.size;
  $("filters").innerHTML = Object.entries({ALL:"全部",...routes}).map(([k,label]) => {
    const n = k === "ALL" ? matches.length : matches.filter(r => r.state === k).length;
    return `<button data-filter="${k}" aria-pressed="${filter===k}">${label}<span>${n}</span></button>`;
  }).join("");
  $("list").innerHTML = items.map(r => {
    const reason = edits.has(r.job) ? "人工复核 · " + labels[edits.get(r.job).label] : r.reason;
    return `<button class="item" aria-pressed="${selected===r.job}" data-job="${r.job}">
      <span class="upper"><b><small>${r.job}</small>${esc(r.title)}</b><span>${cash(r.due,r.unit)}</span></span>
      <span class="lowerline"><span class="reason">${esc(reason)}</span>${chip(r)}</span></button>`;
  }).join("") || `<div class="empty">未找到任务 <button class="plain" data-reset-search>清空筛选</button></div>`;
}
function centerSelection() {
  const list = $("list"), item = list.querySelector('[aria-pressed="true"]');
  if (!item || $("queueBody").hidden) return;
  const a = item.getBoundingClientRect(), b = list.getBoundingClientRect();
  if (a.top < b.top || a.bottom > b.bottom) list.scrollTop += a.top - b.top - (b.height-a.height)/2;
}
function drawCompare() {
  $("compare").hidden = !compare;
  if (!compare) return;
  $("compare").innerHTML = `<div class="compare-title"><b>同样没有入账记录，下一步有什么不同？</b>
    <button class="square" data-end aria-label="收起无流水对照">${icon("close")}</button></div>
    <div class="triptych">${["J01","J03","J07"].map(job=>{
      const r=byId.get(job);
      return `<button data-compare-job="${job}" aria-pressed="${selected===job}">
        <small>${job} · ${esc(r.title)}　/　${labels[r.signal]}</small>
        <b>${esc(guidance[job][0])} ${icon("next")}</b><span>${esc(r.text)}</span></button>`;
    }).join("")}</div>`;
}
function highlight(r) {
  const start = r.text.indexOf(r.quote);
  if (!r.quote || start < 0) return esc(r.text);
  return esc(r.text.slice(0,start))+"<mark>"+esc(r.quote)+"</mark>"+esc(r.text.slice(start+r.quote.length));
}
function bankLines(r) {
  const entries = evidenceOf(r);
  const same = (a,b) => ["ref","job","unit","amount","status"].every(k=>a[k]===b[k]);
  return entries.map((p,i)=>{
    const duplicate = entries.slice(0,i).some(x=>same(x,p));
    const conflict = entries.some(x=>x.ref===p.ref && !same(x,p));
    const flag = duplicate ? "重复，已剔除" : conflict ? "同号冲突" : statuses[p.status];
    const id = p.job===r.job ? esc(p.job) : jobLink(p.job);
    return `<div class="bankline"><span class="ref">${esc(p.ref)} / ${id}</span>
      <span class="amount">${cash(p.amount,p.unit)}</span>
      <span class="bankstatus ${duplicate||conflict||p.status!=="CREDIT"||p.unit!==r.unit?"caution":""}">${flag}</span></div>`;
  }).join("") || '<p class="missing">独立流水中没有对应记录。</p>';
}
function showDetail() {
  const r = byId.get(selected);
  $("trace").hidden = !r;
  $("trace").open = false;
  if (!r) {
    $("focus").innerHTML = '<div class="empty"><h2 id="caseTitle">没有符合条件的任务</h2><button class="plain" data-reset-search>查看全部 16 笔</button></div>';
    return;
  }
  const signal = signals.find(s=>s.id===r.message);
  const mismatch = expected.labels[r.message] !== signal.label;
  const edit = edits.get(r.job);
  const [headline,info] = guidance[r.job];
  const account = [["约定金额",r.due],["同币有效凭据",r.evidence],["原始相符金额",r.matched]];
  $("focus").innerHTML = `
    <div class="casehead row">
      <div><h2 id="caseTitle"><small>${r.job}</small>${esc(r.title)}</h2>${chip(r)}</div>
      <button class="plain" id="copyLink">${icon("link")}复制定位链接</button>
    </div>
    <div class="money">${account.map(([title,amount])=>`<div><small>${title}</small><div>${cash(amount,r.unit)}</div></div>`).join("")}</div>
    <div class="section">
      <div class="row"><h3>${icon("message")}最新通知</h3><small>${signal.id} · Spark 1.7B · ${signal.ms} ms</small></div>
      <blockquote lang="${/^[A-Za-z]/.test(r.text)?"en":"zh-CN"}">${highlight(r)}</blockquote>
      <div class="judgment">
        <span>模型原判 <b>${labels[signal.label]}</b></span>
        <span class="${mismatch?"mismatch":""}">预设答案 <b>${labels[expected.labels[r.message]]}</b></span>
        <button id="review" class="plain">${icon("edit")}${edit?"编辑复核":mismatch?"纠正分类":"人工复核"}</button>
      </div>
      ${edit?`<div class="amend"><div class="row"><b>人工${edit.changed?"改判":"复核"} · ${labels[edit.label]}</b><button id="undo" class="plain">${icon("back")}撤销此笔</button></div>
        <p>${esc(edit.reason)}</p><small>只更新跟进文字，保留模型原判与原始金额。</small></div>`:""}
    </div>
    <div class="section ledger">
      <div class="row"><h3>${icon("bank")}独立流水</h3><small>${evidenceOf(r).length} 行关联凭据</small></div>
      ${bankLines(r)}
    </div>
    <div class="advice">
      <div class="row"><h3>${esc(headline)}</h3><button class="plain" id="copyText">${icon("copy")}复制文字</button></div>
      <p>${esc(info)}</p><div class="draft"><small>${edit?"人工跟进文字":"建议跟进文字"} · 未发送</small><p id="draft">${esc(followUp(r,edit))}</p></div>
    </div>
    <div class="casefoot"><button class="plain" id="seeTrace">从 ${signal.id} 追溯到 Excel 第 ${sheet[r.job].row} 行 ↓</button>
    <button class="plain" id="next">下一笔 ${icon("next")}</button></div>`;
  $("next").disabled = visible(found()).length < 2;
  drawTrace(r,signal);
}
function drawTrace(r,signal) {
  const cells = sheet[r.job], n=cells.row;
  const headings = ["任务编号","任务","币种","约定金额","同币凭据","相符金额","处理状态","下一步","核对依据","凭据编号","通知判断","状态代码"];
  $("traceTitle").textContent = `${r.job} · 从通知原文到 Excel 第 ${n} 行`;
  const messages = inbox.messages.filter(m=>m.job===r.job).map(m=>`<small>${m.id} · ${esc(m.at)}${m.id===r.message?" · 本次采用":""}</small><p>${esc(m.text)}</p>`).join("");
  $("trail").innerHTML = `<div class="trace-grid">
    <section><h3><em>01</em>原始输入</h3>${messages}<pre>${esc(JSON.stringify(evidenceOf(r),null,2))}</pre><small>只把单条通知交给模型。流水和答案另存。</small></section>
    <section><h3><em>02</em>本地 Spark 原始回答</h3><small>${signal.id} · ${signal.ms} ms · 逐字摘录${r.grounded?"已匹配":"未匹配"}</small><pre>${esc(signal.raw)}</pre>
    <h3><em>03</em>SparkACEHarness 执行</h3><p>错误文件名 wrong.csv 在授权读写前被拒绝。更正后，核对程序完成整批任务。</p>
    <pre>${esc(run.refused.error)} → ${esc(run.receipt.operation)} · ${run.executionMs} ms
读取　${esc(Object.keys(run.receipt.inputs).join(" · "))}
写入　${esc(Object.keys(run.receipt.outputs).join(" · "))}
原件修改　${run.receipt.mutations} 份</pre></section></div>
    <h3><em>04</em>Excel 回读 · 核对明细 · 第 ${n} 行</h3>
    <div class="cells">${Object.entries(cells.detail).map(([col,value],i)=>`<div><small>${col}${n} · ${headings[i]}</small><b>${esc(value)}</b></div>`).join("")}</div>
    <p>「通知证据」E${n}　${esc(cells.notice.E)}</p>
    <small>单元格数值采用原始值，显示精度以工作簿为准。人工复核仅保存在本页和导出的 CSV 中。</small>
    <div class="actions"><button class="plain" id="backCase">回到 ${r.job} ↑</button><button class="plain" data-proof>查看全部实测与对照 →</button></div>`;
}
function drawProof() {
  const m=metrics;
  const card=(label,n,note)=>`<div><small>${label}</small><strong>${n}</strong><p>${note}</p></div>`;
  const proofRow=s=>{
    const msg=inbox.messages.find(t=>t.id===s.id);
    return `<tr class="${m.label_errors.includes(s.id)?"bad":""}"><td>${jobLink(msg.job)}<small>${s.id}${byId.get(msg.job).message===s.id?"":" · 早期"}</small></td>
       <td>${esc(msg.text)}</td><td>${labels[s.label]}</td><td>${labels[expected.labels[s.id]]}</td><td>${s.ms} ms</td></tr>`;
  };
  $("report").innerHTML = `<section class="card report-card">
    <h2>模型在哪一步读错了？</h2>
    <div class="numbers">
      ${card("通知分类与预设一致",`${m.messages-m.label_errors.length} / ${m.messages}`,"M16 把已验收误读为审核中。")}
      ${card("任务分流与预设一致",`${m.jobs-m.route_errors.length} / ${m.jobs}`,"M16 有同额入账，仍要复核归属。")}
      ${card("误标为相符",m.unsafe_matches.length+" 笔","按预设名单核对，未发生真实交易。")}
    </div>
    <p>${jobLink("J14","打开 J14 纠错")}　“Paid? No.” 后的原文明说已验收、未放款。即便找到了逐字摘录，模型仍可能读错语义。人工改判不会改写上面的原始成绩。</p>
    <div class="callout"><b>原始相符金额 · 模拟数据</b><div class="currency">${Object.entries(queue.totals).map(([u,v])=>`<span>${cash(v,u)}</span>`).join("")}</div></div>
  </section>
  <section class="card report-card"><h2>只按流水核对，会多选哪一笔？</h2>
    <p>按预设，只有 ${Object.keys(m.matched_minor).map(id=>jobLink(id)).join("、")} 相符。下列四种方法使用同一批输入，都找到了这四笔。</p>
    <div class="method">${[
      ["只看最新通知中的已付标签",m.seen_as_sent.length,m.protected],
      ["只核对独立流水与约定",5,["J14"]],
      ["全部设为已付，仍查全文和流水",4,[]],
      ["Spark 实测标签、全文和流水",4,[]]
    ].map(([label,n,extra])=>`<div><b>${label}</b><div class="bar"><span class="n${n}"></span></div><strong>${n} 笔</strong><span>${extra.length?"多选 "+extra.map(id=>jobLink(id)).join("、"):"与预设相符"}</span></div>`).join("")}</div>
    <p>第三行是人为设置的对照，把每条消息的标签强制改为“声称已付”，再用通知全文中的否定、冲正和问句等线索以及流水筛查。它也能找出四笔，但会把 ${jobLink("J01")}、${jobLink("J03")}、${jobLink("J07")} 一起送去复核。Spark 的分类帮助区分哪笔等结算、哪笔等评审、哪笔应关闭。</p>
    <button class="plain" data-compare="true">并排看三笔没有流水的任务 →</button></section>
  <section class="card report-card"><h2>逐条核验 18 条通知</h2>
    <p>两轮记录中的原始回答和任务队列相同。按时间选每单最新通知，早期消息保留作对照。所有摘录都能在原文找到。</p>
    <div class="table-scroll" tabindex="0" role="region" aria-label="逐条核验表"><table><thead><tr><th>任务 / 通知</th><th>通知原文</th><th>模型原判</th><th>预设答案</th><th>首轮耗时</th></tr></thead>
    <tbody>${signals.map(proofRow).join("")}</tbody></table></div>
  </section>
  <section class="card report-card"><h2>运行环境和边界</h2>
    <p>${esc(run.model)} · Q4_K_M · ${esc(run.runtime.backend)} · ${esc(run.host)} · ${esc(run.system)}</p>
    <div class="table-scroll"><table><thead><tr><th>本地推理</th><th>启动</th><th>18 次请求合计</th><th>请求中位数</th><th>P95</th></tr></thead><tbody>
    ${[["首轮",m,run.startupMs],["同样本复跑",data.repeat,data.repeatStartup]].map(([label,d,start])=>
      `<tr><td>${label}</td><td>${start} ms</td><td>${d.request_ms} ms</td><td>${d.median_ms} ms</td><td>${d.p95_ms} ms</td></tr>`).join("")}
    </tbody></table></div>
    <p>保留首轮第一次请求。每轮 18 次请求，按最近秩法计算 P95，取排序后的第 18 个值。请求时长不含启动和工作簿生成。</p>
    <p>两次运行仅检验同样本重复性。16 笔样例假定单一收款人、已分配的任务编号，USDC 只保留两位小数。规则不能覆盖全部语境。这些结果无法推算真实准确率、节省时间或凭据真伪。</p>
    <details><summary>查看原始宿主配置、文件摘要与执行回执</summary><pre>${esc(JSON.stringify(run,null,2))}</pre></details>
    <button class="plain" data-pick="J14">返回回款核对 →</button>
  </section>`;
}
function openForm(title, body, submit, task) {
  const form=$("form");
  form.innerHTML=`<div class="row"><h2 id="modalHeading">${esc(title)}</h2><button type="button" data-close class="square" aria-label="关闭">${icon("close")}</button></div>
    ${body}<p id="error" role="alert"></p><div class="form-buttons"><button type="button" class="btn" data-close>取消</button><button class="btn primary" type="button" id="confirm">${esc(submit)}</button></div>`;
  // Direct invocation also works in embedded previews where native form submission is blocked.
  $("confirm").onclick = form.onsubmit = event => {
    event.preventDefault();
    try { task(Object.fromEntries(new FormData(form))); }
    catch(error) { $("error").textContent=error.message; }
  };
  $("modal").showModal();
}
function showReview(r) {
  const edit=edits.get(r.job), truth=expected.labels[r.message];
  openForm(`复核通知 · ${r.job}`, `
    <blockquote>${highlight(r)}</blockquote><p>模型原判为「${labels[r.signal]}」，预设为「${labels[truth]}」。</p>
    <label class="field">你的分类<select name="label">${Object.entries(labels).map(([key,label])=>
      `<option value="${key}" ${key===(edit?.label || r.signal)?"selected":""}>${label}</option>`).join("")}</select></label>
    <label class="field">复核理由<textarea required maxlength="240" rows="2" name="reason" placeholder="写明原文的证据或疑点，不填写个人信息">${esc(edit?.reason)}</textarea></label>
    <label class="field">下一步跟进文字<textarea required maxlength="500" rows="3" name="next">${esc(followUp(r,edit))}</textarea></label>
    <small>只影响当前页和跟进表。不会修改原始 Excel、核对金额或发送消息。</small>`,
    "保存复核", input => {
      const changed = checkEdit(r,input);
      edits.set(r.job,changed);
      $("modal").close();
      renderQueue();
      $("review").focus({preventScroll:true});
      toast(`${r.job} 已${changed.changed?"改判":"复核"}，原始相符金额不变。`);
    });
}
function offerExport() {
  const groups = [["pending","待复核、待跟进及所有人工复核记录"],["edit","仅人工复核记录"],["all","全部任务"]];
  openForm("导出跟进表",`<p>包含原始分类、原话、人工复核理由、跟进文字和工作簿行号。导出范围独立于队列筛选。</p>
    <fieldset><legend>选择 CSV 范围</legend>${groups.map(([mode,name])=>{
      const n=exportRows(rows,edits,mode).length;
      return `<label class="radio"><input type="radio" name="scope" value="${mode}" ${mode==="pending"?"checked":""} ${n?"":"disabled"}><span>${name}</span><b>${n} 笔</b></label>`;
      }).join("")}</fieldset><small>只含虚构样例和本页填写的内容。请避免填写真实账户、客户资料或密钥。</small>
      <button type="button" id="copyCSV" class="plain">浏览器不允许下载？复制当前范围的 CSV</button>`,
    "下载 CSV",input=>{
      const items=exportRows(rows,edits,input.scope);
      if (!items.length) throw new Error("当前范围没有可导出的记录。");
      const file=new Blob([makeCSV(items,data,edits)],{type:"text/csv;charset=utf-8"});
      const url=URL.createObjectURL(file), link=document.createElement("a");
      link.download="receipt-desk-"+input.scope+".csv"; link.href=url;
      document.body.append(link); link.click(); link.remove();
      setTimeout(()=>URL.revokeObjectURL(url),30000);
      $("modal").close();
      toast(`已生成 ${items.length} 笔跟进记录。请查看浏览器下载。`);
    });
  $("copyCSV").onclick = () => {
    const scope = Object.fromEntries(new FormData($("form"))).scope;
    const selectedRows = exportRows(rows,edits,scope);
    if(!selectedRows.length) return;
    $("modal").close();
    return copy(makeCSV(selectedRows,data,edits),"CSV 内容");
  };
}
async function copy(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    toast(label+"已复制");
  } catch {
    openForm("手动复制"+label,`<label class="field">按 Ctrl+C 或长按复制<textarea readonly id="manual" rows="4">${esc(text)}</textarea></label>`,"完成",()=>$("modal").close());
    $("manual").focus();
    $("manual").select();
  }
}
function setHash(value){
  if (location.hash==="#"+value) return;
  try { history.replaceState(null,"","#"+value); }
  catch { /* An opaque sandbox may prevent updating the address bar. */ }
}
function renderQueue() {
  if (filter==="EDIT" && !edits.size) filter="ALL";
  showList();
  showDetail();
  drawCompare();
  for (const b of $("tours").querySelectorAll("button")) {
    b.setAttribute("aria-pressed",String(b.dataset.compare ? compare : !compare && selected===b.dataset.pick));
  }
  setHash(compare && selected==="J01" ? "compare" : selected || "queue");
}
function switchMode(next) {
  mode=next;
  $("desk").hidden=mode!=="desk";
  $("proof").hidden=mode!=="proof";
  $("deskTab").setAttribute("aria-pressed",String(mode==="desk"));
  $("proofTab").setAttribute("aria-pressed",String(mode==="proof"));
  if(mode==="proof") setHash("results");
  else renderQueue();
  window.scrollTo(0,0);
}
function pick(id, compareMode=false, keepFilter=false) {
  if(!byId.has(id)) return;
  if (!keepFilter) {
    $("query").value="";
    filter="ALL";
  }
  selected=id;
  compare=compareMode;
  if(mode!=="desk") switchMode("desk"); else renderQueue();
  setQueue(false);
  centerSelection();
}
function navigate() {
  const id=location.hash.slice(1);
  if(id==="workspace" && $("focus").innerHTML) return;
  if(id==="results") switchMode("proof");
  else if(id==="compare") pick("J01",true);
  else pick(byId.has(id)?id:"J14");
}
function resetFilter() {
  filter="ALL"; $("query").value=""; renderQueue(); centerSelection();
}
$("query").addEventListener("input",()=>{
  filter="ALL";compare=false;setQueue(true);
  if($("query").value.trim()) selected=found()[0]?.job;
  renderQueue(); $("list").scrollTop=0;
});
$("query").addEventListener("keydown",event=>{
  if(event.key==="Enter" && selected) {
    pick(selected,false,true); $("focus").focus({preventScroll:true});
    $("focus").scrollIntoView({block:"nearest"});
  }
});
narrow.addEventListener("change",()=>setQueue(false));
window.addEventListener("hashchange",navigate);
document.addEventListener("click",event=>{
  const b=event.target.closest("button");
  if(!b || b.disabled) return;
  const r=byId.get(selected), d=b.dataset;
  if(d.pick) return pick(d.pick);
  if(d.job) {
    pick(d.job,false,true);
    if(narrow.matches) $("focus").scrollIntoView({block:"start"});
    else $("list").querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    return;
  }
  if(d.compareJob) return pick(d.compareJob,true);
  if(d.compare) {
    pick("J01",true);
    $("compare").scrollIntoView({block:"nearest"});
    return;
  }
  if("end" in d) {compare=false;renderQueue();return;}
  if("proof" in d || b.id==="proofTab") return switchMode("proof");
  if("close" in d) return $("modal").close();
  if("resetSearch" in d) return resetFilter();
  if(d.filter || b.id==="amended") {
    filter=d.filter || (filter==="EDIT"?"ALL":"EDIT");
    compare=false;setQueue(true);
    selected=visible(found())[0]?.job;
    renderQueue();$("list").scrollTop=0;
    if(d.filter) $("filters").querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    return;
  }
  switch(b.id) {
    case "deskTab":return switchMode("desk");
    case "toggleList":setQueue($("queueBody").hidden);centerSelection();return;
    case "review":return showReview(r);
    case "undo":
      edits.delete(r.job);renderQueue();$("review")?.focus({preventScroll:true});toast(r.job+" 已恢复原判。");return;
    case "reset":
      return openForm("恢复全部原判",`<p>将移除本页 ${edits.size} 条人工复核记录。原始实测和已导出的文件不受影响。</p>`,
        "确认恢复",()=>{edits.clear();$("modal").close();pick("J14");toast("已恢复原始回放。");});
    case "export":return offerExport();
    case "copyText":return copy(followUp(r,edits.get(r.job)),"跟进文字");
    case "copyLink": {
      const link=location.protocol==="file:" ? "index.html" : location.origin+location.pathname;
      return copy(link+"#"+r.job,location.protocol==="file:"?"相对链接":"定位链接");
    }
    case "next":{
      const items=visible(found()), index=items.indexOf(r);
      pick(items[(index+1)%items.length].job,false,true);
      $("focus").focus({preventScroll:true});$("focus").scrollIntoView({block:"nearest"});return;
    }
    case "seeTrace":
      $("trace").open=true;
      $("traceTitle").focus({preventScroll:true});
      $("trace").scrollIntoView({block:"start"});return;
    case "backCase":$("trace").open=false;$("focus").focus({preventScroll:true});$("focus").scrollIntoView({block:"start"});return;
  }
});
drawProof();
setQueue(false);
navigate();

