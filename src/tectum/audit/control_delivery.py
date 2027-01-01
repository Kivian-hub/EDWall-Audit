"""Named training control sheet route from an author to receipt and normalisation."""
import json
import re
from base64 import b64decode
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from zipfile import is_zipfile

from . import assignments as acl, named_intake
from .assignments import dumps, require
from .followup import current, utc
from .tabular import load_table


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS control_delivery(
        id TEXT PRIMARY KEY, number TEXT NOT NULL, rev TEXT NOT NULL, stage TEXT NOT NULL,
        record TEXT NOT NULL, rules BLOB NOT NULL, standard BLOB NOT NULL,
        pdf BLOB, workbook BLOB, UNIQUE(number,rev))""")


def _sha(raw):
    return sha256(raw).hexdigest()


def _event(data, user, stage, **values):
    data["history"].append(dict(id=token_hex(16), actor=user["name"], at=utc(), stage=stage, **values))
    data["stage"]=stage
    return data


def _update(db, data, user, stage, **values):
    prior=data["stage"]
    _event(data,user,stage,**values)
    require(db.execute("UPDATE control_delivery SET record=?,stage=? WHERE id=? AND stage=?",
                       (dumps(data),stage,data["id"],prior)).rowcount==1)
    return dict(id=data["id"], event=data["history"][-1])


def _rows(db, user):
    role, actor=user["role"], user["name"]
    require(role in ("R01","R03","R05","R17"))
    result=[]
    for row, in db.execute("SELECT record FROM control_delivery ORDER BY rowid DESC"):
        data=json.loads(row)
        stage=data["stage"]
        if ((role=="R01" and actor==data["author"] and stage=="enabled") or
            (role=="R03" and stage=="sent") or
            (role=="R05" and actor==data["owner"]) or (role=="R17" and stage=="assigned")):
            if role=="R17":
                data={k:data[k] for k in ("number","revision","owner","id","author","stage")}
            result.append(data)
    people=[]
    if role=="R05":
        people=[dict(r) for r in db.execute("""SELECT name,role FROM web_account
                 WHERE scope=? AND name<>? AND role IN ('R01','R02','R05') ORDER BY role,name""",
                                            (user["scope"],actor))]
    return dict(issues=result, people=people)


def _day(value):
    try:
        require(date.fromisoformat(value).isoformat()==value)
    except (TypeError, ValueError):
        raise PermissionError from None
    return value


def editions(doc, project):
    require(isinstance(doc,dict) and doc.get("schema")=="edwall.standard.range/1"
            and doc.get("projectId")==project and doc.get("recipient")=="Audit" and doc.get("purpose")=="E02")
    versions=doc.get("versions")
    require(isinstance(versions,list) and versions)
    revisions,dates=set(),set()
    for v in versions:
        require(isinstance(v,dict) and isinstance(v.get("revision"),str) and v["revision"].strip())
        revisions.add(v["revision"])
        dates.add(_day(v.get("effective")))
    require(len(revisions)==len(dates)==len(versions) and doc.get("revision") in revisions)
    return sorted(versions,key=lambda v:v["effective"],reverse=True)


def applicable(rules, issued):
    issued=_day(issued)
    current_rule=next((v for v in rules if v["effective"]<=issued),None)
    require(current_rule)
    return current_rule


def _assign(db, user, project, body):
    require(user["role"]=="R05" and set(body)=={"action","number","revision","reason","author","reviewer",
                                                 "approver","delegate","policy","rules"})
    number, rev=body["number"],body["revision"]
    require(re.fullmatch(re.escape(project)+r"-[A-Za-z0-9-]{1,60}-8101",number)
            and re.fullmatch(r"[0-9]{2}",rev) and body["reason"].strip())
    require(not db.execute("SELECT 1 FROM control_delivery WHERE number=? AND rev=?", (number,rev)).fetchone())
    people={k:body[k] for k in ("author","reviewer","approver","delegate")}
    for k,role in (("author","R01"),("reviewer","R02"),("approver","R05"),("delegate","R02")):
        name=people[k]
        if k=="delegate" and not name:
            continue
        require(db.execute("SELECT 1 FROM web_account WHERE name=? AND role=? AND scope=?",
                           (name,role,user["scope"])).fetchone() and not acl.same_employee(db,name,user["name"]))
    require(not acl.same_employee(db,people["author"],people["reviewer"])
            and not acl.same_employee(db,people["author"],people["approver"])
            and not acl.same_employee(db,people["reviewer"],people["approver"]))
    if people["delegate"]:
        require(acl.same_employee(db,people["author"],people["delegate"]))
    old, prior=None, None
    if rev!="00":
        old=db.execute("SELECT record FROM control_delivery WHERE number=? AND rev=? AND stage='bound'",
                       (number,f"{int(rev)-1:02}")).fetchone()
        require(old)
        old=json.loads(old[0])
        receipt=current(db,old["ref"],"control","receive")
        require(receipt and receipt["actor"]==people["author"]==old["author"] and receipt["status"]=="received")
        prior=dict(revision=old["revision"],sha256=old["registration"]["sha256"])
    rules=b64decode(body["rules"],validate=True)
    standard=b64decode(body["policy"],validate=True)
    doc=json.loads(standard.decode("utf-8-sig"))
    require(is_zipfile(BytesIO(rules)))
    newest=editions(doc,project)[0]
    ident=token_hex(16)
    data=dict(id=ident, number=number, revision=rev, owner=user["name"], previous=prior, history=[],
              edition=newest["revision"], policySha256=_sha(standard), rulesSha256=_sha(rules), **people)
    _event(data,user,"assigned",reason=body["reason"])
    db.execute("INSERT INTO control_delivery VALUES(?,?,?,?,?,?,?,NULL,NULL)",
               (ident,number,rev,"assigned",dumps(data),rules,standard))
    return dict(id=ident,event=data["history"][-1])


def cases(path, project, data, standard):
    table=load_table(path,version=data["revision"],sheet="Ведомости")
    rules=editions(json.loads(standard.decode("utf-8-sig")),project)
    require(rules[0]["revision"]==data["edition"])
    records=[]
    keys=("Номер","Редакция","Дата","Версия","Строка","Партнёр","ID поставки","Тег","Код","DN","Ед.")
    names="document documentRevision date revision line recipient delivery tag code dn unit".split()
    for row in table.rows:
        entry={name:row.values[k] for k,name in zip(keys,names)}
        version=applicable(rules,entry["date"])
        require(entry["document"]==data["number"] and entry["documentRevision"]==data["revision"]
                and entry["revision"]==version["revision"])
        parts=entry["tag"].rsplit("-"+entry["code"]+"-",1)
        records.append(dict(entry,source=f"Control.xlsx/Ведомости/{row.index}",projectId=project,
                            classId=version["classId"], propertyId=version["propertyId"],
                            pbs=parts[0] if len(parts)==2 else ""))
    require(len(records)==len({e["line"] for e in records})==16)
    return dumps(records).encode()


def _register(ws,user,row,data):

    with TemporaryDirectory() as temp:
        root=Path(temp)
        targets=dict(book="Control.xlsx", policy="E02.json", sheet=data["number"]+"_R"+data["revision"]+".pdf",
                     cases="cases.json",rules=ws.project+"-Audit.zip")
        raw=dict(book=row["workbook"],policy=row["standard"],sheet=row["pdf"],rules=row["rules"])
        (root/"Control.xlsx").write_bytes(raw["book"])
        raw["cases"]=cases(root/"Control.xlsx",ws.project,data,raw["policy"])
        for name,filename in targets.items():
            (root/filename).write_bytes(raw[name])
        files=[dict(id=k,action="add",path=targets[k],sha256=_sha(v),bytes=len(v)) for k,v in sorted(raw.items())]
        desc=dumps(dict(format="audit-source-1",project=ws.project,supplier="Control",scope=ws.scope,
                        discipline="VA",stage="CHECK",revision=data["revision"],generation="1",mode="full",
                        previous=data["previous"],fullBase=None,rowTables=[],files=files)).encode()
        alias=named_intake.stage(ws,root,desc,user["name"])
        from base64 import b64encode
        try:
            result=named_intake.perform(ws,user,dict(action="register",adapter=alias,descriptor=b64encode(desc).decode()))
        finally:
            with ws.lock:
                ws.presentations.pop(alias,None)
    with ws.store.db(write=True) as db:
        acl.validate_actor(db,user)
        data["registration"]=result["event"]
        return _update(db,data,user,"registered",delivery=result["id"],descriptor=_sha(desc))


def _bind(db, user, ws, data):
    require(user["role"]=="R05" and data["stage"]=="registered" and data["owner"]==user["name"])
    reg=data["registration"]
    require(db.execute("""SELECT 1 FROM named_intake WHERE id=? AND delivery=? AND step='register'""",
                       (reg["id"],reg["delivery"])).fetchone() and reg["actor"]!=user["name"])
    area=dict(project=ws.project,organization="Control",contract="C1",discipline="VA",module="M01",
              package="Control",revision=data["revision"],status="submitted",object_type="control_sheet",
              object_id=data["number"])
    ref=acl.bind(db,ws.project,ws.scope,reg["delivery"],"sheet",area,data["author"],
                 dict(document=data["number"]+"_R"+data["revision"]+".pdf"))
    named_intake.log(db,user,ws.project,reg["delivery"],"bind",ref,source="sheet",author=data["author"],
                     area=area,parent=reg["id"])
    grants=[]
    for key,extra in [("author",["reply"]),("reviewer",["review","close_finding"]),("approver",["approve","release"]),
                      ("delegate",["review"])]:
        if not data[key]:
            continue
        packet=dict(action="approve",subject=data[key],ref=ref,
                    fields="id status revision object_type document name package module discipline source attachment sha256".split(),
                    actions="card history export filter search link attachment".split()+extra+
                            ([] if key=="delegate" else ["analyze"]))
        grants.append(acl.policy(db,user,packet)["id"])
    data["ref"]=ref
    return _update(db,data,user,"bound",grants=grants)


def route(ws,user,body):
    op=body.get("action")
    with ws.store.db(write=op!="list") as db:
        acl.validate_actor(db,user)
        if op=="list":
            return _rows(db,user)
        if op=="assign":
            return _assign(db,user,ws.project,body)
        row=db.execute("SELECT * FROM control_delivery WHERE id=?", (body.get("id"),)).fetchone()
        require(row)
        data=json.loads(row["record"])
        if op=="enable":
            require(user["role"]=="R17" and data["stage"]=="assigned"
                    and not acl.same_employee(db,data["owner"],user["name"]))
            return _update(db,data,user,"enabled")
        if op=="send":
            require(user["role"]=="R01" and user["name"]==data["author"] and data["stage"]=="enabled"
                    and body["reason"].strip())
            pdf, book=(b64decode(body[k],validate=True) for k in ("pdf","book"))
            require(pdf.startswith(b"%PDF-") and b"%%EOF" in pdf[-1024:] and is_zipfile(BytesIO(book)))
            with TemporaryDirectory() as folder:
                path=Path(folder)/"Control.xlsx"
                path.write_bytes(book)
                cases(path,ws.project,data,row["standard"])
            db.execute("UPDATE control_delivery SET pdf=?,workbook=? WHERE id=?", (pdf,book,data["id"]))
            return _update(db,data,user,"sent",reason=body["reason"],pdfSha256=_sha(pdf),bookSha256=_sha(book))
        if op=="bind":
            return _bind(db,user,ws,data)
        require(op=="register" and user["role"]=="R03" and data["stage"]=="sent"
                and not acl.same_employee(db,user["name"],data["author"]))
    return _register(ws,user,row,data)
