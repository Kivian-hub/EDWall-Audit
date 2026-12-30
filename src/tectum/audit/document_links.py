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
    db.execute("CREATE TABLE IF NOT EXISTS document_edition (issue TEXT PRIMARY KEY, body TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS document_link_event(
        sequence INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, body TEXT NOT NULL,
        recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL)""")


def require(test):
    if not test:
        raise ValueError("INVALID_DOCUMENT_LINKS")


def validate_editions(items):
    require(isinstance(items,list) and len(items)<=150000)
    seen=set()
    for item in items:
        require(isinstance(item,dict) and item.keys()-{"sequence"}=={"document","revision","sha256","publication","at","author","number"})
        if "sequence" in item:
            require(isinstance(item["sequence"],str) and re.fullmatch(r"[1-9][0-9]{0,8}",item["sequence"]))
        for k,v in item.items():
            require(isinstance(v,str) and len(v.encode("utf-16-le"))<=1024 and
                    (k=="revision" or v.strip()) and not re.search(r"[\x00-\x1f\x7f-\x9f]",v))
        require(re.fullmatch("[a-f0-9]{64}",item["sha256"]))
        datetime.fromisoformat(item["at"].replace("Z","+00:00"))
        key=tuple(item[k] for k in ("document","revision","sha256","publication"))
        require(key not in seen)
        seen.add(key)


def editions(db):
    return [json.loads(r[0]) for r in db.execute("SELECT body FROM document_edition ORDER BY rowid")]


def add_editions(db, items):
    validate_editions(items)
    for e in items:
        key=encode([e[k] for k in ("document","revision","sha256","publication")])
        saved=db.execute("SELECT body FROM document_edition WHERE issue=?",(key,)).fetchone()
        if saved:
            require(json.loads(saved[0])==e)
        else:
            db.execute("INSERT INTO document_edition VALUES (?,?)",(key,encode(e)))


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
            require(isinstance(change, dict) and change.keys() - {"editions"} == {"project", "expected", "events"})
            require(change["project"] == workspace.project and type(change["expected"]) is int)
            batch = change["events"]
            require(isinstance(batch, list) and (batch or change.get("editions")) and len(batch) <= 150000)
            add_editions(db,change.get("editions",[]))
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
        entries=editions(db)
        return {"schema": SCHEMA, "project": workspace.project, "events": rows, **({"editions":entries} if entries else {})}
