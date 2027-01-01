// Compare a value supplied in another register with its authoritative equipment row.
function checkLinkedRegister(table, mapping, other, config, classes, capacity) {
    const {requireThat} = StandardCheck;
    const {tag, field, unit, property, equipmentClass} = config;
    const sourceField = mapping.fields[property], sourceUnit = mapping.units[property];
    const names = [tag, field, unit].filter(Boolean);
    requireThat(tag && field && sourceField && equipmentClass &&
        names.every(name => other.columns.includes(name)) && new Set(names).size === names.length &&
        Boolean(unit) === Boolean(sourceUnit), "chooseLink");
    requireThat(other.rows.length && other.rows.length <= Math.min(capacity, 12000) &&
        other.columns.length <= 250, "tooLarge");
    const value = (row, key) => key ? String(row.cells.get(key)?.value ?? "") : "";
    const address = (data, row, key) => columnLabel(data.columns.indexOf(key)) + row.index;
    const byTag = new Map();
    for (const row of table.rows) {
        const id = value(row, mapping.tag);
        if (id.trim()) byTag.set(id, byTag.has(id) ? null : row);
    }
    function sameNumber(left, right) {
        if (left.length > 96 || right.length > 96) return false;
        try { return fixed(left.replace(",", ".")) === fixed(right.replace(",", ".")); }
        catch { return false; }
    }
    return other.rows.map(row => {
        const id = value(row, tag), supplied = value(row, field), suppliedUnit = value(row, unit);
        const original = byTag.get(id);
        let reference;
        let status = "ok", column = field, expected = "", requirement = "";
        if (!id.trim() || original === undefined) status = "noReference";
        else if (!original) status = "manyReferences";
        else if (row.cells.get(tag)?.numeric) status = "numericId";
        else {
            const originalClass = value(original, mapping.cls);
            const cls = classes.get(equipmentClass);
            const expectedValue = value(original, sourceField), expectedUnit = value(original, sourceUnit);
            const match = [cls.id, cls.code, cls.name].filter(Boolean).includes(originalClass);
            if (!match) status = "differentClass";
            else if (unit && (!suppliedUnit.trim() || suppliedUnit !== expectedUnit)) status = "linkedUnit";
            else if (!sameNumber(supplied, expectedValue)) status = "linkedValue";
            expected = match ? [expectedValue, expectedUnit].filter(Boolean).join(" ") : cls.code;
            const key = !match ? mapping.cls : status === "linkedUnit" ? sourceUnit : sourceField;
            reference = {row:original.index, column:key, cell:address(table,original,key)};
            requirement = [table.name,table.sheet,address(table,original,match ? sourceField : mapping.cls),expected]
                .filter(Boolean).join(" · ");
        }
        if (["noReference","manyReferences","differentClass","numericId"].includes(status)) column = tag;
        if (status === "linkedUnit") column = unit;
        return {row:row.index, tag:id, classId:classes.get(equipmentClass).code, property, value:supplied,
            unit:suppliedUnit, status, expected, requirement, column, cell:address(other,row,column),
            source:other.name, sheet:other.sheet || "", linked:true, reference};
    });
}
