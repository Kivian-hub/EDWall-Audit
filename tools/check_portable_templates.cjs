"use strict";

// Usage: node tools/check_portable_templates.cjs path/to/Audit-Portable.html
// Use the server's synthetic sources and expected field addresses. The HTML
// receives the originals through the normal file pickers, entirely offline.
const {execFileSync} = require("node:child_process");
const {pathToFileURL} = require("node:url");
const path = require("node:path");
const assert = require("node:assert/strict");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright-core");
const root = path.resolve(__dirname, "..");
const portable = process.argv[2];
if (!portable) throw Error("Supply a built Audit Portable HTML file");
const samples = String.raw`
import base64, hashlib, json, sys
sys.path[:0] = ['src', 'src/tests/AU5']
from tectum.audit import extract_json
import test_template_web as web
import test_xlsx_templates as xlsx
import test_docx_templates as docx
import test_pdf_templates as pdf
import test_xml_templates as xml
import test_regex_templates as regex

data = []
parts = []
descriptor = dict(format='audit-source-1', project='Example', supplier='Samples', scope='equipment',
                  discipline='mechanical', stage='design', generation='Originals', revision='R1',
                  mode='full', fullBase=None, previous=None, files=parts)

def add(kind, template, file, contents, extract):
    key = kind + str(len(parts) + 1)
    parts.append(dict(id=key, action='add', path=file, bytes=len(contents),
                      sha256=hashlib.sha256(contents).hexdigest()))
    expected = extract(contents, template, source=file) if extract else None
    if expected:
        expected.pop('parseLimits')
    data.append(dict(kind=kind, key=key, template=template, path=file, expected=expected,
                     payload=base64.b64encode(contents).decode('ascii')))

for kind, module, factory, cases in [
    ('docx', docx, docx.docx_bytes, [docx.R1_BLOCKS, docx.R2_BLOCKS, docx.R3_BLOCKS]),
    ('xlsx', xlsx, xlsx.workbook_bytes, [xlsx.R1_ROWS, xlsx.R2_ROWS, xlsx.AMBIGUOUS_ROWS]),
    ('pdf', pdf, pdf.pdf_bytes, [pdf.R1_LAYOUT, pdf.R2_LAYOUT, pdf.R3_LAYOUT]),
    ('xml', xml, xml.document, [xml.R1_FACTS, xml.R2_FACTS, xml.R1_FACTS]),
    ('regex', regex, regex.text_of, [regex.R1_LINES, regex.R2_LINES, regex.R1_LINES]),
]:
    for i, case in enumerate(cases, 1):
        contents = factory(case)
        if kind == 'xml' and i == 3:
            contents = contents.replace(b'<delivery ', b'<!DOCTYPE delivery><delivery ')
        if kind == 'regex' and i == 2:
            contents = '\U0001f9fe\n'.encode() + contents
        if kind == 'regex' and i == 3:
            contents += contents.splitlines(keepends=True)[2]
        suffix = 'txt' if kind == 'regex' else kind
        add(kind, module.template(), f'R{i}.{suffix}', contents,
            getattr(module, 'extract_' + kind) if i < 3 else None)

def check_json(raw, template, source):
    return extract_json(json.loads(raw), template, source=source)

add('json', web.template(), 'report.json', json.dumps(web.document()).encode(), check_json)
add('json', web.template(), 'bad.json', b'{"kind":"a","kind":"b"}', None)
print(json.dumps(dict(examples=data, descriptor=descriptor)))
`;
const {examples, descriptor} = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-B", "-c", samples],
    {cwd:root, encoding:"utf8"}));
const file = (name, obj) => ({name, mimeType:"application/json", buffer:Buffer.from(JSON.stringify(obj))});
async function replay(browser, lang) {
    const page = await browser.newPage({offline:true, serviceWorkers:"block", locale:lang === "ru" ? "ru-RU" : "en-US",
        viewport:{width:lang === "ru" ? 800 : 1440, height:900}});
    const errors = [];
    page.on("request", request => { if (/^https?:/i.test(request.url())) errors.push(request.url()); });
    page.on("pageerror", error => { console.log(error); errors.push(error.message); });
    page.setDefaultTimeout(7500);
    try {
        await page.goto(pathToFileURL(portable).href + "?lang=" + lang + "&ui=studio");
        await page.click("#workspace-sources");
        await page.setInputFiles("#intake-descriptor", file("delivery.json", descriptor));
        await page.setInputFiles("#intake-files", examples.map(job => ({
            name:job.path, mimeType:"application/octet-stream", buffer:Buffer.from(job.payload, "base64"),
        })));
        await page.click("#intake-register");
        await page.waitForSelector("#intake-deliveries button");
        await page.click("#workspace-preview");
        let previous = null, count = 0;
        for (const {kind, key, expected, template} of examples) {
            if (previous !== kind) {
                await page.setInputFiles("#preview-template-file", file(kind + ".json", template));
                await page.click("#preview-template-upload");
                await page.waitForFunction(k => portableTemplates.catalog().length === k, ++count);
                previous = kind;
            }
            await page.selectOption("#preview-original", key);
            await page.click("#preview-run");
            await page.waitForFunction(() => !!portablePreviewResult || !!portablePreviewError);
            const result = await page.evaluate(() => {
                if (portablePreviewError) return {error: portablePreviewError};
                const {parseLimits, source, deliveryId, ...data} = portablePreviewResult;
                return {...data, source: source.path};
            });
            console.log(lang, key, result.error || result.records?.length);
            if (!expected) {
                assert.ok(result.error);
                assert.equal(await page.locator("#preview-fields tr").count(), 0);
                continue;
            }
            assert.deepEqual(result, expected);
            assert.ok(await page.locator("#preview-fields tr").count() > 0);
            assert.equal(await page.locator("html").getAttribute("lang"), lang);
        }
        assert.deepEqual(errors, []);
    } catch(error) {
        console.log((await page.locator("body").innerText()).slice(-1000));
        throw error;
    } finally { await page.close(); }
}
(async () => {
    const browser = await chromium.launch({channel:process.env.EDWALL_BROWSER || "msedge", args:[
        "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-quic",
        "--proxy-server=http://127.0.0.1:1", "--host-resolver-rules=MAP * ~NOTFOUND"]});
    try { for (const lang of ["en","ru"]) await replay(browser,lang); }
    finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
