"""Local A02 ratio and explicitly dated direct unit conversion calculations."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any, Mapping, Sequence

from .contributions import _measure, audit_contributions
from .profile import ProfileError, Table


def _decimal_from_scaled(value: int, scale: int) -> Decimal:
    return Decimal((int(value < 0), tuple(int(digit) for digit in str(abs(value))), -scale))


def _rounded_fraction(value: Fraction, scale: int) -> Decimal:
    shifted = abs(value) * 10 ** scale
    integer, remainder = divmod(shifted.numerator, shifted.denominator)
    twice = 2 * remainder
    if twice > shifted.denominator or (twice == shifted.denominator and integer % 2):
        integer += 1
    return _decimal_from_scaled(-integer if value < 0 else integer, scale)


def audit_ratio(
    profile: Mapping[str, Any], source: Table, right: Sequence[Table], *, denominator: str,
    separator: str = ".", shares: Sequence[tuple[str, str]] = (),
) -> dict[str, Any]:
    """Aggregate confirmed contributions before dividing once at the declared scale."""
    if profile.get("measureKind") != "ratio" or not isinstance(denominator, str) or not denominator:
        raise ProfileError("UNSUPPORTED_CONTRIBUTION_PROFILE", "profile", "ratio requires a denominator column")
    additive = {**profile, "measureKind": "sum"}
    numerator = audit_contributions(additive, source, right, separator=separator, shares=shares)
    divisor = audit_contributions({**additive, "measure": denominator}, source, right,
                                  separator=separator, shares=shares)
    blockers = set(numerator["blockReasons"]) | set(divisor["blockReasons"])
    if numerator["blocked"] or divisor["blocked"]:
        return {"status": "unknown", "approvalBlocked": True, "blockReasons": sorted(blockers),
                "ratios": [], "numerator": numerator, "denominator": divisor}
    sums: dict[str, list[Fraction]] = {}
    pending = False
    for top, bottom in zip(numerator["contributions"], divisor["contributions"], strict=True):
        if top["distribution"] not in {"unique", "allocated"} or bottom["distribution"] not in {"unique", "allocated"}:
            pending = True
            continue
        bucket = sums.setdefault(top["unit"], [Fraction(0), Fraction(0)])
        bucket[0] += Fraction(top["source"])
        bucket[1] += Fraction(bottom["source"])
    if pending:
        blockers.add("UNCONFIRMED_CONTRIBUTION")
    ratios = []
    for unit, (top, bottom) in sorted(sums.items()):
        value = _rounded_fraction(top / bottom, profile["scale"]) if bottom else None
        if value is None:
            blockers.add("ZERO_DENOMINATOR")
        ratios.append({"unit": unit, "numerator": _decimal_from_scaled(int(top * 10**12), 12),
                       "denominator": _decimal_from_scaled(int(bottom * 10**12), 12), "value": value,
                       "status": "unknown" if value is None else "partial" if pending else "known"})
    if len(ratios) > 1:
        blockers.add("UNIT_CONFLICT")
    return {"status": "unknown" if not ratios or all(row["value"] is None for row in ratios)
            else "partial" if blockers else "known",
            "approvalBlocked": not ratios or bool(blockers), "blockReasons": sorted(blockers),
            "ratios": ratios, "numerator": numerator, "denominator": divisor}


@dataclass(frozen=True)
class DirectRate:
    source_unit: str
    target_unit: str
    factor: str
    version: str
    valid_from: date
    valid_until: date


def convert_total(
    totals: Mapping[str, Decimal], *, target: str, effective_on: date, version: str,
    rates: Sequence[DirectRate],
) -> dict[str, Any]:
    """Combine separate unit totals with direct positive rates in the named dated version."""
    if not target or not version:
        raise ValueError("target and rate version are required")
    value = Fraction(0)
    selected = []
    conflicts = []
    for unit, total in sorted(totals.items()):
        if not isinstance(total, Decimal) or not total.is_finite():
            raise ValueError("unit totals must be finite Decimal values")
        if unit == target:
            value += Fraction(total)
            continue
        matching = [rate for rate in rates if rate.source_unit == unit and rate.target_unit == target
                    and rate.version == version and rate.valid_from <= effective_on < rate.valid_until]
        if len(matching) != 1:
            conflicts.append(unit)
            continue
        rate = matching[0]
        try:
            factor = _measure(rate.factor, ".", f"{unit}/{target}")
        except ProfileError:
            conflicts.append(unit)
            continue
        if factor <= 0:
            conflicts.append(unit)
            continue
        selected.append(rate)
        value += Fraction(total) * Fraction(factor)
    # Totals and factors are terminating decimal inputs; preserve the complete result.
    scale = 0
    while value.denominator > 1 and (value * 10**scale).denominator != 1:
        scale += 1
    return {"status": "UNIT_CONFLICT" if conflicts else "KNOWN", "unit": target,
            "value": None if conflicts else _decimal_from_scaled(int(value * 10**scale), scale),
            "conflictingUnits": conflicts, "rates": selected, "effectiveOn": effective_on, "version": version}
