"""Regex text extraction templates with named groups and exact offsets (AU-5).

The template records a document pattern, a record pattern with named groups,
allowed regex flags, selected fields and the record key.  Field provenance is
value plus start/end character offsets, 1-based line/column and a locator.
"""

from __future__ import annotations

import base64
import re

from .templates import (PARSE_TIMEOUT_SECONDS, TemplateError, _check_timeout, _run_limited_worker,
                        parse_limits, template_sha256)


_REGEX_TEMPLATE_KEYS = {"id", "version", "documentKind", "documentPattern",
                        "recordPattern", "flags", "fields", "key"}
FLAG_VALUES = {"MULTILINE": re.MULTILINE, "IGNORECASE": re.IGNORECASE, "DOTALL": re.DOTALL}
MAX_TEXT_BYTES = 32 * 1024 * 1024


def _compile(template):
    flags = 0
    for name in template["flags"]:
        flags |= FLAG_VALUES[name]
    return (re.compile(template["recordPattern"], flags),
            re.compile(template["documentPattern"], flags))


def validate_regex_template(template) -> None:
    if type(template) is not dict or set(template) != _REGEX_TEMPLATE_KEYS:
        raise TemplateError("INVALID_TEMPLATE", "template",
                            "expected keys: id, version, documentKind, documentPattern, "
                            "recordPattern, flags, fields, key")
    if not isinstance(template["id"], str) or not template["id"].strip():
        raise TemplateError("INVALID_TEMPLATE", "id", "id must be non-empty text")
    if (not isinstance(template["version"], str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", template["version"])):
        raise TemplateError("INVALID_TEMPLATE", "version", "version must be major.minor.patch")
    if not isinstance(template["documentKind"], str) or not template["documentKind"].strip():
        raise TemplateError("INVALID_TEMPLATE", "documentKind", "documentKind must be non-empty text")
    fields = template["fields"]
    if (type(fields) is not list or not fields
            or any(not isinstance(name, str) or not name for name in fields)
            or len(fields) != len(set(fields))):
        raise TemplateError("INVALID_TEMPLATE_FIELD", "fields", "fields must be unique non-empty names")
    key = template["key"]
    if (type(key) is not list or not key or len(key) != len(set(key))
            or not set(key) <= set(fields)):
        raise TemplateError("INVALID_TEMPLATE_KEY", "key", "key must be a unique subset of fields")
    flags = template["flags"]
    if type(flags) is not list or len(flags) != len(set(flags)):
        raise TemplateError("INVALID_TEMPLATE_FLAGS", "flags", "flags must be a unique list")
    for name in flags:
        if name not in FLAG_VALUES:
            raise TemplateError("INVALID_TEMPLATE_FLAGS", str(name), "unsupported regex flag")
    if not isinstance(template["documentPattern"], str) or not isinstance(template["recordPattern"], str):
        raise TemplateError("INVALID_TEMPLATE_REGEX", "pattern", "patterns must be text")
    try:
        record_re, document_re = _compile(template)
    except re.error as exc:
        raise TemplateError("INVALID_TEMPLATE_REGEX", "pattern", str(exc)) from exc
    missing = set(fields) - set(record_re.groupindex)
    if missing:
        raise TemplateError("UNKNOWN_FIELD_GROUP", ", ".join(sorted(missing)),
                            "template field is not a named group in recordPattern")


def _extract_regex_inprocess(raw: bytes, template, *, source: str | None = None) -> dict:
    validate_regex_template(template)
    if not isinstance(raw, (bytes, bytearray)):
        raise TemplateError("INVALID_TEXT", "", "document must be bytes")
    if len(raw) > MAX_TEXT_BYTES:
        raise TemplateError("DOCUMENT_TOO_LARGE", "", "document exceeds the 32 MiB limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TemplateError("INVALID_TEXT", "", str(exc)) from exc
    record_re, document_re = _compile(template)
    if document_re.search(text) is None:
        raise TemplateError("UNSUPPORTED_DOCUMENT_KIND", "document",
                            "documentPattern did not match the document")
    records = []
    seen = {}
    key_field = template["key"][0]
    for match in record_re.finditer(text):
        fields = {}
        for name in template["fields"]:
            value = match.group(name)
            if value is None:
                raise TemplateError("MISSING_FIELD", name, "named group did not participate in the match")
            start, end = match.span(name)
            line = text.count("\n", 0, start) + 1
            column = start - text.rfind("\n", 0, start)
            locator = (f"{source}#chars={start}-{end}" if source
                       else f"chars={start}-{end}")
            fields[name] = {"value": value, "start": start, "end": end,
                            "line": line, "column": column, "locator": locator}
        key = tuple(fields[name]["value"] for name in template["key"])
        if key in seen:
            raise TemplateError("DUPLICATE_KEY", fields[key_field]["locator"],
                                f"duplicate key {list(key)}; first at {seen[key]}")
        seen[key] = fields[key_field]["locator"]
        records.append(fields)
    if not records:
        raise TemplateError("NO_MATCH", "recordPattern", "recordPattern matched no records")
    return {"template": {"id": template["id"], "version": template["version"],
                         "sha256": template_sha256(template)},
            "source": source, "documentKind": template["documentKind"],
            "textLength": len(text), "records": records,
            "parseLimits": parse_limits("regex-text")}


def extract_regex(raw: bytes, template, *, source: str | None = None,
                  timeout: float | int | None = PARSE_TIMEOUT_SECONDS) -> dict:
    """Extract regex fields under a child-process wall-clock timeout (catchable cancel)."""
    validate_regex_template(template)
    if not isinstance(raw, (bytes, bytearray)):
        raise TemplateError("INVALID_TEXT", "", "document must be bytes")
    if timeout is None:
        return _extract_regex_inprocess(raw, template, source=source)
    limit = _check_timeout(timeout)
    payload = {"raw": base64.b64encode(bytes(raw)).decode("ascii"),
               "template": template, "source": source}
    result = _run_limited_worker("regex-text", payload, limit, "REGEX_TIMEOUT")
    result["parseLimits"] = parse_limits("regex-text", limit)
    return result


def extract_registered_regex(source_registry, delivery_id: int, source_id: str, template) -> dict:
    source, raw = source_registry.original(delivery_id, source_id)
    result = extract_regex(raw, template, source=source["path"])
    result["source"] = source
    result["deliveryId"] = delivery_id
    return result


__all__ = ["extract_registered_regex", "extract_regex", "validate_regex_template"]
