"""EW-04 Audit R3 loads-only training scenario evidence checks."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew04-audit-scenario-r3-load-only"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_r3_load_only_changes_one_cell_and_closes_only_load_finding():
    s = load(OUT / "summary.json")
    assert s["synthetic"] is True and s["projectId"] == "PS-01"
    assert s["checkCount"] == len(s["checks"]) == 32 and all(c["ok"] for c in s["checks"])
    assert s["change"] == {"file": "R3/loads.csv", "line": 2, "row": "L-101", "field": "power", "from": "110", "to": "160", "otherFilesFromR2": "byte-identical"}
    assert s["reconciliation"]["R3"]["totals"] == {"id": "CU", "assigned": "253", "source": "323", "joined": "323", "ambiguous": "35", "unassigned": "35"}
    assert s["reconciliation"]["R3"]["calculation"]["approvalBlocked"] is True
    r3 = {c["subjectId"]: c for c in s["ledger"]["R3"]}
    r2 = {c["subjectId"]: c for c in s["ledger"]["R2"]}
    assert r3["EQ-01"]["state"] == "corrected" and r3["EQ-01"]["caseId"] == r2["EQ-01"]["caseId"]
    assert r3["EQ-04"]["state"] == "absent_pending_review" and r3["EQ-04"]["caseId"] == r2["EQ-04"]["caseId"]
    assert r3["L-101"]["state"] == "corrected" and r3["L-101"]["caseId"] == r2["L-101"]["caseId"]
    assert [h["state"] for h in r3["L-101"]["history"]] == ["new", "corrected"]
    assert r3["EQ-04"]["outcomes"] == ["fail", "absent", "absent"]
    assert len(r3) == 3
    assert sorted(subject for subject, c in r3.items() if c["state"] in {"new", "persisting", "reopened", "absent_pending_review", "review_required"}) == ["EQ-04"]


def test_r3_variant_inputs_match_summary_and_rmain_unchanged():
    s = load(OUT / "summary.json")
    for rel, meta in s["inputFiles"].items():
        raw = (OUT / "inputs" / rel).read_bytes()
        assert len(raw) == meta["bytes"] and sha256(raw).hexdigest() == meta["sha256"]
    assert (OUT / "inputs" / "R2" / "loads.csv").read_bytes() == (ROOT / "legacy" / "impact-1.2" / "Tectum-Impact-1.2" / "sample" / "inputs" / "R2" / "loads.csv").read_bytes()
    r2_obs = {o["subjectId"]: o for o in s["ledger"]["R2"]}
    assert r2_obs["L-101"]["state"] == "new" and r2_obs["EQ-04"]["state"] == "absent_pending_review"
    assert s["standard"]["R2"]["L-101"]["reasons"] == ["CROSS_CHECK_MISMATCH"]
    assert s["standard"]["R3"]["L-101"]["reasons"] == []
