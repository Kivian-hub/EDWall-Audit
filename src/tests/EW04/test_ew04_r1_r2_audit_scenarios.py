"""EW-04 Audit R1/R2 training scenario evidence checks."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / ".local" / "checks" / "ew04-audit-scenarios-r1-r2"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_r1_r2_reconciliation_totals_and_origins_are_complete():
    summary = load(OUT / "summary.json")
    assert summary["synthetic"] is True and summary["projectId"] == "PS-01"
    assert summary["boundary"].startswith("Audit training slice only")
    assert summary["checkCount"] == len(summary["checks"]) == 69
    assert all(item["ok"] is True for item in summary["checks"])
    r1 = summary["reconciliation"]["R1"]
    r2 = summary["reconciliation"]["R2"]
    assert r1["totals"] == {"id": "CU", "assigned": "323", "source": "323", "joined": "323", "ambiguous": "0", "unassigned": "0"}
    assert r2["totals"] == {"id": "CU", "assigned": "253", "source": "323", "joined": "323", "ambiguous": "35", "unassigned": "35"}
    assert r1["calculation"]["approvalBlocked"] is False
    assert r2["calculation"]["approvalBlocked"] is True and r2["calculation"]["blocked"] is False
    assert r1["contributionCount"] == r2["contributionCount"] == 5
    for rev in ("R1", "R2"):
        report = load(OUT / rev / "report.json")
        assert report["reconciliation"]["totals"] == [summary["reconciliation"][rev]["totals"]]
        assert len(report["reconciliation"]["contributions"]) == summary["reconciliation"][rev]["contributionCount"]
        assert len(report["details"]) == summary["reconciliation"][rev]["detailCount"]
        contributions = report["reconciliation"]["contributions"]
        assert [c["id"] for c in contributions] == ["W-01", "W-02", "W-03", "W-04", "W-05"]
        for c in contributions:
            assert c["locators"][0].startswith("work.csv#") and c["locators"][1].startswith("work.csv#")
            assert c["source"] == {"W-01": "100", "W-02": "80", "W-03": "35", "W-04": "35", "W-05": "73"}[c["id"]]
    r2_by_id = {c["id"]: c for c in load(OUT / "R2" / "report.json")["reconciliation"]["contributions"]}
    assert r2_by_id["W-03"]["matches"] == 2 and r2_by_id["W-03"]["joined"] == "70" and r2_by_id["W-03"]["distribution"] == "ambiguous"
    assert r2_by_id["W-04"]["matches"] == 0 and r2_by_id["W-04"]["joined"] == "0" and r2_by_id["W-04"]["distribution"] == "unassigned"


def test_r1_r2_issue_history_states():
    s1 = load(OUT / "ledger-after-r1.json")
    s2 = load(OUT / "ledger-after-r2.json")
    r1 = {c["key"]["subjectId"]: c for c in s1["cases"].values()}
    r2 = {c["key"]["subjectId"]: c for c in s2["cases"].values()}
    assert sorted(r1) == ["EQ-01", "EQ-04"] and {c["state"] for c in r1.values()} == {"new"}
    assert len(s2["cases"]) == 3
    assert r2["EQ-01"]["state"] == "corrected" and r2["EQ-01"]["caseId"] == r1["EQ-01"]["caseId"]
    assert r2["EQ-04"]["state"] == "absent_pending_review" and r2["EQ-04"]["caseId"] == r1["EQ-04"]["caseId"]
    assert r2["L-101"]["state"] == "new"
    unresolved = sorted(s for s, c in r2.items() if c["state"] in {"new", "persisting", "reopened", "absent_pending_review", "review_required"})
    assert unresolved == ["EQ-04", "L-101"]
    assert [h["state"] for h in r2["EQ-01"]["history"]] == ["new", "corrected"]
    assert [o["outcome"] for o in r2["EQ-04"]["observations"]] == ["fail", "absent"]
