"""Local, revision-specific grants for shared source registers."""
from hashlib import sha256
from datetime import datetime, timezone
import json
import re
from secrets import token_hex

ROLES = tuple(f"R{i:02d}" for i in range(1, 18))
EPC_ROLES = tuple(f"R{i:02d}" for i in range(18, 25))
ALL_ROLES = ROLES + EPC_ROLES
DIMENSIONS = {"project", "organization", "contract", "discipline", "module",
              "package", "revision", "status", "object_type", "object_id"}
READ = {"read", "card", "search", "suggest", "count", "filter", "link", "history",
        "attachment", "export", "snapshot", "cache", "background"}
DETAILS = {"document", "equipment", "order", "page", "tag", "fragment", "asOf", "source", "issued"}
FIELDS = DETAILS | {"dataset", "id", "status", "revision", "organization", "contract", "discipline", "package",
          "module", "object_type", "name", "sha256", "bytes", "attachment", "correspondence", "position"}
EPC_FIELDS = {"id", "status", "revision", "document", "page", "tag",
              "fragment", "sha256", "attachment", "module", "package", "source", "object_type"}
EPC_READ = READ - {"history", "background", "cache", "snapshot"}
DECISIONS = {
    "R01": {"edit", "reply"}, "R02": {"review", "close_finding", "return"},
    "R03": {"prepare", "reconcile", "return"}, "R04": {"annotate", "compare", "inspect"},
    "R05": {"approve", "release"}, "R06": {"technical_decision"},
    "R07": {"prepare", "publish_approved", "issue_range"}, "R08": set(),
    "R09": {"request", "track"}, "R10": {"reply", "submit"}, "R11": {"edit", "reply", "submit"},
    "R12": {"record_actual"}, "R13": {"check_completeness"}, "R14": {"accept", "return"},
    "R15": {"screen_eam"}, "R16": set(), "R17": set(),
}


def require(condition):
    if not condition:
        raise PermissionError("ACCESS_DENIED")


def initialize(db):
    for sql in (
        "CREATE TABLE IF NOT EXISTS local_employee (account TEXT PRIMARY KEY, employee TEXT NOT NULL)",
        """CREATE TABLE IF NOT EXISTS local_object (
            ref TEXT PRIMARY KEY, delivery INTEGER NOT NULL REFERENCES delivery(id),
            source TEXT NOT NULL, area TEXT UNIQUE NOT NULL, author TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS local_grant (
            id TEXT PRIMARY KEY, subject TEXT NOT NULL, salt BLOB NOT NULL, ref TEXT NOT NULL REFERENCES local_object(ref),
            actions TEXT NOT NULL, fields TEXT NOT NULL, approver TEXT NOT NULL, operator TEXT,
            state TEXT NOT NULL, changed TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS access_event (
            id INTEGER PRIMARY KEY, grant_id TEXT NOT NULL, actor TEXT NOT NULL, state TEXT NOT NULL, at TEXT NOT NULL)""",
        "CREATE TABLE IF NOT EXISTS object_fields (ref TEXT PRIMARY KEY REFERENCES local_object(ref), body TEXT NOT NULL)",
        """CREATE TABLE IF NOT EXISTS saved_search (
            subject TEXT PRIMARY KEY, salt BLOB NOT NULL, generation INTEGER NOT NULL,
            project TEXT NOT NULL, scope TEXT NOT NULL, role TEXT NOT NULL, query TEXT NOT NULL)""",
        "CREATE TABLE IF NOT EXISTS access_epoch (name TEXT PRIMARY KEY, generation INTEGER NOT NULL)",
        """CREATE TABLE IF NOT EXISTS current_link (
            subject TEXT NOT NULL, ref TEXT NOT NULL, public TEXT UNIQUE NOT NULL, PRIMARY KEY(subject,ref))""",
        """CREATE TABLE IF NOT EXISTS restored_grant (
            original TEXT PRIMARY KEY, replacement TEXT UNIQUE NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS retired_view (
            id TEXT NOT NULL, subject TEXT NOT NULL, PRIMARY KEY(id,subject))""",
        """CREATE TABLE IF NOT EXISTS access_instruction (
            grant_id TEXT REFERENCES local_grant(id), request TEXT NOT NULL, owner TEXT NOT NULL,
            reason TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(grant_id,request))""",
    ):
        db.execute(sql)


def same_employee(db, a, b):
    if a == b:
        return True
    return bool(db.execute("""SELECT 1 FROM local_employee p JOIN local_employee q USING(employee)
                              WHERE p.account=? AND q.account=?""", (a,b)).fetchone())


def dumps(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def bind(db, project, scope, delivery, source, area, author, details=None):
    """Only the local data owner can bind an original, never an incoming file."""
    require(isinstance(area, dict) and set(area) == DIMENSIONS and
            all(type(v) is str and 0 < len(v) <= 160 and re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,95}", v) for v in area.values()))
    row = db.execute("""SELECT d.revision,s.project,s.scope,s.supplier,s.discipline FROM membership m
        JOIN delivery d ON m.delivery_id=d.id JOIN stream s ON s.id=d.stream_id
        WHERE d.id=? AND m.logical_id=?""", (delivery, source)).fetchone()
    require(row and row["project"] == project == area["project"] and row["scope"] == scope
            and row["supplier"] == area["organization"] and row["revision"] == area["revision"]
            and row["discipline"] in ("ALL", area["discipline"]))
    origin = db.execute("SELECT role FROM web_account WHERE name=? AND scope=?", (author, scope)).fetchone()
    require(origin and origin["role"] not in ("R16", "R17") + EPC_ROLES)
    details = {} if details is None else details
    epc = area["object_type"] == "epc"
    extra = {"exchange", "recipient"} if epc else {"journal"}
    require(type(details) is dict and details.keys() <= DETAILS | extra and
            all(type(v) in (str, int) and len(str(v)) <= 4096 for v in details.values()))
    if epc:
        from .epc import check_source
        require(origin["role"] in ("R01", "R03") and all(type(v) is str for v in details.values()))
        check_source(db, area, details, delivery, source, scope)
    existing = db.execute("SELECT * FROM local_object WHERE area=?", (dumps(area),)).fetchone()
    if existing:
        require((existing["delivery"], existing["source"], existing["author"]) == (delivery, source, author))
        require(db.execute("SELECT body FROM object_fields WHERE ref=?", (existing["ref"],)).fetchone()[0]
                == dumps(details))
        return existing["ref"]
    ref = token_hex(16)
    db.execute("INSERT INTO local_object VALUES(?,?,?,?,?)", (ref, delivery, source, dumps(area), author))
    db.execute("INSERT INTO object_fields VALUES(?,?)", (ref, dumps(details)))
    return ref


def epoch(db, name):
    row = db.execute("SELECT generation FROM access_epoch WHERE name=?", (name,)).fetchone()
    return row[0] if row else 0


def search_preference(workspace, account, body):
    """Only restore an explicitly pinned filter while the same grants still cover the search."""
    require(isinstance(body, dict) and (body == {} or set(body) == {"query"}))
    identity = (account["name"], account["salt"], account["epoch"], workspace.project,
                account["scope"], account["role"])
    with workspace.store.db(write=bool(body)) as db:
        validate_actor(db, account)
        if body:
            query = body["query"]
            require(isinstance(query, str) and len(query) <= 200)
            if query:
                require(listing(db, account, "search", query))
                db.execute("INSERT OR REPLACE INTO saved_search VALUES(?,?,?,?,?,?,?)", (*identity, query))
            else:
                db.execute("DELETE FROM saved_search WHERE subject=?", (account["name"],))
            return {"query": query}
        row = db.execute("""SELECT query FROM saved_search WHERE subject=? AND salt=? AND generation=?
            AND project=? AND scope=? AND role=?""", identity).fetchone()
        return {"query": row[0] if row and listing(db, account, "search", row[0]) else ""}


def invalidate(db, name):
    db.execute("DELETE FROM saved_search WHERE subject=?", (name,))
    db.execute("""INSERT INTO access_epoch VALUES(?,1) ON CONFLICT(name)
                  DO UPDATE SET generation=generation+1""", (name,))


def validate_actor(db, user):
    require(db.execute("SELECT 1 FROM web_account WHERE name=? AND salt=? AND role=? AND scope=?",
                       (user["name"], user["salt"], user["role"], user["scope"])).fetchone()
            and epoch(db, user["name"]) == user["epoch"])


def resolve_link(db, user, key):
    """Translate only current links for this account. Object identities stay immutable."""
    require(isinstance(key, str))
    row = db.execute("SELECT ref,public FROM current_link WHERE subject=? AND (ref=? OR public=?)",
                     (user["name"],key,key)).fetchone()
    if not row:
        return key
    require(row["public"]==key)
    return row["ref"]


def present_links(db, user, rows):
    mapping = dict(db.execute("SELECT ref,public FROM current_link WHERE subject=?", (user["name"],)))
    for row in rows:
        if row.get("ref") in mapping:
            row["ref"] = mapping[row["ref"]]


def retire_links(db, row):
    # An old saved URL must remain invalid even if the exact grant is restored later.
    subject, ref = row["subject"], row["ref"]
    db.execute("INSERT OR REPLACE INTO current_link VALUES(?,?,?)",(subject,ref,token_hex(16)))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_view'").fetchone():
        db.execute("""INSERT OR IGNORE INTO retired_view SELECT id,? FROM personal_view
                      WHERE ref=? AND (owner=? OR id IN (SELECT id FROM view_recipient WHERE subject=?))""",
                   (subject,ref,subject,subject))


def restore(db, user, body, now):
    require(user["role"]=="R17" and set(body)=={"action","id"} and isinstance(body["id"],str))
    old = db.execute("""SELECT g.* FROM local_grant g
        JOIN web_account subject ON subject.name=g.subject AND subject.salt=g.salt
        JOIN web_account approver ON approver.name=g.approver AND approver.role='R05'
        WHERE g.id=? AND g.state='revoked' AND subject.scope=? AND approver.scope=?""",
        (body["id"],user["scope"],user["scope"])).fetchone()
    require(old and not any(same_employee(db,user["name"],old[k]) for k in ("subject","approver")))
    require(not db.execute("SELECT 1 FROM restored_grant WHERE original=?", (old["id"],)).fetchone())
    require(not db.execute("SELECT 1 FROM local_grant WHERE subject=? AND ref=? AND state='active'",
                           (old["subject"],old["ref"])).fetchone())
    key = token_hex(16)
    db.execute("""INSERT INTO local_grant SELECT ?,subject,salt,ref,actions,fields,approver,?,'active',?
                  FROM local_grant WHERE id=?""",(key,user["name"],now,old["id"]))
    db.execute("INSERT INTO restored_grant VALUES(?,?,?,?)",(old["id"],key,user["name"],now))
    db.execute("INSERT INTO access_event(grant_id,actor,state,at) VALUES(?,?,'restored',?)",(key,user["name"],now))
    retire_links(db,old)
    invalidate(db,old["subject"])
    return {"id":key,"previous":old["id"],"state":"active","approver":old["approver"],
            "operator":user["name"],"subject":old["subject"],"actions":json.loads(old["actions"]),
            "fields":json.loads(old["fields"]),"at":now}


def _selection(items, allowed):
    require(type(items) is list and items and all(isinstance(x, str) and x in allowed for x in items)
            and len(set(items)) == len(items))
    return dumps(sorted(items))


def _list_policy(db, user):
    require(user["role"] in ("R05", "R17"))
    scope = user["scope"]
    grants = [dict(r) for r in db.execute(
        """SELECT g.id, g.subject, g.ref, g.actions, g.fields, g.approver, g.operator, g.state, g.changed
           FROM local_grant g JOIN web_account w ON w.name=g.subject
           WHERE w.scope=? ORDER BY g.changed DESC, g.id""", (scope,))]
    for grant in grants:
        if grant["state"]=="revoked" and db.execute("SELECT 1 FROM restored_grant WHERE original=?",
                                                   (grant["id"],)).fetchone():
            grant["replaced"]=True
            continue
        step={"active":"revoke","revoked":"restore"}.get(grant["state"])
        instruction=db.execute("SELECT owner,reason,at FROM access_instruction WHERE grant_id=? AND request=?",
                               (grant["id"],step)).fetchone()
        if instruction:
            grant["instruction"]=dict(instruction)
    objects = [dict(r) for r in db.execute(
        """SELECT DISTINCT o.ref, o.delivery, o.source, o.author, o.area
           FROM local_object o JOIN delivery d ON d.id=o.delivery JOIN stream s ON s.id=d.stream_id
           WHERE s.scope=? ORDER BY o.delivery, o.ref""", (scope,))]
    accounts = [dict(r) for r in db.execute(
        "SELECT name, role FROM web_account WHERE scope=? ORDER BY role, name", (scope,))]
    result = {"grants": grants, "objects": objects, "accounts": accounts}
    if user["role"] == "R05":
        from .finding_round import RIGHTS
        result["options"] = dict(fields=sorted(FIELDS - {"dataset"}), read=sorted(READ),
                                 decisions={key: sorted(value) for key, value in DECISIONS.items()},
                                 findings={key: sorted(value) for key, value in RIGHTS.items()},
                                 epcFields=sorted(EPC_FIELDS), epcRead=sorted(EPC_READ))
    return result


def policy(db, user, body, *, invalidate_session=True):
    validate_actor(db, user)
    actor = user["name"]
    now = datetime.now(timezone.utc).isoformat()
    action = body.get("action")
    if action == "list":
        require(set(body) == {"action"})
        return _list_policy(db, user)
    if action=="restore":
        return restore(db,user,body,now)
    if action=="instruct":
        require(user["role"]=="R05" and set(body)=={"action","id","request","reason"}
                and body["request"] in ("revoke","restore") and isinstance(body["reason"],str)
                and 0<len(body["reason"].strip())<=500)
        state="active" if body["request"]=="revoke" else "revoked"
        key=body["id"]
        require(db.execute("""SELECT 1 FROM local_grant g JOIN web_account w ON w.name=g.subject AND w.salt=g.salt
                              WHERE g.id=? AND g.approver=? AND w.scope=? AND g.state=?
                              AND NOT EXISTS (SELECT 1 FROM restored_grant WHERE original=g.id)
                              AND NOT EXISTS (SELECT 1 FROM access_instruction WHERE grant_id=g.id AND request=?)""",
                           (key,actor,user["scope"],state,body["request"])).fetchone())
        db.execute("INSERT INTO access_instruction VALUES(?,?,?,?,?)",(key,body["request"],actor,body["reason"],now))
        return dict(id=key,request=body["request"],at=now)
    if "ids" in body:
        return change_set(db, user, body)
    if action == "approve":
        require(isinstance(body.get("ref"), str) and isinstance(body.get("subject"), str))
        require(user["role"] == "R05" and set(body) == {"action", "subject", "ref", "fields", "actions"})
        target = db.execute("SELECT * FROM web_account WHERE name=? AND scope=?",
                            (body["subject"], user["scope"])).fetchone()
        obj = db.execute("SELECT * FROM local_object WHERE ref=?", (body["ref"],)).fetchone()
        require(target and obj and not same_employee(db, target["name"], actor) and target["role"] in ALL_ROLES)
        role = target["role"]
        area = json.loads(obj["area"])
        allowed = {"R08": {"approved"}, "R14": {"issued", "accepted", "returned"},
                   "R15": {"accepted"}}.get(role)
        require(not allowed or area["status"] in allowed)
        if area["object_type"] == "epc":
            from .epc import check_route
            details = json.loads(db.execute("SELECT body FROM object_fields WHERE ref=?", (obj["ref"],)).fetchone()[0])
            require(details["recipient"] == target["name"])
            check_route(area, role, details)
            fields = _selection(body["fields"], EPC_FIELDS)
            actions = _selection(body["actions"], EPC_READ)
        elif area["object_type"] in ("analysis", "service", "obligation"):
            require(role in ROLES)
            require((role == "R17") == (area["object_type"] == "service"))
            require(role != "R16" or area["object_type"] == "obligation")
            required = {"R14": "issued", "R15": "accepted"}.get(role, "approved")
            require(area["status"] == required)
            fields = _selection(body["fields"], {"id", "dataset"})
            actions = _selection(body["actions"], {"analyze", "export", "receive"} |
                                 ({"publish"} if role == "R05" else set()))
            require("dataset" in body["fields"] and "analyze" in body["actions"])
        else:
            require(role in ROLES[:-2])
            fields = _selection(body["fields"], FIELDS - {"dataset"})
            allowed_actions = READ | DECISIONS[role]
            if area["object_type"]=="control_sheet" and role in ("R01","R02","R05"):
                allowed_actions=allowed_actions|{"analyze"}
            if area["object_type"] == "findings":
                from .finding_round import RIGHTS
                allowed_actions = allowed_actions | RIGHTS.get(role, set())
            actions = _selection(body["actions"], allowed_actions)
        if area["object_type"] in ("sheet_register", "sheet_row"):
            require("attachment" not in actions and "attachment" not in fields)
            if area["object_type"] == "sheet_register":
                require(role in ("R02","R03","R05","R13"))
            else:
                from .sheet_review import lane
                details = json.loads(db.execute("SELECT body FROM object_fields WHERE ref=?", (obj["ref"],)).fetchone()[0])
                lane(db,area,details,role,target["name"])
        if "position" in body["fields"]:
            require(role in ("R03", "R05") and "card" in body["actions"] and area["object_type"] == "submission")
        require("id" in body["fields"] and
                ("attachment" not in body["fields"] or "attachment" in body["actions"]))
        key = token_hex(16)
        state = "pending"
        db.execute("INSERT INTO local_grant VALUES(?,?,?,?,?,?,?,NULL,?,?)",
                   (key, target["name"], target["salt"], obj["ref"], actions, fields, actor, state, now))
    else:
        require(user["role"] == "R17" and set(body) == {"action", "id"} and action in ("apply", "revoke"))
        key = body["id"]
        require(isinstance(key, str))
        row = db.execute("SELECT * FROM local_grant WHERE id=?", (key,)).fetchone()
        require(row and not any(same_employee(db,actor,row[k]) for k in ("subject","approver")))
        state = "active" if action == "apply" else "revoked"
        require(row["state"] == ("pending" if state == "active" else "active"))
        if state == "active":
            require(db.execute("SELECT 1 FROM web_account WHERE name=? AND salt=?", (row["subject"], row["salt"])).fetchone()
                    and db.execute("SELECT 1 FROM web_account WHERE name=? AND role='R05'", (row["approver"],)).fetchone())
        db.execute("UPDATE local_grant SET state=?,operator=?,changed=? WHERE id=?", (state, actor, now, key))
        if state=="revoked":
            retire_links(db,row)
        if invalidate_session:
            invalidate(db, row["subject"])
    db.execute("INSERT INTO access_event(grant_id,actor,state,at) VALUES(?,?,?,?)", (key, actor, state, now))
    return {"id": key, "state": state}


def visible(db, user, action, ref=None, *, analytical=False):
    validate_actor(db, user)
    require(user["role"] in (ROLES if analytical else ROLES[:-2] + EPC_ROLES))
    rows = db.execute("""SELECT g.actions,g.fields,f.body,o.*,s.path,b.sha,b.size,b.id AS blob
        FROM local_grant g JOIN local_object o ON o.ref=g.ref
        JOIN object_fields f ON f.ref=o.ref JOIN membership m ON m.delivery_id=o.delivery AND m.logical_id=o.source
        JOIN source s ON s.id=m.source_id JOIN original b ON b.id=s.blob_id
        WHERE g.subject=? AND g.salt=? AND g.state='active' AND (? IS NULL OR o.ref=?)
        ORDER BY g.changed DESC""", (user["name"], user["salt"], ref, ref))
    for row in rows:
        actions = json.loads(row["actions"])
        if action not in actions or ("dataset" in json.loads(row["fields"])) != analytical:
            continue
        area = json.loads(row["area"])
        if area["object_type"]=="findings" and area["organization"]=="Findings" and row["author"]!=user["name"]:
            issued=db.execute("SELECT body FROM finding_round WHERE ref=? AND sequence=1",(row["ref"],)).fetchone()
            if not issued or json.loads(issued[0])["recipient"]!=user["name"]:
                continue
        values = dict(area, id=area["object_id"], name=row["path"], sha256=row["sha"], bytes=row["size"])
        details = json.loads(row["body"])
        if area["object_type"] == "epc":
            from .epc import check_route, check_source
            require(user["name"] == details["recipient"])
            check_route(area, user["role"], details)
            check_source(db, area, details, row["delivery"], row["source"], user["scope"])
        else:
            require(user["role"] not in EPC_ROLES)
        values.update(details)
        if "journal" in values and "history" in actions and "correspondence" in json.loads(row["fields"]):
            values["correspondence"] = True
        fields = json.loads(row["fields"])
        if "position" in fields and action == "card":
            values["position"] = True
        yield row, {key: values[key] for key in fields if key in values}


def listing(db, user, action, query="", ref=None):
    require(action in READ and action != "attachment" and len(query) <= 200)
    selected = {}
    for row, values in visible(db, user, action, ref):
        if query and not any(query.casefold() in str(v).casefold() for v in values.values()):
            continue
        selected.setdefault(row["ref"], {"ref": row["ref"], "fields": values})
    require(not ref or selected)
    if action == "count":
        return {"count": len(selected)}
    return list(selected.values())


def references(db, user, project, body):
    """Reconcile Hub pointers with allowed local passport fields. No policy mutation."""
    require(set(body) == {"schema", "project", "purpose", "records", "sha256"}
            and body["project"] == project and body["schema"] == "edwall.hub.e26.references/1"
            and body["purpose"] == "E26" and type(body["records"]) is list and body["records"])
    payload = {k: v for k, v in body.items() if k != "sha256"}
    require(sha256(dumps(payload).encode()).hexdigest() == body["sha256"])
    keys = {"id", "revision", "document", "tag", "sha256"}
    local = set()
    for row, fields in visible(db, user, "link"):
        area = json.loads(row["area"])
        if area["project"] == project and area["object_type"] == "passport" and keys <= fields.keys():
            local.add(dumps({key: fields[key] for key in keys}))
    requested = {dumps(r) for r in body["records"]}
    require(len(requested) == len(body["records"]) and requested <= local)
    return {"verified": len(requested), "sha256": body["sha256"]}


def attachment(db, user, ref):
    return attachment_file(db, user, ref)[0]


def attachment_metadata(fields):
    """Name only the permitted fields of the canonical extract checked by visible()."""
    ident, revision = fields.get("id"), fields.get("revision")
    if (fields.get("object_type") == "epc" and isinstance(ident, str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}-EPC-[0-9]{4}", ident)
            and isinstance(revision, str) and re.fullmatch("[0-9]{2}", revision)):
        return "application/json", f"{ident}-R{revision}.json"
    return "application/octet-stream", "source.bin"


def attachment_file(db, user, ref):
    require(re.fullmatch("[a-f0-9]{32}", ref))
    row = next(visible(db, user, "attachment", ref), None)
    require(row and "attachment" in json.loads(row[0]["fields"]))
    raw = db.execute("SELECT bytes FROM original WHERE id=?", (row[0]["blob"],)).fetchone()[0]
    return raw, *attachment_metadata(row[1])


def change_set(db, user, body):
    """Activate or revoke several grants for one recipient in one transaction."""
    keys = body.get("ids")
    require(set(body) == {"action", "ids"} and body["action"] in ("apply", "revoke")
            and isinstance(keys, list) and 0 < len(keys) <= 1000
            and all(isinstance(k, str) and re.fullmatch("[0-9a-f]{32}", k) for k in keys)
            and len(keys) == len(set(keys)))
    subject = None
    for key in keys:
        row = db.execute("SELECT subject FROM local_grant WHERE id=?", (key,)).fetchone()
        require(row and (subject is None or subject == row[0]))
        subject = row[0]
        policy(db, user, {"action": body["action"], "id": key}, invalidate_session=False)
    invalidate(db, subject)
    return {"epoch": epoch(db, subject), "changed": len(keys)}


def project_fields(db, user, project, body):
    """Project one complete local grant. The request cannot appoint a principal."""
    require(set(body) == {"version", "scope", "action", "fields", "epoch"}
            and body["version"] == "scope-1" and type(body["epoch"]) is int
            and 1 <= body["epoch"] == user["epoch"] <= 9007199254740991
            and isinstance(body["action"], str) and body["action"] in READ
            and isinstance(body["scope"], dict) and set(body["scope"]) == DIMENSIONS
            and body["scope"]["project"] == project)
    fields = body["fields"]
    _selection(fields, FIELDS - {"attachment"})
    for row, values in visible(db, user, body["action"]):
        if json.loads(row["area"]) == body["scope"] and values.keys() >= set(fields):
            if body["action"] == "count":
                return {"count": 1}
            return {"fields": {key: values[key] for key in fields}, "epoch": user["epoch"]}
    raise PermissionError("ACCESS_DENIED")
