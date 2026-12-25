"""Tests for AU-8 -> Contracts payloads-0.1.3.json bridge."""

from __future__ import annotations

import pytest

from tectum.audit import (
    IssueLedger,
    ProjectionError,
    build_local_projection,
    build_quality_projection,
    to_contracts_payload,
)


def _ev(rev: str = "R1", locator: str = "R1/equipment.csv#B2") -> dict:
    return {
        "inputId": f"PS-01-{rev}",
        "inputRevision": rev,
        "fileSha256": "a" * 64,
        "locator": locator,
    }


def _value(obj: str, prop: str, raw: str, status: str, decision: str | None = None, rev: str = "R1") -> dict:
    return {
        "objectId": obj,
        "classId": "CFIHOS-30000521",
        "propertyId": prop,
        "raw": raw,
        "value": raw,
        "unit": "kW",
        "status": status,
        "decisionId": decision,
        "evidence": _ev(rev),
    }


def _link(obj: str, rid: str, target: str, status: str, decision: str | None = None, rev: str = "R1") -> dict:
    return {
        "objectId": obj,
        "classId": "CFIHOS-30000521",
        "relationId": rid,
        "targetId": target,
        "status": status,
        "decisionId": decision,
        "evidence": _ev(rev),
    }


def test_e11_to_contracts_payload():
    proj = build_local_projection(
        [
            _value("pos-1", "power", "160", "agreed", "DEC-1", rev="R1"),
            _value("pos-2", "power", "40", "observed", rev="R2"),
            _link("pos-1", "drives", "pos-2", "candidate", rev="R1"),
        ],
        purpose="E11",
    )
    payload = to_contracts_payload(proj)
    assert set(payload) == {"sourceRevisions", "observations"}
    assert payload["sourceRevisions"] == ["R1", "R2"]
    assert len(payload["observations"]) == 3

    override = to_contracts_payload(proj, source_revisions=["REV-EXPLICIT"])
    assert override["sourceRevisions"] == ["REV-EXPLICIT"]


def test_e12_and_e16_to_contracts_payload():
    candidates = [
        _value("pos-1", "power", "160", "agreed", "DEC-1"),
        _value("pos-2", "power", "55", "checked"),
        _link("pos-1", "drives", "pos-2", "agreed", "DEC-2"),
    ]
    e12 = to_contracts_payload(build_local_projection(candidates, purpose="E12"))
    assert set(e12) == {"values", "links"}
    assert len(e12["values"]) == 2
    assert len(e12["links"]) == 1

    e16 = to_contracts_payload(build_local_projection(candidates, purpose="E16"))
    assert set(e16) == {"values", "links"}
    assert [v["status"] for v in e16["values"]] == ["agreed"]
    assert [l["status"] for l in e16["links"]] == ["agreed"]


def test_e13_to_contracts_payload():
    ledger = IssueLedger()
    ledger.observe(
        "R1",
        [{
            "supplierId": "s",
            "scopeId": "equipment",
            "ruleFamily": "pump-power",
            "subjectKind": "pump",
            "subjectId": "EQ-01",
            "propertyId": "power",
            "occurrenceId": 0,
            "outcome": "fail",
            "reasons": ["x"],
            "refs": {"documents": [], "scenes": []},
        }],
    )
    proj = build_quality_projection(ledger.snapshot())
    payload = to_contracts_payload(proj, rule_revision="RULES-2026-01")
    assert set(payload) == {"ruleRevision", "coverage", "findings"}
    assert payload["ruleRevision"] == "RULES-2026-01"
    assert payload["coverage"] == {"total": 1, "blocking": 1}
    assert len(payload["findings"]) == 1


def test_to_contracts_payload_guards():
    with pytest.raises(ProjectionError, match="UNSUPPORTED_PURPOSE"):
        to_contracts_payload({"purpose": "E99"})
    with pytest.raises(ProjectionError, match="SOURCE_REVISIONS_REQUIRED"):
        to_contracts_payload({"purpose": "E11", "values": [], "links": []})
    with pytest.raises(ProjectionError, match="E16_ONLY_AGREED"):
        to_contracts_payload({"purpose": "E16", "values": [{"status": "checked"}], "links": []})
