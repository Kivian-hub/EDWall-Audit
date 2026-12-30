"""A01 tests for profile keys."""
from __future__ import annotations

from copy import deepcopy
import pytest
from tectum.audit import (
    EMPTY_KEY,
    GRAIN_CONFLICT,
    KEY_TYPE,
    ProfileError,
    RIGHT_ID_CONFLICT,
    make_table,
    preview_profile,
    validate_profile,
)
from tectum.contracts.validation import LOGICAL, validate
from profile_support import codes, custom_profile


def test_001_one_and_trailing_space_are_distinct_keys():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "001", "cost": "10", "currency": "CU"},
        {"work_id": "1", "cost": "20", "currency": "CU"},
        {"work_id": "1 ", "cost": "30", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "001", "contractor": "C-1"},
        {"assignment_id": "A-02", "work_id": "1", "contractor": "C-2"},
        {"assignment_id": "A-03", "work_id": "1 ", "contractor": "C-3"},
        {"assignment_id": "A-04", "work_id": "01", "contractor": "C-4"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    assert set(by_id) == {"001", "1", "1 "}
    assert by_id["001"]["matches"] == 1
    assert by_id["1"]["matches"] == 1
    assert by_id["1 "]["matches"] == 1
    assert by_id["001"]["display"] == ['"001"']
    assert by_id["1 "]["display"] == ['"1 "']
    # "01" has no exact source key and becomes a right orphan; nothing merges.
    assert [o["address"] for o in result["rightOrphans"]] == ["assignments.csv#5"]
    assert result["totals"]["rightOrphanCount"] == 1


def test_spaces_and_case_variants_are_visible_and_not_merged():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "w-01", "cost": "20", "currency": "CU"},
        {"work_id": "W-01 ", "cost": "30", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "W-01", "contractor": "C-1"},
        {"assignment_id": "A-02", "work_id": "w-01", "contractor": "C-2"},
        {"assignment_id": "A-03", "work_id": "W-01 ", "contractor": "C-3"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    assert set(by_id) == {"W-01", "w-01", "W-01 "}
    assert by_id["W-01"]["matches"] == 1
    assert by_id["w-01"]["matches"] == 1
    assert by_id["W-01 "]["matches"] == 1
    assert by_id["W-01 "]["display"] == ['"W-01 "']
    assert by_id["w-01"]["display"] == ['"w-01"']
    assert result["violations"] == []
    assert all(item["matches"] <= 1 for item in result["sourceKeys"])


def test_empty_and_whitespace_keys_never_match_each_other():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "", "cost": "20", "currency": "CU"},
        {"work_id": "   ", "cost": "30", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "", "contractor": "C-1"},
        {"assignment_id": "A-02", "work_id": "   ", "contractor": "C-2"},
        {"assignment_id": "A-03", "work_id": "W-01", "contractor": "C-3"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is True
    assert GRAIN_CONFLICT in result["blockReasons"]
    assert GRAIN_CONFLICT in codes(result)
    assert EMPTY_KEY in codes(result)
    empty_addresses = {v["address"] for v in result["violations"] if v["code"] == EMPTY_KEY}
    assert {"work.csv#A3", "work.csv#A4", "assignments.csv#B2", "assignments.csv#B3"} <= empty_addresses
    by_id = {item["typedKey"][0] if item["typedKey"] else None: item
             for item in result["sourceKeys"]}
    assert by_id["W-01"]["matches"] == 1
    # Empty source rows are not joined to empty right rows.
    assert result["totals"]["matchedRowCount"] == 1
    assert result["totals"]["pathCount"] == 1


def test_composite_keys_compare_components_separately():
    work = make_table("work.csv", ["a", "b", "cost", "currency"], [
        {"a": "А|Б", "b": "В", "cost": "10", "currency": "CU"},
        {"a": "А", "b": "Б|В", "cost": "20", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "a", "b", "contractor"], [
        {"assignment_id": "A-01", "a": "А|Б", "b": "В", "contractor": "C-1"},
        {"assignment_id": "A-02", "a": "А", "b": "Б|В", "contractor": "C-2"},
        {"assignment_id": "A-03", "a": "А|Б", "b": "Б|В", "contractor": "C-3"},
    ], version="T1")
    profile = custom_profile(work, assignments, grain=("a", "b"),
                             left=("a", "b"), right_keys=("a", "b"),
                             key_types=(("text", "text"), ("text", "text")))
    validate_profile(profile)
    validate([profile], LOGICAL["AuditProfile"])
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert result["violations"] == []
    keys = [tuple(item["typedKey"]) for item in result["sourceKeys"]]
    assert keys == [("А|Б", "В"), ("А", "Б|В")]
    assert result["sourceKeys"][0]["matches"] == 1
    assert result["sourceKeys"][0]["rightRowIds"] == ["A-01"]
    assert result["sourceKeys"][1]["matches"] == 1
    assert result["sourceKeys"][1]["rightRowIds"] == ["A-02"]
    # The concatenation "А|Б|Б|В" does not match either composite key.
    assert [o["address"] for o in result["rightOrphans"]] == ["assignments.csv#4"]


def test_grain_duplicate_blocked_and_both_addresses_saved():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "W-01", "cost": "20", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "W-01", "contractor": "C-1"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is True
    assert GRAIN_CONFLICT in result["blockReasons"]
    conflicts = [v for v in result["violations"] if v["code"] == GRAIN_CONFLICT]
    assert len(conflicts) == 1
    assert conflicts[0]["addresses"] == ["work.csv#2", "work.csv#3"]
    assert conflicts[0]["rows"] == [2, 3]
    assert result["sourceKeys"][0]["matches"] == 1
    assert result["sourceKeys"][1]["matches"] == 1


def test_right_id_duplicate_conflict_but_foreign_key_repeat_allowed():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W-01", "cost": "10", "currency": "CU"},
        {"work_id": "W-02", "cost": "20", "currency": "CU"},
    ], version="T1")
    duplicate_ids = make_table("assignments.csv",
                               ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "W-01", "contractor": "C-1"},
        {"assignment_id": "A-01", "work_id": "W-02", "contractor": "C-2"},
    ], version="T1")
    profile = custom_profile(work, duplicate_ids)
    result = preview_profile(profile, work, duplicate_ids)
    assert result["blocked"] is True
    assert RIGHT_ID_CONFLICT in result["blockReasons"]
    conflict = [v for v in result["violations"] if v["code"] == RIGHT_ID_CONFLICT][0]
    assert conflict["addresses"] == ["assignments.csv#2", "assignments.csv#3"]
    assert conflict["rows"] == [2, 3]

    repeated_fk = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-03", "work_id": "W-01", "contractor": "C-1"},
        {"assignment_id": "A-06", "work_id": "W-01", "contractor": "C-2"},
    ], version="T1")
    profile = custom_profile(work, repeated_fk)
    result = preview_profile(profile, work, repeated_fk)
    assert result["blocked"] is False
    assert RIGHT_ID_CONFLICT not in codes(result)
    by_id = {item["typedKey"][0]: item for item in result["sourceKeys"]}
    assert by_id["W-01"]["matches"] == 2
    assert by_id["W-01"]["rightRowIds"] == ["A-03", "A-06"]
    assert by_id["W-01"]["multiplicity"] == "above"
    assert by_id["W-02"]["matches"] == 0
    assert by_id["W-02"]["multiplicity"] == "below"


def test_key_type_mismatch_stops_step_with_key_type():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": 1, "cost": "10", "currency": "CU"},
    ], version="T1", source_types={(2, "work_id"): "value"})
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": "1", "contractor": "C-1"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is True
    assert KEY_TYPE in result["blockReasons"]
    assert KEY_TYPE in codes(result)
    assert result["sourceKeys"][0]["matches"] == 0
    assert result["rightOrphans"] == []

    bad_profile = deepcopy(profile)
    bad_profile["steps"][0]["keyTypes"] = [{"left": "text", "right": "integer"}]
    with pytest.raises(ProfileError) as exc:
        validate_profile(bad_profile)
    assert exc.value.code == KEY_TYPE
