"""AU-7 H02 issue lifecycle tests on PS-01 STD-1 and independent statuses."""

from __future__ import annotations

from copy import deepcopy
import csv
import os
import json
from pathlib import Path

import pytest

from tectum.audit import IssueLedger, IssueLedgerError, StatusBoard, issue_id, issue_key
from tectum.audit.standard_rules import evaluate_standard


ROOT = Path(__file__).resolve().parents[3]
if os.environ.get("AUDIT_VERIFY_ARCHIVES") == "1":
    INPUTS = ROOT / ".local" / "checks" / "au6-standard-l03" / "inputs"
    STD1 = ROOT / "legacy" / "impact-1.2" / "Tectum-Impact-1.2" / "sample" / "inputs" / "standard.json"
else:
    INPUTS = ROOT / "tests/fixtures/audit-v2/inputs"
    STD1 = INPUTS.parent / "standard.json"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def observations(revision: str) -> list[dict]:
    rows = read_csv(INPUTS / revision / "equipment.csv")
    loads = read_csv(INPUTS / revision / "loads.csv")
    result = evaluate_standard(json.loads(STD1.read_text(encoding="utf-8")), rows, loads)
    out = []
    for subject, value in result["outcomes"].items():
        if value["outcome"] == "not_applicable":
            continue
        is_load = subject.startswith("L-")
        outcome = "fail" if value["outcome"] == "fail" else "pass"
        out.append({
            "supplierId": "supplier-ps01", "scopeId": "equipment-loads",
            "ruleFamily": "load-power" if is_load else "pump-power",
            "subjectKind": "load" if is_load else "pump", "subjectId": subject,
            "propertyId": "power", "occurrenceId": 0, "outcome": outcome,
            "reasons": [c.get("code") for c in value["checks"] if c["outcome"] == "fail"],
            "refs": {"documents": [{"documentId": "PS-01-" + revision, "revision": revision,
                                     "locator": revision + "/equipment.csv"}],
                     "scenes": [{"sceneId": "scene-01", "objectId": subject, "viewId": "view-01"}]},
            "raisedBy": "engineer-1",
        })
    if revision == "R2":
        base = deepcopy(next(x for x in out if x["subjectId"] == "EQ-03"))
        base.update(subjectId="EQ-04", outcome="absent", reasons=[])
        out.append(base)
    return out


def by_subject(obs):
    return {item["subjectId"]: item for item in obs}


def cid(obs):
    return issue_id(issue_key(obs))


def test_h02_cycle_detects_corrects_absence_new_and_reopens():
    ledger = IssueLedger()
    r1 = observations("R1")
    ledger.observe("R1", r1)
    assert {c["state"] for c in ledger.cases.values()} == {"new"}
    assert len(ledger.cases) == 2
    assert sorted(c["key"]["subjectId"] for c in ledger.cases.values()) == ["EQ-01", "EQ-04"]
    assert len(ledger.cases[cid(by_subject(r1)["EQ-01"])]["observations"][0]["refs"]["documents"]) == 1

    r2 = observations("R2")
    ledger.observe("R2", r2)
    eq01 = ledger.cases[cid(by_subject(r2)["EQ-01"])]
    eq04 = ledger.cases[cid(by_subject(r2)["EQ-04"])]
    l101 = ledger.cases[cid(by_subject(r2)["L-101"])]
    assert eq01["state"] == "corrected" and eq01["episode"] == 1
    assert eq04["state"] == "absent_pending_review" and eq04["episode"] == 1
    assert l101["state"] == "new"
    assert len(ledger.cases) == 3
    assert sum(c["state"] in {"new", "absent_pending_review"} for c in ledger.cases.values()) == 2

    before = ledger.snapshot()
    assert ledger.observe("R2", r2) == []
    assert ledger.snapshot() == before

    # Returning EQ-04 after absence is still the same defect: persisting, same episode.
    eq04_fail = deepcopy(by_subject(r2)["EQ-04"])
    eq04_fail.update(outcome="fail", reasons=["REQUIRED_VALUE_MISSING"])
    ledger.observe("R4-return", [eq04_fail])
    assert ledger.cases[cid(by_subject(r2)["EQ-04"])]["state"] == "persisting"
    assert ledger.cases[cid(by_subject(r2)["EQ-04"])]["episode"] == 1

    # A violation after corrected reopens the same key in a new episode, then persists.
    eq01_fail = deepcopy(by_subject(r2)["EQ-01"])
    eq01_fail.update(outcome="fail", reasons=["REQUIRED_VALUE_MISSING"])
    ledger.observe("R5-reopen", [eq01_fail])
    assert ledger.cases[cid(by_subject(r2)["EQ-01"])]["state"] == "reopened"
    assert ledger.cases[cid(by_subject(r2)["EQ-01"])]["episode"] == 2
    ledger.observe("R6-persist", [eq01_fail])
    assert ledger.cases[cid(by_subject(r2)["EQ-01"])]["state"] == "persisting"
    assert ledger.cases[cid(by_subject(r2)["EQ-01"])]["episode"] == 2


def test_no_case_for_pass_unknown_keeps_state_with_review_flag():
    ledger = IssueLedger()
    r1 = observations("R1")
    ledger.observe("R1", r1)
    # EQ-03 passes in R1 and has no case.
    assert cid(by_subject(r1)["EQ-03"]) not in ledger.cases
    eq01 = ledger.cases[cid(by_subject(r1)["EQ-01"])]
    unknown = deepcopy(by_subject(r1)["EQ-01"])
    unknown.update(outcome="unknown", reasons=["SOURCE_UNAVAILABLE"])
    ledger.observe("R1b", [unknown])
    assert eq01["state"] == "new" and eq01["reviewRequired"] is True
    assert eq01["observations"][-1]["outcome"] == "unknown"


def test_roles_supplier_handover_reviewer_and_separation_of_duties():
    ledger = IssueLedger()
    r1 = observations("R1")
    ledger.observe("R1", r1)
    a = by_subject(r1)["EQ-01"]
    case_id = cid(a)
    state = ledger.cases[case_id]["state"]
    with pytest.raises(IssueLedgerError, match="ROLE_FORBIDDEN"):
        ledger.supplier_response(case_id, actor="reviewer-1", role="reviewer", text="no")
    reply = ledger.supplier_response(case_id, actor="supplier-1", role="supplier", text="power fixed",
                                      evidence={"documentId": "response-01"})
    assert reply["role"] == "supplier" and ledger.cases[case_id]["state"] == state
    with pytest.raises(IssueLedgerError, match="ROLE_FORBIDDEN"):
        ledger.handover_note(case_id, actor="supplier-1", role="supplier", text="note")
    note = ledger.handover_note(case_id, actor="handover-1", role="handover", text="needs review")
    assert note["role"] == "handover" and ledger.cases[case_id]["state"] == state
    with pytest.raises(IssueLedgerError, match="ROLE_FORBIDDEN"):
        ledger.retire(case_id, actor="supplier-1", role="supplier", basis="x")
    with pytest.raises(IssueLedgerError, match="RETIRE_REQUIRES_ABSENT"):
        ledger.retire(case_id, actor="reviewer-1", role="reviewer", basis="x")

    r2 = observations("R2")
    ledger.observe("R2", r2)
    absent_id = cid(by_subject(r2)["EQ-04"])
    same_actor = deepcopy(observations("R1"))
    # createdBy is kept in the case; a reviewer may not be the same id as its creator.
    assert ledger.cases[absent_id]["createdBy"] == "engineer-1"
    retired = ledger.retire(absent_id, actor="reviewer-1", role="reviewer", basis="MOC-17")
    assert retired["state"] == "retired" and retired["retirement"]["basis"] == "MOC-17"


def test_status_of_field_and_link_are_independent_records():
    board = StatusBoard()
    field = {"stage": "matched", "verification": "fail", "decision": "pending"}
    link = {"stage": "matched", "verification": "confirmed", "decision": "confirmed"}
    board.set_field("equipment:EQ-01:power", **field)
    board.set_link("rel-drives-101-102", **link)
    first = board.snapshot()
    assert set(first["fields"]) == {"equipment:EQ-01:power"}
    assert set(first["links"]) == {"rel-drives-101-102"}
    board.set_field("equipment:EQ-01:power", stage="matched", verification="pass", decision="pending")
    assert board.links["rel-drives-101-102"] == first["links"]["rel-drives-101-102"]
    board.set_link("rel-drives-101-102", stage="matched", verification="confirmed", decision="revoked")
    assert board.fields["equipment:EQ-01:power"]["verification"] == "pass"
    assert board.fields["equipment:EQ-01:power"] != first["fields"]["equipment:EQ-01:power"]


def test_persisting_after_new_and_same_creator_cannot_retire():
    ledger = IssueLedger()
    a = observations("R1")[0]
    a = deepcopy(a)
    ledger.observe("A1", [a])
    case_id = cid(a)
    assert ledger.cases[case_id]["state"] == "new"
    ledger.observe("A2", [deepcopy(a)])
    assert ledger.cases[case_id]["state"] == "persisting"
    absent = deepcopy(a)
    absent.update(outcome="absent", reasons=[])
    ledger.observe("A3", [absent])
    assert ledger.cases[case_id]["state"] == "absent_pending_review"
    with pytest.raises(IssueLedgerError, match="SEPARATION_OF_DUTIES"):
        ledger.retire(case_id, actor="engineer-1", role="reviewer", basis="MOC-18")
    assert ledger.cases[case_id]["state"] == "absent_pending_review"
