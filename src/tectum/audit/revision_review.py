"""Atomic, named decisions on a single immutable source revision."""
from datetime import datetime, timezone
import json
from secrets import token_hex

from .assignments import dumps, require, visible

TRANSITIONS = {
    "prepare": ({"registered"}, "prepared"),
    "technical_decision": ({"prepared"}, "substantiated"),
    "review": ({"registered", "substantiated"}, "reviewed"),
    "approve": ({"reviewed"}, "approved"),
    "release": ({"approved"}, "issued"),
    "accept": ({"issued"}, "accepted"),
    "return": ({"prepared", "substantiated", "reviewed", "issued"}, "returned"),
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS source_decision (
        ref TEXT NOT NULL REFERENCES local_object(ref), version INTEGER NOT NULL, body TEXT NOT NULL,
        PRIMARY KEY(ref, version))""")


def history(db, ref):
    return [json.loads(r[0]) for r in db.execute(
        "SELECT body FROM source_decision WHERE ref=? ORDER BY version", (ref,))]


def decide(db, user, request):
    require(set(request) == {"ref", "expected", "action", "reason"} and type(request["expected"]) is int)
    ref, action, reason = (request[key] for key in ("ref", "action", "reason"))
    require(action in TRANSITIONS and isinstance(reason, str) and 0 < len(reason.strip()) <= 2048)
    match = next(visible(db, user, action, ref), None)
    require(match and match[0]["ref"] == ref)
    obj = match[0]
    area = json.loads(obj["area"])
    require(area["object_type"] not in {"inspection", "correction", "findings", "supply", "control_sheet",
                                        "ds_enquiry", "sheet_register", "sheet_row"})
    prior = history(db, ref)
    require(len(prior) == request["expected"])
    old = prior[-1]["status"] if prior else "registered"
    permitted, new = TRANSITIONS[action]
    require(old in permitted)
    if area["object_type"] == "technical":
        from hashlib import sha256
        proof = db.execute("SELECT data FROM verification_file WHERE ref=? AND path='comparison'", (ref,)).fetchone()
        require(proof and area["discipline"] == "ME")
        details = json.loads(proof[0])
        require(details["id"]==area["object_id"] and details["sourceSha256"]==obj["sha"])
        if action == "technical_decision":
            require(user["role"]=="R06" and details["verified"])
    if action == "review" and area["object_type"] in {"submission","technical"}:
        require(old == "substantiated")
    if action == "return":
        require(user["role"] == ("R14" if old == "issued" else "R02"))
    actor = user["name"]
    if action != "prepare":
        require(actor != obj["author"])
    for event in prior:
        if actor == event["actor"]:
            require(action == "release" and event["action"] == "approve")
    event = dict(id=token_hex(16), ref=ref, project=area["project"], object=area["object_id"],
                 revision=area["revision"], sourceSha256=obj["sha"], author=obj["author"],
                 version=len(prior)+1, actor=actor, role=user["role"], reason=reason,
                 at=datetime.now(timezone.utc).isoformat(), action=action, previous=old, status=new)
    if area["object_type"] == "technical":
        event["comparisonSha256"] = sha256(proof[0]).hexdigest()
    db.execute("INSERT INTO source_decision VALUES (?,?,?)", (ref, event["version"], dumps(event)))
    return event

