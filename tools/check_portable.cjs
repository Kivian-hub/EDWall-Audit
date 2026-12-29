// Calendar checks use the same code in the UI and the calculation worker.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const core = fs.readFileSync(path.resolve(__dirname, "../src/portable/reconciliation.js"), "utf8");
const sandbox = {};
vm.runInNewContext(core, sandbox);
for (const value of ["2026-02-28T23:59:59Z", "2024-02-28T00:00:00Z",
    "2024-02-29T00:00:00Z", "2000-02-29T12:00:00Z", "2027-01-01T00:00:00Z",
    "2027-01-01T12:00:00.000Z", "2028-02-29T23:59:59.999Z"]) {
    assert.equal(sandbox.validAuditUtc(value), true, value);
}
for (const value of ["2026-02-29T12:00:00Z", "2026-02-30T12:00:00Z", "2024-02-30T12:00:00Z",
    "2100-02-29T12:00:00Z", "2026-04-31T12:00:00Z", "2026-01-01T24:00:00Z",
    "2026-01-01T12:00:00+03:00", "2026-02-29T12:00:00.010Z", "2026-01-01T12:00:00.1Z", "0000-06-01T12:00:00Z", "", null, 0]) {
    assert.equal(sandbox.validAuditUtc(value), false, String(value));
    assert.throws(() => sandbox.reconciliationSteps({}, {}, [], "PS-01", value).next(), /INVALID_SCOPE_OR_DATE/);
}
console.log("Portable UTC checks passed.");

for (const name of ["csv.js", "mapping.js"])
    vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, "../src/portable", name), "utf8"), sandbox);
const ref = {version:"R1", path:"Orders.csv", sha256:"a".repeat(64)};
const profile = {allocation:"single", grain:["id"], measure:"amount", measureKind:"sum", profileId:"Orders",
    rounding:"HALF_EVEN", scale:2, sourceRef:ref, unitField:"currency", version:"1.0.0",
    steps:[{filters:[], join:"inner", keyTypes:[{left:"text", right:"text"}], leftKey:["id"], maxMatches:1,
        minMatches:1, recipientKey:["team"], rightKey:["id"], rightRef:ref, rightRowKey:["team"]}]};
function input(text) {
    const delimiter = sandbox.csvDelimiter(text);
    const [columns, ...records] = sandbox.csvRecords(text, true, delimiter);
    return {...ref, delimiter, columns, rows: records.map(values => ({
        cells:new Map(columns.map((key,i)=>[key,{value:values[i]}]))
    }))};
}
for(const separator of [",",";","\t"]){
    const orders = input([["id",'"Supplier; note, text"',"amount","currency"],["00000000000000000123",'"one\ntwo"',"1.005","USD"]]
        .map(row=>row.join(separator)).join("\r\n"));
    const team = input("id,team\n00000000000000000123,Engineers");
    const {schema, changes, blocked} = sandbox.inputMapping(profile,[orders,team]);
    assert(!blocked && sandbox.validateInputSchema(schema,2));
    assert.equal(schema[0].delimiter,separator);
    assert.equal(schema[0].columns[0].examples[0],"00000000000000000123");
    assert.equal(changes[0].unused[0],"Supplier; note, text");
    const changed = sandbox.inputMapping(profile,[input("id,currency,new\n1,USD,x"),team],{},schema);
    assert(changed.blocked && changed.changes[0].required.includes("amount"));
    assert(changed.changes[0].added.includes("new"));
    assert.equal(changed.changes[0].delimiterChanged,separator!==",");
    assert(sandbox.inputMapping(profile,[{...orders,sha256:"b".repeat(64)},team],{},schema).blocked);
}
console.log("Portable column checks passed.");

vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, "../src/portable/decimal.js"), "utf8"), sandbox);
for (const value of ["1".repeat(29), "1.1234567890123"]) {
    assert.throws(() => sandbox.measure({value,address:"B2"}), /NUMERIC_LIMIT · B2/);
}
assert.throws(() => sandbox.measure({value:"1e4",address:"B2"}), /INVALID_MEASURE · B2/);
for (const [value,rounded,remainder] of [["-0.00","-0.00","-0.00"], ["-0.01","-0.00","-0.01"],
                                       ["-0.02","-0.01","0.00"], ["0.01","0.00","0.01"]]) {
    const paths = [{id:"0007"},{id:"7"}];
    const parts = new Map(paths.map(({id}) => [id, ["0.5"]]));
    const amount = sandbox.measure({value,address:"B2"});
    assert.equal(sandbox.allocateSplit(paths,parts,amount,2),remainder);
    assert(paths.every(row => row.allocation.roundedAmount === rounded));
}
console.log("Portable precision and signed half-even checks passed.");

// Match the entire UTF-8 catalog, including escaping, commas, and null
// placeholders for incomplete rows. The worker enforces the cap before posting.
sandbox.TextEncoder = TextEncoder;
vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, "../src/portable/source_anchor.js"), "utf8"), sandbox);
const columns = ["project_id","site_id","position_id","instance_id","revision","document_id","tag","cost"];
const createRow = (id, cells) => ({cells:new Map(columns.map((column, i) => [
    column, {value:cells[i],address:"Sources.csv#" + String.fromCharCode(65+i) + id}]))});
const base = ["North", "Площадка №1", "M-102", "002", "A1", "Document", "M-102", "88.0"];
const sourceTable = {sha256:ref.sha256, columns, rows:[createRow(2,base),createRow(3,base),createRow(4,base)]};
sourceTable.rows[0].cells.get("revision").value = "";
sourceTable.rows[1].cells.get("instance_id").numeric = true;
const result = () => ({profile:{measure:"cost"},reconciliation:{meta:{scope:"North",asOf:"2026-12-27T00:00:00Z"},
    contributions:[{id:'1"2',locators:["Sources.csv#H2"]},{id:"М-102",locators:["Sources.csv#H4"]}]}});
const projection = result();
sandbox.collectSourceAnchors(sourceTable,projection);
assert.equal(projection.sourceAnchors[0],null);
assert.equal(projection.sourceAnchors[1].instance,"002");
assert.equal(sandbox.auditSourceAnchor(sourceTable.rows[1],"Sources.csv#H3",ref.sha256),null);
for (const char of ["\0","\n","\x7f","\x80","\x9f"]) assert.equal(sandbox.sourceLinkField("M"+char+"102"),false);
assert.equal(sandbox.sourceLinkField("a".repeat(240)),true);
assert.equal(sandbox.sourceLinkField("a".repeat(241)),false);
const body = {schema:"edwall.handover.catalog.v2", ...projection.reconciliation.meta, sha256:"0".repeat(64),
    tags:projection.reconciliation.contributions.map(item=>item.id),anchors:projection.sourceAnchors};
const bytes = Buffer.byteLength(JSON.stringify(body));
for (const cap of [bytes-1,bytes,bytes+1]) {
    const output = result();
    sandbox.collectSourceAnchors(sourceTable,output,cap);
    assert.equal(Boolean(output.sourceAnchors), cap>=bytes);
    assert.equal(output.sourceLinkIssue,cap<bytes ? "sourceLinkSize" : undefined);
}
console.log("Portable source fields, exclusions, controls and catalog byte boundary passed.",bytes);
