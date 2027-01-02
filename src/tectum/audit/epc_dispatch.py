"""Named, local training correspondence for the supervision and commissioning teams."""

import csv
import json
from base64 import b64decode
from datetime import datetime, timezone
from hashlib import sha256
from io import StringIO
from . import assignments as acl
from .assignments import dumps, require
from .epc_intake import checked_files, required_files

ROUTES = {
    "09.01": ("R24", "R21"),
    "09.02": ("R12", "R21"),
    "09.03": ("R21", "R19"),
    "09.10": ("R19", "R21"),
    "09.11": ("R21", "R12"),
    "10.03": ("R13", "R22"),
    "10.04": ("R22", "R24"),
    "10.05": ("R24", "R22"),
    "10.06": ("R22", "R15"),
    "10.07": ("R22", "R19"),
    "10.08": ("R19", "R22"),
    "10.09": ("R22", "R20"),
    "10.10": ("R22", "R24"),
    "10.11": ("R24", "R22"),
    "10.12": ("R22", "R13"),
}
PARTIES = {role for pair in ROUTES.values() for role in pair}
PRIOR = {
    "09.03": ["09.01", "09.02"],
    "09.11": ["09.10"],
    "10.09": ["10.06", "10.07", "10.08"],
    "10.10": ["10.09"],
    "10.12": ["10.11"],
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS epc_mail (
        pin TEXT, code TEXT, note TEXT NOT NULL, PRIMARY KEY(pin,code))""")
    db.execute("""CREATE TABLE IF NOT EXISTS epc_operation (
        pin TEXT, code TEXT, op TEXT, body TEXT NOT NULL, PRIMARY KEY(pin,code,op))""")


def read_notes(project, read):
    result = {}
    for group in ("09", "10"):

        def rows(kind):
            raw = read(f"12_EPC/{group}/{project}-EPC-{group}-{kind}.csv")
            return list(
                csv.DictReader(
                    StringIO(raw.decode("utf-8-sig")), delimiter=";", strict=True
                )
            )

        fields = rows("Fields")
        for row in rows("Register"):
            key = row["ID"]
            code = key[-4:-2] + "." + key[-2:]
            if code not in ROUTES:
                continue
            sender, recipient = ROUTES[code]
            require(
                code not in result
                and code.startswith(group)
                and key == project + "-EPC-" + code.replace(".", "")
            )
            require(
                row["Проект"] == project
                and row["Отправитель"].split()[0] == sender
                and row["Получатель"].split()[0] == recipient
            )
            filename = row["Образец"]
            require(filename == key + "-R00.pdf")
            raw = read(f"12_EPC/{group}/{filename}")
            selection = [x for x in fields if x["Код обмена"] == code]
            require(
                raw.startswith(b"%PDF-")
                and selection
                and all(
                    x["Документ"] == filename
                    and x["Тег"] == row["Тег"]
                    and x["ID"].startswith(key + "-")
                    for x in selection
                )
            )
            result[code] = dict(
                id=key,
                project=project,
                code=code,
                title=row["Документ"],
                basis=row["Основание"],
                condition=row["Условие"],
                sender=sender,
                recipient=recipient,
                references=[
                    dict(
                        file=f"12_EPC/{group}/{filename}",
                        sha256=sha256(raw).hexdigest(),
                    )
                ],
                fields=[
                    dict(field=x["Поле"], value=x["Значение"], page=x["Лист"])
                    for x in selection
                ],
            )
    require(result.keys() == ROUTES.keys())
    return result


def checksum(data):
    return sha256(dumps(data).encode()).hexdigest()


def event(db, pin, code, op):
    row = db.execute(
        "SELECT body FROM epc_operation WHERE pin=? AND code=? AND op=?",
        (pin, code, op),
    ).fetchone()
    return json.loads(row[0]) if row else None


def record(db, pin, code, op, project, actor, parent, evidence):
    require(not event(db, pin, code, op))
    data = dict(
        project=project,
        code=code,
        kind=op,
        actor=actor,
        parent=parent,
        sha256=evidence,
        at=datetime.now(timezone.utc).isoformat(),
        training=True,
    )
    data["id"] = checksum(data)
    db.execute(
        "INSERT INTO epc_operation VALUES(?,?,?,?)", (pin, code, op, dumps(data))
    )
    return data


def roster(db, project, scope):
    staff = {}
    for role in sorted(PARTIES):
        name = project + "-" + role
        row = db.execute(
            "SELECT salt FROM web_account WHERE name=? AND role=? AND scope=?",
            (name, role, scope),
        ).fetchone()
        require(row and not any(acl.same_employee(db, name, peer) for peer in staff))
        staff[name] = [sha256(row[0]).hexdigest(), acl.epoch(db, name)]
    return checksum(staff)


def metadata(notes):
    return [
        {
            k: v
            for k, v in note.items()
            if k in ("id", "sender", "recipient", "references")
        }
        for note in notes.values()
    ]


def enabled(ws, user):
    role = user["role"]
    account = "R03-Intake" if role == "R03" else role
    return bool(
        getattr(ws, "epc_mail", False)
        and getattr(ws, "epc_manifest", None)
        and role in PARTIES | {"R03", "R05", "R17"}
        and user["scope"] == ws.scope
        and user["name"] == ws.project + "-" + account
    )


def administrative(ws, db, user, body, pin, notes):
    op = body["action"]
    name = user["name"]
    received = event(db, pin, "", "register")
    consent = event(db, pin, "", "approve")
    active = event(db, pin, "", "apply")
    withdrawal = event(db, pin, "", "withdraw")
    revoked = event(db, pin, "", "revoke")
    if op == "register":
        require(
            user["role"] == "R03"
            and not received
            and set(body) == {"action", "files"}
            and isinstance(body["files"], dict)
        )
        files = {
            key: b64decode(data, validate=True)
            for key, data in body["files"].items()
            if isinstance(data, str)
        }
        notes = read_notes(ws.project, checked_files(files, pin))
        db.executemany(
            "INSERT INTO epc_mail VALUES(?,?,?)",
            ((pin, k, dumps(v)) for k, v in notes.items()),
        )
        return record(db, pin, "", op, ws.project, name, None, checksum(notes))
    if op == "list":
        require(set(body) == {"action"})
        return dict(
            required=required_files(ws.project, ROUTES) if user["role"] == "R03" and not received else [],
            items=metadata(notes) if user["role"] != "R17" else [],
            register=received,
            approve=consent,
            apply=active,
            withdraw=withdrawal,
            revoke=revoked,
        )
    require(
        set(body) == {"action", "parent"}
        and received
        and received["sha256"] == checksum(notes)
    )
    require(not revoked and not acl.same_employee(db, name, received["actor"]))
    if op == "approve":
        require(user["role"] == "R05" and body["parent"] == received["id"])
        evidence = roster(db, ws.project, ws.scope)
    elif op == "apply":
        require(
            user["role"] == "R17"
            and consent
            and body["parent"] == consent["id"]
            and not acl.same_employee(db, name, consent["actor"])
        )
        evidence = roster(db, ws.project, ws.scope)
        require(evidence == consent["sha256"])
    elif op == "withdraw":
        require(
            active
            and user["role"] == "R05"
            and name == consent["actor"]
            and body["parent"] == active["id"]
        )
        evidence = active["sha256"]
    else:
        require(
            op == "revoke"
            and withdrawal
            and user["role"] == "R17"
            and name == active["actor"]
            and body["parent"] == withdrawal["id"]
            and not acl.same_employee(db, name, withdrawal["actor"])
        )
        evidence = withdrawal["sha256"]
        for role in PARTIES:
            acl.invalidate(db, ws.project + "-" + role)
    return record(db, pin, "", op, ws.project, name, body["parent"], evidence)


def visible(db, pin, notes, role):
    for code, note in notes.items():
        issued = event(db, pin, code, "issue")
        if role != note["sender"] and not (issued and role == note["recipient"]):
            continue
        # Operations receives only a quality notification, never an unaccepted asset or engineering fields.
        if role == "R15":
            note = dict(note, fields=[])
        # Only show the sender their own prerequisites. No third-party history.
        pending = []
        if not issued:
            pending = [
                notes[k]["id"] for k in PRIOR.get(code, ())
                if role in ROUTES[k] and not event(db, pin, k, "receive")
            ]
        yield dict(
            pending=pending,
            record=note,
            sha256=checksum(notes[code]),
            issued=issued,
            received=event(db, pin, code, "receive"),
        )


def dispatch(ws, user, body):
    pin = getattr(ws, "epc_manifest", None)
    require(
        enabled(ws, user)
        and isinstance(body, dict)
        and isinstance(body.get("action"), str)
    )
    op, role = body["action"], user["role"]
    with ws.store.db(write=op != "list") as db:
        acl.validate_actor(db, user)
        notes = {
            k: json.loads(v)
            for k, v in db.execute(
                "SELECT code,note FROM epc_mail WHERE pin=? ORDER BY code", (pin,)
            )
        }
        if role in ("R03", "R05", "R17"):
            return administrative(ws, db, user, body, pin, notes)
        registered = event(db, pin, "", "register")
        require(registered and registered["sha256"] == checksum(notes))
        active = event(db, pin, "", "apply")
        require(
            active
            and not event(db, pin, "", "revoke")
            and active["sha256"] == roster(db, ws.project, ws.scope)
        )
        if op == "list":
            require(set(body) == {"action"})
            return dict(rows=list(visible(db, pin, notes, role)), staff=role)
        require(
            set(body) == {"action", "code", "parent", "sha256"}
            and op in ("issue", "receive")
        )
        code = body["code"]
        selected = next(
            (r for r in visible(db, pin, notes, role) if r["record"]["code"] == code),
            None,
        )
        require(
            selected
            and not selected["received"]
            and selected["sha256"] == body["sha256"]
        )
        if op == "issue":
            require(
                role == ROUTES[code][0]
                and not selected["issued"]
                and body["parent"] is None
            )
            if any(not event(db, pin, k, "receive") for k in PRIOR.get(code, ())):
                return dict(waiting=True)
        else:
            require(
                role == ROUTES[code][1]
                and selected["issued"]
                and selected["issued"]["id"] == body["parent"]
            )
        return record(
            db, pin, code, op, ws.project, role, body["parent"], body["sha256"]
        )
