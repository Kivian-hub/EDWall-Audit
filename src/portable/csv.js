function csvDelimiter(text) {
    let candidates = null, quoted = false, rows = 0;
    const counts = new Map([[",",0],[";",0],["\t",0]]);
    const finish = () => {
        if (![...counts.values()].some(Boolean)) return;
        candidates = candidates === null ? [...counts].filter(([,n]) => n) :
            candidates.filter(([mark,n]) => counts.get(mark) === n);
        for (const key of counts.keys()) counts.set(key, 0);
        rows++;
    };
    for (const ch of text) {
        if (ch === '"') quoted = !quoted;
        else if (!quoted && (ch === "\n" || ch === "\r")) {
            finish();
            if (rows >= 16 || candidates?.length <= 1) break;
        } else if (!quoted && counts.has(ch)) counts.set(ch, counts.get(ch) + 1);
    }
    finish();
    return candidates?.length === 1 ? candidates[0][0] : ",";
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

