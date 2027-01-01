"""Review pinned E11 observations and export an immutable E16 to Handover."""
from base64 import b64decode
from collections import Counter
from datetime import datetime
from io import BytesIO
import json
import re
from zipfile import ZIP_DEFLATED, ZipFile

from .projection import build_local_projection, to_contracts_payload
from .server import digest, encode, now

PAYLOAD = "data/payload.json"
MAX_OBSERVATIONS = 2_000
OBSERVATION_FIELDS = {"objectId", "classId", "status", "evidence"}
VALUE_FIELDS = {"propertyId", "raw", "value", "unit"}
LINK_FIELDS = {"relationId", "targetId"}


def decode(envelope):
    if (not isinstance(envelope, dict) or envelope.keys() != {"manifest", "files"}
            or not isinstance(envelope["files"], dict)):
        raise ValueError("E16_INVALID_ENVELOPE")
    return (b64decode(envelope["manifest"], validate=True),
            {path: b64decode(content, validate=True) for path, content in envelope["files"].items()})


def reference(packet):
    return {"projectId": packet.project_id, "packageId": packet.package_id,
            "revision": packet.revision, "kind": packet.kind, "manifestSha256": packet.manifest_sha256}


def _check_handover_rows(rows):
    """Keep one class per object and never turn a missing value into an agreement."""
    classes = {}
    for row in rows:
        if row["status"] == "rejected":
            continue
        if classes.setdefault(row["objectId"], row["classId"]) != row["classId"]:
            raise ValueError("E16_OBJECT_CLASS_CONFLICT")
        if row["status"] in ("checked", "agreed") and "value" in row:
            if not isinstance(row["value"], str) or not row["value"].strip():
                raise ValueError("E16_EMPTY_VALUE")


def prepare_observations(packed, packet, members):
    rows = json.loads(packed)["observations"]
    if not 0 < len(rows) <= MAX_OBSERVATIONS:
        raise ValueError("E16_OBSERVATION_LIMIT")
    hashes = {name: digest(raw) for name, raw in members.items()}
    candidates = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("E16_INVALID_OBSERVATION")
        is_link = "relationId" in row
        fields = LINK_FIELDS if is_link else VALUE_FIELDS
        if (row.keys() - {"decisionId"} != OBSERVATION_FIELDS | fields
                or row["status"] not in ("checked", "candidate", "observed", "disputed", "rejected")
                or row.get("decisionId") is not None):
            raise ValueError("E16_INVALID_OBSERVATION")
        evidence = row["evidence"]
        if not isinstance(evidence, dict) or not isinstance(evidence.get("locator"), str):
            raise ValueError("E16_ORIGINAL_REQUIRED")
        locator = evidence["locator"]
        path, separator, position = locator.partition("#")
        if (path == PAYLOAD or not separator or not position.strip() or path not in members
                or evidence.get("fileSha256") != hashes[path]):
            raise ValueError("E16_ORIGINAL_REQUIRED")
        candidate = {key: row[key] for key in {"objectId", "classId", "status"} | fields}
        candidate["evidence"] = {"inputId": packet.package_id, "inputRevision": packet.revision,
                                 "fileSha256": hashes[PAYLOAD], "locator": f"{PAYLOAD}#/observations/{index}"}
        key = ((row["objectId"], row["relationId"], row["targetId"]) if is_link
               else (row["objectId"], row["propertyId"]))
        candidates.append({"index": index, "key": list(key), "sourceLocator": locator, "candidate": candidate})
    build_local_projection([row["candidate"] for row in candidates], purpose="E11")
    _check_handover_rows(row["candidate"] for row in candidates)
    counts = Counter(tuple(row["key"]) for row in candidates if row["candidate"]["status"] != "rejected")
    for entry in candidates:
        candidate = entry["candidate"]
        if counts[tuple(entry["key"])] > 1 and candidate["status"] != "rejected":
            candidate["status"] = "disputed"
        entry["eligible"] = candidate["status"] == "checked"
    return candidates


def export_package(record, decision, inspect):
    approved = set(decision["approved"])
    candidates = [row["candidate"] | {"status": "agreed", "decisionId": decision["id"]}
                  if row["index"] in approved else row["candidate"] for row in record["observations"]]
    # Drafts can predate the intake guard. Validate the selected rows again
    # before persisting a decision, without rewriting any existing archive.
    _check_handover_rows(row for row in candidates if row["status"] == "agreed")
    payload = to_contracts_payload(build_local_projection(candidates, purpose="E16"))
    files = {PAYLOAD: encode(payload).encode(), "data/review.json": encode(decision).encode()}
    if "inspection" in record:
        files["data/inspection.json"] = encode(record["inspection"]).encode()
    parent = record["observationsPin"]
    package_id = "E16-" + digest(encode([parent["projectId"], parent["packageId"]]).encode())[:24]
    manifest = encode({"schemaVersion": "0.1.0", "payloadVersion": "0.1.0", "kind": "validated",
                       "producer": "edwall-audit", "profileVersion": "0.1.0", "purpose": "E16",
                       "projectId": parent["projectId"], "packageId": package_id, "revision": parent["revision"],
                       "createdAt": datetime.fromisoformat(decision["at"]).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "scope": record["scope"],
                       "inputs": [record["standardPin"], parent], "completeness": "complete",
                       "limitations": ["Projection contains only observations approved for this release."],
                       "synthetic": record["synthetic"],
                       "files": [{"path": name, "bytes": len(raw), "sha256": digest(raw)}
                                 for name, raw in files.items()]}).encode()
    packet = inspect(manifest, files, project_id=parent["projectId"], purpose="E16",
                     training=record["synthetic"])
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", manifest)
        for name, raw in files.items():
            archive.writestr("files/" + name, raw)
    return stream.getvalue(), reference(packet)


class E16Register:
    def __init__(self, store, project, scope, *, training=False, expected_manifest_sha256=None,
                 inspection_policy=None):
        # Only the recipient's deployment may supply this pin, never a submitted envelope.
        if expected_manifest_sha256 is not None and (
                not isinstance(expected_manifest_sha256, str)
                or not re.fullmatch("[0-9a-f]{64}", expected_manifest_sha256)):
            raise ValueError("E04_INVALID_TRUST_PIN")
        self.expected_manifest_sha256 = expected_manifest_sha256
        self.inspection_policy = inspection_policy
        if inspection_policy is not None:
            from ._wire.inspection import read_policy
            policy = read_policy(inspection_policy)
            if not training or (project, scope, expected_manifest_sha256) != (
                    policy["projectId"], policy["scope"], policy["manifestSha256"]):
                raise ValueError("E04_INVALID_TRUST_PIN")
        self.store, self.project, self.scope, self.training = store, project, scope, training
        with store.db(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS e16_review (
                id TEXT PRIMARY KEY, package_id TEXT NOT NULL, revision TEXT NOT NULL,
                author TEXT NOT NULL, inputs TEXT NOT NULL, record TEXT NOT NULL,
                decision TEXT, release TEXT, archive BLOB, UNIQUE(package_id, revision)
            )""")

    def importer(self):
        # Validate with the same in-package rules used during intake.
        from ._wire.package import inspect_package
        return inspect_package

    def _inspect(self, body):
        if body.keys() != {"E04", "E11"}:
            raise ValueError("E16_INVALID_ENVELOPE")
        inspect = self.importer()
        pins = {}
        for name in ("E04", "E11"):
            raw, members = decode(body[name])
            trust = {}
            if name == "E04":
                standard_files = members
                trust = {"expected_scope": self.scope,
                         "expected_manifest_sha256": self.expected_manifest_sha256}
                if self.inspection_policy is not None:
                    trust["expected_profile_version"] = "0.2.0"
                # Enforce a configured pin even for the legacy profile, which does
                # not itself require one. Prevent downgrade to an unpinned E04.
                if self.expected_manifest_sha256 and digest(raw) != self.expected_manifest_sha256:
                    raise ValueError("E04_DIGEST_MISMATCH")
            packet = inspect(raw, members, project_id=self.project, purpose=name,
                             training=self.training, **trust)
            if packet.partial or json.loads(raw)["scope"] != self.scope:
                raise ValueError("E16_INPUT_SCOPE_OR_COMPLETENESS")
            pins[name] = packet
        standard, observations = pins["E04"], pins["E11"]
        if standard.inputs or observations.inputs != (standard.reference,) or standard.synthetic != observations.synthetic:
            raise ValueError("E16_PARENT_MISMATCH")
        entries = prepare_observations(members[PAYLOAD], observations, members)
        record = {"standardPin": reference(standard), "observationsPin": reference(observations),
                  "scope": self.scope, "synthetic": observations.synthetic, "observations": entries}
        if self.inspection_policy is not None:
            from ._wire.inspection import inspect_facts
            report = inspect_facts(self.inspection_policy, standard, standard_files, observations,
                                   members, scope=self.scope)
            record["inspection"] = report
            selected = set(report["selected"])
            for item in entries:
                item["eligible"] = item["eligible"] and item["index"] in selected
        return observations, record

    def submit(self, body, actor):
        observations, record = self._inspect(body)
        key = observations.manifest_sha256
        with self.store.db(write=True) as db:
            prior = db.execute("SELECT id,record FROM e16_review WHERE package_id=? AND revision=?",
                               (observations.package_id, observations.revision)).fetchone()
            if prior:
                if prior["id"] != key or json.loads(prior["record"]) != record:
                    raise ValueError("E16_REVISION_CONFLICT")
            else:
                db.execute("""INSERT INTO e16_review(id,package_id,revision,author,inputs,record)
                             VALUES (?,?,?,?,?,?)""",
                           (key, observations.package_id, observations.revision, actor, encode(body), encode(record)))
        return self.get(key)

    def list(self):
        with self.store.db() as db:
            return [dict(row) for row in db.execute("""SELECT id,package_id,revision,author,
                 CASE WHEN release IS NOT NULL THEN 'published'
                      WHEN decision IS NOT NULL THEN 'changes_requested' ELSE 'pending' END AS state
                 FROM e16_review ORDER BY rowid DESC LIMIT 100""")]

    def _read(self, db, key, columns="author,record,decision,release"):
        row = db.execute(f"SELECT {columns} FROM e16_review WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("E16_REVIEW_NOT_FOUND")
        return row

    def get(self, key):
        with self.store.db() as db:
            author, record, decision, release = self._read(db, key)
        return {"id": key, "author": author, **json.loads(record),
                "decision": json.loads(decision) if decision else None,
                "release": json.loads(release) if release else None}

    def review(self, key, body, reviewer):
        approved, reason, outcome = body["approved"], body["reason"], body["outcome"]
        if (type(approved) is not list or not all(type(index) is int for index in approved)
                or len(set(approved)) != len(approved) or not isinstance(reason, str)
                or not 0 < len(reason.strip()) <= 2000 or outcome not in ("publish", "changes_requested")
                or bool(approved) != (outcome == "publish")):
            raise ValueError("E16_INVALID_REVIEW")
        intent = {"reviewer": reviewer, "approved": sorted(approved), "reason": reason.strip(), "outcome": outcome}
        with self.store.db(write=True) as db:
            author, raw, saved, _ = self._read(db, key)
            if author.strip().casefold() == reviewer.strip().casefold():
                raise PermissionError("E16_SELF_REVIEW")
            if saved:
                previous = json.loads(saved)
                if any(previous[field] != value for field, value in intent.items()):
                    raise ValueError("E16_REVISION_CONFLICT")
            else:
                record = json.loads(raw)
                if (self.expected_manifest_sha256 and
                        record["standardPin"]["manifestSha256"] != self.expected_manifest_sha256):
                    raise ValueError("E04_DIGEST_MISMATCH")
                eligible = {item["index"] for item in record["observations"] if item["eligible"]}
                if not set(approved) <= eligible:
                    raise ValueError("E16_INELIGIBLE_OBSERVATION")
                decision = intent | {"id": "DEC-" + key[:24], "at": now(), "observationsPin": record["observationsPin"]}
                if outcome == "publish" and ("inspection" in record or self.inspection_policy is not None):
                    from ._wire.assurance import permitted
                    inputs, = self._read(db, key, "inputs")
                    _, replay = self._inspect(json.loads(inputs))
                    report = replay.get("inspection")
                    if (not report or replay != record or not report["eligible"]
                            or report["selected"] != sorted(approved)):
                        raise ValueError("E16_REQUIREMENTS_OPEN")
                    if (not permitted("reviewer", "confirm", reviewer, author)
                            or any(str(r.get("author", "")).strip().casefold() == reviewer.strip().casefold()
                                   for r in report["checks"])):
                        raise PermissionError("E16_SELF_REVIEW")
                    decision.update(author=author, policySha256=report["policySha256"])
                archive, release = (export_package(record, decision, self.importer())
                                    if outcome == "publish" else (None, None))
                db.execute("UPDATE e16_review SET decision=?,release=?,archive=? WHERE id=?",
                           (encode(decision), encode(release) if release else None, archive, key))
        return self.get(key)

    def archive(self, key):
        with self.store.db() as db:
            row = self._read(db, key, "archive")
            if row["archive"] is None:
                raise ValueError("E16_NOT_PUBLISHED")
            return row["archive"]

    def original(self, key, index):
        with self.store.db() as db:
            row = self._read(db, key, "record,inputs")
        observations = json.loads(row["record"])["observations"]
        if not 0 <= index < len(observations):
            raise ValueError("E16_REVIEW_NOT_FOUND")
        path = observations[index]["sourceLocator"].partition("#")[0]
        return b64decode(json.loads(row["inputs"])["E11"]["files"][path], validate=True)
