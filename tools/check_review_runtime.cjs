"use strict";
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const [origin,out,lang] = process.argv.slice(2), ru = lang === "ru";
const dest = name => path.join(out,name);
const sample = name => path.join(out,"..",name+".json");
const result = {errors:[],outside:[],downloads:[],notes:[],screens:[]};
const text = (name,body) => fs.writeFileSync(dest(name),body);
const secret = "user@example.invalid";
let page;
async function login(name) {
    await page.goto(origin+"/?lang="+lang);
    if (await page.isVisible("#logout")) await page.click("#logout");
    await page.fill("#name",name);
    await page.fill("#password","Example-only-42");
    await Promise.all([page.waitForResponse(r => r.url()===origin+"/api/login"),page.click("#login button")]);
    await page.waitForSelector("#identity");
    await page.click("#agreed-link");
    await page.waitForSelector("#register tr");
    await ready();
    assert((await page.innerText("#identity")).includes(name));
}
async function ready(){
    await page.waitForSelector('#workspace[aria-busy="false"]',{state:"attached"});
}
async function download(selector, name) {
    const [d] = await Promise.all([page.waitForEvent("download"),page.click(selector)]);
    await d.saveAs(dest(name));
    return d.suggestedFilename();
}
async function screen(name) {
    const content = await page.innerText("body");
    assert.doesNotMatch(content,/E16_|SIGN_IN_REQUIRED|INVALID_|SCOPE_MISMATCH|E04_|dataSheet|data\/source|(?:[a-f0-9]{32})|changes_requested|\bblocking\b|\bundefined\b/i);
    text(name+".txt",content);
    await page.screenshot({path:dest(name+".png"),fullPage:true});
    result.screens.push(name);
}
async function note(name) {
    await page.waitForSelector("#review-support");
    const start = result.downloads.length;
    await page.click("#review-support summary");
    await page.waitForSelector("#support-save:enabled");
    const preview = await page.textContent("#support-preview");
    const recorded = ["stale","mismatch"].includes(name);
    const lookup = await page.textContent("#support-location");
    assert.match(lookup, recorded ? (ru ? /Администратор/ : /administrator/) : (ru ? /для ваших записей/ : /own records/));
    const reference = preview.split("\n")[1].split(" · ")[1];
    assert.match(reference,/^\d{6}-\d{6}-\d{6}$/);
    assert(!result.notes.some(row => row.reference === reference));
    assert.equal(preview.split("\n").length,5);
    assert.doesNotMatch(preview,/M-102|D-007|\.json|@|https?:|file:|[A-Z]{2,}_|[a-f0-9]{32}|Example-only|[A-Z]:\\|PRIVATE/i);
    await page.selectOption("#language",ru?"en":"ru");
    const translated = await page.textContent("#support-preview");
    assert.notEqual(await page.textContent("#support-location"),lookup);
    assert(translated.includes(reference) && translated !== preview);
    await page.selectOption("#language",lang);
    await page.click("#review-support summary");
    await page.waitForSelector("#support-save:disabled",{state:"attached"});
    assert.equal(await page.textContent("#support-preview"),"");
    assert.equal(await page.isDisabled("#support-save"),true);
    await page.click("#review-support summary");
    await page.waitForSelector("#support-save:enabled");
    assert.equal(await page.textContent("#support-preview"),preview);
    await page.evaluate(()=>{const el = document.querySelector("#support-preview");const old = el.textContent;
        el.textContent="PRIVATE"; document.querySelector("#support-save").click(); el.textContent=old;});
    await page.waitForTimeout(80);
    assert.equal(result.downloads.length,start);
    const filename = await download("#support-save",name+"-support.txt");
    assert.equal(filename,"Audit-"+reference+".txt");
    assert.equal(fs.readFileSync(dest(name+"-support.txt"),"utf8"),preview);
    result.notes.push({name,reference});
    text(name+"-translated.txt",translated);
    await screen(name);
}
async function upload(standard,observation,expect){
    await page.setInputFiles("#e04",sample(standard));
    await page.setInputFiles("#e11",typeof observation === "string" ? sample(observation) : observation);
    let response;
    if (expect) {
        [response]=await Promise.all([page.waitForResponse(r=>r.url()===origin+"/api/e16" && r.request().method()==="POST"),
            page.click("#e16-intake button")]);
        assert.equal(response.status(),expect);
    } else await page.click("#e16-intake button");
    await ready();
    return response;
}
async function open(rev){
    await page.locator("#register button",{hasText:rev}).first().click();
    await ready();
    await page.waitForSelector("#inspection li");
    assert((await page.innerText("#pins")).includes(rev));
}
async function selectDecision(publish) {
    if (publish) await page.click("#select-eligible");
    await page.fill("#reason",publish ? (ru?"Сверено с оригиналами":"Checked against originals") :
        (ru?"Требуется сертификат":"Certificate required"));
    await page.click(publish ? "#publish" : "#request-changes");
    await page.click("#confirm-cancel");
    await ready();
    assert.equal(await page.isVisible("#e16-review"),true);
    await page.click(publish ? "#publish" : "#request-changes");
    await page.click("#confirm-ok");
    await ready();
    assert.equal(await page.isVisible("#e16-review"),false);
}
async function run() {
    const browser = await chromium.launch({channel:"msedge",headless:true,
        args:["--disable-background-networking","--disable-component-update","--disable-sync","--no-first-run",
              "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
    try {
        result.browser=browser.version();
        const context=await browser.newContext({acceptDownloads:true,locale:lang,serviceWorkers:"block"});
        await context.route("**/*",route=>{
            const url=route.request().url();
            if (url.startsWith(origin+"/") || url.startsWith("blob:")) return route.continue();
            result.outside.push(url);
            return route.abort();
        });
        page=await context.newPage();
        page.setDefaultTimeout(7500);
        page.on("pageerror",e=>result.errors.push(e.message));
        page.on("download",d=>result.downloads.push(d.suggestedFilename()));
        if (process.argv[5] === "--restored") {
            await page.goto(origin + "/?lang=" + lang);
            await page.fill("#name","reader");
            await page.fill("#password","Example-only-42");
            const [denied] = await Promise.all([page.waitForResponse(r => r.url()===origin+"/api/login"),page.click("#login button")]);
            assert.equal(denied.status(),401);
            assert(!await page.isVisible("#workspace"));
            await screen("revoked");
            await login("reviewer");
            await open("R1");
            assert(!await page.isVisible("#proof"));
            assert(!await page.isVisible("#e16-review"));
            await screen("returned");
            await open("R2");
            await screen("restored");
            await download("#proof","proof.csv");
            await download("#download","Agreed-data.zip");
            await download("#observations tr:nth-child(2) button","original");
            assert.deepEqual(result.outside,[]);
            assert.deepEqual(result.errors,[]);
            return;
        }
        await login("author");
        const html = await page.evaluate(()=>({app:"EDWall Audit Server 0.1.0rc10",steps:supportSteps,causes:supportCauses}));
        text("support-labels.json",JSON.stringify(html,null,2));
        await upload("requirements",{name:"PRIVATE-"+secret+".json",mimeType:"application/json",buffer:Buffer.from('{"sample":')});
        await note("invalid");
        const reply=await upload("earlier","observations",400);
        await note("mismatch");
        assert.equal(result.notes.at(-1).reference,reply.headers()["audit-reference"]);
        // The server accepts the observations, then the response is lost.
        await page.route(origin+"/api/e16",async route=>{
            assert.equal(route.request().method(),"POST");
            const saved=await route.fetch();
            assert.equal(saved.status(),201);
            await route.abort("failed");
        },{times:1});
        await upload("requirements","observations");
        const message=await page.innerText("#notice");
        assert.match(message,ru?/Обновите реестр согласования/:/Refresh the review register/);
        assert.equal(await page.locator("#register button").count(),0);
        await note("unconfirmed");
        assert((await page.textContent("#support-preview")).includes(message));
        await page.click("#refresh");
        await ready();
        assert.equal(await page.locator("#register button").count(),1);
        // A repeat of the same data must keep the single recorded revision.
        const bytes=fs.readFileSync(sample("observations"));
        const limit=15*1024*1024-fs.statSync(sample("requirements")).size;
        for (const delta of [-1,0,1]) {
            const buffer=Buffer.alloc(limit+delta,32);
            bytes.copy(buffer);
            await upload("requirements",{name:"observations.json",mimeType:"application/json",buffer},delta>0?0:201);
            if(delta>0) await note("large");
            else assert.equal(await page.locator("#register button").count(),1);
        }
        await upload("requirements","wrong",201);
        assert.equal(await page.locator("#register button").count(),2);
        assert.equal(await page.isVisible("#e16-review"),false);
        assert.equal(await page.isVisible("#download"),false);
        await screen("author");
        await page.click("#logout");
        await login("engineer");
        await open("R2");
        await page.click("#select-eligible");
        assert(await page.isDisabled("#publish"));
        await screen("self");
        await page.click("#logout");
        await login("reviewer");
        await open("R1");
        await page.click("#select-eligible");
        assert(await page.isDisabled("#publish"));
        assert.match(await page.innerText("#inspection"),ru?/Сертификат/:/Certificate/);
        await screen("conflict");
        await selectDecision(false);
        assert(!await page.isVisible("#proof"));
        await open("R2");
        assert.equal(await page.isEnabled("#publish"),false);
        const expanded = () => page.locator("#inspection details").evaluateAll(rows => rows.map(row => row.open));
        const checkNames = async russian => {
            const names = russian
                ? ["Включить P-001 · SN-001 · Расход", "Включить M-102 · SN-002 · Мощность", "Включить V-003 · SN-003 · Состояние"]
                : ["Include P-001 · SN-001 · Flow", "Include M-102 · SN-002 · Power", "Include V-003 · SN-003 · State"];
            const table = page.locator("#observations");
            for (const name of names) assert.equal(await table.getByRole("checkbox", { name, exact: true }).count(), 1, name);
        };
        await checkNames(ru);
        await page.locator("#inspection summary").nth(1).click();
        const keep = [false,true,false];
        await page.selectOption("#language",ru ? "en" : "ru");
        await checkNames(!ru);
        assert.deepEqual(await expanded(),keep);
        await page.selectOption("#language",lang);
        await checkNames(ru);
        await page.locator("#observations input").first().press("Space");
        assert.equal(await page.locator("#observations input:checked").count(),1);
        assert.deepEqual(await expanded(),keep);
        await page.click("#refresh");
        await ready();
        assert.deepEqual(await expanded(),keep);
        await open("R1");
        assert.deepEqual(await expanded(),[false,false,false]);
        await open("R2");
        assert.deepEqual(await expanded(),[false,false,false]);
        await page.locator("#inspection summary").nth(1).click();
        for(const word of ["M-102","SN-002","old-M-102","D-007","EPC","A1"]) assert((await page.innerText("#inspection")).includes(word));
        await screen("review");
        await selectDecision(true);
        await screen("issued");
        await page.click("#logout");
        await login("reader");
        await open("R2");
        await checkNames(ru);
        assert.equal(await page.locator("#observations input:disabled:checked").count(),3);
        assert.deepEqual(await expanded(),[false,false,false]);
        assert(!await page.isVisible("#e16-review")&&!await page.isVisible("#e16-intake"));
        await page.emulateMedia({media:"print"});
        await page.setViewportSize({width:794,height:1123});
        const headings=await page.locator("#observations-region th").evaluateAll(cells=>cells.map(cell=>{
            const range=document.createRange();
            range.selectNodeContents(cell);
            return {label:cell.innerText, lines:range.getClientRects().length, fits:cell.scrollWidth<=cell.clientWidth};
        }));
        assert.equal(headings.length,6);
        assert.deepEqual(headings[0],{label:ru?"Включить":"Include", lines:1, fits:true});
        assert(headings.every(heading=>heading.fits));
        await page.emulateMedia({media:"screen"});
        assert.equal(await download("#proof","proof.csv"),ru?"Подтверждения.csv":"Supporting records.csv");
        assert.equal(await download("#download","Agreed-data.zip"),"Agreed-data.zip");
        assert.equal(await download("#observations tr:nth-child(2) button","original"),ru?"Оригинал.json":"Original.json");
        for(const ui of ["studio"]) for (const theme of ["light","dark"]) {
            assert.equal(await page.locator("#interface").count(),0);
            await page.selectOption("#theme",theme);
            await page.setViewportSize({width:683,height:700});
            assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth &&
                [...document.querySelectorAll(".scroll")].every(item=>item.scrollWidth<=item.clientWidth)));
            await screen(ui+"-"+theme);
        }
        const start=result.downloads.length;
        // A login elsewhere in this profile changes the cookie, without a page event.
        await page.evaluate(async()=>{const r=await fetch("/api/login",{method:"POST",headers:{"Content-Type":"application/json"},
            body:JSON.stringify({name:"author",password:"Example-only-42"})}); if(!r.ok)throw Error("Account change failed");});
        await page.click("#proof");
        await ready();
        assert.equal(result.downloads.length,start);
        assert.equal(await page.innerText("#observations"),"");
        assert(!await page.isVisible("#details"));
        await note("stale");
        assert.deepEqual(result.outside,[]);
        assert.deepEqual(result.errors,[]);
        await page.reload();
        assert.equal(await page.isVisible("#review-support"),false);
        console.log(lang,JSON.stringify(result));
    } catch(e) {
        if(page) text("failed.txt",await page.innerText("body"));
        throw e;
    } finally {
        text("result.json",JSON.stringify(result,null,2));
        await browser.close();
    }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
