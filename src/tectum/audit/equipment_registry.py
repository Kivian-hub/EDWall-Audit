"""AU-6 first registry slice: stable equipment positions and source observation ledger.

This module is deliberately narrow: it derives positions from an accepted
SourceRegistry row projection and keeps every raw field value with its locator.
It does not yet implement instances, hierarchy, documents as objects,
relationships, lifecycle replacements or rule evaluation.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from typing import Any, Iterable, Mapping, Sequence


SCHEMA = "audit-equipment-registry-1"
TABLE = "equipment"


def stable_position_id(table_id: str, key: Sequence[str]) -> str:
    """Deterministic ID from the exact source key, never from row position."""
    if not isinstance(table_id, str) or not table_id:
        raise ValueError("table id must be non-empty text")
    values = list(key)
    if not values or any(not isinstance(value, str) or not value for value in values):
        raise ValueError("key must be non-empty text values")
    canonical = json.dumps([table_id, values], ensure_ascii=False, separators=(",", ":"))
    return "pos-" + sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _cell_observation(position_id: str, delivery: int, revision: str,
                      row: Mapping[str, Any], cell: Mapping[str, Any]) -> dict[str, Any]:
    evidence = dict(row["evidence"])
    evidence["address"] = cell["address"]
    suffix = cell["address"].partition("#")[2]
    path = row["evidence"]["path"]
    locator = path + "#" + suffix if suffix else path
    return {
        "positionId": position_id, "delivery": delivery, "revision": revision,
        "field": cell["column"], "raw": cell["raw"], "state": "present",
        "locator": locator, "originalRevision": row["evidence"]["originalRevision"],
        "path": path, "fileSha256": row["evidence"]["sha256"],
        "originalDescriptorSha256": row["evidence"]["originalDescriptorSha256"],
        "evidence": evidence,
    }


def _observation_brief(observation: Mapping[str, Any]) -> dict[str, Any]:
    return {key: observation[key] for key in
            ("field", "raw", "locator", "originalRevision", "path", "delivery", "revision")}


def build_equipment_registry_from_views(views: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build stable positions, all raw observations and R1→R2 change events.

    A view is a delivery record with ``delivery``, ``revision``, ``mode`` and
    the SourceRegistry ``rows`` result. The function accepts row order in any
    order; identity comes only from the row key.
    """
    ordered = sorted(views, key=lambda view: view["delivery"])
    if not ordered or len({view["delivery"] for view in ordered}) != len(ordered):
        raise ValueError("delivery ids must be unique and non-empty")
    # Position keys are local to a stream. Never interpret another supplier,
    # project or site as a later revision of these positions.
    if any(view.get("stream") != ordered[0].get("stream") for view in ordered[1:]):
        raise ValueError("STREAM_MISMATCH")
    snapshots: dict[int, dict[str, dict[str, Any]]] = {}
    observations: list[dict[str, Any]] = []
    absences: list[dict[str, Any]] = []

    for view in ordered:
        delivery = view["delivery"]
        revision = view["revision"]
        current: dict[str, dict[str, Any]] = {}
        for table in view["rows"]["tables"]:
            if table["id"] != TABLE:
                continue
            for row in table["rows"]:
                position_id = stable_position_id(TABLE, row["key"])
                if position_id in current:
                    raise ValueError("DUPLICATE_POSITION_KEY")
                fields: dict[str, dict[str, Any]] = {}
                for cell in row["cells"]:
                    observation = _cell_observation(position_id, delivery, revision, row, cell)
                    if cell["column"] in fields:
                        raise ValueError("DUPLICATE_FIELD")
                    fields[cell["column"]] = observation
                    observations.append(observation)
                current[position_id] = {"id": position_id, "key": list(row["key"]),
                                        "fields": fields, "evidence": dict(row["evidence"])}
        snapshots[delivery] = current
        for change in view["rows"].get("changes", []):
            if change.get("id", TABLE) != TABLE or change["state"] != "absent_pending_review":
                continue
            position_id = stable_position_id(TABLE, change["key"])
            absences.append({"positionId": position_id, "delivery": delivery,
                             "revision": revision, "state": "absent_pending_review",
                             "key": list(change["key"]), "previous": change.get("previous"),
                             "evidence": change.get("evidence")})

    observations.sort(key=lambda item: (item["delivery"], item["positionId"], item["field"]))
    absences.sort(key=lambda item: (item["delivery"], item["positionId"]))

    # Apply only when all supplied views are consecutive relevant deliveries.
    absence_by_delivery: dict[int, set[str]] = defaultdict(set)
    for absence in absences:
        absence_by_delivery[absence["delivery"]].add(absence["positionId"])
    events: list[dict[str, Any]] = []
    delivery_ids = [view["delivery"] for view in ordered]
    for index in range(1, len(ordered)):
        before_id, after_id = delivery_ids[index - 1], delivery_ids[index]
        before, after = snapshots[before_id], snapshots[after_id]
        if set(before) - set(after) != absence_by_delivery.get(after_id, set()):
            raise ValueError("ABSENCE_MISMATCH")
        for position_id in sorted(set(after) - set(before)):
            first_obs = next(iter(after[position_id]["fields"].values()), None)
            events.append({"type": "added", "positionId": position_id,
                           "key": after[position_id]["key"], "delivery": after_id,
                           "revision": ordered[index]["revision"],
                           "after": _observation_brief(first_obs) if first_obs else None})
        for position_id in sorted(set(before) - set(after)):
            previous = next((item for item in reversed(absences)
                             if item["delivery"] == after_id and item["positionId"] == position_id), None)
            events.append({"type": "absent_pending_review", "positionId": position_id,
                           "key": before[position_id]["key"], "delivery": after_id,
                           "revision": ordered[index]["revision"],
                           "previous": previous["previous"] if previous else None})
        for position_id in sorted(set(before) & set(after)):
            old, new = before[position_id]["fields"], after[position_id]["fields"]
            for field in sorted(old.keys() | new.keys()):
                if field not in old:
                    kind = "field_added"
                elif field not in new:
                    kind = "field_removed"
                elif old[field]["raw"] != new[field]["raw"]:
                    kind = "value_changed"
                else:
                    continue
                events.append({"type": kind, "positionId": position_id,
                               "key": after[position_id]["key"], "field": field,
                               "delivery": after_id, "revision": ordered[index]["revision"],
                               "before": _observation_brief(old[field]) if field in old else None,
                               "after": _observation_brief(new[field]) if field in new else None})

    all_ids = sorted({position for snapshot in snapshots.values() for position in snapshot})
    positions: list[dict[str, Any]] = []
    for position_id in all_ids:
        seen = [delivery for delivery in delivery_ids if position_id in snapshots[delivery]]
        latest = ordered[-1]["delivery"]
        present = [delivery for delivery in seen if position_id in snapshots[delivery]]
        # lastSeen includes an earlier delivery only; absence stays in history.
        last_seen = max(present) if present else None
        last_fields = snapshots[last_seen][position_id]["fields"] if last_seen is not None else {}
        positions.append({
            "id": position_id, "table": TABLE,
            "key": next(iter(snapshots[delivery][position_id]["key"] for delivery in seen)),
            "state": "present" if position_id in snapshots[latest] else "absent_pending_review",
            "firstDelivery": min(seen), "lastSeenDelivery": last_seen,
            "current": ({field: _observation_brief(obs) for field, obs in sorted(last_fields.items())}
                        if position_id in snapshots[latest] else None),
            "lastKnown": {field: _observation_brief(obs) for field, obs in sorted(last_fields.items())},
        })
    positions.sort(key=lambda item: item["key"])

    documents: dict[tuple[str, str, str], dict[str, Any]] = {}
    for obs in observations:
        key = (obs["path"], obs["fileSha256"], obs["originalRevision"])
        documents[key] = {"path": obs["path"], "sha256": obs["fileSha256"],
                          "originalRevision": obs["originalRevision"]}
    first = ordered[0]
    supplier = (first.get("stream") or {}).get("supplier", "unspecified")
    latest_claims = [
        {"positionId": position_id, "field": field, "raw": obs["raw"],
         "source": supplier, "locator": obs["locator"]}
        for position_id, item in snapshots[ordered[-1]["delivery"]].items()
        for field, obs in item["fields"].items()
    ]
    return {
        "schema": SCHEMA, "stream": first.get("stream"), "table": TABLE,
        "deliveries": [{"id": view["delivery"], "revision": view["revision"],
                        "mode": view.get("mode")} for view in ordered],
        "positions": positions, "observations": observations, "absences": absences,
        "events": events, "sourceConflicts": find_source_conflicts(latest_claims),
        "documents": [documents[key] for key in sorted(documents)],
    }


def build_equipment_registry(source_registry: Any, delivery_ids: Sequence[int]) -> dict[str, Any]:
    """Convenience wrapper: read accepted source deliveries and build the slice."""
    views = []
    for delivery in delivery_ids:
        receipt = source_registry.receipt(delivery)
        views.append({"delivery": delivery, "revision": receipt["revision"],
                      "mode": receipt["mode"], "stream": receipt["stream"],
                      "rows": source_registry.rows(delivery)})
    return build_equipment_registry_from_views(views)


def _comparison_key(claim):
    """Keep identifiers exact. Only declared decimals allow numeric coercion."""
    raw = claim["raw"]
    kind = claim.get("valueType", "text")
    unit = claim.get("unit")
    if unit is not None and not isinstance(unit, str):
        raise ValueError("INVALID_COMPARISON_UNIT")
    if type(raw) not in (str, int, float, Decimal):
        raise ValueError("INVALID_COMPARISON_VALUE")
    if kind == "text":
        return kind, unit, str(raw)
    if kind != "decimal":
        raise ValueError("INVALID_COMPARISON_TYPE")
    try:
        number = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError("INVALID_COMPARISON_NUMBER") from exc
    if not number.is_finite():
        raise ValueError("INVALID_COMPARISON_NUMBER")
    return kind, unit, number


def find_source_conflicts(claims: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Group current claims by position+field and report differing raw values.

    Claims use {positionId, field, raw, source, locator}, optionally valueType
    ("text" or "decimal") and unit. Different units require explicit review.
    Preserve original values, even when their comparison keys match. This is an explicit
    conflict boundary, not an automatic resolution. A sequential R1→R2 change
    is not a conflict (it is a revision event in the registry).
    """
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for claim in claims:
        grouped[(claim["positionId"], claim["field"])].append(claim)
    conflicts = []
    for (position_id, field), entries in sorted(grouped.items()):
        values = {_comparison_key(entry) for entry in entries}
        if len(values) > 1:
            conflicts.append({
                "positionId": position_id, "field": field,
                "values": [{key: entry[key] for key in ("raw", "source", "locator", "valueType", "unit")
                            if key in entry}
                           for entry in sorted(entries, key=lambda item: (
                               str(item["raw"]), item["source"], item["locator"]))],
                "state": "unresolved",
            })
    return conflicts


__all__ = ["SCHEMA", "TABLE", "stable_position_id", "build_equipment_registry",
           "build_equipment_registry_from_views", "find_source_conflicts"]
