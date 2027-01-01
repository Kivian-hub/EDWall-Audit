"use strict";

const sheetNS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const relNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const decoder = new TextDecoder("utf-8", {fatal: true});
const limit = 32 * 1024 * 1024;

function readZip(bytes) {
    const data = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const short = offset => data.getUint16(offset, true);
    const long = offset => data.getUint32(offset, true);
    let end = bytes.length - 22;
    while (end >= Math.max(0, bytes.length - 65557) &&
           (long(end) !== 0x06054b50 || end + 22 + short(end + 20) !== bytes.length)) end--;
    if (end < 0 || end < bytes.length - 65557 || short(end + 4) || short(end + 6)) {
        throw new Error("INVALID_XLSX");
    }
    const entries = new Map();
    let offset = long(end + 16);
    for (let index = 0; index < short(end + 10); index++) {
        if (offset + 46 > end || long(offset) !== 0x02014b50) throw new Error("INVALID_XLSX");
        const length = short(offset + 28);
        const name = decoder.decode(bytes.subarray(offset + 46, offset + 46 + length));
        if (entries.has(name)) throw new Error("INVALID_XLSX");
        entries.set(name, {method: short(offset + 10), flags: short(offset + 8),
                           compressed: long(offset + 20), size: long(offset + 24),
                           local: long(offset + 42)});
        offset += 46 + length + short(offset + 30) + short(offset + 32);
    }
    async function readMember(name, consume) {
        const entry = entries.get(name);
        const max = consume && /^xl\/worksheets\/sheet[1-9][0-9]*\.xml$/.test(name) ? tagSheetLimit : limit;
        if (!entry || entry.size > max || entry.flags & 1 ||
            entry.local + 30 > bytes.length || long(entry.local) !== 0x04034b50) {
            throw new Error("INVALID_XLSX");
        }
        const start = entry.local + 30 + short(entry.local + 26) + short(entry.local + 28);
        if (start + entry.compressed > bytes.length) throw new Error("INVALID_XLSX");
        const payload = bytes.subarray(start, start + entry.compressed);
        if (entry.method === 0 && payload.length === entry.size) {
            if (!consume) return payload;
            for (let i = 0; i < payload.length; i += 65536) consume(payload.subarray(i, i + 65536));
            return;
        }
        if (entry.method !== 8) throw new Error("INVALID_XLSX");
        const reader = new Blob([payload]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
        const output = consume ? null : new Uint8Array(entry.size);
        let position = 0;
        try {
            while (true) {
                const {value, done} = await reader.read();
                if (done) break;
                if (position + value.length > entry.size) throw new Error("INVALID_XLSX");
                if (consume) consume(value);
                else output.set(value, position);
                position += value.length;
            }
        } finally {
            await reader.cancel();
        }
        if (position !== entry.size) throw new Error("INVALID_XLSX");
        return output;
    }
    readMember.size = name => entries.get(name)?.size;
    return readMember;
}

function xmlChildren(node, name) {
    return [...(node?.children ?? [])].filter(child => child.namespaceURI === sheetNS && child.localName === name);
}

function xlsxText(node) {
    return [...xmlChildren(node, "t"), ...xmlChildren(node, "r").flatMap(run => xmlChildren(run, "t"))]
        .map(item => item.textContent).join("");
}

function workbookTarget(link) {
    const target = link?.getAttribute("Target") ?? "";
    const path = target.startsWith("/") ? target.slice(1) : "xl/" + target;
    if (link?.getAttribute("TargetMode") === "External" ||
        !/^xl\/(?:[\w.-]+\/)*[\w.-]+\.xml$/.test(path) || path.split("/").includes("..")) {
        throw new Error("INVALID_XLSX");
    }
    return path;
}

async function openWorkbook(bytes) {
    const member = readZip(bytes);
    async function xml(path) {
        const text = decoder.decode(await member(path));
        if (/<!DOCTYPE|<!ENTITY/.test(text)) throw new Error("INVALID_XLSX");
        const parsed = new DOMParser().parseFromString(text, "text/xml");
        if (parsed.querySelector("parsererror")) throw new Error("INVALID_XLSX");
        return parsed.documentElement;
    }
    const workbook = await xml("xl/workbook.xml");
    const sheets = xmlChildren(xmlChildren(workbook, "sheets")[0], "sheet");
    return {sheets, xml, member};
}

async function readWorksheet(bytes, name, requested, model = false) {
    const {sheets: all, xml, member} = await openWorkbook(bytes);
    const sheets = all.filter(sheet => !requested || sheet.getAttribute("name") === requested);
    if (sheets.length !== 1) throw new Error("SELECT_SHEET");
    const links = [...(await xml("xl/_rels/workbook.xml.rels")).children];
    const sheetId = sheets[0].getAttributeNS(relNS, "id");
    const link = links.find(item => item.getAttribute("Id") === sheetId &&
                           item.getAttribute("Type") === relNS + "/worksheet");
    const sheet = sheets[0].getAttribute("name");
    const path = workbookTarget(link);
    if (model && all.length !== 1) throw new Error("INVALID_XLSX");
    if ((model || member.size(path) > limit) && (sheet === "Tag Register" || (!model && sheet === "Реестр тегов"))) {
        if (member.size(path) > tagSheetLimit) throw new Error("INVALID_XLSX");
        return {sheet, tagSheet: {bytes, path}};
    }
    const worksheet = await xml(path);
    const stringsLink = links.find(item => item.getAttribute("Type") === relNS + "/sharedStrings");
    const strings = stringsLink ? xmlChildren(await xml(workbookTarget(stringsLink)), "si").map(xlsxText) : [];
    const prefix = name + "#" + sheet + "!";
    const records = new Map();
    for (const row of xmlChildren(xmlChildren(worksheet, "sheetData")[0], "row")) {
        const rowIndex = Number(row.getAttribute("r"));
        if (!Number.isInteger(rowIndex) || rowIndex < 1 || rowIndex > 1048576 || records.has(rowIndex)) {
            throw new Error("INVALID_XLSX");
        }
        const cells = new Map();
        records.set(rowIndex, cells);
        for (const cell of xmlChildren(row, "c")) {
            const reference = cell.getAttribute("r");
            const match = /^([A-Z]{1,3})([1-9][0-9]*)$/.exec(reference);
            if (!match || Number(match[2]) !== rowIndex || cells.has(match[1])) throw new Error("INVALID_XLSX");
            if (xmlChildren(cell, "f").length) throw new Error("FORMULA_CELL · " + prefix + reference);
            const type = cell.getAttribute("t") || "n";
            const value = xmlChildren(cell, "v")[0]?.textContent ?? null;
            let text = value;
            if (type === "inlineStr") text = xlsxText(xmlChildren(cell, "is")[0]);
            else if (type === "s" && /^[0-9]+$/.test(value ?? "") && Number(value) < strings.length) {
                text = strings[Number(value)];
            } else if (type === "n" && (value === null || /^-?[0-9]+(?:\.[0-9]+)?$/.test(value))) {
                text = value;
            } else if (type === "b" && (value === "0" || value === "1")) {
                text = value === "1";
            } else if (type !== "str") throw new Error("UNSUPPORTED_CELL · " + prefix + reference);
            cells.set(match[1], {value: text, address: prefix + reference, numeric: type === "n" && text !== null});
        }
    }
    const header = [...(records.get(1) ?? [])].filter(([, cell]) => cell.value !== null);
    const letters = header.map((_, index) => columnLabel(index));
    if (letters.some(letter => !records.get(1).has(letter))) throw new Error("INVALID_HEADER");
    const columns = letters.map(letter => {
        const cell = records.get(1).get(letter);
        return cell.numeric ? null : cell.value;
    });
    validateColumns(columns);
    const rows = [];
    for (const [index, cells] of [...records].sort(([a], [b]) => a - b)) {
        if (index === 1 || ![...cells.values()].some(cell => cell.value !== null)) continue;
        if ([...cells].some(([letter, cell]) => !letters.includes(letter) && cell.value !== null)) {
            throw new Error("INVALID_WIDTH · " + prefix + index);
        }
        rows.push({index, address: prefix + index, cells: new Map(columns.map((column, i) => [
            column, cells.get(letters[i]) ?? {value: null, address: prefix + letters[i] + index},
        ]))});
    }
    return {columns, rows, sheet};
}

function validateColumns(columns) {
    if (!columns?.length || columns.some(name => typeof name !== "string" || !name.trim()) ||
        new Set(columns).size !== columns.length) {
        throw new Error("INVALID_HEADER");
    }
}

async function readInput(file, sheetName, deferTagSheet = false) {
    if (!file || file.size > limit) throw new Error("SELECT_TABLE");
    const bytes = new Uint8Array(await file.arrayBuffer());
    const sha = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    const sha256 = Array.from(sha, byte => byte.toString(16).padStart(2, "0")).join("");
    if (/\.xlsx$/i.test(file.name)) {
        const table = {name: file.name, sha256, ...await readWorksheet(bytes, file.name, sheetName)};
        return table.tagSheet && !deferTagSheet ? readTagRegister(table) : table;
    }
    if (!/\.csv$/i.test(file.name) || sheetName) throw new Error("UNSUPPORTED_TABLE");
    const raw = decoder.decode(bytes), delimiter = csvDelimiter(raw);
    const [columns, ...records] = csvRecords(raw, true, delimiter);
    validateColumns(columns);
    const rows = records.map((record, offset) => {
        const index = offset + 2;
        const address = file.name + "#" + index;
        if (record.length !== columns.length) throw new Error("INVALID_WIDTH · " + address);
        return {index, address, cells: new Map(columns.map((column, i) => [
            column, {value: record[i], address: file.name + "#" + columnLabel(i) + index},
        ]))};
    });
    return {name: file.name, sha256, columns, rows, delimiter, sheet: null};
}
