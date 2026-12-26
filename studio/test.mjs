// No browser, server, inference, or npm packages required. Check the *built*
// scripts and data, not just the source. Visual checks are a separate step.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {fileURLToPath} from "node:url";

const read = name => readFileSync(fileURLToPath(new URL(name,import.meta.url)));
const html = read("index.html").toString();
const scripts = Object.fromEntries([...html.matchAll(/<script id="(\w+)"[^>]*>([\s\S]*?)<\/script>/g)].map(m=>[m[1],m[2]]));
const input=JSON.parse(scripts.dataset);
for (const key of ["inbox","signals","queue","run","statement"]) {
  assert.deepEqual(input[key],JSON.parse(read("../results/"+key+".json")));
}
assert.deepEqual(input.expected,JSON.parse(read("../fixtures/expected.json")));
const original=read("../results/receipt-desk.xlsx");
assert.ok(original.equals(Buffer.from(html.match(/;base64,([^"]+)" download="receipt-desk.xlsx"/)[1],"base64")));
assert.equal((html.match(/<script/g)||[]).length,3);
assert.doesNotMatch(html, /<script[^>]*\bsrc=|<iframe|<(?:link|img)[^>]*(?:src|href)="https?:|__BOOK__|__DATA__|\b(?:fetch|XMLHttpRequest|WebSocket|localStorage|sessionStorage)\s*[(.]/i);
const ids=[...html.matchAll(/ id="([A-Za-z][A-Za-z0-9]+)"/g)].map(m=>m[1]);
assert.ok(ids.length>=25);

const nodes = new Map();
const events = new Map();
function node(id) {
  if (!nodes.has(id)) nodes.set(id,{
    id, value:"", innerHTML:"", textContent:"", hidden:false, disabled:false, open:false,
    dataset:{}, attributes:{}, focus(){}, select(){}, setAttribute(k,v){this.attributes[k]=v},
    querySelector(){return null}, querySelectorAll(){return []}, scrollIntoView(){},
    showModal(){this.open=true}, close(){this.open=false}, addEventListener(k,v){events.set(id+"."+k,v)}
  });
  return nodes.get(id);
}
node("dataset").textContent=scripts.dataset;
const location={hash:"",origin:"https://example.invalid",protocol:"https:",pathname:"/index.html"};
const screen={matches:false,addEventListener(){}};
const context={
  document:{getElementById:node, addEventListener(k,v){events.set(k,v)}},
  window:{scrollTo(){}, addEventListener(k,v){events.set(k,v)}},
  history:{replaceState(a,b,path){location.hash=path}}, location, matchMedia(){return screen},
  setTimeout(){}, clearTimeout(){}, assert,
  FormData:class {constructor(){return Object.entries(context.values)}}
};
const click=(id,attrs={})=>{
  const b=node(id); b.dataset=attrs;
  events.get("click")({target:{closest(){return b}}});
};
const submit=values=>{
  context.values=values;
  node("confirm").onclick({preventDefault(){}});
};
const hash=id=>{location.hash="#"+id;events.get("hashchange")()};
const js=scripts.decisions+"\n"+scripts.workbench+"\n";
runInNewContext(js+"this.api={byId,rows,edits,makeCSV,exportRows,csvCell,checkEdit,followUp,data};",context,{timeout:1500});
const api=context.api, base=JSON.stringify(api.data);
assert.equal(location.hash,"#J14");
assert.match(node("focus").innerHTML,/100\.00/);
assert.match(node("focus").innerHTML,/纠正分类/);
assert.match(node("report").innerHTML,/26[ ,]?795|26795/);
assert.match(node("report").innerHTML,/2078 ms/);
assert.equal(new Set(api.rows).size,16);
for (const r of api.rows) {
  hash(r.job);
  const body=node("focus").innerHTML, trace=node("trail").innerHTML;
  assert.ok(body.includes(r.job) && body.includes(r.title) && body.includes(r.message));
  assert.ok(trace.includes("第 "+api.data.sheet[r.job].row+" 行") && trace.includes("INVALID_ARGUMENTS"));
  assert.ok(!body.includes("undefined")&&!trace.includes("undefined"));
  assert.ok(body.includes("未发送"));
  for (const ref of r.refs) assert.ok(body.includes(ref));
}
hash("compare");assert.equal(node("compare").hidden,false);
hash("J02");assert.match(node("focus").innerHTML,/重复，已剔除/);
hash("J11");assert.match(node("focus").innerHTML,/J12/);
click("tour",{compare:"true"});
assert.equal(node("compare").hidden,false);
assert.equal(location.hash,"#compare");
for (const id of ["J01","J03","J07"]) assert.ok(node("compare").innerHTML.includes(id));
click("tour",{compareJob:"J07"});assert.equal(location.hash,"#J07");
click("proofTab");assert.equal(location.hash,"#results");
assert.equal(node("proof").hidden,false);
click("tour",{pick:"J14"});
assert.equal(node("proof").hidden,true);
click("review");assert.equal(node("modal").open,true);
const reason='=1+1,"<img src=bad>"', next="核对收款记录";
submit({label:"APPROVED",reason:" ",next});
assert.equal(api.edits.size,0);
assert.match(node("error").textContent,/理由/);
submit({label:"APPROVED",reason,next});
assert.equal(api.edits.size,1);
assert.equal(node("modal").open,false);
assert.ok(api.edits.get("J14").changed);
assert.ok(node("focus").innerHTML.includes("人工改判"));
assert.ok(node("focus").innerHTML.includes("&lt;img src=bad&gt;"));
assert.ok(!node("focus").innerHTML.includes("<img src=bad>"));
assert.ok(node("focus").innerHTML.includes(next));
assert.ok(node("focus").innerHTML.includes("审核中"));
assert.equal(JSON.stringify(api.data),base);
const jobs=scope=>api.exportRows(api.rows,api.edits,scope);
assert.equal(jobs("pending").length,11);
assert.equal(jobs("edit").length,1);
assert.equal(jobs("all").length,16);
const csv=api.makeCSV(jobs("edit"),api.data,api.edits);
click("export");
let copyValue="";
context.navigator={clipboard:{async writeText(s){copyValue=s;}}};
context.values={scope:"edit"};
await node("copyCSV").onclick();
assert.equal(copyValue,csv);
assert.equal(node("modal").open,false);
assert.equal(csv[0],"\ufeff");
assert.ok(csv.includes('"\u0027=1+1,""<img src=bad>"""'));
assert.ok(csv.includes('"100.00","100.00","0.00"'));
assert.ok(csv.includes('"审核中","已验收，待付款","已验收，待付款"'));
assert.equal(csv.split("\r\n").length,3);
for(const start of ["=","+","-","@","＝","＋","－","＠","\t =","\u200b+\n","\ufeff@","\u00a0-"]) {
  const escaped=api.csvCell(start+"test");
  assert.ok(escaped.startsWith('"\u0027'));
  assert.doesNotMatch(escaped,/[\r\n\t]/);
}
assert.equal(api.csvCell('a",b'),'"a"",b"');
hash("J05");click("review");submit({label:"SENT",reason:"两笔同币流水分别核对",next});
assert.equal(jobs("pending").length,12);
assert.equal(jobs("edit").length,2);
click("undo");assert.equal(api.edits.size,1);
click("reset");submit({});assert.equal(api.edits.size,0);
assert.equal(JSON.stringify(api.data),base);
node("query").value="not-a-real-id";events.get("query.input")();
assert.equal(node("trace").hidden,true);
click("reset-filter",{resetSearch:""});assert.equal(node("trace").hidden,false);
screen.matches=true;hash("J04");
assert.equal(node("queueBody").hidden,true);click("toggleList");assert.equal(node("queueBody").hidden,false);
click("entry",{job:"J14"});assert.equal(node("queueBody").hidden,true);
click("seeTrace");assert.equal(node("trace").open,true);
console.log("Studio checks passed: 16 cases, original XLSX and traces, comparisons, edits, reset, CSV, narrow-screen queue logic.");
