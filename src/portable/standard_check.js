// Read the published tables, preserving identifiers and the original spelling of values.
const StandardCheck = (() => {
    "use strict";
    const needed = ["Manifest", "Classes", "Attributes", "Stages", "Requirements",
        "DocumentRequirements", "ListValues", "Units", "ClassRules"];
    const string = value => value == null ? "" : String(value);
    const nonempty = value => typeof value === "string" && !!value.trim();
    function requireThat(condition, code = "badStandard") {
        if (!condition) throw new Error(code);
    }
    function index(rows, key) {
        const result = new Map();
        for (const row of rows) {
            requireThat(nonempty(row[key]) && !result.has(row[key]));
            result.set(row[key], row);
        }
        return result;
    }
    function fields(table) {
        return table.rows.map(row => Object.fromEntries(table.columns.map(key => {
            const cell = row.cells.get(key).value;
            return [key, cell === "\\N" || cell == null ? "" : string(cell)];
        })));
    }
    async function hash(bytes) {
        const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
        return [...digest].map(v => v.toString(16).padStart(2, "0")).join("");
    }
    async function publication(file) {
        requireThat(file && file.size <= limit && /\.(zip|xlsx)$/i.test(file.name));
        const raw = new Uint8Array(await file.arrayBuffer());
        const zip = readZip(raw);
        const book = /\.xlsx$/i.test(file.name);
        let size = 0;
        const tables = {};
        if (book) {
            const sheets = (await openWorkbook(raw)).sheets.map(item => item.getAttribute("name"));
            requireThat(new Set(sheets).size === sheets.length && needed.every(name => sheets.includes(name)));
        }
        for (const name of needed) {
            if (book) {
                tables[name] = fields(await readWorksheet(raw, file.name, name));
            } else {
                const key = name + ".csv";
                size += zip.size(key);
                requireThat(size <= limit);
                const [head, ...body] = csvRecords(decoder.decode(await zip(key)), true);
                validateColumns(head);
                tables[name] = body.map(row => {
                    requireThat(row.length === head.length);
                    return Object.fromEntries(head.map((k, i) => [k, row[i] === "\\N" ? "" : row[i]]));
                });
            }
        }
        return parse(tables, file.name, await hash(raw));
    }
    function parse(tables, file, digest) {
        const manifest = index(tables.Manifest, "table_name");
        const meta = manifest.get("Manifest");
        requireThat(meta && nonempty(meta.package_id) && nonempty(meta.project_id) && nonempty(meta.revision));
        requireThat((meta.schema_version === "1.0.0" && meta.profile === "Synapse") ||
            (meta.schema_version === "1.1.0" && meta.profile === "EDWall-3D"), "profileVersion");
        for (const name of needed) {
            const row = manifest.get(name);
            requireThat(row && /^\d+$/.test(row.row_count) && Number(row.row_count) === tables[name].length);
            requireThat(["package_id", "project_id", "revision", "schema_version", "profile"].every(k => meta[k] === row[k]));
            requireThat(tables[name].every(r => r.package_id === meta.package_id));
        }
        const classes = index(tables.Classes, "id"), attributes = index(tables.Attributes, "id");
        const stages = index(tables.Stages, "id"), units = index(tables.Units, "id");
        const rules = [], values = new Map(), masks = new Map(), seen = new Set();
        for (const item of tables.ListValues) {
            if (!values.has(item.list_id)) values.set(item.list_id, new Set());
            if (item.status !== "inactive") values.get(item.list_id).add(item.code);
        }
        for (const row of tables.ClassRules) {
            requireThat(classes.has(row.class_id));
            if (!masks.has(row.class_id)) masks.set(row.class_id, []);
            masks.get(row.class_id).push(row);
        }
        for (const item of [...tables.Requirements, ...tables.DocumentRequirements]) {
            const doc = !!item.document_id;
            const attr = doc ? classes.get(item.document_id) : attributes.get(item.attribute_id);
            requireThat(attr && classes.has(item.class_id) && stages.has(item.stage_id));
            const config = !doc && attr.format ? JSON.parse(attr.format) : {};
            const code = doc ? attr.code : config.code || attr.id;
            const cls = classes.get(item.class_id);
            const ref = JSON.stringify([cls.id, item.stage_id, code]);
            requireThat(nonempty(code) && !seen.has(ref) && ["required","optional","notApplicable","undetermined"].includes(item.state));
            seen.add(ref);
            const unit = item.unit_id || attr.unit_id || "";
            const list = item.list_id || attr.list_id || (config.kind === "list" ? attr.id : "");
            const condition = doc && item.condition ? JSON.parse(item.condition) : null;
            rules.push({code, title: attr.name, classId: cls.id, classCode: cls.code, stage: item.stage_id,
                state: item.state, kind: doc ? "document" : config.kind || attr.data_type,
                fixed: item.fixed_value, low: item.minimum || attr.minimum, high: item.maximum || attr.maximum,
                length: attr.length, unit: units.get(unit)?.symbol || unit, list: list ? values.get(list) || new Set() : null,
                unsupported: Boolean(item.format || (condition && Object.keys(condition).some(k =>
                    !["discipline","reason","state"].includes(k)))), source: item.data_source || condition?.reason || ""});
        }
        requireThat(rules.length && rules.length < 100000, "tooLarge");
        return {file, digest, meta, classes, masks, rules,
            stages: [...stages.values()].filter(s => rules.some(r => r.stage === s.id))};
    }
    // Only a small, bounded tag mask language is evaluated. Never execute expressions from the workbook.
    function matches(mask, tag) {
        if (mask.dialect !== "ECMAScript" || mask.match_mode !== "full" || mask.limitation ||
            mask.expression?.length > 240 || !mask.expression?.startsWith("^") || !mask.expression.endsWith("$")) return null;
        let remaining = mask.expression.slice(1, -1);
        let positions = new Set([0]);
        while (remaining) {
            const part = /^(\[0-9\]|\[A-Z\]|\[a-z\]|\[A-Z0-9\]|[a-zA-Z0-9_-])(\?|\{(\d{1,3})(?:,(\d{1,3}))?\})?/.exec(remaining);
            if (!part) return null;
            const min = part[2] === "?" ? 0 : Number(part[3] || 1);
            const max = Number(part[4] || part[3] || 1);
            if (max > 128 || max < min) return null;
            remaining = remaining.slice(part[0].length);
            const next = new Set();
            const atom = new RegExp("^" + part[1] + "$", mask.case_sensitive === "false" ? "i" : "");
            for (const pos of positions) {
                if (!min) next.add(pos);
                for (let i = 1; i <= max && pos + i <= tag.length && atom.test(tag[pos + i - 1]); i++) {
                    if (i >= min) next.add(pos + i);
                }
            }
            positions = next;
        }
        return positions.has(tag.length);
    }
    function issue(rule, value, unit) {
        if (rule.unsupported || rule.state === "undetermined") return "manual";
        if (rule.state === "notApplicable") return value !== "" ? "inapplicable" : "skip";
        if (!value.trim()) return rule.state === "required" ? "missing" : "skip";
        if (value.trim() !== value) return "spacing";
        if (rule.kind === "document") return "evidence";
        // Numeric bounds apply only in the unit declared by the standard.
        if (rule.unit && unit !== rule.unit) return "badUnit";
        if (rule.fixed && rule.fixed !== value) return "wrongFixed";
        if (rule.kind === "fixedByClass" && !rule.fixed) return "manual";
        if (rule.list && !rule.list.has(value)) return "badList";
        if (rule.length && [...value].length > Number(rule.length)) return "tooLong";
        if (rule.kind === "asciiDigits" && !/^\d+$/.test(value)) return "digits";
        if (["decimal","number","integer"].includes(rule.kind)) {
            let number;
            if (value.length > 96 || (rule.kind === "integer" && !/^-?\d+$/.test(value))) return "notNumeric";
            try { number = fixed(value.replace(",", ".")); } catch { return "notNumeric"; }
            try {
                if (rule.low && number < fixed(rule.low)) return "below";
                if (rule.high && number > fixed(rule.high)) return "above";
            } catch { return "manual"; }
        } else if (!["text","asciiDigits","list","fixedByClass"].includes(rule.kind)) return "manual";
        return "ok";
    }
    function evaluate(pub, table, stage, mapping) {
        const rows = table.rows;
        requireThat(rows.length > 0 && rows.length <= 12000 && table.columns.length <= 250, "tooLarge");
        const rules = new Map(), classes = new Map();
        for (const c of pub.classes.values()) {
            for (const key of new Set([c.id, c.code, c.name])) {
                if (key) classes.set(key, classes.has(key) ? null : c);
            }
        }
        for (const rule of pub.rules.filter(r => r.stage === stage)) {
            if (!rules.has(rule.classId)) rules.set(rule.classId, []);
            rules.get(rule.classId).push(rule);
        }
        requireThat(rules.size && table.columns.includes(mapping.tag) && table.columns.includes(mapping.cls) &&
            mapping.tag !== mapping.cls, "badMapping");
        const assigned = Object.values(mapping.fields).filter(Boolean);
        requireThat(assigned.every(k => table.columns.includes(k) && k !== mapping.tag && k !== mapping.cls)
            && new Set(assigned).size === assigned.length, "badMapping");
        const units = Object.values(mapping.units).filter(Boolean);
        requireThat(units.every(k => table.columns.includes(k) && k !== mapping.tag &&
            k !== mapping.cls && !assigned.includes(k)), "badMapping");
        const cell = (row, key) => string(row.cells.get(key)?.value);
        const counts = new Map(), result = [];
        for (const row of rows) {
            const key = cell(row,mapping.tag);
            counts.set(key, 1 + (counts.get(key) || 0));
        }
        for (const row of rows) {
            const tag = cell(row,mapping.tag), code = cell(row,mapping.cls), cls = classes.get(code);
            function add(property, column, status, expected = "", unit = "", requirement = "") {
                const pos = table.columns.indexOf(column);
                requireThat(result.length < 150000, "tooLarge");
                result.push({row:row.index,tag,classId:cls?.code || code,property,value:cell(row,column),unit,
                    source:table.name,sheet:table.sheet || "",cell:pos === -1 ? String(row.index) : columnLabel(pos)+row.index,
                    column, status,expected,requirement});
            }
            let invalid = !tag.trim() ? "missing" : tag.trim() !== tag ? "spacing" : counts.get(tag) > 1 ?
                "duplicate" : row.cells.get(mapping.tag)?.numeric ? "numericId" : "";
            if (!invalid && cls && pub.masks.has(cls.id)) {
                const masks = pub.masks.get(cls.id);
                const valid = masks.map(m => matches(m, tag));
                if (!valid.includes(true)) invalid = valid.includes(null) ? "manual" : "badTag";
            }
            if (invalid) add("Tag",mapping.tag,invalid,cls ? (pub.masks.get(cls.id)||[]).map(m=>m.expression).join(" / ") : "");
            if (!cls || !rules.has(cls.id)) {
                add("Class",mapping.cls,!cls ? "unknownClass" : "noRules");
                continue;
            }
            const before = result.length;
            for (const rule of rules.get(cls.id)) {
                const column = mapping.fields[rule.code] || "";
                const unitCol = mapping.units[rule.code] || "";
                const unit = unitCol ? cell(row,unitCol) : "";
                const value = cell(row,column);
                const status = issue(rule,value,unit);
                if (status === "skip") continue;
                const expected = [rule.fixed,rule.low && "≥ "+rule.low,rule.high && "≤ "+rule.high,rule.unit,
                    rule.list && [...rule.list].join(" / "),rule.length && "≤ "+rule.length].filter(Boolean).join(" · ");
                add(rule.code, column, status,expected,unit,rule.source);
            }
            if (result.length === before) add("Class",mapping.cls,"noValues");
        }
        return result;
    }
    return {publication, parse, evaluate, matches, issue, requireThat, hash};
})();
