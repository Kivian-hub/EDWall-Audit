function csvDelimiter(text) {
    const marks = new Set();
    let quoted = false;
    for (const ch of text) {
        if (ch === '"') quoted = !quoted;
        else if (!quoted && (ch === "\n" || ch === "\r")) break;
        else if (!quoted && ",;\t".includes(ch)) marks.add(ch);
    }
    return marks.size === 1 ? [...marks][0] : ",";
}

function csvRecords(text, strict = false, delimiter = ",") {
    const records = [];
    let record = [], field = "", quoted = false, closed = false, started = false;
    function fieldEnd() {
        record.push(field);
        field = "";
        started = false;
        closed = false;
    }
    for (let index = 0; index < text.length; index++) {
        const char = text[index];
        if (quoted) {
            if (char === '"' && text[index + 1] === '"') {
                field += char;
                index++;
            } else if (char === '"') {
                quoted = false;
                closed = true;
            } else {
                field += char;
            }
        } else if (char === '"' && !started) {
            quoted = started = true;
        } else if (char === delimiter) {
            fieldEnd();
        } else if (char === "\n" || char === "\r") {
            if (char === "\r" && text[index + 1] === "\n") index++;
            if (started || record.length) fieldEnd();
            records.push(record);
            record = [];
        } else {
            if (strict && closed) throw new Error("INVALID_CSV");
            field += char;
            started = true;
        }
    }
    if (strict && quoted) throw new Error("INVALID_CSV");
    if (started || record.length) {
        fieldEnd();
        records.push(record);
    }
    return records;
}

function columnLabel(index) {
    let label = "";
    for (let number = index + 1; number > 0; number = Math.floor((number - 1) / 26)) {
        label = String.fromCharCode(65 + (number - 1) % 26) + label;
    }
    return label;
}

