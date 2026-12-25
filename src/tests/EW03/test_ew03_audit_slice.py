"""EW-03 Audit-side first slice: revision pins, powers, link state and provenance."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-audit-slice"


def load(name):
    return json.loads((OUT / name).read_bytes())


def test_revision_documents_and_single_model_snapshot_are_pinned():
    pins = load("revision-pins.json")
    docs = {d["documentId"]: d for d in pins["sourceRevisionDocuments"]}
    assert docs["PS-01-R1"]["revision"] == "R1"
    assert docs["PS-01-R1"]["fileSha256"] == "803d105ba16f1337890b2a85fc544591bb4bf3bc9880a3488e8e3e9823452255"
    assert docs["PS-01-R2"]["fileSha256"] == "5f9972ad1cdf8fb2214b062463735ca58b9d2dd743dbfcb92079e4cbd9ad76d3"
    assert docs["PS-01-R1"]["ledgerObservations"] == 2 and docs["PS-01-R2"]["ledgerObservations"] == 5
    model = pins["modelSnapshot"]
    assert model["modelRevision"] == "M-1" and model["objectCount"] == 2
    assert model["manifestSha256"] == "9d3a2ec04cad1b35b25e2ecff6c620f7ba8e3746466602768e6afbccfb937563"
    assert pins["revisionToDocument"] == {"R1": "PS-01-R1", "R2": "PS-01-R2"}
    assert pins["revisionToModelSnapshot"] == {"R1": "M-1", "R2": "M-1"}
    assert len(pins["registryDocuments"]) == 2


def test_power_comparison_keeps_separate_sources_and_records_conflict():
    power = load("power-by-source.json")
    by_tag = {c["tag"]: c for c in power["comparisons"]}
    assert by_tag["P-101"]["distinctNumericValues"] == ["90", "110", "150", "160"]
    assert by_tag["P-102"]["distinctNumericValues"] == ["60", "160"]
    assert all(c["conflict"] is True and c["adjudicated"] is False for c in by_tag.values())
    p101_sources = [r["source"] for r in by_tag["P-101"]["rows"]]
    assert "E10-model-facts" in p101_sources and "registry-claim:supplier-a" in p101_sources
    assert "registry-claim:supplier-b" in p101_sources
    assert by_tag["P-101"]["missingValueRows"] == 1
    p102_sources = [r["source"] for r in by_tag["P-102"]["rows"]]
    assert "E12-validated" in p102_sources and "E16-validated" in p102_sources
    assert by_tag["P-102"]["unitMissingRows"] == 1


def test_one_link_confirmed_and_two_candidates_remain_unresolved():
    links = load("links-candidates.json")
    assert links["confirmedCount"] == len(links["confirmed"]) == 1
    decision = links["confirmed"][0]
    assert decision["objectId"] == "pos-p101" and decision["elementId"] == "G-01"
    assert decision["status"] == "confirmed-training"
    assert [x["label"] for x in links["unresolvedCandidates"]] == ["P-102", "G-05"]
    assert links["unresolvedCandidateCount"] == 2
    p102, g05 = links["unresolvedCandidates"]
    assert p102["candidateElementIds"] == ["G-02"] and p102["confirmed"] is False
    assert g05["positionId"] is None and g05["presentInAvailableData"] is False
    assert g05["occurrences"] == 0 and g05["confirmed"] is False
    assert links["relatedConfirmedRelation"]["status"] == "confirmed"
    assert links["relatedE16AgreedLink"][0]["status"] == "agreed"


def test_audit_to_3d_to_audit_echo_is_not_counted_as_second_independent_evidence():
    guard = load("evidence-independence.json")
    assert guard["actualRoundtripPerformed"] is False
    roots = guard["resolvedAuditRoots"]
    assert len(roots) == 2
    by_obs = {r["originRoot"]: r for r in roots}
    assert "AU8-E11-01#observations/2" in by_obs
    assert "AU8-E11-01#observations/6" in by_obs
    assert by_obs["AU8-E11-01#observations/2"]["value"] == "160"
    assert by_obs["AU8-E11-01#observations/2"]["decisionId"] == "DEC-101"
    assert by_obs["AU8-E11-01#observations/6"]["decisionId"] == "DEC-102"
    assert all(r["e16EvidenceInput"] == "AU8-E11-01" for r in roots)
    assert guard["independentIncrementFromReturnedEcho"] == 0
    assert guard["doNotCountAsSecondIndependent"][0]["countedIndependent"] is False


def test_summary_hashes_match_evidence_files():
    summary = load("summary.json")
    for name, expected in summary["files"].items():
        assert sha256((OUT / name).read_bytes()).hexdigest() == expected
    assert summary["confirmedLinks"] == 1
    assert summary["unresolvedCandidates"] == ["P-102", "G-05"]
    assert summary["actualRoundtrip"] is False
