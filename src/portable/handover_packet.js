"use strict";

// This review packet is independent of the signed-in E16 workflow.
function handoverIssues(result, comparison, viewSelected) {
    const codes = new Set(result.calculation.issues.map(issue => issue.code));
    const {contributions, totals} = result.reconciliation;
    for (const row of contributions) {
        if (row.distribution === "ambiguous") codes.add("AMBIGUOUS");
        if (row.distribution === "unassigned") codes.add("UNASSIGNED");
    }
    for (const entry of result.details) {
        if (entry.record === "source" && entry.distribution === "allocated") {
            const remainder = JSON.parse(entry.details).roundingRemainder;
            if (!/^-?0(?:\.0+)?$/.test(remainder)) codes.add("ROUNDING_REMAINDER");
        }
    }
    if (totals.length > 1) codes.add("MULTIPLE_UNITS");
    if (result.measures.ratio?.approvalBlocked) codes.add("RATIO_BLOCKED");
    if (result.calculation.approvalBlocked && !codes.size) codes.add("CALCULATION_BLOCKED");
    if (viewSelected && !comparison) codes.add("INVALID_VIEW");
    if (comparison?.differenceCount) codes.add("VIEW_MISMATCH");
    return [...codes];
}

function handoverCheck(condition, code = "handoverInvalid") {
    if (!condition) throw new Error(code);
}

function handoverString(value, max) {
    return typeof value === "string" && value.trim().length > 0 && value.length <= max;
}

function handoverDecimal(value) {
    return typeof value === "string" && value.length <= 256 && /^-?\d+(?:\.\d+)?$/.test(value);
}

function handoverRows(result) {
    const contributions = result.reconciliation.contributions;
    handoverCheck(contributions.length >= 1 && contributions.length <= 100000, "handoverRowsLimit");
    const seen = new Set(), rows = [];
    let current, key;
    // The worker emits one source record followed by its transitions and recipients.
    // Use its exact grouping, never a display-key lookup or a UI filter.
    for (const detail of result.details) {
        if (detail.record === "source") {
            const row = contributions[rows.length];
            handoverCheck(row && row.unit === detail.unit && row.source === detail.amount &&
                row.distribution === detail.distribution && handoverString(row.id, 4096) &&
                !seen.has(row.id) && handoverString(row.unit, 1024) &&
                handoverDecimal(row.source) && handoverDecimal(row.joined) &&
                row.locators.length >= 2 && row.locators.every(item => handoverString(item, 4096)));
            seen.add(row.id);
            key = detail.sourceKey;
            current = {...row, recipients: []};
            rows.push(current);
        } else if (detail.record === "recipient") {
            const {assignment, recipient, amount} = detail;
            handoverCheck(current && key === detail.sourceKey && current.unit === detail.unit &&
                handoverString(assignment, 4096) && handoverDecimal(amount));
            const cells = JSON.parse(recipient);
            handoverCheck(Array.isArray(cells) && cells.length > 0);
            // Keep the serialized key untouched, including numeric precision and leading zeros.
            current.recipients.push({assignment, recipient, amount});
        }
    }
    handoverCheck(rows.length === contributions.length &&
        rows.every(row => row.matches === row.recipients.length));
    return rows;
}

async function buildHandoverPacket(result, files, issues, review, registry = null) {
    const {scope, asOf} = result.reconciliation.meta;
    const {totals} = result.reconciliation;
    const profile = result.profile.profileId + "@" + result.profile.version;
    handoverCheck(handoverString(scope, 512) && validAuditUtc(asOf) && handoverString(profile, 1024));
    handoverCheck(!review || (!issues.length && handoverString(review.reviewer, 512) &&
        handoverString(review.reason, 512)), "handoverNoteRequired");
    // checkTable has verified every profile hash against the bytes used by the worker.
    // File names come from the actual selection, which may differ from the profile paths.
    const refs = [result.profile.sourceRef, ...result.profile.steps.map(step => step.rightRef)];
    handoverCheck(files.length === refs.length && refs.length >= 2 && refs.length <= 17);
    const inputs = files.map(({name}, index) => {
        const sha256 = refs[index].sha256;
        handoverCheck(handoverString(name, 1024) && /^[a-f0-9]{64}$/.test(sha256));
        return {name, sha256};
    });
    const rows = handoverRows(result);
    const payload = {scope, asOf, profile, inputs, blocked: Boolean(issues.length), issues, review, rows, totals};
    if (registry) {
        const tags = rows.map((_,i) => AuditLinks.tagAt(result,i));
        const subset = EDWallLinks.select(EDWallLinks.forHandover(registry),tags);
        if (subset.events.length) {
            payload.documentLinks = await EDWallLinks.seal(subset);
            rows.forEach((row,i) => { if (row.id !== tags[i]) row.tag = tags[i]; });
        }
    }
    // Native JSON property order is part of the file format. The regular sorted
    // reconciliation exporter would change the digest on manual import.
    const bytes = new TextEncoder().encode(JSON.stringify(payload));
    const schema = "edwall.audit.review.v1";
    const overhead = JSON.stringify({schema, sha256: "0".repeat(64), payload: null}).length - 4;
    handoverCheck(bytes.length + overhead <= 128 * 1024 * 1024, "handoverSizeLimit");
    return {schema, sha256: await shaBytes(bytes), payload};
}

function verifyHandoverReceipt(value, packet, nonce) {
    handoverCheck(value && value.type === "edwall.audit.receipt.v1" &&
        Object.keys(value).length === 5 && value.nonce === nonce, "handoverBadReceipt");
    if (value.status === "rejected" && value.count === 0 &&
        (value.sha256 === packet.sha256 || value.sha256 === "")) throw new Error("handoverRejected");
    handoverCheck(["received", "duplicate"].includes(value.status) &&
        value.sha256 === packet.sha256 && value.count === packet.payload.rows.length, "handoverBadReceipt");
    return value;
}

function verifyHandoverComment(value, packet, nonce) {
    handoverCheck(value && value.type === "edwall.audit.comment.v1" &&
        Object.keys(value).length === 5 && value.nonce === nonce && value.sha256 === packet.sha256 &&
        handoverString(value.comment, 1000) && value.comment === value.comment.trim() &&
        packet.payload.rows.some(row => row.id === value.id), "handoverBadComment");
    return value;
}
