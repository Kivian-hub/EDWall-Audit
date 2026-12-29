// Offline rule checks without a browser or an installed server.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = ["decimal.js", "standard_check.js", "standard_links.js"]
    .map(name => fs.readFileSync(path.join(__dirname, "../src/portable", name), "utf8")).join("\n");
const {issue, matches, evaluate, parse} = vm.runInNewContext(source + "\nStandardCheck;", {columnLabel:i=>"ABCDE"[i]});
const rule = {code:"POWER", classId:"pump", stage:"design", state:"required",
    kind:"decimal", low:"0", high:"5.1", unit:"kW"};
for (const [value,unit,status] of [
    ["5,1","kW","ok"], ["5.100000000001","kW","above"], ["-0.01","kW","below"],
    ["","kW","missing"], ["2","W","badUnit"], ["5000","W","badUnit"], ["2","","badUnit"], ["2 ","kW","spacing"], ["5e1","kW","notNumeric"]
]) assert.equal(issue(rule,value,unit),status);
assert.equal(issue({...rule,state:"optional"},"",""),"skip");
assert.equal(issue({...rule,state:"notApplicable"},"2","kW"),"inapplicable");
assert.equal(issue({...rule,kind:"document"},"Data.pdf",""),"evidence");
assert.equal(issue({...rule,kind:"list",unit:null,list:new Set(["X"])},"Y",""),"badList");
assert.equal(issue({...rule,unsupported:true},"2","kW"),"manual");
const mask={dialect:"ECMAScript",match_mode:"full",expression:"^P-[0-9]{3}$"};
assert.equal(matches(mask,"P-001"),true);
assert.equal(matches(mask,"P-01"),false);
assert.equal(matches({...mask,expression:"^.*$"},"P-01"),null);
const columns=["Tag","Class","Value","Unit"];
const mapping={tag:"Tag",cls:"Class",fields:{POWER:"Value"},units:{POWER:"Unit"}};
const pub={classes:new Map([["pump",{id:"pump",code:"PUMP",name:"Pump"}]]),
    rules:[rule],masks:new Map([["pump",[mask]]])};
const table={columns,name:"Incoming.csv",rows:[
    ["P-001","PUMP","4","kW"],["P-001","PUMP","9","kW"],["P-003","Unknown","2","W"],["P-004","PUMP","",""]
].map((values,i)=>({index:i+2,cells:new Map(columns.map((k,j)=>[k,{value:values[j]}]))}))};
const before=JSON.stringify(table.rows.map(r=>[...r.cells]));
const rows=evaluate(pub,table,"design",mapping);
assert.deepEqual(Array.from(rows,r=>r.status),["duplicate","ok","duplicate","above","unknownClass","missing"]);
assert.equal(rows[3].cell,"C3");
function checkName(value, masks, numeric = false) {
    const cells = new Map(table.rows[0].cells);
    cells.set("Tag", {value, numeric});
    const publication = {...pub, masks: new Map(masks.length ? [["pump", masks]] : [])};
    const findings = evaluate(publication, {...table, rows:[{index:6,cells}]}, "design", mapping);
    const tag = findings.find(row=>row.property==="Tag");
    if (tag) assert.equal(tag.cell,"A6");
    return tag?.status;
}
const unsupported = {...mask,expression:"^.*$"};
assert.equal(checkName("P-001", [unsupported,mask]), undefined);
assert.equal(checkName("X-001", [mask]), "badTag");
assert.equal(checkName("X-001", [mask,unsupported]), "manual");
assert.equal(checkName("X-001", []), undefined);
assert.equal(checkName("", []), "missing");
assert.equal(checkName("P-001 ", []), "spacing");
assert.equal(checkName("1", [], true), "numericId");
assert.equal(before,JSON.stringify(table.rows.map(r=>[...r.cells])));
assert.throws(()=>evaluate(pub,table,"design",{...mapping,units:{POWER:"Value"}}),/badMapping/);
assert.throws(()=>parse({Manifest:[]}),/badStandard/);
console.log("Published requirements, exact bounds, missing data, units, masks, mapping and source cells checked.");

const linked = vm.runInNewContext(source + "\ncheckLinkedRegister;", {columnLabel:i=>"ABCDE"[i]});
const config = {tag:"Tag",field:"Value",unit:"Unit",property:"POWER",equipmentClass:"pump"};
const ref = {name:"Schedule.csv",columns,rows:table.rows};
const result = linked(table,mapping,ref,config,pub.classes,30);
assert.deepEqual(Array.from(result, r=>r.status), ["manyReferences","manyReferences","differentClass","linkedUnit"]);
const other = {...table,rows:[table.rows[0]]};
const eq = {...table,rows:[{index:2,cells:new Map([["Tag",{value:"P-001"}],
    ["Value",{value:"4.000"}],["Unit",{value:"kW"}]])}]};
assert.equal(linked(other,mapping,eq,config,pub.classes,1)[0].status,"ok");
eq.rows[0].cells.get("Value").value="4.1";
assert.equal(linked(other,mapping,eq,config,pub.classes,1)[0].status,"linkedValue");
eq.rows[0].cells.get("Unit").value="W";
assert.equal(linked(other,mapping,eq,config,pub.classes,1)[0].status,"linkedUnit");
eq.rows[0].cells.get("Tag").value="P-055";
assert.equal(linked(other,mapping,eq,config,pub.classes,1)[0].status,"noReference");
assert.throws(()=>linked(other,mapping,eq,config,pub.classes,0),/tooLarge/);
