"""Technical field evidence for a named ME review, limited to its assigned tag."""
import json
import re
import threading

from . import pdf_inbox
from .assignments import require, dumps
from .followup import _object, store_file
from .register_inspection import digest, original_files, table, unique, model_records, FIELDS


def compare(project, files, key):
    statement = unique(table(files["Decisions.csv"]), "ID")[key]
    tag, field = statement["Тег"], statement["Поле"].split()[0]
    require(key.startswith(project+"-") and statement["Раздел"]=="ME" and statement["Владелец"]=="R06")
    equipment = "изделия" in statement["Поле"]
    index = FIELDS.index(field)
    reg = unique(table(files["Tags.csv"]), "Тег")[tag]
    require(reg["Раздел"]=="ME")
    ifc = project+".ifc"
    model = model_records(files[ifc],project)[reg["ID"]]
    require(model["tag"]==tag and model["meta"]["Discipline"]=="ME")
    group = model["equipment" if equipment else "attributes"]
    require(len(group)==8)
    label, actual = list(group.items())[index]
    registry = unique(table(files["Equipment.csv"]),"ID")[reg["ID"]] if equipment else reg
    require(registry["Тег"]==tag)
    books = table(files["Documents.csv"])
    refs = []
    for side in ("1","2"):
        link, value = statement["Источник "+side],statement["Вариант "+side]
        if "@" not in link:
            require(side=="1" and link.startswith(project+"-DS-"))
            continue
        name, version = link.split("@")
        version, _, leaf = version.partition(" / ")
        document, = [x for x in books if x["Номер"]==name and x["Редакция"]==version]
        path = document["Файл"].split("/")[-1]
        require(name.startswith(project+"-") and path in files)
        refs.append(dict(number=name,revision=version,file=path,sha256=digest(files[path]),page=int(leaf or 1),value=value))
    require(refs)
    pages = pdf_inbox.analyze(pdf_inbox.browser(),b"",b"",{},threading.Event(),documents=[files[x["file"]] for x in refs])
    require(len(pages)==len(refs))
    for item, doc in zip(refs,pages):
        text = doc[item["page"]-1]
        require(tag in text and item["number"] in text)
        lines = re.split(r"(?<! )  (?! )",text)
        matches = [s for s in lines if s.startswith(label+"   ") or s.startswith(tag+"   ")]
        evidence = []
        for line in matches:
            cells = line.split("   ")
            if cells[0]==label and cells[-1]==item["value"]:
                evidence.append(line)
            elif cells[0]==tag and len(cells)==10 and cells[index+2]==item["value"]:
                evidence.append(line)
        require(len(evidence)==1)
        item["fragment"] = evidence[0]
    history = [row for row in table(files["Evidence.csv"]) if row["Тег"]==tag and row["Поле"]==field
               and ("-2111-" in row["Номер"])==equipment]
    require(history and all(row["GlobalId"]==model["guid"] for row in history))
    if "@" in statement["Источник 1"]:
        require(any(r["Редакция"]==refs[0]["revision"] and r["Номер"]==refs[0]["number"]
                    and r["Значение"]==statement["Вариант 1"] for r in history))
    else:
        require(any(r["Пакет"]==statement["Источник 1"] and r["Значение"]==statement["Вариант 1"] for r in history))
    require(actual==statement["Вариант 2"])
    return dict(id=key,project=project,tag=tag,attribute=field,label=label,equipment=equipment,
                registry=registry[field],registrySha256=digest(files["Equipment.csv" if equipment else "Tags.csv"]),
                model=actual,globalId=model["guid"],modelSha256=digest(files[ifc]),documents=refs,
                history=history,decision=statement,sourceSha256=digest(files["Decisions.csv"]),
                verified=statement["Состояние"]=="Согласовано" and statement["Принятое значение"]==actual)


def get(store,user,project,body):
    require(set(body)=={"ref"} and user["role"] in {"R02","R03","R06","R05"})
    ref = body["ref"]
    with store.db() as db:
        row = _object(db,user,ref,"history","technical")
        area = json.loads(row["area"])
        require(area["discipline"]=="ME")
        saved = db.execute("SELECT data FROM verification_file WHERE ref=? AND path='comparison'",(ref,)).fetchone()
        if saved:
            return json.loads(saved[0])
        require(user["role"]=="R03")
        _object(db,user,ref,"prepare","technical")
        files = original_files(db,row["delivery"])
    result = compare(project,files,area["object_id"])
    require(result["sourceSha256"]==row["sha"])
    with store.db(write=True) as db:
        _object(db,user,ref,"prepare","technical")
        store_file(db,ref,"comparison",dumps(result).encode())
    return result
