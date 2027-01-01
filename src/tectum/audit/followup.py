"""Immutable correction runs. Only Audit builds the new DS and history from a fresh source."""
from collections import Counter
from datetime import datetime, timezone
from secrets import token_hex
import csv
import io
import json
import threading
import re
from .assignments import dumps, require, visible
from . import pdf_inbox, release_basis
from .assignments import same_employee
from .register_inspection import (table, unique, inspect_records, digest, original_files, model_records,
                                  ROOT, FIELDS, norm)

DS = "11_Roles/DS/"
TIME = "2026-11-30"
ASOF = "2026-12-31"
TABLES = ("Tags", "Equipment", "TagProps", "EqProps", "DocTag", "TagTag", "DocDoc")


def utc():
    return datetime.now(timezone.utc).isoformat()


def csv_data(rows):
    require(rows)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS reinspection (
          ref TEXT PRIMARY KEY, previous TEXT NOT NULL, at TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS verification_item (
          ref TEXT NOT NULL, batch TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(ref,batch));
        CREATE TABLE IF NOT EXISTS verification_event (
          id TEXT PRIMARY KEY, ref TEXT NOT NULL, target TEXT NOT NULL, step TEXT NOT NULL,
          body TEXT NOT NULL, UNIQUE(ref,target,step));
        CREATE TABLE IF NOT EXISTS verification_file (
          ref TEXT NOT NULL, path TEXT NOT NULL, sha TEXT NOT NULL, data BLOB NOT NULL,
          PRIMARY KEY(ref,path));
    """)


def store_file(db, ref, path, raw):
    h = digest(raw)
    db.execute("INSERT INTO verification_file VALUES(?,?,?,?)", (ref, path, h, raw))
    return h


def _object(db, user, ref, action, kind):
    require(isinstance(ref, str))
    found = next(visible(db, user, action, ref), None)
    require(found and json.loads(found[0]["area"])["object_type"] == kind)
    return found[0]


def build_tables(project, inputs, cad, model, pages, proof, rev, side):
    package = f"{project}-DS-202612-{rev}-{side}"
    data = {name: [row for row in table(inputs[DS + TIME + "/" + name + ".csv"]) if row["Подрядчик"] == side]
            for name in TABLES}
    docs = unique(table(cad[ROOT + "Documents.csv"]), "Номер")
    tags = unique(table(cad[ROOT + "Tags.csv"]), "ID")
    eq = unique(table(cad[ROOT + "Equipment.csv"]), "ID")
    links = unique(table(cad[ROOT + "Links.csv"]), "ID связи")
    by_file = {v["Файл"]: k for k,v in docs.items()}
    by_uid = {x["meta"]["RecordId"]: x for x in model.values()}
    decisions = [r for r in table(inputs[DS+"Decisions.csv"]) if r["Подрядчик"] == side]
    def page_of(uid,number):
        file = docs[number]["Файл"]
        return next(str(proof[uid][kind][1]) for kind in ("Tags","Equipment","AsBuilt")
                    if proof[uid].get(kind,[None])[0]==file)
    evidence = []
    for name, items in data.items():
        for row in items:
            row["Пакет"] = package
            uid = row.get("ID")
            if name in ("Tags", "Equipment"):
                source = tags[uid] if name == "Tags" else eq[uid]
                for key in row.keys() & source.keys():
                    row[key] = source[key]
                if name == "Tags":
                    row["GlobalId"] = by_uid[uid]["guid"]
                path, sheet = proof[uid][name]
                number = by_file[path]
                row["Основание"] = f"{number}@{docs[number]['Редакция']} / {sheet}"
            elif name in ("TagProps","EqProps"):
                profile = "Tags" if name == "TagProps" else "Equipment"
                source = tags[uid] if name == "TagProps" else eq[uid]
                before = row["Значение"]
                row["Значение"] = source[row["Поле"]]
                if "-2105-" not in row["Номер"]:
                    path, sheet = proof[uid][profile]
                    row["Номер"],row["Лист"] = by_file[path],str(sheet)
                row["Редакция"] = docs[row["Номер"]]["Редакция"]
                for td in decisions:
                    check = name == ("EqProps" if "изделия" in td["Поле"] else "TagProps")
                    if check and td["Тег"] == tags[uid]["Тег"] and td["Поле"].split()[0] == row["Поле"]:
                        row["Решение"] = td["ID"]
                        evidence.append(dict(decision=td, before=before, after=dict(row), order=eq[uid]["A7"],
                                             documentSha256=digest(cad[docs[row["Номер"]]["Файл"]]),
                                             model=by_uid[uid]["guid"]))
            elif name == "DocTag":
                if row["Вид связи"] != "Лист данных":
                    row["Лист"] = page_of(uid,row["Номер"])
                    row["Редакция"] = docs[row["Номер"]]["Редакция"]
            elif name == "DocDoc":
                if row["Вид связи"] != "Заменяет":
                    row["Основание"] = "Листы " + " и ".join(page_of(uid,row["Документ "+part]) for part in ("1","2"))
                    for part in ("1","2"):
                        row["Редакция "+part] = docs[row["Документ "+part]]["Редакция"]
            elif name == "TagTag":
                row["Лист"] = page_of(row["ID отправителя"],row["Номер"])
                original = links[row["ID связи"]]
                require(all(row[k] == original[k] for k in ("Откуда","Куда","Вид связи")))
                row["Редакция"] = docs[row["Номер"]]["Редакция"]
    for name, key, idx in (("DocTag","Редакция","DT"),("DocDoc","Редакция 1","DD")):
        originals = [x for x in data[name] if "-2105-" in x.get("Номер",x.get("Документ 1",""))]
        for uid in {x["ID"] for x in originals}:
            latest = max((x for x in originals if x["ID"]==uid), key=lambda x:x[key])
            new = dict(latest)
            new[key] = docs[new.get("Номер", new.get("Документ 1"))]["Редакция"]
            if name == "DocDoc":
                new["Редакция 2"] = latest[key]
            new["ID связи"] = uid+"-"+idx+str(1+sum(x["ID"]==uid for x in data[name]))
            data[name].append(new)
    # Validate the resulting bytes, including both directions of document lineage.
    raw = {k:csv_data(rows) for k,rows in data.items()}
    parsed = {k:table(v) for k,v in raw.items()}
    scope = unique(parsed["Tags"],"ID")
    require(len(scope)==20 and scope.keys()==unique(parsed["Equipment"],"ID").keys())
    labels = {r["Тег"] for r in scope.values()}
    require(len(labels)==20)
    for uid,row in scope.items():
        require(row["Тег"] == eq[uid]["Тег"] == by_uid[uid]["tag"] and
                eq[uid]["Изделие"] == by_uid[uid]["meta"]["Equipment"])
    for name in ("TagProps","EqProps"):
        require(Counter((x["ID"],x["Поле"]) for x in parsed[name]) == Counter((uid,k) for uid in scope for k in FIELDS))
        for x in parsed[name]:
            uid = x["ID"]
            expected = (tags if name=="TagProps" else eq)[uid][x["Поле"]]
            require(expected and x["Значение"]==expected and x["ID поля"] and x["Свойство и единица"])
            page = norm(pages[docs[x["Номер"]]["Файл"]][int(x["Лист"])-1])
            start = page.find(tags[uid]["Тег"])
            require(start >= 0 and norm(expected) in page[start:start+450])
    refs = set()
    for name in ("DocTag","DocDoc","TagTag"):
        unique(parsed[name], "ID связи")
    for row in parsed["DocTag"]:
        tag = scope[row["ID"]]["Тег"]
        no, v, page = row["Номер"],row["Редакция"],row["Лист"]
        require(row["Тег"]==tag)
        if v==docs[no]["Редакция"]:
            require(tag in pages[docs[no]["Файл"]][int(page)-1])
        else:
            require("-2105-" in no and v in ("00","01"))
        refs.add((no,v,tag,page))
    for row in parsed["DocDoc"]:
        tag = scope[row["ID"]]["Тег"]
        nums = re.findall(r"\d+",row["Основание"])
        require(len(nums)==2 and tag==row["Общий объект"])
        for suffix, num in zip(("1","2"), nums):
            require((row["Документ "+suffix],row["Редакция "+suffix],tag,num) in refs)
    for row in parsed["TagTag"]:
        require(row["Откуда"] in labels and row["Куда"] in labels and scope[row["ID отправителя"]]["Тег"]==row["Откуда"])
        text = pages[docs[row["Номер"]]["Файл"]][int(row["Лист"])-1]
        require(row["Откуда"] in text and row["Куда"] in text)
    require(len(evidence)==len(decisions))
    for td in evidence:
        require(td["decision"]["Раздел"]=="ME" and td["decision"]["Владелец"]=="R06" and
                td["after"]["Значение"]==td["decision"]["Вариант 2"])
    return raw,dict(package=package,counts={k:len(v) for k,v in parsed.items()}, technical=evidence,
                    hashes={k+".csv": digest(v) for k,v in raw.items()})


def history(inputs, cad, proof, supplied):
    updated = {}
    reg = unique(table(cad[ROOT+"Tags.csv"]), "ID")
    equipment = unique(table(cad[ROOT+"Equipment.csv"]), "ID")
    serials = Counter(r["A3"] for r in equipment.values())
    linked = {r[k] for r in table(cad[ROOT+"Links.csv"]) for k in ("Откуда","Куда")}
    checks = {}
    for name in ("Snapshots","IssueState"):
        path = "11_Roles/History/"+name+".csv"
        new = []
        for row in table(inputs[path]):
            if row["Срез"]!=TIME:
                continue
            row["Срез"] = ASOF
            uid = row["ID"]
            if name=="Snapshots":
                for k in FIELDS:
                    row[k] = reg[uid][k]
                doc,n = proof[uid]["Tags"]
                row.update({"Файл":doc.split("/")[-1],"Лист":str(n),"Есть источник":"1","Заполнено":"8",
                            "Валидно":"8","Проверено":"8","Статус":"Проверены"})
            elif row["Статус"] == "Открыто":
                tag, product = reg[uid], equipment[uid]
                require(tag["Тег"]==product["Тег"] and tag["Код"] and tag["Класс"] and
                        all(tag[k] and product[k] for k in FIELDS) and "Tags" in proof[uid])
                reason, key = row["Нарушение"],row["Вопрос"]
                require(reason in {"Дубликат","Пропуск","Неверный код","Единица","Нет связи"})
                if reason=="Нет связи":
                    require(tag["Тег"] in linked)
                identity = [uid,product["Изделие"],product["A3"],product["A7"]]
                if reason=="Дубликат":
                    require(serials[product["A3"]]==1 and "Equipment" in proof[uid])
                if key in supplied:
                    require(supplied[key]["proof"]["uniqueKey"]==identity)
                checks[key] = dict(identity=identity, basis=proof[uid], reason=reason,
                                   receipt=supplied.get(key,{}).get("release"))
                row["Статус"] = "Закрыто"
                row["Просрочено"] = "0"
            new.append(row)
        updated[path] = csv_data(new)
    updated["11_Roles/History/evidence.json"] = dumps(checks).encode()
    return updated

def hand_back(db, user, project, body, meta):
    """Address an observed loss to the same author, with the original finding ID and sheet."""
    target, ref, op = body["target"], body["ref"], body["action"]
    item = next((x for x in meta["problems"] if x["id"] == target), None)
    require(item and meta["project"] == project)
    issue = op == "return"
    actor = item["issuer" if issue else "recipient"]
    require(user["name"]==actor and actor.startswith(project+"-"+user["role"]))
    _object(db,user,item["assignment"],"issue" if issue else "card","findings")
    previous = current(db,ref,target,"return")
    if issue:
        require(not previous and item["parent"]==body["parent"])
    else:
        require(op=="receive" and previous and previous["actor"]!=actor and previous["id"]==body["parent"])
    require(not current(db,ref,target,op))
    return event(db,user,ref,target,op,parent=body["parent"],project=project,
                 status="returned" if issue else "received",finding=item,revision=meta["revision"])


def check_drawing_returns(original, returns, files, pages, tags, replace):
    failures = []
    for packet in original["batches"]:
        first = returns[packet["batch"]]
        for issue in packet["items"]:
            source = issue["source"]
            if not source.startswith("04_") or not source.endswith(".pdf"):
                continue
            path = replace[source]
            uid = issue["object"]
            tag = tags[uid]["Тег"]
            # A re-paginated register can move a line. Drawing callouts are tied to the issued sheet.
            if not re.search(r"-7\d{3}(?:_R\d{2})?\.pdf$",path,re.I):
                continue
            page = int(issue["location"])
            token = re.compile(r"(?<![\w-])"+re.escape(tag)+r"(?![\w-])")
            found = [k for k,sheet in enumerate(pages[path],1) if token.search(sheet)]
            if page not in found:
                failures.append(dict(id=issue["id"], object=uid, field=issue["field"], expected=tag, source=path,
                    location=str(page), pagesFound=found, checkedPages=len(pages[path]), sha256=digest(files[path]),
                    rule="Нет выноски на предъявленном листе", before=issue["sha256"], batch=packet["batch"],
                    issuer=first["actor"], recipient=first["recipient"], assignment=first["ref"], parent=first["id"]))
    return failures


def prepare(store, user, project, body):
    require(set(body)=={"ref","previous","action"} and user["role"]=="R03")
    ref, old = body["ref"],body["previous"]
    with store.db() as db:
        obj = _object(db, user, ref, "reconcile", "correction")
        earlier = _object(db, user, old, "reconcile", "inspection")
        original = db.execute("SELECT report FROM inspection WHERE ref=?", (old,)).fetchone()
        require(original)
        original = json.loads(original[0])
        returns = {r[0]:json.loads(r[1]) for r in db.execute(
            "SELECT batch,body FROM finding_round WHERE sequence=1")}
        require(all(packet["batch"] in returns for packet in original["batches"]))
        saved = db.execute("SELECT data FROM reinspection WHERE ref=? AND previous=?", (ref,old)).fetchone()
        if saved:
            return json.loads(saved[0])
        prior_returns = {}
        for entry in db.execute("SELECT ref,data FROM reinspection WHERE previous=? ORDER BY rowid",(old,)):
            blocked = json.loads(entry[1])
            if blocked["blocked"]:
                for problem in blocked["problems"]:
                    receipt = current(db,entry[0],problem["id"],"receive")
                    require(receipt)
                    prior_returns[problem["id"]] = receipt
        inputs = original_files(db, earlier["delivery"])
        files = original_files(db, obj["delivery"])
        supplied = {}
        for supply, raw in db.execute("SELECT ref,report FROM supply_review WHERE previous=? ORDER BY rowid",(old,)):
            release = current(db,supply,"supply","release")
            if release:
                require(release["project"]==project and release["evidence"]==digest(raw.encode()))
                for issue in json.loads(raw)["criticalIssues"]:
                    supplied[issue["id"]] = dict(issue,release=release["id"])
    require(all(v == digest(inputs[k]) for k,v in original["hashes"].items()))
    design = json.loads(inputs["CAD/design.json"].decode("utf-8-sig"))
    docs = table(files[ROOT+"Documents.csv"])
    versions = {row["Редакция"] for row in docs}
    require(versions and all(re.fullmatch(r"\d{2}",v) and int(v)>2 for v in versions))
    rev = max(versions)
    model_path = "07_3D/"+project+".ifc"
    partial = model_path not in files
    if partial:
        files[model_path] = inputs[model_path]
    names = [row["Файл"] for row in docs]
    require(set(files)==set(names)|{model_path}|{ROOT+n+".csv" for n in ("Tags","Equipment","Links","Documents")})
    require(len(set(names))==len(docs) and all(n in files for n in names))
    latest = unique(docs,"Номер")
    old_docs = table(inputs[ROOT+"Documents.csv"])
    require(set(latest)=={r["Номер"] for r in old_docs})
    replace = {r["Файл"]:latest[r["Номер"]]["Файл"] for r in old_docs}
    require(all(digest(inputs[f]) != digest(files[n]) for f,n in replace.items()))
    data = pdf_inbox.analyze(pdf_inbox.browser(), b"", b"", {}, threading.Event(),
                             documents=[files[n] for n in names])
    require(all(int(row["Листов"]) == len(pages) for row,pages in zip(docs,data)))
    pages = dict(zip(names,data))
    failures = check_drawing_returns(original,returns,files,pages,unique(table(files[ROOT+"Tags.csv"]),"ID"),replace)
    if failures:
        result = dict(ref=ref,project=project,revision=rev,previous=old,at=utc(),actor=user["name"],
                      blocked=True,problems=failures,unresolved=[],missing=[])
        with store.db(write=True) as db:
            _object(db,user,ref,"reconcile","correction")
            db.execute("INSERT INTO reinspection VALUES(?,?,?,?)",(ref,old,result["at"],dumps(result)))
        return result
    for receipt in prior_returns.values():
        defect = receipt["finding"]
        new_path = replace.get(defect["source"],defect["source"])
        require(int(latest[next(k for k,v in latest.items() if v["Файл"]==new_path)]["Редакция"])>int(receipt["revision"])
                and digest(files[new_path])!=defect["sha256"])
    report = inspect_records(project, files, design, pages, primary=False)
    problems = [r for packet in report["batches"] for r in packet["items"]]
    model = model_records(files["07_3D/"+project+".ifc"],project)
    require(len(model)==original["modelCount"])
    cad_links = unique(table(files[ROOT+"Links.csv"]),"ID связи")
    labels = unique(table(files[ROOT+"Tags.csv"]),"Тег")
    eq = unique(table(files[ROOT+"Equipment.csv"]),"Изделие")
    require(all(x["Откуда"] in labels and x["Куда"] in (eq if x["Вид связи"]=="Установлено" else labels)
                and x["Куда"]!=x["Откуда"] for x in cad_links.values()))
    require(set(labels)=={obj["tag"] for obj in design["objects"]})
    held_objects = {x["object"] for x in problems if x["source"]==model_path and partial}
    require(all((partial and uid in held_objects) or
                (item["tag"] in labels and uid==labels[item["tag"]]["ID"]) for uid,item in model.items()))
    pending = list(report["unresolved"])
    proof = report["sources"]
    missing = [uid for uid,source in original["sources"].items()
               if (source.keys() & {"Tags","Equipment","AsBuilt"}) - proof.get(uid,{}).keys()]
    held = [x for x in problems if x["source"]==model_path and partial]
    problems = [x for x in problems if x not in held]
    if problems or pending or missing:
        return dict(blocked=True,problems=problems,unresolved=pending,missing=missing)
    artifacts = {}
    packages = {}
    for side in ("A","B"):
        raw, ds = build_tables(project,inputs,files,model,pages,proof,rev,side)
        packages[side] = ds
        for name, content in raw.items():
            artifacts["DS/"+side+"/"+name+".csv"] = content
    # No publishable history can be sealed until the supply review is independently released.
    if not partial:
        require(supplied)
    snapshot = history(inputs,files,proof,supplied)
    for path,raw in snapshot.items():
        artifacts[path.removeprefix("11_Roles/")] = raw
    hashes = {path:digest(raw) for path,raw in {**files,**artifacts}.items()}
    lookup = {}
    for key in ("Tags","Equipment","Links"):
        lookup[ROOT+key+".csv"] = unique(table(files[ROOT+key+".csv"]),"ID связи" if key=="Links" else "ID")
    linkage = {r["Откуда"] for r in cad_links.values()} | {r["Куда"] for r in cad_links.values()}
    bindings = {}
    for packet in original["batches"]:
        batch = packet["batch"]
        first = returns[batch]
        require(first["recipient"]==project+"-"+packet["recipient"] and first["status"]=="returned")
        if partial and any(x["source"]==model_path or x["source"].startswith("11_Roles/") for x in packet["items"]):
            continue
        items = []
        for issue in packet["items"]:
            source, uid = issue["source"],issue["object"]
            n = replace.get(source,source)
            location = issue["location"]
            expected = value = issue["expected"]
            resolved = prior_returns.get(issue["id"])
            if source in lookup:
                row = lookup[source][uid]
                value = " | ".join(row[k] for k in issue["field"].split(","))
                location = uid+" / "+issue["field"]
            elif source.startswith("11_Roles/History/"):
                n = source.removeprefix("11_Roles/")
                row = next(x for x in table(artifacts[n]) if x["ID"]==uid and
                           (not x.get("Вопрос") or x["Вопрос"]==issue["id"]))
                value = " | ".join(row[k] for k in issue["field"].split(","))
                record = lookup[ROOT+"Tags.csv"][uid]
                require((record["Тег"] in linkage or issue["rule"]!="Нет связи") and all(record[k] for k in FIELDS) and
                        record["Код"] and record["Класс"] and proof.get(uid))
                if "Лист" in issue["field"].split(",") or "Файл" in issue["field"].split(","):
                    doc,number = proof[uid]["Tags"]
                    require(record["Тег"] in pages[doc][number-1])
                    wanted = dict(zip(issue["field"].split(","),expected.split(" | ")))
                    wanted.update({"Файл":doc.split("/")[-1],"Лист":str(number)})
                    expected = " | ".join(wanted[k] for k in issue["field"].split(","))
                location = uid+" / "+ASOF
            elif source.startswith(DS):
                side = packet["recipient"].split("-")[-1]
                n = "DS/"+side+"/"+source.split("/")[-1]
                row = next(x for x in table(artifacts[n]) if x["ID"]==uid and x["Поле"]==issue["field"])
                value = row["Значение"]
                location = uid+" / "+row["Поле"]
            elif source.endswith(".ifc"):
                value = model[uid]["tag"] if issue["field"]=="Тег" else model[uid]["attributes"][issue["field"]]
                location = model[uid]["guid"]
            elif source.endswith(".pdf"):
                category = ("Tags" if source.startswith("04_") else "Equipment" if source.startswith("05_") else "AsBuilt")
                if proof.get(uid,{}).get(category,[None])[0]==n:
                    location = str(proof[uid][category][1])
                page = pages[n][int(location)-1]
                tag = lookup[ROOT+"Tags.csv"][uid]["Тег"]
                if isinstance(page,dict):
                    scan = proof[uid]["scan"]
                    require(scan["page"]==int(location))
                    value = scan["serial"]["text"]
                else:
                    require(tag in page)
                    if issue["field"]=="Z, м":
                        row = next(line for line in re.split(r"(?<! )  (?! )",page) if line.startswith(tag+"   "))
                        require(abs(float(row.split("   ")[5])-float(value))<=.0051)
                    else:
                        require(norm(value) in norm(page))
            else:
                raise PermissionError("Unknown source")
            require(value==expected and issue["sha256"]!=hashes[n])
            items.append(dict(id=issue["id"],object=uid,field=issue["field"],value=value,
                              location=location,source=n,sha256=hashes[n],before=issue["sha256"],
                              previousExpected=issue["expected"],receipt=resolved["id"] if resolved else None))
        bindings[batch] = dict(project=project,batch=batch,parent=first["id"],recipient=first["recipient"],
                               issuer=first["actor"],ref=first["ref"],items=items)
    meta = dict(ref=ref,project=project,training=True,revision=rev,hashes=hashes,packages=packages,
                batches=len(bindings),items=sum(len(v["items"]) for v in bindings.values()),
                previous=old,at=utc(),actor=user["name"],blocked=False,partial=partial,held=held,targets=sorted(bindings))
    with store.db(write=True) as db:
        _object(db, user, ref, "reconcile", "correction")
        db.execute("INSERT INTO reinspection VALUES(?,?,?,?)",(ref,old,meta["at"],dumps(meta)))
        for k,v in bindings.items():
            db.execute("INSERT INTO verification_item VALUES(?,?,?)",(ref,k,dumps(v)))
        for k,v in artifacts.items():
            store_file(db,ref,k,v)
        store_file(db,ref,"proof.json",dumps(proof).encode())
    return meta


def event(db, user, ref, target, action, *, parent, **values):
    result = dict(id=token_hex(16),ref=ref,target=target,actor=user["name"],role=user["role"],at=utc(),
                  action=action,parent=parent,**values)
    db.execute("INSERT INTO verification_event VALUES(?,?,?,?,?)",
               (result["id"],ref,target,action,dumps(result)))
    return result


def current(db, ref, target, step):
    row = db.execute("SELECT body FROM verification_event WHERE ref=? AND target=? AND step=?",
                     (ref,target,step)).fetchone()
    return json.loads(row[0]) if row else None


def timeline(db, user, ref, kind):
    """Called only after an active history grant has been verified."""
    if kind in ("sheet_register","sheet_row"):
        from .sheet_review import timeline as sheets
        return sheets(db,user,ref,kind)
    if kind in ("control_sheet","supply","ds_enquiry"):
        if kind == "control_sheet":
            require(user["role"] in ("R01","R02","R05"))
        return [json.loads(row[0]) for row in db.execute(
            "SELECT body FROM verification_event WHERE ref=? ORDER BY rowid",(ref,))]
    if kind == "findings":
        rows = [json.loads(row[0]) for row in db.execute("SELECT body FROM finding_round WHERE ref=?",(ref,))]
        if not rows:
            return []
        first = rows[0]
        require(user["name"] in (first["actor"],first["recipient"]))
        for row in db.execute("""SELECT body FROM verification_event WHERE target=?
                OR (step IN ('return','receive') AND json_extract(body,'$.finding.assignment')=?) ORDER BY rowid""",
                (first["batch"],ref)):
            rows.append(json.loads(row[0]))
        return rows
    if kind == "correction":
        allow = {"R03":{"A","B","Registry"},"R02":{"A","B","Registry"},"R05":{"A","B","Registry"},
                 "R06":{"A","B"},"R13":{"A","B","Registry"}}
        targets = allow.get(user["role"],set())
        if user["role"]=="R11":
            targets = {user["name"].split("-")[-1]} & {"A","B"}
        return [json.loads(row[1]) for row in db.execute(
            "SELECT target,body FROM verification_event WHERE ref=? AND target IN ('A','B','Registry') ORDER BY rowid",
            (ref,)) if row[0] in targets]
    return []


def all_reviewed(db, ref, expected):
    return db.execute("SELECT COUNT(*) FROM verification_event WHERE ref=? AND step='recheck'",
                      (ref,)).fetchone()[0]==expected


def act(db, user, project, body):
    keys={"ref","action","target","parent"}
    if body.get("action")=="technical":
        keys.add("choice")
    require(set(body)==keys and all(isinstance(v,str) for v in body.values()))
    ref, action, target = (body[x] for x in ("ref","action","target"))
    result = db.execute("SELECT data FROM reinspection WHERE ref=?",(ref,)).fetchone()
    require(result)
    meta = json.loads(result[0])
    require(meta["project"]==project)
    if meta["blocked"]:
        require(action in ("return","receive"))
        return hand_back(db,user,project,body,meta)
    actor = user["name"]
    require(action in {"answer","recheck","submit","technical","reconcile","review","approve","release"})
    require(not current(db,ref,target,action))
    if action in ("answer","recheck"):
        saved = db.execute("SELECT body FROM verification_item WHERE ref=? AND batch=?",(ref,target)).fetchone()
        require(saved)
        item = json.loads(saved[0])
        require(actor.startswith(project+"-"+user["role"]) and
                actor.split("-")[1:2]==[user["role"]])
        _object(db,user,item["ref"],"card","findings")
        first = db.execute("SELECT body FROM finding_round WHERE event=?",(item["parent"],)).fetchone()
        require(first and json.loads(first[0])["status"]=="returned")
        if action=="answer":
            require(actor==item["recipient"] and actor!=item["issuer"] and body["parent"]==item["parent"])
            state="answered"
        else:
            previous=current(db,ref,target,"answer")
            require(actor==item["issuer"] and actor!=item["recipient"] and previous and
                    previous["id"]==body["parent"] and previous["evidence"]==digest(saved[0].encode()))
            require(all(x["sha256"]==meta["hashes"][x["source"]] and x["sha256"]!=x["before"] for x in item["items"]))
            state="verified"
        return event(db,user,ref,target,action,parent=body["parent"],status=state,project=project,
                     evidence=digest(saved[0].encode()),count=len(item["items"]),items=item["items"])
    require(not meta["partial"] and not meta["held"] and target in ("A","B","Registry"))
    resolution=[]
    if target=="Registry":
        require(action not in ("submit","technical"))
    if action=="submit":
        require(user["role"]=="R11" and actor==project+"-R11-"+target and body["parent"]==ref)
        _object(db,user,ref,"submit","correction")
        require(all_reviewed(db,ref,meta["batches"]))
    elif action=="technical":
        prev=current(db,ref,target,"submit")
        require(prev and prev["id"]==body["parent"] and user["role"]=="R06" and actor!=prev["actor"])
        _object(db,user,ref,"technical_decision","correction")
        require(all(row["decision"]["Раздел"]=="ME" for row in meta["packages"][target]["technical"]))
        require(actor==project+"-R06" and not same_employee(db,actor,prev["actor"])
                and not same_employee(db,actor,meta["actor"]))
        resolution=release_basis.confirm(release_basis.resolutions(db,meta,target),body["choice"])
    else:
        roles={"reconcile":"R03","review":"R02","approve":"R05","release":"R05"}
        require(user["role"]==roles[action])
        _object(db,user,ref,action,"correction")
        release_basis.verified(db,meta,target)
        if action in ("approve","release"):
            require(not same_employee(db,actor,meta["actor"]) and not same_employee(db,actor,project+"-R06"))
        require(all_reviewed(db,ref,meta["batches"]))
        previous={"reconcile":"technical","review":"reconcile","approve":"review","release":"approve"}[action]
        prev=current(db,ref,target,previous)
        if target=="Registry" and action=="reconcile":
            require(body["parent"]==ref)
        else:
            require(prev and prev["id"]==body["parent"] and
                    ((action=="release" and actor==prev["actor"]) or (action!="release" and actor!=prev["actor"])))
    values = meta["packages"].get(target)
    hashes = values["hashes"] if values else {n:h for n,h in meta["hashes"].items() if n.startswith(ROOT)}
    status={"submit":"submitted","technical":"substantiated","reconcile":"prepared","review":"verified",
            "approve":"approved","release":"issued"}[action]
    return event(db,user,ref,target,action,parent=body["parent"],status=status,project=project,decision=status,
                 package=values["package"] if values else project+"-Registry-"+meta["revision"],hashes=hashes,
                  technical=values["technical"] if action=="technical" else [],resolutions=resolution)


def export(db, user, project, body):
    import zipfile
    require(set(body)=={"action","ref","target"} and user["role"] in ("R03","R05","R13"))
    ref,target = body["ref"],body["target"]
    require(target in ("A","B","Registry"))
    obj=_object(db,user,ref,"export","correction")
    issued=current(db,ref,target,"release")
    require(issued and issued["project"]==project)
    value=db.execute("SELECT data FROM reinspection WHERE ref=?",(ref,)).fetchone()
    meta=json.loads(value[0])
    release_basis.verified(db,meta,target)
    events=[json.loads(r[0]) for r in db.execute(
        "SELECT body FROM verification_event WHERE ref=? AND target=? ORDER BY rowid",(ref,target))]
    hashes=issued["hashes"]
    inventory={}
    if target=="Registry":
        for n,raw in original_files(db,obj["delivery"]).items():
            if n in hashes:
                require(digest(raw)==hashes[n])
                inventory[n.removeprefix(ROOT)]=raw
        for path,raw in db.execute("SELECT path,data FROM verification_file WHERE ref=? AND (path LIKE 'History/%' OR path='proof.json')",(ref,)):
            inventory[path]=raw
        events_all=[json.loads(r[0]) for r in db.execute(
            "SELECT body FROM verification_event WHERE ref=? AND step IN ('answer','recheck') ORDER BY rowid",(ref,))]
        inventory["review.json"]=dumps(events_all).encode()
        inventory["manifest.json"]=dumps(dict(schema="edwall.audit.accepted-registry/1",projectCode=project,
                inputs=meta["hashes"],training=True,complete=True,excluded=[],counts={
                    n:len(table(data)) for n,data in inventory.items() if n.endswith(".csv")},files=hashes)).encode()
    else:
        for name,h in hashes.items():
            raw=db.execute("SELECT data FROM verification_file WHERE ref=? AND path=?",
                           (ref,"DS/"+target+"/"+name)).fetchone()[0]
            require(digest(raw)==h)
            inventory[name]=raw
    inventory["R05.json"]=dumps(issued).encode()
    inventory["decisions.json"]=dumps(dict(project=project,training=True,package=issued["package"],
        revision=meta["revision"],asOf=ASOF,inputs=hashes,checks=meta["packages"].get(target,{}),
        history=events,issues=[],accepted=True,actor=issued["actor"],at=issued["at"],customerDecision=None)).encode()
    inventory["SHA256SUMS.txt"]="".join(f"{digest(data)}  {name}\n" for name,data in sorted(inventory.items())).encode()
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in inventory.items():
            z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()
