"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

async function main() {
    const browser = await chromium.launch({channel: process.env.EDWALL_BROWSER || undefined,
        headless: process.env.EDWALL_HEADED !== "1", args: ["--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--host-resolver-rules=MAP * ~NOTFOUND"]});
    const file = name => path.join(process.argv[2], name);
    try {
        const page = await browser.newPage({offline: true, serviceWorkers: "block", acceptDownloads: true});
        page.setDefaultTimeout(15000);
        await page.goto(pathToFileURL(file("Audit.html")).href);
        await page.setInputFiles("#source", file("Work.csv"));
        await page.setInputFiles("#right", file("Model.xlsx"));
        await page.setInputFiles("#profile", file("profile.json"));
        await page.locator("#profile-note").filter({hasText: "Model"}).waitFor();
        await page.click("#run");
        await page.waitForSelector("#handover-save:enabled");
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
