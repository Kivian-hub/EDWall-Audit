"""Read the printed references in the supplied documents against both issued revisions."""
import json
import re
from collections import defaultdict
import base64

from .assignments import dumps, require
from .register_inspection import ROOT, digest, norm, table, unique, original_files
from .followup import _object, csv_data, current, event, store_file
from .supply_review import read_documents

REFERENCES = {"passport": ("04", "05"), "asBuilt": ("06",)}
PRINTED = re.compile(r"((?:04_Design|05_Procurement|06_AsBuilt)/[^\s/]+\.pdf)\s*•\s*лист\s+([1-9]\d*)\b")


def pdfs(files, paths):
    names = sorted(set(paths))
    result = {}
    for i in range(0, len(names), 32):
        selected = names[i:i+32]
        result.update(read_documents({"contracts/"+k: files[k] for k in selected}, selected))
    return result


def occurrence(pages, tag, identity):
    key = re.compile(r"(?<![\w-])" + re.escape(tag) + r"\s+" + re.escape(identity) + r"(?![\w-])")
    return [i for i, text in enumerate(pages, 1) if key.search(text)]


def evidence(doc, pages, number, sha):
    require(type(number) is int and 0 < number <= len(pages) == int(doc["Листов"]))
    return dict(file=doc["Файл"], document=doc["Номер"], revision=doc["Редакция"],
                page=number, sha256=sha, textSha256=digest(pages[number-1].encode()))


def compare(project, supply, supplied, initial, active):
    """No page or author is taken from a proposed correction."""
    inventory = unique(supply, "row")
    old = unique(table(initial[ROOT+"Documents.csv"]), "Файл")
    current = unique(table(active[ROOT+"Documents.csv"]), "Номер")
    tags = unique(table(active[ROOT+"Tags.csv"]), "ID")
    names = {r["file"] for x in supply for r in x["provenance"]["sources"].values()}
    before = pdfs(initial, names)
    now = pdfs(active, (current[old[n]["Номер"]]["Файл"] for n in names))
    printed = pdfs(supplied, (x[k] for x in supply for k in REFERENCES))
    result = []
    for row, x in sorted(inventory.items()):
        require(row.startswith(project+"-") and x["project"] == project and x["training"] is True)
        tag = x["tag"]
        point = tags[x["objectId"]]
        require(tag == point["Тег"] and x["module"] == point["Модуль"])
        designer = "R01" if (point["Раздел"], x["module"]) == ("VA", "M01") else (
            "R01-"+point["Раздел"]+"-"+x["module"])
        refs = x["provenance"]["sources"]
        require(set(refs) == {"04", "05", "06"})
        for kind, expected in REFERENCES.items():
            source = x[kind]
            h = digest(supplied[source])
            require(h == x[kind+"Sha256"] and len(printed[source]) == 1)
            text = norm(printed[source][0])
            require(all(x[k] in text for k in ("row","tag","serial","equipment","objectId","order","supplier")))
            claims = PRINTED.findall(text)
            require(len(claims) == len(expected) and sorted(f[:2] for f, _ in claims) == sorted(expected))
            for filename, page in claims:
                stated = refs[filename[:2]]
                require(stated["file"] == filename and int(page) == stated["page"])
                old_doc = old[filename]
                new_doc = current[old_doc["Номер"]]
                target = new_doc["Файл"]
                require(old_doc["Номер"].startswith(project+"-") and target.startswith(filename[:3])
                        and int(new_doc["Редакция"]) >= int(old_doc["Редакция"]))
                prior = evidence(old_doc, before[filename], int(page), digest(initial[filename]))
                identity = x["module"] if filename.startswith("04_") else x["equipment"]
                hits = occurrence(now[target], tag, identity)
                require(prior["sha256"] == stated["sha256"] and occurrence(before[filename], tag, identity) == [int(page)])
                require(len(hits) == 1)
                actual = evidence(new_doc, now[target], hits[0], digest(active[target]))
                result.append(dict(id=row+"-"+filename[:2], row=row, tag=tag, objectId=x["objectId"],
                                   module=x["module"], discipline=point["Раздел"], supplier=x["supplier"],
                                   author=x["author"], designer=project+"-"+designer, inspector=x["inspector"],
                                   kind=kind, source=source, sourceSha256=h, sourceRevision=x["revision"],
                                   sourcePage=1, original=prior, current=actual, moved=int(page) != hits[0]))
    require(len(unique(result,"id")) == 3 * len(supply))
    return result


def dependencies(source, supplied, links):
    """Keep the released contractor row immutable. Relate it to a verified 04 reference."""
    inventory = unique(source, "row")
    design = unique([q for q in links if q["id"].endswith("-04")], "row")
    files = {rev:"Supply/Contractor/Release_"+rev+".csv" for rev in ("00","01","02")}
    hashes = {name:digest(supplied[name]) for name in files.values()}
    for rev in ("00","01"):
        require(supplied[files[rev]] == supplied[files[rev].replace("Supply/","Supply/History/")])
    data = table(supplied[files["02"]])
    require(data and len(unique(data,"Строка")) == len(data))
    references = []
    for index, row in enumerate(data, 2):
        line = row["Строка"]
        require(line in inventory and line in design)
        item, link = inventory[line], design[line]
        require(all(row[k] == item[v] for k,v in (("ID","objectId"),("Тег","tag"),("Изделие","equipment"),
                    ("GlobalId","globalId"),("Класс тега","tagClass"))))
        require(row["Редакция"] == item["revision"] == "02" and
                row["Документ"] == link["original"]["file"] and row["Лист"] == str(link["original"]["page"]) and
                row["Значение"] == item["characteristics"].get(row["Параметр"]) and
                [float(row[k]) for k in "XYZ"] == item["xyz"])
        references.append(dict(link, id=line+"-A", kind="contractor", source=files["02"], sourcePage=None,
            sourceLine=index, sourceSha256=hashes[files["02"]], rowSha256=digest(dumps(row).encode()),
            linkedTo=link["id"], side="A"))
    return dict(contractorFiles=hashes, dependencies=references)


def scan(report, sources):
    report["links"] = compare(*sources)
    report.update(dependencies(sources[1], sources[2], report["links"]))


def dependent(report, row):
    return [x for x in report["dependencies"] if x["row"] == row and x["moved"]]


def latest(db, target):
    row = db.execute("SELECT body FROM verification_event WHERE target=? AND step='release' ORDER BY rowid DESC LIMIT 1",
                     (target,)).fetchone()
    require(row)
    return json.loads(row[0])


def active_pair(db, project, supply, register):
    left, right = latest(db, "supply"), latest(db, "Registry")
    for release, ref in ((left, supply), (right, register)):
        require(release["ref"] == ref and release["role"] == "R05" and release["project"] == project)
    return left, right


def stored(db, ref, *, archive=False):
    row = db.execute("SELECT data,sha FROM verification_file WHERE ref=? AND path='sheet-links.json'",
                     (ref,)).fetchone()
    require(row and digest(row[0]) == row[1])
    report = json.loads(row[0])
    if archive:
        return report
    a, b = active_pair(db, report["project"], report["supply"], report["registry"])
    require(report["supplyRelease"] == a["id"] and report["registryRelease"] == b["id"])
    return report


def examine(db, user, project, ref, supply, registry):
    right_name = 'review' if user['role']=='R02' else 'reconcile'
    root = _object(db, user, ref, right_name, "sheet_register")
    left = _object(db, user, supply, right_name, "supply")
    right = _object(db, user, registry, right_name, "correction")
    a, b = active_pair(db, project, supply, registry)
    require(root["sha"] == digest(dumps(b).encode()))
    prior = db.execute("SELECT previous, report FROM supply_review WHERE ref=?", (supply,)).fetchone()
    now = db.execute("SELECT previous, data FROM reinspection WHERE ref=?", (registry,)).fetchone()
    require(prior and now and prior[0] == now[0] and digest(prior[1].encode()) == a["evidence"])
    meta = json.loads(now[1])
    require(meta["project"] == project and not meta["partial"] and not meta["blocked"])
    initial = db.execute("SELECT delivery FROM local_object WHERE ref=?", (prior[0],)).fetchone()
    require(initial)
    original = original_files(db, initial[0])
    active = original_files(db, right["delivery"])
    require(all(meta["hashes"][n] == digest(raw) for n, raw in active.items()))
    files = original_files(db, left["delivery"])
    supplied = {k.removeprefix("contracts/"): v for k,v in files.items() if k.startswith("contracts/")}
    report = json.loads(prior[1])
    require(report["supplySha256"] == digest(supplied["supply.json"]))
    source = json.loads(supplied["supply.json"].decode("utf-8-sig"))
    require({r["row"] for r in report["rows"]} == {r["row"] for r in source} and
            len(source) == a["count"] == len(report["rows"]))
    provenance = dict(training=True, project=project, supply=supply, registry=registry,
                      supplyRelease=a["id"], registryRelease=b["id"], revision=meta["revision"],
                      supplySha256=report["supplySha256"], registrySha256=root["sha"])
    return provenance, (project, source, supplied, original, active)


def grouped(report):
    groups = defaultdict(list)
    for row in report["links"]:
        groups[row["row"]].append(row)
    return groups


def inspect(store, user, project, body):
    require(user["role"] == "R02" and set(body) == {"ref","action","registry","supply"})
    ref = body["ref"]
    with store.db() as db:
        require(not current(db, ref, "sheets", "inspect"))
        report, sources = examine(db, user, project, ref, body["supply"], body["registry"])
    scan(report, sources)
    rows = grouped(report)
    with store.db(write=True) as db:
        _object(db, user, ref, "review", "sheet_register")
        _object(db, user, report["supply"], "review", "supply")
        _object(db, user, report["registry"], "review", "correction")
        active_pair(db, project, report["supply"], report["registry"])
        require(not current(db, ref, "sheets", "inspect") and not db.execute(
            "SELECT 1 FROM verification_event WHERE target='sheets' AND step='inspect' "
            "AND json_extract(body,'$.parent')=? AND json_extract(body,'$.supplyRelease')=?",
            (report["registryRelease"], report["supplyRelease"])).fetchone())
        h = store_file(db, ref, "sheet-links.json", dumps(report).encode())
        found = event(db, user, ref, "sheets", "inspect", parent=report["registryRelease"],
                      project=project, supplyRelease=report["supplyRelease"], evidence=h, status="checked",
                      count=len(report["links"]), moved=sum(x["moved"] for x in report["links"]))
        return dict(event=found, rows=rows, dependencies=report["dependencies"])


def lane(db, area, details, role, actor, *, archive=False):
    require("journal" in details)
    root = details["journal"]
    report = stored(db, root, archive=archive)
    items = grouped(report).get(area["object_id"])
    require(items and area["project"] == report["project"] and area["revision"] == "01")
    row = items[0]
    require(area["module"] == row["module"] and area["discipline"] == row["discipline"] and
            area["contract"] == row["supplier"] and details["tag"] == row["tag"])
    if role == "R01":
        require(actor == row["designer"])
    elif role in ("R11","R03"):
        require(dependent(report, row["row"]))
        if role == "R11":
            require(actor == report["project"]+"-R11-A")
    elif role in ("R10", "R12"):
        key, kind = ("author", "passport") if role == "R10" else ("inspector", "asBuilt")
        require(actor == row[key] and any(r["moved"] and r["kind"] == kind for r in items))
    else:
        require(role in ("R02", "R09"))
    return root, items


def amend(items, kind):
    return [dict(id=q["id"], source=q["source"], sourceSha256=q["sourceSha256"], original=q["original"],
                 current=q["current"]) for q in items if q["kind"] == kind and q["moved"]]


def row_step(db, user, project, body):
    ref, op = body["ref"], body["action"]
    rights = {"issue":("R02","review"), "confirm":("R02","review"), "send":("R09","request"),
              "get_vendor":("R10","reply"), "get_site":("R12","record_actual"), "reply_vendor":("R10","reply"),
              "reply_site":("R12","record_actual"), "track":("R09","track"), "recheck":("R02","review"),
              "refer_A":("R03","return"), "get_A":("R11","submit"), "reply_A":("R11","submit"),
              "check_A":("R03","reconcile")}
    require(op in rights and user["role"] == rights[op][0])
    obj = _object(db, user, ref, rights[op][1], "sheet_row")
    area = json.loads(obj["area"])
    root, items = lane(db, area, json.loads(obj["body"]), user["role"], user["name"])
    require(area["project"] == project)
    target = area["object_id"]
    require(not current(db, ref, target, op))
    inspect_event = current(db, root, "sheets", "inspect")
    require(inspect_event)
    moved = [q for q in items if q["moved"]]
    change = {"vendor":amend(items,"passport"), "site":amend(items,"asBuilt")}
    require(bool(moved) == (op != "confirm"))
    previous = {"send":"issue", "get_vendor":"send","get_site":"send","reply_vendor":"get_vendor",
                "reply_site":"get_site","track":"send","recheck":"track"}
    contractor = dependent(stored(db,root),target)
    if op.endswith("_A"):
        require(contractor)
        previous.update(refer_A="track",get_A="refer_A",reply_A="get_A",check_A="reply_A")
    if contractor:
        previous["recheck"] = "check_A"
    keys = {"ref","action","parent"}
    prior = current(db, ref, target, previous[op]) if op in previous else inspect_event
    require(prior and body["parent"] == prior["id"])
    extra = dict(project=project, register=root, evidence=digest(dumps(items).encode()))
    if op in ("issue","confirm"):
        require(inspect_event["actor"] == user["name"] and not db.execute(
            "SELECT 1 FROM verification_event WHERE target=? AND step IN ('issue','confirm') "
            "AND json_extract(body,'$.register')=?", (target,root)).fetchone())
        extra.update(links=items, reason="Изменились листы в текущей редакции" if moved else "Листы совпали")
    elif op == "refer_A":
        extra.update(links=contractor, recipient=project+"-R11-A",reason="Уточнить текущий лист ссылки в выпуске подрядчика")
    elif op == "get_A":
        require(prior["recipient"]==user["name"])
        extra["requested"]=amend(contractor,"contractor")
    elif op == "reply_A":
        keys.update(("amendment","revision"))
        require(prior["actor"] == user["name"] and body["revision"] == "01" and
                dumps(body["amendment"])==dumps(prior["requested"])==dumps(amend(contractor,"contractor")))
        extra.update(amendment=body["amendment"],revision="01")
    elif op == "check_A":
        require(user["name"]==current(db,ref,target,"refer_A")["actor"] and prior["actor"]==project+"-R11-A"
                and prior["amendment"]==amend(contractor,"contractor"))
        extra.update(links=contractor,checkedReply=prior["id"])
    elif op == "send":
        extra.update(recipients=[items[0][k] for k, side in (("author","vendor"), ("inspector","site")) if change[side]])
    elif op.startswith(("get_", "reply_")):
        side = op.split("_")[1]
        require(change[side] and user["name"] in current(db,ref,target,"send")["recipients"])
        if op.startswith("get_"):
            extra["requested"] = change[side]
        else:
            keys.update(("amendment","revision"))
            require(prior["actor"] == user["name"] and body["revision"] == "01"
                    and dumps(body["amendment"]) == dumps(prior["requested"]) == dumps(change[side]))
            extra.update(amendment=body["amendment"], revision="01")
    else:
        responses = []
        for side, links in change.items():
            if links:
                reply = current(db,ref,target,"reply_"+side)
                require(reply and reply["amendment"] == links and reply["actor"] != user["name"])
                responses.append(reply["id"])
        require(user["name"] == (current(db,ref,target,"send") if op == "track" else inspect_event)["actor"])
        extra.update(responses=responses)
    require(set(body) == keys)
    state = {"get_A":"received","check_A":"verified","refer_A":"returned","issue":"returned","confirm":"verified","send":"sent","track":"checked","recheck":"verified"}
    return event(db, user, ref, target, op, parent=prior["id"],
                 status=state.get(op, "received" if op.startswith("get_") else "answered"), **extra)


def verified(db, ref, report):
    rows = grouped(report)
    result = {}
    for raw, in db.execute("SELECT body FROM verification_event WHERE step IN ('confirm','recheck') "
                           "AND json_extract(body,'$.register')=? ORDER BY target", (ref,)):
        record = json.loads(raw)
        key = record["target"]
        require(key in rows and key not in result and record["status"] == "verified" and
                record["evidence"] == digest(dumps(rows[key]).encode()))
        result[key] = record["id"]
    require(set(result) == set(rows))
    return result


def review(store, user, project, body):
    ref = body["ref"]
    op = body["action"]
    contract = op == "match_A"
    right = "reconcile" if contract else "review"
    require(user["role"] == ("R03" if contract else "R02") and set(body) == {"action","ref","parent"})
    with store.db() as db:
        _object(db,user,ref,right,"sheet_register")
        prior = current(db,ref,"sheets","inspect" if contract else "match_A")
        require(prior and prior["id"] == body["parent"] and prior["actor"] != user["name"]
                and not current(db,ref,"sheets",op))
        report = stored(db,ref)
        receipts = verified(db,ref,report)
        check, sources = examine(db,user,project,ref,report["supply"],report["registry"])
    scan(check, sources)
    require(dumps(check) == dumps(report))
    with store.db(write=True) as db:
        _object(db,user,ref,right,"sheet_register")
        _object(db,user,report["supply"],right,"supply")
        _object(db,user,report["registry"],right,"correction")
        require(not current(db,ref,"sheets",op) and stored(db,ref)==check
                and verified(db,ref,check)==receipts)
        return event(db,user,ref,"sheets",op,parent=prior["id"],project=project,
                     contractorCount=len(report["dependencies"]),
                     evidence=prior["evidence"], status="verified", receipts=receipts, count=len(report["links"]))


def all_events(db, ref):
    return [json.loads(r[0]) for r in db.execute(
        "SELECT body FROM verification_event WHERE ref=? OR json_extract(body,'$.register')=? ORDER BY rowid",
        (ref,ref))]


def package(db, ref, report):
    events = all_events(db,ref)
    decisions = verified(db,ref,report)
    records = []
    for q in report["links"]:
        old, new = q["original"], q["current"]
        records.append({"Строка":q["row"], "Тег":q["tag"], "Источник":q["source"],
                        "Редакция поставки":q["sourceRevision"], "Лист источника":q["sourcePage"],
                        "SHA256 источника":q["sourceSha256"], "Документ":new["document"],
                        "Исходная редакция":old["revision"], "Исходный лист":old["page"],
                        "Исходный SHA256":old["sha256"], "Текущая редакция":new["revision"],
                        "Текущий лист":new["page"], "Текущий файл":new["file"], "Текущий SHA256":new["sha256"],
                        "Смена листа":"Да" if q["moved"] else "Нет","Событие проверки":decisions[q["row"]]})
    csv = csv_data(records)
    csv_A = csv_data([{"Строка":q["row"], "Тег":q["tag"], "Файл":q["source"], "Строка файла":q["sourceLine"],
                       "SHA256 строки":q["rowSha256"], "Документ":q["current"]["file"],
                       "Было":q["original"]["page"], "Редакция РД":q["current"]["revision"],
                       "Текущий лист":q["current"]["page"], "SHA256 РД":q["current"]["sha256"],
                       "Событие проверки":decisions[q["row"]]} for q in report["dependencies"]])
    release = current(db,ref,"sheets","release")
    receipt = current(db,ref,"sheets","receive")
    result = dict(report, schema="edwall.audit.sheet-links/1", amendmentRevision="01", customerDecision=None,
                  changed=sum(x["moved"] for x in report["links"]), count=len(records),
                  decisions=decisions, sheetSha256=digest(csv), release=release, receipt=receipt,
                  eventsSha256=digest(dumps(events).encode()), contractorSha256=digest(csv_A),
                  contractorChanged=sum(x["moved"] for x in report["dependencies"]))
    return {"contractor.csv":base64.b64encode(csv_A).decode(),"report.json":result,"events.json":events,"sheets.csv":base64.b64encode(csv).decode()}


def finish(db,user,project,body):
    ref, op = body["ref"], body["action"]
    role, right, step = {"approve":("R05","approve","review"),"release":("R05","release","approve"),
                         "receive":("R13","check_completeness","release"),"export":("R13","export","receive")}[op]
    require(user["role"] == role and set(body)=={"ref","action","parent"})
    _object(db,user,ref,right,"sheet_register")
    report = stored(db,ref)
    prior = current(db,ref,"sheets",step)
    require(prior and prior["id"] == body["parent"] and prior["project"] == report["project"] == project
            and prior["evidence"] == digest(dumps(report).encode()) and not current(db,ref,"sheets",op))
    require((user["name"] == prior["actor"]) == (op in ("release","export")))
    if op == "export":
        return package(db,ref,report)
    return event(db,user,ref,"sheets",op,parent=prior["id"],evidence=prior["evidence"],project=project,
                 status={"approve":"approved","release":"issued","receive":"received"}[op])


def timeline(db,user,ref,kind):
    if kind == "sheet_register":
        require(user["role"] in ("R02","R05","R13"))
        if user["role"] == "R13":
            require(current(db,ref,"sheets","receive"))
        return all_events(db,ref)
    obj = _object(db,user,ref,"history","sheet_row")
    root, items = lane(db,json.loads(obj["area"]),json.loads(obj["body"]),user["role"],user["name"],archive=True)
    history = [json.loads(x[0]) for x in db.execute(
        "SELECT body FROM verification_event WHERE ref=? ORDER BY rowid",(ref,))]
    if user["role"] == "R11":
        history = [e for e in history if e["action"].endswith("_A")]
        require(history and history[0]["recipient"] == user["name"])
    if user["role"] in ("R10","R12"):
        history = [e for e in history if not e["action"].endswith("_A")]
        require(any(e["action"]=="send" and user["name"] in e["recipients"] for e in history))
        side, kind = ("vendor","passport") if user["role"]=="R10" else ("site","asBuilt")
        history = [e for e in history if not e["action"].startswith(("reply_","get_")) or e["action"].endswith(side)]
        for record in history:
            if "links" in record:
                record["links"] = [x for x in items if x["kind"]==kind]
    for step in ("approve","release","receive"):
        e = current(db,root,"sheets",step)
        if e:
            history.append({k:e[k] for k in ("id","actor","role","parent","at","action","status")})
    return history


def perform(store,user,project,body):
    require(isinstance(body,dict) and all(isinstance(body.get(k),str) for k in ("ref","action")))
    op = body["action"]
    if op == "inspect":
        return inspect(store,user,project,body)
    if op in ("review","match_A"):
        return review(store,user,project,body)
    with store.db(write=op!="export") as db:
        if op in ("approve","release","receive","export"):
            return finish(db,user,project,body)
        return row_step(db,user,project,body)

