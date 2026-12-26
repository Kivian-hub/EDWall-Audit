"""Versioned extraction templates and JSON Pointer field provenance (AU-5 slice).

This is a small product-layer foundation for AU-5.  It stores immutable template
versions in SQLite and applies a JSON template to an already parsed JSON
document.  File-format readers, preview/UI and the other AU-5 formats are not
part of this slice.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
import base64
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from typing import Any, Mapping


_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")
_BAD_ESCAPE = re.compile(r"~(?![01])")
_ARRAY_INDEX = re.compile(r"0|[1-9][0-9]{0,8}\Z")
_TEMPLATE_KEYS = {"id", "version", "documentKind", "records", "where", "fields"}
_XLSX_TEMPLATE_KEYS = {"id", "version", "sheet", "headerRows", "dataStartRow", "key", "fields"}
_XML_TEMPLATE_KEYS = {"id", "version", "documentKind", "namespace", "records", "where", "fields"}
_REGEX_TEMPLATE_KEYS = {"id", "version", "documentKind", "documentPattern",
                        "recordPattern", "flags", "fields", "key"}
_DOCX_TEMPLATE_KEYS = {"id", "version", "documentKind", "titlePattern", "paragraphFields",
                       "headerRow", "dataStartRow", "fields", "key"}
_PDF_TEMPLATE_KEYS = {"id", "version", "documentKind", "titlePattern", "pageFields",
                      "headerLabels", "dataEndPattern", "fields", "key"}
_LEGACY_TEMPLATE_COLUMNS = {"id", "version", "body", "sha", "actor", "at"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS extraction_template (
    id TEXT NOT NULL,
    version TEXT NOT NULL,
    body TEXT NOT NULL,
    sha TEXT NOT NULL,
    actor TEXT NOT NULL,
    at TEXT NOT NULL,
    project TEXT NOT NULL,
    scope TEXT NOT NULL,
    PRIMARY KEY (project, scope, id, version)
);
"""


class TemplateError(ValueError):
    """Raised for an invalid template or an unreadable record in a document."""

    def __init__(self, code: str, locator: str, message: str):
        self.code = code
        self.locator = locator
        self.message = message
        super().__init__(f"{code} at {locator}: {message}")


PARSE_TIMEOUT_SECONDS = 5.0
MAX_DOCUMENT_BYTES = 32 * 1024 * 1024
_PARSE_LIMITATIONS = {
    "json-pointer": [
        "strict UTF-8 JSON; duplicate object members and NaN/Infinity are rejected",
        "field values must be text, or null only when nullable=true; no normalization is applied",
        "JSON Pointer tokens are exact; array indexes are zero-based decimals",
    ],
    "xlsx-two-row": [
        "xlsx-two-row only: two consecutive header rows and one named sheet",
        "header labels are exact; merged header cells resolve to their top-left anchor",
        "no formula evaluation; only stored cell values are read",
    ],
    "xml-namespaced": [
        "ElementTree namespace-aware element paths only; the namespace must match exactly",
        "DTD and entity declarations are rejected",
        "field values are leaf text or attributes; nested field elements are rejected",
    ],
    "regex-text": [
        "UTF-8 text only; allowed flags: MULTILINE, IGNORECASE, DOTALL",
        "fields are named groups of recordPattern; offsets are Python str code points",
        "a worker timeout cancels regex extraction on pathological text",
    ],
    "docx-report": [
        "word/document.xml only; direct body paragraphs and tables",
        "titlePattern and paragraphFields use named group value; table headers are exact labels",
        "headers, footers and footnotes are not read",
    ],
    "pdf-layout": [
        "unencrypted PDF-1.4 with direct streams, optional ASCII85/Flate filters",
        "Tm/Tj with single-byte bfchar maps, 8 MiB per decoded page, 32 MiB total",
        "page fields, headers and rows come from extracted text lines",
    ],
}


def parse_limits(kind: str, timeout_seconds: float | None = None) -> dict[str, Any]:
    """Return machine-readable parser limits/limitations for an extraction result."""
    if kind not in _PARSE_LIMITATIONS:
        raise ValueError("UNKNOWN_TEMPLATE_KIND")
    return {"maxDocumentBytes": MAX_DOCUMENT_BYTES,
            "timeoutSeconds": timeout_seconds,
            "limitations": list(_PARSE_LIMITATIONS[kind])}


def _check_timeout(timeout: float | int) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError("timeoutSeconds must be a positive number")
    return float(timeout)


def _run_limited_worker(operation: str, payload: dict[str, Any], timeout: float | int,
                       timeout_code: str) -> dict[str, Any]:
    """Run one extraction in a fresh Python child; kill it on the wall-clock limit."""
    limit = _check_timeout(timeout)
    request = {"operation": operation, "timeoutSeconds": limit, **payload}
    source_root = str(Path(__file__).resolve().parents[2])
    environment = os.environ.copy()
    previous = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = source_root + ((os.pathsep + previous) if previous else "")
    try:
        completed = subprocess.run(
            [sys.executable, "-B", "-c",
             "from tectum.audit.templates import _worker_main; _worker_main()"],
            input=json.dumps(request, ensure_ascii=False).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=source_root,
            env=environment, timeout=limit, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise TemplateError(timeout_code, "", f"extraction exceeded {limit:g} seconds; worker cancelled") from exc
    if completed.returncode == 3:
        try:
            error = json.loads(completed.stdout.decode("utf-8"))["__templateError__"]
            raise TemplateError(error["code"], error["locator"], error["message"])
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise TemplateError("EXTRACTION_WORKER_FAILED", "", "malformed child error") from exc
    if completed.returncode != 0:
        raise TemplateError("EXTRACTION_WORKER_FAILED", "",
                            f"extraction worker failed (exit {completed.returncode})")
    try:
        return json.loads(completed.stdout.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise TemplateError("EXTRACTION_WORKER_FAILED", "", "malformed child result") from exc


def _worker_main() -> None:
    request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    try:
        operation = request["operation"]
        if operation == "registered":
            from .sources import SourceRegistry
            result = _extract_registered_original_inprocess(
                SourceRegistry(request["db"]), request["delivery"], request["source"], request["template"])
        elif operation == "regex-text":
            from .regex_templates import _extract_regex_inprocess
            result = _extract_regex_inprocess(base64.b64decode(request["raw"]), request["template"],
                                              source=request.get("source"))
        else:
            raise ValueError("unknown extraction operation")
    except TemplateError as error:
        sys.stdout.buffer.write(json.dumps({"__templateError__": {"code": error.code,
                                          "locator": error.locator, "message": error.message}},
                                         ensure_ascii=False).encode("utf-8"))
        raise SystemExit(3)
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))


def _encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _tokenize(pointer: Any, locator: str) -> list[str]:
    if (type(pointer) is not str or not pointer.startswith("/")
            or _BAD_ESCAPE.search(pointer)):
        raise TemplateError("INVALID_POINTER", locator,
                            "JSON Pointer must start with / and use ~0/~1 escapes")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]


def resolve_pointer(document: Any, pointer: str) -> Any:
    """Resolve a JSON Pointer. Token text is compared without normalisation."""
    node = document
    for token in _tokenize(pointer, pointer):
        if type(node) is dict and token in node:
            node = node[token]
        elif (type(node) is list and _ARRAY_INDEX.fullmatch(token)
              and int(token) < len(node)):
            node = node[int(token)]
        else:
            raise TemplateError("UNSUPPORTED_STRUCTURE", pointer,
                                f"cannot resolve token {token!r}")
    return node


def template_kind(template: Any) -> str:
    """Classify a stored template by its own structure."""
    if type(template) is dict and set(template) == _TEMPLATE_KEYS:
        return "json-pointer"
    if type(template) is dict and set(template) == _XLSX_TEMPLATE_KEYS:
        return "xlsx-two-row"
    if type(template) is dict and set(template) == _XML_TEMPLATE_KEYS:
        return "xml-namespaced"
    if type(template) is dict and set(template) == _REGEX_TEMPLATE_KEYS:
        return "regex-text"
    if type(template) is dict and set(template) == _DOCX_TEMPLATE_KEYS:
        return "docx-report"
    if type(template) is dict and set(template) == _PDF_TEMPLATE_KEYS:
        return "pdf-layout"
    raise TemplateError("INVALID_TEMPLATE", "template",
                        "expected a JSON-pointer, xlsx-two-row, xml-namespaced, regex-text, "
                        "docx-report or pdf-layout template")


def _validate_json_template(template: Mapping[str, Any]) -> None:
    """Check the JSON Pointer extraction template schema used by this slice."""
    if type(template) is not dict or set(template) != _TEMPLATE_KEYS:
        raise TemplateError("INVALID_TEMPLATE", "template",
                            "expected keys: id, version, documentKind, records, where, fields")
    if not isinstance(template["id"], str) or not template["id"].strip():
        raise TemplateError("INVALID_TEMPLATE", "id", "id must be non-empty text")
    if (not isinstance(template["version"], str)
            or not _VERSION.fullmatch(template["version"])):
        raise TemplateError("INVALID_TEMPLATE", "version", "version must be major.minor.patch")
    if not isinstance(template["documentKind"], str) or not template["documentKind"].strip():
        raise TemplateError("INVALID_TEMPLATE", "documentKind", "documentKind must be text")
    _tokenize(template["records"], "records")
    where = template["where"]
    if type(where) is not dict:
        raise TemplateError("INVALID_TEMPLATE", "where", "where must be an object")
    for pointer, expected in where.items():
        _tokenize(pointer, "where")
        if type(expected) is not str:
            raise TemplateError("INVALID_TEMPLATE", "where", f"selector {pointer} must be text")
    fields = template["fields"]
    if type(fields) is not dict or not fields:
        raise TemplateError("INVALID_TEMPLATE", "fields", "fields must be a non-empty object")
    for name, rule in fields.items():
        if (not isinstance(name, str) or not name.strip() or type(rule) is not dict
                or set(rule) != {"pointer", "nullable"} or type(rule["nullable"]) is not bool):
            raise TemplateError("INVALID_TEMPLATE_FIELD", name, "expected pointer and nullable")
        _tokenize(rule["pointer"], "fields." + name)


def validate_template(template: Mapping[str, Any]) -> None:
    """Validate a JSON-pointer, XLSX two-row, XML namespaced or regex-text template."""
    kind = template_kind(template)
    if kind == "json-pointer":
        _validate_json_template(template)
    elif kind == "xlsx-two-row":
        from .xlsx_templates import validate_xlsx_template
        validate_xlsx_template(template)
    elif kind == "xml-namespaced":
        from .xml_templates import validate_xml_template
        validate_xml_template(template)
    elif kind == "regex-text":
        from .regex_templates import validate_regex_template
        validate_regex_template(template)
    elif kind == "docx-report":
        from .docx_templates import validate_docx_template
        validate_docx_template(template)
    else:
        from .pdf_templates import validate_pdf_template
        validate_pdf_template(template)


def template_sha256(template: Mapping[str, Any]) -> str:
    """Canonical SHA-256 of a validated template (object key order is irrelevant)."""
    validate_template(template)
    return sha256(_encode(template).encode("utf-8")).hexdigest()


def extract_json(document: Any, template: Mapping[str, Any], *, source: str | None = None) -> dict[str, Any]:
    """Extract matching records from parsed JSON with a JSON Pointer per field.

    The result contains value, absolute pointer and locator for every field.
    A field value must be text or (when nullable) null.  The caller supplies the
    source label; it is not hashed here and no document hashing is performed.
    """
    validate_template(template)
    if template_kind(template) != "json-pointer":
        raise TemplateError("TEMPLATE_KIND_MISMATCH", "template", "expected a JSON-pointer template")
    if not isinstance(document, dict) or document.get("kind") != template["documentKind"]:
        raise TemplateError("UNSUPPORTED_DOCUMENT_KIND", "/kind",
                            "document kind does not match the template")
    records_value = resolve_pointer(document, template["records"])
    if type(records_value) is not list:
        raise TemplateError("UNSUPPORTED_STRUCTURE", template["records"],
                            "records pointer must point to an array")
    records: list[dict[str, Any]] = []
    for index, record in enumerate(records_value):
        base = f"{template['records']}/{index}"
        if type(record) is not dict:
            raise TemplateError("UNSUPPORTED_STRUCTURE", base, "record must be an object")
        matched = True
        for pointer, expected in template["where"].items():
            actual = resolve_pointer(record, pointer)
            if type(actual) is not str:
                raise TemplateError("UNSUPPORTED_SELECTOR_TYPE", base + pointer,
                                    "selector must be text")
            if actual != expected:
                matched = False
                break
        if not matched:
            continue
        fields: dict[str, Any] = {}
        for name, rule in template["fields"].items():
            pointer = base + rule["pointer"]
            value = resolve_pointer(record, rule["pointer"])
            if not (type(value) is str or (value is None and rule["nullable"])):
                raise TemplateError("UNSUPPORTED_FIELD_TYPE", pointer,
                                    "field must be text or nullable null")
            locator = f"{source}#{pointer}" if source else pointer
            fields[name] = {"value": value, "pointer": pointer, "locator": locator}
        records.append(fields)
    if not records:
        raise TemplateError("NO_MATCH", template["records"], "no record matches the template")
    return {
        "template": {"id": template["id"], "version": template["version"],
                     "sha256": template_sha256(template)},
        "source": source,
        "documentKind": template["documentKind"],
        "records": records,
        "parseLimits": parse_limits("json-pointer"),
    }


MAX_JSON_BYTES = 32 * 1024 * 1024


def load_json_document(raw: bytes) -> Any:
    """Parse strict UTF-8 JSON (reject duplicate members and NaN/Infinity)."""
    if not isinstance(raw, (bytes, bytearray)):
        raise TemplateError("INVALID_JSON", "", "document must be bytes")
    if len(raw) > MAX_JSON_BYTES:
        raise TemplateError("DOCUMENT_TOO_LARGE", "", "document exceeds the 32 MiB limit")

    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise TemplateError("DUPLICATE_JSON_MEMBER", "", "duplicate JSON object member")
        return result

    def invalid(value):
        raise TemplateError("INVALID_JSON_LITERAL", value, "invalid JSON literal")

    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TemplateError("INVALID_JSON", "", str(exc)) from exc


def extract_registered_json(source_registry: Any, delivery_id: int, source_id: str,
                            template: Mapping[str, Any]) -> dict[str, Any]:
    """Read a registered original from SourceRegistry and apply a JSON template.

    The returned source record is the immutable SourceRegistry provenance
    (path, sha256, bytes, originalRevision, originalDescriptorSha256).  This
    function only reads the registries and the original bytes.
    """
    source, raw = source_registry.original(delivery_id, source_id)
    document = load_json_document(raw)
    result = extract_json(document, template, source=source["path"])
    result["source"] = source
    result["deliveryId"] = delivery_id
    return result


def _extract_registered_original_inprocess(source_registry: Any, delivery_id: int, source_id: str,
                                         template: Mapping[str, Any]) -> dict[str, Any]:
    """Dispatch without a child process (used inside the worker and for timeout=None)."""
    kind = template_kind(template)
    if kind == "json-pointer":
        result = extract_registered_json(source_registry, delivery_id, source_id, template)
    elif kind == "xlsx-two-row":
        from .xlsx_templates import extract_registered_xlsx
        result = extract_registered_xlsx(source_registry, delivery_id, source_id, template)
    elif kind == "xml-namespaced":
        from .xml_templates import extract_registered_xml
        result = extract_registered_xml(source_registry, delivery_id, source_id, template)
    elif kind == "regex-text":
        from .regex_templates import _extract_regex_inprocess
        source, raw = source_registry.original(delivery_id, source_id)
        result = _extract_regex_inprocess(raw, template, source=source["path"])
        result["source"] = source
        result["deliveryId"] = delivery_id
    elif kind == "docx-report":
        from .docx_templates import extract_registered_docx
        result = extract_registered_docx(source_registry, delivery_id, source_id, template)
    else:
        from .pdf_templates import extract_registered_pdf
        result = extract_registered_pdf(source_registry, delivery_id, source_id, template)
    result["parseLimits"] = parse_limits(kind)
    return result


def extract_registered_original(source_registry: Any, delivery_id: int, source_id: str,
                                 template: Mapping[str, Any], *,
                                 timeout: float | int | None = PARSE_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Read a registered original and apply its template under a wall-clock limit.

    The default path runs in a fresh Python child (CLI/HTTP/Server preview) and is
    killed on timeout.  timeout=None is the explicitly unlimited in-process diagnostic.
    """
    validate_template(template)
    kind = template_kind(template)
    if timeout is None:
        return _extract_registered_original_inprocess(source_registry, delivery_id, source_id, template)
    limit = _check_timeout(timeout)
    code = "REGEX_TIMEOUT" if kind == "regex-text" else "EXTRACTION_TIMEOUT"
    result = _run_limited_worker("registered", {"db": str(source_registry.path),
                                                "delivery": delivery_id, "source": source_id,
                                                "template": template}, limit, code)
    result["parseLimits"] = parse_limits(kind, limit)
    return result


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class TemplateRegistry:
    """SQLite storage of immutable scoped (project, scope, id, version) templates.

    A registry constructed without project/scope keeps the legacy unscoped
    namespace (empty project and scope), so existing callers stay readable.
    A scoped registry only sees and writes its own project/scope.
    """

    def __init__(self, database: str | Path, project: str | None = None,
                 scope: str | None = None):
        if (project is None) != (scope is None):
            raise ValueError("INVALID_TEMPLATE_SCOPE: project and scope must be supplied together")
        if project is not None and (not isinstance(project, str) or not project.strip()
                                    or not isinstance(scope, str) or not scope.strip()):
            raise ValueError("INVALID_TEMPLATE_SCOPE: project and scope must be non-empty text")
        self.path = Path(database).resolve()
        self.project = project
        self.scope = scope
        self._ensure_schema()

    def _namespace(self):
        return (self.project, self.scope) if self.project is not None else ("", "")

    def _ensure_schema(self):
        with self._db(write=True) as db:
            columns = [row["name"] for row in db.execute("PRAGMA table_info(extraction_template)")]
            if not columns:
                db.execute(SCHEMA)
                return
            if {"project", "scope"} <= set(columns):
                return
            if set(columns) != _LEGACY_TEMPLATE_COLUMNS:
                raise ValueError("UNSUPPORTED_TEMPLATE_SCHEMA")
            db.execute("ALTER TABLE extraction_template RENAME TO extraction_template_legacy")
            db.execute(SCHEMA)
            project, scope = self._namespace()
            db.execute(
                "INSERT INTO extraction_template(project,scope,id,version,body,sha,actor,at) "
                "SELECT ?,?,id,version,body,sha,actor,at FROM extraction_template_legacy "
                "ORDER BY rowid", (project, scope)
            )
            db.execute("DROP TABLE extraction_template_legacy")

    @contextmanager
    def _db(self, write: bool = False):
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

    def register(self, template: Mapping[str, Any], *, actor: str) -> dict[str, Any]:
        """Store a template version once per project/scope; equal bytes are idempotent."""
        validate_template(template)
        if not isinstance(actor, str) or not actor.strip():
            raise TemplateError("INVALID_ACTOR", "actor", "actor must be non-empty text")
        actor = actor.strip()
        body = _encode(template)
        digest = sha256(body.encode("utf-8")).hexdigest()
        key, version = template["id"], template["version"]
        project, scope = self._namespace()
        with self._db(write=True) as db:
            prior = db.execute(
                "SELECT sha FROM extraction_template "
                "WHERE project=? AND scope=? AND id=? AND version=?",
                (project, scope, key, version)
            ).fetchone()
            if prior is not None:
                if prior["sha"] != digest:
                    raise TemplateError("TEMPLATE_VERSION_CONFLICT", f"{key}@{version}",
                                        "the template version already has different content")
                result = {"id": key, "version": version, "sha256": digest, "created": False}
            else:
                db.execute(
                    "INSERT INTO extraction_template(project,scope,id,version,body,sha,actor,at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (project, scope, key, version, body, digest, actor, _now())
                )
                result = {"id": key, "version": version, "sha256": digest, "created": True}
        if self.project is not None:
            result["project"], result["scope"] = self.project, self.scope
        return result

    def get(self, template_id: str, version: str) -> dict[str, Any]:
        project, scope = self._namespace()
        with self._db() as db:
            row = db.execute(
                "SELECT project, scope, id, version, body, sha, actor, at FROM extraction_template "
                "WHERE project=? AND scope=? AND id=? AND version=?",
                (project, scope, template_id, version)
            ).fetchone()
        if row is None:
            raise TemplateError("TEMPLATE_NOT_FOUND", f"{template_id}@{version}",
                                "template version was not found")
        if sha256(row["body"].encode("utf-8")).hexdigest() != row["sha"]:
            raise TemplateError("TEMPLATE_HASH_MISMATCH", f"{template_id}@{version}",
                                "stored template body does not match its hash")
        template = json.loads(row["body"])
        validate_template(template)
        return {"id": row["id"], "version": row["version"], "template": template,
                "sha256": row["sha"], "actor": row["actor"], "at": row["at"],
                "project": row["project"], "scope": row["scope"]}

    def versions(self, template_id: str) -> list[dict[str, Any]]:
        project, scope = self._namespace()
        with self._db() as db:
            rows = db.execute(
                "SELECT project, scope, version, sha, actor, at FROM extraction_template "
                "WHERE project=? AND scope=? AND id=? ORDER BY rowid",
                (project, scope, template_id)
            ).fetchall()
        return [{"version": row["version"], "sha256": row["sha"], "actor": row["actor"],
                 "at": row["at"], "project": row["project"], "scope": row["scope"]}
                for row in rows]

    def catalog(self) -> list[dict[str, Any]]:
        project, scope = self._namespace()
        with self._db() as db:
            rows = db.execute(
                "SELECT project, scope, id, version, sha, actor, at FROM extraction_template "
                "WHERE project=? AND scope=? ORDER BY id, rowid",
                (project, scope)
            ).fetchall()
        return [{"id": row["id"], "version": row["version"], "sha256": row["sha"],
                 "actor": row["actor"], "at": row["at"], "project": row["project"],
                 "scope": row["scope"]} for row in rows]


__all__ = [
    "TemplateError", "TemplateRegistry", "extract_json", "extract_registered_json",
    "extract_registered_original", "load_json_document", "resolve_pointer",
    "template_kind", "template_sha256", "validate_template",
]
