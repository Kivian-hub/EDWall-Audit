// Profile diagnostics run in the worker before any join, aggregation or publication.
function inputMapping(profile, tables, options, prior) {
    if (!supportedProfile(profile) || tables.length !== profile.steps.length + 1) throw new Error("UNSUPPORTED_PROFILE");
    const requirements = tables.map(() => new Map());
    const add = (index, column, type = "text") => requirements[index].set(column, type);
    profile.grain.forEach(key => add(0, key));
    profile.steps.forEach((step, i) => {
        for (const key of [...step.rightRowKey, ...step.recipientKey]) add(i + 1, key);
        for (const filter of step.filters) add(i + Number(filter.side === "right"), filter.column, filter.type);
        step.keyTypes.forEach(({left, right}, n) => {
            add(i, step.leftKey[n], left);
            add(i + 1, step.rightKey[n], right);
        });
    });
    add(0, profile.measure, "decimal");
    add(0, profile.unitField, "unit");
    if (profile.measureKind === "ratio") add(0, options?.denominator, "decimal");
    const schema = tables.map((table,i) => {
        const expected = requirements[i];
        const columns = table.columns.map(name => {
            const examples = [];
            for (const row of table.rows.slice(0, 8)) {
                const value = row.cells.get(name)?.value;
                if (value != null && String(value).trim() && examples.length < 2)
                    examples.push(String(value).slice(0, 100));
            }
            return {name, type:expected.get(name) ?? "unused", examples};
        });
        return {name:table.name, sheet:table.sheet ?? null, delimiter:table.delimiter ?? null, columns,
            numberLocale:"invariant", emptyPolicy:"blank", unitField:i === 0 ? profile.unitField : null};
    });
    const changes = [];
    for (const [i, table] of tables.entries()) {
        const before = prior?.[i];
        const expected = requirements[i];
        const oldNames = before?.columns.map(c=>c.name) ?? [];
        const names = new Set(table.columns);
        const required = [...expected.keys()].filter(name=>!names.has(name));
        const unused = table.columns.filter(name=>!expected.has(name));
        const added = before ? table.columns.filter(name=>!oldNames.includes(name)) : [];
        const removed = oldNames.filter(name=>!names.has(name));
        const delimiterChanged = Boolean(before && before.delimiter !== schema[i].delimiter);
        const headerChanged = Boolean(before && json(table.columns) !== json(oldNames));
        const contentChanged = table.sha256 !== (i ? profile.steps[i-1].rightRef : profile.sourceRef).sha256;
        changes.push({required, unused, added, removed, delimiterChanged, headerChanged, contentChanged});
    }
    return {schema, changes, blocked:changes.some(c=>c.required.length || c.delimiterChanged || c.headerChanged || c.contentChanged)};
}

function validateInputSchema(schema, count) {
    return Array.isArray(schema) && schema.length === count && schema.every(table =>
        table && [null, ",", ";", "\t"].includes(table.delimiter) && table.numberLocale === "invariant" &&
        table.emptyPolicy === "blank" && Array.isArray(table.columns) && table.columns.length &&
        table.columns.every(col=>typeof col?.name === "string" && col.name.trim() &&
            ["text","decimal","integer","boolean","unit","unused"].includes(col.type)) &&
        new Set(table.columns.map(c=>c.name)).size === table.columns.length);
}
