"use strict";

// A template chooses the parser. A filename alone never identifies a document.
function templateCheck(ok, code = "INVALID_TEMPLATE") {
    if (!ok) templateFail(code, "template", "unsupported or incomplete input");
}

function templateShape(value, names) {
    return templateRecord(value) && Object.keys(value).length === names.length &&
        names.every(key => Object.hasOwn(value, key));
}

function nativeTemplateKind(item) {
    if (!templateRecord(item)) return null;
    const shapes = {
        xlsx: ["sheet", "headerRows", "dataStartRow", "key"],
        xml: ["documentKind", "namespace", "records", "where"],
        docx: ["documentKind", "titlePattern", "paragraphFields", "headerRow", "dataStartRow", "key"],
        regex: ["documentKind", "documentPattern", "recordPattern", "flags", "key"],
        pdf: ["documentKind", "titlePattern", "pageFields", "headerLabels", "dataEndPattern", "key"],
    };
    return Object.keys(shapes).find(kind => templateShape(item, ["id", "version", "fields", ...shapes[kind]]));
}

function validateNativeTemplate(item, kind) {
    const text = value => typeof value === "string" && value.trim().length > 0;
    const unique = list => Array.isArray(list) && list.length > 0 && list.every(text) && new Set(list).size === list.length;
    const positive = n => Number.isSafeInteger(n) && n > 0;
    templateCheck(text(item.id) && text(item.version) && templateVersionPattern.test(item.version));
    if (kind === "regex") {
        templateCheck(text(item.documentKind) && unique(item.fields) && item.fields.length <= 256 &&
            unique(item.key) && item.key.every(name => item.fields.includes(name)));
        templateCheck(Array.isArray(item.flags) && item.flags.length === new Set(item.flags).size &&
            item.flags.every(flag => ["MULTILINE", "IGNORECASE", "DOTALL"].includes(flag)));
        for (const pattern of [item.documentPattern, item.recordPattern]) {
            templateCheck(typeof pattern === "string" && pattern.length <= 8192);
            new RegExp(pattern.replaceAll("(?P<", "(?<"), "u");
        }
        templateCheck(item.fields.every(name => item.recordPattern.includes("(?P<" + name + ">")));
        return;
    }
    templateCheck(templateRecord(item.fields) && unique(Object.keys(item.fields)) && Object.keys(item.fields).length <= 256);
    if (kind !== "xlsx") templateCheck(text(item.documentKind));
    if (kind === "xml") {
        const name = word => /^[A-Za-z_][A-Za-z0-9_.-]*$/.test(word);
        const path = (value, absolute) => {
            templateCheck(text(value) && value.startsWith("/") === absolute);
            const tokens = (absolute ? value.slice(1) : value).split("/");
            templateCheck(tokens.length <= 64 && tokens.every((token, i) => name(token) ||
                (!absolute && i === tokens.length - 1 && token.startsWith("@") && name(token.slice(1)))));
        };
        templateCheck(name(item.documentKind) && text(item.namespace) && templateRecord(item.where) &&
            Object.keys(item.where).length > 0 && Object.keys(item.where).length <= 256);
        path(item.records, true);
        for (const [selector, expected] of Object.entries(item.where)) {
            path(selector, false);
            templateCheck(typeof expected === "string");
        }
        for (const rule of Object.values(item.fields)) {
            templateCheck(templateShape(rule, ["path", "nullable"]) && typeof rule.nullable === "boolean");
            path(rule.path, false);
        }
        return;
    }
    templateCheck(unique(item.key) && item.key.every(name => Object.hasOwn(item.fields, name)));
    if (kind === "xlsx") {
        const rows = item.headerRows;
        templateCheck(text(item.sheet) && Array.isArray(rows) && rows.length === 2 && positive(rows[0]) &&
            rows[1] === rows[0] + 1 && positive(item.dataStartRow) && item.dataStartRow > rows[1]);
        templateCheck(Object.values(item.fields).every(labels => Array.isArray(labels) &&
            labels.length === 2 && labels.every(text)));
        return;
    }
    const patterns = kind === "docx" ? item.paragraphFields : item.pageFields;
    const checkPattern = pattern => {
        templateCheck(typeof pattern === "string" && pattern.length <= 2048);
        // Compile only. Matching untrusted patterns is isolated in a timed worker.
        return new RegExp(pattern.replaceAll("(?P<", "(?<"), "u");
    };
    checkPattern(item.titlePattern);
    templateCheck(templateRecord(patterns) && Object.keys(patterns).length <= 64);
    for (const [name, pattern] of Object.entries(patterns)) {
        templateCheck(text(name) && checkPattern(pattern).source.includes("(?<value>"));
    }
    if (kind === "docx") {
        templateCheck(positive(item.headerRow) && positive(item.dataStartRow) && item.dataStartRow > item.headerRow);
        templateCheck(unique(Object.values(item.fields)));
    } else {
        checkPattern(item.dataEndPattern);
        templateCheck(unique(item.headerLabels) && Object.values(item.fields).every(x => item.headerLabels.includes(x)));
    }
}

function templateXmlRoot(bytes) {
    templateCheck(bytes.length <= templateDocumentLimit, "DOCUMENT_TOO_LARGE");
    const raw = decoder.decode(bytes);
    templateCheck(!/<!DOCTYPE|<!ENTITY|\x00/i.test(raw), "UNSUPPORTED_XML_DECLARATION");
    const xml = new DOMParser().parseFromString(raw, "application/xml");
    templateCheck(!xml.doctype && !xml.querySelector("parsererror") && xml.documentElement, "INVALID_XML");
    return xml.documentElement;
}

function templateLocator(source, at) {
    return source ? source + "#" + at : at;
}

function templateChildren(node, namespace, name) {
    return Array.from(node.children).filter(child => child.localName === name && child.namespaceURI === namespace);
}

function extractTemplateXml(bytes, template, source) {
    const root = templateXmlRoot(bytes);
    const namespace = template.namespace;
    templateCheck(root.localName === template.documentKind && root.namespaceURI === namespace, "UNSUPPORTED_DOCUMENT_KIND");
    const tokens = template.records.slice(1).split("/");
    if (tokens[0] === root.localName) tokens.shift();
    let rows = [{node: root, xpath: "/" + root.localName}];
    for (const token of tokens) {
        rows = rows.flatMap(({node, xpath}) => {
            const matches = templateChildren(node, namespace, token);
            return matches.map((child, i) => ({
                node: child, xpath: xpath + "/" + token + (matches.length > 1 ? "[" + (i + 1) + "]" : ""),
            }));
        });
        templateCheck(rows.length <= 100000, "DOCUMENT_TOO_LARGE");
    }
    function lookup({node, xpath}, path, nullable) {
        for (const token of path.split("/")) {
            xpath += "/" + token;
            if (token.startsWith("@")) {
                const value = node.getAttributeNS(null, token.slice(1));
                templateCheck(value !== null, "MISSING_FIELD");
                return {value, xpath};
            }
            const matches = templateChildren(node, namespace, token);
            templateCheck(matches.length === 1, matches.length ? "AMBIGUOUS_FIELD" : "MISSING_FIELD");
            node = matches[0];
        }
        templateCheck(!node.childElementCount && (node.textContent || nullable), "UNSUPPORTED_FIELD_TYPE");
        return {value: node.textContent || null, xpath};
    }
    const selected = rows.filter(row => Object.entries(template.where).every(([key, expected]) =>
        lookup(row, key, false).value === expected));
    templateCheck(selected.length * Object.keys(template.fields).length <= 50000, "DOCUMENT_TOO_LARGE");
    const records = selected.map(row => Object.fromEntries(Object.entries(template.fields).map(([name, rule]) => {
        const field = lookup(row, rule.path, rule.nullable);
        return [name, {...field, locator: templateLocator(source, field.xpath)}];
    })));
    const attrs = Array.from(root.attributes).filter(attr => attr.namespaceURI !== "http://www.w3.org/2000/xmlns/");
    const document = Object.fromEntries(attrs.map(attr => [
        attr.namespaceURI ? "{" + attr.namespaceURI + "}" + attr.localName : attr.name, attr.value,
    ]));
    return {namespace, document, records, filteredOut: rows.length - records.length};
}

async function extractNativeTemplate(bytes, template, source = null) {
    templateCheck(bytes instanceof Uint8Array && bytes.length <= templateDocumentLimit, "DOCUMENT_TOO_LARGE");
    const sha256 = await templateSha256(template);
    const kind = nativeTemplateKind(template);
    if (!kind) return extractJson(sourceJson(decoder.decode(bytes)), template, source);
    const read = {regex: extractTemplateText, xlsx: extractTemplateWorkbook, xml: extractTemplateXml, docx: extractTemplateWord, pdf: extractTemplatePdf};
    const result = await read[kind](bytes, template, source);
    templateCheck(result.records.length, "NO_MATCH");
    if (kind !== "xml") {
        const seen = new Set();
        for (const row of result.records) {
            const key = JSON.stringify(template.key.map(name => row[name].value));
            templateCheck(!seen.has(key), "DUPLICATE_KEY");
            seen.add(key);
        }
    }
    const limits = {
        regex: "UTF-8 reports with named capture groups. Matching stops after five seconds.",
        xlsx: "One named sheet, two header rows. Formulas are not evaluated.",
        xml: "UTF-8 with exact namespaces, leaf text and attributes. No DTD or entities.",
        docx: "Body paragraphs and one matching table in word/document.xml.",
        pdf: "PDF 1.4 with plain ASCII text in explicitly positioned text objects. No scans or OCR.",
    };
    return {...result, template: {id: template.id, version: template.version, sha256},
        source, ...(kind === "xlsx" ? {} : {documentKind: template.documentKind}),
        parseLimits: {maxDocumentBytes: templateDocumentLimit, timeoutSeconds: kind === "regex" ? 5 : null,
            limitations: [limits[kind]]}};
}

function templateColumnNumber(label) {
    let n = 0;
    for (const c of label) n = n * 26 + c.charCodeAt(0) - 64;
    return n;
}

function templateCellValue(cell, strings) {
    templateCheck(!xmlChildren(cell, "f").length, "FORMULA_CELL");
    const type = cell.getAttribute("t") || "n";
    const raw = xmlChildren(cell, "v")[0]?.textContent ?? null;
    if (type === "inlineStr") return xlsxText(xmlChildren(cell, "is")[0]);
    if (type === "s" && /^\d+$/.test(raw) && Number(raw) < strings.length) return strings[Number(raw)];
    if (type === "str") return raw;
    if (type === "b" && (raw === "0" || raw === "1")) return raw === "1";
    templateCheck(type === "n" && (raw === null || /^-?\d+(?:\.\d+)?$/.test(raw)), "UNSUPPORTED_FIELD_TYPE");
    if (raw === null) return null;
    if (raw.includes(".")) return raw.replace(/^(-?)0+(?=\d)/, "$1");
    const integer = Number(raw);
    // Do not round a long identifier into the browser's floating-point range.
    return Number.isSafeInteger(integer) ? integer : raw.replace(/^(-?)0+(?=\d)/, "$1");
}

async function extractTemplateWorkbook(bytes, template, source) {
    const member = readZip(bytes);
    let remaining = templateDocumentLimit;
    async function readPart(path) {
        const size = member.size(path);
        templateCheck(Number.isSafeInteger(size) && size <= remaining, "DOCUMENT_TOO_LARGE");
        remaining -= size;
        return templateXmlRoot(await member(path));
    }
    const workbook = await readPart("xl/workbook.xml");
    const sheets = xmlChildren(xmlChildren(workbook, "sheets")[0], "sheet");
    const workbookSheets = sheets.map(node => node.getAttribute("name"));
    templateCheck(workbookSheets.every(Boolean) && new Set(workbookSheets).size === sheets.length);
    const sheet = template.sheet;
    const selected = sheets[workbookSheets.indexOf(sheet)];
    templateCheck(selected, "MISSING_SHEET");
    const relationships = [...(await readPart("xl/_rels/workbook.xml.rels")).children];
    const links = relationships.filter(link => link.getAttribute("Type") === relNS + "/worksheet" &&
        link.getAttribute("Id") === selected.getAttributeNS(relNS, "id"));
    const shared = relationships.filter(link => link.getAttribute("Type") === relNS + "/sharedStrings");
    templateCheck(links.length === 1 && shared.length <= 1, "INVALID_XLSX");
    const strings = shared.length ? xmlChildren(await readPart(workbookTarget(shared[0])), "si").map(xlsxText) : [];
    const root = await readPart(workbookTarget(links[0]));
    const rows = new Map();
    const [upper, lower] = template.headerRows;
    let budget = 200000;
    for (const row of xmlChildren(xmlChildren(root, "sheetData")[0], "row")) {
        const n = Number(row.getAttribute("r"));
        templateCheck(Number.isSafeInteger(n) && n > 0 && n <= 1048576 && !rows.has(n), "INVALID_XLSX");
        const cells = new Map();
        for (const cell of xmlChildren(row, "c")) {
            const address = cell.getAttribute("r");
            const parts = /^([A-Z]{1,3})([1-9]\d{0,6})$/.exec(address);
            templateCheck(parts && Number(parts[2]) === n && !cells.has(parts[1]) &&
                templateColumnNumber(parts[1]) <= 16384, "INVALID_XLSX");
            templateCheck(--budget >= 0, "DOCUMENT_TOO_LARGE");
            const type = cell.getAttribute("t") || "n";
            const value = templateCellValue(cell, strings);
            if (n === upper || n === lower) templateCheck(type !== "n" || value === null, "INCOMPLETE_HEADER");
            cells.set(parts[1], value);
        }
        rows.set(n, cells);
    }
    // Expand only header cells. Data rows must still have their own source values.
    const headers = [upper, lower].map(n => new Map(rows.get(n)));
    const anchors = new Map();
    for (const merge of xmlChildren(xmlChildren(root, "mergeCells")[0], "mergeCell")) {
        const m = /^([A-Z]{1,3})([1-9]\d{0,6}):([A-Z]{1,3})([1-9]\d{0,6})$/.exec(merge.getAttribute("ref"));
        templateCheck(m, "INVALID_MERGE");
        const first = templateColumnNumber(m[1]), last = templateColumnNumber(m[3]);
        const start = Number(m[2]), end = Number(m[4]);
        const area = (end - start + 1) * (last - first + 1);
        templateCheck(first <= last && last <= 16384 && start <= end && end <= 1048576 &&
            area <= 100000 && (budget -= area) >= 0, "INVALID_MERGE");
        const value = rows.get(start)?.get(m[1]);
        templateCheck(value != null, "EMPTY_MERGE_ANCHOR");
        for (let n = start; n <= end; n++) {
            for (let col = first; col <= last; col++) {
                const label = columnLabel(col - 1), address = label + n;
                const old = rows.get(n)?.get(label);
                templateCheck((old == null || old === value) && !anchors.has(address), "CONFLICTING_MERGE");
                if (n === upper || n === lower) headers[n - upper].set(label, value);
                anchors.set(address, m[1] + start);
            }
        }
    }
    const columns = new Map();
    const letters = [...new Set(headers.flatMap(row => [...row.keys()]))];
    for (const column of letters.sort((a, b) => templateColumnNumber(a) - templateColumnNumber(b))) {
        const path = headers.map(row => row.get(column));
        if (path.every(x => x == null)) continue;
        templateCheck(path.every(x => typeof x === "string" && x.trim()), "INCOMPLETE_HEADER");
        const key = JSON.stringify(path);
        templateCheck(!columns.has(key), "AMBIGUOUS_HEADER");
        columns.set(key, {path, column, topAnchor: anchors.get(column + upper) || column + upper, leafCell: column + lower});
    }
    const used = new Set();
    const fields = Object.entries(template.fields).map(([name, path]) => {
        const key = JSON.stringify(path);
        templateCheck(columns.has(key), "MISSING_HEADER");
        used.add(key);
        return [name, columns.get(key)];
    });
    const extraHeaders = [...columns].filter(([key]) => !used.has(key)).map(([, {path, column}]) => ({path, column}));
    const records = [];
    for (const [n, cells] of [...rows].sort(([a], [b]) => a - b)) {
        if (n < template.dataStartRow || ![...cells.values()].some(x => x != null)) continue;
        templateCheck((records.length + 1) * fields.length <= 50000, "DOCUMENT_TOO_LARGE");
        const values = fields.map(([name, {column}]) => {
            const value = cells.get(column), cell = column + n;
            templateCheck(value != null, "MISSING_FIELD");
            return [name, {value, sheet, cell, locator: templateLocator(source, sheet + "!" + cell)}];
        });
        records.push({row: n, ...Object.fromEntries(values)});
    }
    return {records, sheet, workbookSheets, headerRows: template.headerRows, dataStartRow: template.dataStartRow,
        columns: Object.fromEntries(fields), extraHeaders};
}

// User patterns are data, never inserted into the worker source. Keep matching
// off the UI thread so even pathological patterns have a hard stop.
function templateMatchWorker() {
    function textRecords({text, template}) {
        const names = {MULTILINE: "m", DOTALL: "s", IGNORECASE: "i"};
        const flags = template.flags.map(flag => names[flag]).join("") + "u";
        const pattern = value => value.replaceAll("(?P<", "(?<");
        if (!new RegExp(pattern(template.documentPattern), flags).test(text)) throw Error("UNSUPPORTED_DOCUMENT_KIND");
        const regex = new RegExp(pattern(template.recordPattern), flags + "gd");
        const records = [];
        const positions = new Set([text.length]);
        for (const hit of text.matchAll(regex)) {
            if ((records.length + 1) * template.fields.length > 50000) throw Error("DOCUMENT_TOO_LARGE");
            records.push(Object.fromEntries(template.fields.map(name => {
                const range = hit.indices.groups?.[name];
                if (!range) throw Error("MISSING_FIELD");
                const [start, end] = range;
                positions.add(start);
                positions.add(end);
                return [name, {start, end, value: hit.groups[name]}];
            })));
        }
        // Browser offsets count UTF-16 code units. Source addresses count
        // code points, including supplementary characters, as on the server.
        let cursor = 0, index = 0, line = 1, column = 1;
        const map = new Map();
        for (const position of [...positions].sort((a, b) => a - b)) {
            while (cursor < position) {
                const code = text.codePointAt(cursor);
                cursor += code > 65535 ? 2 : 1;
                index++;
                if (code === 10) { line++; column = 1; } else column++;
            }
            map.set(position, {index, line, column});
        }
        for (const row of records) {
            for (const field of Object.values(row)) {
                const at = map.get(field.start);
                Object.assign(field, {start: at.index, end: map.get(field.end).index, line: at.line, column: at.column});
            }
        }
        return {records, textLength: index};
    }
    self.onmessage = ({data: {items, title, fields, endings, report}}) => {
        try {
            if (report) return self.postMessage(textRecords(report));
            const compile = pattern => new RegExp("^(?:" + pattern.replaceAll("(?P<", "(?<") + ")(?![\\s\\S])", "u");
            const heading = compile(title);
            const first = items.findIndex(text => heading.test(text));
            if (first === -1) throw Error("UNSUPPORTED_DOCUMENT_KIND");
            const hits = Object.entries(fields).map(([name, pattern]) => {
                const regex = compile(pattern);
                let hit = null;
                items.forEach((text, index) => {
                    const match = regex.exec(text);
                    if (!match) return;
                    if (hit) throw Error("AMBIGUOUS_FIELD");
                    if (match.groups?.value == null) throw Error("MISSING_FIELD");
                    hit = {index, value: match.groups.value};
                });
                if (!hit) throw Error("MISSING_FIELD");
                return [name, hit];
            });
            const stop = endings && compile(endings.pattern);
            const end = stop ? endings.lines.findIndex(text => stop.test(text)) : null;
            self.postMessage({first, hits, end});
        } catch (error) {
            self.postMessage({error: error.message});
        }
    };
}

async function extractTemplateText(bytes, template, source) {
    const text = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true}).decode(bytes);
    const report = await matchTemplateText({report: {text, template}});
    for (const row of report.records) {
        for (const field of Object.values(row)) {
            field.locator = templateLocator(source, "chars=" + field.start + "-" + field.end);
        }
    }
    return report;
}

async function matchTemplateText(request) {
    const script = "(" + templateMatchWorker.toString() + ")();";
    const url = URL.createObjectURL(new Blob([script], {type: "text/javascript"}));
    let worker, timer;
    try {
        worker = new Worker(url);
        return await new Promise((resolve, reject) => {
            timer = setTimeout(() => reject(Error("PATTERN_TIMEOUT")), 5000);
            worker.onerror = () => reject(Error("INVALID_TEMPLATE_REGEX"));
            worker.onmessage = ({data}) => data.error ? reject(Error(data.error)) : resolve(data);
            worker.postMessage(request);
        });
    } finally {
        clearTimeout(timer);
        worker?.terminate();
        URL.revokeObjectURL(url);
    }
}

async function extractTemplateWord(bytes, template, source) {
    const part = "word/document.xml";
    const namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
    const root = templateXmlRoot(await readZip(bytes)(part));
    templateCheck(root.namespaceURI === namespace && root.localName === "document", "INVALID_DOCX_ROOT");
    const children = (node, name) => templateChildren(node, namespace, name);
    const bodies = children(root, "body");
    templateCheck(bodies.length === 1, "INVALID_DOCX_BODY");
    const text = node => Array.from(node.getElementsByTagNameNS(namespace, "t"), part => part.textContent).join("");
    const paragraphs = children(bodies[0], "p").map(text);
    const {hits} = await matchTemplateText({items: paragraphs, title: template.titlePattern, fields: template.paragraphFields});
    const documentFields = Object.fromEntries(hits.map(([name, {index, value}]) => {
        const paragraph = index + 1;
        return [name, {value, part, paragraph, locator: templateLocator(source, part + "!p[" + paragraph + "]")}];
    }));
    const candidates = [];
    children(bodies[0], "tbl").forEach((table, index) => {
        const rows = children(table, "tr");
        if (rows.length < template.headerRow) return;
        const header = children(rows[template.headerRow - 1], "tc").map(cell => text(cell).trim());
        if (Object.values(template.fields).every(label => header.includes(label))) {
            candidates.push({tableIndex: index + 1, rows, header});
        }
    });
    templateCheck(candidates.length === 1, candidates.length ? "AMBIGUOUS_TABLE" : "NO_TABLE");
    const {tableIndex, rows, header} = candidates[0];
    const columns = Object.entries(template.fields).map(([name, label]) => {
        const index = header.indexOf(label);
        templateCheck(index === header.lastIndexOf(label), "AMBIGUOUS_HEADER");
        return [name, index];
    });
    const records = [];
    for (let row = template.dataStartRow; row <= rows.length; row++) {
        templateCheck((records.length + 1) * columns.length <= 50000, "DOCUMENT_TOO_LARGE");
        const cells = children(rows[row - 1], "tc");
        records.push(Object.fromEntries(columns.map(([name, offset]) => {
            const cell = offset + 1, node = cells[offset];
            templateCheck(node && children(node, "p").length === 1 && !children(node, "tbl").length, "UNSUPPORTED_CELL_STRUCTURE");
            const value = text(node).trim();
            templateCheck(value, "MISSING_FIELD");
            const at = part + "!tbl[" + tableIndex + "]/tr[" + row + "]/tc[" + cell + "]/p[1]";
            return [name, {value, part, table: tableIndex, row, cell, paragraph: 1, locator: templateLocator(source, at)}];
        })));
    }
    return {part, documentFields, tableIndex, header, records};
}
