"use strict";

// A narrow text-layout reader. Reject unfamiliar encodings and operators
// instead of returning a plausible but incomplete table from a drawing.
async function templatePdfStream(raw, body, offset, budget) {
    const begin = /\bstream\r?\n/.exec(body);
    templateCheck(begin, "UNSUPPORTED_PDF");
    const header = body.slice(0, begin.index);
    const length = /\/Length\s+(\d{1,9})\b/.exec(header);
    templateCheck(length && !/\/Length\s+\d+\s+\d+\s+R|\/DecodeParms/.test(header), "UNSUPPORTED_PDF");
    const start = begin.index + begin[0].length, end = start + Number(length[1]);
    templateCheck(/^\s*endstream\s*$/.test(body.slice(end)), "INVALID_PDF_STREAM");
    const compressed = /\/Filter\b/.test(header);
    templateCheck(!compressed || /\/Filter\s*\/FlateDecode\b/.test(header), "UNSUPPORTED_PDF");
    const bytes = raw.subarray(offset + start, offset + end);
    let stream = new Blob([bytes]).stream();
    if (compressed) stream = stream.pipeThrough(new DecompressionStream("deflate"));
    const reader = stream.getReader();
    let text = "", available = Math.min(8 * 1024 * 1024, budget);
    try {
        for (;;) {
            const {done, value} = await reader.read();
            if (done) break;
            available -= value.length;
            templateCheck(available >= 0, "DOCUMENT_TOO_LARGE");
            const part = new TextDecoder("latin1").decode(value);
            templateCheck(!/[^\x09\x0a\x0d\x20-\x7e]/.test(part), "UNSUPPORTED_PDF");
            text += part;
        }
    } finally {
        await reader.cancel();
    }
    return text;
}

function templatePdfLines(content, page) {
    const command = /\s*BT\s+\/[A-Za-z0-9_.+-]+\s+\d+(?:\.\d+)?\s+Tf\s+1\s+0\s+0\s+1\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s+Tm\s*\(((?:\\[^\r\n]|[^\\()\r\n])*)\)\s*Tj\s*ET\b/y;
    const rows = new Map();
    let offset = 0, textItem = 0;
    const data = content.trim();
    while (offset < data.length) {
        command.lastIndex = offset;
        const match = command.exec(data);
        templateCheck(match, "UNSUPPORTED_PDF");
        offset = command.lastIndex;
        const x = Number(match[1]), y = Number(match[2]);
        const text = match[3].replace(/\\([0-7]{1,3}|.)/g, (_, part) => {
            if (/^[0-7]/.test(part)) return String.fromCharCode(parseInt(part, 8));
            return ({n: "\n", r: "\r", t: "\t", b: "\b", f: "\f"})[part] ?? part;
        });
        templateCheck(Number.isFinite(x) && Number.isFinite(y) && !/[^\x09\x0a\x0d\x20-\x7e]/.test(text), "UNSUPPORTED_PDF");
        if (!text) continue;
        templateCheck(++textItem <= 50000, "DOCUMENT_TOO_LARGE");
        if (!rows.has(y)) rows.set(y, []);
        rows.get(y).push({page, x, y, text, textItem});
    }
    templateCheck(rows.size, "UNSUPPORTED_PDF");
    return [...rows].sort(([a], [b]) => b - a).map(([, row], i) => {
        row.sort((a, b) => a.x - b.x);
        return row.map((item, index) => {
            templateCheck(!index || item.x > row[index - 1].x, "UNSUPPORTED_PDF");
            return {...item, line: i + 1, column: index + 1};
        });
    });
}

async function templatePdfPages(bytes) {
    // Latin-1 decoding has one code unit per input byte, preserving stream offsets.
    const raw = new TextDecoder("latin1").decode(bytes);
    const start = /startxref\s+([0-9]{1,9})\s+%%EOF\s*$/.exec(raw);
    templateCheck(raw.startsWith("%PDF-1.4") && start && raw.startsWith("xref", Number(start[1])) &&
        !/\/(?:Encrypt|ToUnicode|TrueType|Type0|Differences|ObjStm|Prev)\b/.test(raw), "UNSUPPORTED_PDF");
    const objects = new Map(), pages = [];
    const object = /^(\d{1,9}) 0 obj\s*/gm;
    let match;
    while ((match = object.exec(raw))) {
        const number = Number(match[1]), offset = object.lastIndex, end = raw.indexOf("endobj", offset);
        templateCheck(!objects.has(number) && end > offset && objects.size < 20000 &&
            end < Number(start[1]), "INVALID_PDF_OBJECT");
        const body = raw.slice(offset, end);
        objects.set(number, {body, offset});
        if (/\/Type\s*\/Page\b/.test(body.split("stream", 1)[0])) {
            const ref = /\/Contents\s+(\d{1,9})\s+0\s+R\b/.exec(body);
            templateCheck(ref && pages.length < 512, "UNSUPPORTED_PDF");
            pages.push({number, stream: Number(ref[1])});
        }
        object.lastIndex = end + 6;
    }
    templateCheck(pages.length, "UNSUPPORTED_PDF");
    let budget = templateDocumentLimit, count = 0;
    const lines = [];
    for (const {stream} of pages.sort((a, b) => a.number - b.number)) {
        const item = objects.get(stream);
        templateCheck(item, "UNSUPPORTED_PDF");
        const content = await templatePdfStream(bytes, item.body, item.offset, budget);
        budget -= content.length;
        const rows = templatePdfLines(content, lines.length + 1);
        count += rows.reduce((n, row) => n + row.length, 0);
        templateCheck(count <= 100000, "DOCUMENT_TOO_LARGE");
        lines.push(rows);
    }
    return lines;
}

async function extractTemplatePdf(bytes, template, source) {
    const pages = await templatePdfPages(bytes);
    const items = pages.flat(2);
    const candidates = pages.flat().filter(row => row.length === template.headerLabels.length &&
        new Set(row.map(item => item.text)).size === row.length &&
        row.every(item => template.headerLabels.includes(item.text)));
    templateCheck(candidates.length === 1, candidates.length ? "AMBIGUOUS_TABLE" : "NO_TABLE");
    const heading = candidates[0], {page, line} = heading[0];
    const header = heading.map(item => item.text);
    const tail = pages[page - 1].slice(line);
    const {hits, first, end} = await matchTemplateText({
        items: items.map(item => item.text), title: template.titlePattern, fields: template.pageFields,
        endings: {pattern: template.dataEndPattern, lines: tail.map(row => row.map(i => i.text).join(" "))},
    });
    templateCheck(end >= 0, "MISSING_TABLE_END");
    const field = ({text, ...item}, value = text) => {
        const at = "page=" + item.page + ";line=" + item.line + ";column=" + item.column;
        return {...item, value, locator: templateLocator(source, at)};
    };
    const documentFields = Object.fromEntries(hits.map(([name, hit]) => [name, field(items[hit.index], hit.value)]));
    const columns = Object.fromEntries(Object.entries(template.fields).map(([name, label]) => [name, header.indexOf(label) + 1]));
    const right = heading.length > 1 ? 2 * heading.at(-1).x - heading.at(-2).x : Infinity;
    const records = [];
    for (const row of tail.slice(0, end)) {
        if (!row.some(item => item.x >= heading[0].x - 12 && item.x < right)) continue;
        templateCheck(row.length === header.length, "RAGGED_ROW");
        templateCheck((records.length + 1) * Object.keys(columns).length <= 50000, "DOCUMENT_TOO_LARGE");
        records.push(Object.fromEntries(Object.entries(columns).map(([name, index]) => [name, field(row[index - 1])])));
    }
    return {title: field(items[first]), pageCount: pages.length, table: {page, line, header, columns}, documentFields, records};
}
