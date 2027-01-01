"""Addressed returns for previously issued, locally pinned Audit field decisions."""
from datetime import datetime
import json

from .e16_review import PAYLOAD, decode
from .server import digest, encode


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS audit_return_target (
        pin TEXT PRIMARY KEY, review TEXT NOT NULL REFERENCES e16_review(id),
        companion_sha TEXT NOT NULL, target TEXT NOT NULL)""")


def require(condition):
    if not condition:
        raise ValueError("RETURN_TARGET_MISMATCH")


def bind(db, raw, expected, project, scope, training):
    """Local administration only. Never derive the trust pin from a return request."""
    require(digest(raw) == expected)
    info = json.loads(raw)
    require(info["schema"] == "edwall.audit.field-evidence/1" and info["purpose"] == "E16"
            and info["recipient"] == "Handover" and info["reference"]["projectId"] == project)
    decision = info["decision"]
    review = decision["observationsPin"]["manifestSha256"]
    row = db.execute("SELECT record,inputs,decision,release FROM e16_review WHERE id=?", (review,)).fetchone()
    require(row and row["release"] and json.loads(row["release"]) == info["reference"]
            and decision == json.loads(row["decision"]) and decision["outcome"] == "publish")
    record = json.loads(row["record"])
    require(record["synthetic"] is training and record["scope"] == scope
            and info["binding"]["projectCode"] == info["projectCode"]
            and record["standardPin"] == info["binding"]["e04"])
    parents = json.loads(row["inputs"])
    manifest, files = decode(parents["E11"])
    require(digest(manifest) == review)
    original = json.loads(files[PAYLOAD])
    accepted = [original["observations"][index] for index in decision["approved"]]
    fields = {}
    for entry in info["fields"]:
        prop = entry["propertyId"]
        matches = [r for r in accepted if r.get("propertyId") == prop and r["objectId"] == info["objectId"]
                   and r["classId"] == info["classId"]]
        require(len(matches) == 1 and prop not in fields)
        value = matches[0]
        evidence = value["evidence"]
        path, _, page = evidence["locator"].partition("#page=")
        require(evidence["fileSha256"] == entry["sha256"] == digest(files[path])
                and type(entry["page"]) is int and page == str(entry["page"])
                and value["status"] == "checked" and value["value"] == entry["value"]
                and value["unit"] == entry["unit"])
        fields[prop] = dict(owner="Audit", projectCode=info["projectCode"], parent=info["reference"],
                            decisionId=decision["id"], objectId=info["objectId"], objectRevision=info["objectRevision"],
                            classId=info["classId"], tag=info["tag"], propertyId=prop, slot=entry["slot"],
                            document=entry["document"], edition=entry["revision"], page=entry["page"],
                            sha256=entry["sha256"])
    require(fields and len(fields) == len(accepted))
    pin = info["reference"]["manifestSha256"]
    target = encode(dict(standard=record["standardPin"], fields=fields))
    existing = db.execute("SELECT review,companion_sha,target FROM audit_return_target WHERE pin=?", (pin,)).fetchone()
    if existing:
        require(tuple(existing) == (review, expected, target))
    else:
        db.execute("INSERT INTO audit_return_target VALUES(?,?,?,?)", (pin, review, expected, target))
    return pin


def lookup(db, pin):
    row = db.execute("""SELECT t.target,r.release FROM audit_return_target t
                        JOIN e16_review r ON r.id=t.review WHERE t.pin=?""", (pin,)).fetchone()
    require(row and json.loads(row["release"])["manifestSha256"] == pin)
    return json.loads(row["target"])


def review_request(item, resolve):
    from tectum.contracts.validation import parse
    _, files = decode(item.envelope)
    require(set(files) == {PAYLOAD, "data/detail.json"} and len(item.manifest["inputs"]) == 1)
    parent = item.manifest["inputs"][0]
    detail = parse(files["data/detail.json"])
    target = resolve(parent["manifestSha256"])
    expected = target["fields"][detail["propertyId"]]
    require(parent == expected["parent"] and type(detail["page"]) is int
            and detail == dict(expected, dueAt=detail["dueAt"]))
    deadline = datetime.fromisoformat(detail["dueAt"].replace("Z", "+00:00"))
    created = datetime.fromisoformat(item.manifest["createdAt"].replace("Z", "+00:00"))
    require(deadline.tzinfo and created.tzinfo and deadline > created)
    body = item.payload
    require(set(body) == {"actorId", "reason", "subjectId", "status"} and body["status"] == "open"
            and body["subjectId"] == expected["objectId"]
            and all(isinstance(body[k], str) and body[k].strip() for k in ("actorId", "reason")))
    # The external actor and due date describe a request. Neither confers permissions.
    return target["standard"]["manifestSha256"], dict(
        rows=1, subjectId=expected["objectId"], propertyId=expected["propertyId"],
        sourceStatus=body["status"], dueAt=detail["dueAt"], decisionId=expected["decisionId"],
        releaseId=parent["packageId"], releaseRevision=parent["revision"], releaseSha256=parent["manifestSha256"])

