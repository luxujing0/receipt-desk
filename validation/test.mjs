// Offline assertions against the actual generated standalone document.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {runInNewContext} from "node:vm";

const read = name => readFileSync(new URL(name, import.meta.url));
const doc = read("report.html").toString();
const data = doc.match(/<script type="application\/json" id="evidence">([\s\S]*?)<\/script>/)[1];
const js = doc.match(/<script>([\s\S]*?)<\/script>/)[1];
assert.equal(js, read("report.js").toString());
const nodes = new Map([...doc.matchAll(/ id="([^"]+)"/g)].map(([,id]) => [id, {
  textContent:"", innerHTML:"", actions:{}, value:"",
  addEventListener(name,fn){this.actions[name]=fn;},
  setAttribute(name,val){this[name]=val;}, focus(){}, scrollIntoView(){}
}]));
const el=id=>nodes.get(id);
el("evidence").textContent=data;
const win={addEventListener(name,fn){this[name]=fn;}};
const ctx={document:{getElementById:el}, window:win, location:{hash:""}};
runInNewContext(js,ctx,{timeout:5000});
const checks=[
  {n:60, root:"../holdout/", miss:4, route:5, label:5, cases:["H01","H19","H31","H59"], recall:"76.47%", min:"1,746.00"},
  {n:48, root:"./", miss:2, route:2, label:4, cases:["V27","V39"], recall:"84.62%", min:"8,200"}
];
for(const [idx,set] of checks.entries()) {
  el(idx===0?"blind":"dev").actions.click();
  assert.ok(el("hero").innerHTML.includes(set.recall));
  assert.ok(el("totals").innerHTML.includes(set.min));
  assert.ok(el("tests").innerHTML.includes("逐单匹配金额"));
  assert.equal(el("tests").innerHTML.includes("≥ 85%"),idx===0);
  assert.equal(el("rows").innerHTML.match(/class="case"/g).length,set.miss);
  for(const key of set.cases) assert.ok(el("rows").innerHTML.includes('id="case-'+key+'"'));
  for(const filter of ["miss","route","label","all"]){
    el("filter").value=filter;el("filter").actions.change();
    assert.equal(el("rows").innerHTML.match(/class="case"/g).length,set[filter]??set.n);
  }
  assert.equal((el("rows").innerHTML.match(/\.\.\/batch\/example\.html#H[0-9]+/g)||[]).length,idx===0?60:0);
  const books=[...el("books").innerHTML.matchAll(/base64,([^"]+)"/g)];
  assert.equal(books.length,2);
  for(const [i,match] of books.entries()){
    const source=read(set.root+(i===0?"results":"revised")+"/receipt-desk.xlsx");
    assert.deepEqual(Buffer.from(match[1],"base64"),source);
    assert.equal(JSON.parse(data).sets[idx].versions[i].bookSha,createHash("sha256").update(source).digest("hex"));
  }
}
el("search").value="N31";el("search").actions.input();
assert.match(el("rows").innerHTML,/摘录不在通知中/);
el("search").value="<fake>";el("search").actions.input();
assert.match(el("rows").innerHTML,/没有记录/);
ctx.location.hash="#H59";win.hashchange();
assert.match(el("rows").innerHTML,/规则拦截/);
assert.match(el("rows").innerHTML,/560\.00/);
el("hero").actions.click({target:{closest:()=>({dataset:{open:"H19"}})}});
assert.match(el("rows").innerHTML,/通知漏判/);
el("clear").actions.click();
assert.equal(el("rows").innerHTML.match(/class="case"/g).length,60);
assert.ok(!doc.includes('<script src='));
console.log("Report checked: 108 orders, 4 exact workbook downloads, filters, evidence, links and failures.");
