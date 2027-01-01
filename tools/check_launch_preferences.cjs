"use strict";
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

async function verify(url, language) {
    const browser = await chromium.launch({channel:process.env.EDWALL_BROWSER || "msedge"});
    try {
        const context = await browser.newContext({offline:url.startsWith("file:"),viewport:{width:1366,height:768}});
        const errors=[];
        context.on("weberror",error=>errors.push(error.error().message));
        async function open(link) {
            const page=await context.newPage();
            await page.goto(link);
            await page.locator("#studio-density").waitFor({state:"attached"});
            return page;
        }
        async function check(page,lang,theme,ui) {
            assert.equal(await page.locator("html").getAttribute("lang"),lang);
            assert.equal(await page.locator("#theme").inputValue(),theme);
            assert.equal(await page.locator("#interface").count(),0);
            assert.equal(await page.locator("html").getAttribute("data-interface"),ui);
        }
        async function select(page,id,key) {
            const field=page.locator("#"+id);
            await field.press(key);
            await field.press("Enter");
        }
        const original=await open(url);
        await select(original,language,"End");
        await select(original,"theme","End");
        await select(original,"studio-density","End");
        await check(original,"ru","dark","studio");
        await original.close();
        const linked=await open(url+"?lang=en&ui=eims&theme=auto");
        await check(linked,"en","auto","studio");
        await linked.close();
        const standalone=await open(url);
        await check(standalone,"ru","dark","studio");
        await standalone.close();
        const manual=await open(url+"?lang=en&ui=eims&theme=auto");
        await select(manual,language,"End");
        await select(manual,"theme","End");
        await select(manual,"studio-density","End");
        await manual.reload();
        await check(manual,"ru","dark","studio");
        assert.deepEqual(errors,[]);
    } finally {await browser.close();}
}
const target=process.argv[2];
const file=!/^https?:/.test(target);
verify(file?pathToFileURL(target).href:target,file?"lang":target.endsWith("/preview")?"preview-language":"language")
    .catch(error=>{console.error(error);process.exitCode=1;});
