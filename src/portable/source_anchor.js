"use strict";

// The profile version, scope and calculation date are not engineering identities.
// Keep this optional projection separate from the published reconciliation.
function sourceLinkField(value) {
    return typeof value === "string" && value.length <= 240 && !!value.trim() &&
        !/[\u0000-\u001f\u007f-\u009f]/u.test(value);
}

function auditSourceAnchor(row, cell, source) {
    const field = name => {
        const item = row.cells.get(name);
        return !item?.numeric && sourceLinkField(item?.value) ? item.value : null;
    };
    const address = {project:field("project_id"), site:field("site_id"), position:field("position_id"),
        instance:field("instance_id"), revision:field("revision"), document:field("document_id"),
        tag:field("tag"), cell, source};
    if (!Object.values(address).every(sourceLinkField) || !/^[a-f0-9]{64}$/.test(source)) return null;
    const standard = {revision:field("standard_revision"), publicationSha256:field("publication_sha256"),
        stageId:field("stage_id"), classId:field("class_id"), propertyId:field("property_id"),
        requirementId:field("requirement_id")};
    address.standard = Object.values(standard).every(sourceLinkField) && /^[a-f0-9]{64}$/.test(standard.publicationSha256)
        ? standard : null;
    return address;
}

function collectSourceAnchors(table, result, maxBytes = 32 * 1024 * 1024) {
    if (!table.columns.includes("project_id")) return;
    const {meta:{scope, asOf}, contributions} = result.reconciliation;
    // Count the exact UTF-8 bytes of the outgoing catalog before structured
    // cloning. Each additional row inserts a comma into both arrays.
    const encoder = new TextEncoder();
    const size = value => encoder.encode(JSON.stringify(value)).byteLength;
    let length = size({schema:"edwall.handover.catalog.v2", scope, asOf, sha256:"0".repeat(64),
        tags:[], anchors:[]});
    // Excluded rows do not occur in the result. Match the actual measure cell,
    // never a tag or a row offset taken from a spreadsheet.
    const {measure} = result.profile;
    const byCell = new Map(table.rows.map(row => [row.cells.get(measure).address, row]));
    const anchors = [];
    for (const item of contributions) {
        const cell = item.locators[0];
        const row = byCell.get(cell);
        const anchor = row ? auditSourceAnchor(row, cell, table.sha256) : null;
        length += size(item.id) + size(anchor) + (anchors.length ? 2 : 0);
        if (length > maxBytes || !sourceLinkField(item.id)) {
            result.sourceLinkIssue = length > maxBytes ? "sourceLinkSize" : "sourceLinkKey";
            return;
        }
        anchors.push(anchor);
    }
    if (anchors.some(Boolean)) result.sourceAnchors = anchors;
}
