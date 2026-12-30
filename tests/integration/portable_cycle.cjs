"use strict";

const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const {join} = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright");

const work = process.argv[2];
const fixture = join(__dirname, "..", "fixtures", "audit-v2");
const file = name => join(work, name);
const sha = data => createHash("sha256").update(data).digest("hex");

async function cycle() {
    const browser = await chromium.launch({
        channel: process.env.EDWALL_BROWSER || undefined,
        headless: process.env.EDWALL_HEADED !== "1",
        args: ["--disable-background-networking", "--disable-component-update", "--disable-sync",
            "--host-resolver-rules=MAP * ~NOTFOUND"],
    });
    try {
        const page = await browser.newPage({
            viewport: {width: 1440, height: 900}, offline: true, serviceWorkers: "block",
        });
        const errors = [], requests = [];
        page.setDefaultTimeout(8000);
        page.on("pageerror", err => errors.push(String(err)));
        page.on("request", request => requests.push(request.url()));
        await page.route(/^https?:/, route => route.abort());
        async function open(name) {
            await page.goto(pathToFileURL(file(name)).href);
            await page.click("#workspace-sources");
            assert.equal(await page.locator("[data-delivery]").count(), 0);
        }
        async function receive(rev, model, expected, count) {
            await page.setInputFiles("#intake-files", {
                name: "model.json", mimeType: "application/json", buffer: model,
            });
            await page.setInputFiles("#intake-descriptor", join(fixture, rev + "-descriptor.json"));
            await page.click("#intake-register");
            await page.locator("#intake-status").filter({hasText: expected}).waitFor();
            assert.equal(await page.locator("[data-delivery]").count(), count);
        }
        async function download(selector, target) {
            const pending = page.waitForEvent("download");
            await page.click(selector);
            await (await pending).saveAs(file(target));
            return fs.readFile(file(target));
        }

        const model = await fs.readFile(join(fixture, "R2-model.json"));
        const descriptor = await fs.readFile(join(fixture, "R2-descriptor.json"));
        await open("Audit.html");
        await receive("R1", await fs.readFile(join(fixture, "R1-model.json")), "Delivery registered", 1);
        await receive("R2", model.subarray(0, 24), "The source file is incomplete.", 1);
        assert.doesNotMatch(await page.innerText("#intake-status"), /SOURCE_TRUNCATED/);
        await page.selectOption("#lang","ru");
        assert.match(await page.innerText("#intake-status"), /Исходный файл получен не полностью/);
        await page.selectOption("#lang","en");
        assert.deepEqual(await download("[data-original=model]", "retained.json"),
            await fs.readFile(join(fixture, "R1-model.json")));
        await receive("R2", model, "Delivery registered", 2);
        await receive("R2", model, "Delivery repeated", 2);
        const receipt = JSON.parse(await download("#intake-receipt", "receipt.json"));
        assert.equal(receipt.revision, "R2");
        assert.equal(receipt.repeated, false);
        assert.equal(receipt.sha256, sha(descriptor));
        assert.equal(receipt.sources[0].sha256, sha(model));
        assert.deepEqual(await download("#intake-raw", "descriptor.json"), descriptor);
        const project = JSON.parse(await download("#intake-save", "project.json"));
        assert.equal(project.format, "audit-source-project-1");
        assert.equal(project.descriptors.length, 2);
        assert(project.originals.some(row => row.sha256 === sha(model)));
        await fs.mkdir(file("moved"));
        await fs.copyFile(file("Audit.html"), file("moved/Audit.html"));
        await fs.copyFile(file("project.json"), file("moved/project.json"));
        await open("moved/Audit.html");
        await page.setInputFiles("#intake-project", file("moved/project.json"));
        await page.click("#intake-open");
        await page.locator("#intake-status").filter({hasText: "Project copy opened"}).waitFor();
        assert.equal(await page.locator("[data-delivery]").count(), 2);
        await page.click('[data-delivery="2"]');
        assert.deepEqual(await download("[data-original=model]", "restored.json"), model);
        const screenshot = await page.screenshot({path: file("cycle.png"), fullPage: true});
        assert.deepEqual(errors, []);
        assert(requests.filter(url => url.startsWith("file:")).length >= 2);
        assert(requests.every(url => /^(file|blob):/.test(url)));
        const report = {browser: browser.version(), headed: process.env.EDWALL_HEADED === "1", requests,
            screenshot: sha(screenshot), bytes: screenshot.length, app: sha(await fs.readFile(file("Audit.html")))};
        await fs.writeFile(file("result.json"), JSON.stringify(report, null, 2));
    } finally {
        await browser.close();
    }
}

cycle().catch(error => { console.error(error); process.exitCode = 1; });
