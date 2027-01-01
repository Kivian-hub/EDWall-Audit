"""Addressed passport corrections from Contracts and the receiving organization."""
import json
import logging
import threading
from collections import defaultdict

from .assignments import require, dumps
from . import pdf_inbox
from .followup import _object, current, event, utc
from .register_inspection import digest, original_files, table, unique, supplier, norm, model_records


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS supply_review (
        ref TEXT PRIMARY KEY, previous TEXT NOT NULL, actor TEXT NOT NULL, report TEXT NOT NULL)""")


def read_documents(files, names):
    """Isolate a failing PDF without dropping it or substituting a cached reading."""
    try:
        documents = [files["contracts/"+n] for n in names]
        result = pdf_inbox.analyze(pdf_inbox.browser(), b"", b"", {}, threading.Event(), documents=documents)
        require(len(result)==len(documents))
        return dict(zip(names, result))
    except ValueError as error:
        if str(error)!="INVALID_PDF_REVIEW":
            raise
        if len(names)==1:
            logging.getLogger(__name__).error("Unreadable supply PDF %s",digest(documents[0]))
            raise
        half=len(names)//2
        logging.getLogger(__name__).warning("Reading %d supply PDFs again as two batches",len(names))
        return read_documents(files,names[:half]) | read_documents(files,names[half:])


def collect(files, project, inputs):
    def data(name):
        return json.loads(files[name].decode("utf-8-sig"))
    for folder in ("contracts","handover"):
        prefix=folder+"/"
        for line in files[prefix+"SHA256SUMS.txt"].decode("utf-8-sig").splitlines():
            h,n=line.split(None,1)
            require(digest(files[prefix+n.strip().replace(chr(92),"/")])==h)
    supply=data("contracts/supply.json")
    transfer=data("contracts/Supply/transfer.json")
    requests=data("contracts/returns.json")
    original=digest(files["Supply.xlsx"])
    require(transfer["project"]==project and transfer["training"] is True and transfer["rows"]==supply and
            transfer["sourceSha256"]==original and transfer["supplySha256"]==digest(files["contracts/supply.json"]))
    for key,role in [("refer","R13"),("referKey","R15")]:
        r=requests[key]
        require(r==data("handover/"+key+".json") and r["actor"]==project+"-"+role and r["training"] and
                r["subject"]["project"]==project and r["action"]==key and r["sourceSha256"]==original)
    events=unique(data("contracts/events.json"),"id")
    eam=unique(transfer["eam"],"row")
    refs=unique(requests["refer"]["rows"],"rowId")
    require(len(refs)==32 and len(requests["referKey"]["rows"])==1)
    key=requests["referKey"]["rows"][0]
    fix=transfer["resolution"]
    require(fix["actor"]==project+"-R15" and fix["rejected"]==key["reported"] and
            fix["accepted"]==key["expected"] and fix["accepted"]!=fix["rejected"])
    design=json.loads(inputs["CAD/design.json"].decode("utf-8-sig"))
    objects=unique(design["objects"],"id")
    require(len(supply)==len(eam)==48 and {x["row"] for x in supply}==set(eam)==
            {project+f"-S{i:03}" for i in range(1,49)})
    for field in ("objectId","equipment","tag","serial","globalId","asset"):
        unique(supply,field)
    docnames=[]
    for x in supply:
        for label in ("passport","operating","asBuilt"):
            label_path=x[label]
            require(label_path.startswith("Supply/"+x["supplier"]+"/"+x["row"].split("-")[-1]+"/"))
            f=files["contracts/"+label_path]
            require(digest(f)==x[label+"Sha256"])
            docnames.append(label_path)
    require(len(set(docnames))==144)
    pages={}
    for start in range(0,len(docnames),36):
        pages.update(read_documents(files,docnames[start:start+36]))
    issues=defaultdict(list)
    for line in table(inputs["11_Roles/History/IssueState.csv"]):
        if line["Срез"]=="2026-11-30" and line["Статус"]=="Открыто":
            issues[line["ID"]].append(line)
    ds={name:table(inputs["11_Roles/DS/2026-11-30/"+name+".csv"]) for name in ("DocTag","DocDoc","TagTag")}
    model=model_records(inputs["07_3D/"+project+".ifc"],project)
    result=[]
    for x in supply:
        uid=x["objectId"]
        row=x["row"]
        obj=objects[uid]
        expected=project+"-R10"+("" if x["supplier"]=="V01" else "-"+x["supplier"])
        site=project+"-R12"+("" if obj["module"]=="M01" else "-"+obj["module"])
        engineer=project+"-R06"+("" if obj["disc"]=="ME" else "-"+obj["disc"])
        require(x["project"]==project and x["training"] and x["revision"]=="02" and
                x["tag"]==obj["tag"]==model[uid]["tag"] and x["equipment"]==obj["eq"]==x["eq"] and
                x["serial"]==list(obj["eqattrs"].values())[2] and x["order"]==list(obj["eqattrs"].values())[6] and
                x["globalId"]==model[uid]["guid"] and obj["module"]==x["module"] and
                x["tagClass"]==obj["class_id"] and x["equipmentClass"]==obj["eqclass"] and
                x["author"]==expected and x["inspector"]==site and x["engineer"]==engineer and
                x["approval"]["actor"]==engineer and x["approval"]["discipline"]==obj["disc"] and
                x["confirmed"] and x["asBuiltConfirmed"] and x["page"]==1 and x["sourceSha256"]==original)
        require(x["characteristics"] and all(str(obj["attrs"][k])==str(v) for k,v in x["characteristics"].items()))
        require(all(x[k]==eam[row][k] for k in ("row","objectId","equipment","tag","asset","serial","model")))
        history={k:events[n] for k,n in x["events"].items()}
        require(all(v["action"]==k and v["details"]["row"]==row and v["details"]["beforeSha256"]==original
                    for k,v in history.items()))
        req=history["request"]
        require(req["actor"]==project+"-R09" and history["vendor"]["actor"]==expected and
                history["site"]["actor"]==site and history["engineering"]["actor"]==engineer and
                history["engineering"]["id"]==x["approval"]["eventId"] and
                history["recheck"]["actor"] not in (expected,site,engineer) and
                history["recheck"]["details"]["result"]=="ready-for-contract-review")
        for step in ("vendor","site"):
            require(history[step]["details"]["replyTo"]==req["id"])
        if row in refs:
            require(requests["refer"]["id"] in req["details"]["external"] and refs[row]["objectId"]==uid)
        if row==key["rowId"]:
            require(key["objectId"]==uid and x["asset"]==key["expected"])
        docs=[]
        relations=[]
        for label in ("passport","operating","asBuilt"):
            name=x[label]
            h=x[label+"Sha256"]
            require(history["site" if label=="asBuilt" else "vendor"]["details"]["after"][name]==h)
            require(len(pages[name])==1)
            text=norm(pages[name][0])
            require(all(str(x[k]) in text for k in ("tag","row","objectId","equipment","serial","order","contract","supplier")))
            if label=="asBuilt":
                require(x["globalId"] in text)
            docs.append(dict(file=name,sha256=h,page=1,kind=label))
            relations.append(dict(kind="DocTag",source=name,target=uid,sha256=h,page=1,status="verified"))
        relations.append(dict(kind="Equipment",source=uid,target=x["equipment"],serial=x["serial"],status="verified"))
        for kind,records in ds.items():
            for link in records:
                if link.get("ID")==uid or x["tag"] in (link.get("Откуда"),link.get("Куда")):
                    relations.append(dict(kind=kind,source=link,scope="2026-11-30",status="historical"))
        critical=[]
        for issue in issues.get(uid,[]):
            critical.append(dict(id=issue["Вопрос"],before=issue,scope=row,reason=issue["Нарушение"],
                status="verified",proof=dict(documents=docs,checks=x["events"],uniqueKey=[uid,x["equipment"],x["serial"],x["order"]])))
        result.append(dict(row=row,objectId=uid,tag=x["tag"],equipment=x["equipment"],serial=x["serial"],
             supplier=x["supplier"],document=x["passport"],documentSha256=x["passportSha256"],page=1,
             globalId=x["globalId"],documents=docs,relations=relations,criticalIssues=critical,
             source=dict(supplySha256=transfer["supplySha256"],original=original,request=req["id"]),
             history=dict(returns=[v["id"] for v in requests.values() if row in {e["rowId"] for e in v["rows"]}],
                          events=x["events"],approval=x["approval"],corrections=x["history"])))
    return dict(training=True,project=project,edition="02",supplySha256=transfer["supplySha256"],rows=result,
                criticalIssues=[i for r in result for i in r["criticalIssues"]],
                relations=[i for r in result for i in r["relations"]])


def intake(store, user, project, body):
    require(set(body)=={"action","ref","previous"} and user["role"]=="R03")
    ref, old=body["ref"],body["previous"]
    with store.db() as db:
        obj=_object(db,user,ref,"reconcile","supply")
        earlier=_object(db,user,old,"reconcile","inspection")
        require(db.execute("SELECT 1 FROM inspection WHERE ref=?",(old,)).fetchone())
        inputs=original_files(db,earlier["delivery"])
        files=original_files(db,obj["delivery"])
    result=collect(files,project,inputs)
    with store.db(write=True) as db:
        _object(db,user,ref,"reconcile","supply")
        require(not current(db,ref,"supply","reconcile"))
        db.execute("INSERT INTO supply_review VALUES(?,?,?,?)",(ref,old,user["name"],dumps(result)))
        return event(db,user,ref,"supply","reconcile",parent=old,project=project,count=len(result["rows"]),
                     evidence=digest(dumps(result).encode()),status="checked")


def decide(db,user,project,body):
    action=body["action"]
    require(action in ("review","approve","release","export"))
    ref=body["ref"]
    role={"review":"R02","approve":"R05","release":"R05","export":"R13"}[action]
    require(user["role"]==role)
    _object(db,user,ref,action,"supply")
    record=db.execute("SELECT report FROM supply_review WHERE ref=?",(ref,)).fetchone()
    require(record)
    report=json.loads(record[0])
    require(report["project"]==project)
    prior={"review":"reconcile","approve":"review","release":"approve","export":"release"}[action]
    previous=current(db,ref,"supply",prior)
    require(previous and previous["id"]==body["parent"] and previous["evidence"]==digest(record[0].encode()))
    if action=="export":
        steps=[current(db,ref,"supply",key) for key in ("reconcile","review","approve","release")]
        report["history"]=steps
        for row in report["rows"]:
            row.update(status="accepted",decision=previous["id"]+"-"+row["row"],actor=previous["actor"],at=previous["at"])
        report["acceptedByCustomer"]=False
        projection=dict(schema="edwall.audit.accepted-supply/1",training=True,projectCode=project,
            sourceSha256=report["supplySha256"],complete=True,excluded=[],items=[
            dict(id=r["objectId"],line=r["row"],tag=r["tag"],equipment=r["equipment"],serial=r["serial"],
                 documents=r["documents"],relations=r["relations"],decisionId=r["decision"],
                 evidenceSha256=digest(dumps(r).encode())) for r in report["rows"]])
        return {"decisions.json":report,"supply.json":projection}
    require(not current(db,ref,"supply",action) and ((action=="release")==(user["name"]==previous["actor"])))
    return event(db,user,ref,"supply",action,parent=previous["id"],evidence=previous["evidence"],project=project,
                 count=48,status={"approve":"approved","review":"verified","release":"issued"}[action])
