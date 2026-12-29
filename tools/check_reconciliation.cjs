"use strict";

const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright-core");
const assert = require("node:assert/strict");
const [portable, folder] = process.argv.slice(2);
const jobs = JSON.parse(fs.readFileSync(path.join(folder, "jobs.json")));

async function replay(lang) {
    const browser = await chromium.launch({
        channel:process.env.EDWALL_BROWSER || "msedge",
        args:["--disable-background-networking","--disable-component-update","--disable-sync",
              "--host-resolver-rules=MAP * ~NOTFOUND"]
    });
    try {
        const page = await browser.newPage({offline:true, serviceWorkers:"block", locale:lang === "ru" ? "ru-RU" : "en-US"});
        const errors = [];
        page.on("request", req => { if (/^https?:/i.test(req.url())) errors.push(req.url()); });
        page.on("pageerror", error => errors.push(error.message));
        await page.goto(pathToFileURL(portable).href + "?lang=" + lang);
        await page.click("#workspace-reconciliation");
        for (const job of jobs) {
            const dir = path.join(folder, job.id);
            const files = job.names.map(name => Array.from(fs.readFileSync(path.join(dir, name))));
            const output = await page.evaluate(async ({job,files}) => {
                try {
                    const inputs = await Promise.all(files.map(async (bytes,i) => {
                        const file = new File([new Uint8Array(bytes)],job.names[i]);
                        return file.name.endsWith(".xlsx") ? {table:await readInput(file,"Данные",true)} : {file,sheet:null};
                    }));
                    const result = await reconcileAsync({inputs,scope:job.scope,asOf:job.asOf,
                        restored:{profile:job.profile,calculationOptions:job.options}});
                    return {calculation:result.calculation,reconciliation:result.reconciliation,
                        detail:writeDetail(result)};
                } catch (error) {
                    return {error:error.message};
                }
            }, {job,files});
            fs.writeFileSync(path.join(dir,lang+".json"),JSON.stringify(output,null,2));
            if (output.detail) fs.writeFileSync(path.join(dir,lang+".csv"),output.detail);
        }
        assert.equal(await page.locator("html").getAttribute("lang"),lang);
        for(const ext of ["csv","xlsx"]) {
            const dir = path.join(folder,"limit-"+ext);
            await page.setInputFiles("#source",path.join(dir,"work."+ext));
            await page.setInputFiles("#right",path.join(dir,"assignments."+ext));
            await page.click("#run");
            await page.waitForSelector("#run-status[role=alert]",{timeout:5000});
            const text = await page.innerText("#run-status");
            assert(text.includes(lang==="ru"?"Слишком много цифр":"Too many digits"),text);
            assert(text.includes("B2") && !text.includes("NUMERIC_LIMIT"));
            assert(await page.isDisabled("#save-report"));
            const name=path.join(folder,"limit-"+ext+"-"+lang);
            fs.writeFileSync(name+".html",await page.content());
            fs.writeFileSync(name+".txt",await page.innerText("body"));
            await page.screenshot({path:name+".png",fullPage:true});
        }
        assert.deepEqual(errors,[]);
    } finally {
        await browser.close();
    }
}

(async () => { for(const lang of ["en","ru"]) await replay(lang); })()
    .catch(error => {console.error(error); process.exitCode=1;});
