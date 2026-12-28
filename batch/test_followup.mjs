// Exercise the self-contained page with a minimal DOM. No browser, network or model.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const template = readFileSync(new URL("followup.template.html", import.meta.url), "utf8");
const script = template.match(/<script>([\s\S]+?)<\/script>/)[1];
const row = {
  state:"REVIEW",job:"D01",title:"示例",unit:"USD",due:"100.00",evidence:"100.00",
  matched:"0.00",reason:"通知状态不一致",action:"确认归属",notes:"",message:"M01",
  at:"2026-12-01T00:00:00Z",text:"Paid? No.",signal:"APPROVED",refs:"BANK-09",source:"manual"
};
const rows = Array.from({length:9},(_,i)=>({...row,job:"D0"+(i+1),refs:"BANK-0"+(9-i)}));
rows[1].state="WAIT";
rows[2].state="CLOSED";
rows[3].state="MATCH";
rows[4].title="\u200b\t＝1+2";
rows[4].text='</script><img src=x>\n"原文",中文';

function mount(input,hash="",audit={},batch="b".repeat(64)) {
  const columns=Object.keys(row);
  const links=[];
  let blob;
  function element(tag) {
    return {
      value:"", textContent:"", dataset:{},children:[],
      replaceChildren() { this.children=[]; },
      append(...items) { this.children.push(...items); },
      setAttribute(key,value) { this[key]=value; },
      click() { if(tag==="a")links.push(this.download); }
    };
  }
  const ui=Object.fromEntries([...template.matchAll(/\bid="([^"]+)"/g)].map(m=>[m[1],element()]));
  ui.filter.value="todo";
  ui.data.textContent=JSON.stringify({columns,rows:input,audit,batch});
  const document={getElementById:id=>ui[id],createElement:element};
  const URL={createObjectURL(file){blob=file;return "blob:test";},revokeObjectURL(){}};
  const app=runInNewContext(script + "\n({exportCSV,csvCell,rows,snapshot,parseProgress,restore})",
    {document,Blob,URL,TextDecoder,location:{hash},setTimeout:fn=>fn()});
  return {ui,app,links,read:()=>blob};
}
assert.equal(mount(rows,"#D09").ui.job.textContent,"D09");
assert.equal(mount(rows,"#D04").ui.job.textContent,"D04");
assert.equal(mount(rows,"#unknown").ui.job.textContent,"D01");
const {ui,app,links,read}=mount(rows);
assert.match(ui.source.textContent,/人工标签/);
assert.match(ui.count.textContent,/7 \/ 9/);
assert.equal(ui.items.children.length,6);
assert.equal(ui.job.textContent,"D01");
assert.equal(ui.evidence.textContent,"100.00 USD");
assert.equal(ui.matched.textContent,"0.00 USD");
ui.next.onclick();
assert.equal(ui.job.textContent,"D09");
ui.prev.onclick();
ui.items.children[2].onclick();
assert.equal(ui.text.textContent,rows[4].text);
ui.query.value="bank-09";
ui.query.oninput();
assert.equal(ui.job.textContent,"D01");
const note='\t@示例, "下周"\n需确认';
ui.notes.value=note;
ui.notes.oninput();
ui.mark.onclick();
assert.equal(ui.detail.hidden,true);
ui.filter.value="done";
ui.filter.onchange();
assert.equal(ui.notes.value,note);
assert.equal(ui.state.textContent,"待复核");
assert.equal(ui.matched.textContent,"0.00 USD");
assert.equal(ui.mark.textContent,"撤销已跟进");
assert.deepEqual(JSON.parse(JSON.stringify(app.rows)),rows.map((r,i)=>i?r:{...r,notes:note}));
const csv=app.exportCSV();
assert.ok(csv.startsWith('\ufeff"state","job"'));
assert.ok(csv.includes('"followed_up"\r\n'));
assert.equal(csv.split('\r\n').length,11);
assert.ok(csv.includes("\"'\t@示例, \"\"下周\"\"\n需确认\""));
assert.ok(csv.includes('"BANK-09","manual","","yes"\r\n'));
assert.ok(csv.includes("\"'\u200b\t＝1+2\""));
assert.ok(csv.includes('"</script><img src=x>\n""原文"",中文"'));
for(const prefix of "=+-@＝＋－＠")assert.ok(app.csvCell("\r \ufeff"+prefix+"X").startsWith("\"'"));
ui.download.onclick();
assert.deepEqual(links,["followup-reviewed.csv"]);
assert.equal(Buffer.from(await read().arrayBuffer()).toString("utf8"),csv);
ui.mark.onclick();
assert.equal(ui.empty.hidden,false);
ui.reset.onclick();
assert.equal(ui.notes.value,note);
assert.equal(ui.mark.textContent,"标为已跟进");
assert.ok(app.exportCSV().includes('"BANK-09","manual","","no"'));
const other=mount([{...row,source:"spark-v2",state:"MATCH",refs:""}]).ui;
assert.equal(other.filter.value,"all");
assert.match(other.source.textContent,/Spark V2/);
assert.match(other.refs.textContent,/未见对应流水/);
console.log("Follow-up page OK: filtering, paging, edits, undo, read-only fields, CSV safety and download payload.");

// Exercise the generated page, not a second copy of the archived model outputs.
const html=readFileSync(new URL("example.html",import.meta.url),"utf8");
const sample=JSON.parse(html.match(/id="data">([\s\S]+?)<\/script>/)[1]);
const reopen=(hash="#priority")=>mount(sample.rows,hash,sample.audit,sample.batch);
const day1=reopen(), d=day1.ui;
assert.equal(d.filter.value,"priority");
assert.equal(d.job.textContent,"H01");
assert.match(d.count.textContent,/7 \/ 60/);
assert.equal(d.items.children.length,6);
d.items.children[1].onclick();
assert.equal(d.job.textContent,"H19");
assert.match(d.lines.children[0].textContent,/100\.00 CNY/);
assert.match(d.lines.children[1].textContent,/198\.00 CNY/);
assert.equal(d.matched.textContent,"0.00 CNY");
d.mark.onclick();
assert.match(d.feedback.textContent,/意见/);
d.opinion.value="check";
d.opinion.onchange();
d.mark.onclick();
assert.match(d.feedback.textContent,/依据/);
d.notes.value="两条凭据相加为 298 元，需核实归属";
d.notes.oninput();
d.mark.onclick();
assert.match(d.count.textContent,/6 \/ 60/);
d.filter.value="blocked";d.filter.onchange();
assert.match(d.count.textContent,/4 \/ 60/);
assert.equal(d.job.textContent,"H32");
assert.match(d.lines.children[1].textContent,/冲正/);
assert.equal(d.opinionbox.hidden,true);
d.filter.value="done";d.filter.onchange();
assert.equal(d.job.textContent,"H19");
d.save.onclick();
assert.equal(day1.links[0],"receipt-progress-"+sample.batch.slice(0,12)+".json");
const saved=await day1.read().text();
const raw=JSON.parse(saved);
assert.equal(raw.items.length,1);
assert.doesNotMatch(saved,/PAY-019|T19|课件排版|matched|evidence/);
const day2=reopen(""), b=day2.ui;
assert.equal(b.filter.value,"todo");
assert.match(b.count.textContent,/42 \/ 60/);
const candidate=day2.app.parseProgress(saved);
assert.match(b.count.textContent,/已跟进 0/); // preview changes nothing
day2.app.restore(candidate);
assert.equal(b.job.textContent,"H19");
assert.equal(b.opinion.value,"check");
assert.equal(b.notes.value,raw.items[0].notes);
assert.equal(b.matched.textContent,"0.00 CNY");
assert.match(day2.app.exportCSV(),/"check","yes"/);
const before=day2.app.exportCSV();
for(const bad of [
  "{", "null", "[]", JSON.stringify({...raw,batch:"a".repeat(64)}),
  JSON.stringify({...raw,items:[...raw.items,...raw.items]}),
  JSON.stringify({...raw,focus:"absent"}),
  ...[{job:"Z"},{job:"H32"},{done:1},{opinion:"paid"},{opinion:""},
      {notes:" "},{notes:"x".repeat(501)},{matched:"298.00"},{due:"50.00"}]
      .map(x=>JSON.stringify({...raw,items:[{...raw.items[0],...x}]}))
]) {
  assert.throws(()=>day2.app.parseProgress(bad));
  assert.equal(day2.app.exportCSV(),before);
}
b.notes.value="需要重新确认";
b.notes.oninput();
assert.match(b.count.textContent,/已跟进 0/);
assert.equal(b.opinion.value,"check");
assert.equal(b.notes.value,"需要重新确认");
assert.equal(b.matched.textContent,"0.00 CNY");
console.log("H19 offline handover OK: 42 pending, 7 priority, 4 blocked, 1 resumed, zero amounts changed.");

// Drive the page's file picker, preview and explicit confirmation as a single workflow.
function choose(ui, file=new Blob([saved])) {
  ui.load.onclick();
  ui.file.files=[file];
  return ui.file.onchange();
}
const receiver=reopen("#H19"), r=receiver.ui;
await choose(r);
assert.equal(r.preview.hidden,false);
assert.match(r.summary.textContent,/已跟进 1 笔.*覆盖当前 0 笔/);
assert.equal(r.notes.value,"");
r.cancel.onclick();
r.apply.onclick();
assert.equal(r.preview.hidden,true);
assert.equal(r.notes.value,"");
await choose(r);
r.notes.value="先等付款方确认";
r.notes.oninput();
assert.equal(r.preview.hidden,true);
r.apply.onclick();
assert.equal(r.notes.value,"先等付款方确认");
assert.match(r.feedback.textContent,/重新预览/);
await choose(r);
assert.match(r.summary.textContent,/覆盖当前 1 笔/);
r.opinion.value="hold";
r.opinion.onchange();
r.apply.onclick();
assert.equal(r.opinion.value,"hold");
await choose(r);
r.mark.onclick();
r.apply.onclick();
assert.equal(r.opinion.value,"hold");
assert.match(r.count.textContent,/已跟进 1/);
await choose(r);
r.mark.onclick();
r.apply.onclick();
assert.match(r.count.textContent,/已跟进 0/);

let finish;
function slowFile() {
  return {size:1,arrayBuffer:()=>new Promise(resolve=>{finish=resolve;})};
}
const pending=choose(r,slowFile());
r.notes.value="读取时补写的依据";
r.notes.oninput();
finish(await new Blob([saved]).arrayBuffer());
await pending;
assert.equal(r.preview.hidden,true);
r.apply.onclick();
assert.equal(r.notes.value,"读取时补写的依据");
const late=choose(r,slowFile());
await choose(r);
finish(await new Blob(["bad"]).arrayBuffer());
await late;
assert.equal(r.preview.hidden,false);
assert.equal(r.feedback.textContent,"");
r.apply.onclick();
assert.equal(r.notes.value,raw.items[0].notes);
assert.equal(r.opinion.value,"check");
assert.equal(r.matched.textContent,"0.00 CNY");
assert.equal(receiver.app.exportCSV(),before);
for(const invalid of [new Blob(["{"]),new Blob([Uint8Array.of(255)]),
    new Blob([JSON.stringify({...raw,batch:"0".repeat(64)})]),
    {size:32*1024*1024+1,arrayBuffer:()=>assert.fail("oversized file opened")}]) {
  await choose(r,invalid);
  assert.match(r.feedback.textContent,/无法恢复/);
  assert.equal(r.preview.hidden,true);
  r.apply.onclick();
  assert.equal(receiver.app.exportCSV(),before);
}
console.log("Import UI OK: confirmation, cancellation, stale reads, edits, wrong batch and invalid files.");

// Run the actual practice page exporter against its generated dataset and import the result.
const practice=readFileSync(new URL("../second-look/index.html",import.meta.url),"utf8");
const key=practice.match(/id="handover" data-batch="([0-9a-f]{64})"/)[1];
assert.equal(key,sample.batch);
const scriptFor=id=>practice.split('id="'+id+'">')[1].split("</script>")[0];
const document={getElementById:id=>id==="handover"?{dataset:{batch:key}}:{textContent:scriptFor(id)}};
const source=scriptFor("app").split('$("decision").addEventListener')[0];
const draftJSON=runInNewContext(source+`
  decisions.set("H19",{value:"MATCH",note:"核对两笔入账"});
  decisions.set("H21",{value:"REVIEW",note:""});
  JSON.stringify(reviewDraft());
`,{document});
const wk=reopen("#H21"), w=wk.ui;
w.notes.value="本页已有的意见，保留";
w.notes.oninput();
await choose(w,new Blob([draftJSON]));
assert.match(w.summary.textContent,/可带入 1 笔练习意见，保留 1 笔/);
assert.equal(w.apply.disabled,false);
w.apply.onclick();
assert.equal(w.job.textContent,"H19");
assert.equal(w.notes.value,"核对两笔入账");
assert.equal(w.opinion.value,"check");
assert.equal(w.matched.textContent,"0.00 CNY");
assert.match(w.count.textContent,/已跟进 0/);
assert.equal(wk.app.rows.find(row=>row.job==="H21").notes,"本页已有的意见，保留");
await choose(w,new Blob([draftJSON]));
assert.equal(w.apply.disabled,true);
w.cancel.onclick();
const blank=reopen();
await choose(blank.ui,new Blob([draftJSON]));
blank.ui.apply.onclick();
assert.match(blank.app.exportCSV(),/"hold","no"/);
assert.match(blank.app.exportCSV(),/"check","no"/);
const packet=JSON.parse(draftJSON);
for(const change of [{done:true},{job:"H32"},{job:"H21"},{opinion:""},{opinion:"MATCH"},{matched:"298.00"}]) {
  const altered={...packet,items:[{...packet.items[0],...change},packet.items[1]]};
  assert.throws(()=>wk.app.parseProgress(JSON.stringify(altered)));
}
await choose(w);
assert.equal(w.apply.disabled,false);
w.apply.onclick();
assert.equal(wk.app.exportCSV(),before);
console.log("Practice handoff OK: original batch key, blank orders only, no grades or automatic completion.");

const contrast=reopen("#contrast").ui;
assert.equal(contrast.filter.value,"contrast");
assert.match(contrast.count.textContent,/3 \/ 60/);
assert.equal(contrast.job.textContent,"H23");
assert.match(contrast.alternative.textContent,/评审中.*待跟进/);
contrast.items.children[1].onclick();
assert.equal(contrast.job.textContent,"H29");
assert.equal(contrast.matched.textContent,"14500 sats");
assert.match(contrast.alternative.textContent,/不确定.*待复核/);
assert.equal(reopen("#H19").ui.alternative.hidden,true);
const noModel=mount([{...row,source:"rules"}]).ui;
assert.match(noModel.source.textContent,/关键词规则.*未运行模型/);
assert.equal(noModel.compare.hidden,true);
console.log("Paired control OK: all three route changes visible, no rule-only result attributed to Spark.");
