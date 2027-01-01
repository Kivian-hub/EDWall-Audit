"""Route exact issued sheet references between the reviewer and named recipients."""
import json
from . import assignments as acl, sheet_review as sheets, register_upload
from .assignments import dumps, require
from .followup import current, utc, _object


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS reference_assignment(
        registry TEXT PRIMARY KEY, supply TEXT NOT NULL, delivery INTEGER NOT NULL,
        actor TEXT NOT NULL, root TEXT, consent TEXT, applied TEXT, routing TEXT, distributed TEXT)""")


def recipients(site,rows,dependent):
    first=rows[0]
    require(all(x["row"].startswith(site+"-") and x["row"]==first["row"] for x in rows))
    result={site+"-R02":["review"]}
    for item in rows:
        if not item["moved"]:
            continue
        result[site+"-R09"]=["request","track"]
        if item["kind"]=="passport":
            require(item["author"].startswith(site+"-R10"))
            result[item["author"]]=["reply"]
        else:
            require(item["kind"]=="asBuilt" and item["inspector"].startswith(site+"-R12"))
            result[item["inspector"]]=["record_actual"]
    if dependent:
        result[site+"-R03"]=["return","reconcile"]
        result[site+"-R11-A"]=["submit"]
    return result


def validate_amendment(requested,pages):
    require(requested and pages==",".join(str(x["current"]["page"]) for x in requested))
    return requested


def live(db,site):
    if not all(db.execute("SELECT 1 FROM verification_event WHERE step='release' AND target=?",
                (kind,)).fetchone() for kind in ("supply","Registry")):
        return None,None,None
    left,right=(sheets.latest(db,t) for t in ("supply","Registry"))
    require(left["project"]==right["project"]==site)
    row=db.execute("SELECT * FROM reference_assignment WHERE registry=?",(right["ref"],)).fetchone()
    require(not row or row["supply"]==left["ref"])
    return left,right,row


def register(ws,user,body):
    site=ws.project
    require(user["role"]=="R03" and user["name"]==site+"-R03")
    with ws.store.db() as db:
        a,b,journal=live(db,site)
        require(b and not journal and body==dict(action="register",id=b["id"]))
        _object(db,user,a["ref"],"reconcile","supply")
        _object(db,user,b["ref"],"reconcile","correction")
    data={"Release":("Registry.json",dumps(b).encode())}
    entry=register_upload.register(ws,user,data,"EPC","ALL","01",None,"Links-"+b["id"])["event"]
    with ws.store.db(write=True) as db:
        acl.validate_actor(db,user)
        sheets.active_pair(db,site,a["ref"],b["ref"])
        db.execute("INSERT INTO reference_assignment(registry,supply,delivery,actor) VALUES(?,?,?,?)",
                   (b["ref"],a["ref"],entry["delivery"],user["name"]))
    return entry


def manage(db,ws,user,body):
    site=ws.project
    _,release,j=live(db,site)
    require(j and body==dict(action=body["action"],id=release["id"]))
    step=body["action"]
    grants=[]
    def bind(kind,key,rights,module="Project",contract="C1",disc="Coordination",details=None):
        area=dict(project=site,organization="EPC",contract=contract,discipline=disc,module=module,
                  package="References",revision="01",status="submitted",object_type=kind,object_id=key)
        ref=acl.bind(db,site,ws.scope,j["delivery"],"Release",area,j["actor"],details)
        for actor,ops in rights.items():
            consent=acl.policy(db,user,dict(action="approve",subject=actor,ref=ref,
                 actions=["search","card",*ops],fields=["id","object_type","revision","status"]))
            grants.append(consent["id"])
        return ref
    if step in ("consent","route"):
        require(user["role"]=="R05" and user["name"]==site+"-R05-Access" and
                not acl.same_employee(db,j["actor"],user["name"]))
        if step=="consent":
            require(not j["consent"])
            root=bind("sheet_register","Refs-"+release["id"],{site+"-R02":["review"],
                site+"-R03":["reconcile"],site+"-R05":["approve","release"],
                site+"-R13":["export","check_completeness"]})
            col="consent"
        else:
            require(j["applied"] and not j["routing"])
            root=j["root"]
            report=sheets.stored(db,root)
            for key,items in sheets.grouped(report).items():
                first=items[0]
                rights=recipients(site,items,sheets.dependent(report,key))
                bind("sheet_row",key,rights,first["module"],first["supplier"],first["discipline"],
                     dict(tag=first["tag"],journal=root))
            col="routing"
    else:
        require(user["role"]=="R17" and user["name"]==site+"-R17" and step in ("apply","distribute"))
        source,col=("consent","applied") if step=="apply" else ("routing","distributed")
        require(j[source] and not j[col])
        earlier=json.loads(j[source])
        require(not acl.same_employee(db,user["name"],earlier["actor"]))
        root=j["root"]
        grants=earlier["grants"]
        for g in grants:
            acl.policy(db,user,dict(action="apply",id=g))
    result=dict(actor=user["name"],at=utc(),grants=grants,action=step,ref=root)
    db.execute("UPDATE reference_assignment SET root=?, "+col+"=? WHERE registry=?",
               (root,dumps(result),j["registry"]))
    return result


def tasks(db,user,site):
    a,b,j=live(db,site)
    if not b:
        return []
    role,actor=user["role"],user["name"]
    def admin(name,op):
        return [dict(id=b["id"],action=op,kind="admin",project=site,package=b["package"])] if actor==site+"-"+name else []
    if not j:
        if role!="R03" or not next(acl.visible(db,user,"reconcile",b["ref"]),None):
            return []
        return admin("R03","register")
    if not j["consent"]:
        return admin("R05-Access","consent")
    if not j["applied"]:
        return admin("R17","apply")
    root=j["root"]
    def stage(action,right,op,parent=None,**extra):
        if not next(acl.visible(db,user,right,root),None):
            return []
        return [dict(kind="register",project=site,ref=root,action=action,parent=parent,
                  package=b["package"],evidence=op,**extra)]
    inspection=current(db,root,"sheets","inspect")
    if not inspection:
        return stage("inspect","review",b["id"],supply=a["ref"],registry=b["ref"]) if role=="R02" else []
    if not j["routing"]:
        return admin("R05-Access","route")
    if not j["distributed"]:
        return admin("R17","distribute")
    if role=="R17":
        return []
    report=sheets.stored(db,root)
    cards=[]
    activities=sheets.all_events(db,root)
    trail={(v["target"],v["action"]):v for v in activities}
    groups=sheets.grouped(report)
    for obj,_ in acl.visible(db,user,"card"):
        area=json.loads(obj["area"])
        if area["object_type"]!="sheet_row" or json.loads(obj["body"])["journal"]!=root:
            continue
        ref=obj["ref"]
        key=area["object_id"]
        items=groups[key]
        dependent=sheets.dependent(report,key)
        rights=recipients(site,items,dependent)
        if actor not in rights:
            continue
        moved=[x for x in items if x["moved"]]
        steps=[("R02","issue" if moved else "confirm","review","inspect")]
        if moved:
            steps.append(("R09","send","request","issue"))
            for kind,r,op,side in (("passport","R10","reply","vendor"),("asBuilt","R12","record_actual","site")):
                if any(x["kind"]==kind for x in moved):
                    steps.extend([(r,"get_"+side,op,"send"),(r,"reply_"+side,op,"get_"+side)])
            steps.append(("R09","track","track","send"))
            if dependent:
                steps.extend([("R03","refer_A","return","track"),("R11","get_A","submit","refer_A"),
                              ("R11","reply_A","submit","get_A"),("R03","check_A","reconcile","reply_A")])
            steps.append(("R02","recheck","review","check_A" if dependent else "track"))
        for worker,action,right,prior in steps:
            if (key,action) in trail:
                continue
            if worker==role and next(acl.visible(db,user,right,ref),None):
                previous=inspection if prior=="inspect" else trail[key,prior]
                subset=dependent if action.endswith("_A") else items
                if role in ("R10","R12"):
                    subset=[x for x in items if x["kind"]==("passport" if role=="R10" else "asBuilt")]
                cards.append(dict(kind="row",ref=ref,action=action,parent=previous["id"],row=key,
                    items=subset,project=site,tag=items[0]["tag"],sender=previous["actor"],
                    requested=previous.get("requested",[]),replies=[e["id"] for e in activities if
                      e["target"]==key and e["action"].startswith("reply_")] if role in ("R02","R09") else []))
            break
    if cards or any((k,"confirm") not in trail and (k,"recheck") not in trail for k in groups):
        return cards
    previous=inspection
    for who,op,right in (("R03","match_A","reconcile"),("R02","review","review"),
                         ("R05","approve","approve"),("R05","release","release"),
                         ("R13","receive","check_completeness"),("R13","export","export")):
        if ("sheets",op) not in trail:
            if role!=who:
                return []
            return stage(op,right,previous["evidence"],previous["id"],count=len(report["links"]),
                moved=sum(x["moved"] for x in report["links"]),items=report["dependencies"] if role=="R03"
                else report["links"],sender=previous["actor"])
        previous=trail["sheets",op]
    return []


def dispatch(ws,user,body):
    if body.get("action")=="register":
        return register(ws,user,body)
    with ws.store.db(write=body.get("action")!="list") as db:
        acl.validate_actor(db,user)
        if body=={"action":"list"}:
            return tasks(db,user,ws.project)
        if body.get("action")=="respond":
            require(set(body)=={"action","ref","parent","step","pages"})
            row=next((c for c in tasks(db,user,ws.project) if c["ref"]==body["ref"] and
                      c["action"]==body["step"] and c["parent"]==body["parent"]),None)
            require(row and row["action"].startswith("reply_"))
            amended=validate_amendment(row["requested"],body["pages"])
            return sheets.row_step(db,user,ws.project,dict(action=body["step"],ref=body["ref"],
                          parent=body["parent"],amendment=amended,revision="01"))
        return manage(db,ws,user,body)
