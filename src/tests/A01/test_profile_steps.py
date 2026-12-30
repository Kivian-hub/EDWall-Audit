"""A01 tests for profile steps."""
from __future__ import annotations

from copy import deepcopy
from tectum.audit import (
    EMPTY_KEY,
    KEY_TYPE,
    LEADING_ZERO_LOST,
    MIXED_SCRIPT_TAG,
    make_table,
    preview_profile,
    validate_profile,
)
from profile_support import codes, custom_profile


def _add_second_step(profile, table, *, left="contractor", right="party",
                     row_key=("id",), key_types=(("text", "text"),),
                     join="inner", filters=()):
    step = deepcopy(profile["steps"][0])
    step.update({
        "rightRef": {"path": table.name, "address": table.name,
                     "version": table.version or "T1", "sha256": table.sha256},
        "rightRowKey": list(row_key),
        "leftKey": [left],
        "rightKey": [right],
        "keyTypes": [{"left": a, "right": b} for a, b in key_types],
        "join": join,
        "filters": list(filters),
        "recipientKey": ["recipient"],
    })
    profile["steps"].append(step)
    validate_profile(profile)
    return profile


def test_second_step_left_key_type_and_empty_are_reported():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    right = make_table("assignments.csv",
                       ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
    ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "7", "recipient": "Z"},
    ], version="T1")
    profile = _add_second_step(custom_profile(work, right), next_table,
                               key_types=(("integer", "integer"),))
    result = preview_profile(profile, work, [right, next_table])
    assert result["blocked"] is True
    assert KEY_TYPE in result["blockReasons"]
    assert [v["address"] for v in result["violations"] if v["code"] == KEY_TYPE] == [
        "assignments.csv#C2"]
    assert result["totals"]["pathCount"] == 0

    empty_right = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": " "},
    ], version="T1")
    text_next = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "C", "recipient": "Z"},
    ], version="T1")
    profile = _add_second_step(custom_profile(work, empty_right), text_next)
    result = preview_profile(profile, work, [empty_right, text_next])
    assert result["blocked"] is False
    assert [v["address"] for v in result["violations"]
            if v["code"] == EMPTY_KEY] == ["assignments.csv#C2"]
    assert result["totals"]["pathCount"] == 0
    assert [o["address"] for o in result["rightOrphans"]] == ["next.csv#2"]


def test_second_step_left_filter_excludes_paths_and_reports_orphan():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    right = make_table("assignments.csv",
                       ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
    ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "C", "recipient": "Z"},
    ], version="T1")
    filters = [{"side": "left", "column": "work_id", "type": "text",
                "op": "equals", "value": "X"}]
    profile = _add_second_step(custom_profile(work, right), next_table,
                               filters=filters)
    result = preview_profile(profile, work, [right, next_table])
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 0
    assert [o["address"] for o in result["rightOrphans"]] == ["next.csv#2"]
    assert any(ex["address"] == "assignments.csv#2" and ex["column"] == "work_id"
               for ex in result["excludedKeys"])


def test_left_join_preserves_empty_substitution_across_steps():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    right = make_table("assignments.csv",
                       ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "X", "contractor": "C"},
    ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "C", "recipient": "Z"},
    ], version="T1")
    profile = custom_profile(work, right, join="left", min_matches=0, max_matches=1)
    profile = _add_second_step(profile, next_table, join="left")
    result = preview_profile(profile, work, [right, next_table])
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 1
    assert [o["address"] for o in result["rightOrphans"] if o["step"] == 1] == [
        "next.csv#2"]


def test_right_row_key_mixed_script_reported_without_merge():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    right = make_table("assignments.csv",
                       ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "P-001", "work_id": "W", "contractor": "C"},
        {"assignment_id": "Р-001", "work_id": "W", "contractor": "D"},
    ], version="T1")
    profile = custom_profile(work, right)
    result = preview_profile(profile, work, right)
    warnings = [w for w in result["warnings"] if w["code"] == MIXED_SCRIPT_TAG]
    assert {w["value"] for w in warnings} == {"P-001", "Р-001"}
    assert sorted({c["codepoint"] for w in warnings for c in w["characters"]}) == [
        "U+0050", "U+0420"]
    assert [k["rowKey"][0]["value"] for k in result["rightKeys"]] == [
        "P-001", "Р-001"]


def test_xlsx_numeric_left_join_key_reports_leading_zero_lost():
    work = make_table("work.xlsx", ["work_id", "cost", "currency", "tag"], [
        {"work_id": "W", "cost": 10, "currency": "CU", "tag": 1},
    ], version="T1", source_types={(2, "tag"): "xlsx-number"})
    right = make_table("assignments.csv",
                       ["assignment_id", "work_id", "contractor", "tag"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C", "tag": "001"},
    ], version="T1")
    profile = custom_profile(work, right, left=("tag",), right_keys=("tag",),
                             row_key=("assignment_id",))
    result = preview_profile(profile, work, right)
    assert result["blocked"] is False
    warnings = [w for w in result["warnings"] if w["code"] == LEADING_ZERO_LOST]
    assert [(w["address"], w["value"]) for w in warnings] == [("work.xlsx#D2", "1")]
    assert result["sourceKeys"][0]["matches"] == 0


def test_second_step_right_type_error_clears_paths():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    right = make_table("assignments.csv",
                       ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "7"},
    ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "C", "recipient": "Z"},
    ], version="T1")
    profile = _add_second_step(custom_profile(work, right), next_table,
                               key_types=(("integer", "integer"),))
    result = preview_profile(profile, work, [right, next_table])
    assert result["blocked"] is True
    assert KEY_TYPE in result["blockReasons"]
    assert [v["address"] for v in result["violations"] if v["code"] == KEY_TYPE] == [
        "next.csv#B2"]
    assert result["totals"]["pathCount"] == 0


def test_grain_key_type_is_scoped_to_the_source_table():
    work = make_table("work.csv", ["work_id", "cost", "currency", "group"], [
        {"work_id": "001", "cost": "10", "currency": "CU", "group": "G"},
        {"work_id": "1", "cost": "20", "currency": "CU", "group": "G"},
    ], version="T1")
    assignments = make_table(
        "assignments.csv", ["assignment_id", "group", "work_id", "contractor"], [
            {"assignment_id": "A", "group": "G", "work_id": "7",
             "contractor": "C-1"},
        ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "7", "recipient": "Z"},
    ], version="T1")
    profile = custom_profile(work, assignments, left=("group",),
                             right_keys=("group",), key_types=(("text", "text"),))
    _add_second_step(profile, next_table, left="work_id", right="party",
                     key_types=(("integer", "integer"),))
    result = preview_profile(profile, work, [assignments, next_table])
    assert result["blocked"] is False
    assert KEY_TYPE not in codes(result)
    assert [item["typedKey"] for item in result["sourceKeys"]] == [
        ["001"], ["1"]]
    assert result["sourceKeys"][0]["key"][0]["type"] == "text"
    assert result["sourceKeys"][0]["key"][0]["address"] == "work.csv#A2"
    assert result["totals"]["pathCount"] == 2


def test_second_step_left_key_mixed_script_reported_without_merge():
    work = make_table("work.csv", ["work_id", "cost", "currency", "group"], [
        {"work_id": "W", "cost": "10", "currency": "CU", "group": "G"},
    ], version="T1")
    for left_value, right_value, expected_paths in (
            ("\u0420-001", "P-001", 0),
            ("P-001", "\u0420-001", 0),
            ("P-001", "P-001", 1)):
        assignments = make_table(
            "assignments.csv", ["assignment_id", "group", "tag", "contractor"], [
                {"assignment_id": "A", "group": "G", "tag": left_value,
                 "contractor": "C-1"},
            ], version="T1")
        next_table = make_table("next.csv", ["id", "party", "recipient"], [
            {"id": "N", "party": right_value, "recipient": "Z"},
        ], version="T1")
        profile = custom_profile(work, assignments, left=("group",),
                                 right_keys=("group",),
                                 key_types=(("text", "text"),))
        _add_second_step(profile, next_table, left="tag", right="party")
        result = preview_profile(profile, work, [assignments, next_table])
        assert result["blocked"] is False
        assert result["totals"]["pathCount"] == expected_paths
        warnings = [w for w in result["warnings"] if w["code"] == MIXED_SCRIPT_TAG]
        if left_value == right_value:
            assert warnings == []
        else:
            assert {w["value"] for w in warnings} == {"P-001", "\u0420-001"}
            assert sorted({c["codepoint"] for w in warnings
                           for c in w["characters"]}) == ["U+0050", "U+0420"]
            by_value = {w["value"]: w for w in warnings}
            assert by_value[left_value]["addresses"] == ["assignments.csv#C2"]
            assert by_value[left_value]["side"] == "left"
            assert by_value[right_value]["addresses"] == ["next.csv#B2"]
            assert by_value[right_value]["side"] == "right"


def test_left_join_empty_substitution_respects_later_left_filter():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-71", "cost": "21", "currency": "CU"},
        {"work_id": "W-72", "cost": "21", "currency": "CU"},
    ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N", "party": "P-001", "recipient": "Z"},
    ], version="T1")

    # W-72 has no assignment, so after the first left join it is an empty
    # substitution.  An equals filter on the left contractor column cannot be
    # satisfied by that empty substitution; only the explicit "empty" op can.
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A1", "work_id": "W-71", "contractor": "P-001"},
        {"assignment_id": "A2", "work_id": "X", "contractor": "Q-001"},
    ], version="T1")
    equals = [{"side": "left", "column": "contractor", "type": "text",
               "op": "equals", "value": "P-001"}]
    profile = custom_profile(work, assignments, join="left",
                             min_matches=0, max_matches=1)
    _add_second_step(profile, next_table, join="left", filters=equals)
    result = preview_profile(profile, work, [assignments, next_table])
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 1

    empty = [{"side": "left", "column": "contractor", "type": "text",
              "op": "empty"}]
    profile = custom_profile(work, assignments, join="left",
                             min_matches=0, max_matches=1)
    _add_second_step(profile, next_table, join="left", filters=empty)
    result = preview_profile(profile, work, [assignments, next_table])
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 1

    filled = make_table("assignments.csv",
                        ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A1", "work_id": "W-71", "contractor": "P-001"},
        {"assignment_id": "A2", "work_id": "W-72", "contractor": "Q-001"},
    ], version="T1")
    profile = custom_profile(work, filled, join="left",
                             min_matches=0, max_matches=1)
    _add_second_step(profile, next_table, join="left", filters=empty)
    result = preview_profile(profile, work, [filled, next_table])
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 0
