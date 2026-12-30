"""A01 tests for profile."""
from __future__ import annotations

import json
from tectum.audit import load_csv, preview_profile, ps01_profile, validate_profile
from tectum.contracts.validation import LOGICAL, validate
from profile_support import INPUT, RECON_R2


def test_ps01_profile_fields_and_schema():
    profile = ps01_profile(INPUT / "work.csv", INPUT / "assignments.csv")
    validate_profile(profile)
    validate([profile], LOGICAL["AuditProfile"])
    assert profile["profileId"] == "PS-01"
    assert profile["grain"] == ["work_id"]
    assert profile["measure"] == "cost"
    assert profile["unitField"] == "currency"
    assert profile["measureKind"] == "sum"
    assert profile["allocation"] == "single"
    assert profile["scale"] == 2
    assert profile["rounding"] == "HALF_EVEN"
    assert profile["sourceRef"]["version"] == "R2"
    sha_work = __import__("hashlib").sha256((INPUT / "work.csv").read_bytes()).hexdigest()
    assert profile["sourceRef"]["sha256"] == sha_work
    assert profile["sourceRef"]["address"] == str(INPUT / "work.csv")
    step = profile["steps"][0]
    assert step["rightRef"]["version"] == "R2"
    assert step["rightRef"]["sha256"] == __import__("hashlib").sha256(
        (INPUT / "assignments.csv").read_bytes()).hexdigest()
    assert step["leftKey"] == ["work_id"]
    assert step["rightKey"] == ["work_id"]
    assert step["keyTypes"] == [{"left": "text", "right": "text"}]
    assert step["rightRowKey"] == ["assignment_id"]
    assert step["join"] == "inner"
    assert step["minMatches"] == 1
    assert step["maxMatches"] == 1
    assert step["filters"] == []
    assert step["recipientKey"] == ["contractor"]


def test_ps01_preview_reconciliation_r2_projection():
    profile = ps01_profile(INPUT / "work.csv", INPUT / "assignments.csv")
    work = load_csv(INPUT / "work.csv", version="R2")
    assignments = load_csv(INPUT / "assignments.csv", version="R2")
    before = [dict(row.values) for row in work.rows]
    before_assignment = [dict(row.values) for row in assignments.rows]
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert result["blockReasons"] == []
    assert result["violations"] == []
    assert result["warnings"] == []
    assert result["rightOrphans"] == []
    assert result["totals"]["sourceRows"] == 5
    assert result["totals"]["rightRows"] == 5
    assert result["totals"]["matchedRowCount"] == 5
    assert result["totals"]["pathCount"] == 5
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    assert by_id["W-01"]["matches"] == 1
    assert by_id["W-01"]["rightRowIds"] == ["A-01"]
    assert by_id["W-01"]["rightAddresses"] == ["assignments.csv#2"]
    assert by_id["W-02"]["matches"] == 1
    assert by_id["W-02"]["rightAddresses"] == ["assignments.csv#3"]
    assert by_id["W-03"]["matches"] == 2
    assert by_id["W-03"]["rightRowIds"] == ["A-03", "A-06"]
    assert by_id["W-03"]["rightAddresses"] == ["assignments.csv#4", "assignments.csv#5"]
    assert by_id["W-03"]["multiplicity"] == "above"
    assert by_id["W-04"]["matches"] == 0
    assert by_id["W-04"]["multiplicity"] == "below"
    assert by_id["W-05"]["matches"] == 1
    assert by_id["W-05"]["rightAddresses"] == ["assignments.csv#6"]
    # Original row values and source addresses are preserved unchanged.
    assert [dict(row.values) for row in work.rows] == before
    assert [dict(row.values) for row in assignments.rows] == before_assignment
    assert by_id["W-03"]["key"][0]["address"] == "work.csv#A4"
    assert [r["address"] for r in result["rightKeys"]] == [
        "assignments.csv#2", "assignments.csv#3", "assignments.csv#4",
        "assignments.csv#5", "assignments.csv#6"]
    assert result["rightKeys"][0]["rowKeyDisplay"] == ['"A-01"']
    # Compare counts with the expected reconciliation-R2 projection independently.
    expected = json.loads(RECON_R2.read_text(encoding="utf-8"))
    for contribution in expected["contributions"]:
        preview_row = by_id[contribution["id"]]
        assert preview_row["matches"] == contribution["matches"]
