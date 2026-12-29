"""Project-scoped, append-only document references. Never changes engineering decisions."""
from datetime import datetime
import json
import re

from .server import encode, now


SCHEMA = "edwall.document-links.v1"
WIDTH = {"id": 1024, "parent": 1024, "tag": 512, "document": 512, "revision": 512,
         "locator": 512, "author": 512, "fragment": 4096, "note": 4096, "at": 64, "sha256": 64}
FIXED = ("tag", "document", "revision", "origin", "sha256", "page", "fragment", "locator")
FIELDS = set(WIDTH) | {"page", "origin", "module", "action"}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS document_link_event(
        sequence INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, body TEXT NOT NULL,
        recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL)""")


def require(test):
    if not test:
        raise ValueError("INVALID_DOCUMENT_LINKS")


def validate(row, previous):
    require(isinstance(row, dict) and row.keys() == FIELDS)
    for key, size in WIDTH.items():
        value = row[key]
        require(isinstance(value, str) and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", value))
        require(len(value.encode("utf-16-le")) <= 2 * size)
        if key not in ("fragment", "note"):
            require(not re.search(r"[\r\n\t]", value))
    require(all(row[k].strip() for k in ("id", "tag", "document")))
    require(row["sha256"] == "" or re.fullmatch("[a-f0-9]{64}", row["sha256"]))
    require(row["page"] is None or (type(row["page"]) is int and 0 < row["page"] <= 2**53 - 1))
    require(row["module"] in ("Audit", "3D", "Hub", "Handover"))
    require(row["origin"] in ("mention", "manual"))
    if row["at"]:
        require(re.match(r"^\d{4}-\d{2}-\d{2}T", row["at"]))
        try:
            datetime.fromisoformat(row["at"])
        except ValueError:
            raise ValueError("INVALID_DOCUMENT_LINKS") from None
    if row["parent"]:
        prior = previous.get(row["parent"])
        require(prior and row["author"].strip() and row["at"])
        require(all(row[k] == prior[k] for k in FIXED) and row["action"] in ("confirm", "reject", "remove"))
    else:
        require(row["action"] == ("found" if row["origin"] == "mention" else "linked"))


def access(workspace, account, change=None):
    role = account["role"]
    if role not in ("author", "reviewer", "reader") or (change is not None and role == "reader"):
        raise PermissionError("ACCESS_DENIED")
    with workspace.store.db(write=change is not None) as db:
        rows = [json.loads(row[0]) for row in db.execute(
            "SELECT body FROM document_link_event ORDER BY sequence")]
        if change is not None:
            require(isinstance(change, dict) and change.keys() == {"project", "expected", "events"})
            require(change["project"] == workspace.project and type(change["expected"]) is int)
            batch = change["events"]
            require(isinstance(batch, list) and 0 < len(batch) <= 150000)
            offset = change["expected"]
            if offset != len(rows):
                # A dropped response may lead to a replay. No history is ever overwritten.
                if offset < 0 or rows[offset:offset + len(batch)] != batch:
                    raise ValueError("STALE_DOCUMENT_LINKS")
            else:
                require(len(rows) + len(batch) <= 150000)
                previous = {item["id"]: item for item in rows}
                for event in batch:
                    validate(event, previous)
                    require(event["module"] != "3D")
                    require(event["id"] not in previous)
                    previous[event["id"]] = event
                recorded = now()
                db.executemany("INSERT INTO document_link_event(event_id,body,recorded_by,recorded_at) VALUES (?,?,?,?)",
                               ((e["id"], encode(e), account["name"], recorded) for e in batch))
                rows.extend(batch)
        return {"schema": SCHEMA, "project": workspace.project, "events": rows}
