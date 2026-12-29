"""A01 tests: Audit profile, keys, addresses and preview violations."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from tectum.audit import (
    EMPTY_KEY,
    GRAIN_CONFLICT,
    KEY_TYPE,
    LEADING_ZERO_LOST,
    MIXED_SCRIPT_TAG,
    ProfileError,
    RIGHT_ID_CONFLICT,
    RIGHT_ORPHAN,
    derive_profile,
    load_csv,
    make_table,
    preview_profile,
    ps01_profile,
    validate_profile,
)
from tectum.contracts.validation import LOGICAL, validate

SOURCE = Path(__file__).resolve().parents[3] / "tests/fixtures/audit-v1"
INPUT = SOURCE / "contracts" / "input" / "data"
RECON_R2 = SOURCE / "contracts" / "wire" / "reconciliation-R2" / "data" / "payload.json"


def custom_profile(source: "object", right: "object", *, grain=("work_id",),
                   left=("work_id",), right_keys=("work_id",),
                   key_types=(("text", "text"),), join="inner",
                   min_matches=1, max_matches=1, filters=(), version="1.0.0",
                   row_key=("assignment_id",), profile_id="PS-01"):
    return {
        "profileId": profile_id,
        "version": version,
        "sourceRef": {"path": source.name, "address": source.name,
                      "version": source.version or "T1", "sha256": source.sha256},
        "grain": list(grain),
        "measure": "cost",
        "unitField": "currency",
        "measureKind": "sum",
        "steps": [{
            "rightRef": {"path": right.name, "address": right.name,
                         "version": right.version or "T1", "sha256": right.sha256},
            "rightRowKey": list(row_key),
            "leftKey": list(left),
            "rightKey": list(right_keys),
            "keyTypes": [{"left": a, "right": b} for a, b in key_types],
            "join": join,
            "minMatches": min_matches,
            "maxMatches": max_matches,
            "filters": list(filters),
            "recipientKey": ["contractor"],
        }],
        "allocation": "single",
        "scale": 2,
        "rounding": "HALF_EVEN",
    }


def codes(result):
    return [item["code"] for item in result["violations"]]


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
