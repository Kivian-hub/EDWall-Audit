"""A01 tests for profile validation."""
from __future__ import annotations

from copy import deepcopy
import json
import pytest
from tectum.audit import (
    GRAIN_CONFLICT,
    ProfileError,
    RIGHT_ID_CONFLICT,
    derive_profile,
    load_csv,
    make_table,
    preview_profile,
    ps01_profile,
    validate_profile,
)
from profile_support import INPUT, custom_profile


def test_derive_profile_new_version_and_repeat_determinism():
    profile = ps01_profile(INPUT / "work.csv", INPUT / "assignments.csv")
    derived = derive_profile(profile, version="1.0.1", profile_id="PS-01-copy")
    assert derived["version"] == "1.0.1"
    assert derived["profileId"] == "PS-01-copy"
    assert profile["version"] == "1.0.0"
    assert profile["profileId"] == "PS-01"
    validate_profile(derived)

    work = load_csv(INPUT / "work.csv", version="R2")
    assignments = load_csv(INPUT / "assignments.csv", version="R2")
    first = json.dumps(preview_profile(profile, work, assignments), ensure_ascii=False, sort_keys=True)
    second = json.dumps(preview_profile(profile, work, assignments), ensure_ascii=False, sort_keys=True)
    assert first == second


def test_profile_validation_rejects_unknown_field_and_bad_version():
    profile = ps01_profile(INPUT / "work.csv", INPUT / "assignments.csv")
    broken = deepcopy(profile)
    broken["extra"] = 1
    with pytest.raises(ProfileError):
        validate_profile(broken)
    broken_step = deepcopy(profile)
    broken_step["steps"][0]["join"] = "outer"
    with pytest.raises(ProfileError):
        validate_profile(broken_step)
    with pytest.raises(ProfileError):
        derive_profile(profile, version="")


def test_load_csv_preserves_embedded_newline_and_logical_row_numbers(tmp_path):
    work_path = tmp_path / "work.csv"
    work_path.write_bytes('work_id,cost,currency\n"A\nB",10,CU\n'.encode("utf-8"))
    assign_path = tmp_path / "assignments.csv"
    assign_path.write_bytes(
        b"assignment_id,work_id,contractor\nA,AB,C\n")
    work = load_csv(work_path, version="T1")
    assignments = load_csv(assign_path, version="T1")
    assert work.rows[0].values["work_id"] == "A\nB"
    assert work.rows[0].address == "work.csv#2"
    assert work.rows[0].cells["work_id"].address == "work.csv#A2"
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert result["sourceKeys"][0]["typedKey"] == ["A\nB"]
    assert result["sourceKeys"][0]["matches"] == 0
    assert result["sourceKeys"][0]["multiplicity"] == "below"
    assert result["totals"]["matchedRowCount"] == 0
    assert [o["address"] for o in result["rightOrphans"]] == ["assignments.csv#2"]


def test_blank_right_row_id_reports_conflict_and_does_not_crash():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "", "work_id": "W", "contractor": "C"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is True
    conflicts = [v for v in result["violations"] if v["code"] == RIGHT_ID_CONFLICT]
    assert any("assignments.csv#A2" in v["addresses"] for v in conflicts)


def test_integer_zero_right_row_id_is_safe():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": 0, "cost": "10", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A-01", "work_id": 0, "contractor": "C"},
    ], version="T1")
    profile = custom_profile(work, assignments,
                             key_types=(("integer", "integer"),),
                             row_key=("work_id",))
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is False
    assert result["sourceKeys"][0]["matches"] == 1
    assert result["sourceKeys"][0]["rightRowIds"] == ["0"]


def test_multi_step_profile_reports_second_step_right_orphan():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
    ], version="T1")
    next_table = make_table("next.csv", ["id", "party", "recipient"], [
        {"id": "N1", "party": "C", "recipient": "D"},
        {"id": "N2", "party": "Y", "recipient": "Z"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    step = deepcopy(profile["steps"][0])
    step.update({
        "rightRef": {"path": "next.csv", "address": "next.csv", "version": "T1",
                     "sha256": next_table.sha256},
        "rightRowKey": ["id"], "leftKey": ["contractor"], "rightKey": ["party"],
        "recipientKey": ["recipient"],
    })
    profile["steps"].append(step)
    validate_profile(profile)
    result = preview_profile(profile, work, [assignments, next_table])
    assert result["blocked"] is False
    assert result["totals"]["pathCount"] == 1
    assert [o["address"] for o in result["rightOrphans"]] == ["next.csv#3"]


def test_all_duplicate_pairs_are_reported():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
        {"work_id": "W", "cost": "20", "currency": "CU"},
        {"work_id": "X", "cost": "30", "currency": "CU"},
        {"work_id": "X", "cost": "40", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
        {"assignment_id": "B", "work_id": "X", "contractor": "C"},
        {"assignment_id": "B", "work_id": "X", "contractor": "C"},
    ], version="T1")
    profile = custom_profile(work, assignments)
    result = preview_profile(profile, work, assignments)
    assert result["blocked"] is True
    grain_pairs = sorted(v["addresses"] for v in result["violations"]
                         if v["code"] == GRAIN_CONFLICT)
    assert grain_pairs == [["work.csv#2", "work.csv#3"],
                           ["work.csv#4", "work.csv#5"]]
    right_pairs = sorted(v["addresses"] for v in result["violations"]
                         if v["code"] == RIGHT_ID_CONFLICT)
    assert right_pairs == [["assignments.csv#2", "assignments.csv#3"],
                           ["assignments.csv#4", "assignments.csv#5"]]


def test_filtered_right_row_has_no_matched_sources():
    work = make_table("work.csv", ["work_id", "cost", "currency"], [
        {"work_id": "W", "cost": "10", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
        {"assignment_id": "B", "work_id": "W", "contractor": "D"},
        {"assignment_id": "X", "work_id": "X", "contractor": "C"},
    ], version="T1")
    filters = [{"side": "right", "column": "contractor", "type": "text",
                "op": "equals", "value": "C"}]
    profile = custom_profile(work, assignments, filters=filters)
    result = preview_profile(profile, work, assignments)
    assert result["sourceKeys"][0]["rightRowIds"] == ["A"]
    assert [o["address"] for o in result["rightOrphans"]] == ["assignments.csv#4"]
    by_address = {item["address"]: item for item in result["rightKeys"]}
    assert by_address["assignments.csv#3"]["excluded"] is True
    assert by_address["assignments.csv#3"]["matchedSources"] == []
    assert by_address["assignments.csv#2"]["matchedSources"] == ["work.csv#2"]


def test_right_preview_matched_sources_include_all_matching_rows_in_order():
    """A right row lists every matching source preview row (linear index preserves order)."""
    work = make_table("work.csv", ["row_id", "work_id", "cost", "currency"], [
        {"row_id": "1", "work_id": "W", "cost": "10", "currency": "CU"},
        {"row_id": "2", "work_id": "W", "cost": "20", "currency": "CU"},
        {"row_id": "3", "work_id": "X", "cost": "5", "currency": "CU"},
    ], version="T1")
    assignments = make_table("assignments.csv",
                             ["assignment_id", "work_id", "contractor"], [
        {"assignment_id": "A", "work_id": "W", "contractor": "C"},
    ], version="T1")
    profile = custom_profile(work, assignments, grain=("row_id",))
    result = preview_profile(profile, work, assignments)
    by_address = {item["address"]: item for item in result["rightKeys"]}
    assert by_address["assignments.csv#2"]["matchedSources"] == ["work.csv#2", "work.csv#3"]
