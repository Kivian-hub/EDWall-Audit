"""EW-03 Audit authorized training decision on POWER_CONFLICTS."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew03-power-conflicts-decision"


def load():
    return json.loads((OUT / "decision.json").read_bytes())


def test_decision_has_actor_role_basis_and_keeps_conflicts_unresolved():
    d = load()
    assert d["decisionId"] == "EW03-POWER-CONFLICTS-DEC-001"
    assert d["actorId"] == "deepseek-harness" and d["role"] == "Audit conflict reviewer"
    assert "Audit" in d["roleAuthority"]
    assert d["result"] == "leave-unresolved" and d["adjudicated"] is False
    assert "unresolved" in d["basis"]
    assert [c["conflictId"] for c in d["conflicts"]] == ["POWER_CONFLICTS:P-101", "POWER_CONFLICTS:P-102"]
    for c in d["conflicts"]:
        assert c["decisionId"] == d["decisionId"] and c["actorId"] == d["actorId"] and c["role"] == d["role"]
        assert c["state"] == "unresolved" and c["adjudicated"] is False and c["chosenValue"] is None
        assert c["basis"] and c["decidedAt"] == d["decidedAt"]
        assert len(c["sourceRefs"]) >= 6


def test_decision_values_match_conflict_sets_and_acceptance_receipt_link():
    d = load()
    p101, p102 = d["conflicts"]
    assert p101["distinctNumericValues"] == ["90", "110", "150", "160"]
    assert p102["distinctNumericValues"] == ["60", "160"]
    assert (p101["missingValueRows"], p101["unitMissingRows"]) == (1, 5)
    assert (p102["missingValueRows"], p102["unitMissingRows"]) == (0, 1)
    ra = d["conflictReviewAcceptance"]
    assert ra["receiptId"] == "AUDIT-EW03-CONFLICT-RETURN-ACCEPT-01"
    assert ra["manifestSha256"] == "7c8f85651015c9f6c780781a61831396206400cd9b456c87b093fd49c87c1e2e"
    assert ra["conflictChecksMatched"] is True
    assert d["boundary"]["trainingOnly"] is True and d["boundary"]["productAcceptance"] is False
