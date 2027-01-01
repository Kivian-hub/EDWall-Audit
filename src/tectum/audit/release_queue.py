"""Show a named employee only the current, fully rechecked DS or register edition."""
from base64 import b64encode
import json

from . import assignments as acl, followup as flow, release_basis
from .assignments import require
from .register_inspection import ROOT, digest, table

READ = {"R11":"submit", "R06":"technical_decision", "R03":"reconcile", "R02":"review",
        "R05":"approve", "R13":"export"}
STAGES = {"submit":"R11", "technical":"R06", "reconcile":"R03", "review":"R02",
          "approve":"R05", "release":"R05"}


def plan(target):
    require(target in ("A","B","Registry"))
    return list(STAGES)[2:] if target=="Registry" else list(STAGES)


def advance(target, steps, role):
    chain = plan(target)
    require(steps==chain[:len(steps)])
    if len(steps)==len(chain):
        return None
    step = chain[len(steps)]
    if STAGES[step]==role:
        return step
    return None


def visible_to(project, name, role, target, steps):
    if role=="R11":
        return target in ("A","B") and name==project+"-R11-"+target
    if role not in READ or name!=project+"-"+role:
        return False
    if role=="R06":
        return target in ("A","B") and "submit" in steps
    if role=="R13":
        return steps==plan(target)
    return target=="Registry" or "submit" in steps


def catalog(db,user,project):
    role=user["role"]
    require(role in READ)
    cards=[]
    for obj,_ in acl.visible(db,user,READ[role]):
        if json.loads(obj["area"])["object_type"]!="correction":
            continue
        ref=obj["ref"]
        record=db.execute("SELECT data FROM reinspection WHERE ref=?",(ref,)).fetchone()
        if not record:
            continue
        data=json.loads(record[0])
        if data["blocked"] or data.get("partial") or data.get("held"):
            continue
        require(data["project"]==project and data["ref"]==ref)
        if not flow.all_reviewed(db,ref,data["batches"]):
            continue
        for target in ("A","B","Registry"):
            history=[json.loads(v[0]) for v in db.execute(
                "SELECT body FROM verification_event WHERE ref=? AND target=? ORDER BY rowid",(ref,target))]
            steps=[e["action"] for e in history]
            if not visible_to(project,user["name"],role,target,steps):
                continue
            task=advance(target,steps,role)
            if task=="release" and not next(acl.visible(db,user,"release",ref),None):
                task=None
            package=data["packages"].get(target)
            proposed=[]
            blocked=False
            if task=="technical" or (task and task!="submit") or steps==plan(target):
                try:
                    if task=="technical":
                        proposed=release_basis.resolutions(db,data,target)
                    else:
                        release_basis.verified(db,data,target)
                except PermissionError:
                    task=None
                    blocked=True
            files=package["hashes"] if package else {
                name[len(ROOT):]:pin for name,pin in data["hashes"].items() if name.startswith(ROOT)}
            export=not blocked and steps==plan(target) and bool(next(acl.visible(db,user,"export",ref),None))
            cards.append(dict(ref=ref,project=project,revision=data["revision"],target=target,history=history,
                next=task,parent=history[-1]["id"] if history else ref,export=export,
                package=package["package"] if package else project+"-Registry-"+data["revision"],
                files=files,technical=package["technical"] if package else [],proposed=proposed,blocked=blocked,
                counts=package["counts"] if package else {},items=data["items"],batches=data["batches"]))
    return cards


def dispatch(db,user,project,body):
    acl.validate_actor(db,user)
    cards=catalog(db,user,project)
    if body=={"action":"catalog"}:
        return cards
    require(set(body)=={"action","ref","target","name","sha256"} and body["action"]=="readRegister")
    card=next((r for r in cards if r["ref"]==body["ref"] and r["target"]==body["target"]),None)
    name=body["name"]
    require(card and name in card["files"] and card["files"][name]==body["sha256"])
    if card["target"]=="Registry":
        obj=flow._object(db,user,card["ref"],READ[user["role"]],"correction")
        row=db.execute("""SELECT b.bytes FROM membership m JOIN source s ON m.source_id=s.id
                           JOIN original b ON b.id=s.blob_id WHERE m.delivery_id=? AND s.path=?""",
                       (obj["delivery"], ROOT+name)).fetchone()
    else:
        row=db.execute("SELECT data FROM verification_file WHERE ref=? AND path=?",
                       (card["ref"], "DS/"+card["target"]+"/"+name)).fetchone()
    require(row and digest(row[0])==body["sha256"])
    values=table(row[0])
    return dict(filename=name, count=len(values), preview=values[:25], content=b64encode(row[0]).decode())
