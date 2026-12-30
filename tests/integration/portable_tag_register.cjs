"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright");

async function checkInbox(browser, file) {
    const {createHash} = require("node:crypto");
    const hash = bytes => createHash("sha256").update(bytes).digest("hex");
    const opener = await browser.newPage({offline: true, serviceWorkers: "block"});
    const nonce = "01".repeat(16);
    const target = pathToFileURL(file("Audit.html")).href + "?lang=en#edwall-3d=" + nonce;
    await fs.writeFile(file("3D.html"), '<input type="file"><button>Send</button><script>' +
        'let ref;document.querySelector("button").onclick=()=>ref=open(' + JSON.stringify(target) + ');' +
        'window.onmessage=async e=>{if(e.source!==ref||e.data.receiver!=="Audit")return;' +
        'const port=e.ports[0];port.onmessage=e=>window.receipt=e.data;' +
        'const bytes=await document.querySelector("input").files[0].arrayBuffer();' +
        'port.postMessage({...window.envelope,bytes},[bytes])};</script>');
    await opener.goto(pathToFileURL(file("3D.html")).href);
    async function deliver(name, count, patch, valid = !patch) {
        const sha256 = hash(await fs.readFile(file(name)));
        await opener.setInputFiles("input", file(name));
        await opener.evaluate(data => { window.envelope = data; window.receipt = null; }, {
            type: "edwall.portable.send.v1", sender: "3D", receiver: "Audit", nonce, source:"model",
            standard: {project: "P-001", revision: "R07"}, count, sha256, ...patch,
        });
        const [result] = await Promise.all([opener.waitForEvent("popup"), opener.click("button")]);
        await opener.waitForFunction(() => window.receipt);
        const receipt = await opener.evaluate(() => window.receipt);
        assert.equal(await result.evaluate(() => !opener && !location.hash), true);
        assert.deepEqual(receipt, {type: "edwall.portable.receipt.v1", nonce, sha256: patch?.sha256 ?? sha256,
            status: valid ? "received" : "rejected", count: valid ? count : 0});
        if (!valid) {
            assert.equal(await result.inputValue("#scope"), "PS-01");
            assert(await result.isDisabled("#handover-send"));
        }
        return result;
    }
    for (const patch of [{source:"document"},{source:undefined},{nonce: "x"}, {sender: "other"}, {standard: {}}, {count: 2}, {sha256: "0".repeat(64)}]) {
        await (await deliver("small.xlsx", 3, patch)).close();
    }
    const large = await deliver("Model.xlsx", 1200);
    assert.match(await large.innerText("#counts"), /1200 tags/);
    assert.doesNotMatch(await large.innerText("#counts"), /1200 count/);
    await large.close();
    function seal(tags) {
        const events = tags.map((tag,i) => ({
            id:"ref-" + i, parent:"", tag, document:"Pump.pdf", revision:"A", origin:"mention",
            module:"3D", sha256:"a".repeat(64), page:1, fragment:tag, locator:"", note:"",
            author:"", at:"", action:"found",
        }));
        // A publication can be reused for a different engineering project.
        const registry = {schema:"edwall.document-links.v1",project:"Station",events};
        return {registry,sha256:hash(JSON.stringify(registry))};
    }
    const documentLinks = seal(['001,"Д"', "Case-2"]);
    for (const bad of [documentLinks,seal(["case-2"]),{...documentLinks,sha256:"0".repeat(64)}]) {
        await (await deliver("small.xlsx",3,{documentLinks:bad})).close();
    }
    const page = await deliver("small.xlsx", 3);
    assert.equal(await page.inputValue("#scope"), "P-001/R07");
    async function save() {
        const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#handover-save")]);
        return JSON.parse(await fs.readFile(await dl.path(), "utf8"));
    }
    const {payload} = await save();
    assert(!Object.hasOwn(payload,"documentLinks"));
    assert(await page.isHidden("#share-document-choice"));
    assert.equal(payload.inputs[1].sha256, hash(await fs.readFile(file("small.xlsx"))));
    assert.equal(payload.totals[0].source, "3");
    assert.equal(payload.totals[0].id, "count");
    assert(payload.blocked && payload.issues.includes("MULTIPLE_GLOBAL_IDS"));
    assert.deepEqual(payload.rows.map(r => r.distribution), ["unique", "unassigned", "ambiguous"]);
    assert.equal(payload.rows[0].id, '001,"Д"');
    assert.deepEqual(payload.rows.map(r => JSON.parse(r.recipients[0].recipient)[0]), ["000AB", "", "A, B"]);
    assert(await page.isHidden("#handover-attest"));
    const upload = text => page.setInputFiles("#model-works", {name: "costs.csv", mimeType: "text/csv",
        buffer: Buffer.from(text)});
    await upload("wrong,columns\nx,y\n");
    await page.locator("#model-status").filter({hasText:"not applied"}).waitFor();
    assert.deepEqual((await save()).payload, payload);
    await upload('work_id,cost,currency\n"001,""Д""",12345678901234567.01,RUB\n');
    await page.locator("#profile-note").filter({hasText:"Costs by model tag"}).waitFor();
    await page.selectOption("#lang","ru");
    assert.match(await page.innerText("#profile-note"), /Стоимость по тегам модели/);
    await page.selectOption("#lang","en");
    const actual = (await save()).payload;
    assert.equal(actual.profile,"3D-Tag-costs@1.0.0");
    assert.equal(actual.rows[0].source, "12345678901234567.01");
    assert.equal(actual.inputs[1].sha256, payload.inputs[1].sha256);
    assert.equal(actual.rows[0].recipients[0].recipient, '["000AB"]');
    assert(!actual.blocked);
    assert(!Object.hasOwn(actual,"documentLinks"));
    await page.click("#model-options details summary");
    assert(await page.isVisible("#scope"));
    assert.equal(await page.inputValue("#scope"), "P-001/R07");
    await page.fill("#scope", "changed");
    assert(await page.isHidden("#model-options"));
    assert(await page.isDisabled("#handover-send"));
    await page.close();
}

async function main() {
    const browser = await chromium.launch({channel: process.env.EDWALL_BROWSER || undefined,
        headless: process.env.EDWALL_HEADED !== "1", args: ["--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--host-resolver-rules=MAP * ~NOTFOUND"]});
    const file = name => path.join(process.argv[2], name);
    try {
        await checkInbox(browser, file);
        const page = await browser.newPage({offline: true, serviceWorkers: "block", acceptDownloads: true});
        page.setDefaultTimeout(15000);
        await page.goto(pathToFileURL(file("Audit.html")).href);
        await page.setInputFiles("#source", file("Work.csv"));
        await page.setInputFiles("#right", file("Model.xlsx"));
        await page.waitForSelector("#right-sheet-0");
        assert.equal(await page.inputValue("#right-sheet-0"), "Tag Register");
        assert.equal(await page.isVisible("#source-sheets"), false);
        assert.equal(await page.isVisible("#result-files"), false);
        await page.setInputFiles("#profile", file("profile.json"));
        await page.locator("#profile-note").filter({hasText: "Model"}).waitFor();
        const scope = await page.inputValue("#scope");
        page.once("dialog", async dialog => {
            assert.equal(dialog.type(), "prompt");
            assert(dialog.message().includes(scope));
            await dialog.accept(scope);
        });
        await page.click("#run");
        await page.waitForSelector("#handover-save:enabled");
        assert.equal(await page.isVisible("#result-files"), true);
        const [download] = await Promise.all([page.waitForEvent("download"), page.click("#handover-save")]);
        const {payload} = JSON.parse(await fs.readFile(await download.path(), "utf8"));
        assert.equal(payload.rows[0].recipients[0].recipient, '["Глобальный & 1201"]');
        assert(payload.rows[0].locators.includes("Model.xlsx#Tag Register!J1201"));
        assert(!payload.blocked);

        const rejected = await page.evaluate(async () => {
            const bytes = new Uint8Array(await document.querySelector("#right").files[0].arrayBuffer());
            const path = "xl/worksheets/sheet1.xml";
            const bad = [];
            async function check(name, fn) {
                try { await fn(); } catch (error) {
                    if (error.message === "INVALID_XLSX") bad.push(name);
                }
            }
            await check("ordinary cap", () => readZip(bytes)(path));
            await check("wrong sheet", () => readTagRegister({sheet: "Other", tagSheet: {path, bytes}}));
            await check("unsafe prolog", () => tagPreamble('<!DOCTYPE worksheet><worksheet xmlns="' + sheetNS + '">'));
            await check("unknown entity", () => tagText("&xxe;"));
            await check("cell limit", () => tagText("x".repeat(32768)));
            await check("formula", () => tagRow('<row r="2"><c r="A2"><f>1+1</f></c>', 2));
            await check("wrong row", () => tagRow('<row r="2"><c r="A3" t="inlineStr"><is><t>X</t></is></c>', 2));
            const view = new DataView(bytes.buffer);
            for (let i = 0; i < bytes.length - 46; i++) {
                if (view.getUint32(i, true) !== 0x02014b50 || view.getUint32(i + 24, true) <= limit) continue;
                view.setUint32(i + 24, tagSheetLimit + 1, true);
                await check("expanded cap", () => readZip(bytes)(path, () => {}));
                view.setUint32(i + 24, 1, true);
                await check("understated length", () => readZip(bytes)(path, () => {}));
                break;
            }
            return bad;
        });
        assert.deepEqual(rejected, ["ordinary cap", "wrong sheet", "unsafe prolog", "unknown entity", "cell limit",
            "formula", "wrong row", "expanded cap", "understated length"]);
    } finally {
        await browser.close();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
