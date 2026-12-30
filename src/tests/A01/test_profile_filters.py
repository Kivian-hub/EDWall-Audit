"""A01 tests for profile filters."""
from __future__ import annotations

from tectum.audit import (
    GRAIN_CONFLICT,
    KEY_TYPE,
    LEADING_ZERO_LOST,
    MIXED_SCRIPT_TAG,
    RIGHT_ORPHAN,
    make_table,
    preview_profile,
    validate_profile,
)
from profile_support import codes, custom_profile


def test_filters_scope_excluded_keys_and_right_orphan():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "W-02", "cost": "20", "currency": "CU"},
        {"work_id": "W-03", "cost": "30", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "W-01", "contractor": "C-01"},
        {"assignment_id": "A-02", "work_id": "W-02", "contractor": "C-02"},
        {"assignment_id": "A-03", "work_id": "W-03", "contractor": "C-01"},
        {"assignment_id": "A-04", "work_id": "W-99", "contractor": "C-01"},
    ], version="T1")
    filters = [{"side": "right", "column": "contractor", "type": "text",
                "op": "in", "values": ["C-01", "C-02"]},
               {"side": "right", "column": "work_id", "type": "text",
                "op": "interval", "lower": "W-01", "upper": "W-03"}]
    profile = custom_profile(work, assignments, min_matches=0, max_matches=None,
                             filters=filters)
    validate_profile(profile)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    # W-03 is excluded by the half-open interval upper bound.
    assert by_id["W-01"]["matches"] == 1
    assert by_id["W-02"]["matches"] == 1
    assert by_id["W-03"]["matches"] == 0
    assert result["rightOrphans"] == []
    excluded = result["excludedKeys"]
    assert {ex["address"] for ex in excluded} == {"assignments.csv#4", "assignments.csv#5"}
    assert all(ex["column"] in {"contractor", "work_id"} for ex in excluded)
    # A right row in scope without a source record is a RIGHT_ORPHAN, no contribution.
    orphan_filters = [{"side": "right", "column": "contractor", "type": "text",
                       "op": "equals", "value": "C-01"}]
    profile = custom_profile(work, assignments, min_matches=0, max_matches=None,
                             filters=orphan_filters)
    result2 = preview_profile(profile, work, assignments)
    orphans = result2["rightOrphans"]
    assert [o["address"] for o in orphans] == ["assignments.csv#5"]
    assert orphans[0]["code"] == RIGHT_ORPHAN
    assert orphans[0]["display"] == ['"W-99"']
    assert result2["totals"]["rightOrphanCount"] == 1


def test_filter_empty_and_equals_semantics():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "W-01", "contractor": ""},
        {"assignment_id": "A-02", "work_id": "W-01", "contractor": "C-01"},
    ], version="T1")
    empty_filter = [{"side": "right", "column": "contractor", "type": "text", "op": "empty"}]
    profile = custom_profile(work, assignments, max_matches=None, min_matches=0,
                             filters=empty_filter)
    result = preview_profile(profile, work, assignments)
    by_id = result["sourceKeys"][0]
    assert by_id["matches"] == 1
    assert by_id["rightRowIds"] == ["A-01"]
    excluded = result["excludedKeys"]
    assert [ex["address"] for ex in excluded] == ["assignments.csv#3"]

    equals_filter = [{"side": "right", "column": "contractor", "type": "text",
                      "op": "equals", "value": ""}]
    profile = custom_profile(work, assignments, max_matches=None, min_matches=0,
                             filters=equals_filter)
    result = preview_profile(profile, work, assignments)
    # Empty value satisfies only the explicit "empty" operation.
    assert result["sourceKeys"][0]["matches"] == 0


def test_grain_ids_checked_before_left_filter():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "W-01", "cost": "20", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "W-01", "contractor": "C-01"},
    ], version="T1")
    filters = [{"side": "left", "column": "cost", "type": "text",
                "op": "equals", "value": "10"}]
    profile = custom_profile(work, assignments, filters=filters)
    result = preview_profile(profile, work, assignments)
    assert GRAIN_CONFLICT in codes(result)
    assert result["blocked"] is True
    assert len(result["sourceKeys"]) == 1


def test_mixed_script_tag_warns_without_merging():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "P-001", "cost": "10", "currency": "CU"},
        {"work_id": "Р-001", "cost": "20", "currency": "CU"},  # U+0420 Cyrillic ER
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "P-001", "contractor": "C-01"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    warnings = [w for w in result["warnings"] if w["code"] == MIXED_SCRIPT_TAG]
    assert {w["value"] for w in warnings} == {"P-001", "Р-001"}
    cyr = next(w for w in warnings if w["value"] == "Р-001")
    chars = cyr["characters"]
    assert any(c["codepoint"] == "U+0420" and c["script"] == "Cyrillic" for c in chars)
    assert cyr["confusableWith"] == ["P-001"]
    assert cyr["addresses"] == ["work.csv#A3"]
    assert result["blocked"] is False
    keys = [item["typedKey"][0] for item in result["sourceKeys"]]
    assert keys == ["P-001", "Р-001"]  # distinct keys, no automatic merge
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    assert by_id["P-001"]["matches"] == 1
    assert by_id["Р-001"]["matches"] == 0

    # A single identifier mixing Cyrillic and Latin is also reported.
    mixed_work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "P-0Р1", "cost": "10", "currency": "CU"},
    ], version="T1")
    mixed_assign = make_table("assignments.csv",
                              ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "P-0Р1", "contractor": "C-01"},
    ], version="T1")
    profile = custom_profile(mixed_work, mixed_assign)
    result = preview_profile(profile, mixed_work, mixed_assign)
    assert any(w["code"] == MIXED_SCRIPT_TAG for w in result["warnings"])


def test_xlsx_numeric_cell_warns_lost_leading_zeros_and_does_not_restore():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "001", "cost": "10", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": 1, "contractor": "C-01"},
    ], version="T1", source_types={(2, "work_id"): "xlsx-number"})
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert KEY_TYPE not in codes(result)
    warnings = [w for w in result["warnings"] if w["code"] == LEADING_ZERO_LOST]
    assert len(warnings) == 1
    assert warnings[0]["address"] == "assignments.csv#B2"
    assert warnings[0]["value"] == "1"
    right = result["rightKeys"][0]
    assert right["display"] == ['"1"']
    assert right["matchedSources"] == []
    # The numeric cell is not silently turned into "001".
    assert result["sourceKeys"][0]["matches"] == 0
    assert result["rightOrphans"][0]["address"] == "assignments.csv#2"


def test_left_join_keeps_empty_substitution_and_zero_is_a_valid_number():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "0", "cost": "20", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "0", "contractor": "C-01"},
    ], version="T1")
    profile = custom_profile(work, assignments, join="left", min_matches=0, max_matches=1)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    assert by_id["0"]["matches"] == 1
    assert by_id["W-01"]["matches"] == 0
    assert result["totals"]["pathCount"] == 2

    int_work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": 0, "cost": "20", "currency": "CU"},
    ], version="T1", source_types={(2, "work_id"): "value"})
    int_assign = make_table("assignments.csv",
                            ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": 0, "contractor": "C-01"},
    ], version="T1", source_types={(2, "work_id"): "value"})
    profile = custom_profile(int_work, int_assign,
                             key_types=(("integer", "integer"),))
    result = preview_profile(profile, int_work, int_assign)
    assert result["blocked"] is False
    assert result["sourceKeys"][0]["typedKey"] == [0]
    assert result["sourceKeys"][0]["matches"] == 1
