"""AU-6 synthetic standard-rule evaluator for the legacy PS-01 STD-1 and L03 STD-2.

The evaluator is scoped to the two declarative rule shapes in the legacy
PS-01 sample: pump class rules and the motor/load cross-check.  It is a
synthetic fixture evaluator, not an approval of an EDWall Standard release.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence


class StandardRuleError(ValueError):
    """A malformed rule or document; never silently skipped."""


def _number(value: str, locator: str) -> Decimal:
    try:
        number = Decimal(value.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise StandardRuleError("NOT_NUMERIC: " + locator) from exc
    if not number.is_finite():
        raise StandardRuleError("NOT_NUMERIC: " + locator)
    return number


def _class_rule_failure(rule: Mapping[str, Any], row: Mapping[str, str]) -> str | None:
    value = row.get(rule["field"])
    if value is None or value.strip() == "":
        return "REQUIRED_VALUE_MISSING"
    if rule.get("nonempty_after_strip"):
        return None
    raw = value.strip()
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return "NOT_NUMERIC"
    if not number.is_finite():
        return "NOT_NUMERIC"
    minimum = rule.get("exclusive_minimum")
    if minimum is not None and not number > Decimal(str(minimum)):
        return "NOT_GREATER_THAN_MINIMUM"
    expected_unit = rule.get("unit")
    if expected_unit is not None and row.get("unit") != expected_unit:
        return "UNIT_MISMATCH"
    return None


def evaluate_standard(standard: Mapping[str, Any], equipment: Sequence[Mapping[str, str]],
                      loads: Sequence[Mapping[str, str]] = ()) -> dict[str, Any]:
    """Evaluate class rules and one legacy cross-check shape on raw CSV rows.

    Returns one outcome per object key (equipment entity_id / load row_id);
    an object fails if any applicable check fails.  Checks are retained with
    rule field, raw value and failure code.  No state is written.
    """
    if not isinstance(standard.get("revision"), str) or not standard["revision"]:
        raise StandardRuleError("standard revision is required")
    class_rules = standard.get("class_rules")
    if not isinstance(class_rules, list) or not class_rules:
        raise StandardRuleError("class_rules must be a non-empty list")
    outcomes: dict[str, dict[str, Any]] = {}
    for row in equipment:
        entity = row.get("entity_id")
        if not entity:
            raise StandardRuleError("equipment row without entity_id")
        if entity in outcomes:
            raise StandardRuleError("duplicate equipment entity_id: " + str(entity))
        outcomes[entity] = {"kind": row.get("kind"), "outcome": "not_applicable", "checks": []}
    for rule in class_rules:
        if not all(isinstance(rule.get(key), str) for key in ("kind", "field")):
            raise StandardRuleError("class rule needs kind and field")
        for row in equipment:
            if row.get("kind") != rule["kind"]:
                continue
            result = outcomes[row["entity_id"]]
            failure = _class_rule_failure(rule, row)
            result["checks"].append({"field": rule["field"], "value": row.get(rule["field"]),
                                     "rule": "nonempty_after_strip" if rule.get("nonempty_after_strip")
                                             else "numeric", "outcome": "fail" if failure else "pass",
                                     **({"code": failure} if failure else {})})
            if failure:
                result["outcome"] = "fail"
            elif result["outcome"] == "not_applicable":
                result["outcome"] = "pass"
    cross_checks = standard.get("cross_checks", [])
    if cross_checks:
        for load in loads:
            load_id = load.get("row_id")
            if not load_id:
                raise StandardRuleError("load row without row_id")
            if load_id in outcomes:
                raise StandardRuleError("duplicate load or equipment identifier: " + str(load_id))
            outcomes[load_id] = {"kind": "load", "outcome": "not_applicable", "checks": []}
    for check in cross_checks:
        left, right = check.get("left"), check.get("right")
        if not isinstance(left, str) or not left.startswith("loads.") or not isinstance(right, str) \
                or not right.startswith("equipment.") or check.get("compare") != ["power", "unit"] \
                or check.get("relation") != "exact_numeric_and_unit":
            raise StandardRuleError("unsupported cross-check shape")
        left_field = left.split(".", 1)[1]
        right_field = right.split(".", 1)[1]
        equipment_by_reference = defaultdict(list)
        for item in equipment:
            reference = item.get(right_field)
            if isinstance(reference, str) and reference.strip():
                equipment_by_reference[reference].append(item)
        for load in loads:
            result = outcomes[load["row_id"]]
            matches = equipment_by_reference.get(load.get(left_field), ())
            if len(matches) != 1:
                code = "REFERENCE_AMBIGUOUS" if matches else "REFERENCE_NOT_FOUND"
                result["checks"].append({"field": left_field, "value": load.get(left_field),
                                         "rule": check["relation"], "outcome": "fail", "code": code})
                result["outcome"] = "fail"
                continue
            motor = matches[0]
            if motor.get("kind") != check.get("kind"):
                result["checks"].append({"field": left_field, "value": load.get(left_field),
                                         "rule": check["relation"], "outcome": "fail", "code": "REFERENCE_KIND_MISMATCH"})
                result["outcome"] = "fail"
                continue
            failed = None
            for field in ("power", "unit"):
                lv, rv = load.get(field), motor.get(field)
                if field == "power" and lv is not None and rv is not None and lv.strip() and rv.strip():
                    try:
                        left_num, right_num = Decimal(lv.strip()), Decimal(rv.strip())
                        same = left_num.is_finite() and right_num.is_finite() and left_num == right_num
                    except InvalidOperation:
                        same = False
                else:
                    same = lv == rv
                if not same or lv is None or rv is None or not lv.strip() or not rv.strip():
                    failed = field
                    break
            c = {"field": "power" if failed else None, "value": load.get("power"),
                 "rule": check["relation"], "outcome": "fail" if failed else "pass"}
            if failed:
                c["code"] = "CROSS_CHECK_MISMATCH"
                c["mismatchField"] = failed
                result["outcome"] = "fail"
            elif result["outcome"] == "not_applicable":
                result["outcome"] = "pass"
            result["checks"].append(c)
    return {"revision": standard["revision"], "outcomes": outcomes}
