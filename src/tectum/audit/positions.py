"""Project-local positions and links to the actual DS row and source document."""
from collections import defaultdict
from .equipment_registry import stable_position_id


def check_register(table, project, attributes, *, key="ID", tag="Тег"):
    """Read the whole register once, retaining both sides of every duplicate."""
    slots = list(attributes)
    if not project or not slots or len(set(slots)) != len(slots) or not {tag, key, *slots} <= set(table.columns):
        raise ValueError("INVALID_REGISTER_MAPPING")
    seen = defaultdict(list)
    missing = []
    positions = {}
    for row in table.rows:
        ident, label = row.values[key], row.values[tag]
        if not isinstance(ident, str) or not ident.strip() or not isinstance(label, str) or not label.strip():
            raise ValueError("EMPTY_REGISTER_KEY")
        position = stable_position_id("Tags", [project, ident])
        if position in positions:
            raise ValueError("DUPLICATE_POSITION_KEY")
        positions[position] = dict(id=ident, tag=label, address=row.cells[key].address)
        seen[label].append(dict(id=ident, address=row.cells[tag].address))
        for slot in slots:
            if row.values.get(slot) is None or not str(row.values[slot]).strip():
                missing.append(dict(id=ident, field=slot, address=row.cells[slot].address))
    return dict(project=project, revision=table.version, sha256=table.sha256, positions=positions,
                missing=missing, duplicates={t: rows for t, rows in seen.items() if len(rows) > 1})


def passport(view, project, area, ident):
    """Only raw observations. A link or a populated value is never a decision."""
    if area["project"] != project or area["object_type"] != "submission":
        raise ValueError("PROJECT_MISMATCH")
    groups = {}
    for table in view["tables"]:
        entries = []
        for row in table["rows"]:
            record = {c["column"]: c["raw"] for c in row["cells"]}
            if record.get("ID") != ident:
                continue
            if (record["Пакет"], record["Подрядчик"]) != (area["package"], area["organization"]):
                raise ValueError("SOURCE_MISMATCH")
            entries.append((record, row["evidence"]))
        groups[table["id"]] = entries
    if len(groups.get("Tags", [])) != 1 or len(groups.get("Equipment", [])) != 1:
        raise ValueError("AMBIGUOUS_POSITION")
    (asset, original), = groups["Tags"]
    (instance, _), = groups["Equipment"]
    if (asset["Тег"] != instance["Тег"] or asset["Модуль"] != area["module"]
            or asset["Раздел"] != area["discipline"] or instance["Модуль"] != area["module"]):
        raise ValueError("SOURCE_MISMATCH")
    documents = {(r["Номер"], r["Редакция"], r["Лист"]) for r, _ in groups["DocTag"]
                 if r["Тег"] == asset["Тег"]}
    fields = {}
    for r, evidence in groups["TagProps"]:
        slot = r["Поле"]
        if r["Тег"] != asset["Тег"] or not slot or slot in fields:
            raise ValueError("AMBIGUOUS_FIELD")
        doc = r["Номер"], r["Редакция"], r["Лист"]
        fields[slot] = dict(propertyId=r["ID поля"], label=r["Свойство и единица"], value=r["Значение"],
                            document=doc[0], revision=doc[1], page=doc[2], decision=r["Решение"],
                            linked=doc in documents, address=evidence["address"], sha256=evidence["sha256"])
    return dict(positionId=stable_position_id("Tags", [project, ident]), project=project, id=ident,
                tag=asset["Тег"], equipment=instance["Изделие"], module=asset["Модуль"],
                discipline=asset["Раздел"], package=area["package"], revision=area["revision"],
                GlobalId=asset["GlobalId"], classId=asset["Класс"], source=original["address"],
                sha256=original["sha256"], fields=fields)

