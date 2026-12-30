"use strict";

// Bounded subset of the EDWall 3D XLSX writer. Only selected large Tag Register
// worksheets reach this reader. Never give the expanded document to DOMParser.
const tagSheetLimit = 128 * 1024 * 1024;
const tagRowLimit = 256 * 1024;
const tagColumns = ["Tag", "Name", "Category", "IFC Class", "Discipline", "Module", "PBS",
    "Storey", "Status", "GlobalId", "3D"];
const tagColumnsRu = ["Тег", "Наименование", "Класс", "IFC-класс", "Дисциплина", "Модуль", "PBS",
    "Уровень", "Статус", "GlobalId", "3D"];

function checkTagSheet(ok) {
    if (!ok) throw new Error("INVALID_XLSX");
}

function tagPreamble(xml) {
    const body = xml.trim().replace(/^<\?xml version="1\.0" encoding="UTF-8"(?: standalone="yes")?\?>\s*/, "");
    const start = '<worksheet xmlns="' + sheetNS + '">';
    checkTagSheet(body.startsWith(start));
    // Only the writer's optional view, default height and column metadata.
    const allowed = new Map([
        ["worksheet", ["sheetViews", "sheetFormatPr", "cols"]],
        ["sheetViews", ["sheetView"]], ["sheetView", ["pane"]], ["cols", ["col"]],
    ]);
    const stack = ["worksheet"];
    const element = /\s*<(\/?)([a-zA-Z]+)((?: [a-zA-Z]+="[a-zA-Z0-9.]+")*)(\/?)>/y;
    let at = start.length;
    while (at < body.length) {
        element.lastIndex = at;
        const match = element.exec(body);
        checkTagSheet(match);
        const [, close, name, attrs, selfClose] = match;
        if (close) {
            checkTagSheet(!attrs && !selfClose && stack.length > 1 && stack.pop() === name);
        } else {
            checkTagSheet(allowed.get(stack.at(-1))?.includes(name));
            const keys = attrs.match(/[a-zA-Z]+=/g) ?? [];
            checkTagSheet(new Set(keys).size === keys.length);
            if (!selfClose) stack.push(name);
        }
        at = element.lastIndex;
    }
    checkTagSheet(stack.length === 1);
}

function tagText(raw) {
    checkTagSheet(!raw.includes("]]>"));
    const entities = {amp: "&", lt: "<", gt: ">", apos: "'", quot: '"'};
    const text = raw.replace(/\r\n?/g, "\n").replace(/&(?:(amp|lt|gt|apos|quot|#[0-9]{1,7}|#x[\da-fA-F]{1,6});)?/g,
        (_, token) => {
            checkTagSheet(token);
            if (token[0] !== "#") return entities[token];
            const code = token[1] === "x" ? parseInt(token.slice(2), 16) : Number(token.slice(1));
            checkTagSheet(code <= 0x10ffff && (code < 0xd800 || code > 0xdfff));
            return String.fromCodePoint(code);
        });
    checkTagSheet(text.length <= 32767 && !/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/.test(text));
    return text;
}

// Keep values once per row. Only construct cell evidence for the columns used
// by the chosen profile or by the source-delivery cell inspector.
class TagCells {
    constructor(values, prefix, index, columns) {
        this.columns = columns;
        this.values = values;
        this.prefix = prefix;
        this.index = index;
    }

    get(column) {
        const i = this.columns.indexOf(column);
        if (i < 0) return undefined;
        return {value: this.values[i], numeric: false, address: this.prefix + columnLabel(i) + this.index};
    }
}

function tagRow(xml, index) {
    const start = '<row r="' + index + '">';
    checkTagSheet(xml.length <= tagRowLimit && xml.startsWith(start));
    const cell = /<c r="([A-M])([1-9]\d{0,5})" t="inlineStr"(?: s="\d{1,3}")?><is><t(?: xml:space="preserve")?>([^<]*)<\/t><\/is><\/c>/y;
    cell.lastIndex = start.length;
    const values = [];
    for (let i = 0; i < 13 && cell.lastIndex < xml.length; i++) {
        const match = cell.exec(xml);
        checkTagSheet(match && match[1] === columnLabel(i) && Number(match[2]) === index);
        values.push(tagText(match[3]));
    }
    checkTagSheet(cell.lastIndex === xml.length && values.length >= tagColumns.length);
    return values;
}

async function readTagRegister({name, sha256, sheet, tagSheet}) {
    const {bytes, path} = tagSheet;
    const ru = sheet === "Реестр тегов";
    const expected = ru ? tagColumnsRu : tagColumns;
    let columns;
    checkTagSheet((ru || sheet === "Tag Register") && /^xl\/worksheets\/sheet[1-9][0-9]*\.xml$/.test(path));
    const decode = new TextDecoder("utf-8", {fatal: true});
    const prefix = name + "#" + sheet + "!";
    const rows = [];
    let pending = "", started = false, index = 0;
    function consume(chunk) {
        pending += chunk;
        if (!started) {
            const start = pending.indexOf("<sheetData>");
            checkTagSheet((start < 0 ? pending.length : start) <= 65536);
            if (start < 0) return;
            tagPreamble(pending.slice(0, start));
            started = true;
            pending = pending.slice(start + "<sheetData>".length);
        }
        let offset = 0, end;
        while ((end = pending.indexOf("</row>", offset)) !== -1) {
            checkTagSheet(++index <= 100001);
            const values = tagRow(pending.slice(offset, end).trimStart(), index);
            if (index === 1) {
                columns = values.length === expected.length ? expected : [...expected, ...(values.length===13?[ru?"Код проекта (v2)":"Project ID (v2)"]:[]), ru ? "Проект модели" : "Model project"];
                checkTagSheet(values.every((value, i) => value === columns[i]));
            } else {
                checkTagSheet(values.length === columns.length);
                rows.push({index, address: prefix + index, cells: new TagCells(values, prefix, index, columns)});
            }
            offset = end + "</row>".length;
        }
        pending = pending.slice(offset);
        checkTagSheet(pending.length <= tagRowLimit);
    }
    await readZip(bytes)(path, chunk => consume(decode.decode(chunk, {stream: true})));
    consume(decode.decode());
    const tail = /^<\/sheetData>\s*(?:<autoFilter ref="A1:([KLM])(\d{1,6})"\/>\s*)?<\/worksheet>$/.exec(pending.trim());
    checkTagSheet(started && index && tail && (!tail[1] || (tail[1] === columnLabel(columns.length - 1) && Number(tail[2]) === index)));
    return {name, sha256, sheet, columns, rows};
}
