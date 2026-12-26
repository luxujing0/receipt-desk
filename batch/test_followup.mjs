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

function mount(input,hash="") {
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
  ui.data.textContent=JSON.stringify({columns,rows:input});
  const document={getElementById:id=>ui[id],createElement:element};
  const URL={createObjectURL(file){blob=file;return "blob:test";},revokeObjectURL(){}};
  const app=runInNewContext(script + "\n({exportCSV,csvCell,rows})",{document,Blob,URL,location:{hash},setTimeout:fn=>fn()});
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
assert.ok(csv.includes('"BANK-09","manual","yes"\r\n'));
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
assert.ok(app.exportCSV().includes('"BANK-09","manual","no"'));
const other=mount([{...row,source:"spark-v2",state:"MATCH",refs:""}]).ui;
assert.equal(other.filter.value,"all");
assert.match(other.source.textContent,/Spark V2/);
assert.match(other.refs.textContent,/未见对应流水/);
console.log("Follow-up page OK: filtering, paging, edits, undo, read-only fields, CSV safety and download payload.");
