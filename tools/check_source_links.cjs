"use strict";

// Offline consumer probe, separate from the actual Handover integration run.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const [app, sample, out] = process.argv.slice(2);
const file = name => path.join(out, name);
const input = name => path.join(sample, name);
fs.mkdirSync(out);
fs.copyFileSync(app, file("Audit.html"));
const errors = [], records = [];
const source = fs.readFileSync(input("sources.csv"), "utf8");
const earlier = fs.readFileSync(input("audit-review.json"), "utf8");
function receiver(support) {
    fs.writeFileSync(file("Handover.html"), `<!doctype html><title>Receiver probe</title><script>
    const nonce = location.hash.slice(7);
    const {port1, port2} = new MessageChannel();
    const audit = window.opener;
    const replies = [], refresh = [], controls = [];
    let link, nav;
    port1.onmessage = event => {
        const {packet, anchors} = event.data;
        window.sent = event.data;
        window.ports = event.ports.length;
        if (anchors) {
            nav = event.ports[0];
            nav.onmessage = e => refresh.push(e.data);
            link = {schema:"edwall.source.v1", module:"Audit", packet:packet.sha256, position:2,
                tag:packet.payload.rows[1].id, anchor:anchors[1]};
        }
        port1.postMessage({type:"edwall.audit.receipt.v1", nonce, sha256:packet.sha256,
            status:"received", count:packet.payload.rows.length});
    };
    function visit(request) {
        return new Promise(resolve => {
            const {port1,port2} = new MessageChannel();
            controls.push(port1);
            const timer=setTimeout(()=>resolve({timeout:true}),3000);
            port1.onmessage=e=>{clearTimeout(timer);replies.push(e.data);resolve(e.data)};
            nav.postMessage(request,[port2]);
        });
    }
    audit.postMessage({type:"edwall.audit.ready.v1", nonce, comments:2, navigation:${support}}, "*", [port2]);
    </script>`);
}
async function run(p, bytes = source) {
    await p.setInputFiles("#source", {name:"sources.csv", mimeType:"text/csv", buffer:Buffer.from(bytes)});
    await p.setInputFiles("#right", input("assignments.csv"));
    await p.fill("#scope", "Station");
    await p.fill("#asOf", "2026-12-27T12:00:00Z");
    await p.click("#run");
    await p.waitForSelector("#handover-send:enabled");
    assert.equal(await p.isChecked("#source-link-permission"), false);
    assert(!/R2/.test(await p.innerText("#profile-note")));
}
async function send(p, expected) {
    const [child] = await Promise.all([p.waitForEvent("popup"), p.click("#handover-send")]);
    await child.waitForFunction(() => !!window.sent);
    await p.waitForSelector("#handover-receipt:visible");
    assert.equal(await child.evaluate(() => window.ports), Number(expected));
    assert.equal(await child.evaluate(() => "anchors" in window.sent), expected);
    assert.equal(await child.evaluate(() => JSON.stringify(window.sent.packet)), earlier);
    return child;
}
async function capture(p, name) {
    const body = await p.innerText("body");
    fs.writeFileSync(file(name+".txt"), body);
    fs.writeFileSync(file(name+".html"), await p.content());
    await p.screenshot({path:file(name+".png"), fullPage:!await p.isVisible("#source-fragment")});
    assert(!/linkDenied|sourceLinkRows|linkMissing|edwall\.source|PS-01|sourceRevision|unknownError|inputError/.test(body),name);
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), name);
}
async function load(p, data) {
    const raw = typeof data === "string" ? data : JSON.stringify(data);
    await p.setInputFiles("#source-link-open", {name:"Audit.json", mimeType:"application/json", buffer:Buffer.from(raw)});
}
async function exported(p, button, name) {
    const [download] = await Promise.all([p.waitForEvent("download"),p.click(button)]);
    const dest = file(name + "-" + download.suggestedFilename());
    await download.saveAs(dest);
    return fs.readFileSync(dest,"utf8");
}
async function dialog(p, info) {
    await p.waitForSelector("#source-fragment[open]");
    assert.equal(await p.innerText("#fragment-values [data-selected] dd"), "88.0");
    const summary = await p.innerText("#fragment-summary");
    for (const key of ["stock-002","sources.csv#B3","SN-002","Motor-002","North","A1","M-102"])
        assert(summary.includes(key), summary);
    assert.equal(await p.innerText("#register button[aria-pressed=true]"), "stock-002");
    assert(!/work_id|requirement_id|publication_sha256|stage_id|project_id|[a-f0-9]{32}/.test(await p.innerText("#source-fragment")));
    await capture(p, info);
    await p.click("#fragment-original summary");
    await p.waitForSelector("#fragment-raw [data-selected]");
    assert.match(await p.innerText("#fragment-raw"), /publication_sha256/);
    assert.equal(await p.innerText("#fragment-raw [data-selected] dd"), "88.0");
    await p.click("#fragment-original summary");
    await p.waitForFunction(() => !document.querySelector("#fragment-raw").childElementCount);
}
async function cancellation(p, h, link, anchors) {
    const first = {...link, position:1, tag:"stock-001", anchor:anchors[0]};
    // Delay only the next physical source read. The real reader still runs.
    await p.evaluate(() => {
        const original = File.prototype.arrayBuffer;
        const input = document.querySelector("#source").files[0];
        input.arrayBuffer = async () => {
            delete input.arrayBuffer;
            await new Promise(resolve => { window.resumeRead = resolve; });
            return original.call(input);
        };
    });
    await h.evaluate(data => { void visit(data); },first);
    await p.waitForFunction(()=>!!window.resumeRead);
    const replace = () => h.evaluate(async data => {
        const prior = controls.at(-1);
        const next = visit(data);
        setTimeout(() => prior.postMessage({cancel:true}),10);
        return next;
    },link);
    assert.deepEqual(await replace(), {selected:true});
    await p.evaluate(()=>window.resumeRead());
    assert.match(await p.innerText("#fragment-summary"), /SN-002/);
    const cancel = async () => {
        await h.evaluate(()=>controls.at(-1).postMessage({cancel:true}));
        await p.waitForFunction(()=> !document.querySelector("#source-fragment").open &&
            !document.querySelector("#fragment-values").childElementCount &&
            document.querySelector("#key-filter").value === "stock-003");
        assert.equal(await p.innerText("#register button[aria-pressed=true]"),"stock-003");
    };
    await cancel();
    assert.deepEqual(await h.evaluate(data=>visit(data),first), {selected:true});
    assert.match(await p.innerText("#fragment-summary"), /SN-001/);
    assert.deepEqual(await replace(), {selected:true});
    assert.match(await p.innerText("#fragment-summary"), /SN-002/);
    await cancel();
    assert.equal(await h.evaluate(()=>replies.filter(value=>value.back).length),0);
}
async function scenario(p, name, lang) {
    await run(p);
    receiver(1);
    const disabled = await send(p,false);
    await disabled.close();
    await p.check("#source-link-permission");
    receiver(0);
    const old = await send(p,false);
    await old.close();
    receiver(1);
    const h = await send(p,true);
    const anchors = await h.evaluate(() => window.sent.anchors);
    assert.equal(anchors.length,4);
    assert.equal(anchors[3],null);
    assert.equal(anchors[0].standard,null);
    assert.equal(anchors[1].standard.revision,"R1");
    assert.equal(anchors[2].standard,null);
    const link = await h.evaluate(() => link);
    fs.writeFileSync(file(name+"-link.json"), JSON.stringify(link));
    const visit = request => h.evaluate(r => visit(r), request);
    const anchor = link.anchor;
    for (const [reason, patch] of [["project",{project:"other"}],["project",{site:"South"}],
        ["missing",{position:"M-103"}],["missing",{instance:"SN-001"}],["missing",{tag:"M-103"}],
        ["revision",{revision:"A0"}],["document",{document:"Motor-001"}],["document",{cell:"sources.csv#B2"}],
        ["document",{source:"a".repeat(64)}],["revision",{standard:{...anchor.standard, revision:"R2"}}],
        ["missing",{standard:{...anchor.standard,propertyId:"none"}}],["missing",{unexpected:true}]]) {
        const bad = {...link,anchor:{...anchor,...patch}};
        assert.deepEqual(await visit(bad), {selected:false,reason});
        assert(!await p.isVisible("#source-fragment"));
    }
    for(const patch of [{position:4},{position:1},{position:"2"},{tag:"M-102"},{module:"Hub"},{extra:true}])
        assert.deepEqual(await visit({...link,...patch}),{selected:false,reason:"missing"});
    assert.deepEqual(await visit({...link,packet:"a".repeat(64)}),{selected:false,reason:"document"});
    assert.deepEqual(await visit({...link,module:"Standard"}), {selected:true});
    assert(!await p.isVisible("#source-fragment"));
    await p.fill("#key-filter","stock-003");
    await p.click("#register button");
    await capture(p,name+"-before");
    await cancellation(p,h,link,anchors);
    for (const mode of ["key","button"]) {
        assert.deepEqual(await visit(link), {selected:true});
        await dialog(p,name+"-"+mode);
        assert.deepEqual(await visit(link),{selected:false,reason:"unavailable"});
        if(mode==="key") await p.keyboard.press("Escape");
        else await p.click("#source-fragment-back");
        await h.waitForFunction(count => replies.filter(x => x.back).length === count, mode==="key" ? 1 : 2);
        assert.equal(await p.inputValue("#key-filter"), "stock-003");
        assert.equal(await p.innerText("#register button[aria-pressed=true]"),"stock-003");
    }
    assert.equal(await exported(p,"#handover-save",name),earlier);
    await p.click("#result-files summary");
    const result = JSON.parse(await exported(p,"#save-report",name));
    assert(!JSON.stringify(result).includes("SN-002"));
    const review = await exported(p,"#save-review",name);
    assert(!/SN-002|PS-01|linkMissing|sourceLink|A02-path-1/.test(review));
    assert(review.includes("stock-002"));
    await p.uncheck("#source-link-permission");
    await h.waitForFunction(() => refresh[0]?.revoke === "denied");
    await capture(p,name+"-denied");
    await h.close();
    await p.reload();
    await run(p);
    await p.check("#source-link-permission");
    await load(p, link);
    await dialog(p,name+"-file");
    await p.click("#source-fragment-back");
    await p.waitForSelector("#source-fragment:not([open])",{state:"attached"});
    const bad = { ...link, anchor:{...anchor,revision:"A2"} };
    await load(p,bad);
    await p.waitForFunction(() => document.querySelector("#source-link-status").textContent.length > 1);
    assert.match(await p.innerText("#source-link-status"),lang==="ru"?/Редакция/:/revision/);
    await capture(p,name+"-wrong-revision");
    await load(p,JSON.stringify(link).replace('{"schema"','{"schema":"extra","schema"'));
    await p.waitForFunction(() => /строке|row/.test(document.querySelector("#source-link-status").textContent));
    assert(!await p.isVisible("#source-fragment"));
    await run(p, source.replace("88.0","89.0"));
    await p.check("#source-link-permission");
    await load(p,link);
    await p.waitForFunction(() => /Документ|document/.test(document.querySelector("#source-link-status").textContent));
    assert(!await p.isVisible("#source-fragment"));
    await capture(p,name+"-wrong-source");
    await run(p);
    await p.check("#source-link-permission");
    const session = await send(p,true);
    await p.fill("#scope","Other");
    await session.waitForFunction(() => refresh[0]?.revoke==="project");
    assert.equal(await p.innerText("#fragment-values"),"");
    assert(!await p.isVisible("#source-link-panel"));
    await session.close();
    records.push({name, lang, packet:link.packet, selected:anchor.cell});
    console.log(name, "passed");
}
(async () => {
    const browser = await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking"]});
    try {
        for (const lang of ["en","ru"]) for (const [ui,theme,width] of [
            ["studio","light",1440],["studio","light",1024],["studio","dark",720],["studio","dark",800]]) {
            const name = [lang,ui,theme,width].join("-");
            const context = await browser.newContext({viewport:{width,height:900}, deviceScaleFactor:width===720 ? 2 : 1});
            context.setDefaultTimeout(6000);
            await context.route("**/*", route => {
                const url = route.request().url();
                if (/^(file:|blob:)/.test(url)) return route.continue();
                errors.push(url);
                return route.abort();
            });
            context.on("page",p=>p.on("pageerror",error=>{errors.push(error.message);console.error(error);}));
            const p=await context.newPage();
            await p.goto(pathToFileURL(file("Audit.html")).href+"?lang="+lang+"&theme="+theme+"&ui="+ui);
            await p.click("#workspace-reconciliation");
            try { await scenario(p,name,lang); }
            catch(error) { await capture(p,name+"-error"); throw error; }
            await context.close();
        }
        assert.deepEqual(errors,[]);
    } finally {
        fs.writeFileSync(file("results.json"),JSON.stringify({records,errors},null,2));
        await browser.close();
    }
})().catch(error=>{console.error(error);process.exitCode=1;});
