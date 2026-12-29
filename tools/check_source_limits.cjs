"use strict";
// Generate the exact UTF-8 catalog boundary independently of the worker.
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const [app, out] = process.argv.slice(2);
const file = name => path.join(out, name);
fs.mkdirSync(out);
fs.copyFileSync(app,file("Audit.html"));
const count = 10000, cap = 32 * 1024 * 1024, scope = "Station", asOf = "2026-12-27T12:00:00Z";
const fill = "\\".repeat(240);
const size = item => Buffer.byteLength(JSON.stringify(item));
const id = n => "row-" + n;
function estimate(project,n) {
    return size(id(n)) + size({project,site:fill,position:fill,instance:fill,revision:fill,document:fill,
        tag:fill,cell:"data.csv#B"+(n+2),source:"0".repeat(64),standard:null}) + (n>0 ? 2 : 0);
}
function prepare(extra) {
    const header = size({schema:"edwall.handover.catalog.v2", scope, asOf, sha256:"0".repeat(64),
        tags:[], anchors:[]});
    let bytes = header;
    for (let n=0;n<count;n++) bytes += estimate("", n);
    const more = cap + extra - bytes;
    const base = Math.floor(more / count);
    assert(base > 1 && base < 478);
    const data = ["work_id,cost,currency,project_id,site_id,position_id,instance_id,revision,document_id,tag"];
    const to = ["assignment_id,work_id,contractor"];
    bytes = header;
    for (let n=0;n<count;n++) {
        const width = base + Number(n < more % count);
        const project = "\\".repeat(Math.floor(width / 2)) + "a".repeat(width%2);
        data.push([id(n),"1","kW",project,fill,fill,fill,fill,fill,fill].join(","));
        to.push(["t-"+n,id(n),"A"].join(","));
        bytes += estimate(project,n);
    }
    assert.equal(bytes,cap+extra);
    fs.writeFileSync(file("data.csv"),data.join("\n"));
    fs.writeFileSync(file("assign.csv"),to.join("\n"));
    console.log("Expected catalog", bytes, "source",fs.statSync(file("data.csv")).size,"bytes");
}
fs.writeFileSync(file("Handover.html"),'<!doctype html><script>'+
    'const nonce=location.hash.slice(7),{port1,port2}=new MessageChannel();'+
    'port1.onmessage=event=>{const {packet,anchors}=event.data;const {scope,asOf,rows}=packet.payload;'+
    'const tags=rows.map(r=>r.id);window.result={ports:event.ports.length,count:rows.length,bytes:anchors?'+
    'new TextEncoder().encode(JSON.stringify({schema:"edwall.handover.catalog.v2",scope,asOf,sha256:packet.sha256,tags,anchors})).length:0};'+
    'port1.postMessage({type:"edwall.audit.receipt.v1",nonce,status:"received",count:rows.length,sha256:packet.sha256});};'+
    'opener.postMessage({type:"edwall.audit.ready.v1",nonce,comments:2,navigation:1},"*",[port2]);</script>');
(async()=>{
    const browser = await chromium.launch({channel:"msedge",args:["--disable-background-networking"]});
    const errors=[];
    try {
        for (const extra of [0,1]) {
            prepare(extra);
            const context=await browser.newContext({offline:true,serviceWorkers:"block"});
            context.on("request",r=>{if(/^https?:/.test(r.url()))errors.push(r.url());});
            context.on("page",p=>p.on("pageerror",e=>errors.push(e.message)));
            const p=await context.newPage();
            await p.goto(pathToFileURL(file("Audit.html")).href);
            await p.click("#workspace-reconciliation");
            await p.setInputFiles("#source",file("data.csv"));
            await p.setInputFiles("#right",file("assign.csv"));
            await p.fill("#scope",scope);
            await p.fill("#asOf",asOf);
            await p.click("#run");
            await p.waitForSelector("#handover-send:enabled");
            await p.check("#source-link-permission");
            assert.equal(await p.isDisabled("#handover-send"),Boolean(extra));
            if(extra) {
                for(const lang of ["en","ru"]) {
                    await p.selectOption("#lang",lang);
                    const status = await p.innerText("#source-link-status");
                    assert.match(status,lang==="ru"?/32 МиБ/:/32 MiB/);
                    await p.locator("#source-link-panel").screenshot({path:file(lang+".png")});
                    fs.writeFileSync(file(lang+".txt"),await p.innerText("#source-link-panel"));
                }
                await p.uncheck("#source-link-permission");
            }
            const [receiver] = await Promise.all([p.waitForEvent("popup"),p.click("#handover-send")]);
            await receiver.waitForFunction(()=>window.result);
            const actual = await receiver.evaluate(()=>window.result);
            console.log("Delivered",actual);
            assert.deepEqual(actual,{count,bytes:extra?0:cap,ports:extra?0:1});
            await p.waitForSelector("#handover-receipt:visible");
            await context.close();
        }
        assert.deepEqual(errors,[]);
    } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
