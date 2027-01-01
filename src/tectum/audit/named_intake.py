"""Explicit presentation of locally staged deliveries by R03 and scope binding by R05."""
from base64 import b64decode
from hashlib import sha256
from datetime import datetime, timezone
from secrets import token_hex
import json

from .assignments import bind, dumps, require, same_employee, validate_actor
from .source_adapters import SourceAdapters
from .sources import descriptor as parse_descriptor


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS named_intake (
        id TEXT PRIMARY KEY, delivery INTEGER NOT NULL REFERENCES delivery(id), step TEXT NOT NULL,
        ref TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(delivery,step,ref))""")


def stage(workspace, folder, descriptor, actor):
    """Server-side configuration only. An HTTP caller cannot choose a path or change the manifest."""
    alias = "submit-" + token_hex(12)
    adapters = SourceAdapters([alias + "=" + str(folder)])
    with workspace.lock:
        workspace.presentations[alias] = (actor, sha256(descriptor).hexdigest(), adapters)
    return alias


def log(db, user, project, delivery, action, ref="", **data):
    record = dict(id=token_hex(16), delivery=delivery, action=action, ref=ref, project=project,
                  actor=user["name"], role=user["role"], at=datetime.now(timezone.utc).isoformat(), **data)
    db.execute("INSERT INTO named_intake VALUES(?,?,?,?,?)", (record["id"],delivery,action,ref,dumps(record)))
    return record


def perform(workspace, user, body):
    project = workspace.project
    if body == {"action": "receipts"}:
        return registered_sources(workspace, user)
    if body.get("action") == "register":
        require(user["role"] == "R03" and set(body)=={"action","descriptor","adapter"}
                and isinstance(body["adapter"], str) and isinstance(body["descriptor"], str))
        raw = b64decode(body["descriptor"], validate=True)
        alias = body["adapter"]
        expected = (user["name"], sha256(raw).hexdigest())
        with workspace.lock:
            staged = workspace.presentations.get(alias)
            require(staged and staged[:2] == expected)
        manifest = parse_descriptor(raw)
        require(manifest["project"] == project and manifest["scope"] == workspace.scope)
        with staged[2].open(alias) as (kind, opener):
            result = workspace.sources.register(raw, opener, origin={"actor":user["name"],"adapter":alias,"kind":kind})
        require(result["origin"]["actor"] == user["name"])
        with workspace.store.db(write=True) as db:
            row = db.execute("SELECT body FROM named_intake WHERE delivery=? AND step='register'",
                             (result["id"],)).fetchone()
            if row:
                event = json.loads(row[0])
                require(event["actor"]==user["name"] and event["sha256"]==result["sha256"])
            else:
                event = log(db, user, project, result["id"], "register", sha256=result["sha256"],
                            adapter=alias, revision=result["revision"], count=len(result["sources"]))
            result["event"] = event
        with workspace.lock:
            workspace.presentations.pop(alias, None)
        return result
    require(user["role"] == "R05" and set(body)=={"action","delivery","source","author","area","details","parent"}
            and body["action"]=="bind" and type(body["delivery"]) is int
            and all(isinstance(body[k], str) for k in ("source","author","parent"))
            and user["name"]!=body["author"])
    delivery = body["delivery"]
    with workspace.store.db(write=True) as db:
        row = db.execute("""SELECT n.body FROM named_intake n JOIN intake_origin i ON n.delivery=i.delivery_id
                            WHERE n.id=? AND n.delivery=? AND n.step='register' AND i.actor!=?""",
                         (body["parent"], delivery, user["name"])).fetchone()
        require(row)
        if hasattr(workspace, "intake_pins"):
            validate_actor(db, user)
            require(user["scope"] == workspace.scope and eligible(db, workspace.intake_pins, user, json.loads(row[0])))
            require(not same_employee(db, user["name"], body["author"]))
        ref = bind(db, project, workspace.scope, delivery, body["source"], body["area"], body["author"], body["details"])
        require(not db.execute("SELECT 1 FROM named_intake WHERE ref=?", (ref,)).fetchone())
        return log(db, user, project, delivery, "bind", ref, source=body["source"], author=body["author"],
                   area=body["area"], parent=body["parent"])


def configure(workspace, path):
    """Authorize static inboxes at startup. No files are registered until the named R03 submits."""
    import re
    root = path.resolve(strict=True).parent
    config = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(config, list) and 0 < len(config) <= 100)
    sources = {}
    for item in config:
        require(isinstance(item, dict) and set(item) == {"name", "actor", "sha256"})
        key, actor, pin = (item[k] for k in ("name", "actor", "sha256"))
        require(isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", key)
                and key not in sources and key not in workspace.presentations)
        require(isinstance(actor, str) and actor and isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin))
        folder = root / key
        require(folder.resolve(strict=True) == folder and folder.is_dir())
        sources[key] = (actor, pin, SourceAdapters([key + "=" + str(folder)], registry=workspace.store.path))
    workspace.presentations.update(sources)
    workspace.intake_pins = {key: value[:2] for key, value in sources.items()}


def eligible(db, pins, user, event):
    return (pins.get(event["adapter"]) == (event["actor"], event["sha256"])
            and not same_employee(db, user["name"], event["actor"]))


def registered_sources(workspace, user):
    """Show only receipts from the configured inboxes, never data from other deliveries."""
    pins = getattr(workspace, "intake_pins", {})
    require(user["role"] == "R05" and user["scope"] == workspace.scope and pins)
    entries = []
    with workspace.store.db() as db:
        validate_actor(db, user)
        for row in db.execute(
            """SELECT n.body FROM named_intake n JOIN delivery d ON n.delivery=d.id
               JOIN stream s ON s.id=d.stream_id WHERE n.step='register'
               AND s.project=? AND s.scope=? ORDER BY d.id""",
            (workspace.project, workspace.scope),
        ):
            event = json.loads(row[0])
            if not eligible(db, pins, user, event):
                continue
            names = db.execute(
                "SELECT logical_id FROM membership WHERE delivery_id=? ORDER BY logical_id",
                (event["delivery"],),
            )
            entries.append(dict(event=event, sources=[name[0] for name in names]))
    return dict(receipts=entries)
