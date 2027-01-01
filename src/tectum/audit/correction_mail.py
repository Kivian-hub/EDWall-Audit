"""The author sees only revisions routed to their own original assignment."""
import json
from . import assignments as acl, followup as flow
from .assignments import require
from .correction_route import operation


def steps(db,user,ws):
    permitted={r["ref"]:json.loads(r["area"])["object_id"] for r,_ in acl.visible(db,user,"card")
               if json.loads(r["area"])["object_type"]=="findings"}
    actor=user["name"]
    if not permitted:
        return []
    rows=[]
    for record in db.execute("""SELECT r.delivery,r.ref,r.revision,j.data FROM return_delivery r
                                JOIN reinspection j ON j.ref=r.ref WHERE r.applied IS NOT NULL ORDER BY r.delivery DESC"""):
        ref=record["ref"]
        data=json.loads(record["data"])
        require(data["project"]==ws.project)
        if data["blocked"]:
            for problem in data["problems"]:
                issue=problem["id"]
                if permitted.get(problem["assignment"])!=problem["batch"] or actor not in (problem["issuer"],problem["recipient"]):
                    continue
                sent=flow.current(db,ref,issue,"return")
                received=flow.current(db,ref,issue,"receive")
                if not sent and problem["issuer"]!=actor:
                    continue
                move=None
                if problem["issuer"]==actor and not sent:
                    move=("return",problem["parent"])
                elif problem["recipient"]==actor and sent and not received:
                    move=("receive",sent["id"])
                rows.append(dict(ref=ref,target=issue,revision=data["revision"],blocked=True,
                    issuer=problem["issuer"],recipient=problem["recipient"],items=[problem],
                    sent=sent,receipt=received,move=move))
            continue
        for batch in sorted(set(permitted.values()).intersection(data["targets"])):
            record=db.execute("SELECT body FROM verification_item WHERE ref=? AND batch=?",(ref,batch)).fetchone()
            if not record:
                continue
            item=json.loads(record[0])
            if actor not in (item["issuer"],item["recipient"]) or permitted.get(item["ref"])!=batch:
                continue
            received=db.execute("SELECT receipt FROM received_findings WHERE batch=? AND actor=?",
                                (batch,item["recipient"])).fetchone()
            require(received and json.loads(received[0])["parent"]==item["parent"])
            answer=flow.current(db,ref,batch,"answer")
            check=flow.current(db,ref,batch,"recheck")
            move=operation(item,actor,answer,check)
            if not answer and actor!=item["recipient"]:
                continue
            rows.append(dict(ref=ref,target=batch,revision=data["revision"],blocked=False,issuer=item["issuer"],
                             recipient=item["recipient"],items=item["items"],sent=answer,receipt=check,move=move,
                             original=item["parent"],read=json.loads(received[0])["id"]))
    return rows


def mailbox(db,user,ws,body):
    op=body.get("action")
    require(op in ("inbox","move"))
    rows=steps(db,user,ws)
    if op=="inbox":
        return rows
    require(set(body)=={"action","selection","step"} and body["step"] in ("return","receive","answer","recheck"))
    choices=body["selection"]
    require(isinstance(choices,list) and 0<len(choices)<=1000)
    allowed={(r["ref"],r["target"]):r for r in rows if r["move"]}
    events=[]
    for pair in choices:
        require(set(pair)=={"ref","target","parent"})
        selected=allowed.pop((pair["ref"],pair["target"]),None)
        require(selected and selected["move"]==(body["step"],pair["parent"]) and
                not acl.same_employee(db,selected["issuer"],selected["recipient"]))
        events.append(flow.act(db,user,ws.project,dict(action=body["step"],**pair)))
    return events
