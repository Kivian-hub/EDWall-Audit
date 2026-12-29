"""Persist scoped observation rounds and user actions using the existing issue ledger."""
from datetime import date
from hashlib import sha256
import json

from .issue_ledger import IssueLedger, OPEN_STATES, issue_id, issue_key
from .server import encode, now

ROLES = {"observe": "author", "assign": "reviewer", "return": "reviewer",
         "retire": "reviewer", "respond": "supplier"}


def text(value, size=256):
    if not isinstance(value, str) or not value.strip() or len(value) > size:
        raise ValueError("INVALID_ISSUE_FIELD")
    return value


def version(case):
    return len(case["timeline"])


def apply(ledger, command, actor, at):
    action = command["action"]
    if action == "observe":
        run, supplier = text(command["run"]), text(command["supplierId"])
        rule = text(command["ruleVersion"])
        rows = command["observations"]
        if type(rows) is not list or len(rows) > 10000 or type(command["full"]) is not bool:
            raise ValueError("INVALID_OBSERVATIONS")
        seen = set()
        batch = []
        for item in rows:
            if not isinstance(item, dict) or item.get("supplierId") != supplier or item.get("scopeId") != command["scopeId"]:
                raise ValueError("ISSUE_SCOPE_MISMATCH")
            row = dict(item, raisedBy=actor, ruleVersion=rule)
            if row.get("outcome") not in ("pass", "unknown", "absent", "fail"):
                raise ValueError("INVALID_OBSERVATIONS")
            seen.add(issue_id(issue_key(row)))
            batch.append(row)
        if command["full"]:
            for cid, case in ledger.cases.items():
                if case["key"]["supplierId"] == supplier and cid not in seen and case["state"] != "retired":
                    batch.append(dict(case["key"], raisedBy=actor, outcome="absent", ruleVersion=rule))
        # A revision name can be reused by a different supplier.
        key = encode([supplier, run])
        changed = ledger.observe(key, batch)
        for case in changed:
            observation = case["observations"][-1]
            case.setdefault("timeline", []).append(dict(action=action, run=run, at=at, actor=actor,
                state=case["state"], outcome=observation["outcome"], episode=case["episode"],
                ruleVersion=rule, refs=observation["refs"]))
            if case["state"] in ("reopened", "corrected"):
                case.pop("assignment", None)
                case.pop("returned", None)
        return
    cid = text(command["caseId"])
    case = ledger.cases.get(cid)
    if case is None or (action == "respond" and case["key"]["supplierId"] != actor):
        raise PermissionError("ACCESS_DENIED")
    if type(command["expected"]) is not int or command["expected"] != version(case):
        raise ValueError("STALE_ISSUE")
    if case["state"] not in OPEN_STATES:
        raise ValueError("ISSUE_NOT_OPEN")
    event = dict(action=action, actor=actor, at=at, episode=case["episode"])
    if action == "assign":
        due = text(command["due"])
        if date.fromisoformat(due).isoformat() != due:
            raise ValueError("INVALID_DUE_DATE")
        case["assignment"] = dict(owner=text(command["owner"]), due=due)
        event.update(case["assignment"])
    else:
        note = text(command["text"], 2048)
        event["text"] = note
        if action == "retire":
            if case["reviewRequired"]:
                raise ValueError("ISSUE_NEEDS_REVIEW")
            ledger.retire(cid, actor=actor, role="reviewer", basis=note)
        elif action == "return":
            case["returned"] = note
        elif action == "respond":
            if not case.get("returned"):
                raise PermissionError("ACCESS_DENIED")
            ledger.supplier_response(cid, actor=actor, role="supplier", text=note)
            case.pop("returned")
    case["timeline"].append(event)


class IssueRegister:
    def __init__(self, store, project, scope):
        self.store, self.project, self.scope = store, project, scope
        with store.db(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS issue_event(
                sequence INTEGER PRIMARY KEY, actor TEXT NOT NULL, action_id TEXT NOT NULL,
                body TEXT NOT NULL, at TEXT NOT NULL, UNIQUE(actor,action_id))""")

    def access(self, account, request=None):
        user, role = account["name"], account["role"]
        if role not in {"author", "reviewer", "reader", "supplier"} or account["scope"] != self.scope:
            raise PermissionError("ACCESS_DENIED")
        with self.store.db(write=request is not None) as db:
            row = db.execute("SELECT role,scope,salt FROM web_account WHERE name=?", (user,)).fetchone()
            if row is None or tuple(row) != (role, self.scope, account["salt"]):
                raise PermissionError("ACCESS_DENIED")
            ledger = IssueLedger()
            for saved in db.execute("SELECT actor,body,at FROM issue_event ORDER BY sequence"):
                apply(ledger, json.loads(saved["body"]), saved["actor"], saved["at"])
            if request is not None:
                action = request.get("action")
                if not isinstance(action, str) or ROLES.get(action) != role:
                    raise PermissionError("ACCESS_DENIED")
                if action == "observe":
                    if request.get("projectId") != self.project or request.get("scopeId") != self.scope:
                        raise ValueError("ISSUE_SCOPE_MISMATCH")
                    rows = request.get("observations")
                    if not isinstance(rows, list) or not all(type(r) is dict for r in rows):
                        raise ValueError("INVALID_OBSERVATIONS")
                    request = dict(request, observations=sorted(rows, key=lambda r: issue_id(issue_key(r))))
                    key = "run-" + sha256(encode([text(request["supplierId"]), text(request["run"])]).encode()).hexdigest()
                    if db.execute("SELECT 1 FROM issue_event WHERE action_id=? AND actor<>?", (key, user)).fetchone():
                        raise ValueError("IDEMPOTENCY_CONFLICT")
                else:
                    key = "action-" + text(request["requestId"])
                body = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
                old = db.execute("SELECT body FROM issue_event WHERE actor=? AND action_id=?", (user, key)).fetchone()
                if old:
                    if old[0] != body:
                        raise ValueError("IDEMPOTENCY_CONFLICT")
                else:
                    at = now()
                    apply(ledger, request, user, at)
                    db.execute("INSERT INTO issue_event(actor,action_id,body,at) VALUES (?,?,?,?)", (user, key, body, at))
            results = []
            for cid, case in ledger.cases.items():
                if role == "supplier" and (case["key"]["supplierId"] != user or not case.get("returned")):
                    continue
                timeline = case["timeline"]
                if role == "supplier":
                    timeline = [event for event in timeline if event["action"] in ("return", "respond")]
                results.append(dict(caseId=cid, key=case["key"], state=case["state"], episode=case["episode"],
                                    version=version(case), reviewRequired=case["reviewRequired"], timeline=timeline,
                                    assignment=None if role == "supplier" else case.get("assignment"),
                                    returned=case.get("returned")))
            return results
