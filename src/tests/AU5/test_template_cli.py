"""AU-5 operator slice: registered original + versioned template extraction CLI."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pytest

from tectum.audit import (
    TemplateError,
    TemplateRegistry,
    extract_registered_json,
    load_json_document,
)
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main


def template(version="1.0.0"):
    return {
        "id": "equipment-power",
        "version": version,
        "documentKind": "delivery",
        "records": "/facts",
        "where": {"/source": "equipment", "/field": "power"},
        "fields": {
            "equipment": {"pointer": "/subject", "nullable": False},
            "power": {"pointer": "/value", "nullable": True},
            "unit": {"pointer": "/unit", "nullable": True},
        },
    }


def document():
    return {"kind": "delivery", "facts": [
        {"source": "equipment", "field": "power", "subject": "EQ-01", "value": None,
         "unit": "kW", "cell": "D2"},
        {"source": "equipment", "field": "power", "subject": "EQ-02", "value": "110",
         "unit": "kW", "cell": "D3"},
        {"source": "equipment", "field": "current", "subject": "EQ-01", "value": "8",
         "unit": "A", "cell": "D2"},
        {"source": "equipment", "field": "power", "subject": "EQ-03", "value": "60",
         "unit": "kW", "cell": "D4"},
    ]}


def add_source(root: Path, body: bytes, revision: str = "R1"):
    folder = root / "originals"
    target = folder / revision / "payload.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "JSON-01", "supplier": "supplier-json",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "JSON-test", "revision": revision, "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "payload", "action": "add", "path": f"{revision}/payload.json",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"), LocalFiles(folder).open)
    return registry, receipt


def test_extract_registered_json_links_original_provenance(tmp_path):
    body = json.dumps(document()).encode("utf-8")
    sources, receipt = add_source(tmp_path, body)
    templates = TemplateRegistry(tmp_path / "templates.sqlite3")
    templates.register(template(), actor="tester")
    stored = templates.get("equipment-power", "1.0.0")["template"]

    source_before = sha256(sources.path.read_bytes()).hexdigest()
    template_before = sha256(templates.path.read_bytes()).hexdigest()
    result = extract_registered_json(sources, receipt["id"], "payload", stored)
    assert result["source"]["id"] == "payload"
    assert result["source"]["originalRevision"] == "R1"
    assert result["source"]["sha256"] == sha256(body).hexdigest()
    assert result["source"] == sources.original(receipt["id"], "payload")[0]
    assert result["deliveryId"] == receipt["id"]
    assert [item["equipment"]["value"] for item in result["records"]] == ["EQ-01", "EQ-02", "EQ-03"]
    assert result["records"][1]["power"]["locator"] == "R1/payload.json#/facts/1/value"
    assert sha256(sources.path.read_bytes()).hexdigest() == source_before
    assert sha256(templates.path.read_bytes()).hexdigest() == template_before


def test_registered_original_error_leaves_state_unchanged(tmp_path, capsys):
    body = json.dumps({"kind": "delivery", "facts": {"unexpected": []}}).encode("utf-8")
    sources, receipt = add_source(tmp_path, body)
    templates_path = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(templates_path)
    templates.register(template(), actor="tester")
    stored = templates.get("equipment-power", "1.0.0")["template"]
    before = (sha256(sources.path.read_bytes()).hexdigest(),
              sha256(templates_path.read_bytes()).hexdigest())

    with pytest.raises(TemplateError) as error:
        extract_registered_json(sources, receipt["id"], "payload", stored)
    assert (error.value.code, error.value.locator) == ("UNSUPPORTED_STRUCTURE", "/facts")
    assert before == (sha256(sources.path.read_bytes()).hexdigest(),
                      sha256(templates_path.read_bytes()).hexdigest())

    code = main(["--db", str(templates_path), "extract", "--registry", str(sources.path),
                 "--delivery", str(receipt["id"]), "--source", "payload",
                 "--template", "equipment-power", "--version", "1.0.0"])
    captured = capsys.readouterr()
    assert code == 1 and "UNSUPPORTED_STRUCTURE" in captured.err and captured.out == ""
    assert before == (sha256(sources.path.read_bytes()).hexdigest(),
                      sha256(templates_path.read_bytes()).hexdigest())


def test_cli_register_versions_get_and_extract(tmp_path, capsys):
    body = json.dumps(document()).encode("utf-8")
    sources, receipt = add_source(tmp_path, body)
    template_file = tmp_path / "equipment-power.json"
    template_file.write_text(json.dumps(template("1.1.0")), encoding="utf-8")
    database = tmp_path / "templates.sqlite3"

    assert main(["--db", str(database), "register", str(template_file), "--actor", "operator"]) == 0
    receipt_line = capsys.readouterr().out
    receipt_data = json.loads(receipt_line)
    assert receipt_data["created"] is True and receipt_data["version"] == "1.1.0"

    assert main(["--db", str(database), "versions", "equipment-power"]) == 0
    versions = json.loads(capsys.readouterr().out)
    assert [item["version"] for item in versions] == ["1.1.0"]

    assert main(["--db", str(database), "get", "equipment-power", "1.1.0"]) == 0
    stored = json.loads(capsys.readouterr().out)
    assert stored["template"] == template("1.1.0")

    assert main(["--db", str(database), "extract", "--registry", str(sources.path),
                 "--delivery", str(receipt["id"]), "--source", "payload",
                 "--template", "equipment-power", "--version", "1.1.0"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["template"]["version"] == "1.1.0"
    assert result["source"]["originalRevision"] == "R1"
    assert [item["equipment"]["value"] for item in result["records"]] == ["EQ-01", "EQ-02", "EQ-03"]
    assert result["records"][2]["unit"] == {
        "value": "kW", "pointer": "/facts/3/unit",
        "locator": "R1/payload.json#/facts/3/unit",
    }


def test_load_json_document_is_strict_about_bytes_and_duplicate_members():
    assert load_json_document(b"\xef\xbb\xbf{\"kind\":\"delivery\"}") == {"kind": "delivery"}
    with pytest.raises(TemplateError) as error:
        load_json_document(b'{"kind":"delivery","kind":"other"}')
    assert error.value.code == "DUPLICATE_JSON_MEMBER"
    with pytest.raises(TemplateError) as error:
        load_json_document(b'{"kind": NaN}')
    assert error.value.code == "INVALID_JSON_LITERAL"
    with pytest.raises(TemplateError) as error:
        load_json_document(b"{")
    assert error.value.code == "INVALID_JSON"
