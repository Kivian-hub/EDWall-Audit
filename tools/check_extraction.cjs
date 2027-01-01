const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const fs = require("node:fs"), path = require("node:path"), {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const [origin, dest, portable] = process.argv.slice(2);
const errors = [];
const file = value => path.join(dest, value);
const names = JSON.parse(fs.readFileSync(file("names.json")));
async function capture(p, id) {
    const body = await p.locator("body").innerText();
    fs.writeFileSync(file(id + ".txt"), body);
    fs.writeFileSync(file(id + ".html"), await p.content());
    await p.screenshot({path:file(id + ".png"), fullPage:true});
    assert(!/equipment-two-row|equipment-report|records\[|AMBIGUOUS_|UNSUPPORTED_|REQUEST_FAILED|ACCESS_DENIED|AU-5|documentFields\./.test(body), id);
    const fields = await p.locator("#preview-fields td:first-child").allTextContents();
    assert(!fields.some(value => /factId|reportedCell/.test(value)), id);
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), id);
}
async function preview(p, route, user) {
    await p.goto(origin + "/" + route);
    await p.fill("#name", user);
    await p.fill("#password", process.env.TRAINING_LOGIN);
    await p.click("#login button");
    await p.waitForSelector("#logout");
    await p.goto(origin + "/preview" + route);
    await p.waitForSelector("#preview-source:enabled");
}
async function compare(p, lang, name) {
    const row = p.locator("#preview-fields tr").filter({hasText:/160/}).first();
    assert.match(await row.innerText(), /[Aa]utomatically|автоматически/);
    await row.locator("td:nth-child(2) summary").click();
    assert(await row.locator("button").first().isDisabled());
    await row.locator("textarea").fill(lang === "ru" ? "Сверена мощность" : "Checked power");
    await row.locator("button").first().click();
    assert.match(await row.innerText(), /Checked manually|Сверено вручную/);
    await capture(p, lang + "-checked-" + name);
    await row.locator("td:nth-child(2) summary").click();
    await row.locator("textarea").fill(lang === "ru" ? "Требуется пояснение поставщика" : "Ask the supplier");
    await row.locator("button").last().click();
    assert.match(await row.innerText(), /Disputed|Спорно/);
    assert.doesNotMatch(await row.innerText(), /Checked manually|Сверено вручную/);
}
async function select(p, kind, original) {
    const option = p.locator("#preview-template option[data-key^='" + names[kind] + "@']");
    await p.selectOption("#preview-template", await option.getAttribute("value"));
    await p.selectOption("#preview-source", original.replace(".", "-"));
    assert.equal(await p.locator("#preview-fields tr").count(), 0);
}
async function extract(p) {
    const [response] = await Promise.all([p.waitForResponse(r => r.url().endsWith("/api/templates/extract")),
        p.click("#preview-run")]);
    await p.waitForSelector("#preview-run:enabled");
    return response;
}
async function checkEmpty(p) {
    const empty = p.locator("#preview-fields tr").filter({hasText:/Not extracted|Не извлечено/});
    assert.equal(await empty.count(), 1);
    assert.equal(await empty.locator("button").count(), 0);
    assert(!((await p.innerText("#preview-fields")).includes("null")));
}
(async () => {
    const browser = await chromium.launch({channel:"msedge", headless:true, args:["--disable-background-networking"]});
    const page = async width => {
        const ctx = await browser.newContext({viewport:{width, height:900}, acceptDownloads:true});
        await ctx.route("**/*", r => {
            const url = r.request().url();
            if (!url.startsWith("file:") && !url.startsWith("blob:") && new URL(url).origin !== origin) {
                errors.push(url);
                return r.abort();
            }
            return r.continue();
        });
        const p = await ctx.newPage();
        p.setDefaultTimeout(9000);
        p.on("pageerror", e => {errors.push(e.message); console.error(e.message);});
        return p;
    };
    let p;
    try {
        for (const [lang, width, ui] of [["en", 1440, "studio&theme=light"], ["ru", 800, "studio&theme=dark"]]) {
            const route = "?lang=" + lang + "&ui=" + ui;
            p = await page(width);
            await preview(p, route, "Olga");
            for (const kind of ["pdf", "docx", "xml", "xlsx"]) {
                for (const rev of ["R1", "R2", "R3"]) {
                    const original = rev + "." + kind;
                    const name = lang + "-" + rev + "-" + kind;
                    await select(p, kind, original);
                    const response = await extract(p);
                    const data = await response.json();
                    fs.writeFileSync(file(name + ".json"), JSON.stringify(data, null, 2));
                    if (rev === "R3") {
                        assert.equal(response.status(), 400, JSON.stringify(data).slice(0, 180));
                        assert(await p.isVisible("#preview-error"));
                        assert.equal(await p.locator("#preview-fields tr").count(), 0);
                    } else {
                        assert.equal(response.status(), 200, JSON.stringify(data).slice(0, 180));
                        assert.equal(data.source.path, original);
                        const rows = await p.locator("#preview-fields tr").allTextContents();
                        assert(rows.length > 4 && rows.every(row => row.includes("1.1.0") && row.includes(original)), name);
                        const record = data.records.find(row => row.equipment.value === "EQ-01");
                        assert.equal(String(record.power.value), rev === "R2" ? "160" : "110");
                        assert(rows.some(row => row.includes(record.power.locator)));
                        const [dl] = await Promise.all([p.waitForEvent("download"), p.click("#preview-download")]);
                        await dl.saveAs(file(name + "." + kind));
                        assert(fs.readFileSync(file(name + "." + kind)).equals(fs.readFileSync(file(original))));
                        if (rev === "R2") await compare(p, lang, kind);
                    }
                    await capture(p, name);
                }
            }
            await select(p, "json", "Readings.json");
            await extract(p);
            await checkEmpty(p);
            await capture(p, lang + "-missing");
            await p.selectOption("#preview-source", "R1-pdf");
            assert.equal(await p.locator("#preview-fields tr").count(), 0);
            assert(await p.isHidden("#preview-result"));
            // Hold the actual local response until another selection is active.
            await select(p, "pdf", "R1.pdf");
            let release, entered;
            const hold = new Promise(resolve => { release = resolve; });
            const ready = new Promise(resolve => { entered = resolve; });
            await p.route("**/api/templates/extract", async r => {
                const reply = await r.fetch();
                entered();
                await hold;
                await r.fulfill({response:reply});
            }, {times:1});
            await p.click("#preview-run");
            await ready;
            await p.selectOption("#preview-source", "R2-pdf");
            const arrived = p.waitForResponse(r => r.url().endsWith("/api/templates/extract"));
            release();
            await (await arrived).finished();
            await p.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
            assert.equal(await p.locator("#preview-fields tr").count(), 0);
            await capture(p, lang + "-changed");
            await p.context().close();

            p = await page(width);
            await preview(p, route, "Carol");
            await select(p, "xlsx", "R2.xlsx");
            await extract(p);
            assert(await p.isVisible("#preview-result"));
            assert.equal(await p.locator("#preview-fields button").count(), 0);
            await capture(p, lang + "-reader");
            const jobs = await p.context().newPage();
            await jobs.goto(origin + "/" + route);
            await jobs.waitForSelector("#logout");
            const approval = await p.context().newPage();
            await approval.goto(origin + "/e16" + route);
            await approval.waitForSelector("#identity:has-text('Carol')");
            await jobs.click("#logout");
            await jobs.waitForSelector("#login");
            await p.waitForSelector("#preview-signin");
            await approval.waitForSelector("#signed-out");
            await jobs.fill("#name", "Alice");
            await jobs.fill("#password", process.env.TRAINING_LOGIN);
            await jobs.click("#login button");
            await jobs.waitForSelector("#identity:has-text('Alice')");
            await p.bringToFront();
            assert.equal(await p.locator("#preview-fields tr").count(), 0);
            assert(!await p.locator("#preview-download").getAttribute("href"));
            assert(!(await p.innerText("body")).includes("Carol"));
            assert(!(await approval.innerText("body")).includes("Carol"));
            await capture(p, lang + "-account-change");
            await capture(approval, lang + "-review-after-logout");
            await p.reload();
            await p.waitForSelector("#preview-context:has-text('Alice')");
            assert(await p.isDisabled("#preview-run"));
            assert.equal(await p.locator("#preview-fields tr").count(), 0);
            await capture(p, lang + "-new-author");
            await p.context().close();

            p = await page(width);
            await p.goto(pathToFileURL(portable).href + route);
            await p.click("#workspace-sources");
            await p.setInputFiles("#intake-descriptor", file("delivery.json"));
            await p.setInputFiles("#intake-files", file("Readings.json"));
            await p.click("#intake-register");
            await p.waitForSelector("#intake-details");
            await p.click("#workspace-preview");
            await p.setInputFiles("#preview-template-file", file("template.json"));
            await p.click("#preview-template-upload");
            await p.click("#preview-run");
            await p.waitForSelector("#preview-fields tr");
            await checkEmpty(p);
            await capture(p, lang + "-portable");
            await p.context().close();
            console.log(lang, "8 registered extracts, 4 refusals, 8 matching originals, missing values and stale response checked.");
        }
        assert.deepEqual(errors, []);
    } catch (e) {
        if (p && !p.isClosed()) await capture(p, "failure").catch(console.error);
        throw e;
    } finally {
        await browser.close();
    }
})().catch(e => {console.error(e); process.exitCode = 1;});
