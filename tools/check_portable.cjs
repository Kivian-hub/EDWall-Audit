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

// The reviewed values and a reconciliation may use different primary keys.
// Keep links for the actual tags, even when a Cyrillic look-alike key exists.
async function documentChecks() {
    const {webcrypto,createHash} = require("node:crypto");
    sandbox.crypto = webcrypto;
    sandbox.shaBytes = async b => createHash("sha256").update(b).digest("hex");
    const js = name => fs.readFileSync(path.resolve(__dirname, "../src",name),"utf8");
    for (const file of ["tectum/audit/web_assets/document-register.js","portable/document_links.js",
        "portable/handover_packet.js"]) vm.runInNewContext(js(file),sandbox);
    const L = sandbox.EDWallLinks;
    const root = L.add(L.empty("North"), {tag:"M-102",document:"Drawing.pdf",revision:"R2",
        module:"Audit",origin:"mention",page:2,fragment:"M-102",id:"drawing"});
    const reviewed = L.decide(root,"drawing","confirm",{module:"Audit",author:"Engineer",note:"On page 2"});
    const mixed = L.add(reviewed, {module:"Hub",origin:"manual",tag:"M-103",document:"Other.pdf"});
    const out = {...projection,profile,details:projection.reconciliation.contributions.map(row => {
        Object.assign(row,{source:"1",joined:"0",unit:"m",matches:0,distribution:"unassigned"});
        row.locators.push("Source.csv#A2");
        return {record:"source",unit:"m",amount:"1",distribution:"unassigned"};
    })};
    const files = [{name:"Source.csv"},{name:"Right.csv"}];
    const plain = await sandbox.buildHandoverPacket(out,files,["UNASSIGNED"],null);
    assert(!Object.hasOwn(plain.payload,"documentLinks"));
    const signed = await sandbox.buildHandoverPacket(out,files,["UNASSIGNED"],null,mixed);
    assert.equal(signed.payload.rows[1].id,"М-102");
    assert.equal(signed.payload.rows[1].tag,"M-102");
    assert.equal(signed.sha256,await sandbox.shaBytes(Buffer.from(JSON.stringify(signed.payload))));
    const links = await L.open(signed.payload.documentLinks);
    assert.equal(links.events.length,2);
    assert.equal(links.events.at(-1).action,"confirm");
    assert.equal(links.events[0].page,2);
    assert.equal(L.merge(links,links).events.length,2);
    assert.throws(()=>L.merge(links,L.empty("South")),/project/);
    signed.payload.documentLinks.registry.events[1].note = "Changed";
    await assert.rejects(L.open(signed.payload.documentLinks),/digest/);
    console.log("Document link transfer, scoped tags, history and checksums passed.");

    sandbox.TextDecoder = TextDecoder;
    vm.runInNewContext(js("tectum/audit/web_assets/pdf-review.js"),sandbox);
    const pdf = sandbox.EDWallPDF;
    const standard = {
        Manifest:[{table_name:"Manifest",package_id:"A",project_id:"North",revision:"R2"}],
        Classes:[{id:"pump",code:"PUMP",name:"Pump"}],
        ClassRules:[{class_id:"pump",role:"tag",dialect:"ECMAScript",match_mode:"full",
            case_sensitive:"true",expression:"^P-[0-9]{3}$"}]
    };
    const draft = pdf.scan({name:"Drawing.pdf",sha256:"c".repeat(64),origin:"Audit",standard,
        locations:[{page:1,text:"P-101 P-1O2"},{page:2,text:""}]});
    const doc = draft.documents[0];
    assert.equal(doc.items.length,2);
    assert.equal(doc.items[0].kind,"exact");
    assert.equal(doc.items[1].kind,"near");
    assert.equal(doc.unreadable.join(","),"2");
    const correction = {action:"correct",author:"Engineer",note:"Check the second digit",
        at:"2026-10-14T01:02:03Z",suggestion:"P-102"};
    assert.throws(()=>pdf.review(draft,0,1,{...correction,suggestion:"X-102"}),/correction/);
    const edited = pdf.review(draft,0,1,correction);
    const decision = pdf.review(edited,0,0,{...correction,action:"confirm",suggestion:""});
    const loaded = await pdf.unpack(await pdf.pack(decision));
    assert.equal(loaded.documents[0].items[1].tag,"P-1O2");
    assert.equal(loaded.documents[0].items[1].reviews[0].suggestion,"P-102");
    const mixedPage={page:1,text:"Р-101 P-1О2",boxes:[{at:0,length:5,box:[0.1,0.1,0.2,0.1]},
        {at:6,length:5,box:[0.5,0.1,0.2,0.1]}]};
    const readScan=locations=>pdf.scan({name:"Scan.pdf",sha256:"8".repeat(64),standard,project:"North",locations}).documents[0];
    const bilingual=readScan([mixedPage]);
    assert.equal(bilingual.items[0].tag,"P-101");
    assert.equal(bilingual.items[0].kind,"exact");
    assert.ok(bilingual.items[0].fragment.includes("Р-101"));
    assert.equal(bilingual.items[1].tag,"P-1O2");
    assert.equal(bilingual.items[1].kind,"near");
    assert.equal(bilingual.items[1].offset,6);
    assert.equal(bilingual.items[1].box[0],0.5);
    assert.equal(readScan([{page:1,text:"Р-101"}]).items[0].tag,"Р-101");
    const mixedStandard = {...standard,ClassRules:[{...standard.ClassRules[0],expression:"^PC-[0-9]{3}$"}]};
    const flagged = pdf.scan({name:"supplier.pdf",project:"North",sha256:"b".repeat(64),
        standard:mixedStandard,locations:[{page:1,text:"PС-101 PС-101",native:6,width:800,height:600,
            marks:[{at:0,length:6,x:120,y:80,width:80,height:16,ascent:.8,angle:0}],
            boxes:[{at:7,length:6,box:[.25,.5,.11,.05],turn:0,joined:false,score:94}]}]});
    const [layer,image] = flagged.documents[0].items;
    assert.equal(layer.tag,"PС-101");
    assert.equal(layer.bounds[0],.15);
    assert.equal(image.tag,"PC-101");
    assert.equal(image.literal,layer.tag);
    assert.match(pdf.csv(flagged,false),/Mixed Cyrillic and Latin/);
    assert.match(pdf.csv(flagged,true),/X 25\.00%/);
    assert.equal(pdf.accept(flagged,0,"Inspector","Batch").documents[0].items[1].reviews.length,0);
    const approved = {...correction,action:"confirm",suggestion:""};
    assert.throws(()=>pdf.review(flagged,0,1,approved),/pagesLeft/);
    const inspected = pdf.update(flagged,0,{seen:[1]});
    assert.equal(pdf.review(inspected,0,1,approved).documents[0].items[1].reviews.length,1);
    // OCR agreement is separate from an engineering decision. The fixture
    // injects readings at the raster boundary, without using a project mask.
    const lineRules = {...standard,ClassRules:[{...standard.ClassRules[0],expression:"^QZ-[0-9]{3}-[A-Z]{2}-[0-9]{2}$"}]};
    const first = "@3~W7-81~QY", proposed = "QZ-719-UV-33", other = "QZ-748-KB-66";
    const context = {fillRect(){},drawImage(){},translate(){},rotate(){}};
    sandbox.document = {createElement:()=>({getContext:()=>context})};
    sandbox.EDWallReadPDF = async()=>({image:{width:1200,height:620,close(){}},marks:[]});
    const simulate = async(initial, readings)=>{
        let n = 0;
        sandbox.EDWallOCR = async(bitmap,options)=>{
            if(options.single){
                const text=readings[n++];
                return text?[{text,confidence:91}]:[];
            }
            return bitmap.width===1200?[{text:initial,x:227,y:293,width:460,height:48,confidence:7}]:[];
        };
        const locations=await pdf.recognize(new Uint8Array([1]),[{page:1,text:""}]);
        return pdf.scan({name:"label.pdf",sha256:"d".repeat(64),standard:lineRules,locations});
    };
    const findings = state=>state.documents[0].items;
    assert.equal(findings(await simulate(first,[other,proposed,null])).length,0);
    assert.equal(findings(await simulate(first,[other,null,null])).length,0);
    assert.equal(findings(await simulate(first,["XX-888","XX-888"])).length,0);
    assert.equal(findings(await simulate(proposed,[other,other]))[0].tag,proposed);
    const reread=await simulate(first,[proposed,other,proposed]);
    assert.equal(findings(reread).length,1);
    assert.equal(findings(reread)[0].tag,proposed);
    assert.equal(findings(reread)[0].rescan.first,first);
    assert.equal(findings(reread)[0].recognition.score,7);
    assert.equal(findings(pdf.accept(reread,0,"Inspector","Batch"))[0].reviews.length,0);
    assert.throws(()=>pdf.review(reread,0,0,approved),/pagesLeft/);
    assert.equal(findings(pdf.review(pdf.update(reread,0,{seen:[1]}),0,0,approved))[0].reviews.length,1);
    // A word boundary in the middle of the designation is not a tag boundary.
    context.getImageData=(_x,_y,w,h)=>{
        const pixels=new Uint8ClampedArray(w*h*4).fill(255);
        pixels.fill(0,4*w*4,52*w*4);
        return {data:pixels};
    };
    const split=async gap=>{
        sandbox.EDWallOCR=async(bitmap,options)=>{
            if(options.single)return [{text:proposed,confidence:81}];
            return bitmap.width===1200?[
                {text:"QZ-7I9",x:130,y:182,width:230,height:48,confidence:2},
                {text:"~UV-33",x:360+gap,y:178,width:165,height:70,confidence:0}
            ]:[];
        };
        const locations=await pdf.recognize(new Uint8Array([1]),[{page:1,text:""}]);
        return pdf.scan({name:"pair.pdf",sha256:"e".repeat(64),standard:lineRules,locations});
    };
    const joined=findings(await split(18));
    assert.equal(joined.length,1);
    assert.equal(joined[0].tag,proposed);
    assert.equal(joined[0].box[1],182/620);
    assert.equal(joined[0].box[3],48/620);
    assert.ok(joined[0].recognition.joined);
    assert.equal(findings(await split(170)).length,0);
    delete sandbox.EDWallOCR;
    delete sandbox.EDWallReadPDF;
    delete sandbox.document;
    const register = L.merge(pdf.toLinks(draft,"Audit"),pdf.toLinks(loaded,"Audit"));
    assert.equal(register.events.length,3);
    assert.equal(register.events[0].module,"Audit");
    const mixedHistory = L.add(register,{module:"3D",origin:"mention",document:"Local.pdf",tag:"P-101"});
    await assert.rejects(L.seal(mixedHistory));
    assert.throws(()=>pdf.validate({...draft,documents:[{...draft.documents[0],origin:"3D"}]}));
    assert.equal(register.events[2].action,"confirm");
    assert.equal(register.events[2].module,"Audit");
    const captured = pdf.manual(loaded,0,2,[0.2,0.3,0.15,0.1],"P-105","^P-[0-9]{3}$");
    assert.equal(captured.documents[0].inspection.masks.length,1);
    const accepted = pdf.accept(captured,0,"Engineer","Checked");
    assert.equal(L.forHandover(pdf.toLinks(accepted,"Audit")).events.length,0);
    const info={reviewer:"Engineer",comment:"Sheet checked",at:correction.at};
    assert.throws(()=>pdf.update(accepted,0,info),/unfinished/);
    const checked=pdf.update(accepted,0,{...info,seen:[1,2]});
    assert.equal(L.rows(pdf.checkedRegistry(checked)).length,2);
    assert.throws(()=>pdf.review(checked,0,0,correction));
    console.log("PDF draft, class mask deviations, corrected name and shared review history passed.");
}
documentChecks().catch(error=>{ console.error(error); process.exitCode=1; });
