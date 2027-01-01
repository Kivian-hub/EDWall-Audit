const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const fs = require("node:fs"), path = require("node:path"), {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const [origin, dest, portable, ...jobs] = process.argv.slice(2);
const errors = [], downloads = [];
const file = value => path.join(dest, value);
async function capture(p, id) {
    const body = await p.locator("body").innerText();
    fs.writeFileSync(file(id + ".txt"), body);
    fs.writeFileSync(file(id + ".html"), await p.content());
    await p.screenshot({path:file(id + ".png"), fullPage:true});
    assert(!/PS-01|process_started|worker_stopped|ACCESS_DENIED|access_changed|IDEMPOTENCY_CONFLICT|cancel_undone|ambiguousReason|cellLoading/.test(body), id);
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), id);
}
async function download(p, selector, name) {
    const [dl] = await Promise.all([p.waitForEvent("download"), p.click(selector)]);
    downloads.push([name, dl.suggestedFilename()]);
    await dl.saveAs(file(name));
    return fs.readFileSync(file(name), "utf8");
}
async function run(p, ext, profile) {
    if (profile) {
        await p.setInputFiles("#profile", file(profile));
        await p.waitForFunction(() => document.querySelector("#profile-note").innerText.includes("1.0.0"));
    }
    for (const [id, name] of [["#source", "Orders"], ["#right", "Assignments"]]) {
        await p.setInputFiles(id, file(name + "." + ext));
    }
    await p.click("#run");
    await p.waitForSelector("#result-files:not([hidden])");
    assert.match(await p.innerText("#group-ambiguous"), /14$/);
    assert.match(await p.innerText("#group-unassigned"), /2$/);
    await p.click("#group-unassigned");
    assert.equal(await p.locator("#register button").count(), 2);
    await p.click("#group-ambiguous");
    await p.fill("#key-filter", "00");
    await p.click("#next");
    await p.click("#register button:has-text('0013')");
    assert.equal(await p.innerText("#case-key"), "0013");
    assert.equal(await p.locator("#register button").count(), 4);
}
async function sameRow(p) {
    assert.equal(await p.inputValue("#filter"), "ambiguous");
    assert.equal(await p.inputValue("#key-filter"), "00");
    assert.equal(await p.innerText("#register button[aria-pressed=true]:focus"), "0013");
    assert.equal(await p.locator("#register button").count(), 4);
}
async function signIn(p, route, actor, job) {
    await p.goto(origin + "/" + route);
    await p.fill("#name", actor);
    await p.fill("#password", process.env.TRAINING_LOGIN);
    await p.click("#login button");
    await p.click("#jobs button[data-job='" + job + "']");
    await p.waitForSelector("#job-interruption");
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
        p.setDefaultTimeout(7500);
        p.on("pageerror", e => {errors.push(e.message); console.error(e.message);});
        return p;
    };
    let p;
    try {
        for (const [lang, width, ui, ext, job] of [
            ["en", 1440, "studio&theme=light", "csv", jobs[0]],
            ["ru", 800, "studio&theme=dark", "xlsx", jobs[1]],
        ]) {
            const route = "?lang=" + lang + "&ui=" + ui;
            const url = pathToFileURL(portable).href + route;
            const profile = lang + "-profile.json", history = lang + "-history.json";
            const note = lang === "ru" ? "Проверить обе бригады" : "Check both teams";
            p = await page(width);
            await p.goto(url);
            await p.click("#workspace-reconciliation");
            await run(p, ext);
            await capture(p, lang + "-review");
            for (const escape of [true, false]) {
                await p.click("#case-open");
                await p.waitForSelector("#fragment-values [data-selected] dd");
                const locator = await p.innerText("#fragment-summary");
                assert(locator.includes("0013") && locator.includes("B14") && locator.includes("Orders." + ext), locator);
                assert.equal(await p.innerText("#fragment-values [data-selected] dd"), "1.500");
                if (escape) {
                    await capture(p, lang + "-fragment");
                    await p.keyboard.press("Escape");
                } else await p.click("#source-fragment button");
                await sameRow(p);
            }
            await p.click("#case-discuss");
            await p.fill("#handover-reply", note);
            await p.click("#handover-history-add");
            assert.match(await p.innerText("#handover-history-status"), /before closing|Перед закрытием/);
            const saved = JSON.parse(await download(p, "#handover-history-save", history));
            assert.equal(saved.comments[0].id, "0013");
            assert.match(await p.innerText("#handover-history-status"), /Download requested|Запрошено скачивание/);
            await capture(p, lang + "-saved");
            await p.click("#result-files summary");
            await download(p, "#save-profile", profile);
            const report = JSON.parse(await download(p, "#save-report", lang + "-reconciliation.json"));
            assert.equal(report.contributions.length, 17);
            const readable = await download(p, "#save-review", lang + "-rows.csv");
            assert.equal(readable.trim().split("\n").length, 18);
            assert(readable.includes(lang === "ru" ? "Спорно" : "Ambiguous"));
            assert(!readable.includes("ambiguous") && readable.includes('"0013","1.500"'));
            const csv = await download(p, "#save-details", lang + "-details.csv");
            assert(csv.includes("0013") && csv.includes("0017"));
            const packet = JSON.parse(await download(p, "#handover-save", lang + "-packet.json"));
            assert.equal(packet.sha256, saved.sha256);
            await p.context().close();
            p = await page(width);
            await p.goto(url);
            await p.click("#workspace-reconciliation");
            await run(p, ext, profile);
            await p.click("#case-discuss");
            await p.setInputFiles("#handover-history-load", file(history));
            await p.waitForSelector("#handover-history li");
            assert.equal(await p.innerText("#handover-history p"), note);
            assert.match(await p.innerText("#handover-history-status"), /opened from file|открыта из файла/);
            await p.click("#handover-history button");
            await sameRow(p);
            await capture(p, lang + "-restored");
            await p.setInputFiles("#handover-history-load", {name:"other.json", mimeType:"application/json",
                buffer:Buffer.from(JSON.stringify({...saved, sha256:"0".repeat(64)}))});
            await p.waitForFunction(() => /rejected|отклонена/.test(document.querySelector("#handover-history-status").innerText));
            assert.equal(await p.innerText("#handover-history p"), note);
            await capture(p, lang + "-rejected");
            await p.context().close();

            p = await page(width);
            await signIn(p, route, "Carol", job);
            assert(await p.isHidden("#recover"));
            const denied = await p.evaluate(async id => (await fetch("/api/jobs/" + id + "/recover",
                {method:"POST", headers:{"Content-Type":"application/json"}, body:'{"expected":2}'})).status, job);
            assert.equal(denied, 403);
            await capture(p, lang + "-read");
            await p.context().close();
            p = await page(width);
            await signIn(p, route, "Alice", job);
            await p.waitForSelector("#recover");
            await capture(p, lang + "-interrupted");
            await p.click("#recover");
            await p.click("#start");
            await p.waitForSelector("#downloads a", {timeout:20000});
            await capture(p, lang + "-completed");
            const data = JSON.parse(await download(p, "#downloads a[href$='/report.json']", lang + "-server.json"));
            assert.equal(data.reconciliation.contributions.length, 17);
            const serverRows = await download(p, "#downloads button", lang + "-jobs.csv");
            assert(serverRows.includes(lang === "ru" ? "Без назначения" : "Unassigned"));
            assert(!serverRows.includes("unassigned") && serverRows.includes('"0017","1.500"'));
            await download(p, "#downloads a[href$='/detail.csv']", lang + "-server.csv");

            // Lose the reply only after the server committed the job. Retry the same form.
            const originalSize = await p.locator("#jobs button").count();
            await p.fill("#profile-id", "PS-01");
            await p.fill("#revision", "1");
            await p.setInputFiles("#source", file("Orders.csv"));
            await p.setInputFiles("#right", file("Assignments.csv"));
            let lost;
            await p.route("**/api/jobs", async route => {
                assert.equal(route.request().method(), "POST");
                const response = await route.fetch();
                assert.equal(response.status(), 201);
                lost = (await response.json()).id;
                await route.abort("failed");
            }, {times:1});
            await p.click("#enqueue");
            await p.waitForSelector("#notice[data-error=true]");
            assert.match(await p.innerText("#notice"), /response was lost|Ответ не получен/);
            await capture(p, lang + "-retry");
            await p.click("#enqueue");
            await p.waitForSelector("#jobs button[data-job='" + lost + "'][aria-pressed=true]");
            assert.equal(await p.locator("#jobs button").count(), originalSize + 1);
            await p.click("#cancel");
            await p.click("#confirm-ok");
            await p.waitForSelector("#uncancel");
            await capture(p, lang + "-cancelled");
            await p.click("#uncancel");
            await p.waitForSelector("#start");
            assert.equal(await p.locator("#jobs button").count(), originalSize + 1);
            await p.click("#cancel");
            await p.click("#confirm-ok");
            await p.waitForSelector("#uncancel");
            await p.context().close();
            console.log("Passed", lang, ext, width);
        }
        fs.writeFileSync(file("downloads.txt"), downloads.map(pair => pair.join(" → ")).join("\n"));
        assert.deepEqual(errors, []);
    } catch (e) {
        if (p && !p.isClosed()) await capture(p, "failure");
        throw e;
    } finally {
        await browser.close();
    }
})().catch(e => {console.error(e); process.exitCode = 1;});
