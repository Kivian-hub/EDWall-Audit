"use strict";

const sourceDigest = /^[0-9a-f]{64}$/;
const sourceTransfer = "audit-source-project-1";

function sourceRequire(test, code, locator) {
    if (!test) throw new Error(locator ? code + " · " + locator : code);
}

function sourceFields(object, keys) {
    return object !== null && typeof object === "object" && !Array.isArray(object) &&
        Object.keys(object).length === keys.length && keys.every(key => Object.hasOwn(object, key));
}

function sourceJson(text) {
    const data = JSON.parse(text);
    const tokens = text.matchAll(/"(?:\\.|[^"\\])*"|[{}\[\]:]/gs);
    const stack = [];
    for (let current = tokens.next(), next = tokens.next(); !current.done; current = next, next = tokens.next()) {
        const token = current.value[0];
        if (token === "{" || token === "[") stack.push(token === "{" ? new Set() : null);
        else if (token === "}" || token === "]") stack.pop();
        else if (token.startsWith('"') && next.value?.[0] === ":") {
            const key = JSON.parse(token);
            const object = stack.at(-1);
            sourceRequire(!object.has(key), "DUPLICATE_FIELD", key);
            object.add(key);
        }
    }
    return data;
}

function sourceIdentity(value) {
    return typeof value === "string" && Array.from(value).length <= 160 && value.trim() === value && value.length > 0;
}

function sourcePath(path) {
    return typeof path === "string" && Array.from(path).length <= 512 && path.split("/").every(part =>
        part && !/[\\:*?"<>|\u0000-\u001f]/.test(part) && !/[ .]$/.test(part) &&
        !/^(?:con|prn|aux|nul|conin\$|conout\$|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)/i.test(part));
}

function sourceDescriptor(raw) {
    sourceRequire(raw.length <= sourcePolicy.maxDescriptor, "DESCRIPTOR_LIMIT");
    const data = sourceJson(new TextDecoder("utf-8", {fatal: true, ignoreBOM: true}).decode(raw));
    const scalar = [...sourcePolicy.dimensions, "revision", "generation"];
    const rowRules = data && Object.hasOwn(data, "rowTables") ? ["rowTables"] : [];
    sourceRequire(sourceFields(data, [...scalar, "format", "mode", "previous", "fullBase", "files", ...rowRules]) &&
                  data.format === sourcePolicy.format, "INVALID_DESCRIPTOR");
    for (const field of scalar) sourceRequire(sourceIdentity(data[field]), "INVALID_IDENTITY", field);
    sourceRequire(["full", "delta"].includes(data.mode), "INVALID_MODE");
    for (const key of ["previous", "fullBase"]) {
        const ref = data[key];
        sourceRequire(ref === null || sourceFields(ref, ["revision", "sha256"]) &&
            typeof ref.revision === "string" && typeof ref.sha256 === "string" && sourceDigest.test(ref.sha256),
            "INVALID_REFERENCE", key);
    }
    if (data.mode === "full") sourceRequire(data.fullBase === null, "FULL_HAS_NO_BASE_REFERENCE");
    else sourceRequire(data.previous && data.fullBase, "DELTA_REQUIRES_BASE_AND_PREVIOUS");
    sourceRequire(Array.isArray(data.files) && data.files.length && data.files.length <= sourcePolicy.maxFiles,
        "INVALID_INVENTORY");
    const ids = new Set(), paths = new Set();
    let total = 0;
    for (const entry of data.files) {
        sourceRequire(entry && sourceIdentity(entry.id), "INVALID_SOURCE_ID");
        sourceRequire(!ids.has(entry.id), "DUPLICATE_SOURCE", entry.id);
        ids.add(entry.id);
        sourceRequire(["add", "replace", "remove"].includes(entry.action) &&
            (data.mode !== "full" || entry.action === "add"), "INVALID_ACTION", entry.id);
        if (entry.action === "remove") {
            sourceRequire(sourceFields(entry, ["id", "action"]), "INVALID_REMOVE", entry.id);
            continue;
        }
        sourceRequire(sourceFields(entry, ["id", "action", "path", "bytes", "sha256"]) &&
            Number.isSafeInteger(entry.bytes) && entry.bytes >= 0 && entry.bytes <= sourcePolicy.maxFile &&
            typeof entry.sha256 === "string" && sourceDigest.test(entry.sha256), "INVALID_FILE", entry.id);
        sourceRequire(sourcePath(entry.path), "UNSAFE_SOURCE_PATH", entry.path);
        const pathKey = entry.path.toLowerCase();
        sourceRequire(!paths.has(pathKey), "DUPLICATE_PATH", entry.path);
        paths.add(pathKey);
        total += entry.bytes;
        sourceRequire(total <= sourcePolicy.maxTotal, "DELIVERY_LIMIT");
    }
    const rules = Object.hasOwn(data, "rowTables") ? data.rowTables : [];
    sourceRequire(Array.isArray(rules), "INVALID_ROW_TABLES");
    const rowIds = new Set();
    for (const rule of rules) {
        sourceRequire(sourceFields(rule, ["id", "keys"]) && typeof rule.id === "string" && !rowIds.has(rule.id) &&
            Array.isArray(rule.keys) && rule.keys.length && new Set(rule.keys).size === rule.keys.length &&
            rule.keys.every(key => typeof key === "string" && key.trim() && key !== "_op"), "INVALID_ROW_RULE");
        rowIds.add(rule.id);
        const entry = data.files.find(file => file.id === rule.id);
        sourceRequire(entry?.action === (data.mode === "delta" ? "replace" : "add") &&
                      /\.csv$/i.test(entry.path), "ROW_RULE_WITHOUT_CSV", rule.id);
    }
    return data;
}

async function shaBytes(bytes) {
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    return Array.from(hash, byte => byte.toString(16).padStart(2, "0")).join("");
}

function equalSourceBytes(a, b) {
    return a.length === b.length && a.every((byte, i) => byte === b[i]);
}

function sourceRef(row) {
    return {revision: row.revision, sha256: row.sha256};
}

function matchingSourceRef(ref, row) {
    return ref.revision === row.revision && ref.sha256 === row.sha256;
}

function sourceRowProjection(data, predecessor, members, read) {
    const prior = new Map((predecessor?.rows.tables ?? []).map(table => [table.id, table]));
    const delta = data.mode === "delta";
    const tables = delta ? new Map(prior) : new Map();
    const changes = [];
    const rules = data.rowTables ?? [];
    for (const {id, keys} of rules) {
        const previous = prior.get(id);
        if (delta) sourceRequire(previous, "ROW_BASE_MISSING", id);
        if (previous) sourceRequire(json(previous.keys) === json(keys), "ROW_KEY_CONFLICT", id);
        const source = members.get(id);
        const [columns, ...records] = csvRecords(decoder.decode(read(source.sha256)), true);
        sourceRequire(columns?.length && columns.length === new Set(columns).size &&
            columns.every(name => name.trim()) && keys.every(key => columns.includes(key)), "ROW_HEADER_INVALID", id);
        const projects = modelProjectColumns(columns);
        sourceRequire(projects.length <= 1, "MODEL_PROJECT", id);
        const projectColumn = columns.indexOf(projects[0]);
        const offset = columns.indexOf("_op");
        sourceRequire(delta === (offset !== -1), "ROW_OPERATION_HEADER", id);
        const values = columns.filter(name => name !== "_op");
        if (delta) sourceRequire(json(values) === json(previous.columns), "ROW_COLUMNS_MISMATCH", id);
        const old = new Map((previous?.rows ?? []).map(row => [json(row.key), row]));
        const current = delta ? new Map(old) : new Map();
        const seen = new Set();
        const prefix = source.path.split("/").at(-1);
        for (const [index, record] of records.entries()) {
            const address = prefix + "#" + (index + 2);
            sourceRequire(record.length === columns.length, "ROW_WIDTH_INVALID", address);
            const key = keys.map(column => record[columns.indexOf(column)]);
            const identity = json(key);
            sourceRequire(key.every(value => value.trim()), "ROW_KEY_MISSING", address);
            sourceRequire(!seen.has(identity), "ROW_KEY_DUPLICATE", address);
            seen.add(identity);
            const operation = record[offset];
            if (projectColumn >= 0 && operation !== "remove") {
                sourceRequire(modelProjectValue(record[projectColumn], true) === data.project, "MODEL_PROJECT", address);
            }
            if (delta) {
                sourceRequire(["add", "replace", "remove"].includes(operation), "ROW_OPERATION_INVALID", address);
                sourceRequire(current.has(identity) === (operation !== "add"), "ROW_ACTION_CONFLICT", address);
            }
            const evidence = {...source, address};
            if (operation === "remove") {
                sourceRequire(columns.every((name, col) => keys.includes(name) || name === "_op" || !record[col]),
                              "ROW_REMOVE_HAS_VALUES", address);
                changes.push({id, key, state: "absent_pending_review", evidence, previous: current.get(identity).evidence});
                current.delete(identity);
            } else current.set(identity, {key, evidence, cells: columns.flatMap((column, col) =>
                column === "_op" ? [] : [{column, raw: record[col], address: prefix + "#" + columnLabel(col) + (index + 2)}])});
        }
        if (!delta) {
            for (const [identity, row] of old) {
                if (!current.has(identity)) changes.push({id, key: row.key, state: "absent_pending_review",
                    evidence: source, previous: row.evidence});
            }
        }
        tables.set(id, {id, keys, columns: values, rows: [...current.values()]});
    }
    if (delta) {
        const affected = data.files.filter(item => prior.has(item.id) && !rules.some(rule => rule.id === item.id));
        sourceRequire(!affected.length, "ROW_RULE_REQUIRED", affected.map(item => item.id).sort().join(","));
    }
    return {tables: [...tables.keys()].sort().map(id => tables.get(id)), changes};
}

function portableToBase64(bytes) {
    if (typeof bytes.toBase64 === "function") return bytes.toBase64();
    let binary = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
        binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
}
function portableFromBase64(value) {
    if (typeof Uint8Array.fromBase64 === "function") {
        return Uint8Array.fromBase64(value, {lastChunkHandling: "strict"});
    }
    if (!/^[A-Za-z0-9+/]*={0,2}$/.test(value) || value.length % 4 !== 0) {
        throw new Error("INVALID_BASE64");
    }
    const binary = atob(value);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes;
}

class PortableSources {
    constructor() {
        this.deliveries = [];
        this.originals = new Map();
        this.streams = new Map();
        this.total = 0;
        this.descriptorBytes = 0;
    }

    async register(raw, read) {
        const data = sourceDescriptor(raw);
        const digest = await shaBytes(raw);
        const identity = json(sourcePolicy.dimensions.map(key => data[key]));
        const stream = this.streams.get(identity);
        const revisions = stream?.revisions ?? [];
        const previous = revisions.find(item => item.revision === data.revision);
        if (previous) sourceRequire(equalSourceBytes(previous.raw, raw), "REVISION_CONFLICT", data.revision);
        else sourceRequire(this.deliveries.length < sourcePolicy.maxPortableRevisions &&
                           this.descriptorBytes + raw.length <= sourcePolicy.maxPortableDescriptors,
                           "PORTABLE_PROJECT_LIMIT");
        const head = revisions.at(-1);
        let predecessor = null, basis = null;
        if (!previous && data.previous) {
            predecessor = revisions.find(item => item.revision === data.previous.revision);
            sourceRequire(predecessor, "MISSING_PREDECESSOR", data.previous.revision);
            sourceRequire(matchingSourceRef(data.previous, predecessor), "PREDECESSOR_HASH_MISMATCH", data.previous.revision);
            sourceRequire(head === predecessor, "STALE_PREDECESSOR", data.previous.revision);
        } else if (!previous) sourceRequire(!head, "PREDECESSOR_REQUIRED");
        if (!previous && data.mode === "delta") {
            sourceRequire(predecessor.generation === data.generation, "GENERATION_MISMATCH");
            basis = predecessor.basis ?? predecessor;
            sourceRequire(matchingSourceRef(data.fullBase, basis), "FULL_BASE_MISMATCH");
        }
        const members = new Map(basis ? predecessor.members : []);
        const pending = new Map();
        let pendingSize = 0;
        for (const entry of data.files) {
            if (!previous) {
                sourceRequire(members.has(entry.id) === (entry.action !== "add"), "ACTION_CONFLICT", entry.id);
                if (entry.action === "remove") {
                    members.delete(entry.id);
                    continue;
                }
            } else if (entry.action === "remove") continue;
            const bytes = await read(entry);
            sourceRequire(bytes.length >= entry.bytes, "SOURCE_TRUNCATED", entry.path);
            sourceRequire(bytes.length === entry.bytes, "SIZE_MISMATCH", entry.path);
            const existing = this.originals.get(entry.sha256) ?? pending.get(entry.sha256);
            if (existing) sourceRequire(equalSourceBytes(existing, bytes), "ORIGINAL_CONFLICT", entry.path);
            else {
                sourceRequire(await shaBytes(bytes) === entry.sha256, "DIGEST_MISMATCH", entry.path);
                pendingSize += bytes.length;
                sourceRequire(this.total + pendingSize <= sourcePolicy.maxPortableOriginals, "PORTABLE_PROJECT_LIMIT");
                pending.set(entry.sha256, bytes);
            }
            if (!previous) members.set(entry.id, {id: entry.id, path: entry.path, sha256: entry.sha256,
                bytes: entry.bytes, originalRevision: data.revision, originalDescriptorSha256: digest});
        }
        if (previous) return {row: previous, repeated: true};
        const owner = stream ?? {
            context: {id: this.streams.size + 1, ...Object.fromEntries(sourcePolicy.dimensions.map(field => [field, data[field]]))},
            revisions: [],
        };
        const rows = sourceRowProjection(data, predecessor, members, sha => pending.get(sha) ?? this.originals.get(sha));
        const row = {id: this.deliveries.length + 1, revision: data.revision, sha256: digest, raw,
            mode: data.mode, generation: data.generation, predecessor, basis, members, rows, stream: owner};
        this.streams.set(identity, owner);
        owner.revisions.push(row);
        this.deliveries.push(row);
        for (const [hash, bytes] of pending) this.originals.set(hash, bytes);
        this.total += pendingSize;
        this.descriptorBytes += raw.length;
        return {row, repeated: false};
    }

    receipt(row) {
        return {id: row.id, ...sourceRef(row), mode: row.mode, generation: row.generation, stream: row.stream.context,
            previous: row.predecessor === null ? null : sourceRef(row.predecessor),
            fullBase: sourceRef(row.basis ?? row), repeated: false,
            sources: [...row.members.values()].sort((a, b) => a.id < b.id ? -1 : Number(a.id > b.id))};
    }

    transfer() {
        return {format: sourceTransfer, descriptors: this.deliveries.map(row => portableToBase64(row.raw)),
            originals: [...this.originals].map(([sha256, bytes]) => ({sha256, data: portableToBase64(bytes)}))};
    }

    static async restore(file) {
        sourceRequire(file && file.size <= 2 * sourcePolicy.maxPortableOriginals, "PORTABLE_PROJECT_LIMIT");
        const data = sourceJson(await file.text());
        sourceRequire(sourceFields(data, ["format", "descriptors", "originals"]) && data.format === sourceTransfer &&
            Array.isArray(data.descriptors) && Array.isArray(data.originals), "INVALID_PROJECT_COPY");
        const payloads = new Map();
        let total = 0;
        function decode(value, limit) {
            sourceRequire(typeof value === "string" && value.length <= 4 * Math.ceil(limit / 3), "TRANSFER_FILE_LIMIT");
            const bytes = portableFromBase64(value);
            sourceRequire(bytes.length <= limit, "TRANSFER_FILE_LIMIT");
            return bytes;
        }
        for (const item of data.originals) {
            sourceRequire(sourceFields(item, ["sha256", "data"]) && typeof item.sha256 === "string" &&
                sourceDigest.test(item.sha256) && !payloads.has(item.sha256), "INVALID_PROJECT_ORIGINAL");
            const bytes = decode(item.data, sourcePolicy.maxFile);
            total += bytes.length;
            sourceRequire(total <= sourcePolicy.maxPortableOriginals, "PORTABLE_PROJECT_LIMIT");
            sourceRequire(await shaBytes(bytes) === item.sha256, "DIGEST_MISMATCH", item.sha256);
            payloads.set(item.sha256, bytes);
        }
        const replacement = new PortableSources();
        for (const encoded of data.descriptors) {
            const operation = await replacement.register(decode(encoded, sourcePolicy.maxDescriptor), entry => {
                sourceRequire(payloads.has(entry.sha256), "MISSING_FILE", entry.path);
                return payloads.get(entry.sha256);
            });
            sourceRequire(!operation.repeated, "DUPLICATE_REVISION");
        }
        sourceRequire(payloads.size === replacement.originals.size, "UNREFERENCED_ORIGINAL");
        return replacement;
    }
}
