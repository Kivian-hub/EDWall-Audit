"""Serve the Audit workspace over loopback with named local accounts."""

import argparse
import errno
import socket
import sys
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from getpass import getpass
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from secrets import token_bytes, token_urlsafe
import sqlite3
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import monotonic

from .login_limits import LoginLimits
from urllib.parse import parse_qs, unquote, urlsplit

from . import evidence_decisions, assignments, correspondence, revision_review, document_links, exchange_register, review_support
from .exchange import ExchangeError
from .e16_review import E16Register
from .issue_register import IssueRegister
from . import finding_round
from . import register_inspection
from . import followup
from . import supply_review
from . import control_review
from . import correction_route, supply_route, named_intake, personal_views
from . import inspection_route, control_delivery, register_upload, epc_intake, epc_dispatch
from .web_resources import ASSIGNED_HANDLERS, RESOURCES, workspace_script
from . import release_queue
from . import model_link
from . import reference_desk
from .server import ARTIFACTS, AuditServer, encode
from .source_adapters import SourceAdapters
from .sources import SourceRegistry, descriptor
from .templates import TemplateRegistry, extract_registered_original
from .windows_names import is_reserved_name


ROLES = ("author", "reviewer", "reader", "operator", "supplier") + assignments.ALL_ROLES
COOKIE = "audit_session"
SESSION_SECONDS = 3600
MAX_SESSIONS = 1024
MAX_BODY = 16 * 1024 * 1024
ASSETS = Path(__file__).with_name("web_assets")


def verifier(password, salt):
    return pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)


class Refused(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


class Workspace:
    def __init__(self, database, project, scope, *, training_e16=False, expected_manifest_sha256=None,
                 inspection_policy=None):
        self.store = AuditServer(database)
        self.e16 = E16Register(self.store, project, scope, training=training_e16,
                               expected_manifest_sha256=expected_manifest_sha256, inspection_policy=inspection_policy)
        self.sources = SourceRegistry(database)
        self.templates = TemplateRegistry(database, project=project, scope=scope)
        self.adapters = SourceAdapters()
        self.presentations = {}
        self.project, self.scope = project, scope
        self.exchange = exchange_register.ExchangeRegister(self.store, project, scope, training_e16)
        self.sessions = {}
        self.login_limits = LoginLimits()
        self.tasks = {}
        self.lock = Lock()
        self.worker = ThreadPoolExecutor(max_workers=1)
        with self.store.db(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS web_workspace (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), project TEXT NOT NULL, scope TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS web_account (
                name TEXT PRIMARY KEY, role TEXT NOT NULL, scope TEXT NOT NULL,
                salt BLOB NOT NULL, verifier BLOB NOT NULL
            )""")
            db.execute("INSERT OR IGNORE INTO web_workspace VALUES (1,?,?)", (project, scope))
            configured = db.execute("SELECT project,scope FROM web_workspace").fetchone()
            if tuple(configured) != (project, scope):
                raise ValueError("WORKSPACE_MISMATCH")
            # A local server hosts a single organization. A second installation
            # may use the same project and scope, but must have its own database.
            db.execute("""CREATE TABLE IF NOT EXISTS web_organization (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), organization TEXT NOT NULL
            )""")
            bound = db.execute("SELECT organization FROM web_organization").fetchone()
            requested = (json.loads(inspection_policy)["organization"] if inspection_policy else None)
            exchange_register.initialize(db)
            if not bound:
                # Upgrade only from an unambiguous history. Never relabel a prior
                # release or mix unaddressed records into an addressed workspace.
                previous = {json.loads(row[0]).get("inspection", {}).get("organization")
                            for row in db.execute("SELECT record FROM e16_review")}
                if db.execute("SELECT 1 FROM exchange_receipt LIMIT 1").fetchone():
                    previous.add(None)
                if previous and previous != {requested}:
                    raise ValueError("ORGANIZATION_MISMATCH")
                if requested:
                    db.execute("INSERT INTO web_organization VALUES (1,?)", (requested,))
            elif bound[0] != requested:
                raise ValueError("ORGANIZATION_MISMATCH")
            review_support.initialize(db)
            document_links.initialize(db)
            assignments.initialize(db)
            named_intake.initialize(db)
            control_delivery.initialize(db)
            register_upload.initialize(db)
            epc_intake.initialize(db)
            epc_dispatch.initialize(db)
            personal_views.initialize(db)
            revision_review.initialize(db)
            finding_round.initialize(db)
            register_inspection.initialize(db)
            inspection_route.initialize(db)
            correction_route.initialize(db)
            supply_route.initialize(db)
            model_link.initialize(db)
            reference_desk.initialize(db)
            followup.initialize(db)
            supply_review.initialize(db)
            evidence_decisions.initialize(db)

        self.issues = IssueRegister(self.store, project, scope)

    def account(self, name, role, scope, password):
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", name) or role not in ROLES or not scope.strip():
            raise ValueError("INVALID_ACCOUNT")
        if len(password) < 12 or len(password) > 256:
            raise ValueError("INVALID_PASSWORD_LENGTH")
        salt = token_bytes(16)
        with self.store.db(write=True) as db:
            db.execute("INSERT OR REPLACE INTO web_account VALUES (?,?,?,?,?)",
                       (name, role, scope, salt, verifier(password, salt)))

    def remove(self, name):
        with self.store.db(write=True) as db:
            db.execute("DELETE FROM web_account WHERE name=?", (name,))

    def get_account(self, name):
        with self.store.db() as db:
            row = db.execute("SELECT * FROM web_account WHERE name=?", (name,)).fetchone()
            if row:
                return dict(row, epoch=assignments.epoch(db, name))

    def login(self, body):
        name, password = body.get("name"), body.get("password")
        if not isinstance(name, str) or not isinstance(password, str) or len(password) > 256:
            raise Refused(401, "INVALID_LOGIN")
        if len(name) > 256:
            raise Refused(401, "INVALID_LOGIN")

        def verify():
            account = self.get_account(name)
            match = verifier(password, account["salt"] if account else bytes(16))
            if account and compare_digest(account["verifier"], match):
                return account
            return None

        admitted, account = self.login_limits.check(name.strip().casefold(), verify)
        if not admitted:
            raise Refused(429, "LOGIN_PAUSED")
        if not account:
            raise Refused(401, "INVALID_LOGIN")
        token = token_urlsafe(32)
        with self.lock:
            current = monotonic()
            self.sessions = {key: item for key, item in self.sessions.items() if item[2] > current}
            while len(self.sessions) >= MAX_SESSIONS:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[token] = (name, account["salt"], current + SESSION_SECONDS, token_urlsafe(16),
                                    account["epoch"])
        return token

    def identity(self, token, role=None):
        with self.lock:
            session = self.sessions.get(token)
        if not session or session[2] <= monotonic():
            raise Refused(401, "SIGN_IN_REQUIRED")
        account = self.get_account(session[0])
        if not account or account["salt"] != session[1] or account["epoch"] != session[4]:
            raise Refused(401, "SIGN_IN_REQUIRED")
        if account["scope"] != self.scope or role and account["role"] != role:
            raise Refused(403, "ACCESS_DENIED")
        # A non-secret page identifier, independent of the authentication cookie.
        # Recreating an account or opening another session invalidates old tabs.
        account["view"] = session[3]
        return account

    def jobs(self):
        with self.store.db() as db:
            jobs = [dict(row) for row in db.execute(
                """SELECT id,profile_id,profile_revision,actor,state,revision FROM job
                   WHERE scope=? ORDER BY rowid DESC LIMIT 100""", (self.scope,))]
            for job in jobs:
                if job["state"] == "running":
                    self.store.check_interruption(db, job)
            return jobs

    def search(self, query, *, include_jobs=True, include_sources=False):
        """Search in-scope jobs, report contribution keys and role-visible source deliveries."""
        needle = (query or "").strip().casefold()
        result = {"query": query, "jobs": [], "contributions": [], "sources": []}
        if not needle:
            return result
        with self.store.db() as db:
            if include_jobs:
                jobs = [dict(row) for row in db.execute(
                    """SELECT id,profile_id,profile_revision,actor,state,revision,report_sha FROM job
                       WHERE scope=? ORDER BY rowid DESC""", (self.scope,))]
            else:
                jobs = []
        for job in jobs:
            fields = (job["id"], job["profile_id"], str(job["profile_revision"]), job["actor"], job["state"])
            if any(needle in str(value).casefold() for value in fields):
                result["jobs"].append({k: job[k] for k in
                                       ("id", "profile_id", "profile_revision", "actor", "state", "revision")})
        # Contribution-key search runs over the newest completed reports only; bounded output.
        completed = []
        if include_jobs:
            with self.store.db() as db:
                completed = [dict(row) for row in db.execute(
                    """SELECT id FROM job WHERE scope=? AND state='completed'
                       ORDER BY rowid DESC LIMIT 20""", (self.scope,))]
        for job in completed:
            try:
                payload = json.loads(self.store.artifact(job["id"], "reconciliation.json"))
            except (ValueError, KeyError, TypeError):
                continue
            for item in payload.get("contributions", []):
                haystack = [str(item.get("id", "")), str(item.get("distribution", "")),
                            *(str(locator) for locator in item.get("locators", []))]
                if any(needle in value.casefold() for value in haystack):
                    result["contributions"].append({
                        "jobId": job["id"], "id": item.get("id"), "distribution": item.get("distribution"),
                        "source": item.get("source"), "joined": item.get("joined"), "unit": item.get("unit"),
                        "locators": list(item.get("locators", []))[:12],
                    })
                    if len(result["contributions"]) >= 50:
                        break
            if len(result["contributions"]) >= 50:
                break
        if include_sources:
            for row in self.sources.list_deliveries(self.project, self.scope):
                if any(needle in str(value).casefold() for value in row.values()):
                    result["sources"].append(row)
                    if len(result["sources"]) >= 50:
                        break
        return result

    def job(self, job_id, account, *, owner=False):
        with self.store.db() as db:
            row = db.execute("SELECT scope,actor FROM job WHERE id=?", (job_id,)).fetchone()
        if not row or row["scope"] != self.scope:
            raise Refused(404, "JOB_NOT_FOUND")
        if owner and row["actor"] != account["name"]:
            raise Refused(403, "ACCESS_DENIED")
        return self.store.status(job_id)

    def start(self, job_id, account):
        with self.lock:
            active = self.tasks.get(job_id)
            if active and not active.done():
                return
            if self.store.status(job_id)["state"] != "queued":
                raise Refused(409, "JOB_NOT_QUEUED")
            self.tasks = {key: task for key, task in self.tasks.items() if not task.done()}
            if len(self.tasks) >= 16:
                raise Refused(409, "WORK_QUEUE_FULL")
            self.tasks[job_id] = self.worker.submit(self.run_job, job_id, account["name"], account["salt"])

    def author_permission(self, name, salt):
        def allowed(db):
            return db.execute("SELECT 1 FROM web_account WHERE name=? AND role='author' AND scope=? AND salt=?",
                              (name, self.scope, salt)).fetchone() is not None
        return allowed

    def run_job(self, job_id, name, salt):
        self.store.work_one(actor=name, job_id=job_id, authorize=self.author_permission(name, salt))

    def enqueue(self, payload, account):
        with TemporaryDirectory(dir=self.store.path.parent, prefix=".audit-upload-") as directory:
            root = Path(directory)

            def upload(file, index, extensions):
                name = file["name"]
                if (not isinstance(name, str) or not re.fullmatch(r"[\w .()-]{1,120}", name)
                        or Path(name).suffix.lower() not in extensions or is_reserved_name(name)):
                    raise ValueError("INVALID_FILENAME")
                folder = root / str(index)
                folder.mkdir()
                path = folder / name
                path.write_bytes(b64decode(file["data"], validate=True))
                return path

            right = payload["right"]
            if not isinstance(right, list) or not 1 <= len(right) <= 16:
                raise ValueError("INVALID_RIGHT_TABLES")
            if type(payload["revision"]) is not int or not isinstance(payload["profileId"], str):
                raise ValueError("INVALID_PROFILE_VERSION")
            source = upload(payload["source"], 0, {".csv", ".xlsx"})
            paths = [upload(file, i, {".csv", ".xlsx"}) for i, file in enumerate(right, 1)]
            comparison = upload(payload["compare"], -1, {".csv"}) if payload.get("compare") else None
            return self.store.enqueue(payload["profileId"], payload["revision"], source, paths,
                                      actor=account["name"], scope=self.scope, as_of=payload["asOf"], compare=comparison,
                                      idempotency_key=payload.get("idempotencyKey"),
                                      authorize=self.author_permission(account["name"], account["salt"]))

    def register_sources(self, payload, account):
        raw = b64decode(payload["descriptor"], validate=True)
        manifest = descriptor(raw)
        if manifest["project"] != self.project or manifest["scope"] != self.scope:
            raise Refused(403, "ACCESS_DENIED")
        alias = payload["adapter"]
        with self.adapters.open(alias) as (kind, opener):
            return self.sources.register(raw, opener, origin={"actor": account["name"], "adapter": alias, "kind": kind})

    def register_template(self, payload, account):
        if type(payload.get("template")) is not dict:
            raise ValueError("INVALID_TEMPLATE")
        return self.templates.register(payload["template"], actor=account["name"])

    def extract_template(self, payload):
        delivery = payload.get("delivery")
        if type(delivery) is not int or delivery <= 0:
            raise ValueError("INVALID_DELIVERY")
        if not self.sources.within_scope(delivery, self.project, self.scope):
            raise Refused(404, "DELIVERY_NOT_FOUND")
        source_id, template_id, version = (payload.get(key) for key in ("source", "template", "version"))
        if not all(isinstance(value, str) and value for value in (source_id, template_id, version)):
            raise ValueError("INVALID_TEMPLATE_EXTRACT_REQUEST")
        stored = self.templates.get(template_id, version)
        return extract_registered_original(self.sources, delivery, source_id, stored["template"])


# Only the public categories cross the HTTP boundary. Library exceptions may
# include file paths, field values or names from a different record.
PUBLIC_INPUT_ERRORS = frozenset("""
ABSENCE_MISMATCH AMBIGUOUS_FIELD AMBIGUOUS_POSITION ARTIFACT_HASH_MISMATCH ARTIFACT_NOT_FOUND
DELIVERY_NOT_FOUND DIGEST_MISMATCH DUPLICATE_FIELD DUPLICATE_POSITION_KEY DUPLICATE_RISK
E04_DIGEST_MISMATCH E04_INVALID_TRUST_PIN E16_EMPTY_VALUE E16_INELIGIBLE_OBSERVATION
E16_INPUT_SCOPE_OR_COMPLETENESS E16_INVALID_ENVELOPE E16_INVALID_OBSERVATION E16_INVALID_REVIEW
E16_NOT_PUBLISHED E16_OBJECT_CLASS_CONFLICT E16_OBSERVATION_LIMIT E16_ORIGINAL_REQUIRED
E16_PARENT_MISMATCH E16_REQUIREMENTS_OPEN E16_REVIEW_NOT_FOUND E16_REVISION_CONFLICT EMPTY_REGISTER_KEY
IDEMPOTENCY_CONFLICT INPUT_LIMIT INVALID_ACCOUNT INVALID_CALCULATION_OPTIONS INVALID_COMPARISON_NUMBER
INVALID_COMPARISON_TYPE INVALID_COMPARISON_UNIT INVALID_COMPARISON_VALUE INVALID_DELIVERY
INVALID_DOCUMENT_LINKS INVALID_DUE_DATE INVALID_FILENAME INVALID_IDEMPOTENCY_KEY INVALID_ISSUE_FIELD
INVALID_OBSERVATIONS INVALID_PASSWORD_LENGTH INVALID_PDF_REVIEW INVALID_PNG INVALID_PROFILE_VERSION
INVALID_REGISTER_MAPPING INVALID_RIGHT_TABLES INVALID_SEARCH_QUERY INVALID_SHEET_SELECTION
INVALID_TEMPLATE INVALID_TEMPLATE_EXTRACT_REQUEST ISSUE_NEEDS_REVIEW ISSUE_NOT_OPEN ISSUE_SCOPE_MISMATCH
JOB_ALREADY_FINISHED JOB_NOT_CANCELLED JOB_NOT_FOUND JOB_NOT_RUNNING JSON_OBJECT_REQUIRED MODEL_PROJECT
ORGANIZATION_MISMATCH PROFILE_NOT_FOUND PROFILE_VERSION_CONFLICT PROJECT_MISMATCH REPORT_NOT_AVAILABLE
REPORT_REQUIRES_CHANGES RETURN_TARGET_MISMATCH REVIEWER_MUST_DIFFER_FROM_AUTHOR
REVIEW_REQUIRES_DECISION_AND_REASON SCOPE_MISMATCH SELECT_SHORTER_PERIOD SOURCE_MISMATCH
STALE_DOCUMENT_LINKS STALE_ISSUE STALE_JOB STALE_JOB_REVISION STALE_PDF_REVIEW STALE_PROFILE
STORED_INPUT_MISMATCH STREAM_MISMATCH TEMPLATE_NOT_FOUND TEMPLATE_VERSION_CONFLICT
UNDO_CANCEL_UNSUPPORTED UNKNOWN_TEMPLATE_KIND UNSUPPORTED_STRUCTURE UNSUPPORTED_TEMPLATE_SCHEMA
WORKER_ACTIVE WORKER_LOCK_UNAVAILABLE WORKSHEET_MISMATCH WORKSPACE_MISMATCH
""".split())


class Handler(BaseHTTPRequestHandler):
    server_version = "EDWall-Audit"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, status, content, content_type="application/json", **headers):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; connect-src 'self'; worker-src blob:; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        try:
            self.end_headers()
            self.wfile.write(content)
        except (ConnectionError, TimeoutError):
            # The command may already be committed. Never send a second HTTP
            # response or include a URL, account or local stack in the log.
            self.close_connection = True
            self.log_message("Audit connection | Reply interrupted. Ответ прерван.")

    def log_request(self, code="-", size="-"):
        # The default logger includes URLs, which can contain search terms and source IDs.
        self.log_message("Audit request | %s", code)

    def reply(self, value, status=200, **headers):
        if status in (401, 403):
            # Use fixed descriptions. Never include an account, path parameter, query or uploaded text.
            section = self.path.partition("?")[0].split("/", 3)
            area = {"issues": "Issues", "jobs": "Jobs", "templates": "Templates", "profiles": "Profiles",
                    "sources": "Sources", "search": "Search", "e16": "Review",
                    "inbound": "Incoming packages", "outbound": "Outgoing packages"}.get(
                        section[2] if len(section) > 2 else "", "Session")
            reason = {401: "Sign-in required", 403: "Account permissions or scope"}[status]
            if value.get("error") == "INVALID_LOGIN":
                reason = "Sign-in failed"
            elif value.get("error") == "E16_SELF_REVIEW":
                reason = "Independent reviewer required"
            elif not getattr(self, "_origin_checked", False):
                reason = "Request origin not allowed"
            self.log_message("Audit access | %s | %s", area, reason)
        if status >= 400 and (self.path == "/api/e16" or self.path.startswith("/api/e16/")):
            step, reason = review_support.classify(
                self.command, self.path, status, value.get("error"), proof=self.headers.get("Audit-Action") == "proof")
            try:
                reference = review_support.record(self.server.workspace.store.path, step, reason)
            except (OSError, sqlite3.Error):
                reference = None
            if reference:
                headers["Audit_Reference"] = reference
                self.log_message("Audit review | %s | %s | %s", reference, review_support.STEPS[step][0],
                                 self.responses[status][0])
            else:
                self.log_message("Audit review | Local journal unavailable")
        self.send(status, encode(value).encode("utf-8"), **headers)

    def token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            return ""
        return cookie.value if cookie else ""

    def read_upload(self, *, optional=False):
        lengths = self.headers.get_all("Content-Length", ["0"])
        if len(lengths) != 1 or self.headers.get("Transfer-Encoding"):
            raise Refused(400, "INVALID_BODY_SIZE")
        length = lengths[0]
        if len(length) > 9 or not length.isascii() or not length.isdecimal():
            raise Refused(400, "INVALID_BODY_SIZE")
        size = int(length)
        if not size and optional:
            return b""
        limit = 128 * 1024 * 1024 if re.fullmatch("/api/pdf-inbox/[a-f0-9]{64}", self.path) else MAX_BODY
        if self.path=="/api/assigned/register-review":
            limit=32*1024*1024
        if self.path in ("/api/assigned/revisions", "/api/assigned/supply-delivery"):
            limit=64*1024*1024
        if not 0 < size <= limit:
            raise Refused(413, "INVALID_BODY_SIZE")
        if not optional and self.headers.get_content_type() != "application/json":
            raise Refused(415, "JSON_REQUIRED")
        self._body_read = True
        try:
            raw = self.rfile.read(size)
        except (ConnectionError, TimeoutError):
            raise Refused(400, "INCOMPLETE_UPLOAD") from None
        # A complete JSON object can be a prefix of an interrupted upload.
        # Do not run a command unless the declared transfer actually finished.
        if len(raw) != size:
            raise Refused(400, "INCOMPLETE_UPLOAD")
        return raw

    def payload(self):
        data = self.read_upload()
        # Permission may have changed while receiving a large command.
        if self.path != "/api/login":
            self.server.workspace.identity(self.token())
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError("JSON_OBJECT_REQUIRED")
        if self.path.startswith("/api/assigned/") and "ref" in result:
            ws = self.server.workspace
            account = ws.identity(self.token())
            with ws.store.db() as db:
                result["ref"] = assignments.resolve_link(db,account,result["ref"])
        return result

    def dispatch(self, post):
        workspace = self.server.workspace
        origin = self.server.origin
        if self.headers.get("Host") != origin.removeprefix("http://"):
            raise Refused(403, "ACCESS_DENIED")
        if post and self.headers.get("Origin") != origin:
            raise Refused(403, "ACCESS_DENIED")
        self._origin_checked = True
        route = self.path
        if not post and route == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")
        asset_path = route.partition("?")[0]
        if not post and asset_path == "/workspace.js":
            return self.send(200, workspace_script(), "text/javascript; charset=utf-8")
        if not post and asset_path in RESOURCES:
            name, content_type = RESOURCES[asset_path]
            return self.send(200, (ASSETS / name).read_bytes(), content_type + "; charset=utf-8")
        if post and route == "/api/login":
            token = workspace.login(self.payload())
            with workspace.lock:
                if self.token() != token:
                    workspace.sessions.pop(self.token(), None)
            return self.reply({}, Set_Cookie=f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}")
        token = self.token()
        if post and route == "/api/logout":
            self.read_upload(optional=True)
            with workspace.lock:
                # The cookie is shared across tabs. Only sign out the session seen
                # by the caller. Clients without a browser view still use the cookie.
                views = self.headers.get_all("Audit-View")
                current = workspace.sessions.get(token)
                if views and (not current or views != [current[3]]):
                    raise Refused(401, "SIGN_IN_REQUIRED")
                workspace.sessions.pop(token, None)
            return self.reply({}, Set_Cookie=f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
        try:
            account = workspace.identity(token)
        except Refused:
            if post and route == "/api/assigned":
                raise Refused(403, "ACCESS_DENIED") from None
            raise
        if self.headers.get_all("Audit-View", [account["view"]]) != [account["view"]]:
            raise Refused(401, "SIGN_IN_REQUIRED")
        if account["role"] in assignments.ALL_ROLES:
            if not post and route == "/api/me":
                return self.reply({"name": account["name"], "role": account["role"], "project": workspace.project,
                                   "scope": workspace.scope, "guidedIntake": bool(getattr(workspace, "intake_pins", None)),
                                   **epc_intake.features(workspace,account)}, Audit_View=account["view"])
            return self.assigned(workspace, account, post)
        with workspace.store.db() as db:
            restricted = db.execute("SELECT 1 FROM local_object LIMIT 1").fetchone()
        if restricted and not (post and route == "/api/sources" and account["role"] == "operator"):
            raise Refused(403, "ACCESS_DENIED")
        if not post and route == "/api/me":
            return self.reply({"name": account["name"], "role": account["role"],
                               "project": workspace.project, "scope": workspace.scope,
                               **({"hub": True,"connection":workspace.hub.status()} if getattr(workspace,"hub",None) else {})}, Audit_View=account["view"])
        if route == "/api/issues":
            try:
                return self.reply(workspace.issues.access(account, self.payload() if post else None))
            except PermissionError:
                raise Refused(403, "ACCESS_DENIED") from None
        if account["role"] == "supplier":
            raise Refused(403, "ACCESS_DENIED")
        parsed_route = urlsplit(route)
        if not post and parsed_route.path == "/api/search":
            query = parse_qs(parsed_route.query).get("q", [""])[0]
            if len(query) > 200:
                raise ValueError("INVALID_SEARCH_QUERY")
            return self.reply(workspace.search(
                query, include_jobs=account["role"] != "operator",
                include_sources=account["role"] in {"reader", "operator"}))
        if route == "/api/sources" or route.startswith("/api/sources/"):
            return self.dispatch_sources(workspace, account, post)
        template_path = urlsplit(route).path
        if template_path == "/api/templates" or template_path.startswith("/api/templates/"):
            return self.dispatch_templates(workspace, account, post)
        if account["role"] == "operator":
            raise Refused(403, "ACCESS_DENIED")
        if not post and parsed_route.path in ("/api/shared-project","/api/shared-standard"):
            if account["role"] not in ("author","reviewer","reader") or not getattr(workspace,"hub",None):
                raise Refused(403, "ACCESS_DENIED")
            from .hub_exchange import view
            if parsed_route.path == "/api/shared-standard":
                import base64
                item = workspace.hub.received("Standard")
                if not item:
                    raise Refused(404,"NOT_FOUND")
                return self.send(200,base64.b64decode(item["data"]["workbook"]),"application/octet-stream")
            since = parse_qs(parsed_route.query).get("since", ["0"])[0]
            if not re.fullmatch("[0-9]{1,18}", since):
                raise Refused(400,"INVALID_REQUEST")
            return self.reply(view(workspace.hub,int(since)))
        if route == "/api/pdf-inbox" or route.startswith("/api/pdf-inbox/"):
            if account["role"] not in ("author","reviewer"):
                raise Refused(403, "ACCESS_DENIED")
            inbox = getattr(workspace, "pdf_inbox", None)
            if route == "/api/pdf-inbox" and not post:
                return self.reply(dict(enabled=False) if not inbox else dict(enabled=True, **inbox.listing()))
            progress = re.fullmatch(r"/api/pdf-inbox/([a-f0-9]{64})/progress/([a-f0-9]{32})", route)
            if progress and inbox and not post:
                key, ticket = progress.groups()
                result = inbox.reviews.status(key, account["view"], ticket)
                if result is None:
                    raise Refused(404, "NOT_FOUND")
                if "error" in result:
                    raise Refused(409 if result["error"] == "STALE_PDF_REVIEW" else 400, result["error"])
                return self.reply(result, 202 if "ticket" in result else 200)
            part = re.fullmatch("/api/pdf-inbox/([a-f0-9]{64})(?:/(file|report|handover|links))?", route)
            if not part or inbox is None:
                raise Refused(404,"NOT_FOUND")
            ident, kind = part.groups()
            if not post and kind:
                value = inbox.get(ident, kind)
                if kind=="file":
                    return self.send(200, value, "application/pdf", Content_Disposition="attachment")
                return self.reply(value)
            if post and not kind:
                result = inbox.save(ident, self.payload(), account,
                                    asynchronous=self.headers.get("Prefer") == "respond-async",
                                    authorize=lambda: workspace.identity(token, account["role"]))
                return self.reply(result, 202 if "ticket" in result else 200)
            raise Refused(404,"NOT_FOUND")
        if route == "/api/document-links":
            return self.reply(document_links.access(workspace, account, self.payload() if post else None))
        exchange = re.fullmatch(r"/api/(inbound|outbound)(/preview)?", parsed_route.path)
        if exchange:
            return self.dispatch_exchange(workspace, account, post, exchange, parsed_route.query)
        if route == "/api/e16" or route.startswith("/api/e16/"):
            return self.dispatch_e16(workspace, account, post)
        if not post and route == "/api/jobs":
            return self.reply(workspace.jobs())
        if post and route == "/api/profiles":
            workspace.identity(token, "author")
            body = self.payload()
            return self.reply(workspace.store.register(
                body["profile"], expected=body["expected"], actor=account["name"]), 201)
        if post and route == "/api/jobs":
            workspace.identity(token, "author")
            return self.reply({"id": workspace.enqueue(self.payload(), account)}, 201)
        match = re.fullmatch(r"/api/jobs/([0-9a-f]{32})(?:/([a-z.]+))?", route)
        if not match:
            raise Refused(404, "NOT_FOUND")
        job_id, action = match.groups()
        if post and action in {"start", "cancel", "recover", "uncancel"}:
            workspace.identity(token, "author")
            workspace.job(job_id, account, owner=True)
            if action == "start":
                self.read_upload(optional=True)
                workspace.identity(token, "author")
                workspace.start(job_id, account)
            elif action == "cancel":
                payload = self.payload() if self.headers.get("Content-Length", "0") != "0" else {}
                workspace.store.cancel(job_id, actor=account["name"], expected=payload.get("expected"))
            elif action == "uncancel":
                body = self.payload()
                workspace.store.uncancel(job_id, expected=body["expected"], actor=account["name"])
            else:
                body = self.payload()
                workspace.store.recover(job_id, expected=body["expected"], actor=account["name"])
            return self.reply(workspace.store.status(job_id))
        job = workspace.job(job_id, account)
        if not post and action is None:
            return self.reply(job)
        if not post and action in (*ARTIFACTS, "stdout.log", "stderr.log"):
            raw = workspace.store.artifact(job_id, action)
            media = ("text/csv" if action.endswith(".csv") else
                     "text/plain; charset=utf-8" if action.endswith(".log") else "application/json")
            return self.send(200, raw, media, Content_Disposition=f'attachment; filename="{action}"')
        if post and action == "review":
            workspace.identity(token, "reviewer")
            body = self.payload()
            idempotency = body.get("idempotencyKey")
            if idempotency is None:
                idempotency = self.headers.get("Idempotency-Key")
            return self.reply(workspace.store.review(
                job_id, expected=body["expected"], report_sha=body["reportSha"],
                decision=body["decision"], reason=body["reason"], actor=account["name"],
                idempotency_key=idempotency))
        raise Refused(404, "NOT_FOUND")

    def dispatch_e16(self, workspace, account, post):
        route = self.path
        registry = workspace.e16
        role, name = account["role"], account["name"]
        if route == "/api/e16":
            if not post:
                return self.reply(registry.list())
            if role != "author":
                raise Refused(403, "ACCESS_DENIED")
            return self.reply(registry.submit(self.payload(), name), 201)
        match = re.fullmatch(r"/api/e16/([0-9a-f]{64})(?:/(review|archive|original/\d{1,4}))?", route)
        if not match:
            raise Refused(404, "NOT_FOUND")
        key, action = match.groups()
        if post and action == "review":
            if role != "reviewer":
                raise Refused(403, "ACCESS_DENIED")
            return self.reply(registry.review(key, self.payload(), name))
        if not post and action is None:
            return self.reply(registry.get(key))
        if not post and action == "archive":
            raw = registry.archive(key)
            return self.send(200, raw, "application/zip", Content_Disposition='attachment; filename="Agreed-data.zip"')
        if not post and action and action.startswith("original/"):
            raw = registry.original(key, int(action.split("/")[1]))
            return self.send(200, raw, "application/octet-stream", Content_Disposition='attachment; filename="original"')
        raise Refused(404, "NOT_FOUND")

    def assigned(self, workspace, account, post):
        route = urlsplit(self.path)
        if post and self.path in ASSIGNED_HANDLERS:
            handler, status = ASSIGNED_HANDLERS[self.path]
            result = handler(workspace, account, self.payload())
            workspace.identity(self.token())
            return self.reply(result, status)
        if post and self.path == "/api/assigned":
            try:
                body = self.payload()
                with workspace.store.db() as db:
                    result = assignments.project_fields(db, account, workspace.project, body)
                workspace.identity(self.token())
            except Refused as exc:
                if exc.status != 401:
                    raise
                raise Refused(403, "ACCESS_DENIED") from None
            return self.reply(result)
        if post and self.path == "/api/assigned/correspondence":
            body = self.payload()
            with workspace.store.db() as db:
                result = correspondence.timeline(db, account, workspace.project, body)
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/checks":
            body = self.payload()
            with workspace.store.db(write=True) as db:
                result = evidence_decisions.decide(db, account, workspace.project, body)
            workspace.identity(self.token())
            return self.reply(result, 201)
        if post and self.path == "/api/assigned/control":
            result = control_review.perform(workspace.store, account, workspace.project, self.payload())
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/clarification":
            from .ds_clarification import perform
            body = self.payload()
            with workspace.store.db(write=True) as db:
                result = perform(db,account,workspace.project,body)
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/comparison":
            from .technical_review import get
            result = get(workspace.store, account, workspace.project, self.payload())
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/model-link":
            result = model_link.dispatch(workspace.store, account, workspace.project, self.payload())
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/references":
            result = reference_desk.dispatch(workspace, account, self.payload())
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/sheets":
            from .sheet_review import perform
            result = perform(workspace.store, account, workspace.project, self.payload())
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/supply":
            body = self.payload()
            if body.get("action") == "reconcile":
                result = supply_review.intake(workspace.store, account, workspace.project, body)
            else:
                with workspace.store.db(write=True) as db:
                    result = supply_review.decide(db, account, workspace.project, body)
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/followup":
            body = self.payload()
            if body.get("action") in ("catalog", "readRegister"):
                with workspace.store.db() as db:
                    result = release_queue.dispatch(db, account, workspace.project, body)
            elif body.get("action") == "register":
                result = followup.prepare(workspace.store, account, workspace.project, body)
            elif body.get("action") == "export":
                with workspace.store.db() as db:
                    raw = followup.export(db, account, workspace.project, body)
                workspace.identity(self.token())
                return self.send(200, raw, "application/zip", Content_Disposition='attachment; filename="Audit.zip"')
            else:
                with workspace.store.db(write=True) as db:
                    result = followup.act(db, account, workspace.project, body)
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/inspect":
            result = register_inspection.inspect(workspace.store, account, workspace.project, self.payload())
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assigned/round":
            body = self.payload()
            with workspace.store.db(write=True) as db:
                result = finding_round.record(db, account, workspace.project, body)
            workspace.identity(self.token())
            return self.reply(result, 201)
        if post and self.path == "/api/assigned/decision":
            body = self.payload()
            with workspace.store.db(write=True) as db:
                result = revision_review.decide(db, account, body)
            return self.reply(result, 201)
        if post and self.path == "/api/assigned/references":
            body = self.payload()
            with workspace.store.db() as db:
                result = assignments.references(db, account, workspace.project, body)
            workspace.identity(self.token())
            return self.reply(result)
        if post and self.path == "/api/assignments":
            body = self.payload()
            with workspace.store.db(write=True) as db:
                result = assignments.policy(db, account, body)
            return self.reply(result)
        if post or route.path not in ("/api/assigned", "/api/search", "/api/sources"):
            raise Refused(403, "ACCESS_DENIED")
        params = parse_qs(route.query, keep_blank_values=True)
        assignments.require(set(params) <= {"ref", "action", "q"} and all(len(v) == 1 for v in params.values()))
        ref, query = params.get("ref", [None])[0], params.get("q", [""])[0]
        action = params.get("action", ["search" if query or route.path == "/api/search" else "read"])[0]
        assignments.require((not query or action in {"suggest", "search", "filter"}) and
                            (ref is None or re.fullmatch("[0-9a-f]{32}", ref)))
        with workspace.store.db() as db:
            if ref is not None:
                ref = assignments.resolve_link(db,account,ref)
            if action == "history" and ref:
                match = next(assignments.visible(db, account, "history", ref), None)
                assignments.require(match)
                result = revision_review.history(db, ref)
                kind = json.loads(match[0]["area"])["object_type"]
                result.extend(followup.timeline(db,account,ref,kind))
            elif action == "attachment":
                result, media, filename = assignments.attachment_file(db, account, ref or "")
            else:
                result = assignments.listing(db, account, action, query, ref)
                if isinstance(result,list):
                    assignments.present_links(db,account,result)
        # A long projection may outlive its session or an assignment.
        workspace.identity(self.token())
        if action == "attachment":
            return self.send(200, result, media, Content_Disposition=f'attachment; filename="{filename}"')
        if action == "export":
            return self.send(200, encode(result).encode("utf8"), Content_Disposition='attachment; filename="selection.json"')
        return self.reply(result)

    def dispatch_sources(self, workspace, account, post):
        route = urlsplit(self.path)
        operator = account["role"] == "operator"
        if not operator and (account["role"] != "reader" or post):
            raise Refused(403, "ACCESS_DENIED")
        if route.path == "/api/sources":
            if post:
                result = workspace.register_sources(self.payload(), account)
                return self.reply(result, 200 if result["repeated"] else 201)
            return self.reply(workspace.sources.list_deliveries(workspace.project, workspace.scope))
        if not post and route.path == "/api/sources/adapters":
            if not operator:
                raise Refused(403, "ACCESS_DENIED")
            return self.reply(workspace.adapters.list())
        match = re.fullmatch(r"/api/sources/([1-9][0-9]{0,15})(?:/(history|descriptor|original|cell|rows))?", route.path)
        if post or not match:
            raise Refused(404, "NOT_FOUND")
        key, action = int(match[1]), match[2]
        registry = workspace.sources
        if not registry.within_scope(key, workspace.project, workspace.scope):
            raise Refused(404, "DELIVERY_NOT_FOUND")
        if action is None:
            return self.reply(registry.receipt(key))
        if action == "history":
            return self.reply(registry.history(key))
        if action == "rows":
            return self.reply(registry.rows(key))
        if action == "descriptor":
            return self.send(200, registry.original_descriptor(key),
                             Content_Disposition='attachment; filename="descriptor.json"')
        query = parse_qs(route.query)
        logical_id = query["source"][0]
        if action == "original":
            original, raw = registry.original(key, logical_id)
            suffix = Path(original["path"]).suffix.lower()
            suffix = suffix if re.fullmatch(r"\.[a-z0-9]{1,12}", suffix) else ".bin"
            return self.send(200, raw, "application/octet-stream",
                             Content_Disposition=f'attachment; filename="original{suffix}"')
        cell = registry.cell(key, logical_id, int(query["row"][0]), query["column"][0],
                             sheet=query.get("sheet", [None])[0])
        if isinstance(cell["value"], Decimal):
            cell["value"] = str(cell["value"])
        return self.reply(cell)

    def dispatch_templates(self, workspace, account, post):
        path = urlsplit(self.path).path
        if path == "/api/templates":
            if post:
                if account["role"] != "author":
                    raise Refused(403, "ACCESS_DENIED")
                receipt = workspace.register_template(self.payload(), account)
                return self.reply(receipt, 201 if receipt["created"] else 200)
            return self.reply(workspace.templates.catalog())
        if path == "/api/templates/extract":
            if not post:
                raise Refused(404, "NOT_FOUND")
            if account["role"] not in {"operator", "reader"}:
                raise Refused(403, "ACCESS_DENIED")
            return self.reply(workspace.extract_template(self.payload()))
        match = re.fullmatch(r"/api/templates/([^/]+)/([^/]+)", path)
        if match and not post:
            return self.reply(workspace.templates.get(unquote(match[1]), unquote(match[2])))
        match = re.fullmatch(r"/api/templates/([^/]+)", path)
        if match and not post:
            return self.reply(workspace.templates.versions(unquote(match[1])))
        raise Refused(404, "NOT_FOUND")

    def dispatch_exchange(self, workspace, account, post, match, query):
        direction, preview = match.groups()
        try:
            if not post and not preview:
                args = parse_qs(query, strict_parsing=True, keep_blank_values=True, max_num_fields=3)
                return self.reply(workspace.exchange.read(direction, args, account))
            if not post or query:
                raise Refused(404, "NOT_FOUND")
            token = self.token()
            workspace.identity(token, "author")
            from ._wire.validation import parse
            body = parse(self.read_upload())
            permission = workspace.author_permission(account["name"], account["salt"])

            def authorize(db):
                with workspace.lock:
                    session = workspace.sessions.get(token)
                    return (session and session[3] == account["view"] and session[2] > monotonic()
                            and permission(db))

            status, result = workspace.exchange.submit(direction, body, account, authorize, preview=bool(preview))
            return self.reply(result, status)
        except ExchangeError as exc:
            raise Refused(exc.status, exc.code) from None
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError) as exc:
            code = getattr(exc, "code", "")
            if code in ("SCOPE_MISMATCH", "PROJECT_MISMATCH", "ACCESS_DENIED"):
                raise Refused(403, "ACCESS_DENIED") from None
            if code not in ("DIGEST_MISMATCH", "INPUT_LIMIT", "REVISION_UNAVAILABLE", "INCOMPLETE_PACKAGE"):
                code = "INVALID_PACKAGE"
            raise Refused(400, code) from None
        except ModuleNotFoundError:
            raise Refused(503, "PACKAGE_READER_UNAVAILABLE") from None

    def handle_dispatch(self, post):
        try:
            self.dispatch(post)
        except Refused as exc:
            # A role check precedes JSON parsing. Closing a Windows socket with
            # unread upload bytes can reset it before the client sees the 403.
            if (post and exc.status in (401, 403) and getattr(self, "_origin_checked", False)
                    and not getattr(self, "_body_read", False) and not self.headers.get("Expect")):
                length = self.headers.get("Content-Length", "")
                if length.isascii() and length.isdecimal() and len(length) <= 9:
                    remaining = int(length)
                    if 0 < remaining <= MAX_BODY:
                        while remaining:
                            chunk = self.rfile.read(min(remaining, 65536))
                            if not chunk:
                                break
                            remaining -= len(chunk)
            self.reply({"error": exc.code}, exc.status)
        except PermissionError as exc:
            if str(exc) in {"E16_SELF_REVIEW", "ACCESS_DENIED", "EPC_FILES"}:
                self.reply({"error": str(exc)}, 403)
            else:
                self.reply({"error": "REQUEST_FAILED"}, 500)
        except ModuleNotFoundError:
            self.reply({"error": "REQUEST_FAILED"}, 500)
        except (ValueError, TypeError, KeyError, RecursionError) as exc:
            message = getattr(exc, "code", str(exc)) if isinstance(exc, ValueError) else ""
            if not isinstance(message, str) or message not in PUBLIC_INPUT_ERRORS:
                message = "INVALID_REQUEST"
            if self.path.startswith("/api/e16") and not message.startswith(("E04_", "E16_")):
                # Contract exceptions include locators and lower-level diagnostic
                # text. The review screen only needs a stable failure category.
                message = (getattr(exc, "code", "") if getattr(exc, "code", "") in
                           ("DIGEST_MISMATCH", "SCOPE_MISMATCH", "INPUT_LIMIT") else "E16_INVALID_ENVELOPE")
            status = 409 if message.startswith(
                ("STALE_", "PROFILE_VERSION_CONFLICT", "JOB_ALREADY_FINISHED", "WORKER_ACTIVE", "JOB_NOT_RUNNING",
                 "IDEMPOTENCY_CONFLICT", "JOB_NOT_CANCELLED", "UNDO_CANCEL_UNSUPPORTED", "E16_REVISION_CONFLICT")
            ) else 400
            if message == "E16_REVIEW_NOT_FOUND":
                status = 404
            self.reply({"error": message}, status)
        except (OSError, AttributeError, sqlite3.Error):
            self.reply({"error": "REQUEST_FAILED"}, 500)

    def do_GET(self):
        self.handle_dispatch(False)

    def do_POST(self):
        self.handle_dispatch(True)


class LocalServer(ThreadingHTTPServer):
    # A browser can open several loopback connections at once for each tab.
    request_queue_size = 64
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--sample-data", dest="training_e16", action="store_true",
                        help="Permit explicitly synthetic inputs")
    parser.add_argument("--training-e16", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--epc-mail", action="store_true", help="Enable the named training exchange journal")
    parser.add_argument("--epc-manifest-sha256", help="Pinned training manifest for the EPC file chooser")
    parser.add_argument("--inspection-policy", type=Path, help="Locally approved synthetic attribute policy")
    parser.add_argument("--requirements-sha256", dest="e04_manifest_sha256", metavar="SHA256",
                        help="Trusted requirements checksum for addressed deliveries")
    parser.add_argument("--e04-manifest-sha256", help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True)
    account = commands.add_parser("account")
    account.add_argument("name")
    account.add_argument("role", choices=ROLES)
    account.add_argument("--account-scope")
    target = commands.add_parser("bind-return", help="Bind locally issued E16 field evidence for an E18 request")
    target.add_argument("evidence", type=Path)
    target.add_argument("sha256")
    bind = commands.add_parser("bind-source", help="Bind an original to a locally verified area")
    bind.add_argument("delivery", type=int)
    bind.add_argument("source")
    bind.add_argument("author")
    bind.add_argument("area", type=Path)
    bind.add_argument("--details", type=Path)
    remove = commands.add_parser("remove-account")
    remove.add_argument("name")
    serve = commands.add_parser("serve")
    serve.add_argument("--stop-on-eof", action="store_true", help="Stop when the launcher closes standard input")
    serve.add_argument("--port", type=int, default=8766)
    serve.add_argument("--pdf-outbox", type=Path, help="Local directory for approved handoffs, grouped by recipient")
    serve.add_argument("--pdf-folder", type=Path, help="Server folder of PDF documents, including subfolders")
    serve.add_argument("--pdf-standard", type=Path, help="Published Standard workbook or CSV archive")
    plan = serve.add_mutually_exclusive_group()
    plan.add_argument("--pdf-minutes", type=int, default=15, help="Check every 1 to 1440 minutes")
    plan.add_argument("--pdf-at", help="Daily check in local time, HH:MM")
    serve.add_argument("--source-root", action="append", default=[], metavar="ALIAS=PATH")
    serve.add_argument("--intake-catalog", type=Path, help="Pinned named deliveries available to R03")
    serve.add_argument("--source-sqlite", action="append", default=[], metavar="ALIAS=CONFIG")
    args = parser.parse_args()
    if args.command != "serve":
        return run_command(args, parser, None)
    # Hold the actual listener throughout setup. A separate probe could race a second service.
    try:
        server = LocalServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        if exc.errno not in (errno.EADDRINUSE, errno.EACCES):
            raise
        parser.exit(2, "The local port is unavailable. Choose a different port. "
                       "Локальный порт недоступен. Выберите другой порт.\n")
    with server:
        return run_command(args, parser, server)


def run_command(args, parser, server):
    try:
        policy = None
        if args.inspection_policy:
            with args.inspection_policy.open("rb") as stream:
                policy = stream.read(2 * 1024 * 1024 + 1)
        workspace = Workspace(args.db, args.project, args.scope, training_e16=args.training_e16,
                              expected_manifest_sha256=args.e04_manifest_sha256, inspection_policy=policy)
        if args.epc_manifest_sha256 and not re.fullmatch("[a-f0-9]{64}",args.epc_manifest_sha256):
            parser.error("Invalid SHA-256 digest")
        if args.epc_mail and not args.epc_manifest_sha256:
            parser.error("--epc-mail requires --epc-manifest-sha256")
        workspace.epc_mail = args.epc_mail
        workspace.epc_manifest=args.epc_manifest_sha256
    except ValueError as exc:
        if str(exc) == "ORGANIZATION_MISMATCH":
            parser.error("Choose the original organization policy or a separate database. "
                         "Выберите исходные правила организации или отдельную базу данных.")
        if str(exc) == "WORKSPACE_MISMATCH":
            parser.error("Choose the original project and scope. Выберите исходный проект и область.")
        parser.error("Check the requirements checksum and inspection policy. "
                     "Проверьте контрольную сумму требований и правила проверки.")
    try:
        if args.command == "account":
            password = getpass("Password: ")
            if password != getpass("Repeat password: "):
                parser.error("Passwords differ")
            workspace.account(args.name, args.role, args.account_scope or args.scope, password)
        elif args.command == "bind-return":
            from .return_request import bind as bind_return
            with workspace.store.db(write=True) as db:
                print(bind_return(db, args.evidence.read_bytes(), args.sha256, args.project,
                                  args.scope, args.training_e16))
        elif args.command == "bind-source":
            with workspace.store.db(write=True) as db:
                print(assignments.bind(db, workspace.project, workspace.scope, args.delivery, args.source,
                                       json.loads(args.area.read_text(encoding="utf-8-sig")), args.author,
                                       json.loads(args.details.read_text(encoding="utf-8-sig")) if args.details else {}))
        elif args.command == "remove-account":
            workspace.remove(args.name)
        else:
            workspace.adapters = SourceAdapters(args.source_root, args.source_sqlite, registry=workspace.store.path)
            if args.intake_catalog:
                from .named_intake import configure
                configure(workspace, args.intake_catalog)
            from . import hub_exchange
            hub_exchange.start(workspace,args)
            if workspace.hub and args.pdf_outbox:
                parser.error("Use Hub delivery or an independent export folder, not both.")
            if (args.pdf_folder or args.pdf_standard or args.pdf_at or args.pdf_outbox) and not (
                    workspace.hub and args.pdf_folder and not args.pdf_standard):
                from .pdf_inbox import Inbox
                if not args.pdf_folder or not args.pdf_standard:
                    parser.error("Specify --pdf-folder and --pdf-standard together")
                workspace.pdf_inbox = Inbox(workspace,args.pdf_folder,args.pdf_standard,args.pdf_minutes,args.pdf_at,args.pdf_outbox)
                workspace.pdf_inbox.start()
            server.workspace = workspace
            server.origin = f"http://127.0.0.1:{server.server_port}"
            print(server.origin, flush=True)
            if args.stop_on_eof:
                def watch_parent():
                    while sys.stdin.buffer.read(1):
                        pass
                    server.shutdown()
                Thread(target=watch_parent, daemon=True).start()
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if getattr(workspace,"hub",None):
            workspace.hub.close()
        if hasattr(workspace,"pdf_inbox"):
            workspace.pdf_inbox.close()
        workspace.worker.shutdown(cancel_futures=True)


if __name__ == "__main__":
    main()
