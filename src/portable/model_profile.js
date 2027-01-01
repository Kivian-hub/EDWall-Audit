"use strict";

// Called inside the disposable calculation worker, before changing any form fields.
async function modelProfile(table, {count, standard, works, project}) {
    if (table.columns[1] === "GlobalId" && !project) throw new Error("modelInvalid");
    if (project && !modelProjectColumns(table.columns).length) throw new Error("modelInvalid");
    if (table.rows.length !== count) throw new Error("modelInvalid");
    const tags = new Set();
    const lines = ["work_id,quantity,unit"];
    for (const row of table.rows) {
        const tag = row.cells.get("Tag").value;
        if (!tag.trim() || tag.length > 4096 || tags.has(tag)) throw new Error("modelTag");
        tags.add(tag);
        if (!works) lines.push('"' + tag.replaceAll('"', '""') + '",1,count');
    }
    const file = works ?? new File([lines.join("\r\n") + "\r\n"], "Tag-counts.csv", {type: "text/csv"});
    const source = await readInput(file, null);
    if (!source.rows.length || source.rows.length > 100000) throw new Error("modelWorksError");
    const ref = table => ({path: table.name, address: table.name, version: standard?.revision ?? "3D",
        sha256: table.sha256});
    const profile = {profileId: works ? "3D-Tag-costs" : "3D-Tag-counts", version: "1.0.0",
        sourceRef: ref(source), grain: ["work_id"], measure: works ? "cost" : "quantity",
        unitField: works ? "currency" : "unit", measureKind: "sum", allocation: "single",
        scale: works ? 2 : 0, rounding: "HALF_EVEN",
        steps: [{rightRef: ref(table), rightRowKey: ["Tag"], leftKey: ["work_id"], rightKey: ["Tag"],
            keyTypes: [{left: "text", right: "text"}], join: "inner", minMatches: 1, maxMatches: 1,
            recipientKey: ["GlobalId"], filters: []}]};
    return {source, file, restored: {profile, inputSelection: {sourceSheet: null, rightSheets: [table.sheet]}}};
}
