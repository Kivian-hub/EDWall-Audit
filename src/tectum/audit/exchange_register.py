"""Workspace-bound, append-only exchange journal. Receipts do not change review decisions."""

import hmac
import json

from . import return_request
from .exchange import ExchangeError, check_package, inspect, require
from .server import encode, now


def initialize(db):
    return_request.initialize(db)
    # The database is bound to one project, scope and organization by Workspace.
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_receipt (
        sample INTEGER NOT NULL, generation INTEGER NOT NULL, direction TEXT NOT NULL,
        kind TEXT NOT NULL, package TEXT NOT NULL, revision TEXT NOT NULL, pin TEXT NOT NULL,
        receipt TEXT NOT NULL, original TEXT NOT NULL,
        PRIMARY KEY(sample,package,revision), UNIQUE(sample,generation), UNIQUE(sample,pin))""")
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_pin (
        sample INTEGER NOT NULL, package TEXT NOT NULL, revision TEXT NOT NULL, pin TEXT NOT NULL,
        PRIMARY KEY(sample,package,revision))""")
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_event (
        sample INTEGER NOT NULL, direction TEXT NOT NULL, event TEXT NOT NULL)""")


class ExchangeRegister:
    def __init__(self, store, project, scope, training):
        self.store, self.project, self.scope, self.training = store, project, scope, training

    def generation(self, db):
        return db.execute("SELECT COALESCE(MAX(generation),0) FROM exchange_receipt WHERE sample=?",
                          (self.training,)).fetchone()[0]

    def check(self, db, direction, body):
        def registered(pin):
            row = db.execute("SELECT original FROM exchange_receipt WHERE sample=? AND pin=?",
                             (self.training, pin)).fetchone()
            if row:
                original = json.loads(row["original"])
                envelope = {key: original[key] for key in ("manifest", "files")}
                item = inspect(envelope, self.project, self.scope, self.training)
                require(item.packet.manifest_sha256 == pin, "DIGEST_MISMATCH")
                return item
            return None

        result = check_package(body, direction, self.project, self.scope, self.training, registered,
                               lambda pin: return_request.lookup(db, pin))
        require(result[0].packet.synthetic == self.training, "SAMPLE_MISMATCH")
        return result

    def read(self, direction, query, account):
        with self.store.db() as db:
            if query:
                if account["role"] != "author":
                    raise PermissionError("ACCESS_DENIED")
                require(query.keys() == {"kind", "packageId", "revision"}
                        and all(len(values) == 1 and values[0] for values in query.values()))
                row = db.execute("""SELECT original,pin FROM exchange_receipt WHERE sample=? AND direction=?
                    AND kind=? AND package=? AND revision=?""",
                    (self.training, direction, query["kind"][0], query["packageId"][0], query["revision"][0])).fetchone()
                if not row:
                    raise ExchangeError("PACKAGE_NOT_FOUND", 404)
                original = json.loads(row["original"])
                item, _, _ = self.check(db, direction, original)
                require(item.packet.manifest_sha256 == row["pin"], "DIGEST_MISMATCH")
                return original
            params = self.training, direction
            receipts = [json.loads(row[0]) for row in db.execute(
                "SELECT receipt FROM exchange_receipt WHERE sample=? AND direction=? ORDER BY generation DESC", params)]
            events = [json.loads(row[0]) for row in db.execute(
                "SELECT event FROM exchange_event WHERE sample=? AND direction=? ORDER BY rowid DESC LIMIT 100", params)]
            return {"generation": self.generation(db), "receipts": receipts, "events": events,
                    "trainingOnly": self.training}

    def submit(self, direction, body, account, authorize, *, preview):
        if account["role"] != "author":
            raise PermissionError("ACCESS_DENIED")
        require(isinstance(body, dict))
        original = dict(body)
        if not preview:
            expected = original.pop("expectedGeneration", None)
            token = original.pop("previewId", None)
            require(type(expected) is int and expected >= 0 and isinstance(token, str) and token.isascii(),
                    "PREVIEW_REQUIRED")
        with self.store.db(write=not preview) as db:
            item, summary, parents = self.check(db, direction, original)
            packet = item.packet
            current = self.generation(db)
            # Do not let an authenticated user activate another author's preview, a different
            # revision or a different package with the same row count. Pins cover every file.
            binding = [self.project, self.scope, self.training, account["name"], direction,
                       original["kind"], packet.manifest_sha256, current if preview else expected]
            proof = hmac.digest(account["salt"], encode(binding).encode(), "sha256").hex()
            previous = db.execute("SELECT receipt FROM exchange_receipt WHERE sample=? AND package=? AND revision=?",
                                  (self.training, packet.package_id, packet.revision)).fetchone()
            packets = [packet, *(parent.packet for parent in parents.values())]
            conflict = False
            for entry in packets:
                row = db.execute("SELECT pin FROM exchange_pin WHERE sample=? AND package=? AND revision=?",
                                 (self.training, entry.package_id, entry.revision)).fetchone()
                if row and row["pin"] != entry.manifest_sha256:
                    conflict = True
            if not authorize(db):
                raise PermissionError("ACCESS_DENIED")
            info = {"projectId": self.project, "scope": self.scope, "kind": original["kind"],
                    "packageId": packet.package_id, "revision": packet.revision, "direction": direction,
                    "manifestSha256": packet.manifest_sha256, "trainingOnly": self.training, **summary}
            if preview:
                if conflict:
                    raise ExchangeError("IDEMPOTENCY_CONFLICT", 409)
                return 200, {**info, "previewId": proof, "expectedGeneration": current,
                             "duplicate": bool(previous), "additions": int(not previous), "changes": 0,
                             "deletions": 0, "approval": False}

            def event(result):
                data = {key: info[key] for key in ("kind", "packageId", "revision", "manifestSha256")}
                data.update(result=result, actor=account["name"], at=now())
                db.execute("INSERT INTO exchange_event VALUES (?,?,?)", (self.training, direction, encode(data)))

            if conflict:
                event("conflict")
                return 409, {"error": "IDEMPOTENCY_CONFLICT", "generation": current}
            require(hmac.compare_digest(proof, token), "PREVIEW_REQUIRED")
            if previous:
                event("duplicate")
                return 200, {"accepted": False, "duplicate": True, "receipt": json.loads(previous["receipt"]),
                             "generation": current}
            if expected != current:
                event("stale")
                return 409, {"error": "STALE_REVISION", "generation": current}
            receipt = {**info, "generation": current + 1, "actor": account["name"], "at": now(),
                       "receiptId": packet.manifest_sha256, "approval": False}
            for entry in packets:
                db.execute("INSERT OR IGNORE INTO exchange_pin VALUES (?,?,?,?)",
                           (self.training, entry.package_id, entry.revision, entry.manifest_sha256))
            db.execute("INSERT INTO exchange_receipt VALUES (?,?,?,?,?,?,?,?,?)",
                       (self.training, current + 1, direction, original["kind"], packet.package_id,
                        packet.revision, packet.manifest_sha256, encode(receipt), encode(original)))
            event("registered")
            return 201, {"accepted": True, "duplicate": False, "receipt": receipt, "generation": current + 1}
