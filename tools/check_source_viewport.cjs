"use strict";

// Local enlarged-document regression. The frame uses the real portable app,
// file input, transport, browser tab order and scroll behavior.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const [app, out] = process.argv.slice(2);
const file = name => path.join(out, name);
const sample = "Start-" + "1234567890".repeat(80) + "-End";
fs.mkdirSync(out);
fs.copyFileSync(app, file("Audit.html"));
fs.writeFileSync(file("sources.csv"), [
    "work_id,cost,currency,project_id,site_id,position_id,instance_id,revision,document_id,tag,Notes",
    "stock-001,74.0,kW,Station,North,M-102,SN-001,A0,Motor-001,M-102,Earlier",
    "stock-002,88.0,kW,Station,North,M-102,SN-002,A1,Motor-002,M-102," + sample,
].join("\n"));
fs.writeFileSync(file("teams.csv"),"assignment_id,work_id,contractor\n01,stock-001,North\n02,stock-002,North");
fs.writeFileSync(file("Handover.html"),'<!doctype html><script>'+
    'const nonce=location.hash.slice(7),{port1,port2}=new MessageChannel();let nav,link;'+
    'port1.onmessage=e=>{const {packet,anchors}=e.data;nav=e.ports[0];link={schema:"edwall.source.v1",'+
    'module:"Audit",packet:packet.sha256,position:2,tag:packet.payload.rows[1].id,anchor:anchors[1]};'+
    'port1.postMessage({type:"edwall.audit.receipt.v1",nonce,status:"received",count:packet.payload.rows.length,sha256:packet.sha256})};'+
    'function openRow(){const {port1,port2}=new MessageChannel();window.reply=null;window.back=false;'+
    'port1.onmessage=e=>{if(e.data.back)window.back=true;else window.reply=e.data};nav.postMessage(link,[port2]);}'+
    'opener.postMessage({type:"edwall.audit.ready.v1",nonce,comments:2,navigation:1},"*",[port2]);</script>');

const report = {cases:[],errors:[],requests:[]};
const settle = p => p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
async function geometry(p) {
    return p.evaluate(()=>{
        const d=document.querySelector("#source-fragment"), b=document.querySelector("#source-fragment-back");
        const region=document.querySelector("#fragment-content"), r=b.getBoundingClientRect();
        const frame=d.getBoundingClientRect(), visible=region.getBoundingClientRect();
        const hits=[];
        for(const [x,y] of [[.5,.5],[.18,.5],[.82,.5],[.5,.18],[.5,.82]]){
            const top=document.elementFromPoint(r.left+x*r.width,r.top+y*r.height);
            hits.push(b.contains(top));
        }
        return {focus:document.activeElement===b&&b.matches(":focus-visible"), hits,
            box:[r.left,r.top,r.width,r.height], bottom:r.bottom, label:b.innerText.trim(),
            height:innerHeight, width:innerWidth, zoom:getComputedStyle(document.documentElement).zoom,
            inside:frame.left>=0&&frame.right<=innerWidth&&frame.top>=0&&frame.bottom<=innerHeight,
            overflow:Math.max(d.scrollWidth-d.clientWidth,region.scrollWidth-region.clientWidth,b.scrollWidth-b.clientWidth),
            fixed:visible.bottom<=r.top,position:region.scrollTop, range:region.scrollHeight-region.clientHeight,
            appOverflow:document.documentElement.scrollWidth-innerWidth};
    });
}
function verify(state) {
    assert(state.label && state.hits.every(Boolean) && state.box[2]>=24 && state.box[3]>=24,JSON.stringify(state));
    assert(state.inside && state.fixed && state.overflow<=1 && state.bottom<=state.height,JSON.stringify(state));
}
async function check(p,h,options) {
    const {lang,ui,theme,width,zoom}=options;
    const key=[lang,ui,theme,width,zoom].join("-");
    const row={...options,key};
    report.cases.push(row);
    await p.setViewportSize({width,height:900});
    await p.evaluate(value=>document.documentElement.style.zoom=String(value),zoom);
    await settle(p);
    await h.evaluate(()=>openRow());
    await h.waitForFunction(()=>window.reply?.selected);
    await p.waitForSelector("#source-fragment[open]");
    await p.focus("#source-fragment-back");
    await p.keyboard.press("Shift+Tab");
    await p.keyboard.press("Tab");
    await settle(p);
    row.initial=await geometry(p);
    verify(row.initial);
    assert(row.initial.focus);
    const header=await p.innerText("#source-fragment");
    assert(header.includes("SN-002") && header.includes("Motor-002") && header.includes("sources.csv#B3"));
    assert(!/work_id|instance_id|sourceRevision|publication_sha256|SN-001/.test(header));
    fs.writeFileSync(file(key+".txt"),header);
    await p.screenshot({path:file(key+".png")});
    await p.keyboard.press("Shift+Tab");
    assert(await p.locator("#fragment-original summary").evaluate(el=>el===document.activeElement));
    await p.keyboard.press("Enter");
    await p.waitForSelector("#fragment-raw dd");
    const last=p.locator("#fragment-raw dd").last();
    assert.equal(await last.textContent(),sample);
    await p.keyboard.press("Shift+Tab");
    assert.equal(await p.evaluate(()=>document.activeElement.id),"fragment-content");
    await p.keyboard.press("End");
    await p.waitForFunction(()=>{
        const el=document.querySelector("#fragment-content");
        return Math.abs(el.scrollHeight-el.clientHeight-el.scrollTop)<=1;
    });
    row.end=await geometry(p);
    verify(row.end);
    assert(row.end.range>0 && await last.evaluate(el=>{
        const end=el.getBoundingClientRect().bottom;
        const region=document.querySelector("#fragment-content").getBoundingClientRect();
        return end>region.top && end<=region.bottom+1;
    }));
    await p.keyboard.press("Home");
    await p.waitForFunction(()=>document.querySelector("#fragment-content").scrollTop<1);
    row.start=await geometry(p);
    verify(row.start);
    assert(await p.locator("#fragment-title").evaluate(el=>{
        const top=el.getBoundingClientRect().top;
        return top>=document.querySelector("#fragment-content").getBoundingClientRect().top-1;
    }));
    await p.keyboard.press("Tab");
    await p.keyboard.press("Tab");
    await settle(p);
    row.final=await geometry(p);
    verify(row.final);
    // Expanding the original fields can grow a short dialog. Once expanded,
    // scrolling either way must never displace the return control.
    assert(row.final.focus);
    for (const state of [row.start, row.final])
        assert(state.box.every((value,i)=>Math.abs(value-row.end.box[i])<1));
    await p.keyboard.press(zoom===2 ? "Enter" : "Escape");
    await h.waitForFunction(()=>window.back);
    assert.equal(await p.inputValue("#key-filter"),"stock-001");
    assert.equal(await p.innerText("#register button[aria-pressed=true]"),"stock-001");
    assert.equal(await p.locator("#fragment-raw").textContent(),"");
    row.passed=true;
    console.log(key,"visible, original row completely scrollable, selection restored");
}

(async()=>{
    const browser=await chromium.launch({channel:"msedge",headless:true,
        args:["--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND"]});
    try {
        for (const lang of ["ru","en"]) for (const ui of ["atlas","eims"]) for (const theme of ["dark","light"]) {
            const context=await browser.newContext({offline:true,serviceWorkers:"block",viewport:{width:768,height:900}});
            context.setDefaultTimeout(7000);
            context.on("page",p=>p.on("pageerror",e=>report.errors.push(e.message)));
            context.on("request",r=>{if(!/^(file:|blob:)/.test(r.url()))report.requests.push(r.url());});
            await context.addInitScript(()=>addEventListener("DOMContentLoaded",()=>{
                document.documentElement.style.zoom="2";
            },{once:true}));
            const p=await context.newPage();
            try {
                await p.goto(pathToFileURL(file("Audit.html")).href+"?lang="+lang+"&ui="+ui+"&theme="+theme);
                await p.click("#workspace-reconciliation");
                assert.deepEqual(await p.evaluate(()=>[document.documentElement.lang,document.documentElement.dataset.interface,
                    document.documentElement.dataset.theme]),[lang,ui,theme]);
                await p.setInputFiles("#source",file("sources.csv"));
                await p.setInputFiles("#right",file("teams.csv"));
                await p.fill("#scope","Station");
                await p.fill("#asOf","2026-12-27T12:00:00Z");
                await p.press("#run","Enter");
                await p.check("#source-link-permission");
                await p.fill("#key-filter","stock-001");
                await p.click("#register button");
                const [h]=await Promise.all([p.waitForEvent("popup"),p.press("#handover-send","Enter")]);
                await h.waitForFunction(()=>!!link);
                for (const zoom of [2,1]) for (const width of [768,320,390,1024])
                    await check(p,h,{lang,ui,theme,width,zoom});
            } catch(e) {
                await p.screenshot({path:file("failure.png")});
                throw e;
            } finally {await context.close();}
        }
        assert.equal(report.cases.length,64);
        assert.deepEqual(report.errors,[]);
        assert.deepEqual(report.requests,[]);
    } finally {
        fs.writeFileSync(file("result.json"),JSON.stringify(report,null,2));
        await browser.close();
    }
})().catch(error=>{console.error(error);process.exitCode=1});
