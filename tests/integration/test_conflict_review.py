"""EW03. Independently derive the conflict checks from the two synthetic E11 sources."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
import json

import pytest

from tectum.audit.e31_intake import E31IntakeError, ingest_e31_conflict_review
from tectum.audit._wire.validation import ContractError
from .wire import FIXTURE, closure, digest, e04, raw, wire

CASE = json.loads((FIXTURE / "power.json").read_bytes())
SOURCES = CASE["sources"]
FEEDBACK = CASE["feedback"]
PURPOSE = "training-conflict-return"


def review(payload):
    return ingest_e31_conflict_review({
        "observations": payload["returnedObservations"], "checks": payload["conflictChecks"],
        "reviewedInputs": payload["reviewedInputs"],
    }, synthetic=CASE["synthetic"])


def originals(tag):
    return {f"training-E11-{rev}#observations/{i}": (rev, row)
            for rev, body in SOURCES.items() for i, row in enumerate(body["observations"])
            if row["tag"] == tag}


def packets(payload):
    standard = e04()
    first = wire("E11", "R1", SOURCES["R1"], [standard])
    second = wire("E11", "R2", SOURCES["R2"], [standard, first])
    return standard, first, second, wire(PURPOSE, "R2", payload, [first, second])


def test_wire_closure_matches_receipt_and_enforces_training():
    std, first, second, returned = packets(FEEDBACK)
    assert FEEDBACK["reviewedInputs"] == [first.pin, second.pin]
    chain = closure(returned.inspect(PURPOSE), std.inspect("E04"), first.inspect("E11"), second.inspect("E11"))
    pins = [p.pin for p in (std, first, second, returned)]
    assert [p.manifest_sha256 for p in chain] == [p["manifestSha256"] for p in pins]
    assert CASE["receipt"] == dict(trainingOnly=True, accepted=True, adjudicated=False,
                                   manifestSha256=returned.pin["manifestSha256"],
                                   payloadSha256=digest(raw(returned.payload)), closure=pins)
    with pytest.raises(ContractError, match="ACCESS_DENIED"):
        returned.inspect(PURPOSE, training=False)


def test_candidate_roots_resolve_without_creating_independent_facts():
    result = review(FEEDBACK)
    assert result["trainingOnly"] and result["requiresHumanReview"] and not result["autoResolved"]
    assert (result["derivedCount"], result["independentCount"], result["unresolvedCount"]) == (2, 0, 2)
    first, second = result["observations"]
    assert [first["bindingStatus"], second["bindingStatus"]] == ["unresolved-candidate", "candidate"]
    assert "candidateRecordIds" not in first and "candidatePositionIds" not in first
    assert second["candidateRecordIds"] == ["CAND-P102-G02"]
    assert second["candidatePositionIds"] == ["pos-p102"]
    for row, rev, idx in ((first, "R1", 2), (second, "R2", 9)):
        assert row["originRoot"] == f"training-E11-{rev}#observations/{idx}"
        revision, origin = originals("P-102")[row["originRoot"]]
        assert revision == rev and origin["sceneElement"] == row["sceneElement"] == "G-02"
        assert row["objectId"] is None and row["derivedFromAudit"] and not row["countedIndependent"]


@pytest.mark.parametrize("tag,expected", [("P-101", ["90", "110", "150", "160"]), ("P-102", ["60", "160"])])
def test_conflict_sets_preserve_unresolved_scene_evidence(tag, expected):
    records = originals(tag)
    values = sorted({Decimal(row["value"]) for _, row in records.values() if row["value"] is not None})
    scenes = {rev: sorted({row["sceneElement"] for r, row in records.values() if rev == r}) for rev in SOURCES}
    checks = {c["conflictId"]: c for c in review(FEEDBACK)["checks"]}
    check = checks["POWER_CONFLICTS:" + tag]
    assert check["distinctNumericValues"] == list(map(str, values)) == expected
    assert check["sceneElementsByRevision"] == scenes
    assert check["state"] == "unresolved" and check["adjudicated"] is False


def test_decision_records_authority_and_cannot_select_value():
    decision = CASE["decision"]
    assert decision["actorId"] == "synthetic-reviewer" and decision["role"] == "Audit conflict reviewer"
    assert decision["result"] == "leave-unresolved" and "unresolved" in decision["basis"]
    assert decision["trainingOnly"] is True and decision["productAcceptance"] is False
    assert datetime.fromisoformat(decision["decidedAt"]).tzinfo
    assert [c["conflictId"] for c in decision["conflicts"]] == ["POWER_CONFLICTS:P-101", "POWER_CONFLICTS:P-102"]
    for conflict in decision["conflicts"]:
        assert all(conflict[k] == v for k, v in decision.items() if k != "conflicts")
        assert conflict["chosenValue"] is None and conflict["state"] == "unresolved"
        assert conflict["adjudicated"] is False


def test_decision_and_received_bytes_are_bound_to_original_observations():
    decision = CASE["decision"]
    assert decision["receiptSha256"] == digest(raw(CASE["receipt"]))
    for item, check, missing in zip(decision["conflicts"], review(FEEDBACK)["checks"], [(1, 5), (0, 1)], strict=True):
        assert all(item[k] == v for k, v in check.items())
        records = originals(item["conflictId"].split(":")[1])
        assert item["sourceRefs"] == list(records) and len(records) >= 6
        assert (item["missingValueRows"], item["unitMissingRows"]) == missing == tuple(
            sum(row[k] is None for _, row in records.values()) for k in ("value", "unit"))


@pytest.mark.parametrize("field,flag,code", [
    ("returnedObservations", "countedIndependent", "CANNOT_BE_INDEPENDENT"),
    ("conflictChecks", "adjudicated", "ADJUDICATED_MUST_BE_FALSE"),
])
def test_even_a_repackaged_false_claim_fails_both_receivers(field, flag, code):
    altered = deepcopy(FEEDBACK)
    altered[field][0][flag] = True
    with pytest.raises(E31IntakeError, match=code):
        review(altered)
    with pytest.raises(ContractError, match=field):
        packets(altered)[-1].inspect(PURPOSE)
