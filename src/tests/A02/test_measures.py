"""Ratio and dated direct unit conversion checks."""

from datetime import date
from decimal import Decimal

import pytest

from tectum.audit import load_csv, ps01_profile
from tectum.audit.measures import DirectRate, audit_ratio, convert_total


@pytest.mark.parametrize(("rows", "assigned", "value", "status", "blockers"), [
    ("A,1,2,CU\nB,9,10,CU\n", "Z,B,Y\n", Decimal("0.83"), "known", []),
    ("A,1,2,CU\nB,9,10,CU\n", "", Decimal("0.50"), "partial", ["UNCONFIRMED_CONTRIBUTION"]),
    ("A,1,0,CU\n", "", None, "unknown", ["ZERO_DENOMINATOR"]),
    ("A,1,2e2,CU\n", "", None, "unknown", ["INVALID_MEASURE"]),
])
def test_ratio_divides_totals_once(tmp_path, rows, assigned, value, status, blockers):
    work, right = tmp_path / "work.csv", tmp_path / "right.csv"
    work.write_text("work_id,cost,weight,currency\n" + rows, encoding="utf8")
    right.write_text("assignment_id,work_id,contractor\nY,A,X\n" + assigned, encoding="utf8")
    profile = ps01_profile(work, right)
    profile["measureKind"] = "ratio"
    result = audit_ratio(profile, load_csv(work, version="R2"), [load_csv(right, version="R2")],
                         denominator="weight")
    assert result["status"] == status and result["blockReasons"] == blockers
    assert (result["ratios"][0]["value"] if result["ratios"] else None) == value
    if status == "known":
        assert result["ratios"][0]["numerator"] == Decimal(10)
        assert result["ratios"][0]["denominator"] == Decimal(12)


def test_direct_conversion_requires_one_positive_applicable_rate_in_named_version():
    start, end = date(2026, 1, 1), date(2026, 2, 1)
    totals = {"A": Decimal("1.000000000001"), "B": Decimal("0.125")}

    def rate(factor, version="v1", target="B"):
        return DirectRate("A", target, factor, version, start, end)

    def convert(rates, day=start):
        return convert_total(totals, target="B", effective_on=day, version="v1", rates=rates)

    assert convert([rate("2.5")])["value"] == Decimal("2.6250000000025")
    assert convert([rate("2.5"), rate("3", version="v2")])["value"] == Decimal("2.6250000000025")
    for rates, day in [([rate("2.5")], end), ([rate("0")], start), ([rate("3", version="v2")], start),
                       ([rate("2.5"), rate("2.6")], start), ([rate("2.5", target="C")], start)]:
        result = convert(rates, day)
        assert result["status"] == "UNIT_CONFLICT" and result["value"] is None
        assert result["conflictingUnits"] == ["A"]
