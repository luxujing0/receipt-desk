import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";
const html=readFileSync(new URL("index.html",import.meta.url),"utf8");
const script=id=>html.split('id="'+id+'">')[1].split("</script>")[0];
const els={};
function element(id){
  return els[id]??={id,innerHTML:"",textContent:"",dataset:{},focus(){},scrollIntoView(){},
    closest(){return this},showModal(){this.open=true},close(){this.open=false},
    addEventListener(name,fn){this[name]=fn}};
}
const document=element("document"),window=element("window"),location={hash:"#H19"};
document.getElementById=element;
element("cases").textContent=script("cases");
element("feedback").textContent=script("feedback");
const context=vm.createContext({document,window,location,history:{replaceState(a,b,h){location.hash=h}},setTimeout(){},clearTimeout(){}});
const run=s=>vm.runInContext(s,context);
run(script("app"));
const click=id=>document.click({target:element(id)});
const go=hash=>{location.hash=hash;window.hashchange()};
const choose=value=>els.decision.change({target:{name:"verdict",value}});
const note=value=>els.decision.input({target:{id:"note",value}});
const data=run("JSON.stringify(cases)");
assert.equal(run("current"),1);
assert.match(els.evidence.innerHTML,/198\.00/);
assert.doesNotMatch(els.decision.innerHTML,/预设处理/);
go("#summary");
assert.equal(location.hash,"#H01");
assert.equal(els.summary.hidden,true);
choose("MATCH");note(' \u200b\ufeff=1+1,"x"\n<script>');
go("#H28");go("#H01");
assert.match(els.decision.innerHTML,/checked/);
click("submit");
assert.match(els.decision.innerHTML,/与预设一致/);
assert.match(els.decision.innerHTML,/&lt;script&gt;/);
choose("REVIEW");run("record(cases[0])");
assert.equal(run("decisions.get('H01').value"),"MATCH");
const partial=run("csv()");
element("csvText").select=()=>{};
click("copyCSV");
assert.equal(els.copyPanel.open,true);
assert.equal(els.csvText.value,partial);
click("closeCopy");
assert.equal(els.csvText.value,"");
assert.equal(partial[0],"\ufeff");
assert.equal(partial.trim().split("\r\n").length,2);
assert.ok(partial.includes("'"+"\u200b\ufeff=1+1,"+'""x""'));
assert.doesNotMatch(partial,/H19|H21|H24|H28|H31|H59/);
for(const c of "=+-@＝＋－＠")assert.ok(run("csvCell("+JSON.stringify("\t\u200b "+c)+")").startsWith('"\''));
click("restart");click("cancel");assert.equal(run("decisions.size"),1);
for(const [mode,count,missing,extra,usd] of [["truth",7,0,0,0],["MATCH",4,0,78000,6400],["REVIEW",3,174600,0,0]]){
  click("restart");click("resetConfirm");
  assert.equal(run("decisions.size+drafts.size"),0);
  assert.equal(els.summary.innerHTML,"");
  for(let i=0;i<7;i++){
    assert.doesNotMatch(els.decision.innerHTML,/预设处理/);
    choose(mode==="truth"?run("feedback().answers[cases[current].job].state"):mode);
    click("submit");assert.match(els.decision.innerHTML,/预设处理/);
    assert.equal(els.summary.hidden,true);
    click("next");
  }
  assert.equal(location.hash,"#summary");
  assert.ok(els.summary.innerHTML.includes(count+" 笔与预设一致"));
  const rows=run("summarize(cases,decisions,feedback()).amounts");
  assert.equal(rows.CNY.missed,missing);
  assert.equal(rows.CNY.extra,extra);
  assert.equal(rows.USD.extra,usd);
  assert.equal(rows.CNY.correct,174600-missing);
  assert.equal(rows.CNY.original,134500);
  assert.equal(rows.CNY.expected,309100);
  assert.equal(run("JSON.stringify(cases)"),data);
  assert.equal(run("csv()").trim().split("\r\n").length,8);
  go("#H59");assert.match(els.decision.innerHTML,/已保留第一判断/);
  click("showSummary");assert.equal(els.summary.hidden,false);
}
assert.doesNotMatch(html,/<(?:img|script|link)[^>]+(?:src|href)="https?:|fetch\(|localStorage|C:\\Users|@gmail\.com/i);
console.log("OK: blind review, drafts, lock, reset, partial CSV, escaping, three full runs, immutable evidence.");
