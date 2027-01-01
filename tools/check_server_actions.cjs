"use strict";
// Local exercise for the public Audit workspace. Keep responses and downloaded bytes separate.
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const [origin, folder, language, orphan] = process.argv.slice(2);
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
const ru = language === "ru";
const file = name => path.join(folder,name);
const write = (name, data) => fs.writeFileSync(file(name),JSON.stringify(data,null,2),{flag:"wx"});
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const read = name => fs.readFileSync(file(name));
const actions = [], requests = [], errors = [], keys = [], losses = [];
const wire = [];
let page, label;
const job = "/api/jobs/{id}", issues = "/api/issues", sources = "/api/sources", templates = "/api/templates";
const visible = sel => page.locator(sel).first().waitFor({state:"visible"});
const box = sel => page.locator(sel).first();
const contents = sel => box(sel).innerText();
const enter = (sel, key="Enter") => press(box(sel),key);
const same = (expected, actual) => {
    assert.notEqual(expected,undefined);
    assert.deepEqual(actual,expected);
    return [expected,actual];
};
async function press(item, key="Enter") {
    await item.waitFor({state:"visible"});
    const trail=[];
    // Move through the actual tab sequence. Do not activate controls with script.
    for(let i=0;i<70;i++){
        if(await item.evaluate(el=>el===document.activeElement)){
            keys.push({role:label,key,tabs:i,control:await item.evaluate(el=>el.id||el.textContent.trim().slice(0,70))});
            if(key) await page.keyboard.press(key);
            return;
        }
        await page.keyboard.press("Tab");
        const focus=await page.evaluate(()=>document.body.hidden?"check":document.activeElement.id||document.activeElement.tagName);
        trail.push(focus);
        if(focus==="check") await page.waitForFunction(()=>!document.body.hidden);
    }
    throw Error("Unreachable by keyboard: "+item+" "+trail.join(" "));
}
async function input(sel,text) {
    const element = box(sel);
    await element.fill(text);
    assert.equal(await element.inputValue(),text);
}
async function capture(name) {
    const text = await contents("body");
    fs.writeFileSync(file(name+".txt"),text);
    await page.screenshot({path:file(name+".png"),fullPage:true});
    assert.doesNotMatch(text, /STALE_|_REQUIRED|_MISMATCH|_DENIED|undefined|E16_|worker_stopped|process_started|cancel_undone|changes_requested|absent_pending_review|PS-01| · full · | · folder\b|[A-Z]:\\/);
    const width = await page.evaluate(()=>[innerWidth,document.documentElement.scrollWidth]);
    assert(width[1]<=width[0]+1, name+" "+width);
}
async function response(route, method, trigger, expected=200, payload=true) {
    const [reply] = await Promise.all([
        page.waitForResponse(r=>new URL(r.url()).pathname===route && r.request().method()===method &&
            r.status()===expected),trigger()]);
    const data = payload ? await reply.json() : null;
    const request = reply.request();
    const info = {method,route,status:reply.status(),channel:"keyboard",role:label,
        input:method==="POST"&&route!=="/api/login"?request.postDataJSON():null,data};
    requests.push(info);
    return info;
}
const get = (route, trigger) => response(route,"GET",trigger);
const post = (route, trigger, code=200) => response(route,"POST",trigger,code);
async function api(route, body=null, status=200, binary=false){
    const method = body===null ? "GET" : "POST";
    const reply = await page.request.fetch(origin+route,{method,headers:{Origin:origin},...(body===null?{}:{data:body})});
    const bytes = await reply.body();
    const data = binary?{digest:hash(bytes),length:bytes.length}:await reply.json();
    const info={method,route,status:reply.status(),channel:"http",role:label,data};
    requests.push(info);
    assert.equal(info.status,status,JSON.stringify(info));
    return info;
}
function record(info,route,command,checks,extra={}){
    const {method,role,channel,status} = info;
    const proof=String(actions.length+1).padStart(2,"0")+"-"+command+".json";
    const outcome=status>=400?"denied":"effect";
    write(proof,{method,path:route,command,role,channel,status,outcome,checks,request:info,...extra});
    actions.push({method,path:route,command,role,channel,status,outcome,checks,
                  proof:path.relative(path.dirname(path.dirname(folder)),file(proof)).replaceAll("\\","/")});
    console.log(role,method,route,command,status,proof);
}
async function denied(route,form,command,body=null) {
    const result = await api(route,body,403);
    record(result,form,command,{reason:same("ACCESS_DENIED",result.data.error),fields:same(["error"],Object.keys(result.data))});
}
async function download(control, route, destination) {
    const [d,req] = await Promise.all([page.waitForEvent("download"),
        route?response(route,"GET",()=>enter(control),200,false):enter(control)]);
    await d.saveAs(file(destination));
    const data=read(destination);
    return {response:req, name:d.suggestedFilename(), hash:hash(data), size:data.length, file:destination};
}
async function login(browser, account) {
    if(page) await page.context().close();
    label=["Factory","North"].includes(account)?"supplier":account;
    const ctx = await browser.newContext({acceptDownloads:true,viewport:{width:ru?800:1440,height:860}});
    await ctx.route("**/*",route=>{
        const u=new URL(route.request().url());
        if(u.origin===origin || u.protocol==="blob:") return route.continue();
        errors.push(u.origin);
        return route.abort();
    });
    page=await ctx.newPage();
    page.setDefaultTimeout(6500);
    page.on("pageerror",e=>errors.push(e.message));
    page.on("response",r=>{
        wire.push([r.request().method(),new URL(r.url()).pathname,r.status()]);
        if(r.status()>=400) console.log("HTTP",r.status(),r.request().method(),new URL(r.url()).pathname);
    });
    // Hold the signed-out startup response until editing has begun.
    let resume;
    const edited = new Promise(resolve=>{resume=resolve;});
    await page.route(origin+"/api/me",async route=>{
        const reply=await route.fetch();
        assert.equal(reply.status(),401);
        await edited;
        await route.fulfill({response:reply});
    },{times:1});
    await page.goto(origin+"/?lang="+language+"&ui="+(ru?"eims":"atlas")+"&theme="+(ru?"dark":"light"));
    await input("#name",account);
    await input("#password",process.env.TRAINING_LOGIN);
    const initial=page.waitForResponse(r=>r.url()===origin+"/api/me" && r.status()===401);
    resume();
    await (await initial).finished();
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    assert.equal(await box("#name").inputValue(),account);
    assert.equal(await box("#password").evaluate(input=>!!input.value),true);
    const identity = await get("/api/me",()=>enter("#login button"));
    await visible("#identity");
    assert((await contents("#identity")).includes(account));
    record(identity,"/api/me","identity",{account:same(account,identity.data.name),role:same(label,identity.data.role),
        project:same("Workshop",identity.data.project),scope:same("Pumps",identity.data.scope)});
}
async function lose(selector, route, phase, status=200){
    const url = origin+route;
    let release;
    const lost = new Promise(resolve=>{release=resolve;});
    const handler = async r=>{
        if(r.request().method()!=="POST") return r.continue();
        const reply = phase==="after"?await r.fetch():null;
        const entry = {phase,route,input:r.request().postDataJSON(),status:reply?.status()??null,
                       data:reply?await reply.json():null};
        if (reply && process.env.AUDIT_CUT_REPLY === "1") {
            const full = await reply.body();
            const part = full.subarray(0, full.length-1);
            entry.truncated = true;
            await r.fulfill({status:reply.status(), body:part, headers:{"content-type":"application/json",
                "content-length":String(part.length)}});
        } else await r.abort("failed");
        losses.push(entry);release(entry);
    };
    await page.route(url,handler);
    try{
        const target = typeof selector==="string"?box(selector):selector;
        await press(target);
        await visible((route===templates?"#preview-notice":"#notice")+'[data-error="true"]');
        const lostEntry = await lost;
        await page.waitForFunction(el=>!el.disabled,await target.elementHandle());
        assert.equal(lostEntry.status,phase==="after"?status:null);
        lostEntry.notice = await contents(route===templates?"#preview-notice":"#notice");
        assert.doesNotMatch(lostEntry.notice,/undefined|PROFILE_|INVALID_|REQUEST_FAILED/);
        if (route===issues || route==="/api/jobs") {
            assert.match(lostEntry.notice,ru?/Ответ не получен/:/The response was lost/);
        } else {
            assert.match(lostEntry.notice,ru?/Подтверждение не получено/:/No confirmation received/);
        }
        return lostEntry;
    }finally{await page.unroute(url,handler);}
}
async function lostThenRetry(selector,route,firstCode=200,replayCode=firstCode){
    const target = typeof selector==="string"?box(selector):selector;
    const before=await lose(target,route,"before");
    const after=await lose(target,route,"after",firstCode);
    const replay=await post(route,()=>press(target),replayCode);
    assert.deepEqual(before.input,after.input);
    assert.deepEqual(after.input,replay.input);
    if(route===issues) assert.deepEqual(replay.data,after.data);
    else assert.equal(replay.data.sha256,after.data.sha256);
    return {...replay,before,after};
}
async function changeLogin(account){
    const r=await page.request.post(origin+"/api/login",{headers:{Origin:origin},
        data:{name:account,password:process.env.TRAINING_LOGIN}});
    assert.equal(r.status(),200);
}
async function dismissCancellation(route, queued) {
    const checks=[];
    for (const method of ["Escape", "Enter", "click"]) {
        if (method === "click") await box("#cancel").click();
        else await enter("#cancel");
        await visible("#confirm-dialog[open]");
        const focused=()=>page.evaluate(()=>document.activeElement.id);
        assert.equal(await focused(),"confirm-ok");
        await page.keyboard.press("Control+k");
        assert.equal(await focused(),"confirm-ok");
        await page.keyboard.press("Tab");
        assert.equal(await focused(),"confirm-cancel");
        if (method === "click") await box("#confirm-cancel").click();
        else await page.keyboard.press(method);
        await page.waitForFunction(()=>!document.querySelector("#confirm-dialog").open &&
            !document.querySelector("#cancel").disabled);
        await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
        const current=(await api(route)).data;
        const focus=await focused();
        assert.deepEqual(current.events,queued.events);
        assert.equal(current.state,"queued");
        assert.equal(focus,"cancel");
        await page.keyboard.press("Control+k");
        assert.equal(await focused(),"search");
        checks.push({method,focus,state:current.state,events:current.events});
    }
    write("dismissal.json",checks);
}
async function jobs(browser){
    await login(browser,"author");
    const list = await get("/api/jobs",()=>enter("#refresh"));
    record(list,"/api/jobs","list",{prior:same([orphan],list.data.map(i=>i.id)),
        interrupted:same("worker_stopped",list.data[0].interruption)});
    const earlier = await get("/api/jobs/"+orphan,()=>enter("#jobs button"));
    await visible("#recover");
    record(earlier,job,"open",{owner:same("author",earlier.data.actor),state:same("running",earlier.data.state),
        events:same(["queued","running"],earlier.data.events.map(i=>i.kind))});
    const restored=await post("/api/jobs/"+orphan+"/recover",()=>enter("#recover"));
    record(restored,job+"/recover","recover",{state:same("queued",restored.data.state),event:same("recovered",restored.data.events.at(-1).kind)});
    await page.setInputFiles("#profile",file("Profile.json"));
    const profile=await lostThenRetry("#register","/api/profiles",201);
    await page.waitForFunction(()=>document.querySelector("#profile-id").value==="Pump costs");
    record(profile,"/api/profiles","register",{name:same("Pump costs",profile.data.id),
        revision:same(1,profile.data.revision),form:same("1",await page.inputValue("#revision"))});
    await page.setInputFiles("#source",file("originals/Orders.csv"));
    await page.setInputFiles("#right",file("originals/Assignments.csv"));
    await input("#as-of","2026-12-27T12:00:00Z");
    const before=await lose("#enqueue","/api/jobs","before");
    assert.equal((await api("/api/jobs")).data.length,1);
    const after=await lose("#enqueue","/api/jobs","after",201);
    const enqueued=await post("/api/jobs",()=>enter("#enqueue"),201);
    assert.deepEqual(before.input,after.input);
    assert.deepEqual(after.input,enqueued.input);
    const id=enqueued.data.id, route="/api/jobs/"+id;
    const queued = (await api(route)).data;
    record(enqueued,"/api/jobs","enqueue",{created:same(after.data.id,id),state:same("queued",queued.state),
        queueCount:same(2,(await api("/api/jobs")).data.length),profile:same("Pump costs",queued.profile_id)}, {before,after,queued});
    await visible('#jobs button[data-job="'+id+'"][aria-pressed="true"]');
    await dismissCancellation(route,queued);
    await enter("#cancel");
    const cancel=await post(route+"/cancel",()=>enter("#confirm-ok"));
    record(cancel,job+"/cancel","cancel",{state:same("cancelled",cancel.data.state),
        event:same("cancelled",cancel.data.events.at(-1).kind),id:same(id,cancel.data.id)});
    const undone=await post(route+"/uncancel",()=>enter("#uncancel"));
    record(undone,job+"/uncancel","uncancel",{state:same("queued",undone.data.state),
        event:same("cancel_undone",undone.data.events.at(-1).kind),id:same(id,undone.data.id)});
    const started=await post(route+"/start",()=>enter("#start"));
    await visible("#downloads button");
    const final=(await api(route)).data;
    assert.equal(await contents("#notice"),"");
    record(started,job+"/start","start",{state:same("completed",final.state),runs:same(1,final.events.filter(i=>i.kind==="running").length),
        results:same(1,final.artifacts.filter(i=>i.name==="report.json").length)}, {final});
    await capture("calculation");
    return {route,id};
}

async function readJob(browser,{id,route}){
    await login(browser,"reader");
    await input("#search","00017");
    const found=await get("/api/search",()=>enter("#search-submit"));
    const hit=found.data.contributions.find(row=>row.id==="00017");
    record(found,"/api/search","search",{id:same(id,hit.jobId),unit:same("EUR",hit.unit),value:same("95.50",hit.source)});
    const displayed=await get(route+"/report.json",()=>enter("[data-search-contribution='00017']"));
    const meta=(await api(route)).data;
    const items = Object.fromEntries(meta.artifacts.map(item=>[item.name,item.sha]));
    for (const name of ["detail.csv","report.json","reconciliation.json"]){
        const exported=await download('#downloads a[href$="/'+name+'"]',route+"/"+name,name);
        record(exported.response,job+"/"+name,"download",{filename:same(name,exported.name),
            digest:same(items[name],exported.hash),contains:same(true,read(name).toString().includes("00017"))},{exported});
    }
    for (const name of ["stdout.log","stderr.log"]){
        const info=await api(route+"/"+name,null,200,true);
        record(info,job+"/"+name,"download",{digest:same(items[name],info.data.digest),
            source:same(id,meta.id),state:same("completed",meta.state)},{meta});
    }
    const [copy,fresh]=await Promise.all([download("#downloads button",null,"Reading.csv"),get(route+"/report.json",()=>{})]);
    assert.deepEqual(fresh.data,displayed.data);
    const table=read("Reading.csv").toString().trim().split(/\r?\n/);
    record(fresh,job+"/report.json","readable-copy",{name:same(ru?"Сверка строк.csv":"Row reconciliation.csv",copy.name),
        rows:same(3,table.length),key:same(true,table[1].includes('"00017","95.50"')),
        distribution:same(true,table[1].includes(ru?"Одно назначение":"Single assignment"))},{copy,table});
    await input("#search","missing-key");
    const none=await get("/api/search",()=>enter("#search-submit"));
    assert.equal(none.data.contributions.length,0);
    await visible("#search-status");
    assert.equal(await contents("#search-status"),ru?"Ничего не найдено":"No matches");
    await capture("no-results");
    await denied(route+"/review",job+"/review","verified",{decision:"verified"});
    for(const operation of ["cancel","recover","uncancel","start"]) await denied(route+"/"+operation,job+"/"+operation,operation,{});
    await denied("/api/jobs","/api/jobs","enqueue",{});
    await denied("/api/profiles","/api/profiles","register",{});
    await denied(sources+"/adapters",sources+"/adapters","list");
    await denied(sources,sources,"register",{});
    await denied(templates,templates,"register",{});
    for (const action of ["observe","assign","return","respond","retire"]) await denied(issues,issues,action,{action});
    await enter("#downloads button",null);
    await changeLogin("author");
    let downloaded = false;
    page.on("download",()=>{downloaded=true;});
    await response(route+"/report.json","GET",()=>page.keyboard.press("Enter"),401);
    await visible("#login");
    assert.equal(await page.locator("#downloads button").count(),0);
    assert.equal(await page.inputValue("#search"),"");
    assert.equal(downloaded,false);
    await capture("changed-login");
}
async function decisions(browser,{id,route}){
    await login(browser,"reviewer");
    await get(route+"/report.json",()=>enter('#jobs button[data-job="'+id+'"]'));
    await visible("#review");
    for(const [choice,note,count] of [["changes_requested",ru?"Проверить обе строки":"Check both rows",1],
                                     ["verified",ru?"Обе строки сверены":"Both rows checked",2]]){
        await page.selectOption("#decision",choice);
        await input("#reason",note);
        const before=await lose("#review button",route+"/review","before");
        const after=await lose("#review button",route+"/review","after");
        const saved=await post(route+"/review",()=>enter("#review button"));
        assert.deepEqual(before.input,after.input);assert.deepEqual(after.input,saved.input);
        const current=(await api(route)).data;
        const history=current.events.filter(item=>item.kind==="review");
        record(saved,job+"/review",choice,{decisions:same(count,history.length),
            outcome:same(choice,history.at(-1).detail.decision),reason:same(note,history.at(-1).detail.reason),
            digest:same(current.report_sha,history.at(-1).detail.reportSha256)}, {before,after,current});
        await page.waitForFunction(t=>document.querySelector("#events").innerText.includes(t),note);
    }
    await capture("review-decisions");
}
async function intake(browser){
    await login(browser,"operator");
    await visible("#source-register:enabled");
    const adapters=await get(sources+"/adapters",()=>enter("#source-refresh"));
    record(adapters,sources+"/adapters","list",{alias:same("Workshop",adapters.data[0].id),
        kind:same("folder",adapters.data[0].kind),fields:same(["id","kind"],Object.keys(adapters.data[0]).sort())});
    await page.setInputFiles("#source-descriptor",file("Delivery.json"));
    const received=await lostThenRetry("#source-register",sources,201,200);
    assert.equal(received.after.data.repeated,false);
    assert.equal(received.data.repeated,true);
    const endpoint=sources+"/"+received.data.id;
    const repeat=await post(sources,()=>enter("#source-register"));
    record(received,sources,"register",{revision:same("R1",received.data.revision),
        checksum:same(hash(read("Delivery.json")),received.data.sha256),
        id:same(received.data.id,repeat.data.id),repeat:same(true,repeat.data.repeated)},{repeat});
    await visible("#delivery-originals a");
    await capture("registered-sources");
    await denied(issues,issues,"panel");
    await denied("/api/jobs","/api/jobs","list");
    await login(browser,"reader");
    const deliveries=await get(sources,()=>enter("#sources-tab"));
    record(deliveries,sources,"list",{scope:same(["Factory"],deliveries.data.map(x=>x.supplier)),
        checksum:same(received.data.sha256,deliveries.data[0].sha256)});
    await visible("#deliveries button");
    const [receipt,history]=await Promise.all([get(endpoint,()=>enter("#deliveries button")),get(endpoint+"/history",()=>{})]);
    const item=sources+"/{id}";
    record(receipt,item,"read",{id:same(received.data.id,receipt.data.id),
        filenames:same(["Motors.json","Orders.csv"],receipt.data.sources.map(o=>o.path))});
    record(history,item+"/history","read",{head:same(received.data.id,history.data.head),
        revisions:same(["R1"],history.data.revisions.map(r=>r.revision)),digest:same(received.data.sha256,history.data.revisions[0].sha256)});
    const rows=await api(endpoint+"/rows");
    const entry=rows.data.tables[0].rows[0];
    record(rows,item+"/rows","read",{key:same(["00017"],entry.key),
        value:same("95.50",entry.cells[1].raw),address:same("Orders.csv#B2",entry.cells[1].address)});
    await page.selectOption("#cell-source","Orders");
    await input("#cell-column","cost");
    const cell=await get(endpoint+"/cell",()=>enter("#source-cell button"));
    record(cell,item+"/cell","read",{raw:same("95.50",cell.data.raw),
        column:same("cost",cell.data.column),digest:same(hash(read("originals/Orders.csv")),cell.data.sha256)});
    for (const [suffix,selector,source,target] of [["descriptor","#descriptor-download","Delivery.json","Descriptor.json"],
            ["original",'#delivery-originals a[data-source="Orders"]',"originals/Orders.csv","Original.csv"]]){
        const exported=await download(selector,endpoint+"/"+suffix,target);
        record(exported.response,item+"/"+suffix,"read",{bytes:same(read(source).length,exported.size),
            sha256:same(hash(read(source)),exported.hash),name:same(suffix==="original"?"original.csv":"descriptor.json",exported.name)},{exported});
    }
    await capture("source-cell");
    assert.match(await contents("#cell-evidence"), /95\.50/);
    await input("#cell-column","missing");
    assert.equal(await contents("#cell-evidence"),"");
    await response(endpoint+"/cell","GET",()=>enter("#source-cell button"),400);
    await page.waitForFunction(()=>document.getElementById("notice").dataset.error==="true");
    assert.match(await contents("#notice"),ru?/Сверьте лист/:/Check the worksheet/);
    assert.equal(await contents("#cell-evidence"),"");
    await capture("source-cell-missing");
    await input("#cell-column","work_id");
    await get(endpoint+"/cell",()=>enter("#source-cell button"));
    await page.waitForFunction(()=>document.getElementById("cell-evidence").textContent.includes("00017"));
    await page.pdf({path:file("source.pdf"),format:"A4",printBackground:true});
    return received.data.id;
}
async function preview(browser,id){
    await login(browser,"author");
    const opened=await response("/preview","GET",()=>enter("#preview-link"),200,false);
    await visible("#preview-template-file");
    record(opened,"/preview","open",{register:same(true,await page.isVisible("#preview-upload-form")),
        extractDisabled:same(true,await page.isDisabled("#preview-run")),
        account:same(true,(await contents("#preview-context")).includes("author"))});
    await page.setInputFiles("#preview-template-file",file("Template.json"));
    const saved=await lostThenRetry("#preview-template-upload",templates,201,200);
    const repeat=await post(templates,()=>enter("#preview-template-upload"));
    record(saved,templates,"register",{version:same("1.0.0",saved.data.version),
        template:same("equipment-power",saved.data.id),created:same(true,saved.after.data.created),
        repeated:same(false,repeat.data.created),checksum:same(saved.data.sha256,repeat.data.sha256)},{repeat});
    await denied(templates+"/extract",templates+"/extract","extract",{});
    await login(browser,"reader");
    const catalog=await get(templates,()=>enter("#preview-link"));
    record(catalog,templates,"catalog",{visible:same(["equipment-power"],catalog.data.map(x=>x.id)),
        checksum:same(saved.data.sha256,catalog.data[0].sha256)});
    const versions=await api(templates+"/equipment-power");
    record(versions,templates+"/{id}","read",{versions:same(["1.0.0"],versions.data.map(o=>o.version)),
        checksum:same(saved.data.sha256,versions.data[0].sha256)});
    const detail=await api(templates+"/equipment-power/1.0.0");
    record(detail,templates+"/{id}/{version}","read",{template:same(JSON.parse(read("Template.json")),detail.data.template),
        checksum:same(saved.data.sha256,detail.data.sha256),owner:same("author",detail.data.actor)});
    await visible("#preview-source:enabled");
    await page.selectOption("#preview-source","Motors");
    const extraction=await post(templates+"/extract",()=>enter("#preview-run"));
    await visible("#preview-fields tr");
    record(extraction,templates+"/extract","extract",{delivery:same(id,extraction.data.deliveryId),
        values:same(["95.50","4.50"],extraction.data.records.map(o=>o.power.value)),
        reference:same("Motors.json#/facts/0/value",extraction.data.records[0].power.locator),
        displayed:same(true,(await contents("#preview-fields")).includes("95.50"))});
    await capture("extraction");
    await enter("#preview-run",null);
    await changeLogin("operator");
    await response(templates+"/extract","POST",()=>page.keyboard.press("Enter"),401);
    await visible("#preview-signin");
    assert.equal(await contents("#preview-fields"),"");
    assert.equal(await page.isVisible("#preview-result"),false);
    await capture("changed-preview");
}

async function issueFlow(browser) {
    const open=()=>get(issues,()=>enter("#issue-panel > summary"));
    const card=id=>page.locator("#issue-list details").filter({hasText:id}).first();
    const recordAt=(list,key)=>list.find(x=>x.key.subjectId===key);
    await login(browser,"author");
    await open();
    await page.setInputFiles("#issue-file",file("Issues.json"));
    const observed=await lostThenRetry("#issue-submit",issues);
    const repeated=await post(issues,()=>enter("#issue-submit"));
    record(observed,issues,"observe",{new:same("new",recordAt(observed.data,"M-001").state),
        absent:same("absent_pending_review",recordAt(observed.data,"M-002").state),
        versions:same([1,1],repeated.data.map(row=>row.version))}, {repeated});
    await login(browser,"reviewer");
    const panel=await open();
    await visible("#issue-list details");
    record(panel,issues,"panel",{tags:same(["M-001","M-002"],panel.data.map(r=>r.key.subjectId).sort()),
        visible:same(2,await page.locator("#issue-list details").count())});
    await press(card("M-001").locator("summary"));
    const active=card("M-001");
    await active.locator('[name="owner"]').fill("Design");
    await active.locator('[name="due"]').fill("2027-01-15");
    const assign=await lostThenRetry(active.locator("form").first().locator("button"),issues);
    const assigned=recordAt(assign.data,"M-001");
    record(assign,issues,"assign",{owner:same("Design",assigned.assignment.owner),
        due:same("2027-01-15",assigned.assignment.due),count:same(2,assigned.timeline.length)});
    assert((await contents("#issue-list")).includes("2027-01-15"));
    await capture("assigned");
    const message=ru?"Проверить мощность":"Check power";
    await active.locator("textarea").fill(message);
    const sent=await lostThenRetry(active.locator("form").last().locator("button"),issues);
    const returned=recordAt(sent.data,"M-001");
    record(sent,issues,"return",{message:same(message,returned.returned),
        version:same(3,returned.version),supplier:same("Factory",returned.key.supplierId)});
    await press(card("M-002").locator("summary"));
    const absent=card("M-002").locator("form").last();
    await absent.locator("textarea").fill(ru?"Позиция исключена":"Item removed");
    const retired=await lostThenRetry(absent.locator("button"),issues);
    record(retired,issues,"retire",{state:same("retired",recordAt(retired.data,"M-002").state),
        retained:same(2,recordAt(retired.data,"M-002").timeline.length)});
    await login(browser,"North");
    assert.deepEqual((await api(issues)).data,[]);
    await denied("/api/search?q=M-001","/api/search","search");
    await login(browser,"Factory");
    await visible("#issue-list details");
    assert.equal(await page.locator("#issue-list details").count(),1);
    assert(!(await contents("#issue-list")).includes("Design"));
    await press(card("M-001").locator("summary"));
    const reply=ru?"Подтверждаю по паспорту":"Confirmed against the data sheet";
    await input("#issue-list textarea",reply);
    const response=await lostThenRetry("#issue-list button",issues);
    assert.equal(response.data.length,0);
    await login(browser,"reader");
    await open();
    const refreshed=await get(issues,()=>enter("#issue-refresh"));
    const history=recordAt(refreshed.data,"M-001").timeline;
    record(response,issues,"respond",{hiddenAfterReply:same(0,response.data.length),
        author:same("Factory",history.at(-1).actor),message:same(reply,history.at(-1).text)},
        {reader:refreshed});
    record(refreshed,issues,"refresh",{messages:same(4,history.length),
        last:same("respond",history.at(-1).action)});
    // Filtering is intentionally local. Bind each effect to the fresh read, without claiming a new GET.
    const issueRequests=()=>wire.filter(([,path])=>path===issues).length;
    const start=issueRequests();
    await input("#issue-filter","M-002");
    const filterResult=await contents("#issue-list");
    record(refreshed,issues,"filter",{match:same(true,filterResult.includes("M-002")),
        other:same(false,filterResult.includes("M-001"))},{onLoadedRows:true,filterResult});
    await input("#issue-filter","");
    await enter("#issue-open","Space");
    const openResult=await contents("#issue-list");
    record(refreshed,issues,"open",{active:same(true,openResult.includes("M-001")),retired:same(false,openResult.includes("M-002"))},
           {onLoadedRows:true, openResult});
    assert.equal(issueRequests(),start);
    await press(card("M-001").locator("summary"));
    await capture("issues");
    const [current,exported]=await Promise.all([get(issues,()=>{}),download("#issue-export",null,"History.txt")]);
    const text=read("History.txt").toString();
    record(current,issues,"export",{name:same(ru?"История замечаний.txt":"Issue history.txt",exported.name),
        both:same(true,text.includes("M-001")&&text.includes("M-002")),message:same(true,text.includes(reply)),
        occurrences:same(1,text.split(reply).length-1)}, {exported});
}
(async()=>{
    const browser = await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking",
        "--disable-sync","--disable-component-update","--proxy-server=http://127.0.0.1:1",
        "--proxy-bypass-list=127.0.0.1","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
    try {
        const item=await jobs(browser);
        await readJob(browser,item);
        await decisions(browser,item);
        await preview(browser,await intake(browser));
        await issueFlow(browser);
        assert.deepEqual(errors,[]);
        write("actions.json",actions);
    } catch(error) {
        if(page&&!page.isClosed()) {
            fs.writeFileSync(file("failure.txt"),await page.innerText("body"));
            await page.screenshot({path:file("failure.png"),fullPage:true});
        }
        throw error;
    } finally {
        write("trace.json",{version:browser.version(),requests,keys,losses,errors,wire});
        await browser.close();
    }
})().catch(error=>{console.error(error);process.exitCode=1;});
