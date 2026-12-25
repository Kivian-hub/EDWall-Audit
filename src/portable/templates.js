"use strict";

/* AU-5 Portable template runtime: JSON-Pointer extraction for the offline preview.
 * Mirrors tectum.audit.templates.validate_template / extract_json for this kind.
 * Portable preview intentionally supports json-pointer templates only.
 */

const templateFileLimit = 1024 * 1024;
const templateDocumentLimit = 32 * 1024 * 1024;
const templateVersionPattern = /^[0-9]+\.[0-9]+\.[0-9]+$/;
const templateBadEscape = /~(?![01])/;
const templateArrayIndex = /^(?:0|[1-9][0-9]{0,8})$/;
const jsonPointerParseLimits = Object.freeze({
    maxDocumentBytes: templateDocumentLimit,
    timeoutSeconds: null,
    limitations: Object.freeze([
        "strict UTF-8 JSON; duplicate object members and NaN/Infinity are rejected",
        "field values must be text, or null only when nullable=true; no normalization is applied",
        "JSON Pointer tokens are exact; array indexes are zero-based decimals",
    ]),
});

function templateFail(code, locator, message) {
    throw new Error(code + " at " + locator + ": " + message);
}

function templateRecord(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
}

function templatePointerTokens(pointer, locator) {
    if (typeof pointer !== "string" || !pointer.startsWith("/") || templateBadEscape.test(pointer)) {
        templateFail("INVALID_POINTER", locator, "JSON Pointer must start with / and use ~0/~1 escapes");
    }
    return pointer.slice(1).split("/").map(part => part.replace(/~1/g, "/").replace(/~0/g, "~"));
}

function resolvePointer(document, pointer) {
    let node = document;
    for (const token of templatePointerTokens(pointer, pointer)) {
        if (templateRecord(node) && Object.hasOwn(node, token)) node = node[token];
        else if (Array.isArray(node) && templateArrayIndex.test(token) && Number(token) < node.length) {
            node = node[Number(token)];
        } else templateFail("UNSUPPORTED_STRUCTURE", pointer, "cannot resolve token " + JSON.stringify(token));
    }
    return node;
}

function validateTemplate(template) {
    if (!templateRecord(template) || Object.keys(template).sort().join("|") !==
        ["id", "version", "documentKind", "records", "where", "fields"].sort().join("|")) {
        if (templateRecord(template) && ["sheet", "namespace", "recordPattern", "paragraphFields", "headerLabels"]
            .some(key => Object.hasOwn(template, key))) {
            templateFail("UNSUPPORTED_TEMPLATE_KIND", "template", "Portable preview supports JSON-pointer templates only");
        }
        templateFail("INVALID_TEMPLATE", "template", "expected keys: id, version, documentKind, records, where, fields");
    }
    if (typeof template.id !== "string" || !template.id.trim()) {
        templateFail("INVALID_TEMPLATE", "id", "id must be non-empty text");
    }
    if (typeof template.version !== "string" || !templateVersionPattern.test(template.version)) {
        templateFail("INVALID_TEMPLATE", "version", "version must be major.minor.patch");
    }
    if (typeof template.documentKind !== "string" || !template.documentKind.trim()) {
        templateFail("INVALID_TEMPLATE", "documentKind", "documentKind must be text");
    }
    templatePointerTokens(template.records, "records");
    if (!templateRecord(template.where)) templateFail("INVALID_TEMPLATE", "where", "where must be an object");
    for (const [pointer, expected] of Object.entries(template.where)) {
        templatePointerTokens(pointer, "where");
        if (typeof expected !== "string") templateFail("INVALID_TEMPLATE", "where", "selector " + pointer + " must be text");
    }
    if (!templateRecord(template.fields) || !Object.keys(template.fields).length) {
        templateFail("INVALID_TEMPLATE", "fields", "fields must be a non-empty object");
    }
    for (const [name, rule] of Object.entries(template.fields)) {
        if (!name.trim() || !templateRecord(rule) || Object.keys(rule).sort().join("|") !== "nullable|pointer"
            || typeof rule.nullable !== "boolean") {
            templateFail("INVALID_TEMPLATE_FIELD", name, "expected pointer and nullable");
        }
        templatePointerTokens(rule.pointer, "fields." + name);
    }
}

async function templateSha256(template) {
    validateTemplate(template);
    return shaBytes(new TextEncoder().encode(json(template)));
}

async function extractJson(document, template, source = null) {
    validateTemplate(template);
    if (!templateRecord(document) || document.kind !== template.documentKind) {
        templateFail("UNSUPPORTED_DOCUMENT_KIND", "/kind", "document kind does not match the template");
    }
    const recordsValue = resolvePointer(document, template.records);
    if (!Array.isArray(recordsValue)) {
        templateFail("UNSUPPORTED_STRUCTURE", template.records, "records pointer must point to an array");
    }
    const records = [];
    for (let index = 0; index < recordsValue.length; index++) {
        const record = recordsValue[index];
        const base = template.records + "/" + index;
        if (!templateRecord(record)) templateFail("UNSUPPORTED_STRUCTURE", base, "record must be an object");
        let matched = true;
        for (const [pointer, expected] of Object.entries(template.where)) {
            const actual = resolvePointer(record, pointer);
            if (typeof actual !== "string") {
                templateFail("UNSUPPORTED_SELECTOR_TYPE", base + pointer, "selector must be text");
            }
            if (actual !== expected) { matched = false; break; }
        }
        if (!matched) continue;
        const fields = {};
        for (const [name, rule] of Object.entries(template.fields)) {
            const pointer = base + rule.pointer;
            const value = resolvePointer(record, rule.pointer);
            if (!(typeof value === "string" || value === null && rule.nullable)) {
                templateFail("UNSUPPORTED_FIELD_TYPE", pointer, "field must be text or nullable null");
            }
            fields[name] = {value, pointer, locator: source ? source + "#" + pointer : pointer};
        }
        records.push(fields);
    }
    if (!records.length) templateFail("NO_MATCH", template.records, "no record matches the template");
    return {
        template: {id: template.id, version: template.version, sha256: await templateSha256(template)},
        source, documentKind: template.documentKind, records,
        parseLimits: {maxDocumentBytes: jsonPointerParseLimits.maxDocumentBytes,
            timeoutSeconds: jsonPointerParseLimits.timeoutSeconds,
            limitations: [...jsonPointerParseLimits.limitations]},
    };
}

class PortableTemplates {
    constructor() {
        this.entries = new Map();
    }

    static key(id, version) {
        return JSON.stringify([id, version]);
    }

    catalog() {
        return [...this.entries.values()].map(entry => ({
            id: entry.id, version: entry.version, sha256: entry.sha256, actor: entry.actor, at: entry.at,
        }));
    }

    versions(id) {
        return [...this.entries.values()].filter(entry => entry.id === id).map(entry => ({
            version: entry.version, sha256: entry.sha256, actor: entry.actor, at: entry.at,
        }));
    }

    get(id, version) {
        const entry = this.entries.get(PortableTemplates.key(id, version));
        if (!entry) templateFail("TEMPLATE_NOT_FOUND", id + "@" + version, "template version was not found");
        return {id: entry.id, version: entry.version, template: entry.template,
                sha256: entry.sha256, actor: entry.actor, at: entry.at};
    }

    async register(template, actor = "portable") {
        validateTemplate(template);
        const digest = await templateSha256(template);
        const key = PortableTemplates.key(template.id, template.version);
        const prior = this.entries.get(key);
        if (prior) {
            if (prior.sha256 !== digest) {
                templateFail("TEMPLATE_VERSION_CONFLICT", template.id + "@" + template.version,
                    "the template version already has different content");
            }
            return {id: template.id, version: template.version, sha256: digest, created: false};
        }
        this.entries.set(key, {
            id: template.id, version: template.version, template: structuredClone(template),
            sha256: digest, actor: String(actor), at: new Date().toISOString(),
        });
        return {id: template.id, version: template.version, sha256: digest, created: true};
    }
}

let portableTemplates = new PortableTemplates();
