"""Personal views over an explicitly assigned extract, with live rights checks."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import csv
import re
from io import StringIO
from secrets import token_hex

from .analytics import aggregate, extract
from .assignments import dumps, epoch, invalidate, require, validate_actor, visible


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS personal_view(
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, salt BLOB NOT NULL,
        ref TEXT REFERENCES local_object(ref), body TEXT NOT NULL, name TEXT NOT NULL,
        UNIQUE(owner,salt,name))""")
    db.execute("""CREATE TABLE IF NOT EXISTS view_recipient(
        id TEXT REFERENCES personal_view(id), subject TEXT, salt BLOB NOT NULL,
        PRIMARY KEY(id,subject))""")
    db.execute("""CREATE TABLE IF NOT EXISTS view_event(
        sequence INTEGER PRIMARY KEY, id TEXT, actor TEXT, subject TEXT, operation TEXT, at TEXT)""")


def parse_link(value, project):
    require(isinstance(value,str))
    match=re.fullmatch("EDWall/Audit/"+re.escape(project)+"/([0-9a-f]{32})",value)
    require(match)
    return match[1]


def control_extract(event):
    text=StringIO(newline="")
    table=csv.writer(text,delimiter=";")
    table.writerow(["Document","Revision","Standard","Row","Sheet","Supplier","Date","Tag","Code","DN","Unit",
                    "Result","New","Repeated","Resolved","Reviewer","Status","SHA256"])
    for item in event["lines"]:
        table.writerow([event["number"],event["revision"],item["revision"],item["line"],item["page"],
                        item["recipient"],item["date"],item["tag"],item["code"],item["dn"],item["unit"],
                        "hold" if item["errors"] else "ok",*(", ".join(item[k]) for k in ("new","repeated","resolved")),
                        event["actor"],event["status"],event["sourceSha256"]])
    return text.getvalue().encode("utf-8")


def sources(db, account, action):
    for row, _ in visible(db, account, action, analytical=True):
        area = json.loads(row["area"])
        if area["object_type"] in {"analysis", "service", "obligation"} and "dataset" in json.loads(row["fields"]):
            yield row
    if account["role"] not in {"R01","R02","R05"} or action not in {"analyze","export"}:
        return
    from .followup import current
    for row,_ in visible(db,account,action):
        if json.loads(row["area"])["object_type"]!="control_sheet":
            continue
        if not {"history","analyze",action}<=set(json.loads(row["actions"])):
            continue
        check=current(db,row["ref"],"control","review")
        if check and check["sourceSha256"]==row["sha"]:
            raw=control_extract(check)
            yield dict(row,extract=raw,size=len(raw),sha=sha256(raw).hexdigest())


def permitted(db, account, ref, action="analyze"):
    row = next((r for r in sources(db, account, action) if r["ref"] == ref), None)
    require(row and row["size"] <= 8 * 1024 * 1024)
    if "extract" in row.keys():
        return row["extract"]
    raw = db.execute("SELECT bytes FROM original WHERE id=?", (row["blob"],)).fetchone()[0]
    require(sha256(raw).hexdigest() == row["sha"])
    return raw


def find(db, key, account):
    require(isinstance(key, str))
    row = db.execute("SELECT * FROM personal_view WHERE id=?", (key,)).fetchone()
    require(row)
    require(not db.execute("SELECT 1 FROM retired_view WHERE id=? AND subject IN (?,?)",
                           (key,account["name"],row["owner"])).fetchone())
    owner = account["name"] == row["owner"] and account["salt"] == row["salt"]
    if not owner:
        require(db.execute("SELECT 1 FROM view_recipient WHERE id=? AND subject=? AND salt=?",
                           (key, account["name"], account["salt"])).fetchone())
        current = db.execute("SELECT * FROM web_account WHERE name=? AND salt=? AND role='R05'",
                             (row["owner"], row["salt"])).fetchone()
        require(current)

        publisher = dict(current, epoch=epoch(db, current["name"]))
        permitted(db, publisher, row["ref"], "publish")
        permitted(db, account, row["ref"], "receive")
    raw = permitted(db, account, row["ref"])
    return row, owner, raw


def event(db, key, actor, subject, op):
    db.execute("INSERT INTO view_event(id,actor,subject,operation,at) VALUES(?,?,?,?,?)",
               (key, actor, subject, op, datetime.now(timezone.utc).isoformat()))


def execute(db, account, body):
    validate_actor(db, account)
    action, actor, salt = body.get("action"), account["name"], account["salt"]
    if action == "list":
        require(set(body) == {"action"})
        available = {}
        for source in sources(db, account, "analyze"):
            ref = source["ref"]
            columns, _ = extract(permitted(db, account, ref))
            available[ref] = dict(ref=ref, name=source["path"], revision=json.loads(source["area"])["revision"],
                                  sha256=source["sha"], columns=columns)
        views = []
        for r in db.execute("""SELECT id FROM personal_view WHERE (owner=? AND salt=?) OR id IN
                (SELECT id FROM view_recipient WHERE subject=? AND salt=?) ORDER BY name""",
                            (actor, salt, actor, salt)):
            try:
                saved, owner, _ = find(db, r[0], account)
            except PermissionError:
                continue
            views.append(dict(id=r[0], name=saved["name"], own=owner, kind=json.loads(saved["body"])["kind"]))
        return dict(sources=list(available.values()), views=views)
    if action == "save":
        require(set(body) == {"action", "ref", "kind", "name", "options"}
                and body["kind"] in ("report", "dashboard", "chart")
                and isinstance(body["name"], str) and 0 < len(body["name"].strip()) <= 250)
        raw = permitted(db, account, body["ref"])
        aggregate(raw, body["options"])
        existing = db.execute("SELECT * FROM personal_view WHERE owner=? AND salt=? AND name=?",
                              (actor, salt, body["name"])).fetchone()
        if existing:
            require(existing["body"] == dumps(body))
            find(db,existing["id"],account)
            return {"id": existing["id"]}
        key = token_hex(16)
        db.execute("INSERT INTO personal_view VALUES(?,?,?,?,?,?)",
                   (key, actor, salt, body["ref"], dumps(body), body["name"]))
        event(db, key, actor, actor, action)
        return {"id": key}
    key = body.get("id")
    row, owner, raw = find(db, key, account)
    if action in ("open", "export"):
        require(set(body) == {"action", "id"})
        if action == "export":
            permitted(db, account, row["ref"], "export")
        spec = json.loads(row["body"])
        return dict(id=key, name=row["name"], kind=spec["kind"], ref=row["ref"], sha256=sha256(raw).hexdigest(),
                    options=spec["options"], result=aggregate(raw, spec["options"]))
    require(owner and account["role"] == "R05")
    if action=="publish":
        require(set(body)=={"action","id"})
        permitted(db,account,row["ref"],"publish")
        names=[r[0] for r in db.execute("""SELECT name FROM web_account WHERE scope=? AND name<>?
                                                   ORDER BY name""",(account["scope"],actor))]
        action="share"
        body=dict(action=action,id=key,group=names)
    if action == "log":
        require(set(body) == {"action", "id"})
        return [dict(r) for r in db.execute("SELECT * FROM view_event WHERE id=? ORDER BY sequence", (key,))]
    require(action in ("share", "withdraw") and set(body) == {"action", "id", "group"})
    names = body["group"]
    require(type(names) is list and 0 < len(names) <= 100 and all(isinstance(n, str) and n != actor for n in names)
            and len(names) == len(set(names)))
    if action == "share":
        permitted(db, account, row["ref"], "publish")
    for name in names:
        if action == "share":
            person = db.execute("SELECT * FROM web_account WHERE name=? AND scope=?", (name, account["scope"])).fetchone()
            require(person)

            permitted(db, dict(person, epoch=epoch(db, name)), row["ref"], "receive")
            db.execute("INSERT OR REPLACE INTO view_recipient VALUES(?,?,?)", (key, name, person["salt"]))
        else:
            removed = db.execute("DELETE FROM view_recipient WHERE id=? AND subject=?", (key, name))
            require(removed.rowcount == 1)
            invalidate(db, name)
        event(db, key, actor, name, action)
    return {"count": len(names)}

