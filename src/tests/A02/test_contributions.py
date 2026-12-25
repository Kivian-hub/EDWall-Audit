"""A02 arithmetic and provenance on legacy R2 and independent synthetic rows."""

from decimal import Decimal
from pathlib import Path

import pytest

from tectum.audit import file_reference, load_csv, ps01_profile
from tectum.audit.contributions import audit_contributions, single_step_contributions

INPUT = Path(__file__).resolve().parents[3] / "legacy/impact-1.2/Tectum-Impact-1.2/contracts/input/data"


def calculate(work, assignments, *, join="inner", separator="."):
    profile = ps01_profile(work, assignments)
    profile["steps"][0]["join"] = join
    return single_step_contributions(
        profile, load_csv(work, version="R2"), load_csv(assignments, version="R2"),
        separator=separator,
    )


def test_r2_equivalent_totals_do_not_hide_ambiguous_and_unassigned_rows():
    result = calculate(INPUT / "work.csv", INPUT / "assignments.csv")
    assert not result["blocked"]
    assert result["approvalBlocked"]
    assert result["totals"] == [{
        "unit": "CU", "source": Decimal(323), "joined": Decimal(323),
        "unique": Decimal(253), "allocated": Decimal(0), "ambiguous": Decimal(35),
        "unassigned": Decimal(35),
    }]
    rows = {row["key"][0]: row for row in result["contributions"]}
    assert rows["W-03"]["measureAddress"] == "work.csv#B4"
    assert [path["address"] for path in rows["W-03"]["paths"]] == ["assignments.csv#4", "assignments.csv#5"]
    assert rows["W-04"]["pathCount"] == 0


def test_unit_totals_are_exact_and_invariant_under_row_order(tmp_path):
    work, assignments = tmp_path / "work.csv", tmp_path / "assignments.csv"
    work_header = "work_id,cost,currency\n"
    assignment_header = "assignment_id,work_id,contractor\n"
    rows = [
        '0001,"9999999999999999999999999999,999999999999",CU\n',
        '1,"0,000000000001",CU\n',
        '2,"-1,25",USD\n',
    ]
    matches = ["A,0001,X\n", "B,1,Y\n", "C,2,Z\n"]
    work.write_text(work_header + "".join(rows), encoding="utf8")
    assignments.write_text(assignment_header + "".join(matches), encoding="utf8")
    original = calculate(work, assignments, separator=",")
    work.write_text(work_header + "".join(reversed(rows)), encoding="utf8")
    assignments.write_text(assignment_header + "".join(reversed(matches)), encoding="utf8")
    repeated = calculate(work, assignments, separator=",")
    assert not original["blocked"] and original["combinedStatus"] == "UNIT_CONFLICT"
    assert original["approvalBlocked"] and repeated["totals"] == original["totals"]
    assert [row["source"] for row in original["totals"]] == [
        Decimal("10000000000000000000000000000"), Decimal("-1.25"),
    ]


@pytest.mark.parametrize(("bad", "code"), [
    ("", "INVALID_MEASURE"), ("2e4", "INVALID_MEASURE"), ("2.", "INVALID_MEASURE"),
    (" 2", "INVALID_MEASURE"), ("0.0000000000001", "NUMERIC_LIMIT"),
])
def test_bad_measure_prevents_complete_total(tmp_path, bad, code):
    work, assignments = tmp_path / "work.csv", tmp_path / "assignments.csv"
    work.write_text(f"work_id,cost,currency\nW-01,{bad},CU\n", encoding="utf8")
    assignments.write_text("assignment_id,work_id,contractor\nA,W-01,X\n", encoding="utf8")
    result = calculate(work, assignments)
    assert result["blocked"] and not result["completeTotals"]
    assert result["approvalBlocked"] and result["blockReasons"] == [code]
    assert result["issues"][0]["address"] == "work.csv#B2"


def test_left_join_retains_empty_path_in_joined_total_but_not_assignment():
    result = calculate(INPUT / "work.csv", INPUT / "assignments.csv", join="left")
    row = next(row for row in result["contributions"] if row["key"] == ["W-04"])
    assert row["distribution"] == "unassigned" and row["matches"] == 0
    assert row["emptySubstitutions"] == row["pathCount"] == 1
    assert row["source"] == row["joined"] == Decimal(35)


def split_case(tmp_path, *, cost="0.03"):
    work, assignments = tmp_path / "work.csv", tmp_path / "assignments.csv"
    work.write_text(f"work_id,cost,currency\n0001,{cost},CU\n", encoding="utf8")
    assignments.write_text("assignment_id,work_id,contractor\n0007,0001,R\n7,0001,R\n", encoding="utf8")

    def calculate_split(shares=(), max_matches=2):
        profile = ps01_profile(work, assignments)
        profile.update(allocation="split")
        profile["steps"][0]["maxMatches"] = max_matches
        return single_step_contributions(
            profile, load_csv(work, version="R2"), load_csv(assignments, version="R2"), shares=shares,
        )

    keys = {p["id"]: p["pathId"] for p in calculate_split()["contributions"][0]["paths"]}
    return calculate_split, keys, assignments


@pytest.mark.parametrize(("cost", "rounded", "residual"), [
    ("0.01", "0.00", "0.01"), ("0.03", "0.02", "-0.01"), ("-0.03", "-0.02", "0.01"),
])
def test_explicit_split_rounds_half_even_and_tracks_residual(tmp_path, cost, rounded, residual):
    run, keys, assignments = split_case(tmp_path, cost=cost)
    assert keys["0007"] != keys["7"]
    shares = [(path, "0.5") for path in keys.values()]
    result = run(shares)
    row = result["contributions"][0]
    assert not result["approvalBlocked"] and row["distribution"] == "allocated"
    assert [p["roundedAmount"] for p in row["paths"]] == [Decimal(rounded)] * 2
    assert row["roundingRemainder"] == Decimal(residual)
    assert sum(p["roundedAmount"] for p in row["paths"]) + row["roundingRemainder"] == Decimal(cost)
    assert result["totals"][0]["allocated"] == Decimal(cost)
    header, first, second = assignments.read_text(encoding="utf8").splitlines()
    assignments.write_text("\n".join([header, second, first]) + "\n", encoding="utf8")
    repeated = run(shares)
    assert repeated["totals"] == result["totals"]
    assert {p["id"]: p["pathId"] for p in repeated["contributions"][0]["paths"]} == keys


@pytest.mark.parametrize(("first", "second"), [("0", "1"), ("0.2", "0.7"), ("1.1", "0.1"), ("1e-1", "0.9")])
def test_invalid_shares_remain_ambiguous(tmp_path, first, second):
    run, keys, _ = split_case(tmp_path)
    result = run([(keys["0007"], first), (keys["7"], second)])
    assert result["approvalBlocked"] and result["completeTotals"]
    assert result["blockReasons"] == ["INVALID_SHARES"]
    assert result["contributions"][0]["distribution"] == "ambiguous"
    assert result["totals"][0]["ambiguous"] == Decimal("0.03")


def test_missing_repeated_unknown_paths_and_multiplicity(tmp_path):
    run, keys, _ = split_case(tmp_path)
    a, b = keys.values()
    for shares in ([(a, "1")], [(a, "0.4"), (a, "0.1"), (b, "0.5")],
                   [(a, "0.5"), (b, "0.5"), ("unknown", "0.1")]):
        result = run(shares)
        assert result["approvalBlocked"] and "INVALID_SHARES" in result["blockReasons"]
    out_of_bounds = run([(a, "0.5"), (b, "0.5")], max_matches=1)
    assert out_of_bounds["approvalBlocked"]
    assert out_of_bounds["contributions"][0]["distribution"] == "ambiguous"


@pytest.mark.parametrize(("join", "expected_paths", "expected_naive"), [
    ("inner", 1, "10"), ("left", 2, "20"),
])
def test_multistep_one_surviving_recipient_is_ambiguous_after_branch_loss(
    tmp_path, join, expected_paths, expected_naive
):
    work, assignments, recipients = [tmp_path / name for name in ("work.csv", "assign.csv", "recipients.csv")]
    work.write_text("work_id,cost,currency\nW,10,CU\n", encoding="utf8")
    assignments.write_text("assignment_id,work_id,contractor\nA,W,C1\nB,W,C2\n", encoding="utf8")
    recipients.write_text("recipient_id,contractor,recipient\nD,C1,Owner\nE,C3,Orphan\n", encoding="utf8")
    profile = ps01_profile(work, assignments)
    profile["steps"][0]["maxMatches"] = 2
    profile["steps"].append({
        **profile["steps"][0], "rightRef": file_reference(recipients, version="R2"),
        "rightRowKey": ["recipient_id"], "leftKey": ["contractor"], "rightKey": ["contractor"],
        "recipientKey": ["recipient"], "join": join, "maxMatches": 1,
    })
    result = audit_contributions(profile, load_csv(work, version="R2"),
                                 [load_csv(path, version="R2") for path in (assignments, recipients)])
    row, = result["contributions"]
    assert (row["distribution"], row["pathCount"], row["joined"]) == ("ambiguous", expected_paths, Decimal(expected_naive))
    assert not row["withinBounds"] and result["approvalBlocked"]
    assert [event["outputPaths"] for event in row["pathJournal"]] == [2, 1, expected_paths - 1]
    assert row["pathJournal"][2]["incoming"][0]["key"] == ["B"]
    assert [part["address"] for part in row["paths"][0]["trail"]] == ["assign.csv#2", "recipients.csv#2"]
    assert [orphan["address"] for orphan in result["preview"]["rightOrphans"]] == ["recipients.csv#3"]


def test_two_paths_to_same_final_row_have_distinct_split_ids(tmp_path):
    work, assignments, recipients = [tmp_path / name for name in ("work.csv", "assign.csv", "recipients.csv")]
    work.write_text("work_id,cost,currency\nW,10,CU\n", encoding="utf8")
    assignments.write_text("assignment_id,work_id,contractor\nA,W,C\nB,W,C\n", encoding="utf8")
    recipients.write_text("recipient_id,contractor,recipient\nD,C,Owner\n", encoding="utf8")

    def calculate_split(shares=()):
        profile = ps01_profile(work, assignments)
        profile["allocation"] = "split"
        profile["steps"][0]["maxMatches"] = 2
        profile["steps"].append({
            **profile["steps"][0], "rightRef": file_reference(recipients, version="R2"),
            "rightRowKey": ["recipient_id"], "leftKey": ["contractor"], "rightKey": ["contractor"],
            "recipientKey": ["recipient"], "maxMatches": 1,
        })
        return audit_contributions(profile, load_csv(work, version="R2"),
                                   [load_csv(path, version="R2") for path in (assignments, recipients)],
                                   shares=shares)

    a, b = calculate_split()["contributions"][0]["paths"]
    assert a["id"] == b["id"] == "D" and a["pathId"] != b["pathId"]
    assigned = calculate_split([(a["pathId"], "0.25"), (b["pathId"], "0.75")])
    row, = assigned["contributions"]
    assert not assigned["approvalBlocked"] and row["distribution"] == "allocated"
    assert [path["roundedAmount"] for path in row["paths"]] == [Decimal("2.50"), Decimal("7.50")]
