"""EW-04 Audit independent variant PS-IND-05 — evidence checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / ".local" / "checks" / "ew04-independent-variant"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_independent_variant_oracle_pass_and_input_pins():
    s = load(BASE / "oracle-summary.json")
    assert s["checkCount"] == len(s["checks"]) == 189 and all(c["ok"] for c in s["checks"])
    assert s["verdict"].startswith("PASS: independent Audit recalculation")
    assert s["projectId"] == "PS-IND-05" and s["orderInvariance"] == {"workPermutations": 120, "reversedAssignmentsSameTotals": True}
    assert s["cu"]["I1"]["totals"] == {"id": "CU", "source": "495", "joined": "495", "assigned": "495", "ambiguous": "0", "unassigned": "0"}
    assert s["cu"]["I2"]["totals"] == s["cu"]["I3"]["totals"] == {"id": "CU", "source": "495", "joined": "495", "assigned": "375", "ambiguous": "60", "unassigned": "60"}
    assert s["issue"]["I1"]["states"] == {"ind-p203": "new", "ind-p204": "new"}
    assert s["issue"]["I2"]["states"] == {"ind-p203": "corrected", "ind-p204": "absent_pending_review", "ind-l201": "new"}
    assert s["issue"]["I3"]["states"] == {"ind-p203": "corrected", "ind-p204": "absent_pending_review", "ind-l201": "corrected"}
    manifest = load(BASE / "variant-inputs-manifest.json")
    for rel, meta in manifest["files"].items():
        raw = (BASE / "inputs" / rel).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"] and len(raw) == meta["bytes"]
    assert s["inputsManifestSha256"] == hashlib.sha256((BASE / "variant-inputs-manifest.json").read_bytes()).hexdigest()


def test_independent_variant_fault_detection_and_scope_opinion():
    s = load(BASE / "oracle-summary.json")
    assert s["faultDetection"]["recipientSubstitution"]["detected"] is True
    assert s["faultDetection"]["recipientSubstitution"]["totalsUnchanged"] is True
    assert s["faultDetection"]["disappearanceAsCorrected"]["detected"] is True
    assert any("ind-p204" in e and "absent_pending_review" in e for e in s["faultDetection"]["disappearanceAsCorrected"]["errors"])
    opinion = load(BASE / "registry-scope-opinion.json")
    assert opinion["sufficientAsFullEquipmentLoadsRegistry"] is False
    assert opinion["sufficientForBoundedTrainingScopeIfOfficiallyApproved"] is True
    assert opinion["officialBoundedScopeCurrentlyApproved"] is False
