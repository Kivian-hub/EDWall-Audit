"use strict";
// Isolated component regression. No browser, HTTP calls, accounts or project data.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
function namedNode(tag, textContent=""){
  return {tag,textContent,children:[],isConnected:true,
    append(...items){this.children.push(...items);},
    setAttribute(key,value){this[key]=value;},
    replaceChildren(...items){this.children=items;}};
}
async function check(language){
  let denied=true;
  const row={record:{id:"Plant-EPC-0903",code:"09.03",sender:"R21",recipient:"R19",references:[],fields:[]},
    pending:["Plant-EPC-0902"]};
  const context=vm.createContext({
    namedNode,employeeTitle:String,session:{project:"Plant"},lastNotice:"UNRELATED",
    wfText:(en,ru)=>language==="ru"?ru:en,
    regButton:(text,work)=>({...namedNode("button",text),work}),
    document:{createTextNode:text=>namedNode("text",text)},
    api:async(_,body)=>{
      assert.equal(body.action,"list");
      if(denied)throw Error("ACCESS_DENIED");
      return {staff:"R21",rows:[row]};
    }
  });
  const file=path.resolve(__dirname,"../src/tectum/audit/web_assets/epc_dispatch.js");
  vm.runInContext(fs.readFileSync(file,"utf8"),context);
  const panel=context.epcDispatch();
  const reload=panel.children[0].work;
  const alert=panel.children.find(item=>item.role==="alert");
  const cards=panel.children.at(-1);
  await reload();
  assert.ok(alert.textContent);
  denied=false;
  await reload();
  assert.equal(alert.textContent,"");
  assert.equal(context.lastNotice,"UNRELATED");
  const fields=()=>cards.children[1].children;
  const canConfirm=()=>fields().some(n=>n.tag==="label");
  assert.ok(fields().some(n=>n.textContent.includes("Plant-EPC-0902")));
  assert.equal(canConfirm(),false);
  row.pending=[];
  await reload();
  assert.equal(canConfirm(),true);
  denied=true;
  await reload();
  assert.equal(cards.children.length,0);
  assert.ok(alert.textContent);
  denied=false;
  row.issued={actor:"R21",kind:"issue"};
  await reload();
  assert.equal(canConfirm(),false);
  assert.equal(alert.textContent,"");
}
Promise.all(["en","ru"].map(check)).catch(error=>{console.error(error);process.exitCode=1;});

// Read only the disposition supplied by the server. Never reuse arbitrary paths.
{
  const context=vm.createContext({});
  const file=path.resolve(__dirname,"../src/tectum/audit/web_assets/session_guard.js");
  vm.runInContext(fs.readFileSync(file,"utf8"),context);
  const name=value=>context.auditDownloadName('attachment; filename="'+value+'"');
  for(const value of ["Plant-A-EPC-0905-R00.json","Plant_2-EPC-0412-R00.json",
                      "source.bin","Agreed-data.zip","original.xlsx","selection.json","original"]) {
    assert.equal(name(value),value);
  }
  for(const value of ["../secret","bad/value","a\\b","a\r\nb","x-EPC-0905-R00.exe",
                      'file.json"; filename="second.json',"..","-file.json"]) {
    assert.throws(()=>name(value),/REQUEST_FAILED/);
  }
  assert.throws(()=>context.auditDownloadName(null),/REQUEST_FAILED/);
}
