"""Persistent AU-3 job service for the local Server operator."""

import argparse
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from .job_lock import WorkerActive, acquire
from .profile import validate_profile
from .tabular import check_model_project, load_table


ARTIFACTS = ("report.json", "reconciliation.json", "detail.csv")
MAX_INPUT = 32 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id TEXT NOT NULL, revision INTEGER NOT NULL, version TEXT NOT NULL, body TEXT NOT NULL,
    sha TEXT NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL,
    PRIMARY KEY(id, revision), UNIQUE(id, version)
);
CREATE TABLE IF NOT EXISTS job (
    id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, profile_revision INTEGER NOT NULL,
    scope TEXT NOT NULL, as_of TEXT NOT NULL, actor TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','cancelled')),
    revision INTEGER NOT NULL, exit_code INTEGER, report_sha TEXT,
    FOREIGN KEY(profile_id, profile_revision) REFERENCES profile(id, revision)
);
CREATE TABLE IF NOT EXISTS input (
    job_id TEXT NOT NULL REFERENCES job(id), position INTEGER NOT NULL,
    name TEXT NOT NULL, sha TEXT NOT NULL, bytes BLOB NOT NULL,
    PRIMARY KEY(job_id, position)
);
CREATE TABLE IF NOT EXISTS artifact (
    job_id TEXT NOT NULL REFERENCES job(id), name TEXT NOT NULL,
    sha TEXT NOT NULL, bytes BLOB NOT NULL, PRIMARY KEY(job_id, name)
);
CREATE TABLE IF NOT EXISTS event (
    seq INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES job(id),
    kind TEXT NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_request (
    scope TEXT NOT NULL, actor TEXT NOT NULL, idem_key TEXT NOT NULL,
    request_sha TEXT NOT NULL, job_id TEXT NOT NULL REFERENCES job(id),
    PRIMARY KEY(scope, actor, idem_key)
);
CREATE TABLE IF NOT EXISTS idempotency (
    job_id TEXT NOT NULL REFERENCES job(id), actor TEXT NOT NULL, idem_key TEXT NOT NULL,
    request_sha TEXT NOT NULL, response TEXT NOT NULL, at TEXT NOT NULL,
    PRIMARY KEY(job_id, actor, idem_key)
);
"""


def digest(data):
    return sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def read_input(path):
    path = Path(path)
    with path.open("rb") as stream:
        content = stream.read(MAX_INPUT + 1)
    if len(content) > MAX_INPUT:
        raise ValueError(f"Input exceeds 32 MiB: {path.name}")
    return path.name, digest(content), content


class AuditServer:
    def __init__(self, database):
        self.path = Path(database).resolve()
        self.locks = self.path.with_name(self.path.name + ".locks")
        with self.db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def db(self, *, write=False):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def register(self, saved, *, expected, actor):
        portable = isinstance(saved, dict) and saved.get("format") == "audit-portable-profile-1"
        profile = saved["profile"] if portable else saved
        validate_profile(profile)
        selection = saved["inputSelection"] if portable else {
            "sourceSheet": None, "rightSheets": [None] * len(profile["steps"]),
        }
        sheets = [selection["sourceSheet"], *selection["rightSheets"]]
        if (len(sheets) != len(profile["steps"]) + 1
                or any(sheet is not None and (not isinstance(sheet, str) or not sheet.strip()) for sheet in sheets)):
            raise ValueError("INVALID_SHEET_SELECTION")
        definition = {"profile": profile, "inputSelection": selection}
        if portable and "calculationOptions" in saved:
            if not isinstance(saved["calculationOptions"], dict):
                raise ValueError("INVALID_CALCULATION_OPTIONS")
            definition["calculationOptions"] = saved["calculationOptions"]
        body = encode(definition)
        key, version = profile["profileId"], profile["version"]
        sha = digest(body.encode("utf-8"))
        with self.db(write=True) as db:
            prior = db.execute("SELECT revision, sha FROM profile WHERE id=? AND version=?", (key, version)).fetchone()
            if prior:
                if prior["sha"] != sha:
                    raise ValueError("PROFILE_VERSION_CONFLICT")
                return {"id": key, "revision": prior["revision"], "sha256": sha}
            current = db.execute("SELECT COALESCE(MAX(revision),0) FROM profile WHERE id=?", (key,)).fetchone()[0]
            if current != expected:
                raise ValueError("STALE_PROFILE")
            revision = current + 1
            db.execute("INSERT INTO profile VALUES (?,?,?,?,?,?,?)", (key, revision, version, body, sha, actor, now()))
        return {"id": key, "revision": revision, "sha256": sha}

    def _profile(self, db, key, revision):
        row = db.execute("SELECT * FROM profile WHERE id=? AND revision=?", (key, revision)).fetchone()
        if row is None:
            raise ValueError("PROFILE_NOT_FOUND")
        return row

    def profile(self, key, revision):
        with self.db() as db:
            row = dict(self._profile(db, key, revision))
            row["body"] = json.loads(row["body"])
            return row

    def _event(self, db, job_id, kind, actor, **detail):
        db.execute("INSERT INTO event(job_id,kind,actor,at,detail) VALUES (?,?,?,?,?)",
                   (job_id, kind, actor, now(), encode(detail)))

    def _model_project(self, scope):
        # A web workspace has a separate access scope. A standalone job
        # uses its local comparison scope as its project identifier.
        with self.db() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_workspace'").fetchone():
                return db.execute("SELECT project FROM web_workspace WHERE singleton=1").fetchone()[0]
            return scope

    def enqueue(self, key, revision, source, right, *, actor, scope, as_of, compare=None, shares=None,
                idempotency_key=None, authorize=None):
        if idempotency_key is not None and (type(idempotency_key) is not str
                or not idempotency_key.strip() or len(idempotency_key) > 256):
            raise ValueError("INVALID_IDEMPOTENCY_KEY")
        if not scope.strip():
            raise ValueError("Scope is required")
        parsed = datetime.strptime(as_of, "%Y-%m-%dT%H:%M:%SZ")
        if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != as_of:
            raise ValueError("Expected canonical UTC time")
        saved = self.profile(key, revision)["body"]
        profile = saved["profile"]
        selection = saved["inputSelection"]
        sheets = [selection["sourceSheet"], *selection["rightSheets"]]
        project = self._model_project(scope)
        rows = []
        for index, (path, ref) in enumerate(zip(
                [source, *right], [profile["sourceRef"], *(step["rightRef"] for step in profile["steps"])],
                strict=True)):
            name, sha, content = read_input(path)
            if sha != ref["sha256"]:
                raise ValueError(f"SOURCE_HASH_MISMATCH: {name}")
            # Validate the same bytes we are about to persist, including
            # when the source path is replaced by another process.
            table = load_table(path, version=ref["version"], sheet=sheets[index] or None)
            if table.sha256 != sha:
                raise ValueError(f"SOURCE_HASH_MISMATCH: {name}")
            check_model_project(table, project)
            rows.append((index, name, sha, content))
        for index, optional in ((-1, compare), (-2, shares)):
            if optional is not None:
                rows.append((index, *read_input(optional)))
        job_id = uuid4().hex
        with self.db(write=True) as db:
            if authorize and not authorize(db):
                raise PermissionError("ACCESS_DENIED")
            if idempotency_key is not None:
                request = digest(encode([key, revision, as_of, [row[:3] for row in rows]]).encode("utf-8"))
                prior = db.execute(
                    "SELECT request_sha, job_id FROM job_request WHERE scope=? AND actor=? AND idem_key=?",
                    (scope, actor, idempotency_key)).fetchone()
                if prior:
                    if prior["request_sha"] != request:
                        raise ValueError("IDEMPOTENCY_CONFLICT")
                    return prior["job_id"]
            db.execute("INSERT INTO job VALUES (?,?,?,?,?,?, 'queued',1,NULL,NULL)",
                       (job_id, key, revision, scope, as_of, actor))
            db.executemany("INSERT INTO input VALUES (?,?,?,?,?)", ((job_id, *row) for row in rows))
            self._event(db, job_id, "queued", actor, profileRevision=revision)
            if idempotency_key is not None:
                db.execute("INSERT INTO job_request VALUES (?,?,?,?,?)",
                           (scope, actor, idempotency_key, request, job_id))
        return job_id

    def _job(self, db, job_id):
        row = db.execute("SELECT * FROM job WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("JOB_NOT_FOUND")
        return dict(row)

    def status(self, job_id):
        with self.db() as db:
            return self._status(db, job_id)

    def check_interruption(self, db, job):
        """Describe a stopped attempt without changing its durable state."""
        attempt = db.execute(
            "SELECT detail FROM event WHERE job_id=? AND kind='running' ORDER BY seq DESC LIMIT 1",
            (job["id"],)).fetchone()
        if attempt and json.loads(attempt["detail"]).get("workerLock") == 1:
            try:
                with acquire(self.locks, job["id"]):
                    job["interruption"] = "worker_stopped"
            except WorkerActive:
                pass

    def _status(self, db, job_id):
        job = self._job(db, job_id)
        profile = self._profile(db, job["profile_id"], job["profile_revision"])
        job["profile_version"] = profile["version"]
        job["profile_sha"] = profile["sha"]
        job["inputs"] = [dict(row) for row in db.execute(
            "SELECT position,name,sha FROM input WHERE job_id=? ORDER BY position", (job_id,))]
        job["artifacts"] = [dict(row) for row in db.execute(
            "SELECT name,sha FROM artifact WHERE job_id=? ORDER BY name", (job_id,))]
        job["events"] = [{**event, "detail": json.loads(event["detail"])} for event in map(dict, db.execute(
            "SELECT seq,kind,actor,at,detail FROM event WHERE job_id=? ORDER BY seq", (job_id,)))]
        if job["state"] == "running":
            self.check_interruption(db, job)
        if job["state"] == "cancelled":
            event = next((event for event in reversed(job["events"]) if event["kind"] == "cancelled"), None)
            if event:
                job["interruption"] = event["detail"].get("interruption", "cancelled")
        return job

    def cancel(self, job_id, *, actor, expected=None):
        with self.db(write=True) as db:
            job = self._job(db, job_id)
            if job["state"] == "cancelled":
                return
            if expected is not None and job["revision"] != expected:
                raise ValueError("STALE_JOB")
            if job["state"] not in {"queued", "running"}:
                raise ValueError("JOB_ALREADY_FINISHED")
            db.execute("UPDATE job SET state='cancelled', revision=revision+1 WHERE id=?", (job_id,))
            self._event(db, job_id, "cancelled", actor, fromState=job["state"])

    def uncancel(self, job_id, *, expected, actor):
        """Undo a cancellation after any worker for the job has released its lock."""
        with self.db() as db:
            job = self._job(db, job_id)
            if job["revision"] != expected:
                raise ValueError("STALE_JOB")
            if job["state"] != "cancelled":
                raise ValueError("JOB_NOT_CANCELLED")
            event = db.execute(
                "SELECT detail FROM event WHERE job_id=? AND kind='cancelled' ORDER BY seq DESC LIMIT 1",
                (job_id,),
            ).fetchone()
            if event is None:
                raise ValueError("UNDO_CANCEL_UNSUPPORTED")
            from_state = json.loads(event["detail"]).get("fromState")
            if from_state not in {"queued", "running"}:
                raise ValueError("UNDO_CANCEL_UNSUPPORTED")
        lock = None
        if from_state == "running":
            # A running worker first sees the cancellation, terminates its process and
            # releases this OS lock. WORKER_ACTIVE means "still stopping; retry".
            lock = acquire(self.locks, job_id)
        try:
            with self.db(write=True) as db:
                job = self._job(db, job_id)
                if job["revision"] != expected:
                    raise ValueError("STALE_JOB")
                if job["state"] != "cancelled":
                    raise ValueError("JOB_NOT_CANCELLED")
                current = db.execute(
                    "SELECT detail FROM event WHERE job_id=? AND kind='cancelled' ORDER BY seq DESC LIMIT 1",
                    (job_id,),
                ).fetchone()
                if current is None or json.loads(current["detail"]).get("fromState") != from_state:
                    raise ValueError("STALE_JOB")
                db.execute("UPDATE job SET state='queued', revision=revision+1 WHERE id=?", (job_id,))
                self._event(db, job_id, "cancel_undone", actor,
                            cancelledRevision=expected, fromState=from_state)
        finally:
            if lock is not None:
                lock.close()

    def _claim(self, actor, job_id=None, authorize=None):
        lock = None
        try:
            with self.db(write=True) as db:
                if job_id is None:
                    row = db.execute("SELECT id FROM job WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
                else:
                    row = db.execute("SELECT id FROM job WHERE state='queued' AND id=?", (job_id,)).fetchone()
                if row is None:
                    return None
                job_id = row["id"]
                if authorize and not authorize(db):
                    return None
                lock = acquire(self.locks, job_id)
                db.execute("UPDATE job SET state='running', revision=revision+1 WHERE id=?", (job_id,))
                self._event(db, job_id, "running", actor, workerLock=1)
                job = self._job(db, job_id)
            return job, lock
        except BaseException:
            if lock is not None:
                lock.close()
            raise

    def recover(self, job_id, *, expected, actor):
        """Requeue a persisted running job only after its worker lock is released."""
        with self.db(write=True) as db:
            job = self._job(db, job_id)
            if job["revision"] != expected:
                raise ValueError("STALE_JOB")
            if job["state"] != "running":
                raise ValueError("JOB_NOT_RUNNING")
            attempt = db.execute("SELECT detail FROM event WHERE job_id=? AND kind='running' ORDER BY seq DESC LIMIT 1",
                                 (job_id,)).fetchone()
            if attempt is None or json.loads(attempt["detail"]).get("workerLock") != 1:
                raise ValueError("WORKER_LOCK_UNAVAILABLE")
            with acquire(self.locks, job_id):
                db.execute("UPDATE job SET state='queued', revision=revision+1 WHERE id=?", (job_id,))
                self._event(db, job_id, "recovered", actor, interruptedRevision=expected)

    def work_one(self, *, actor, job_id=None, authorize=None):
        claim = self._claim(actor, job_id, authorize)
        if claim is None:
            return None
        job, lock = claim
        with lock:
            return self._work_claim(job, actor, authorize)

    def _work_claim(self, job, actor, authorize=None):
        try:
            code, files = self._calculate(job, actor, authorize)
        except (OSError, ValueError, KeyError) as exc:
            code, files = 1, {"stderr.log": str(exc).encode("utf-8")}
        job_id = job["id"]
        with self.db(write=True) as db:
            current = self._job(db, job_id)
            if current["state"] == "running" and current["revision"] == job["revision"]:
                # Commit the permission check and result in one transaction. A revoked or
                # replaced account cannot leave downloadable output, even on a fast run.
                if authorize and not authorize(db):
                    db.execute("UPDATE job SET state='cancelled', revision=revision+1 WHERE id=?", (job_id,))
                    self._event(db, job_id, "cancelled", actor, fromState="running", interruption="access_changed")
                    return self._status(db, job_id)
                complete = code in {0, 2} and all(name in files for name in ARTIFACTS)
                if not complete:
                    files = {name: data for name, data in files.items() if name.endswith(".log")}
                report_sha = digest(files["report.json"]) if complete else None
                state = "completed" if report_sha is not None else "failed"
                db.executemany("INSERT INTO artifact VALUES (?,?,?,?)", (
                    (job_id, name, digest(data), data) for name, data in files.items()))
                db.execute("UPDATE job SET state=?, exit_code=?, report_sha=?, revision=revision+1 WHERE id=?",
                           (state, code, report_sha, job_id))
                self._event(db, job_id, state, actor, exitCode=code, reportSha256=report_sha)
        return self.status(job_id)

    def _calculate(self, job, actor, authorize=None):
        job_id = job["id"]
        with TemporaryDirectory(dir=self.path.parent, prefix=".audit-job-") as workspace:
            root = Path(workspace)
            with self.db() as db:
                inputs = db.execute("SELECT * FROM input WHERE job_id=? ORDER BY position", (job_id,))
                paths = {}
                for item in inputs:
                    name = Path(item["name"])
                    if name.name != item["name"] or name.drive or digest(item["bytes"]) != item["sha"]:
                        raise ValueError("STORED_INPUT_MISMATCH")
                    directory = root / str(item["position"])
                    directory.mkdir()
                    paths[item["position"]] = directory / name
                    paths[item["position"]].write_bytes(item["bytes"])
            saved = self.profile(job["profile_id"], job["profile_revision"])["body"]
            saved.update(format="audit-portable-profile-1", scope=job["scope"], asOf=job["as_of"])
            profile_path = root / "profile.json"
            profile_path.write_text(encode(saved), encoding="utf-8")
            output = root / "output"
            command = [sys.executable, "-B", "-X", "utf8", "-m", "tectum.audit.report",
                       str(profile_path), str(paths[0]), str(output),
                       "--project=" + self._model_project(job["scope"])]
            for index in sorted(key for key in paths if key > 0):
                command.extend(("--right", str(paths[index])))
            for index, option in ((-1, "--compare"), (-2, "--shares")):
                if index in paths:
                    command.extend((option, str(paths[index])))
            stdout, stderr = root / "stdout.log", root / "stderr.log"
            with self.db() as db:
                if self._job(db, job_id)["state"] != "running" or (authorize and not authorize(db)):
                    return None, {}
            with stdout.open("wb") as out, stderr.open("wb") as err, subprocess.Popen(
                command, stdout=out, stderr=err,
            ) as process:
                try:
                    with self.db(write=True) as db:
                        self._event(db, job_id, "process_started", actor, pid=process.pid)
                    while True:
                        try:
                            code = process.wait(timeout=0.05)
                            break
                        except subprocess.TimeoutExpired:
                            with self.db() as db:
                                cancelled = (self._job(db, job_id)["state"] == "cancelled"
                                             or (authorize and not authorize(db)))
                            if cancelled:
                                process.terminate()
                                code = process.wait()
                                with self.db(write=True) as db:
                                    self._event(db, job_id, "process_stopped", actor, pid=process.pid,
                                                exitCode=code)
                                return None, {}
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait()
            files = {log.name: log.read_bytes() for log in (stdout, stderr)}
            if code in {0, 2}:
                files.update({name: (output / name).read_bytes() for name in ARTIFACTS})
            return code, files

    def artifact(self, job_id, name):
        with self.db() as db:
            return self._artifact(db, job_id, name)

    def _artifact(self, db, job_id, name):
        row = db.execute("SELECT sha,bytes FROM artifact WHERE job_id=? AND name=?", (job_id, name)).fetchone()
        if row is None:
            raise ValueError("ARTIFACT_NOT_FOUND")
        if digest(row["bytes"]) != row["sha"]:
            raise ValueError("ARTIFACT_HASH_MISMATCH")
        return row["bytes"]

    def review(self, job_id, *, expected, report_sha, decision, reason, actor, idempotency_key=None):
        if idempotency_key is not None and (
                not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 256
                or not idempotency_key.strip()):
            raise ValueError("INVALID_IDEMPOTENCY_KEY")
        if decision not in {"verified", "changes_requested"} or not reason.strip():
            raise ValueError("REVIEW_REQUIRES_DECISION_AND_REASON")
        request_sha = digest(encode({
            "job": job_id, "expected": expected, "reportSha": report_sha,
            "decision": decision, "reason": reason, "actor": actor,
        }).encode("utf-8"))
        with self.db(write=True) as db:
            if idempotency_key is not None:
                prior = db.execute(
                    "SELECT request_sha,response FROM idempotency WHERE job_id=? AND actor=? AND idem_key=?",
                    (job_id, actor, idempotency_key),
                ).fetchone()
                if prior is not None:
                    if prior["request_sha"] != request_sha:
                        raise ValueError("IDEMPOTENCY_CONFLICT")
                    return json.loads(prior["response"])
            job = self._job(db, job_id)
            if job["revision"] != expected:
                raise ValueError("STALE_JOB")
            if job["state"] != "completed" or job["report_sha"] != report_sha:
                raise ValueError("REPORT_NOT_AVAILABLE")
            if job["actor"].strip().casefold() == actor.strip().casefold():
                raise ValueError("REVIEWER_MUST_DIFFER_FROM_AUTHOR")
            data = self._artifact(db, job_id, "report.json")
            if digest(data) != report_sha:
                raise ValueError("ARTIFACT_HASH_MISMATCH")
            report = json.loads(data)
            if decision == "verified" and (
                report["calculation"].get("approvalBlocked", report["calculation"]["blocked"])
                or report.get("comparison", {}).get("status") == "VIEW_MISMATCH"
            ):
                raise ValueError("REPORT_REQUIRES_CHANGES")
            self._event(db, job_id, "review", actor, decision=decision, reason=reason, reportSha256=report_sha)
            db.execute("UPDATE job SET revision=revision+1 WHERE id=?", (job_id,))
            response = self._status(db, job_id)
            if idempotency_key is not None:
                db.execute("INSERT INTO idempotency VALUES (?,?,?,?,?,?)",
                           (job_id, actor, idempotency_key, request_sha, encode(response), now()))
        return response


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)

    register = commands.add_parser("register")
    register.add_argument("profile", type=Path)
    register.add_argument("--expected", type=int, required=True)
    profile = commands.add_parser("profile")
    profile.add_argument("id")
    profile.add_argument("revision", type=int)
    enqueue = commands.add_parser("enqueue")
    enqueue.add_argument("id")
    enqueue.add_argument("revision", type=int)
    enqueue.add_argument("source", type=Path)
    enqueue.add_argument("--right", type=Path, action="append", required=True)
    enqueue.add_argument("--scope", required=True)
    enqueue.add_argument("--as-of", required=True)
    enqueue.add_argument("--compare", type=Path)
    enqueue.add_argument("--shares", type=Path)
    status = commands.add_parser("status")
    status.add_argument("job")
    cancel = commands.add_parser("cancel")
    cancel.add_argument("job")
    recover = commands.add_parser("recover")
    recover.add_argument("job")
    recover.add_argument("--expected", type=int, required=True)
    work = commands.add_parser("work-one")
    review = commands.add_parser("review")
    review.add_argument("job")
    review.add_argument("--expected", type=int, required=True)
    review.add_argument("--report-sha", required=True)
    review.add_argument("--decision", choices=["verified", "changes_requested"], required=True)
    review.add_argument("--reason", required=True)
    artifact = commands.add_parser("artifact")
    artifact.add_argument("job")
    artifact.add_argument("name", choices=ARTIFACTS + ("stdout.log", "stderr.log"))
    artifact.add_argument("output", type=Path)
    for command in (register, enqueue, cancel, recover, work, review):
        command.add_argument("--actor", required=True)
    args = parser.parse_args()
    try:
        if hasattr(args, "actor"):
            args.actor = args.actor.strip()
            if not args.actor:
                raise ValueError("Actor is required")
        server = AuditServer(args.db)
        match args.command:
            case "register":
                result = server.register(json.loads(args.profile.read_text(encoding="utf-8-sig")),
                                         expected=args.expected, actor=args.actor)
            case "profile":
                result = server.profile(args.id, args.revision)
            case "enqueue":
                result = {"id": server.enqueue(
                    args.id, args.revision, args.source, args.right, scope=args.scope, as_of=args.as_of,
                    compare=args.compare, shares=args.shares, actor=args.actor,
                )}
            case "status":
                result = server.status(args.job)
            case "cancel":
                server.cancel(args.job, actor=args.actor)
                result = server.status(args.job)
            case "recover":
                server.recover(args.job, expected=args.expected, actor=args.actor)
                result = server.status(args.job)
            case "work-one":
                result = server.work_one(actor=args.actor)
            case "review":
                server.review(args.job, expected=args.expected, report_sha=args.report_sha,
                              decision=args.decision, reason=args.reason, actor=args.actor)
                result = server.status(args.job)
            case "artifact":
                data = server.artifact(args.job, args.name)
                with args.output.open("xb") as stream:
                    stream.write(data)
                result = {"name": args.name, "sha256": digest(data)}
        print(encode(result))
        return 0
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
