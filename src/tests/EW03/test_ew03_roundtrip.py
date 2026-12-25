"""EW-03 Audit→3D→Audit training roundtrip evidence from actual 3D receiver/scene output."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-roundtrip"


def load(name):
    return json.loads((OUT / name).read_bytes())


def test_actual_3d_receiver_replayed_e12_and_refused_e16():
    step = load("3d-step.json")
    assert step["ledgerFile"]["originalUnmodified"] is True
    receipt = step["e12To3d"]["receipt"]
    assert receipt["outcome"] == "replayed"
    assert receipt["receiptId"] == "3d-wire-a00e32298228682256feb9bf"
    assert receipt["result"] == "accepted" and receipt["acceptance"] == "training-structural"
    assert step["e16To3d"]["outcome"] == "rejected_by_3d_receiver"
    assert step["e16To3d"]["code"] == "UNSUPPORTED_SCHEMA"
    assert step["purposeSupport"]["e16Supported"] is False
    assert "E16" not in step["purposeSupport"]["supported"]


def test_3d_returned_observations_for_both_revisions_keep_origin_root_and_unresolved_binding():
    ret = load("roundtrip-return.json")
    assert ret["isContractE11"] is False
    assert len(ret["observations"]) == 2
    obs = ret["observations"]
    assert [o["revision"] for o in obs] == ["R1", "R2"]
    for o in obs:
        assert o["elementId"] == "G-02" and o["tag"] == "P-102" and o["value"] == "160"
        assert o["objectId"] is None and o["auditObjectIdForComparisonOnly"] == "pos-p102"
        assert o["originRoot"] == "AU8-E11-01#observations/2"
        assert o["derivedFromAudit"] is True and o["countedIndependent"] is False
        assert o["originSourceEvidence"]["evidenceFileSha256"] == "95520141fc0107038dafddf34615d8900b6188497edc50ac8716a774012bfc50"
    assert obs[0]["bindingStatus"] == "unresolved-candidate"
    assert obs[1]["bindingStatus"] == "candidate"
    assert obs[1]["candidateRecordIds"] == ["EW03-CAND-P102-G02"]
    assert len(ret["notReturned"]) == 2


def test_returned_echo_does_not_increment_independent_root_count():
    ind = load("roundtrip-independence.json")
    assert ind["beforeReturn"]["independentRootCount"] == 1
    assert ind["afterReturn"]["independentRootCount"] == 1
    assert ind["beforeReturn"]["independentRoots"] == ind["afterReturn"]["independentRoots"] == ["AU8-E11-01#observations/2"]
    assert ind["independentIncrement"] == 0
    assert ind["becameIndependentEvidence"] is False
    assert all(r["countedIndependent"] is False for r in ind["returnedRecords"])
    assert ind["returnedRecords"][0]["originRoot"] == ind["returnedRecords"][1]["originRoot"]


def test_roundtrip_summary_marks_contract_e11_roundtrip_false():
    summary = load("summary.json")
    assert summary["trainingRoundtripPerformed"] is True
    assert summary["contractE11RoundtripPerformed"] is False
    assert summary["e12Receipt"]["outcome"] == "replayed"
    assert summary["e16"]["code"] == "UNSUPPORTED_SCHEMA"
    assert summary["independentRootCountBefore"] == summary["independentRootCountAfter"] == 1
    assert summary["independentIncrement"] == 0
    assert summary["returnedObservations"] == 2
