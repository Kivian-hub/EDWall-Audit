"""Receive the author's actual files. Approval and activation use the existing named grants."""
from base64 import b64decode
import json
import re
from secrets import token_hex

from . import assignments as acl, followup as flow, named_intake, register_upload
from .assignments import dumps, require
from .register_inspection import ROOT, digest, table
from .followup import utc


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS return_delivery(
      delivery INTEGER PRIMARY KEY REFERENCES delivery(id), previous TEXT NOT NULL,
      revision TEXT NOT NULL, origin TEXT NOT NULL, ref TEXT UNIQUE, decision TEXT, applied TEXT,
      UNIQUE(previous,revision))""")


def inventory(project, files):
    docs=table(files[ROOT+"Documents.csv"])
    require(docs and all(d["Номер"].startswith(project+"-") and re.fullmatch(r"[0-9]{2}",d["Редакция"])
                         and int(d["Редакция"])>2 for d in docs))
    names={d["Файл"] for d in docs}
    require(len(names)==len(docs)==len({d["Номер"] for d in docs}) and
            all(re.fullmatch(r"0[456]_[A-Za-z]+/[^/]+\.pdf",n) and files.get(n,b"").startswith(b"%PDF-") for n in names))
    names.update(ROOT+n+".csv" for n in ["Documents","Tags","Equipment","Links"])
    model="07_3D/"+project+".ifc"
    if model in files:
        require(files[model].startswith(b"ISO-10303-21;"))
        names.add(model)
    require(set(files)==names)
    return max(d["Редакция"] for d in docs),len(docs),model in files


def operation(item, actor, answer, check):
    if item["recipient"]==item["issuer"] or check:
        return None
    if actor==item["recipient"] and not answer:
        return "answer",item["parent"]
    if actor==item["issuer"] and answer and answer["actor"]==item["recipient"] and answer["parent"]==item["parent"]:
        return "recheck",answer["id"]
    return None


def previous(db,user,ref):
    flow._object(db,user,ref,"reconcile","inspection")
    found=db.execute("""SELECT report FROM inspection i JOIN inspection_delivery r ON i.ref=r.ref
                         WHERE i.ref=? AND r.applied IS NOT NULL""",(ref,)).fetchone()
    require(found)
    report=json.loads(found[0])
    delivered={r["batch"] for r in db.execute("SELECT batch FROM received_findings")}
    require(report["batches"] and all(x["batch"] in delivered for x in report["batches"]))
    return report


def submit(ws,user,body):
    require(user["role"]=="R03" and set(body)=={"action","previous","file"})
    key=body["previous"]
    raw=b64decode(body["file"],validate=True)
    content=register_upload.unpack(raw)
    rev,count,model=inventory(ws.project,content)
    with ws.store.db() as db:
        report=previous(db,user,key)
        require(report["project"]==ws.project)
        last=db.execute("""SELECT r.*,d.sha AS pin FROM return_delivery r JOIN delivery d ON r.delivery=d.id
                           WHERE r.previous=? ORDER BY r.delivery DESC LIMIT 1""",(key,)).fetchone()
        prior=None
        if last:
            require(last["revision"]<rev and last["applied"])
            meta=db.execute("SELECT data FROM reinspection WHERE ref=?",(last["ref"],)).fetchone()
            require(meta)
            data=json.loads(meta[0])
            if data["blocked"]:
                require(all(flow.current(db,last["ref"],p["id"],"receive") for p in data["problems"]))
            else:
                require(flow.all_reviewed(db,last["ref"],data["batches"]))
            prior=dict(revision=last["revision"],sha256=last["pin"])
    files={("Documents" if p==ROOT+"Documents.csv" else "file"+str(n)):(p,v)
           for n,(p,v) in enumerate(sorted(content.items()))}
    event=register_upload.register(ws,user,files,"EPC","ALL",rev,prior,"Correction-"+key)["event"]
    origin=dict(event=event,documents=count,model=model,count=len(files),sha256=digest(raw))
    with ws.store.db(write=True) as db:
        previous(db,user,key)
        db.execute("INSERT INTO return_delivery(delivery,previous,revision,origin) VALUES(?,?,?,?)",
                   (event["delivery"],key,rev,dumps(origin)))
    return origin


def roster(project):
    return {project+"-"+role:ops for role,ops in {
        "R03":["reconcile","export"], "R02":["review"], "R05":["approve","release","export"],
        "R06":["technical_decision"],"R11-A":["submit"],"R11-B":["submit"],"R13":["export"]}.items()}


def authorize(db,user,ws,row):
    require(user["role"]=="R05" and not row["decision"])
    event=json.loads(row["origin"])["event"]
    actor=event["actor"]
    require(not acl.same_employee(db,user["name"],actor))
    area=dict(project=ws.project,organization="EPC",contract="C1",discipline="Coordination",module="Project",
              package="Revision",revision=row["revision"],status="submitted",object_type="correction",
              object_id="Revision-"+str(row["delivery"]))
    ref=acl.bind(db,ws.project,ws.scope,row["delivery"],"Documents",area,actor)
    named_intake.log(db,user,ws.project,row["delivery"],"bind",ref,source="Documents",
                     author=actor,area=area,parent=event["id"])
    grants=[]
    for target,actions in roster(ws.project).items():
        issued=acl.policy(db,user,dict(action="approve",subject=target,ref=ref,actions=["card","search",*actions],
            fields=["id","object_type","revision","status"]))
        grants.append(issued["id"])
    result=dict(id=token_hex(16),actor=user["name"],at=utc(),grants=grants,parent=event["id"])
    db.execute("UPDATE return_delivery SET decision=?,ref=? WHERE delivery=?",(dumps(result),ref,row["delivery"]))
    return result


def activate(db,user,row,decision):
    require(user["role"]=="R17" and row["decision"] and not row["applied"])
    consent=json.loads(row["decision"])
    require(consent["id"]==decision and not acl.same_employee(db,user["name"],consent["actor"]))
    for key in consent["grants"]:
        acl.policy(db,user,dict(action="apply",id=key))
    result=dict(id=token_hex(16),actor=user["name"],at=utc(),count=len(consent["grants"]),parent=decision)
    db.execute("UPDATE return_delivery SET applied=? WHERE delivery=?",(dumps(result),row["delivery"]))
    return result


def index(db,user,ws):
    role=user["role"]
    require(role in ("R03","R05","R17"))
    result=[]
    sources=[]
    if role=="R03":
        for entry,_ in acl.visible(db,user,"reconcile"):
            if json.loads(entry["area"])["object_type"]!="inspection":
                continue
            try:
                report=previous(db,user,entry["ref"])
            except PermissionError:
                continue
            sources.append(dict(ref=entry["ref"],project=report["project"],at=report["at"],count=report["count"]))
    for row in db.execute("SELECT * FROM return_delivery ORDER BY delivery DESC"):
        original=json.loads(row["origin"])
        if role=="R03" and not any(r["ref"]==row["previous"] for r in sources):
            continue
        if role=="R17" and not row["decision"]:
            continue
        item=dict(delivery=row["delivery"],revision=row["revision"],approved=bool(row["decision"]),
                  applied=bool(row["applied"]),roster=roster(ws.project),origin=original)
        if row["decision"]:
            item["decision"]=json.loads(row["decision"])["id"]
        if role=="R03" and row["applied"] and next(acl.visible(db,user,"reconcile",row["ref"]),None):
            item.update(ref=row["ref"],previous=row["previous"])
            data=db.execute("SELECT data FROM reinspection WHERE ref=?",(row["ref"],)).fetchone()
            if data:
                meta=json.loads(data[0])
                item.update(status="blocked" if meta["blocked"] else "partial" if meta["partial"] else "checked")
        result.append(item)
    return dict(sources=sources,rows=result)


def dispatch(ws,user,body):
    op=body.get("action")
    if op=="submit":
        return submit(ws,user,body)
    if op=="compare":
        require(set(body)=={"ref","action","previous"})
        with ws.store.db() as db:
            previous(db,user,body["previous"])
            require(db.execute("SELECT 1 FROM return_delivery WHERE ref=? AND previous=? AND applied IS NOT NULL",
                               (body["ref"],body["previous"])).fetchone())
        return flow.prepare(ws.store,user,ws.project,{**body,"action":"register"})
    with ws.store.db(write=op not in ("list","inbox")) as db:
        acl.validate_actor(db,user)
        if op=="list":
            return index(db,user,ws)
        if op in ("approve","apply"):
            row=db.execute("SELECT * FROM return_delivery WHERE delivery=?",(body["delivery"],)).fetchone()
            require(row and json.loads(row["origin"])["sha256"]==body["sha256"])
            if op=="approve":
                return authorize(db,user,ws,row)
            return activate(db,user,row,body["decision"])
        from .correction_mail import mailbox
        return mailbox(db,user,ws,body)
