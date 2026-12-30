"""A01 tests for profile mapping."""
from __future__ import annotations

import pytest
from tectum.audit import MIXED_SCRIPT_TAG, load_csv, make_table, preview_profile
from profile_support import custom_profile


def test_recipient_key_mixed_script_reported_without_merge():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-71", "cost": "21", "currency": "CU"},
        {"work_id": "W-72", "cost": "21", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A1", "work_id": "W-71", "contractor": "P-001"},
        {"assignment_id": "A2", "work_id": "W-72", "contractor": "\u0420-001"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 2
    warnings = [w for w in result["warnings"] if w["code"] == MIXED_SCRIPT_TAG]
    assert {w["value"] for w in warnings} == {"P-001", "\u0420-001"}
    assert sorted({c["codepoint"] for w in warnings
                   for c in w["characters"]}) == ["U+0050", "U+0420"]
    by_value = {w["value"]: w for w in warnings}
    assert by_value["P-001"]["addresses"] == ["assignments.csv#C2"]
    assert by_value["\u0420-001"]["addresses"] == ["assignments.csv#C3"]
    assert by_value["P-001"]["column"] == "contractor"

    single = make_table("assignments.csv",
                        ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A1", "work_id": "W-71", "contractor": "A\u0420-009"},
    ], version="T1")
    profile = custom_profile(work, single)
    result = preview_profile(profile, work, single)
    warnings = [w for w in result["warnings"] if w["code"] == MIXED_SCRIPT_TAG]
    assert {w["value"] for w in warnings} == {"A\u0420-009"}
    assert "U+0420" in {c["codepoint"] for w in warnings for c in w["characters"]}


def test_filter_excluded_keys_keep_original_identifiers():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-71", "cost": "21", "currency": "CU"},
        {"work_id": "W-72", "cost": "21", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A1", "work_id": "W-71", "contractor": "P-001"},
        {"assignment_id": "A2", "work_id": "W-72", "contractor": "Q-001"},
    ], version="T1")
    filters = [{"side": "left", "column": "cost", "type": "integer",
                "op": "interval", "lower": 22, "upper": 30}]
    profile = custom_profile(work, assignments, min_matches=0, max_matches=1,
                             filters=filters)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 0
    excluded = result["excludedKeys"]
    assert [ex["key"][0]["value"] for ex in excluded] == ["W-71", "W-72"]
    assert [ex["typedKey"] for ex in excluded] == [["W-71"], ["W-72"]]
    assert [ex["key"][0]["address"] for ex in excluded] == [
        "work.csv#A2", "work.csv#A3"]
    assert all(ex["side"] == "left" and ex["value"] == 21 and
               ex["op"] == "interval" for ex in excluded)

    right_filters = [{"side": "right", "column": "contractor", "type": "text",
                      "op": "equals", "value": "P-001"}]
    profile = custom_profile(work, assignments, min_matches=0, max_matches=1,
                             filters=right_filters)
    result = preview_profile(profile, work, assignments)
    excluded = result["excludedKeys"]
    assert len(excluded) == 1
    assert excluded[0]["side"] == "right"
    assert excluded[0]["key"][0]["value"] == "A2"
    assert excluded[0]["key"][0]["address"] == "assignments.csv#A3"


def test_missing_measure_or_unit_column_blocks_preview():
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A1", "work_id": "W-71", "contractor": "P-001"},
    ], version="T1")
    no_measure = make_table("work.csv", ["work_id", "currency"], [
        {"work_id": "W-71", "currency": "CU"},
    ], version="T1")
    profile = custom_profile(no_measure, assignments)
    result = preview_profile(profile, no_measure, assignments)
    assert result["blocked"] is True
    assert "COLUMN_MISSING" in result["blockReasons"]
    missing = [v for v in result["violations"] if v["code"] == "COLUMN_MISSING"]
    assert len(missing) == 1
    assert missing[0]["field"] == "measure"
    assert missing[0]["column"] == "cost"

    no_unit = make_table("work.csv", ["work_id", "cost"], [
        {"work_id": "W-71", "cost": "10"},
    ], version="T1")
    profile = custom_profile(no_unit, assignments)
    result = preview_profile(profile, no_unit, assignments)
    assert result["blocked"] is True
    assert "COLUMN_MISSING" in result["blockReasons"]
    missing = [v for v in result["violations"] if v["code"] == "COLUMN_MISSING"]
    assert len(missing) == 1
    assert missing[0]["field"] == "unitField"
    assert missing[0]["column"] == "currency"


@pytest.mark.parametrize("separator", [",", ";", "\t"])
def test_mapping_separator_ignores_quoted_header_and_preserves_ids(tmp_path, separator):
    file = tmp_path / "Orders.csv"
    heading = separator.join(["work_id", '"Supplier; note, text"', "cost"])
    example = separator.join(["00000000000000000123", '"one\ntwo"', "1.005"])
    file.write_bytes((heading + "\r\n" + example).encode("utf-8-sig"))
    table = load_csv(file)
    row, = table.rows
    assert row.values == {"work_id": "00000000000000000123", "Supplier; note, text": "one\ntwo", "cost": "1.005"}
    assert row.cells["cost"].address == "Orders.csv#C2"
