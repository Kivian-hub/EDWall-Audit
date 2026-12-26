"""AU-5 product XML namespace-aware template tests."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import pytest

from tectum.audit import (
    TemplateError,
    TemplateRegistry,
    extract_json,
    extract_registered_original,
    extract_xml,
    template_kind,
    template_sha256,
    validate_template,
)
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main
from tectum.audit.web import Workspace


ROOT = Path(__file__).resolve().parents[3]
NS = "urn:edwall:audit:xml-probe:1"


def template(version="1.1.0"):
    return json.loads((ROOT / "tests" / "fixtures" / "audit-v1" / "au5-xml" /
                       f"equipment-xml-{version}.json").read_text(encoding="utf-8"))


def document(facts, revision="R1", namespace=NS):
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f'<delivery xmlns={quoteattr(namespace)} revision={quoteattr(revision)} '
        f'deliveryId={quoteattr("xml-training-" + revision)} synthetic="true">',
        '  <facts>',
    ]
    for fact in facts:
        lines.append(f'    <fact id={quoteattr(fact["id"])}>')
        lines.append(f'      <subject>{escape(fact["subject"])}</subject>')
        lines.append(f'      <field>{escape(fact["field"])}</field>')
        value = fact["value"]
        if isinstance(value, dict):
            lines.append(f'      <value><amount>{escape(value["amount"])}</amount></value>')
        else:
            lines.append(f'      <value>{escape(value)}</value>')
        lines.append(f'      <unit>{escape(fact["unit"])}</unit>')
        lines.append(f'      <reportedCell>{escape(fact["reportedCell"])}</reportedCell>')
        lines.append('    </fact>')
    lines.extend(['  </facts>', '</delivery>', ''])
    return "\n".join(lines).encode("utf-8")


R1_FACTS = [
    {"id": "F-001", "subject": "EQ-01", "field": "power", "value": "110", "unit": "kW", "reportedCell": "D2"},
    {"id": "F-002", "subject": "EQ-02", "field": "power", "value": "20", "unit": "kW", "reportedCell": "D3"},
    {"id": "F-003", "subject": "EQ-01", "field": "current", "value": "8", "unit": "A", "reportedCell": "D2"},
]
R2_FACTS = [
    {"id": "F-002", "subject": "EQ-02", "field": "power", "value": "25", "unit": "kW", "reportedCell": "D3"},
    {"id": "F-001", "subject": "EQ-01", "field": "power", "value": "160", "unit": "kW", "reportedCell": "D2"},
    {"id": "F-004", "subject": "EQ-03", "field": "power", "value": "30", "unit": "kW", "reportedCell": "D4"},
    {"id": "F-005", "subject": "EQ-01", "field": "current", "value": "9", "unit": "A", "reportedCell": "D2"},
]


def test_xml_template_kind_validation_and_dispatch():
    value = template()
    validate_template(value)
    assert template_kind(value) == "xml-namespaced"
    assert template_kind(template("1.0.0")) == "xml-namespaced"
    assert len(template_sha256(value)) == 64
    bad = deepcopy(value)
    bad["namespace"] = ""
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE"
    bad = deepcopy(value)
    bad["fields"]["power"]["path"] = "/value"
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE"
    with pytest.raises(TemplateError) as error:
        extract_json({}, value)
    assert error.value.code == "TEMPLATE_KIND_MISMATCH"


def test_extract_xml_namespace_attributes_and_xpath_provenance():
    result = extract_xml(document(R1_FACTS), template(), source="R1/payload.xml")
    assert result["namespace"] == NS
    assert result["document"] == {"revision": "R1", "deliveryId": "xml-training-R1",
                                  "synthetic": "true"}
    assert result["filteredOut"] == 1 and len(result["records"]) == 2
    first = result["records"][0]
    assert first["equipment"] == {
        "value": "EQ-01", "xpath": "/delivery/facts/fact[1]/subject",
        "locator": "R1/payload.xml#/delivery/facts/fact[1]/subject",
    }
    assert first["power"]["value"] == "110"
    assert first["power"]["xpath"] == "/delivery/facts/fact[1]/value"
    assert first["factId"] == {
        "value": "F-001", "xpath": "/delivery/facts/fact[1]/@id",
        "locator": "R1/payload.xml#/delivery/facts/fact[1]/@id",
    }
    assert result["records"][1]["equipment"]["xpath"] == "/delivery/facts/fact[2]/subject"
    assert result["template"]["sha256"] == template_sha256(template())


def test_extract_xml_reordered_records_same_template_and_subset_version():
    same = template()
    first = extract_xml(document(R1_FACTS), same, source="R1/payload.xml")
    second = extract_xml(document(R2_FACTS, revision="R2"), same, source="R2/payload.xml")
    assert [row["equipment"]["value"] for row in second["records"]] == ["EQ-02", "EQ-01", "EQ-03"]
    assert second["records"][1]["power"]["value"] == "160"
    assert second["records"][1]["power"]["xpath"] == "/delivery/facts/fact[2]/value"
    assert second["filteredOut"] == 1
    assert extract_xml(document(R2_FACTS, revision="R2"), same, source="R2/payload.xml") == second
    low = extract_xml(document(R1_FACTS), template("1.0.0"), source="R1/payload.xml")
    assert set(low["records"][0]) == {"equipment", "power"}
    assert low["records"] == [{key: row[key] for key in ("equipment", "power")}
                              for row in first["records"]]
    assert low["filteredOut"] == 1


def test_xml_refuses_wrong_namespace_and_nested_field_value():
    with pytest.raises(TemplateError) as error:
        extract_xml(document(R1_FACTS, namespace=NS + "2"), template())
    assert (error.value.code, error.value.locator) == ("UNSUPPORTED_NAMESPACE", "/")
    nested = deepcopy(R1_FACTS)
    nested[0]["value"] = {"amount": "90"}
    with pytest.raises(TemplateError) as error:
        extract_xml(document(nested), template())
    assert (error.value.code, error.value.locator) == (
        "UNSUPPORTED_FIELD_TYPE", "/delivery/facts/fact[1]/value"
    )


def add_source(root, body):
    path = root / "originals" / "R1" / "payload.xml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "XML-01", "supplier": "supplier-xml",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "XML-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "wire-delivery-xml", "action": "add", "path": "R1/payload.xml",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"),
                               LocalFiles(root / "originals").open)
    return registry, receipt


def test_xml_error_leaves_state_unchanged(tmp_path):
    body = document(R1_FACTS, namespace=NS + "2")
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    templates.register(template(), actor="tester")
    before = (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
              sha256(database.read_bytes()).hexdigest())
    with pytest.raises(TemplateError) as error:
        extract_registered_original(registry, receipt["id"], "wire-delivery-xml", template())
    assert error.value.code == "UNSUPPORTED_NAMESPACE"
    assert before == (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
                      sha256(database.read_bytes()).hexdigest())


def test_xml_template_registry_source_link_and_cli(tmp_path, capsys):
    body = document(R1_FACTS)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    receipt_data = templates.register(template(), actor="tester")
    assert receipt_data["created"] is True
    assert receipt_data["sha256"] == template_sha256(template())
    assert templates.get("equipment-xml", "1.1.0")["template"] == template()
    result = extract_registered_original(registry, receipt["id"], "wire-delivery-xml", template())
    assert result["source"]["originalRevision"] == "R1"
    assert result["source"]["sha256"] == sha256(body).hexdigest()
    assert result["deliveryId"] == receipt["id"]
    assert result["records"][0]["equipment"]["value"] == "EQ-01"

    assert main(["--db", str(database), "extract", "--registry", str(registry.path),
                 "--delivery", str(receipt["id"]), "--source", "wire-delivery-xml",
                 "--template", "equipment-xml", "--version", "1.1.0"]) == 0
    cli_result = json.loads(capsys.readouterr().out)
    assert cli_result["records"] == result["records"]


def test_workspace_extract_template_dispatches_to_xml(tmp_path):
    workspace = Workspace(tmp_path / "workspace.sqlite3", "XML-01", "equipment")
    body = document(R1_FACTS)
    root = tmp_path / "originals"
    path = root / "R1" / "payload.xml"
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "XML-01", "supplier": "supplier-xml",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "XML-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "wire-delivery-xml", "action": "add", "path": "R1/payload.xml",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    receipt = workspace.sources.register(json.dumps(descriptor).encode("utf-8"),
                                          LocalFiles(root).open)
    workspace.templates.register(template(), actor="author")
    result = workspace.extract_template({
        "delivery": receipt["id"], "source": "wire-delivery-xml",
        "template": "equipment-xml", "version": "1.1.0",
    })
    assert result["template"]["id"] == "equipment-xml"
    assert result["records"][0]["equipment"]["xpath"] == "/delivery/facts/fact[1]/subject"
    assert result["source"]["originalRevision"] == "R1"
