"use strict";

// An independent file-origin peer. No installed Handover checkout required.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright");

const work = process.argv[2];
const app = path.join(work, "Apps", "Audit", "EDWall-Audit-Portable-0.1.0rc8", "Audit-Portable.html");
const receiver = path.join(work, "Apps", "Handover", "Handover.html");
const sha = value => createHash("sha256").update(value).digest("hex");
const upload = (name, body) => ({name, mimeType: "text/plain", buffer: Buffer.from(body)});

function peer(mode) {
    return '<!doctype html><body>waiting<script>' + [
        'const sender = window.opener, nonce = location.hash.slice(7);',
        'function ready(token) {',
        ' const {port1, port2} = new MessageChannel();',
        ' port1.onmessage = ({data}) => {',
        '  if (token !== nonce || data.type !== "edwall.audit.send.v1" || data.nonce !== nonce) throw Error("bad route");',
        '  document.body.textContent = JSON.stringify(data.packet);',
        '  const receipt = {type:"edwall.audit.receipt.v1", nonce, status:"received",',
        '    sha256:data.packet.sha256, count:data.packet.payload.rows.length};',
        mode === "corrupt" ? '  receipt.count++;' : '',
        '  port1.postMessage(receipt);',
        '  window.commentPort = port1;',
        '  port1.onmessage = ({data}) => { window.commentAck = data; };',
        ' };',
        ' sender.postMessage({type:"edwall.audit.ready.v1", nonce:token}, "*", [port2]);',
        '}',
        'ready("invalid");',
        mode === "hold" ? 'window.resume = () => ready(nonce);' : 'ready(nonce);',
        'window.opener = null;',
    ].join("\n") + '</script></body>';
}

async function main() {
    const browser = await chromium.launch({channel: process.env.EDWALL_BROWSER || undefined,
        headless: process.env.EDWALL_HEADED !== "1", args: ["--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--host-resolver-rules=MAP * ~NOTFOUND"]});
    try {
        const ctx = await browser.newContext({offline: true, serviceWorkers: "block",
            viewport: {width: 800, height: 870}, acceptDownloads: true});
        const errors = [];
        ctx.on("request", req => { if (/^https?:/i.test(req.url())) errors.push(req.url()); });
        ctx.on("page", page => page.on("pageerror", error => errors.push(error.message)));
        const page = await ctx.newPage();
        page.setDefaultTimeout(9000);
        await fs.mkdir(path.dirname(receiver), {recursive: true});
        await page.goto(pathToFileURL(app).href + "?lang=en&theme=dark&ui=atlas&target=https%3A%2F%2Fexample.invalid");
        const source = "work_id,cost,currency\nB,12345678901234567.09,RUB\nA,0.01,RUB\n";
        const header = "assignment_id,work_id,contractor\n";
        const right = header + '0002,A,Группа\n0001,B,"Design, LLC"\n';
        const button = action => page.locator("#handover-" + action);
        const status = message => button("status").filter({hasText: message}).waitFor();
        async function calculate(assignments) {
            await page.setInputFiles("#source", upload("work.csv", source));
            await page.setInputFiles("#right", upload("actual.csv", assignments));
            await page.fill("#asOf", "2026-12-26T11:35:00.123Z");
            await page.click("#run");
            await page.waitForSelector("#handover-send:enabled");
        }
        async function download(action) {
            const [file] = await Promise.all([page.waitForEvent("download"), button(action).click()]);
            const raw = await fs.readFile(await file.path(), "utf8");
            const data = JSON.parse(raw);
            assert.equal(raw, JSON.stringify(data));
            return data;
        }
        async function send(mode, ui) {
            await fs.writeFile(receiver, peer(mode));
            const next = page.waitForEvent("popup");
            await button("send").focus();
            await page.keyboard.press("Enter");
            const popup = await next;
            await popup.waitForLoadState("domcontentloaded");
            assert.match(popup.url(), /\/Apps\/Handover\/Handover\.html\?lang=en&theme=dark#audit=[a-f0-9]{32}$/);
            assert.equal(new URL(popup.url()).searchParams.has("ui"), false);
            return popup;
        }

        assert(await button("send").isDisabled());
        await calculate(right);
        assert.equal(await page.getAttribute("html", "data-interface"), "studio");
        const initial = await send("accept", "studio");
        await status("confirmed receipt");
        await initial.close();
        await page.selectOption("#studio-density","compact");
        await page.selectOption("#theme", "auto");
        await page.emulateMedia({colorScheme: "light"});
        await page.waitForSelector('html[data-interface="studio"][data-theme="light"]');
        await page.emulateMedia({colorScheme: "dark"});
        await page.waitForSelector('html[data-theme="dark"]');
        await page.selectOption("#theme", "dark");
        await page.click("#workspace-preview");
        await page.keyboard.press("Control+k");
        assert.equal(await page.evaluate(() => document.activeElement.id), "key-filter");
        assert.equal(await page.locator("#register tr").count(), 2);
        await page.fill("#key-filter", "A");
        await button("attest").check();
        await button("save").click();
        await status("Enter the reviewer");
        await button("reviewer").fill("Reviewer");
        await button("reason").fill("Checked assignments");
        const saved = await download("save");
        const {rows, inputs, review} = saved.payload;
        assert.equal(saved.schema, "edwall.audit.review.v1");
        assert.equal(saved.sha256, sha(JSON.stringify(saved.payload)));
        assert.deepEqual(saved.payload.issues, []);
        assert.deepEqual(inputs, [{name: "work.csv", sha256: sha(source)}, {name: "actual.csv", sha256: sha(right)}]);
        assert.deepEqual(rows.map(r => r.id), ["B", "A"]);
        assert.deepEqual(rows[0].recipients, [{assignment: "0001", recipient: '["Design, LLC"]', amount: "12345678901234567.09"}]);
        assert.equal(saved.payload.totals[0].source, "12345678901234567.10");
        assert.deepEqual(review, {reviewer: "Reviewer", reason: "Checked assignments"});
        const corrupt = await send("corrupt", "studio");
        await status("does not match");
        assert(await button("receipt").isHidden());
        await corrupt.close();
        const popup = await send("accept", "studio");
        await status("confirmed receipt");
        assert.deepEqual(JSON.parse(await popup.innerText("body")), saved);
        const receipt = await download("receipt");
        assert.equal(receipt.sha256, saved.sha256);
        assert.equal(receipt.count, 2);
        assert.equal(receipt.nonce, new URL(popup.url()).hash.slice(7));
        const comment = {type: "edwall.audit.comment.v1", nonce: receipt.nonce, sha256: receipt.sha256,
            id: "B", comment: "<b>Уточнить</b> значение."};
        for (const wrong of [{nonce: "x"}, {id: "unknown"}, {sha256: "0".repeat(64)}, {comment: "x".repeat(1001)}]) {
            await popup.evaluate(msg => window.commentPort.postMessage(msg), {...comment, ...wrong});
        }
        await page.fill("#key-filter", "A");
        await popup.evaluate(msg => window.commentPort.postMessage(msg), comment);
        await status("Comment received");
        await popup.waitForFunction(() => window.commentAck);
        assert.deepEqual(await popup.evaluate(() => window.commentAck),
            {type: "edwall.audit.comment-receipt.v1", nonce: receipt.nonce, sha256: receipt.sha256,
                id: "B", status: "received"});
        assert.equal(await button("comment").innerText(), comment.comment);
        assert.equal(await button("comment").locator("b").count(), 0);
        assert.deepEqual(await download("save-comment"), comment);
        await button("show-row").click();
        assert.equal(await page.innerText('#register [aria-pressed="true"]'), "B");
        assert.match(await page.innerText("#evidence"), /work.csv#B2/);
        assert.deepEqual(await download("save"), saved);
        await popup.close();
        for (const [hash, expected] of [["0".repeat(64), "does not match"], [saved.sha256, "confirmed receipt"]]) {
            await button("load-receipt").setInputFiles(upload("receipt.json",
                JSON.stringify({...receipt, nonce: "", sha256: hash})));
            await status(expected);
        }

        await page.setInputFiles("#view", upload("wrong.csv", "wrong,columns\n"));
        await page.waitForSelector('#view-status[data-tone="error"]');
        const invalid = await download("save");
        assert(invalid.payload.blocked && invalid.payload.issues.includes("INVALID_VIEW"));
        assert.equal(invalid.payload.review, null);
        await calculate(header + "001,A,X\n002,A,Y\n");
        assert(await button("attest").isHidden());
        const blocked = await download("save");
        assert.equal(blocked.payload.blocked, true);
        assert.deepEqual(blocked.payload.rows.map(r => r.recipients.length), [0, 2]);
        assert.deepEqual(blocked.payload.issues.sort(), ["AMBIGUOUS", "UNASSIGNED"]);
        assert(await button("feedback").isHidden());
        await button("load-comment").setInputFiles(upload("old.json", JSON.stringify({...comment, nonce: ""})));
        await status("comment does not match");
        const manual = {...comment, nonce: "", id: "A", sha256: blocked.sha256};
        await button("load-comment").setInputFiles(upload("manual.json", JSON.stringify(manual)));
        await status("Comment received");
        assert.deepEqual(await download("save-comment"), manual);
        const history = await download("history-save");
        assert.equal(history.comments.length, 1);
        const extra = {...history.comments[0], clock: 3, key: "a".repeat(32), from: "Audit", comment: "Reply"};
        const invalidHistory = {...history, comments: [extra, {...extra, key:"b".repeat(32), id:"unknown"}]};
        await button("history-load").setInputFiles(upload("bad.json", JSON.stringify(invalidHistory)));
        await button("history-status").filter({hasText:"rejected"}).waitFor();
        assert.equal(await button("history").locator("li").count(), 1);
        const validHistory = {...history, comments: [...history.comments, extra]};
        await button("history-load").setInputFiles(upload("history.json", JSON.stringify(validHistory)));
        await button("history-status").filter({hasText:"Imported"}).waitFor();
        assert.equal(await button("history").locator("li").count(), 2);
        await button("history").locator("button").first().click();
        assert.equal(await page.innerText('#register [aria-pressed="true"]'), "A");
        await page.selectOption("#studio-density","regular");
        const hold = await send("hold", "studio");
        await page.fill("#scope", "changed");
        await hold.evaluate(() => window.resume());
        await page.waitForTimeout(100);
        assert.equal(await hold.innerText("body"), "waiting");
        assert(await button("receipt").isHidden());
        assert(await button("send").isDisabled() && await button("save").isDisabled());
        await calculate(right);
        await page.locator("#scope").evaluate(el => { el.value = "silent change"; });
        await button("send").click();
        await status("Inputs changed");
        assert(await button("send").isDisabled());
        await calculate(right);
        await page.evaluate(() => { window.open = () => null; });
        await button("send").click();
        await status("Handover is unavailable");
        assert.equal((await download("save")).payload.review, null);
        assert.deepEqual(errors, []);
    } finally {
        await browser.close();
    }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
