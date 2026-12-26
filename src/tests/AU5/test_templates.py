"""AU-5 product slice: versioned JSON templates, pointer provenance, registry."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from tectum.audit import (
    TemplateError,
    TemplateRegistry,
    extract_json,
    resolve_pointer,
    template_sha256,
    validate_template,
)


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


def test_template_schema_and_canonical_digest():
    value = template()
    validate_template(value)
    reordered = dict(reversed(list(value.items())))
    reordered["fields"] = dict(reversed(list(value["fields"].items())))
    assert template_sha256(reordered) == template_sha256(value)
    assert template_sha256(value) != template_sha256(template("1.1.0"))
    bad = template()
    bad["version"] = "1.0"
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE"
    bad = template()
    bad["fields"]["power"]["nullable"] = "yes"
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_FIELD"


def test_extract_json_gives_pointer_and_locator_and_filters_records():
    before = deepcopy(document())
    result = extract_json(document(), template(), source="R1/payload.json")
    assert result["template"] == {
        "id": "equipment-power", "version": "1.0.0", "sha256": template_sha256(template())
    }
    assert result["source"] == "R1/payload.json"
    assert [record["equipment"]["value"] for record in result["records"]] == [
        "EQ-01", "EQ-02", "EQ-03"
    ]
    assert result["records"][0]["power"]["value"] is None
    assert result["records"][1]["power"] == {
        "value": "110", "pointer": "/facts/1/value",
        "locator": "R1/payload.json#/facts/1/value",
    }
    assert result["records"][2]["equipment"]["pointer"] == "/facts/3/subject"
    assert document() == before  # extraction does not mutate the parsed document


def test_extract_json_rejections_name_the_pointer():
    wrong_kind = document()
    wrong_kind["kind"] = "something-else"
    with pytest.raises(TemplateError) as error:
        extract_json(wrong_kind, template())
    assert error.value.code == "UNSUPPORTED_DOCUMENT_KIND"

    wrong_structure = document()
    wrong_structure["facts"] = {"not": "an array"}
    with pytest.raises(TemplateError) as error:
        extract_json(wrong_structure, template())
    assert (error.value.code, error.value.locator) == ("UNSUPPORTED_STRUCTURE", "/facts")

    wrong_type = document()
    wrong_type["facts"][1]["value"] = {"number": 110}
    with pytest.raises(TemplateError) as error:
        extract_json(wrong_type, template())
    assert (error.value.code, error.value.locator) == (
        "UNSUPPORTED_FIELD_TYPE", "/facts/1/value"
    )

    no_match = template()
    no_match["where"]["/field"] = "steam"
    with pytest.raises(TemplateError) as error:
        extract_json(document(), no_match)
    assert error.value.code == "NO_MATCH"

    not_nullable = template()
    not_nullable["fields"]["power"]["nullable"] = False
    with pytest.raises(TemplateError) as error:
        extract_json(document(), not_nullable)
    assert (error.value.code, error.value.locator) == (
        "UNSUPPORTED_FIELD_TYPE", "/facts/0/value"
    )


def test_json_pointer_tokens_are_exact_and_unescaped():
    value = {"x/y": {"~field": [0, "exact"]}}
    assert resolve_pointer(value, "/x~1y/~0field/1") == "exact"
    with pytest.raises(TemplateError) as error:
        resolve_pointer(value, "/x~2y")
    assert error.value.code == "INVALID_POINTER"
    with pytest.raises(TemplateError) as error:
        resolve_pointer({"facts": ["a", "b"]}, "/facts/01")
    assert error.value.code == "UNSUPPORTED_STRUCTURE"


def test_registry_versions_are_immutable_and_persistent(tmp_path):
    path = tmp_path / "audit.sqlite3"
    registry = TemplateRegistry(path)
    first = registry.register(template(), actor="tester")
    assert first == {
        "id": "equipment-power", "version": "1.0.0",
        "sha256": template_sha256(template()), "created": True,
    }
    repeated = registry.register(template(), actor="someone-else")
    assert repeated["created"] is False
    changed = template()
    changed["fields"]["unit"]["nullable"] = False
    with pytest.raises(TemplateError) as error:
        registry.register(changed, actor="tester")
    assert error.value.code == "TEMPLATE_VERSION_CONFLICT"
    assert registry.get("equipment-power", "1.0.0")["template"] == template()
    assert registry.get("equipment-power", "1.0.0")["actor"] == "tester"

    assert registry.register(template("1.1.0"), actor="tester")["created"] is True
    assert [item["version"] for item in registry.versions("equipment-power")] == [
        "1.0.0", "1.1.0"
    ]
    reopened = TemplateRegistry(path)
    assert reopened.get("equipment-power", "1.1.0")["template"]["version"] == "1.1.0"
    with pytest.raises(TemplateError) as error:
        reopened.get("equipment-power", "9.9.9")
    assert error.value.code == "TEMPLATE_NOT_FOUND"


def test_probe_template_schema_is_accepted_by_product_validator():
    root = Path(__file__).resolve().parents[3]
    for version in ("1.0.0", "1.1.0"):
        data = json.loads((root / "tests/fixtures/audit-v1/au5-json" /
                           f"equipment-power-{version}.json").read_text(encoding="utf-8"))
        validate_template(data)
        assert template_sha256(data)
