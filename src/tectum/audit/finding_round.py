"""Named findings on immutable, locally assigned submissions."""
from hashlib import sha256
import json
import re
from datetime import datetime, timezone
from secrets import token_hex

from .assignments import attachment, dumps, require, visible

RIGHTS = {
    "R02": {"issue", "recheck"}, "R03": {"issue", "recheck"},
    "R04": {"issue", "recheck"}, "R01": {"answer"}, "R10": {"answer"},
    "R12": {"answer"}, "R11": {"answer"}, "R05": {"release_round"},
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS finding_round (
        batch TEXT NOT NULL, sequence INTEGER NOT NULL, event TEXT NOT NULL UNIQUE,
        ref TEXT NOT NULL REFERENCES local_object(ref), body TEXT NOT NULL,
        PRIMARY KEY(batch,sequence))""")


def _packet(db, user, ref, action):
    require(isinstance(ref, str))
    selected = next(visible(db, user, action, ref), None)
    require(selected)
    obj = selected[0]
    area = json.loads(obj["area"])
    require(area["object_type"] == "findings")
    raw = attachment(db, user, ref)
    require(len(raw) <= 16 * 1024 * 1024)
    try:
        packet = json.loads(raw.decode("utf-8-sig"))
    except ValueError:
        raise PermissionError("ACCESS_DENIED") from None
    require(isinstance(packet, dict) and packet.get("batch") == area["object_id"]
            and packet.get("project") == area["project"])
    return obj, packet


def _items(db, obj, packet, project, action, *, inspected=False):
    fields = {"id", "location", "source", "sha256"}
    if action == "issue":
        fields.update(("object", "rule", "field", "observed", "expected"))
    else:
        fields.update(("value", "reason"))
        if action == "recheck":
            fields.add("outcome")
    items = packet.get("items")
    require(isinstance(items, list) and 0 < len(items) <= 10000)
    files = dict(db.execute("""SELECT s.path,b.sha FROM membership m JOIN source s ON m.source_id=s.id
        JOIN original b ON b.id=s.blob_id WHERE m.delivery_id=? AND m.logical_id<>?""",
                            (obj["delivery"], obj["source"])))
    result = {}
    for item in items:
        require(isinstance(item, dict) and set(item) == fields and all(
            isinstance(v, str) and len(v) <= 4096 and (v.strip() or k in {"observed", "value", "expected"})
            for k, v in item.items()))
        key = item["id"]
        require(key.startswith(project + "-") and key not in result and
                (inspected or files.get(item["source"]) == item["sha256"]))
        result[key] = item
    return result


def record(db, user, project, body):
    require(set(body) == {"action", "ref", "parent"} and isinstance(body["action"], str))
    actor, role, action = user["name"], user["role"], body["action"]
    # Answers, verification and release require a new immutable submission.
    # The standalone round endpoint can only issue an Audit-computed finding.
    require(action == "issue")
    require(action in RIGHTS.get(role, set()))
    obj, packet = _packet(db, user, body["ref"], action)
    batch = packet["batch"]
    require(batch.startswith(project + "-") and packet["project"] == project)
    events = [json.loads(r[0]) for r in db.execute(
        "SELECT body FROM finding_round WHERE batch=? ORDER BY sequence", (batch,))]
    prev = events[-1] if events else None
    require(body["parent"] == (prev["id"] if prev else None))
    require(not prev and set(packet) == {"project", "batch", "issuer", "recipient", "items"})
    require(packet["issuer"] == role and actor == obj["author"])
    recipient = packet["recipient"]
    require(isinstance(recipient, str) and re.fullmatch(r"R(?:01|10|11|12)(?:-[A-Za-z0-9]+){0,2}", recipient))
    target = project + "-" + recipient
    require(db.execute("SELECT 1 FROM web_account WHERE name=? AND role=? AND scope=?",
                       (target, recipient[:3], user["scope"])).fetchone())
    baseline = db.execute("SELECT sha,scope FROM inspection_assignment WHERE batch=?", (batch,)).fetchone()
    require(baseline and baseline[0] == sha256(dumps(packet).encode()).hexdigest() and baseline[1] == recipient)
    current = _items(db, obj, packet, project, action, inspected=True)
    status = "returned"
    event = dict(project=project, batch=batch, id=token_hex(16), parent=body["parent"],
                 action=action, status=status, ref=body["ref"], actor=actor, role=role,
                 at=datetime.now(timezone.utc).isoformat(), recipient=target,
                 sourceSha256=obj["sha"], items=sorted(current))
    db.execute("INSERT INTO finding_round VALUES(?,?,?,?,?)",
               (batch, len(events)+1, event["id"], event["ref"], dumps(event)))
    return event
