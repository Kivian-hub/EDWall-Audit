"""Local delivery of register inspections and immutable, individually addressed findings."""
import json
import re
from base64 import b64decode
from hashlib import sha256
from secrets import token_hex

from . import assignments as acl, named_intake, register_upload, register_inspection as inspection, finding_round
from .assignments import require,dumps
from .followup import utc


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS inspection_delivery(
        delivery INTEGER PRIMARY KEY REFERENCES delivery(id), original TEXT NOT NULL,
        ref TEXT UNIQUE, sent TEXT, approval TEXT, applied TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS received_findings(
        batch TEXT PRIMARY KEY REFERENCES inspection_assignment(batch), actor TEXT NOT NULL, receipt TEXT NOT NULL)""")


def scope(actor):
    if actor=="R01":
        return "VA","M01"
    parts=actor.split("-")
    require(all(re.fullmatch("[A-Za-z0-9]+",p) for p in parts))
    if parts[0]=="R01":
        require(len(parts)==3)
        return parts[1],parts[2]
    groups={"R10":("Supply","V01"),"R11":("DS","A"),"R12":("Site","M01")}
    require(parts[0] in groups and len(parts)<=2)
    kind,base=groups[parts[0]]
    return kind,parts[1] if len(parts)>1 else base


def intake(ws,user,body):
    require(user["role"]=="R03" and set(body)=={"action","file"})
    raw=b64decode(body["file"],validate=True)
    contents=register_upload.unpack(raw)
    required={"CAD/design.json","01_RDL/Audit/Masks.csv","07_3D/"+ws.project+".ifc"}
    for prefix,columns in [("03_Input/CSV/","Tags Links Equipment Documents"),
                            ("11_Roles/History/","Snapshots IssueState"),
                            ("11_Roles/DS/","Calendar Comments Decisions Responses"),
                            ("11_Roles/DS/2026-11-30/","Tags Equipment TagTag DocTag DocDoc EqProps TagProps")]:
        required.update(prefix+c+".csv" for c in columns.split())
    require(required<=contents.keys())
    docs=inspection.table(contents["03_Input/CSV/Documents.csv"])
    require(docs and all(d["Номер"].startswith(ws.project+"-") and d["Файл"].endswith(".pdf") for d in docs))
    pdfs={d["Файл"] for d in docs}
    require(len(pdfs)==len(docs) and set(contents)==required|pdfs
            and all(contents[k].startswith(b"%PDF-") for k in pdfs))
    require(json.loads(contents["CAD/design.json"].decode("utf-8-sig"))["project"]==ws.project)
    files={("Documents" if k=="03_Input/CSV/Documents.csv" else "file"+str(i)):(k,v)
           for i,(k,v) in enumerate(sorted(contents.items()))}
    event=register_upload.register(ws,user,files,"EPC","ALL","01")["event"]
    data=dict(event=event,documents=len(docs),count=len(files),sha256=sha256(raw).hexdigest())
    with ws.store.db(write=True) as db:
        acl.validate_actor(db,user)
        db.execute("INSERT OR IGNORE INTO inspection_delivery(delivery,original) VALUES(?,?)",
                   (event["delivery"],dumps(data)))
    return data


def bind(db,ws,user,row):
    require(user["role"]=="R05" and not row["ref"])
    initial=json.loads(row["original"])["event"]
    author=initial["actor"]
    require(not acl.same_employee(db,author,user["name"]))
    area=dict(project=ws.project,organization="EPC",contract="C1",discipline="Coordination",module="Project",
              package="Inspection",revision="01",status="submitted",object_type="inspection",
              object_id=ws.project+"-Intake")
    ref=acl.bind(db,ws.project,ws.scope,row["delivery"],"Documents",area,author)
    named_intake.log(db,user,ws.project,row["delivery"],"bind",ref,source="Documents",
                     author=author,area=area,parent=initial["id"])
    grant=acl.policy(db,user,dict(action="approve",subject=author,ref=ref,
                   fields=["id","status","revision","object_type","sha256"],actions=["card","reconcile","search"]))
    db.execute("UPDATE inspection_delivery SET ref=? WHERE delivery=?",(ref,row["delivery"]))
    return grant


def preview(db,user,ws):
    require(user["role"] in ("R03","R05","R17"))
    results=[]
    for row in db.execute("SELECT * FROM inspection_delivery ORDER BY delivery"):
        initial=json.loads(row["original"])
        if user["role"]=="R03" and user["name"]!=initial["event"]["actor"]:
            continue
        item=dict(delivery=row["delivery"],bound=bool(row["ref"]),submitted=bool(row["sent"]),
                  approved=bool(row["approval"]),applied=bool(row["applied"]))
        if user["role"]!="R17":
            item.update(initial)
        if row["sent"]:
            summary=json.loads(row["sent"])
            item.update(routes=summary["routes"],digest=summary["hash"],total=summary["total"])
        if row["approval"]:
            consent=json.loads(row["approval"])
            item.update(manager=consent["actor"],decision=consent["id"])
        if row["applied"]:
            item["application"]=json.loads(row["applied"])
        if user["role"]!="R17" or item["approved"]:
            results.append(item)
    return results


def propose(ws,user,ref):
    require(user["role"]=="R03")
    with ws.store.db() as db:
        delivery=inspection._authorized(db,user,ws.project,ref)
        row=db.execute("""SELECT i.report FROM inspection i JOIN inspection_delivery d ON i.ref=d.ref
                         WHERE i.ref=? AND i.actor=? AND d.sent IS NULL""",(ref,user["name"])).fetchone()
        require(row)
        report=json.loads(row[0])
    files={}
    routes=[]
    for n,packet in enumerate(report["batches"]):
        key="finding"+str(n)
        raw=dumps(packet).encode()
        files[key]=(packet["batch"]+".json",raw)
        routes.append(dict(source=key,batch=packet["batch"],issuer=ws.project+"-"+packet["issuer"],
                           recipient=ws.project+"-"+packet["recipient"],scope=packet["recipient"],
                           count=len(packet["items"]),sha256=sha256(raw).hexdigest()))
    require(sum(x["count"] for x in routes)==report["count"] and not report["unresolved"])
    result=register_upload.register(ws,user,files,"Findings","ALL","01")
    proposal=dict(event=result["event"],routes=routes,total=report["count"],hash=sha256(dumps(routes).encode()).hexdigest())
    with ws.store.db(write=True) as db:
        require(delivery==inspection._authorized(db,user,ws.project,ref))
        require(db.execute("UPDATE inspection_delivery SET sent=? WHERE ref=? AND sent IS NULL",
                          (dumps(proposal),ref)).rowcount==1)
    return dict(count=len(routes),total=report["count"],digest=proposal["hash"])


def consent(db,user,ws,row,body):
    require(user["role"]=="R05" and row["sent"] and not row["approval"])
    sent=json.loads(row["sent"])
    origin=sent["event"]
    require(not acl.same_employee(db,user["name"],origin["actor"]) and sent["hash"]==body["digest"])
    grants=[]
    for route in sent["routes"]:
        discipline,module=scope(route["scope"])
        area=dict(project=ws.project,organization="Findings",contract="C1",discipline=discipline,module=module,
                  package="Register",revision="01",status="submitted",object_type="findings",object_id=route["batch"])
        key=route["source"]
        author=route["issuer"]
        require(not acl.same_employee(db,author,route["recipient"]))
        details=dict(document=route["batch"]+".json",source=route["sha256"])
        ref=acl.bind(db,ws.project,ws.scope,origin["delivery"],key,area,author,details)
        named_intake.log(db,user,ws.project,origin["delivery"],"bind",ref,source=key,author=author,area=area,
                         parent=origin["id"])
        for who,extra in [(author,["issue"]),(route["recipient"],[])]:
            grant=acl.policy(db,user,dict(action="approve",subject=who,ref=ref,
                              fields="id status revision object_type module discipline document source sha256 attachment".split(),
                              actions=["card","history","attachment","search","link"]+extra))
            grants.append(grant["id"])
    approval=dict(id=token_hex(16),actor=user["name"],at=utc(),digest=sent["hash"],grants=grants)
    db.execute("UPDATE inspection_delivery SET approval=? WHERE delivery=?",(dumps(approval),row["delivery"]))
    return dict(id=approval["id"],count=len(grants))


def activate(db,user,row,body):
    require(user["role"]=="R17" and row["approval"] and not row["applied"])
    approval=json.loads(row["approval"])
    require(approval["id"]==body["decision"] and approval["digest"]==body["digest"])
    subjects=set()
    for key in approval["grants"]:
        grant=db.execute("SELECT subject,approver FROM local_grant WHERE id=?",(key,)).fetchone()
        require(grant and grant["approver"]==approval["actor"])
        subjects.add(grant["subject"])
        acl.policy(db,user,dict(action="apply",id=key),invalidate_session=False)
    for subject in subjects:
        acl.invalidate(db,subject)
    event=dict(id=token_hex(16),actor=user["name"],at=utc(),decision=body["decision"],count=len(approval["grants"]))
    db.execute("UPDATE inspection_delivery SET applied=? WHERE delivery=?",(dumps(event),row["delivery"]))
    return event


def mailbox(db,user,project):
    result=[]
    for row,_ in acl.visible(db,user,"card"):
        area=json.loads(row["area"])
        if area["object_type"]!="findings" or area["organization"]!="Findings":
            continue
        batch=area["object_id"]
        raw=acl.attachment(db,user,row["ref"])
        packet=json.loads(raw)
        require(sha256(raw).hexdigest()==row["sha"] and packet["batch"]==batch and packet["project"]==project)
        to=project+"-"+packet["recipient"]
        author=row["author"]
        require(user["name"] in (to,author))
        issue=db.execute("SELECT body FROM finding_round WHERE batch=? AND ref=? AND sequence=1",
                         (batch,row["ref"])).fetchone()
        receipt=db.execute("SELECT receipt FROM received_findings WHERE batch=?",(batch,)).fetchone()
        result.append(dict(batch=batch,sha256=row["sha"],issuer=author,recipient=to,
                           count=len(packet["items"]),issues=packet["items"],sent=json.loads(issue[0]) if issue else None,
                           receipt=json.loads(receipt[0]) if receipt else None))
    return sorted(result,key=lambda x:x["batch"])


def move(db,user,ws,op,selection):
    require(isinstance(selection,list) and 0<len(selection)<=1000)
    allowed={json.loads(row["area"])["object_id"]:row for row,_ in acl.visible(db,user,"card")
             if json.loads(row["area"])["object_type"]=="findings"}
    events=[]
    for spec in selection:
        require(isinstance(spec,dict) and set(spec)=={"batch","sha256","parent"})
        batch=spec["batch"]
        row=allowed.pop(batch,None)
        require(row and row["sha"]==spec["sha256"])
        ref=row["ref"]
        if op=="issue":
            event=finding_round.record(db,user,ws.project,dict(action="issue",ref=ref,parent=spec["parent"]))
        else:
            issued=db.execute("SELECT body FROM finding_round WHERE ref=? AND batch=? AND sequence=1",
                              (ref,batch)).fetchone()
            require(issued and not db.execute("SELECT 1 FROM received_findings WHERE batch=?",(batch,)).fetchone())
            issue=json.loads(issued[0])
            require(issue["id"]==spec["parent"] and issue["recipient"]==user["name"]
                    and not acl.same_employee(db,user["name"],issue["actor"]))
            raw=acl.attachment(db,user,ref)
            require(sha256(raw).hexdigest()==issue["sourceSha256"]==row["sha"])
            event=dict(batch=batch,actor=user["name"],at=utc(),id=token_hex(16),parent=issue["id"],
                       action="receive",sha256=row["sha"],count=len(issue["items"]))
            db.execute("INSERT INTO received_findings VALUES(?,?,?)",(batch,user["name"],dumps(event)))
        events.append(event)
    return events


def route(ws,user,body):
    op=body.get("action")
    if op=="intake":
        return intake(ws,user,body)
    if op=="propose":
        return propose(ws,user,body["ref"])
    with ws.store.db(write=op not in ("list","mail")) as db:
        acl.validate_actor(db,user)
        if op=="list":
            return preview(db,user,ws)
        if op=="mail":
            return mailbox(db,user,ws.project)
        if op in ("issue","receive"):
            return move(db,user,ws,op,body["selection"])
        row=db.execute("SELECT * FROM inspection_delivery WHERE delivery=?",(body["delivery"],)).fetchone()
        require(row)
        if op=="bind":
            return bind(db,ws,user,row)
        if op=="consent":
            return consent(db,user,ws,row,body)
        require(op=="activate")
        return activate(db,user,row,body)
