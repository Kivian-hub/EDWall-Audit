"""EW-03 missing Audit training inputs: snapshots, orphan positions, candidates, consistency."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "verification" / "fixtures" / "ew03-audit-inputs"
WIRE = ROOT / ".local" / "checks" / "au8-wire"


def load(name):
    return json.loads((OUT / name).read_bytes())



def test_r1_r2_registry_and_model_snapshots_are_distinct_and_synthetic():
    summary = load("summary.json")
    for name in ("registry-r1.json", "registry-r2.json", "model-r1.json", "model-r2.json"):
        assert sha256((OUT / name).read_bytes()).hexdigest() == summary["files"][name]
        assert load(name)["synthetic"] is True
    assert summary["revisionSnapshotsDifferent"] == {"registry": True, "model": True}
    r1, r2 = load("registry-r1.json"), load("registry-r2.json")
    assert r1["revision"] == "R1" and r2["revision"] == "R2"
    assert len(r1["positions"]) == len(r2["positions"]) == 14
    assert r1["claims"] == [] and len(r2["claims"]) == 2
    m1, m2 = load("model-r1.json"), load("model-r2.json")
    assert m1["modelRevision"] == "M-1" and m2["modelRevision"] == "M-2"
    g1_r1 = next(o for o in m1["objects"] if o["elementId"] == "G-01")
    g1_r2 = next(o for o in m2["objects"] if o["elementId"] == "G-01")
    assert g1_r1["value"] == "110" and g1_r2["value"] == "90"
    assert m1["geometry"] == [] and m2["geometry"][0]["elementId"] == "G-05"


def test_orphan_positions_are_added_and_all_references_resolve():
    r2 = load("registry-r2.json")
    ids = {p["id"] for p in r2["positions"]}
    assert {"pos-p103", "pos-p104", "pos-p105"} <= ids
    assert len(ids) == 14
    e11 = json.loads((WIRE / "AU8-E11-01" / "files" / "data" / "payload.json").read_bytes())
    refs = set()
    for row in e11["observations"]:
        if row.get("objectId"): refs.add(row["objectId"])
        if row.get("targetId"): refs.add(row["targetId"])
    for purpose in ("E12", "E16"):
        p = json.loads((WIRE / f"AU8-{purpose}-01" / "files" / "data" / "payload.json").read_bytes())
        for row in p["values"] + p["links"]:
            if row.get("objectId"): refs.add(row["objectId"])
            if row.get("targetId"): refs.add(row["targetId"])
    assert refs - ids == set()
    consistency = load("consistency.json")
    assert consistency["orphansAdded"] == ["pos-p103", "pos-p104", "pos-p105"]
    assert consistency["missingPositionRefsAfter"] == []


def test_two_unconfirmed_p102_candidates_and_g05_without_confirmed_position():
    candidates = load("link-candidates.json")
    assert candidates["candidateRecordsMentioningP102"] == 2
    assert len(candidates["records"]) == 2
    assert [c["candidateId"] for c in candidates["records"]] == ["EW03-CAND-P102-G02", "EW03-CAND-P102-G05"]
    assert all(c["positionId"] == "pos-p102" and c["status"] == "candidate" and c["confirmed"] is False
               for c in candidates["records"])
    assert candidates["unpositionedGeometry"] == ["G-05"]
    m2 = load("model-r2.json")
    g05 = next(g for g in m2["geometry"] if g["elementId"] == "G-05")
    assert g05["confirmedPositionId"] is None
    assert g05["tag"] == "P-102"


def test_consistency_checks_cases_and_candidates_all_pass():
    consistency = load("consistency.json")
    assert consistency["allPassed"] is True and len(consistency["checks"]) == 7
    assert consistency["ledgerCaseSubjects"] == ["EQ-01", "EQ-04", "L-101"]
    assert consistency["ledgerCaseStates"] == {"persisting": 1, "retired": 1, "new": 1}
    assert consistency["ledgerSubjectsInSource"] is True
    assert consistency["candidateRecordsMentioningP102"] == 2
    assert consistency["positionsBefore"] == 11 and consistency["positionsAfter"] == 14
    assert all(check["pass"] for check in consistency["checks"])
