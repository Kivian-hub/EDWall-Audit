"""AU-5 parse limits: machine-readable limitations and cancellable regex timeout."""

from __future__ import annotations

import json
from pathlib import Path
import time

import pytest

from tectum.audit import (
    MAX_DOCUMENT_BYTES,
    PARSE_TIMEOUT_SECONDS,
    TemplateError,
    extract_regex,
    extract_registered_original,
    parse_limits,
)
from tectum.audit.sources import SourceRegistry


ROOT = Path(__file__).resolve().parents[3]
PROBES = ROOT / ".local" / "checks"
FIXTURES = ROOT / "verification" / "fixtures"

CASES = [
    ("json-pointer", "au5-json-01", "wire-delivery-json", "au5-json", "equipment-power"),
    ("xlsx-two-row", "au5-xlsx-02", "workbook", "au5-xlsx", "equipment-two-row"),
    ("xml-namespaced", "au5-xml-02", "wire-delivery-xml", "au5-xml", "equipment-xml"),
    ("regex-text", "au5-regex-01", "load-report", "au5-regex", "equipment-regex"),
    ("docx-report", "au5-docx-01", "equipment-docx", "au5-docx", "equipment-docx"),
    ("pdf-layout", "au5-pdf-03", "equipment-pdf", "au5-pdf", "equipment-pdf"),
]


def fixture_template(directory: str, stem: str) -> dict:
    return json.loads((FIXTURES / directory / (stem + "-1.1.0.json")).read_text(encoding="utf-8"))


def test_parse_limits_metadata_on_all_registered_kinds():
    for kind, probe, source, fixtures, stem in CASES:
        template = fixture_template(fixtures, stem)
        registry = SourceRegistry(PROBES / probe / "audit.sqlite3")
        result = extract_registered_original(registry, 1, source, template)
        limits = result["parseLimits"]
        assert limits["maxDocumentBytes"] == MAX_DOCUMENT_BYTES
        assert limits["timeoutSeconds"] == PARSE_TIMEOUT_SECONDS
        assert len(limits["limitations"]) == 3
        assert all(isinstance(line, str) and line for line in limits["limitations"])
        assert result["template"]["id"] == template["id"]
        assert result["records"]


def test_parse_limits_unknown_kind_and_timeout_validation():
    with pytest.raises(ValueError) as error:
        parse_limits("does-not-exist")
    assert str(error.value) == "UNKNOWN_TEMPLATE_KIND"
    template = fixture_template("au5-regex", "equipment-regex")
    raw = (PROBES / "au5-regex-01" / "originals" / "R1" / "report.txt").read_bytes()
    with pytest.raises(ValueError) as error:
        extract_regex(raw, template, timeout=0)
    assert str(error.value) == "timeoutSeconds must be a positive number"


def test_regex_timeout_cancels_worker_and_next_extraction_works():
    template = fixture_template("au5-regex", "equipment-regex")
    raw = (PROBES / "au5-regex-01" / "originals" / "R1" / "report.txt").read_bytes()
    pathological = {
        "id": "catastrophic-example", "version": "0.0.1", "documentKind": "bad-report",
        "documentPattern": "^.*", "recordPattern": "(?P<key>a+)+$",
        "flags": [], "fields": ["key"], "key": ["key"],
    }
    start = time.monotonic()
    with pytest.raises(TemplateError) as error:
        extract_regex(b"a" * 28 + b"!", pathological, source="bad.txt", timeout=0.15)
    elapsed = time.monotonic() - start
    assert error.value.code == "REGEX_TIMEOUT"
    assert "worker cancelled" in error.value.message
    assert elapsed < 3.0
    result = extract_regex(raw, template, source="R1/report.txt")
    assert len(result["records"]) == 4
    assert result["parseLimits"]["timeoutSeconds"] == PARSE_TIMEOUT_SECONDS

