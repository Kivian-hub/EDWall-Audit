"""Compute single-step A02 additive contributions from a verified A01 join."""

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
import json
import re
from typing import Any, Mapping, Sequence

from .profile import ProfileError, Table, preview_profile, validate_profile

_BUCKETS = ("source", "joined", "unique", "allocated", "ambiguous", "unassigned")


def _measure(raw: Any, separator: str, address: str) -> Decimal:
    if not isinstance(raw, str) or re.fullmatch(
        rf"-?[0-9]+(?:{re.escape(separator)}[0-9]+)?", raw
    ) is None:
        raise ProfileError("INVALID_MEASURE", address, "expected an exact decimal literal")
    whole, _, fractional = raw.lstrip("-").partition(separator)
    if len(whole) > 28 or len(fractional) > 12:
        raise ProfileError("NUMERIC_LIMIT", address, "at most 28 integral and 12 fractional digits")
    return Decimal(raw.replace(separator, "."))


def _path_id(profile: Mapping[str, Any], source: list[Any], *steps: list[Any]) -> str:
    # Type tags preserve distinctions such as text "0001" versus integer 1.
    def component(value: Any) -> list[Any]:
        if isinstance(value, Decimal):
            text = format(value, "f")
            return ["decimal", (text.rstrip("0").rstrip(".") if "." in text else text) if value else "0"]
        return [type(value).__name__, value]

    return json.dumps(
        ["A02-path-1", profile["profileId"], profile["version"],
         [component(value) for value in source], [[component(value) for value in key] for key in steps]],
        ensure_ascii=False, separators=(",", ":"),
    )


def _allocate(
    measure: Decimal, paths: list[dict[str, Any]], shares: dict[str, list[str]], scale: int,
) -> Decimal | None:
    try:
        parts = []
        for path in paths:
            (raw,) = shares.get(path["pathId"], [])
            if re.fullmatch(r"(?:0|1)(?:\.[0-9]{1,12})?", raw) is None:
                return None
            share = Decimal(raw)
            if not 0 < share <= 1:
                return None
            parts.append((path, share))
        if len({path["pathId"] for path, _ in parts}) != len(parts):
            return None
        if sum((share for _, share in parts), Decimal(0)) != 1:
            return None
    except ValueError:
        return None
    quantum = Decimal(1).scaleb(-scale)
    for path, share in parts:
        exact = measure * share
        path.update(share=share, exactAmount=exact,
                    roundedAmount=exact.quantize(quantum, rounding=ROUND_HALF_EVEN))
    return measure - sum((path["roundedAmount"] for path, _ in parts), Decimal(0))


def audit_contributions(
    profile: Mapping[str, Any], source: Table, right: Sequence[Table], *, separator: str = ".",
    shares: Sequence[tuple[str, str]] = (),
) -> dict[str, Any]:
    """Attribute exact measures via A01's ordered join steps and retain each transition."""
    if separator not in (".", ","):
        raise ValueError("separator must be '.' or ','")
    validate_profile(profile)
    allocation = profile["allocation"]
    if (profile["measureKind"] != "sum"
            or allocation not in ("single", "split") or profile["rounding"] != "HALF_EVEN"
            or profile["scale"] > 12):
        raise ProfileError("UNSUPPORTED_CONTRIBUTION_PROFILE", "profile",
                           "expected sum, single or split, and HALF_EVEN with scale ≤ 12")
    if shares and allocation != "split":
        raise ProfileError("INVALID_SHARES", "shares", "explicit shares require split allocation")
    shares_by_path: dict[str, list[str]] = {}
    for path_id, share in shares:
        if not isinstance(path_id, str) or not isinstance(share, str):
            raise ProfileError("INVALID_SHARES", "shares", "path and decimal share must be text")
        shares_by_path.setdefault(path_id, []).append(share)
    preview = preview_profile(profile, source, right, trace_paths=True)
    if preview["blocked"]:
        return {"blocked": True, "blockReasons": preview["blockReasons"],
                "approvalBlocked": True, "completeTotals": False, "combinedStatus": "INVALID_INPUT",
                "contributions": [], "totals": [], "issues": preview["violations"], "preview": preview}
    step = profile["steps"][-1]
    sources = {row.index: row for row in source.rows}
    recipients = {row.index: row for row in right[-1].rows}
    events = defaultdict(list)
    final = defaultdict(list)
    for event in preview["pathEvents"]:
        events[event["sourceRow"]].append(event)
    for path in preview["finalPaths"]:
        final[path["sourceRow"]].append(path)
    totals: dict[str, dict[str, Decimal]] = {}
    contributions = []
    issues = []
    seen_paths = set()
    # Up to 40 digits of measure plus 12 digits of share, then cardinality headroom.
    with localcontext() as context:
        context.prec = 55 + len(str(len(source.rows))) + len(str(len(preview["finalPaths"])))
        for entry in preview["sourceKeys"]:
            row = sources[entry["row"]]
            measure_cell = row.cells[profile["measure"]]
            unit_cell = row.cells[profile["unitField"]]
            try:
                measure = _measure(measure_cell.raw if measure_cell.raw is not None else measure_cell.value,
                                   separator, measure_cell.address)
                unit = unit_cell.value
                if not isinstance(unit, str) or not unit.strip():
                    raise ProfileError("INVALID_UNIT", unit_cell.address, "unit is missing")
            except ProfileError as exc:
                issues.append({"code": exc.code, "address": exc.locator, "message": exc.message})
                continue
            branches = []
            terminal_paths = final[row.index]
            for path in terminal_paths:
                trail = path["trail"]
                if any(member is None for member in trail):
                    continue
                match_row = recipients[trail[-1]["row"]]
                cells = [match_row.cells[column] for column in step["recipientKey"]]
                complete = trail[-1]["recipientComplete"]
                path_id = _path_id(profile, entry["typedKey"], *(member["key"] for member in trail))
                seen_paths.add(path_id)
                key = trail[-1]["key"]
                row_id = str(key[0]) if len(key) == 1 else json.dumps(key, default=str, ensure_ascii=False)
                branches.append({"id": row_id, "pathId": path_id, "address": match_row.address,
                                 "complete": complete, "trail": trail,
                                 "recipientAddresses": [cell.address for cell in cells]})
            complete_count = sum(branch["complete"] for branch in branches)
            incoming_events = events[row.index]
            lost = any(event["dropReason"] is not None for event in incoming_events)
            within_bounds = all(event["withinBounds"] for event in incoming_events)
            output_count = len(terminal_paths)
            empty = output_count - len(branches)
            remainder = None
            if not complete_count:
                state = "unassigned"
            elif complete_count != output_count or lost or not within_bounds:
                state = "ambiguous"
            elif allocation == "split":
                remainder = _allocate(measure, branches, shares_by_path, profile["scale"])
                state = "allocated" if remainder is not None else "ambiguous"
                if remainder is None:
                    issues.append({"code": "INVALID_SHARES", "address": row.address,
                                   "message": "explicit shares must cover each complete path once and sum to one"})
            elif len(branches) != 1:
                state = "ambiguous"
            else:
                state = "unique"
            joined = measure * output_count
            bucket = totals.setdefault(unit, dict.fromkeys(_BUCKETS, Decimal(0)))
            bucket["source"] += measure
            bucket["joined"] += joined
            bucket[state] += measure
            contributions.append({
                "key": entry["typedKey"], "address": row.address,
                "measureAddress": measure_cell.address, "unitAddress": unit_cell.address,
                "source": measure, "unit": unit, "joined": joined, "distribution": state,
                "matches": len(branches), "pathCount": output_count, "emptySubstitutions": empty,
                "withinBounds": within_bounds, "paths": branches, "roundingRemainder": remainder,
                "pathJournal": [{**event, "joined": measure * event["outputPaths"]} for event in incoming_events],
            })
    if set(shares_by_path) - seen_paths:
        issues.append({"code": "INVALID_SHARES", "address": "shares", "message": "unknown path ID"})
    incomplete = any(issue["code"] != "INVALID_SHARES" for issue in issues)
    unresolved = any(row["distribution"] in {"ambiguous", "unassigned"} for row in contributions)
    return {
        "blocked": bool(issues),
        "blockReasons": sorted({issue["code"] for issue in issues}),
        "approvalBlocked": bool(issues) or unresolved or len(totals) != 1,
        "completeTotals": not incomplete,
        "combinedStatus": "UNIT_CONFLICT" if len(totals) > 1 else "INVALID_INPUT" if incomplete else "SINGLE_UNIT" if totals else "EMPTY",
        "totals": [{"unit": unit, **bucket} for unit, bucket in sorted(totals.items())],
        "contributions": contributions,
        "issues": issues,
        "preview": preview,
    }


def single_step_contributions(
    profile: Mapping[str, Any], source: Table, right: Table, *, separator: str = ".",
    shares: Sequence[tuple[str, str]] = (),
) -> dict[str, Any]:
    """Convenience entry point for the one-step case."""
    return audit_contributions(profile, source, [right], separator=separator, shares=shares)
