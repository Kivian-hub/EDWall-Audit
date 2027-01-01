"""Decisions over a locally registered immutable set of findings, scoped to one edition."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from secrets import token_hex

from .assignments import require, visible, dumps


# Each route grants one operation on the registration. Reading the evidence
# requires a separate field or attachment grant.
ROUTES = {
    "duplicate": (("R10", "reply"), ("R03", "reconcile"), ("R05", "approve")),
    "addressed_return": (("R03", "reconcile"),),
    "relation_set": (("R03", "reconcile"), ("R06", "technical_decision"), ("R05", "approve")),
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS evidence_decision (
        ref TEXT NOT NULL REFERENCES local_object(ref), step INTEGER NOT NULL,
        body TEXT NOT NULL, PRIMARY KEY(ref, step))""")


def decisions(db, ref):
    return [json.loads(row[0]) for row in db.execute(
        "SELECT body FROM evidence_decision WHERE ref=? ORDER BY step", (ref,))]


def decide(db, user, project, body):
    require(set(body) == {"ref", "project", "sha256", "operation", "previous", "reason"}
            and body["project"] == project and isinstance(body["ref"], str)
            and isinstance(body["reason"], str) and 0 < len(body["reason"].strip()) <= 2048
            and isinstance(body["operation"], str))
    ref, operation = body["ref"], body["operation"]
    match = next(visible(db, user, operation, ref), None)
    require(match and match[0]["ref"] == ref)
    source = match[0]
    area = json.loads(source["area"])
    route = ROUTES.get(area["object_type"])
    require(route and area["project"] == project and area["status"] == "checked"
            and source["sha"] == body["sha256"])
    original = db.execute("SELECT bytes FROM original WHERE id=?", (source["blob"],)).fetchone()[0]
    require(sha256(original).hexdigest() == source["sha"])
    record = json.loads(original)
    require(record["schema"] == "edwall.audit.check/1" and record["training"] is True
            and record["projectCode"] == project and record["ds"] == area["package"]
            and record["edition"] == area["revision"] and record["id"] == area["object_id"]
            and record["kind"] == area["object_type"] and record["passed"] is True)
    prior = decisions(db, ref)
    for step, (role, verb) in enumerate(route):
        if (role, verb) != (user["role"], operation):
            continue
        require(body["previous"] == (prior[step-1]["id"] if step and len(prior) >= step else None))
        if step < len(prior):
            saved = prior[step]
            require(saved["actor"] == user["name"] and saved["reason"] == body["reason"])
            return saved
        require(step == len(prior) and source["author"] != user["name"]
                and all(item["actor"] != user["name"] for item in prior))
        event = dict(id=token_hex(16), actor=user["name"], role=role, operation=operation,
                     projectCode=project, ds=area["package"], edition=area["revision"],
                     caseId=area["object_id"], evidenceSha256=source["sha"], previous=body["previous"],
                     reason=body["reason"], at=datetime.now(timezone.utc).isoformat(), training=True)
        db.execute("INSERT INTO evidence_decision VALUES(?,?,?)", (ref, step, dumps(event)))
        return event
    raise PermissionError("ACCESS_DENIED")

