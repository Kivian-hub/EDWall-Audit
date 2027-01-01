"""UI registration and assignment of the exact Contracts and Handover outputs."""
from base64 import b64decode
import json
from secrets import token_hex

from . import assignments as acl, correction_route, followup, named_intake, register_upload, supply_review
from .assignments import require, dumps
from .register_inspection import digest, original_files

INDEX = "SHA256SUMS.txt"
CHAIN = ("reconcile", "review", "approve", "release")
READERS = {"R03":"reconcile", "R02":"review", "R05":"approve", "R13":"export"}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS supply_intake_ui(
      delivery INTEGER PRIMARY KEY REFERENCES delivery(id), previous TEXT NOT NULL,
      receipt TEXT NOT NULL, ref TEXT UNIQUE, consent TEXT, assignment TEXT,
      UNIQUE(previous,receipt))""")


def inventory(raw):
    files = register_upload.unpack(raw)
    lines = files[INDEX].decode("utf-8-sig").splitlines()
    expected = {digest(data)+"  "+name for name,data in files.items() if name!=INDEX}
    require(len(lines)==len(expected)>0 and set(lines)==expected)
    return files


def roster(project):
    return {project+"-"+k:v for k,v in READERS.items()}


def packages(project, body):
    raw = {n:b64decode(body[n], validate=True) for n in ("workbook","contracts","handover")}
    require(raw["workbook"][:4]==b"PK\x03\x04")
    hashes = {k:digest(b) for k,b in raw.items()}
    output = {"Supply.xlsx":raw["workbook"]}
    for folder in ("contracts","handover"):
        files = inventory(raw[folder])
        if folder=="handover":
            require(set(files)=={INDEX, "refer.json","referKey.json","inspect.json","inspectKey.json"})
        for name,value in files.items():
            output[folder+"/"+name]=value
        output[folder+".zip"]=raw[folder]
    assert_parentage(output, project)
    return output, hashes


def assert_parentage(files, project):
    def data(key):
        return json.loads(files[key].decode("utf-8-sig"))
    transfer=data("contracts/Supply/transfer.json")
    origin=files["Supply.xlsx"]
    require(transfer["project"]==project and transfer["edition"]=="02" and transfer["training"] is True
            and transfer["sourceSha256"]==digest(origin) and files["contracts/Supply/History/Supply.xlsx"]==origin
            and transfer["supplySha256"]==digest(files["contracts/supply.json"]))
    require(transfer["rows"]==data("contracts/supply.json") and len(transfer["rows"])==48)
    answers=data("contracts/returns.json")
    for name in ("refer","referKey"):
        item=data("handover/"+name+".json")
        require(item==answers[name] and item["subject"]["project"]==project
                and item["sourceSha256"]==digest(origin))
    events=data("contracts/events.json")
    last=events[-1]
    require(last["action"]=="prepare-for-audit" and last["actor"]==project+"-R09"
            and last["details"]["recipient"]==project+"-R02"
            and last["details"]["productionApproval"] is False
            and last["details"]["sha256"]==transfer["supplySha256"])
    require(len({x["id"] for x in events})==len(events))
    owner=data("contracts/owner-review.json")
    require(owner["limits"]["issueAllowed"] is False and owner["limits"]["imported"]==0
            and owner["limits"]["recipient"]==project+"-R09" and owner["resolution"]==transfer["resolution"])
    for row in transfer["rows"]:
        check=next((x for x in events if x["id"]==row["events"]["engineering"]),None)
        require(check and check["actor"]==row["engineer"] and check["action"]=="engineering"
                and check["details"]["row"]==row["row"] and check["at"]==row["approval"]["recordedAt"])


def submit(ws, user, body):
    require(user["name"]==ws.project+"-R03" and user["role"]=="R03" and
            set(body)=={"action","previous","workbook","contracts","handover"})
    key=body["previous"]
    with ws.store.db() as db:
        report=correction_route.previous(db,user,key)
        require(report["project"]==ws.project and not db.execute(
            "SELECT 1 FROM supply_intake_ui WHERE previous=?",(key,)).fetchone())
    output, hashes=packages(ws.project,body)
    entries={("Supply" if n=="contracts/supply.json" else "member"+str(i)):(n,b)
             for i,(n,b) in enumerate(sorted(output.items()))}
    event=register_upload.register(ws,user,entries,"EPC","ALL","02",None,"Supply-"+key)["event"]
    receipt=dict(event=event,hashes=hashes,count=len(entries))
    with ws.store.db(write=True) as db:
        correction_route.previous(db,user,key)
        db.execute("INSERT INTO supply_intake_ui(delivery,previous,receipt) VALUES(?,?,?)",
                   (event["delivery"],key,dumps(receipt)))
    return receipt


def manage(db, ws, user, row, body):
    receipt=json.loads(row["receipt"])
    require(body["hashes"]==receipt["hashes"])
    if body["action"]=="approveAccess":
        actor=receipt["event"]["actor"]
        require(user["name"]==ws.project+"-R05-Access" and user["role"]=="R05"
                and not row["consent"] and not acl.same_employee(db,user["name"],actor))
        area=dict(project=ws.project, organization="EPC", contract="C1", discipline="Coordination",
                  module="Project",package="Supply",revision="02",status="submitted",
                  object_type="supply",object_id="Supply-"+str(row["delivery"]))
        ref=acl.bind(db,ws.project,ws.scope,row["delivery"],"Supply",area,actor)
        named_intake.log(db,user,ws.project,row["delivery"],"bind",ref,source="Supply",
                         author=actor,area=area,parent=receipt["event"]["id"])
        grants=[]
        for target,operation in roster(ws.project).items():
            operations=["card","search",operation]
            if operation=="approve":
                operations.append("release")
            item=acl.policy(db,user,dict(action="approve",subject=target,ref=ref,
                actions=operations,fields=["id","object_type","revision","status"]))
            grants.append(item["id"])
        result=dict(id=token_hex(16),actor=user["name"],at=followup.utc(),grants=grants)
        db.execute("UPDATE supply_intake_ui SET ref=?,consent=? WHERE delivery=?",
                   (ref,dumps(result),row["delivery"]))
    else:
        require(user["role"]=="R17" and row["consent"] and not row["assignment"])
        approval=json.loads(row["consent"])
        require(approval["id"]==body["parent"] and not acl.same_employee(db,user["name"],approval["actor"]))
        for key in approval["grants"]:
            acl.policy(db,user,dict(action="apply",id=key))
        result=dict(id=token_hex(16),actor=user["name"],parent=approval["id"],at=followup.utc())
        db.execute("UPDATE supply_intake_ui SET assignment=? WHERE delivery=?",(dumps(result),row["delivery"]))
    return result


def index(db,ws,user):
    name=user["name"]
    role=user["role"]
    require(role in (*READERS, "R17"))
    manager=name==ws.project+"-R05-Access" and role=="R05"
    operator=role=="R17"
    sources=[]
    if role=="R03" and name==ws.project+"-R03":
        for entry,_ in acl.visible(db,user,"reconcile"):
            if json.loads(entry["area"])["object_type"]!="inspection":
                continue
            try:
                report=correction_route.previous(db,user,entry["ref"])
            except PermissionError:
                continue
            if not db.execute("SELECT 1 FROM supply_intake_ui WHERE previous=?",(entry["ref"],)).fetchone():
                sources.append(dict(ref=entry["ref"],at=report["at"],project=report["project"]))
    items=[]
    for row in db.execute("SELECT * FROM supply_intake_ui ORDER BY delivery DESC"):
        receipt=json.loads(row["receipt"])
        item=dict(delivery=row["delivery"],project=ws.project,receipt=receipt)
        if operator or manager:
            if operator and not row["consent"]:
                continue
            item["roster"]=roster(ws.project)
            if row["consent"]:
                item["consent"]=json.loads(row["consent"])
            if row["assignment"]:
                item["assignment"]=json.loads(row["assignment"])
            item["next"]=("approveAccess" if manager and not row["consent"] else
                          "applyAccess" if operator and not row["assignment"] else None)
        elif not row["assignment"]:
            if role!="R03" or name!=receipt["event"]["actor"]:
                continue
            item["next"]=None
        else:
            ref=row["ref"]
            if not next(acl.visible(db,user,READERS[role],ref),None):
                continue
            steps=[s for step in CHAIN if (s:=followup.current(db,ref,"supply",step))]
            if role=="R13" and len(steps)!=len(CHAIN):
                continue
            future=CHAIN[len(steps)] if len(steps)<len(CHAIN) else "export"
            item.update(ref=ref,steps=steps,next=None)
            if next(acl.visible(db,user,future,ref),None) and (
                    future==READERS[role] or role=="R05" and future=="release"):
                item["next"]=future
                item["parent"]=steps[-1]["id"] if steps else row["previous"]
            if steps:
                report=db.execute("SELECT report FROM supply_review WHERE ref=?",(ref,)).fetchone()[0]
                require(digest(report.encode())==steps[-1]["evidence"])
                item["report"]=json.loads(report)
        items.append(item)
    return dict(items=items,sources=sources)


def dispatch(ws,user,body):
    with ws.store.db(write=body.get("action") in ("approveAccess","applyAccess")) as db:
        acl.validate_actor(db,user)
        if body.get("action")=="list":
            return index(db,ws,user)
        if body.get("action") in ("approveAccess","applyAccess"):
            row=db.execute("SELECT * FROM supply_intake_ui WHERE delivery=?",(body["delivery"],)).fetchone()
            require(row)
            return manage(db,ws,user,row,body)
        if body.get("action")=="document":
            require(user["role"] in READERS and user["role"]!="R13")
            ref=body["ref"]
            row=followup._object(db,user,ref,READERS[user["role"]],"supply")
            report=db.execute("SELECT report FROM supply_review WHERE ref=?",(ref,)).fetchone()
            require(report)
            doc=next((d for r in json.loads(report[0])["rows"] if r["row"]==body["row"]
                      for d in r["documents"] if d["kind"]==body["kind"] and d["sha256"]==body["sha256"]),None)
            require(doc)
            data=original_files(db,row["delivery"])["contracts/"+doc["file"]]
            require(digest(data)==doc["sha256"])
            from base64 import b64encode
            return dict(content=b64encode(data).decode(),name=body["row"]+"-"+body["kind"]+".pdf")
    require(body.get("action")=="submit")
    return submit(ws,user,body)
