"""Primary register inspection, attributed findings and source comparisons."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import io
import json
import re
import threading

from . import pdf_inbox
from .inspection_drawings import drawing_index
from .assignments import dumps, require, visible

FIELDS = tuple(f"A{i}" for i in range(1, 9))
ROOT = "03_Input/CSV/"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def table(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
    require(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames))
    rows = list(reader)
    require(all(None not in row and None not in row.values() for row in rows))
    return rows


def unique(rows, field):
    result = {x[field]: x for x in rows}
    require(len(result) == len(rows))
    return result


def norm(value):
    return " ".join(str(value).split())


def step_text(text):
    return re.sub(r"\\X2\\([A-Fa-f0-9]+)\\X0\\", lambda m: bytes.fromhex(m[1]).decode("utf-16-be"),
                  text.replace("''", "'"))


def model_records(raw, project):
    # Resolve explicit property sets and placements. Do not ingest IFC document associations.
    data = raw.decode("utf-8-sig")
    refs = {int(i): value for i, value in re.findall(r"^#(\d+)=(.*);$", data.replace("\r", ""), re.M)}
    groups = defaultdict(dict)
    for val in refs.values():
        if not val.startswith("IFCRELDEFINESBYPROPERTIES("):
            continue
        match = re.search(r",\(#(\d+)\),#(\d+)\)$", val)
        if not match:
            continue
        key, link = map(int, match.groups())
        pset = refs[link]
        name = re.search(r",'(EDWall(?:_Properties|_Equipment)?)',", pset)
        if not name:
            continue
        props = {}
        for index in re.findall(r"#(\d+)", pset):
            field = re.fullmatch(r"IFCPROPERTYSINGLEVALUE\('(.*?)',\$,IFC\w+\('(.*?)'\),\$\)", refs[int(index)])
            if field:
                props[step_text(field[1])] = step_text(field[2])
        groups[key][name[1]] = props
    identified = {}
    for key, group in groups.items():
        meta = group.get("EDWall", {})
        if not meta.get("RecordId"):
            continue
        require(meta.get("Project") == project and meta["RecordId"].startswith(project + "-"))
        element = refs[key]
        tag = re.match(r"IFC\w+\('([^']+)',\$,'([^']+)'", element)
        place = re.search(r",#(\d+),#\d+,", element)
        require(tag and place)
        local = refs[int(place[1])]
        axis = refs[int(re.search(r",#(\d+)\)$", local)[1])]
        position = refs[int(re.search(r"#(\d+)", axis)[1])]
        coords = [float(value) for value in position.split("((")[1].split("))")[0].split(",")]
        uid = meta["RecordId"]
        require(uid not in identified)
        identified[uid] = dict(tag=step_text(tag[2]), guid=tag[1], xyz=coords, meta=meta,
                               attributes=group.get("EDWall_Properties", {}), equipment=group.get("EDWall_Equipment", {}))
    require(identified)
    return identified


def value_list(obj, equipment):
    return [str(v) for v in (obj["eqattrs"] if equipment else obj["attrs"]).values()]


def supplier(obj):
    return obj.get("supplier") or ("V01" if obj["module"] in {"M01", "M04", "M07"} else "V02")


def subject(role, obj):
    if role == "R01":
        return role if (obj["disc"], obj["module"]) == ("VA", "M01") else "-".join((role, obj["disc"], obj["module"]))
    if role == "R10":
        return "R10" if supplier(obj) == "V01" else "R10-" + supplier(obj)
    if role == "R12":
        return role if obj["module"] == "M01" else "R12-" + obj["module"]
    return role


def inspect_records(project, files, design, pages, *, primary=True):
    require(design["project"] == project)
    objects = unique(design["objects"], "id")
    tags = unique(design["objects"], "tag")
    equipment = {o["eq"]: o for o in objects.values() if o["eq"]}
    require(all(key.startswith(project + "-") for key in objects))
    links = unique(design["links"], "ID связи")
    require(all(k.startswith(project + "-") and x["Проект"] == project for k, x in links.items()))
    sums = {n: digest(data) for n, data in files.items()}
    findings = defaultdict(list)
    pending = []
    proof = {}
    counts = Counter()
    model_path = "07_3D/" + project + ".ifc"
    model = model_records(files[model_path], project)

    def add(role, to, obj, rule, field, old, new, path, at, *, uid=None, code=None):
        key = uid or obj["id"]
        who = subject(to, obj)
        at = str(at)
        business = [project, key, path, at, field, rule]
        ident = code or project + "-AU-" + digest(dumps(business).encode())[:20]
        row = dict(id=ident, object=key, field=field, observed=str(old), expected=str(new),
                   rule=rule, location=at, source=path, sha256=sums[path])
        findings[(role, who)].append(row)
        counts[rule] += 1

    for name in ("Tags", "Equipment", "Links"):
        path = ROOT + name + ".csv"
        current = table(files[path])
        key = "ID связи" if name == "Links" else "ID"
        index = unique(current, key)
        eq = name == "Equipment"
        target = links if name == "Links" else {k: o for k, o in objects.items() if not eq or o["eq"]}
        require(index.keys() <= target.keys())
        for uid, obj in target.items():
            if uid in index:
                continue
            if name == "Links":
                base = tags[obj["Откуда"]]
                field = "Откуда,Вид связи,Куда"
                value = " | ".join(obj[k] for k in field.split(","))
            else:
                base = obj
                field = "Изделие" if eq else "Тег"
                value = obj["eq" if eq else "tag"]
            add("R03", "R10" if eq else "R01", base, "Нет в реестре", field, "", value, path,
                name + " / " + uid, uid=uid, code=f"{project}-{name.upper()}-NEW-{uid.split('-')[-1]}")
        for line, row in enumerate(current, 2):
            uid = row[key]
            obj = target[uid]
            if name == "Links":
                base = tags[obj["Откуда"]]
                columns = {k: v for k, v in obj.items() if k in row and k != key}
            else:
                base = obj
                columns = {"Тег": obj["tag"], "Класс": obj["eqclass" if eq else "class_id"],
                           "Код": obj["eqcode" if eq else "code"], "Модуль": obj["module"]}
                if eq:
                    columns["Изделие"] = obj["eq"]
                else:
                    columns.update({"Area": obj["area"], "Unit": obj["unit"], "System": obj["system"], "Раздел": obj["disc"]})
                attrs = value_list(obj, eq)
                require(len(attrs) == 8)
                missing = [k for k in FIELDS if not row[k].strip()]
                if missing:
                    add("R03", "R10" if eq else "R01", obj, "Неполная строка A1–A8", ",".join(missing), "",
                        " | ".join(attrs[FIELDS.index(k)] for k in missing), path, f"{name}!{line}",
                        code=f"{project}-{name.upper()}-FIELDS-{uid.split('-')[-1]}")
                columns.update({k: v for k, v in zip(FIELDS, attrs) if row[k]})
            for field, expected in columns.items():
                actual = row[field]
                if actual == str(expected):
                    continue
                rule = {"Класс": "Класс не соответствует коду", "System": "Система не совпадает с тегом",
                        "Проект": "Другой проект", "Куда": "Ссылка на себя" if actual == row.get("Откуда") else
                        ("Чужое изделие" if actual in equipment else "Нет изделия")}.get(field, "Расхождение с листом данных")
                if field == "Куда" and "/" in actual:
                    rule = "Другой проект"
                if field in FIELDS and not eq and actual.endswith("-X"):
                    rule = "Значение вне проекта"
                if field in ("Тег", "Изделие"):
                    rule = ("Неверный разделитель" if re.search("[–—]", actual) else
                            "Кириллическая буква в теге" if re.search("[А-Яа-я]", actual) else "Дубликат номера")
                add("R02", "R01", base, rule, field, actual, expected, path,
                    f"{name}!{chr(65 + list(row).index(field))}{line} · {uid}", uid=uid)

    for uid, item in model.items():
        obj = objects[uid]
        if item["tag"] != obj["tag"]:
            add("R04", "R01", obj, "Тег модели", "Тег", item["tag"], obj["tag"], model_path, item["guid"])
        for prop, expected in obj["attrs"].items():
            old = item["attributes"].get(prop)
            if old is not None and old != str(expected):
                add("R04", "R01", obj, "Свойство модели", prop, old, expected, model_path, item["guid"])
    check_sheets(pages, objects, tags, equipment, model, add, pending, proof)
    if primary:
        check_history(files, objects, proof, add)
    batches = []
    for (role, to), rows in sorted(findings.items()):
        unique(rows, "id")
        for start in range(0, len(rows), 4000):
            batch = f"{project}-REG-{role}-{to}-{1 + start//4000:02d}"
            batches.append(dict(project=project, batch=batch, issuer=role, recipient=to, items=rows[start:start+4000]))
    return dict(project=project, hashes=sums, count=sum(counts.values()), rules=dict(counts), batches=batches,
                sources=proof, unresolved=pending, modelCount=len(model), training=True)

_ALPHABET = str.maketrans("АВЕКМНОРСТУХ", "ABEKMHOPCTYX")


def check_sheets(pages, objects, tags, equipment, model, add, pending, proof):
    aliases = defaultdict(list)
    for tag in tags:
        aliases[re.sub(r"(?<!\d)0+(?=\d)", "", tag)].append(tag)
    for path, texts in pages.items():
        for page, text in enumerate(texts, 1):
            if isinstance(text, dict):
                scan_serial(path, page, text, tags, equipment, add, pending, proof)
                continue
            if not text.strip():
                pending.append(dict(source=path, page=page, reason="OCR"))
                continue
            lines = re.split(r"(?<! )  (?! )", text)
            work = "Рабочая ведомость" in text[:260]
            site = "Исполнительная ведомость" in text[:260]
            order = "-2111-" in path
            if work or site or order:
                for line in lines:
                    cells = line.split("   ")
                    if len(cells) != (9 if site else 10) or not re.fullmatch(r"(M\d{2}|EQ-\d+|—)", cells[1]):
                        continue
                    tag = cells[0]
                    obj = tags.get(tag) or equipment.get(cells[1])
                    if not obj:
                        fixed = tag.translate(_ALPHABET).replace("/", "-")
                        obj = tags.get(fixed)
                        if not obj:
                            candidates = aliases[re.sub(r"(?<!\d)0+(?=\d)", "", fixed)]
                            if len(candidates) == 1:
                                obj = tags[candidates[0]]
                    if not obj:
                        pending.append(dict(source=path, page=page, tag=tag, reason="identity"))
                        continue
                    uid = obj["id"]
                    typ = "Tags" if work else "Equipment" if order else "AsBuilt"
                    proof.setdefault(uid, {})[typ] = [path, page]
                    if tag not in ("—", obj["tag"]):
                        add("R02", "R01" if work else "R10" if order else "R12", obj,
                            "Ошибочная запись РД", "Тег", tag, obj["tag"], path, page)
                    if site:
                        item = model.get(uid)
                        if item and cells[5] != "—":
                            expected = item["xyz"][2]
                            if abs(float(cells[5].replace(",", ".")) - expected) > .0051:
                                add("R02", "R12", obj, "Отметка отличается от IFC", "Z, м", cells[5],
                                    f"{expected:g}", path, page)
                    else:
                        for i, (field, value) in enumerate(obj["eqattrs" if order else "attrs"].items()):
                            if norm(cells[i+2]) != norm(value):
                                add("R02", "R10" if order else "R01", obj,
                                    "Конфликт с поставкой" if order else "Ошибочная запись РД",
                                    FIELDS[i] + "  " + field, cells[i+2], value, path, page)
                continue
            if "-5101" in path:
                obj = next((equipment[k] for k in re.findall(r"\bEQ-\d{6}\b", text) if k in equipment), None)
                if obj:
                    for field, value in {**obj["attrs"], **obj["eqattrs"]}.items():
                        for line in lines:
                            pair = line.split("   ")
                            if len(pair) == 2 and norm(pair[0]) == norm(field) and norm(pair[1]) != norm(value):
                                rule = ("Заводской номер не совпадает" if field in obj["eqattrs"] else
                                        "Устаревшая редакция" if "_R00." in path else "Несогласованный параметр")
                                add("R02", "R10" if field in obj["eqattrs"] else "R01", obj, rule,
                                    field, pair[1], value, path, page)
                continue
            for i, line in enumerate(lines):
                if line in tags and i+2 < len(lines) and lines[i+2].startswith("Изделие"):
                    obj = tags[line]
                    for j in range(i+3, min(i+22, len(lines)-1), 2):
                        field = lines[j]
                        if field not in obj["attrs"]:
                            break
                        if lines[j+1] != str(obj["attrs"][field]):
                            add("R02", "R01", obj, "Расхождение значения в чертеже", field, lines[j+1],
                                obj["attrs"][field], path, page)
                match = re.fullmatch(r"\d{1,3}   (\S+)", line)
                if not match:
                    continue
                tag = match[1]
                obj = tags.get(tag)
                if not obj:
                    fixed = tag.translate(_ALPHABET)
                    padded = aliases[re.sub(r"(?<!\d)0+(?=\d)", "", fixed)]
                    obj = tags.get(fixed) or (tags[padded[0]] if len(padded) == 1 else None)
                    if obj:
                        add("R02", "R01", obj, "Кириллица в обозначении" if tag != fixed else
                            "Неверная длина номера", "Тег", tag, obj["tag"], path, page)
                    elif re.match(r"\d{2}-\d{2}-", tag):
                        pending.append(dict(source=path, page=page, reason="drawing", tag=tag))
                if obj and i+2 < len(lines):
                    pair = lines[i+2].split("   ")
                    if len(pair) == 2 and pair[0] in obj["attrs"] and pair[1] != str(obj["attrs"][pair[0]]):
                        add("R02", "R01", obj, "Расхождение значения в чертеже", pair[0],
                            pair[1], obj["attrs"][pair[0]], path, page)


def check_history(files, objects, proof, add):
    for key in ("Snapshots", "IssueState"):
        path = "11_Roles/History/" + key + ".csv"
        rows = table(files[path])
        current = max(row["Срез"] for row in rows)
        for line, row in enumerate(rows, 2):
            if row["Срез"] != current:
                continue
            obj = objects[row["ID"]]
            if key == "IssueState":
                if row["Статус"] == "Открыто":
                    add("R03", "R10" if row["Исполнитель"] == "R10" else "R01", obj, row["Нарушение"],
                        "Статус", row["Статус"], "Закрыто", path, line, code=row["Вопрос"])
                continue
            expected = dict(zip(FIELDS, value_list(obj, False)))
            if obj["id"] in proof and "Tags" in proof[obj["id"]]:
                doc, page = proof[obj["id"]]["Tags"]
                expected.update({"Файл": doc.split("/")[-1], "Лист": str(page)})
            delta = [k for k in expected if row[k] != expected[k]]
            if delta:
                add("R03", "R10" if row["Исполнитель"] == "R10" else "R01", obj, "Проверка сведений в срезе",
                    ",".join(delta), " | ".join(row[k] for k in delta), " | ".join(expected[k] for k in delta),
                    path, line, code=f"{obj['id'].split('-')[0]}-HIST-{line}")
    for name in ("TagProps", "EqProps"):
        path = "11_Roles/DS/2026-11-30/" + name + ".csv"
        for line, row in enumerate(table(files[path]), 2):
            obj = objects[row["ID"]]
            value = value_list(obj, name == "EqProps")[FIELDS.index(row["Поле"])]
            if row["Значение"] != value:
                add("R03", "R11-" + row["Подрядчик"], obj, "Повторное расхождение DS", row["Поле"],
                    row["Значение"], value, path, f"{name}!H{line}",
                    code=f"{obj['id'].split('-')[0]}-DS-{name.upper()}-{line}")

def tag_reading(word):
    """Require two independent readings per segment. Never fill an unknown segment from a register."""
    literal = word["text"]
    reads = word.get("readings", [])
    if len(reads) != 2:
        return literal
    tokens = [value.split("-") for value in (literal, *reads)]
    if len({len(row) for row in tokens}) != 1:
        return None
    result = []
    for group in zip(*tokens):
        part, count = Counter(group).most_common(1)[0]
        if count < 2 or not re.fullmatch("[0-9A-Z]+", part):
            return None
        result.append(part)
    return "-".join(result)


def scan_serial(path, page, data, tags, equipment, add, pending, proof):
    words = data["words"]
    readings = []
    for w in words:
        candidate = tag_reading(w)
        if candidate in tags:
            readings.append((w, candidate))
    matched = [tags[value] for _, value in readings]
    ids = [equipment[w["text"]] for w in words if w["text"] in equipment]
    serials = [w for w in words if re.fullmatch(r"SN-\d+-\d+", w["text"])]
    found = {obj["id"]: obj for obj in matched + ids}
    if not found and len(serials) == 1:
        # Keep the literal reading. A serial alone must never select a position.
        for w in words:
            item = re.fullmatch(r"[EЕ][Q0О]-(\d{6})", w["text"])
            if not item:
                continue
            obj = equipment.get("EQ-" + item[1])
            if obj and obj["eqattrs"].get("Заводской номер изготовителя") == serials[0]["text"]:
                found[obj["id"]] = obj
    if len(found) != 1 or len(serials) != 1:
        pending.append(dict(source=path, page=page, reason="OCR", words=words))
        return
    obj = next(iter(found.values()))
    serial = serials[0]
    proof.setdefault(obj["id"], {})["scan"] = dict(source=path, page=page, serial=serial, words=words,
                                                   width=data["width"], height=data["height"])
    if readings:
        box, tag = readings[0]
        proof[obj["id"]]["scan"]["tag"] = dict(box, literal=box["text"], text=tag)
    target = obj["eqattrs"].get("Заводской номер изготовителя")
    if target and serial["text"] != target:
        add("R02", "R12", obj, "Опечатка в номере на скане", "Заводской номер изготовителя",
            serial["text"], target, path, page)

def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS inspection (
        ref TEXT PRIMARY KEY REFERENCES local_object(ref), actor TEXT NOT NULL,
        at TEXT NOT NULL, report TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS inspection_assignment (
        batch TEXT PRIMARY KEY, ref TEXT NOT NULL REFERENCES inspection(ref),
        sha TEXT NOT NULL, scope TEXT NOT NULL)""")


def original_files(db, delivery):
    return dict(db.execute("""SELECT s.path,b.bytes FROM membership m JOIN source s ON m.source_id=s.id
        JOIN original b ON b.id=s.blob_id WHERE m.delivery_id=?""", (delivery,)))


def _authorized(db, user, project, ref):
    require(user["role"] == "R03" and isinstance(ref, str))
    match = next(visible(db, user, "reconcile", ref), None)
    require(match)
    obj = match[0]
    area = json.loads(obj["area"])
    require(area["object_type"] == "inspection" and area["project"] == project)
    return obj["delivery"]


def inspect(store, user, project, body):
    require(set(body) == {"ref"})
    ref = body["ref"]
    with store.db() as db:
        delivery = _authorized(db, user, project, ref)
        saved = db.execute("SELECT report FROM inspection WHERE ref=?", (ref,)).fetchone()
        if saved:
            return json.loads(saved[0])
        files = original_files(db, delivery)
    docs = table(files[ROOT + "Documents.csv"])
    names = [row["Файл"] for row in docs]
    require(len(set(names)) == len(names) and all(n in files and n.endswith(".pdf") for n in names))
    require(all(row["Номер"].startswith(project + "-") for row in docs))
    design = json.loads(files["CAD/design.json"].decode("utf-8-sig"))
    read = pdf_inbox.analyze(pdf_inbox.browser(), b"", b"", {}, threading.Event(),
                             documents=[files[n] for n in names])
    require(all(int(row["Листов"]) == len(pages) for row, pages in zip(docs, read)))
    report = inspect_records(project, files, design, dict(zip(names, read)))
    report.update(drawings=drawing_index(docs, read, design), ref=ref, actor=user["name"], at=datetime.now(timezone.utc).isoformat(),
                  documents=len(read), pages=sum(map(len, read)), idMethod=design.get("idMethod"))
    with store.db(write=True) as db:
        require(_authorized(db, user, project, ref) == delivery)
        db.execute("INSERT INTO inspection VALUES(?,?,?,?)", (ref, user["name"], report["at"], dumps(report)))
        for packet in report["batches"]:
            db.execute("INSERT INTO inspection_assignment VALUES(?,?,?,?)",
                       (packet["batch"], ref, digest(dumps(packet).encode()), packet["recipient"]))
    return report
