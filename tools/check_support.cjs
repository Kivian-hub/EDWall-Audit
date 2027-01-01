"use strict";

// Exercise user actions against an extracted, self-contained build.
// All input names, values and paths below are synthetic privacy markers.
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const [app, out] = process.argv.slice(2);
fs.mkdirSync(out);
const file = name => path.join(out, name);
const result = {errors:[], requests:[], downloads:[], failures:[], screens:[], print:[]};
const numbers = new Set();
const canaries = ["PRIVATE-737", "qa@example.invalid", path.win32.join("C:", "Users", "Synthetic"), "SECRET-991", "abcd1234".repeat(8)];
const input = (value, name = "PRIVATE-737.json") =>
    ({name, buffer:Buffer.from(value), mimeType:name.endsWith(".csv")?"text/csv":"application/json"});
const invalid = input(JSON.stringify(canaries).slice(0,-1));
const digest = require("node:crypto").createHash;
const save = (name,value) => fs.writeFileSync(file(name),value);
async function capture(page,key,node) {
    save(key+".txt", await node.innerText());
    await node.screenshot({path:file(key+".png")});
}
async function download(page, button, target) {
    const [item] = await Promise.all([page.waitForEvent("download"),button.press("Enter")]);
    await item.saveAs(file(target));
    return item.suggestedFilename();
}
function verifyNote(value, lang, action, reason) {
    assert(!canaries.some(mark => value.includes(mark)), value);
    assert.doesNotMatch(value,/file:|https?:|[A-Z]{2,}_|\.json|\.csv|\{\{|undefined|[a-f0-9]{64}/);
    const fields = value.split("\n");
    assert.equal(fields.length,5);
    assert.match(fields[0],/^EDWall Audit Portable \d+\.\d+\.\d+/);
    assert(fields[1].startsWith(lang === "ru" ? "Номер обращения · " : "Reference · "));
    const reference = fields[1].split(" · ")[1];
    assert.match(reference,/^\d{6}-\d{6}-\d{6}$/);
    const date = fields[2].split(" · ")[1];
    assert.equal(new Date(date).toISOString(),date);
    assert.match(fields[3],action);
    assert.match(fields[4],reason);
    return {reference, date};
}
async function details(page, lang, id, key, action, reason) {
    const box = page.locator("#"+id+"-status-support");
    const preview = box.locator("pre"), button = box.locator("button");
    await box.waitFor();
    assert.equal(await box.getAttribute("open"), null);
    assert.equal(await preview.textContent(),"");
    assert(await button.isDisabled());
    const before = result.downloads.length;
    await box.locator("summary").press("Enter");
    await page.waitForSelector("#"+id+"-status-support button:enabled");
    const value = await preview.textContent();
    const {reference,date} = verifyNote(value,lang,action,reason);
    assert(!numbers.has(reference));
    numbers.add(reference);
    const name = lang+"-"+key;
    await capture(page,name,box);
    assert.equal(result.downloads.length,before);
    const actualName = await download(page,button,name+"-saved.txt");
    assert.equal(actualName,"Audit-"+reference+".txt");
    assert.deepEqual(fs.readFileSync(file(name+"-saved.txt")),Buffer.from(value));
    assert.equal(result.downloads.length,before+1);
    result.failures.push({lang,id,key,actualName,reference,date});
    console.log(name,reference);
    return {box,preview,button,reference,date,value};
}

async function viewport(page, lang, controls) {
    for (const ui of ["studio"]) for (const theme of ["light","dark"]) {
        assert.equal(await page.locator("#interface").count(),0);
        await page.selectOption("#theme",theme);
        for (const zoom of [1,2]) for (const width of [683,800,768,1024,1440]) {
            const key=[lang,ui,theme,width,zoom].join("-");
            await page.setViewportSize({width,height:900});
            await page.evaluate(z=>document.documentElement.style.zoom=String(z),zoom);
            const {box,preview,button,value} = controls;
            await box.locator("summary").focus();
            await page.keyboard.press("Tab");
            await button.evaluate(e=>e.scrollIntoView({block:"center",inline:"nearest"}));
            await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok))));
            const state = await button.evaluate(b=>{
                const r=b.getBoundingClientRect(), box=b.closest("details");
                return {focused:document.activeElement===b&&b.matches(":focus-visible"),
                    hits:[[.5,.5],[.2,.5],[.8,.5],[.5,.2],[.5,.8]].map(([x,y])=>
                        b.contains(document.elementFromPoint(r.left+r.width*x,r.top+r.height*y))),
                    width:r.width,height:r.height,left:r.left,right:r.right,bottom:r.bottom,top:r.top,
                    overflow:Math.max(...[box,...box.children].map(e=>e.scrollWidth-e.clientWidth)),
                    documentOverflow:document.documentElement.scrollWidth-innerWidth,
                    ui:document.documentElement.dataset.interface,theme:document.documentElement.dataset.theme,
                    zoom:getComputedStyle(document.documentElement).zoom};
            });
            result.screens.push({key,...state});
            assert.equal(await preview.textContent(),value);
            assert.equal(state.ui,ui); assert.equal(state.theme,theme); assert.equal(+state.zoom,zoom);
            assert(state.focused && state.hits.every(Boolean) && state.height>=44 && state.width>=44 &&
                state.left>=0 && state.top>=0 && state.right<=width && state.bottom<=900 &&
                state.overflow<=1 && state.documentOverflow<=1, JSON.stringify(result.screens.at(-1)));
            if ([683,768,1440].includes(width)) {
                save(key+".txt",await page.innerText("body"));
                await page.screenshot({path:file(key+".png")});
            }
        }
    }
    await page.evaluate(()=>document.documentElement.style.zoom="1");
    await page.setViewportSize({width:1280,height:900});
}

async function scenario(page,lang) {
    await page.goto(pathToFileURL(app).href+"?lang="+lang);
    await page.click("#workspace-reconciliation");
    const ru=lang==="ru";
    const word=(en,rus)=>ru?rus:en;
    const incident=(...args)=>details(page,lang,...args);
    await page.fill("#scope","PRIVATE-737");
    await page.click("#run");
    const first=await incident("run","missing",word(/Calculate/,/Рассчитать/),word(/source CSV/,/исходную таблицу/));
    await viewport(page,lang,first);
    await page.selectOption("#lang",word("ru","en"));
    const alternate=verifyNote(await first.preview.textContent(),word("ru","en"),
        word(/Рассчитать/,/Calculate/),word(/исходную таблицу/,/source CSV/));
    assert.equal(alternate.reference,first.reference);
    assert.equal(alternate.date,first.date);
    await page.selectOption("#lang",lang);
    assert.equal(await first.preview.textContent(),first.value);
    await first.box.locator("summary").press("Enter");
    await page.waitForSelector("#run-status-support button:disabled",{state:"attached"});
    assert.equal(await first.preview.textContent(),"");
    await page.click("#run");
    const retry=await incident("run","retry",word(/Calculate/,/Рассчитать/),word(/source CSV/,/исходную таблицу/));
    assert.notEqual(retry.reference,first.reference);
    await page.setInputFiles("#profile",invalid);
    await incident("run","profile",word(/saved profile/,/профиля/),word(/Invalid profile/,/Некорректный профиль/));
    await page.setInputFiles("#profile",[]);
    await page.waitForSelector("#run-status-support",{state:"detached"});
    await page.click("#workspace-preview");
    await page.setInputFiles("#preview-template-file",invalid);
    await page.click("#preview-template-upload");
    const template=await incident("preview","template",word(/Register template/,/Зарегистрировать шаблон/),
        word(/Invalid template JSON/,/Некорректный JSON/));
    await page.selectOption("#lang",word("ru","en"));
    assert.match(await page.innerText("#preview-status"),word(/Некорректный JSON/,/Invalid template JSON/));
    assert((await template.preview.textContent()).includes(template.reference));
    await page.selectOption("#lang",lang);
    await page.setInputFiles("#preview-template-file",[]);
    assert.equal(await template.box.count(),0);
    await page.click("#workspace-sources");
    const fixture = path.resolve(__dirname,"../tests/fixtures/audit-v2");
    await page.setInputFiles("#intake-descriptor",path.join(fixture,"R1-descriptor.json"));
    await page.setInputFiles("#intake-files",input("{}", "model.json"));
    await page.click("#intake-register");
    await incident("intake","short",word(/Register delivery/,/Зарегистрировать поставку/),
        word(/file is incomplete/,/не полностью/));
    await page.setInputFiles("#intake-files",input(fs.readFileSync(path.join(fixture,"R1-model.json")), "model.json"));
    await page.click("#intake-register");
    await page.waitForSelector("#intake-status[data-tone=ok]");
    assert.equal(await page.locator("#intake-status-support").count(),0);
    await page.setInputFiles("#intake-project",invalid);
    await page.click("#intake-open");
    await incident("intake","project",word(/Open project copy/,/Открыть копию проекта/),
        word(/current project has not changed/,/Текущий проект не изменён/));
    assert.equal(await page.locator("[data-delivery]").count(),1);
    assert.equal(await page.innerText("[data-delivery]"),"R1");
    await page.click("#workspace-reconciliation");
    const duplicate=["work_id,cost,currency","SECRET-991,10,EUR","SECRET-991,12,EUR"].join("\n");
    await page.setInputFiles("#source",input(duplicate,"PRIVATE-737.csv"));
    await page.setInputFiles("#right",input("assignment_id,work_id,contractor\nA,SECRET-991,qa@example.invalid","teams.csv"));
    await page.click("#run");
    await incident("run","duplicate",word(/Calculate/,/Рассчитать/),word(/repeated key/,/повторяется/));
    assert((await page.innerText("#run-status")).includes("SECRET-991"));
    const ids=Array.from({length:17},(_,i)=>"K"+(101+i)+(i===12?word("L","Л").repeat(170)+"LAST":""));
    const dataset=(header,line)=>[header,...ids.map(line)].join("\n");
    await page.fill("#scope","Station");
    await page.setInputFiles("#source",input(dataset("work_id,cost,currency",id=>id+",88.00,EUR"),"source.csv"));
    await page.setInputFiles("#right",input(dataset("assignment_id,work_id,contractor",(id,i)=>i+","+id+",North"),"teams.csv"));
    await page.click("#run");
    await page.waitForSelector("#register button");
    assert.equal(await page.locator("#run-status-support").count(),0);
    await page.click("#next");
    assert.equal(await page.locator("#register button").count(),7);
    await page.click("#result-files summary");
    await download(page,page.locator("#save-review"),lang+"-rows.csv");
    const saved=fs.readFileSync(file(lang+"-rows.csv"),"utf8");
    assert(ids.every(id=>saved.includes(id)));
    await page.click("#result-files summary");
    await download(page,page.locator("#handover-save"),lang+"-packet.json");
    await page.setInputFiles("#handover-load-receipt",invalid);
    await incident("handover","receipt",word(/Handover receipt/,/квитанции Handover/),
        word(/receipt does not match/,/Квитанция не соответствует/));
    await page.setInputFiles("#view",input("Unexpected,Column\nPRIVATE-737,SECRET-991","comparison.csv"));
    const comparison=await incident("view","comparison",word(/Compare a detail view/,/Проверка витрины/),
        word(/saved comparison file/,/сохранённый файл сравнения/));
    await page.setInputFiles("#view",[]);
    assert.equal(await comparison.box.count(),0);
    await page.setInputFiles("#view",input("Unexpected,Column","comparison.csv"));
    await page.waitForSelector("#view-status-support");
    await page.click("#view-status-support summary");
    await page.waitForSelector("#view-status-support button:enabled");
    for (const mode of ["page2","empty"]) {
        if (mode==="empty") await page.fill("#key-filter","no such row");
        const name=lang+"-"+mode;
        const shown=await page.locator("#register button").allTextContents();
        assert.deepEqual(shown,mode==="page2"?ids.slice(10):[]);
        await capture(page,name,page.locator("#reconciliation-page .register"));
        await page.emulateMedia({media:"print"});
        const range=await page.innerText("#print-range");
        assert.equal(await page.locator(".support-note:visible").count(),0);
        assert.equal(await page.locator("#register .print-value").count(),shown.length);
        if (shown.length) assert.match(range,/2 \/ 2 · .+11–17 \/ 17/);
        else assert.match(range,word(/No contributions/,/Нет строк/));
        await page.pdf({path:file(name+".pdf"),preferCSSPageSize:true,printBackground:true});
        await page.emulateMedia({media:"screen"});
        result.print.push({name,shown,range,ids});
    }
    await page.reload();
    assert.equal(await page.locator(".support-note").count(),0);
    const storage=await page.evaluate(()=>JSON.stringify([localStorage,sessionStorage]));
    for (const number of numbers) assert(!storage.includes(number));
    assert(!canaries.some(mark=>storage.includes(mark)));
}

(async()=>{
    const browser=await chromium.launch({channel:"msedge",headless:true,
        args:["--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND"]});
    try {
        result.sha256=digest("sha256").update(fs.readFileSync(app)).digest("hex");
        for (const lang of ["en","ru"]) {
            const page=await browser.newPage({offline:true,serviceWorkers:"block",viewport:{width:1280,height:900}});
            page.setDefaultTimeout(5000);
            page.on("pageerror",e=>result.errors.push(e.message));
            page.on("request",r=>{if(!/^(file:|blob:)/.test(r.url()))result.requests.push(r.url());});
            page.on("download",item=>result.downloads.push(item.suggestedFilename()));
            try { await scenario(page,lang); }
            catch (error) {
                save("failure.txt",await page.innerText("body"));
                await page.screenshot({path:file("failure.png")});
                throw error;
            } finally { await page.close(); }
        }
        assert.deepEqual(result.errors,[]);
        assert.deepEqual(result.requests,[]);
        assert.equal(result.failures.length,18);
        assert.equal(result.downloads.length,22);
        assert.equal(result.screens.length,80);
        assert.equal(result.print.length,4);
        console.log("Checked",numbers.size,"incident references,",result.screens.length,"viewports and",result.print.length,"print records.");
    } finally {
        save("result.json",JSON.stringify(result,null,2));
        await browser.close();
    }
})().catch(error=>{console.error(error);process.exitCode=1;});
