"use strict";
const $=id=>document.getElementById(id);
const cases=JSON.parse($("cases").textContent);
const feedback=()=>JSON.parse($("feedback").textContent);
const labels={SENT:"声称已付",APPROVED:"已验收或承诺付款",REVIEW:"审核中",DECLINED:"未通过或拒付",UNCLEAR:"无法确定"};
const choice={MATCH:"建议复核相符",REVIEW:"暂缓"};
const decisions=new Map(), drafts=new Map();
let current=0, timer;
const units=["CNY","USD","USDC","sats"];
const esc=s=>String(s??"").replace(/[&<>"']/g,x=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[x]));
const amount=(value,unit)=>unit==="sats"?String(value):(value/100).toFixed(2);
const money=(value,unit)=>Number(amount(value,unit)).toLocaleString("en-US",{minimumFractionDigits:unit==="sats"?0:2,maximumFractionDigits:unit==="sats"?0:2});
const figure=(value,unit)=>`<b>${money(value,unit)}</b> <small>${unit}</small>`;
const complete=()=>decisions.size===cases.length;
function notice(message){
  clearTimeout(timer);
  $("toast").textContent=message;
  $("toast").hidden=false;
  timer=setTimeout(()=>{$("toast").hidden=true},3500);
}
function locationFor(hash){
  try {history.replaceState(null,"","#"+hash);}
  catch { /* A read-only embedded preview can block history writes. */ }
}
function progress(){
  $("done").textContent=decisions.size;
  $("export").disabled=!decisions.size;
  $("copyCSV").disabled=!decisions.size;
  $("handover").disabled=!decisions.size;
  $("export").title=decisions.size?`导出已复核的 ${decisions.size} 笔，不含未回答的任务`:"提交判断后可导出已复核记录";
  $("restart").disabled=!decisions.size&&!drafts.size;
  $("showSummary").hidden=!complete()||current<0;
  $("steps").innerHTML=cases.map((r,i)=>{
    const done=decisions.has(r.job), name=done?"已复核":drafts.has(r.job)?"有草稿":"未复核";
    return `<button data-index="${i}" aria-current="${i===current?"step":"false"}" aria-label="第 ${i+1} 笔，${r.job}，${name}" class="${done?"done":""}">
      <span>${done?"✓":i+1}</span><b>${r.job}</b></button>`;
  }).join("");
  $("stepsNote").textContent=`已复核 ${decisions.size} 笔，共 7 笔。${current>=0?"当前 "+cases[current].job:"汇总"}`;
}
function evidence(r){
  const lines=r.lines.map((p,i)=>{
    const repeated=r.lines.slice(0,i).some(t=>t.ref===p.ref);
    return `<div class="line"><code>${esc(p.ref)}</code><small>${repeated?"重复，已剔除":"已入账 · CREDIT"}</small><span>${figure(p.amount,p.unit)}</span></div>`;
  }).join("");
  $("evidence").innerHTML=`<div class="paper-head">
      <div><div class="eyebrow">第 ${current+1} 笔　/　${r.job}</div><h2 id="job">${esc(r.title)}</h2></div>
      <div class="due"><small>本单应收</small><div>${figure(r.due,r.unit)}</div></div>
    </div>
    <section class="message"><div class="between"><h3>付款方通知</h3><small>${r.message} · 原文</small></div>
      <blockquote lang="${/^[A-Za-z]/.test(r.text)?"en":"zh-CN"}">${esc(r.text)}</blockquote></section>
    <section class="ledger"><div class="between"><h3>对应流水</h3><small>${r.lines.length} 行原始记录</small></div>
      ${lines}<div class="sum"><span>同币去重合计</span><span>${figure(r.total,r.unit)}</span></div></section>
    <section class="model"><div class="between"><h3>V2 原判</h3><span class="pending">交人工复核</span></div>
      <p>Spark 把通知归为「<b>${labels[r.signal]}</b>」。${esc(r.reason)}。</p>
      <details><summary>原始模型输出与核对建议</summary>
        <small>本地 Spark-X2.6-1.7B · ${r.ms} ms</small>
        <pre>${esc(r.raw)}</pre><p>${esc(r.action)}。原始相符金额为 ${figure(r.matched,r.unit)}。</p>
      </details></section>`;
}
function promptFor(r){
  const draft=drafts.get(r.job)||{};
  $("decision").innerHTML=`<div class="eyebrow">你的判断</div><h2 id="choiceTitle">这条通知支持本单已付款吗？</h2>
    <fieldset><legend class="sr">选择一种复核建议</legend>
      ${Object.entries(choice).map(([key,name])=>`<label class="option">
        <input type="radio" name="verdict" value="${key}" ${draft.value===key?"checked":""}>
        <span><b>${name}</b><small>${key==="MATCH"?"通知明确说本单已付，且与流水吻合。":"付款尚未明确，或仍存在冲突和争议。"}</small></span></label>`).join("")}
    </fieldset>
    <label for="note" class="note-label">判断依据 <small>选填 · 仅留在本页与导出文件</small></label>
    <textarea maxlength="240" id="note" rows="2" placeholder="哪句话影响了你的决定？请勿填写真实账户资料。">${esc(draft.note)}</textarea>
    <button class="btn solid wide" id="submit" ${draft.value?"":"disabled"}>提交判断，查看依据</button>
    <small class="hint">本轮提交后保留第一判断，不会确认收款。</small>`;
}
function record(r){
  const draft=drafts.get(r.job);
  if(!draft||!Object.hasOwn(choice,draft.value)||decisions.has(r.job)) return;
  decisions.set(r.job,Object.freeze({value:draft.value,note:draft.note.trim().slice(0,240)}));
  drafts.delete(r.job);
  progress();
  reveal(r);
  $("decision").focus({preventScroll:true});
  $("decision").scrollIntoView({block:"nearest"});
}
function reveal(r){
  const own=decisions.get(r.job);
  if (!own) return;
  const key=feedback().answers[r.job], equal=own.value===key.state;
  $("decision").innerHTML=`<div class="eyebrow">已保留第一判断</div>
    <h2 id="choiceTitle" class="${equal?"ok":"different"}">${equal?"你的判断与预设一致":"你的判断与预设不同"}</h2>
    <div class="verdict"><div><small>你的判断</small><b>${choice[own.value]}</b></div>
      <div><small>预设处理</small><b>${choice[key.state]}</b></div></div>
    ${own.note?`<p class="my-note"><b>你的依据</b>　${esc(own.note)}</p>`:""}
    <div class="explanation"><h3>预设通知分类 · ${labels[key.label]}</h3>
      <p>${esc(key.why)}</p></div>
    <small>这是虚构样例的标注依据。原始 V2 结果保持不变。</small>
    <button id="next" class="btn solid wide">${complete()?"查看七笔汇总":"下一笔未复核任务"} →</button>`;
}
function pick(i,scroll=true){
  if(i<0||i>=cases.length)return;
  current=i;
  const r=cases[i];
  $("summary").hidden=true;$("grid").hidden=false;
  locationFor(r.job);
  progress();
  evidence(r);
  if(decisions.has(r.job))reveal(r);else promptFor(r);
  if(scroll){
    $("workspace").focus({preventScroll:true});
    $("steps").scrollIntoView({block:"start"});
  }
}
function next(){
  if(complete()){showSummary();return;}
  for(let n=1;n<=cases.length;n++){
    const i=(current+n)%cases.length;
    if(!decisions.has(cases[i].job)){pick(i);return;}
  }
}
function summarize(items,judgments,proof){
  const amounts=Object.fromEntries(units.map(unit=>[unit,{original:proof.original[unit],expected:proof.expected[unit],correct:0,missed:0,extra:0}]));
  const counts={correct:0,missed:0,extra:0,held:0};
  for(const r of items){
    const entry=judgments.get(r.job);
    if(!entry)throw new Error("尚未完成全部复核。");
    const target=proof.answers[r.job].state==="MATCH";
    const recommended=entry.value==="MATCH";
    const kind=target?(recommended?"correct":"missed"):(recommended?"extra":"held");
    counts[kind]++;
    if(kind!=="held")amounts[r.unit][kind]+=r.due;
  }
  return {amounts,counts};
}
function showSummary(){
  if(!complete())return;
  current=-1;
  locationFor("summary");
  progress();
  const proof=feedback(), {amounts,counts}=summarize(cases,decisions,proof);
  const names=["币种","V2 相符","预设相符","V2 减预设","正确补列","仍漏选","误列"];
  const cells=Object.entries(amounts).map(([unit,row])=>{
    const values=[row.original,row.expected,row.original-row.expected,row.correct,row.missed,row.extra];
    return `<tr><th scope="row">${unit}</th>${values.map((n,i)=>`<td data-field="${names[i+1]}" class="${i===3?"ok":(i===2||i>=4)&&n!==0?"different":""}">${money(n,unit)}</td>`).join("")}</tr>`;
  }).join("");
  $("grid").hidden=true;
  $("summary").innerHTML=`<div class="between"><div><div class="eyebrow">本轮完成 · 7 / 7</div>
      <h2 id="summaryTitle">${counts.correct+counts.held} 笔与预设一致</h2></div><button id="getCSV" class="btn solid">导出复核 CSV</button></div>
    <p>V2 转交复核的这七笔里，4 笔原本应当相符，另 3 笔同额入账仍有疑点。若只按金额全部补列，就会额外列入 780 CNY 和 64 USD。</p>
    <div class="metrics">
      <div><small>找回原先漏选</small><b>${counts.correct} / ${counts.correct+counts.missed}</b></div>
      <div><small>正确暂缓</small><b>${counts.held} / ${counts.held+counts.extra}</b></div>
      <div><small>仍漏选</small><b>${counts.missed} 笔</b></div>
      <div><small>误列</small><b>${counts.extra} 笔</b></div>
    </div>
    <h3>按币种核对模拟差额</h3>
    <p>前三列金额来自原始 60 单，V2 列为相符 ${proof.v2Count} 笔，预设 ${proof.expectedCount} 笔。后三列只看本轮七笔，漏选和误列分开计算。</p>
    <table><thead><tr>${names.map(name=>`<th scope="col">${name}</th>`).join("")}</tr></thead><tbody>${cells}</tbody></table>
    <small>不会改写 V2 结果，也不会把建议金额计入收入。此处按预设核分，不能据此推算真实业务准确率。</small>
    <h3 class="details-title">逐笔回看</h3>
    <div class="recap">${cases.map((r,i)=>{
      const val=decisions.get(r.job).value, target=proof.answers[r.job].state;
      return `<button data-index="${i}"><span><code>${r.job}</code> ${esc(r.title)}</span><span>${figure(r.due,r.unit)}</span>
        <span>你的判断　${choice[val]}</span><span class="${val===target?"ok":"different"}">预设　${choice[target]} →</span></button>`;
    }).join("")}</div>`;
  $("summary").hidden=false;
  $("summary").focus({preventScroll:true});
  $("steps").scrollIntoView({block:"start"});
}

function csvCell(value){
  let s=String(value??"").replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g," ");
  if(/^[\s\p{Cf}]*[=+\-@＝＋－＠]/u.test(s))s="'"+s;
  return '"'+s.replaceAll('"','""')+'"';
}
function csv(){
  const answers=feedback().answers;
  const rows=[["任务","标题","应收","币种","去重入账","流水号","V2 原始相符金额","V2 分类","V2 原判","V2 理由","复核建议","备注","预设处理","预设依据","一致性"]];
  for(const r of cases){
    const d=decisions.get(r.job);
    if(!d)continue;
    const key=answers[r.job];
    rows.push([r.job,r.title,amount(r.due,r.unit),r.unit,amount(r.total,r.unit),
      [...new Set(r.lines.map(p=>p.ref))].join(" | "),amount(r.matched,r.unit),r.signal,r.state,
      r.reason,choice[d.value],d.note,choice[key.state],key.why,d.value===key.state?"一致":"不同"]);
  }
  return "\ufeff"+rows.map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
function reviewDraft(){
  const items=Array.from(decisions,([job,d])=>({
    job,notes:d.note,opinion:d.value==="MATCH"?"check":"hold"
  }));
  return {schema:"receipt-desk.review.v1",batch:$("handover").dataset.batch,items};
}
function download(asDraft=false){
  if(!decisions.size)return;
  const content=asDraft?JSON.stringify(reviewDraft(),null,2):csv();
  const type=asDraft?"application/json":"text/csv;charset=utf-8";
  const url=URL.createObjectURL(new Blob([content],{type}));
  const a=document.createElement("a");
  a.href=url;a.download="receipt-review-"+decisions.size+(asDraft?".json":".csv");
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  notice(asDraft?"请确认已保存 JSON，再到跟进表恢复进度。":`已生成 ${decisions.size} 笔复核记录，不包含未提交的判断。`);
}
function updateDraft(e){
  if(current<0||decisions.has(cases[current].job))return;
  const job=cases[current].job;
  const draft=drafts.get(job)||{value:"",note:""};
  if(e.target.name==="verdict")draft.value=e.target.value;
  else if(e.target.id==="note")draft.note=e.target.value;
  else return;
  if(draft.value||draft.note)drafts.set(job,draft);else drafts.delete(job);
  $("submit").disabled=!draft.value;
  $("restart").disabled=!decisions.size&&!drafts.size;
}
$("decision").addEventListener("input",updateDraft);
$("decision").addEventListener("change",updateDraft);
document.addEventListener("click",e=>{
  const button=e.target.closest("button");
  if(!button||button.disabled)return;
  if(button.dataset.index!==undefined){pick(Number(button.dataset.index));return;}
  switch(button.id){
    case "submit":record(cases[current]);break;
    case "next":next();break;
    case "showSummary":showSummary();break;
    case "export":case "getCSV":download();break;
    case "handover":download(true);break;
    case "copyCSV":
      if(!decisions.size)return;
      $("csvText").value=csv();
      $("copyPanel").showModal();
      $("csvText").focus();
      $("csvText").select();
      break;
    case "closeCopy":$("copyPanel").close();$("csvText").value="";break;
    case "restart":$("reset").showModal();break;
    case "cancel":$("reset").close();break;
    case "resetConfirm":
      $("reset").close();decisions.clear();drafts.clear();$("summary").innerHTML="";$("csvText").value="";
      pick(0);notice("已清空本轮判断和备注。");break;
  }
});
function navigate(scroll){
  if(location.hash==="#summary"&&complete()){showSummary();return;}
  const i=cases.findIndex(r=>"#"+r.job===location.hash);
  pick(i===-1?0:i,scroll);
}
window.addEventListener("hashchange",()=>navigate(true));
navigate(false);
