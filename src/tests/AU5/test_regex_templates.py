"""AU-5 product regex template tests: named groups, offsets and refusals."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tectum.audit import (
    TemplateError,
    TemplateRegistry,
    extract_json,
    extract_regex,
    extract_registered_original,
    template_kind,
    template_sha256,
    validate_template,
)
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main
from tectum.audit.web import Workspace


ROOT = Path(__file__).resolve().parents[3]


def template(version="1.1.0"):
    return json.loads((ROOT / "tests" / "fixtures" / "audit-v1" / "au5-regex" /
                       f"equipment-regex-{version}.json").read_text(encoding="utf-8"))


R1_LINES = [
    "EDWALL AU-5 SYNTHETIC LOAD REPORT",
    "revision: R1",
    "LOAD F-001 EQ-01 POWER=110 UNIT=kW CELL=D2",
    "LOAD F-002 EQ-02 POWER=20 UNIT=kW CELL=D3",
    "LOAD F-003 EQ-03 POWER=30 UNIT=kW CELL=D4",
    "LOAD F-004 EQ-04 POWER=40 UNIT=kW CELL=D5",
    "NOTE F-005 EQ-01 CURRENT=8 UNIT=A CELL=D2",
]
R2_LINES = [
    "EDWALL AU-5 SYNTHETIC LOAD REPORT",
    "revision: R2",
    "LOAD  F-004  EQ-04  POWER=40  UNIT=kW  CELL=D5",
    "LOAD F-001 EQ-01 POWER=160 UNIT=kW CELL=D2",
    "LOAD   F-006   EQ-05   POWER=55   UNIT=kW   CELL=D6",
    "LOAD F-003 EQ-03 POWER=30 UNIT=kW CELL=D4",
    "LOAD F-002 EQ-02 POWER=20 UNIT=kW CELL=D3",
    "NOTE F-007 EQ-02 CURRENT=7 UNIT=A CELL=D3",
]


def text_of(lines):
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_regex_template_kind_validation_and_dispatch():
    value = template()
    validate_template(value)
    assert template_kind(value) == "regex-text"
    assert template_kind(template("1.0.0")) == "regex-text"
    assert len(template_sha256(value)) == 64
    bad = deepcopy(value)
    bad["flags"] = ["MULTILINE", "UNKNOWN"]
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_FLAGS"
    bad = deepcopy(value)
    bad["fields"].append("ghost")
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "UNKNOWN_FIELD_GROUP"
    bad = deepcopy(value)
    bad["recordPattern"] = "("
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_REGEX"
    with pytest.raises(TemplateError) as error:
        extract_json({}, value)
    assert error.value.code == "TEMPLATE_KIND_MISMATCH"


def test_extract_regex_multiline_named_groups_and_exact_offsets():
    raw = text_of(R1_LINES)
    assert len(raw.decode("utf-8")) == 258
    result = extract_regex(raw, template(), source="R1/report.txt")
    assert result["documentKind"] == "load-report" and result["textLength"] == 258
    assert len(result["records"]) == 4
    first = result["records"][0]
    assert first["equipment"] == {
        "value": "EQ-01", "start": 58, "end": 63, "line": 3, "column": 12,
        "locator": "R1/report.txt#chars=58-63",
    }
    assert first["power"]["value"] == "110" and first["power"]["start"] == 70
    assert first["unit"]["value"] == "kW"
    assert first["reportedCell"]["value"] == "D2"
    assert first["factId"] == {
        "value": "F-001", "start": 52, "end": 57, "line": 3, "column": 6,
        "locator": "R1/report.txt#chars=52-57",
    }
    assert [row["power"]["value"] for row in result["records"]] == ["110", "20", "30", "40"]
    assert [row["equipment"]["line"] for row in result["records"]] == [3, 4, 5, 6]


def test_extract_regex_r2_and_subset_version():
    same = template()
    first = extract_regex(text_of(R1_LINES), same, source="R1/report.txt")
    second = extract_regex(text_of(R2_LINES), same, source="R2/report.txt")
    assert second["textLength"] == 315
    assert [row["equipment"]["value"] for row in second["records"]] == [
        "EQ-04", "EQ-01", "EQ-05", "EQ-03", "EQ-02"
    ]
    assert second["records"][1]["power"]["value"] == "160"
    assert second["records"][1]["power"]["line"] == 4
    assert second["records"][1]["power"]["locator"] == "R2/report.txt#chars=117-120"
    assert extract_regex(text_of(R2_LINES), same, source="R2/report.txt") == second
    low = extract_regex(text_of(R1_LINES), template("1.0.0"), source="R1/report.txt")
    assert set(low["records"][0]) == {"equipment", "power"}
    assert low["records"] == [{key: row[key] for key in ("equipment", "power")}
                              for row in first["records"]]


def test_regex_duplicate_key_and_wrong_document_kind_refusals():
    duplicate_lines = (R1_LINES[:6] +
                       ["LOAD F-008 EQ-01 POWER=900 UNIT=kW CELL=D99"] +
                       R1_LINES[6:])
    duplicate = text_of(duplicate_lines)
    with pytest.raises(TemplateError) as error:
        extract_regex(duplicate, template(), source="R3-duplicate/report.txt")
    assert error.value.code == "DUPLICATE_KEY"
    assert error.value.locator == "R3-duplicate/report.txt#chars=227-232"
    assert "EQ-01" in error.value.message
    wrong = text_of(["EDWALL AU-5 SYNTHETIC LOAD SUMMARY"] + R1_LINES[1:])
    with pytest.raises(TemplateError) as error:
        extract_regex(wrong, template(), source="R4-wrong-header/report.txt")
    assert (error.value.code, error.value.locator) == ("UNSUPPORTED_DOCUMENT_KIND", "document")


def add_source(root, body):
    path = root / "originals" / "R1" / "report.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "REGEX-01", "supplier": "supplier-regex",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "Regex-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "load-report", "action": "add", "path": "R1/report.txt",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"),
                                LocalFiles(root / "originals").open)
    return registry, receipt


def test_regex_error_leaves_state_unchanged(tmp_path):
    duplicate = text_of(R1_LINES[:6] +
                        ["LOAD F-008 EQ-01 POWER=900 UNIT=kW CELL=D99"] + R1_LINES[6:])
    registry, receipt = add_source(tmp_path, duplicate)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    templates.register(template(), actor="tester")
    before = (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
              sha256(database.read_bytes()).hexdigest())
    with pytest.raises(TemplateError) as error:
        extract_registered_original(registry, receipt["id"], "load-report", template())
    assert error.value.code == "DUPLICATE_KEY"
    assert before == (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
                      sha256(database.read_bytes()).hexdigest())


def test_regex_template_registry_source_link_and_cli(tmp_path, capsys):
    body = text_of(R1_LINES)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    receipt_data = templates.register(template(), actor="tester")
    assert receipt_data["created"] is True
    assert receipt_data["sha256"] == template_sha256(template())
    assert templates.get("equipment-regex", "1.1.0")["template"] == template()
    result = extract_registered_original(registry, receipt["id"], "load-report", template())
    assert result["source"]["originalRevision"] == "R1"
    assert result["source"]["sha256"] == sha256(body).hexdigest()
    assert result["deliveryId"] == receipt["id"]
    assert result["records"][0]["equipment"]["value"] == "EQ-01"

    assert main(["--db", str(database), "extract", "--registry", str(registry.path),
                 "--delivery", str(receipt["id"]), "--source", "load-report",
                 "--template", "equipment-regex", "--version", "1.1.0"]) == 0
    cli_result = json.loads(capsys.readouterr().out)
    assert cli_result["records"] == result["records"]


def test_workspace_extract_template_dispatches_to_regex(tmp_path):
    workspace = Workspace(tmp_path / "workspace.sqlite3", "REGEX-01", "equipment")
    body = text_of(R1_LINES)
    root = tmp_path / "originals"
    path = root / "R1" / "report.txt"
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "REGEX-01", "supplier": "supplier-regex",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "Regex-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "load-report", "action": "add", "path": "R1/report.txt",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    receipt = workspace.sources.register(json.dumps(descriptor).encode("utf-8"),
                                          LocalFiles(root).open)
    workspace.templates.register(template(), actor="author")
    result = workspace.extract_template({
        "delivery": receipt["id"], "source": "load-report",
        "template": "equipment-regex", "version": "1.1.0",
    })
    assert result["template"]["id"] == "equipment-regex"
    assert result["records"][0]["equipment"]["locator"] == "R1/report.txt#chars=58-63"
    assert result["source"]["originalRevision"] == "R1"
