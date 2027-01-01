"""Per-revision document review with an independent normalizer and an immutable source."""
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from .tabular import load_table
from . import pdf_inbox
from .assignments import require, dumps, same_employee
from .followup import _object, current, event, store_file
from .register_inspection import digest, original_files


def independent(db, author, actor):
    require(not same_employee(db, author, actor))


def closure(previous,review,actor):
    require(previous and review and previous["status"]=="returned" and review["status"]=="verified"
            and previous["number"]==review["number"] and previous["author"]==review["author"]
            and int(previous["revision"])+1==int(review["revision"])
            and actor==review["actor"] and actor!=review["author"])
    old={item["line"]:sorted(item["errors"]) for item in previous["lines"]}
    require(len(old)==len(previous["lines"])==len(review["lines"]) and any(old.values())
            and not any(item["errors"] for item in review["lines"])
            and old=={item["line"]:sorted(item["resolved"]) for item in review["lines"]})
    return sum(map(len,old.values()))


def guided(store,user,body):
    """Resolve a visible revision's predecessor and exact last action, without guessing event IDs."""
    ref,op=body["ref"],body["action"]
    with store.db() as db:
        obj=_object(db,user,ref,"history","control_sheet")
        area=json.loads(obj["area"])
        step={"submit":None,"receive":"review","review":"submit","close":"review","accept_review":"review",
              "approve":"accept_review","release":"approve","receive_release":"release"}
        require(op in step)
        old=prior=None
        if step[op]:
            prior=current(db,ref,"control",step[op])
            require(prior)
            if op=="accept_review" and prior["old"]:
                prior=current(db,ref,"control","close")
                require(prior)
            old=prior["old"]
        elif area["revision"]!="00":
            from .assignments import visible
            target=dict(area,revision=f"{int(area['revision'])-1:02}")
            refs={row["ref"] for row,_ in visible(db,user,"history") if json.loads(row["area"])==target}
            require(len(refs)==1)
            old=refs.pop()
            prior=current(db,old,"control","receive")
            require(prior)
        return dict(ref=ref, action=op, reason=body["reason"],previous=old,parent=prior["id"] if prior else None)


def inspected(proof,sha,count):
    require(isinstance(proof,dict) and set(proof)=={"sha256","pages"} and proof["sha256"]==sha
            and count>0 and isinstance(proof["pages"],list)
            and all(type(p) is int for p in proof["pages"]) and proof["pages"]==list(range(1,count+1)))
    return proof["pages"]


def perform(store,user,project,body):
    body=dict(body)
    proof=body.pop("inspected",None)
    lang=body.pop("language","ru")
    require(lang in ("ru","en"))
    if set(body)=={"action","ref","reason","guided"} and body["guided"] is True:
        body=guided(store,user,body)
    if body.get("action") == "report":
        require(set(body) == {"action","ref"} and user["role"] in {"R01","R02","R05"})
        with store.db() as db:
            row = _object(db,user,body["ref"],"history","control_sheet")
            check = current(db,body["ref"],"control","review")
            require(check and (user["role"]!="R01" or row["author"]==user["name"]))
            raw = db.execute("SELECT data FROM verification_file WHERE ref=? AND path='control/review'",
                             (body["ref"],)).fetchone()
            require(raw and digest(raw[0])==check["reportSha"])
            return dict(event=check, artifacts=json.loads(raw[0]))
    require(set(body)=={"ref","action","previous","parent","reason"})
    ref,op,old,parent=(body[key] for key in ("ref","action","previous","parent"))
    roles={"receive":"R01","accept_review":"R05","receive_release":"R01","submit":"R01","review":"R02","close":"R02","approve":"R05","release":"R05"}
    require(op in roles and user["role"]==roles[op] and isinstance(body["reason"],str) and body["reason"].strip())
    access={"submit":"reply","receive":"reply","receive_release":"reply","accept_review":"approve","close":"close_finding"}.get(op,op)
    with store.db() as db:
        row=_object(db,user,ref,access,"control_sheet")
        area=json.loads(row["area"])
        require(area["discipline"]=="VA" and area["module"]=="M01")
        rev=area["revision"]
        files=original_files(db,row["delivery"])
        require(not current(db,ref,"control",op))
        actor=user["name"]
        if op=="review":
            from .assignments import attachment
            require(digest(attachment(db,user,ref))==row["sha"] and isinstance(proof,dict))
        prior=None
        if op=="submit":
            require(row["author"]==actor)
            if old:
                before=_object(db,user,old,"history","control_sheet")
                prior=current(db,old,"control","receive")
                require(prior and prior["status"]=="received" and prior["actor"]==actor and prior["id"]==parent and
                        prior["number"]==area["object_id"] and int(prior["revision"])+1==int(rev) and
                        before["sha"]!=row["sha"])
            else:
                require(rev=="00" and not parent)
        elif op=="close":
            independent(db,row["author"],actor)
            prior=current(db,ref,"control","review")
            require(prior and old and prior["old"]==old and prior["id"]==parent)
            _object(db,user,old,"history","control_sheet")
            closure(current(db,old,"control","review"),prior,actor)
        elif op in ("receive","accept_review","receive_release"):
            step="release" if op=="receive_release" else "close" if op=="accept_review" and old else "review"
            prior=current(db,ref,"control",step)
            require(prior and prior["id"]==parent and prior["old"]==old and actor!=prior["actor"])
            require(prior["status"]=={"receive":"returned","accept_review":"closed" if old else "verified","receive_release":"issued"}[op])
            require((actor==row["author"])==(op!="accept_review"))
            if op=="accept_review":
                independent(db,row["author"],actor)
        else:
            independent(db,row["author"],actor)
            prior=current(db,ref,"control",{"review":"submit","approve":"accept_review","release":"approve"}[op])
            require(prior and prior["id"]==parent and prior["status"]!="returned" and prior["old"]==old)
            if op=="release":
                require(actor==prior["actor"])
        previous=current(db,old,"control","review") if old else None
    result=None
    status={"receive":"received","accept_review":"delivered","receive_release":"received","submit":"submitted","review":"verified","close":"closed","approve":"approved","release":"issued"}[op]
    if op in ("review","submit"):
        from .control_delivery import editions, applicable
        policy=json.loads(files["E02.json"].decode("utf-8-sig"))
        rules=editions(policy,project)
        cases=json.loads(files["cases.json"].decode("utf-8-sig"))
        with TemporaryDirectory() as folder:
            book=Path(folder)/"Control.xlsx"
            book.write_bytes(files[book.name])
            rows=load_table(book,version=rev,sheet="Ведомости").rows
        mapping=dict(zip(("Номер","Редакция","Дата","Версия","Строка","Партнёр","ID поставки","Тег","Код","DN","Ед."),
                         "document documentRevision date revision line recipient delivery tag code dn unit".split()))
        by_source={item["source"]:item for item in cases}
        require(len(cases)==len(by_source))
        selected=[]
        for entry in rows:
            if entry.values["Редакция"]!=rev:
                continue
            src="Control.xlsx/Ведомости/"+str(entry.index)
            item=by_source.get(src)
            require(item and item["projectId"]==project and
                    all(entry.values[name]==item[key] for name,key in mapping.items()))
            require(item["revision"]==applicable(rules,item["date"])["revision"])
            selected.append(item)
        cfg=dict(name=row["path"],number=area["object_id"],project=project,revision=rev,actor=actor,
                 sha256=row["sha"],publication=project+"-Audit.zip",reason=body["reason"],
                 policy=policy, rows=selected, language=lang, inspected=proof if op=="review" else None)
        result=pdf_inbox.analyze(pdf_inbox.browser(),files[row["path"]],files[cfg["publication"]],
                                 {"control":cfg},threading.Event())
        require(len(result["records"])==16)
        if op=="review":
            inspected(proof,row["sha"],len(result["raw"]))
        prior_lines={r["line"]:r for r in previous["lines"]} if previous else {}
        for item in result["records"]:
            require(item["document"]==area["object_id"] and item["documentRevision"]==rev)
            original=prior_lines.get(item["line"])
            old_errors=original["errors"] if original else []
            item["new"]=[e for e in item["errors"] if e not in old_errors]
            item["repeated"]=[e for e in item["errors"] if e in old_errors]
            item["resolved"]=[e for e in old_errors if e not in item["errors"]]
            item["sourceSha256"]=row["sha"]
            item["actor"]=actor
            item["previousTag"]=original["tag"] if original else None
        if op=="review" and any(r["errors"] for r in result["records"]):
            status="returned"
    with store.db(write=True) as db:
        _object(db,user,ref,access,"control_sheet")
        if op=="review":
            require(digest(attachment(db,user,ref))==row["sha"])
            independent(db,row["author"],actor)
        require(not current(db,ref,"control",op))
        h=store_file(db,ref,"control/"+op,dumps(result).encode()) if result else prior["reportSha"]
        decision=event(db,user,ref,"control",op,parent=parent,project=project,old=old,
                       sourceSha256=row["sha"],number=area["object_id"],author=row["author"],
                       revision=rev,status=status,reason=body["reason"],reportSha=h,
                       inspectedPages=proof["pages"] if op=="review" else [],
                       workbookSha256=digest(files["Control.xlsx"]),policySha256=digest(files["E02.json"]),
                       lines=result["records"] if result else prior["lines"])
        if op in ("receive","accept_review","receive_release"):
            raw = db.execute("SELECT data FROM verification_file WHERE ref=? AND path='control/review'",(ref,)).fetchone()
            require(raw and digest(raw[0])==h)
            result=json.loads(raw[0])
    return dict(event=decision,artifacts=result)
