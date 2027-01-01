"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright");
const [app, lang, output] = process.argv.slice(2);
const upload = (name, csv) => ({name, mimeType: "text/csv", buffer: Buffer.from(csv)});

async function verify(browser) {
    const page = await browser.newPage({offline:true, serviceWorkers:"block"});
    page.setDefaultTimeout(9000);
    const errors = [];
    page.on("request", r => { if (/^https?:/i.test(r.url())) errors.push(r.url()); });
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(pathToFileURL(app).href + "?lang=" + lang);
    const source = page.locator("#source");
    const subtotal = page.locator("#source-subtotal");
    const filter = page.locator("#filter");
    const search = page.locator("#key-filter");
    const label = lang === "ru" ? "Сумма исходных значений по фильтру" : "Filtered source subtotal";
    const summary = () => page.innerText("#counts");
    async function load(rows) {
        await source.setInputFiles(upload("work.csv", "work_id,cost,currency\n" + rows.join("\n")));
        await page.setInputFiles("#right", upload("assignments.csv", "assignment_id,work_id,contractor\n" +
            "01,W-01,A\n02,W-02,B\n03,W-03,C\n04,W-03,D\n05,W-05,E\n"));
        await page.fill("#asOf", "2026-12-29T00:00:00Z");
        await page.press("#run", "Enter");
        await page.waitForSelector("#save-report:enabled", {state:"attached"});
    }
    async function capture(name) {
        if (!output) return;
        const file = output + "/" + name;
        await fs.writeFile(file + ".txt", await page.innerText("body"));
        await page.locator("#reconciliation-page .panel.register").screenshot({path:file + ".png"});
        await page.pdf({path:file + ".pdf", preferCSSPageSize:true});
    }
    async function download(selector) {
        const [file] = await Promise.all([page.waitForEvent("download"), page.click(selector)]);
        if (output) await file.saveAs(output + "/" + file.suggestedFilename());
        return fs.readFile(await file.path(), "utf8");
    }
    if (output) await fs.mkdir(output);
    for (const [a, b, c, sum, total] of [[35,41,200,76,329], [35,35,200,70,323], [17,23,18,40,111]]) {
        await load(["W-01,32,CU", "W-02,21,CU", "W-03," + a + ",CU", "W-04," + b + ",CU", "W-05," + c + ",CU"]);
        await page.press("#review-assignments", "Enter");
        assert.deepEqual(await page.locator("#register button").allTextContents(), ["W-03","W-04"]);
        assert.equal(await page.innerText("#register tr:first-child td:nth-child(3)"), String(2 * a));
        if (sum === 76) {
            const viewport = page.viewportSize();
            await page.selectOption("#studio-density","compact");
            for (const width of [683,800]) {
                await page.setViewportSize({width, height:850});
                const fits = await filter.evaluate(element => {
                    const style = getComputedStyle(element);
                    const canvas = document.createElement("canvas").getContext("2d");
                    canvas.font = style.font;
                    const text = canvas.measureText(element.selectedOptions[0].textContent).width;
                    return element.clientWidth >= text + parseFloat(style.paddingLeft) +
                        parseFloat(style.paddingRight) + 20 && document.documentElement.scrollWidth <= innerWidth;
                });
                assert(fits, "Distribution label must fit at " + width);
            }
            await page.setViewportSize(viewport);
            await page.selectOption("#studio-density","regular");
        }
        await capture("issues-" + sum);
        const counts = await summary();
        console.log(counts);
        assert(counts.includes("2 / 5") && counts.includes(total + " CU"));
        assert(counts.includes(label + " · " + sum + " CU"), counts);
        if (sum === 76) {
            await page.click("#result-files summary");
            const report = JSON.parse(await download("#save-report"));
            assert.equal(report.contributions.length,5);
            assert.equal(report.totals[0].source,"329");
            const csv = await download("#save-review");
            assert.equal(csv.trim().split("\n").length,6);
            assert(csv.includes('"W-05","200"'));
            await page.click("#result-files summary");
        }
        await filter.selectOption("ambiguous");
        assert.equal(await subtotal.innerText(), label + " · " + a + " CU");
        await page.click("#group-unassigned");
        assert.equal(await subtotal.innerText(), label + " · " + b + " CU");
        await search.fill("W-03");
        assert.equal(await subtotal.textContent(), "");
        assert(await subtotal.isHidden());
        assert((await summary()).includes(total + " CU"));
        await page.click("#group-all");
        assert.equal(await search.inputValue(), "");
        assert(await subtotal.isHidden());
        assert((await summary()).includes("5 / 5"));
    }
    await load(["W-01,5,USD", "W-03,0.000000000001,USD", "X-01,9999999999999999999999999999.999999999999,USD",
        "X-02,-4.00,EUR", ...Array.from({length:9}, (_,i) => "X-1" + i + ",0.5,EUR")]);
    await filter.selectOption("issues");
    const exact = label + " · 0.50 EUR · 10000000000000000000000000000.000000000000 USD";
    assert.equal(await subtotal.innerText(),exact);
    await page.click("#next");
    assert.equal(await page.locator("#register button").count(),2);
    assert.equal(await subtotal.innerText(),exact);
    await capture("second-page");
    await page.selectOption("#page-size","25");
    assert.equal(await subtotal.innerText(),exact);
    await search.fill("X-1");
    assert.equal(await subtotal.innerText(),label + " · 4.5 EUR");
    await search.fill("missing");
    assert(await subtotal.isHidden());
    assert.equal(await subtotal.textContent(),"");
    await capture("empty");
    await search.fill("");
    assert.equal(await subtotal.innerText(),exact);
    await source.setInputFiles([]);
    assert.equal(await summary(),"");
    assert.deepEqual(errors,[]);
}

(async () => {
    const browser = await chromium.launch({channel:process.env.EDWALL_BROWSER || undefined, headless:true,
        args:["--disable-background-networking","--disable-sync","--disable-component-update","--host-resolver-rules=MAP * ~NOTFOUND"]});
    try { await verify(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
