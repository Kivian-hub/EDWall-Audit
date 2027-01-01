"""Build traceable E11 evidence and the E16 companion for reviewed DS properties."""
from hashlib import sha256
import json
from .assignments import require, dumps
from .revision_review import history


def digest(data):
    return sha256(data).hexdigest()


def approved_series(db, ref, project, package, revision, tags_sha, properties_sha):
    events = history(db, ref)
    stages = ["prepare", "technical_decision", "review", "approve", "release", "accept"]
    require([r["action"] for r in events] == stages)
    require([r["role"] for r in events] == ["R03", "R06", "R02", "R05", "R05", "R14"])
    require(len({r["actor"] for r in events}) == 5 and events[-1]["status"] == "accepted")
    require(all((r["object"], r["project"], r["revision"], r["sourceSha256"]) ==
                (package, project, revision, tags_sha) for r in events))
    pin = db.execute("""SELECT b.sha FROM local_object o JOIN membership m ON m.delivery_id=o.delivery
                        JOIN source s ON s.id=m.source_id JOIN original b ON b.id=s.blob_id
                        WHERE o.ref=? AND m.logical_id='TagProps'""", (ref,)).fetchone()
    require(pin and pin[0] == properties_sha)
    return events


def prepare(binding, standard, fields, model, asset, facts, documents, decisions, events):
    """Accept only one exact class/code/position pair and independently bound parent bytes."""
    require(binding["schema"] == "edwall.project-binding/1" and binding["localProjectId"])
    meta, mapping = json.loads(standard), json.loads(fields)
    project = binding["projectCode"]
    e04 = {key: meta[key] for key in ("packageId", "projectId", "revision", "kind")}
    e04["manifestSha256"] = digest(standard)
    require(mapping["projectCode"] == project and binding["e04"] == mapping["reference"] == e04
            and mapping["purpose"] == meta["purpose"] == "E04" and mapping["recipient"] == "Handover"
            and binding["fieldsSha256"] == digest(fields) and binding["ifcSha256"] == model["snapshot"]["sourceSha256"])
    selections = [row for row in model["objects"] if row["elementId"] == asset["GlobalId"]]
    require(len(selections) == 1 and selections[0]["tag"] == asset["Тег"])
    attrs = selections[0]["attributes"]
    require(attrs["RecordId"] == asset["ID"] and attrs["ClassId"] == asset["Класс"])
    matches = [c for c in mapping["classes"] if c["classId"] == asset["Класс"] and c["code"] == asset["Код"]]
    require(len(matches) == 1 and events[-1]["object"] == asset["Пакет"])
    required = matches[0]["fields"]
    require(len(facts) == len(required) and {r["Поле"] for r in facts} == required.keys())
    observations, trace, files = [], [], {}
    for row in facts:
        require(all(row[k] == asset[k] for k in ("ID", "Тег", "Пакет", "Подрядчик")))
        slot, number, revision, page = row["Поле"], row["Номер"], row["Редакция"], row["Лист"]
        definition = required[slot]
        value = row["Значение"]
        require(value.strip() and definition["propertyId"] == row["ID поля"] and int(page) > 0)
        label, _, unit = row["Свойство и единица"].partition(" · ")
        require((unit or None) == definition["unit"] and definition["name"] == label)
        raw = documents[(number, revision)]
        path = "data/sources/" + digest(raw) + ".pdf"
        files[path] = raw
        evidence = {"fileSha256": digest(raw), "locator": f"{path}#page={page}"}
        observations.append(dict(objectId=asset["ID"], classId=asset["Класс"], propertyId=row["ID поля"],
                                 raw=value, value=value, unit=unit or None, status="checked", evidence=evidence))
        record = dict(slot=slot, propertyId=row["ID поля"], value=value, unit=unit or None,
                      document=number, revision=revision, page=int(page), sha256=digest(raw))
        if row["Решение"]:
            decision = decisions[row["Решение"]]
            require(decision["Тег"] == asset["Тег"] and decision["Поле"] == slot and
                    decision["Раздел"] == asset["Раздел"] and decision["Подрядчик"] == asset["Подрядчик"]
                    and decision["Состояние"] == "Согласовано" and decision["Владелец"] == "R06"
                    and decision["Принятое значение"] == value and decision["Источник 2"] == number+"@"+revision
                    and decision["Основание"] and decision["ID"] in events[1]["reason"])
            record["technicalDecision"] = dict(id=decision["ID"], previous=decision["Вариант 1"],
                previousSource=decision["Источник 1"], actor=events[1]["actor"], reason=decision["Основание"],
                date=decision["Дата"], event=events[1]["id"])
        trace.append(record)
    files["data/payload.json"] = dumps({"observations": observations, "sourceRevisions": [dict(document=v["document"], revision=v["revision"], sha256=v["sha256"]) for v in trace]}).encode()
    companion = dict(schema="edwall.audit.field-evidence/1", projectCode=project, binding=binding, purpose="E16",
                     sourcePackage=asset["Пакет"], objectId=asset["ID"], classId=asset["Класс"], code=asset["Код"],
                     tag=asset["Тег"], GlobalId=asset["GlobalId"], fields=trace, decisions=events)
    return files, companion


def attach(companion, release, values, decision, reference):
    require(release["kind"] == "validated" and decision["outcome"] == "publish"
            and decision["reviewer"] != companion["decisions"][0]["actor"])
    require(len(values) == len(companion["fields"]) == len(decision["approved"]))
    expected = {f["propertyId"]: f for f in companion["fields"]}
    require(set(expected) == {v["propertyId"] for v in values})
    for value in values:
        row = expected[value["propertyId"]]
        require(value["objectId"] == companion["objectId"] and value["classId"] == companion["classId"]
                and value["status"] == "agreed" and value["decisionId"] == decision["id"]
                and row["value"] == value["value"] and row["unit"] == value["unit"])
    return dict(companion, reference=release, decision=decision, e10=reference, recipient="Handover")

