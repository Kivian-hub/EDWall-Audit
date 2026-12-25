"""AU-8 local E11/E12/E16 projection tests: different views and disputed-field exclusion."""

from __future__ import annotations

from copy import deepcopy

import pytest

from tectum.audit import ProjectionError, build_local_projection, projection_digest


def ev():
    return {"inputId": "PS-01-R1", "inputRevision": "R1", "fileSha256": "a" * 64,
            "locator": "R1/equipment.csv#B2"}


def value(obj, prop, raw, status, decision=None, value=None, unit="kW"):
    return {"objectId": obj, "classId": "CFIHOS-30000521", "propertyId": prop,
            "raw": raw, "value": raw if value is None else value, "unit": unit, "status": status,
            "decisionId": decision, "evidence": ev()}


def link(obj, rid, target, status, decision=None):
    return {"objectId": obj, "classId": "CFIHOS-30000521", "relationId": rid, "targetId": target,
            "status": status, "decisionId": decision, "evidence": ev()}


def candidates():
    return [value("pos-p101", "power", "160", "agreed", "DEC-1"),
            value("pos-p102", "power", "55", "checked"),
            value("pos-p301", "power", "40", "observed"),
            value("pos-p401", "power", "150", "disputed"),
            value("pos-p501", "power", "100", "rejected"),
            link("pos-p101", "drives", "pos-p102", "agreed", "DEC-2"),
            link("pos-p201", "drives", "pos-p301", "candidate")]


def test_e11_retains_alternatives_while_e12_and_e16_are_different_views():
    c = candidates()
    e11 = build_local_projection(c, purpose="E11")
    e12 = build_local_projection(c, purpose="E12")
    e16 = build_local_projection(c, purpose="E16")
    assert e11["recipient"] == "3D" and e12["recipient"] == "3D" and e16["recipient"] == "Handover"
    assert len(e11["values"]) == 5 and len(e11["links"]) == 2
    assert [v["status"] for v in e12["values"]] == ["agreed", "checked"]
    assert [v["status"] for v in e16["values"]] == ["agreed"]
    assert e16["links"][0]["relationId"] == "drives"
    assert "pos-p401" not in {v["objectId"] for v in e16["values"]}
    assert e12["purpose"] != e16["purpose"]
    assert projection_digest(e12) != projection_digest(e16)
    assert all(v["status"] == "agreed" for v in e16["values"] + e16["links"])


def test_e11_allows_two_alternatives_same_field_but_resolved_views_require_unique():
    a = value("pos-x", "power", "10", "observed")
    b = value("pos-x", "power", "11", "observed")
    assert len(build_local_projection([a, b], purpose="E11")["values"]) == 2
    assert build_local_projection([a, b], purpose="E12")["values"] == []
    with pytest.raises(ProjectionError, match="DUPLICATE_PROJECTION_KEY"):
        build_local_projection([value("pos-x", "power", "10", "checked"),
                                value("pos-x", "power", "11", "checked")], purpose="E12")
    with pytest.raises(ProjectionError, match="DUPLICATE_PROJECTION_KEY"):
        build_local_projection([value("pos-x", "power", "10", "agreed", "D1"),
                                value("pos-x", "power", "11", "agreed", "D2")], purpose="E16")


def test_disputed_field_cannot_be_in_agreed_selection():
    agreed = value("pos-x", "power", "160", "agreed", "DEC-1")
    disputed = value("pos-x", "power", "150", "disputed")
    with pytest.raises(ProjectionError, match="DISPUTED_FIELD_AGREED"):
        build_local_projection([agreed, disputed], purpose="E16")
    e16 = build_local_projection([agreed], purpose="E16")
    assert len(e16["values"]) == 1
    excludes = build_local_projection([disputed], purpose="E16")["excluded"]
    assert excludes[0]["status"] == "disputed"


def test_projection_requires_decision_for_agreed_and_evidence_locator():
    bad = deepcopy(value("pos-x", "power", "160", "agreed"))
    bad["decisionId"] = None
    with pytest.raises(ProjectionError, match="AGREED_NEEDS_DECISION"):
        build_local_projection([bad], purpose="E16")
    bad = deepcopy(value("pos-x", "power", "160", "checked"))
    bad["evidence"]["locator"] = ""
    with pytest.raises(ProjectionError, match="EVIDENCE_LOCATOR"):
        build_local_projection([bad], purpose="E12")


def test_quality_view_from_issue_ledger_snapshot():
    from tectum.audit import IssueLedger, build_quality_projection, issue_key
    ledger = IssueLedger()
    obs = {"supplierId": "s", "scopeId": "equipment", "ruleFamily": "pump-power",
           "subjectKind": "pump", "subjectId": "EQ-01", "propertyId": "power",
           "occurrenceId": 0, "outcome": "fail", "reasons": ["x"],
           "refs": {"documents": [], "scenes": []}}
    ledger.observe("R1", [obs])
    view = build_quality_projection(ledger.snapshot())
    assert view["purpose"] == "E13" and view["recipient"] == "3D"
    assert view["counts"] == {"total": 1, "blocking": 1}
    assert view["cases"][0]["caseId"] == next(iter(ledger.snapshot()["cases"].values()))["caseId"]
    assert view["cases"][0]["state"] == "new" and view["cases"][0]["blocking"] is True
