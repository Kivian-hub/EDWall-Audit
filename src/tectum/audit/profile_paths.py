"""Trace one-to-many joins, empty substitutions, reverse matches and orphans."""
from __future__ import annotations

from typing import Any

from .profile_tables import EMPTY_KEY, KEY_TYPE, KeyResult, RIGHT_ORPHAN, Row
from .profile_types import _evaluate_key, _format_row_id, _grain_kinds


def trace_joins(profile, step_states, grain_keys_by_row, source_join_keys, trace_paths, notes):
    grain_columns = profile["grain"]
    grain_kinds = _grain_kinds(profile, grain_columns)
    source_preview: list[dict[str, Any]] = []
    # First-step match preview and path expansion across steps.
    paths: list[dict[str, Any]] = []
    path_events: list[dict[str, Any]] = []

    def expand(target, source_row, incoming, index, matches, *, empty=False, drop_reason="no_match"):
        step = profile["steps"][index]
        count = len(matches)
        limit = step["maxMatches"]
        within = count >= step["minMatches"] and (limit is None or count <= limit)
        trail = incoming.get("trail", ())
        if trace_paths:
            path_events.append({
                "sourceRow": source_row.index, "step": index + 1, "incoming": list(trail),
                "matches": count, "outputPaths": count + int(empty), "emptySubstitutions": int(empty),
                "withinBounds": within, "rightAddresses": [row.address for row in matches],
                "dropReason": None if matches or empty else drop_reason,
            })
        for right_row in matches or ([None] if empty else []):
            outgoing = {"source": source_row, "left": right_row, "right": right_row}
            if trace_paths:
                member = None
                if right_row is not None:
                    kinds = dict(zip(step["rightKey"], [t["right"] for t in step["keyTypes"]]))
                    row_key = _evaluate_key(
                        right_row, right_row.cells, step["rightRowKey"],
                        [kinds.get(column, "text") for column in step["rightRowKey"]],
                        side="right", table_name=step_states[index]["table"].name,
                    )
                    member = {"row": right_row.index, "address": right_row.address, "key": list(row_key.typed)}
                    if index + 1 == len(step_states):
                        recipient = _evaluate_key(
                            right_row, right_row.cells, step["recipientKey"],
                            [kinds.get(column, "text") for column in step["recipientKey"]],
                            side="right", table_name=step_states[index]["table"].name,
                        )
                        member["recipientComplete"] = recipient.key is not None
                outgoing["trail"] = (*trail, member)
                outgoing["withinBounds"] = within and incoming.get("withinBounds", True)
            target.append(outgoing)

    first_step_state = step_states[0]
    first_step = profile["steps"][0]
    source_rows_for_join = list(first_step_state["left_kept"])

    for row in source_rows_for_join:
        join_result = source_join_keys.get(row.index)
        matches: list[Row] = []
        if join_result and join_result.key is not None and not first_step_state["type_error"]:
            matches = list(first_step_state["right_index"].get(join_result.key, []))
        min_m = first_step["minMatches"]
        max_m = first_step["maxMatches"]
        if max_m is None:
            within = len(matches) >= min_m
            status = "within" if within else "below"
        elif len(matches) < min_m:
            within = False
            status = "below"
        elif len(matches) > max_m:
            within = False
            status = "above"
        else:
            within = True
            status = "within"
        row_ids = []
        for right_row in matches:
            rk = _evaluate_key(right_row, right_row.cells, first_step["rightRowKey"],
                               [dict(zip(first_step["rightKey"], [t["right"] for t in first_step["keyTypes"]])).get(c, "text")
                                for c in first_step["rightRowKey"]],
                               side="right", table_name=first_step_state["table"].name)
            row_ids.append(_format_row_id(rk))
        source_preview.append({
            "row": row.index,
            "address": row.address,
            "cellAddresses": [row.cells[c].address for c in grain_columns if c in row.cells],
            "key": [{"column": c, "value": row.cells[c].value if c in row.cells else None,
                     "type": k, "address": row.cells[c].address if c in row.cells else row.address}
                    for c, k in zip(grain_columns, grain_kinds)],
            "typedKey": list(grain_keys_by_row[row.index].typed) if row.index in grain_keys_by_row else [],
            "display": list(grain_keys_by_row[row.index].display) if row.index in grain_keys_by_row else [],
            "matches": len(matches),
            "rightRowIds": row_ids,
            "rightAddresses": [r.address for r in matches],
            "matchesWithAddresses": [
                {"address": r.address, "row": r.index} for r in matches
            ],
            "minMatches": min_m,
            "maxMatches": max_m,
            "withinBounds": within,
            "multiplicity": status,
        })
        empty = not matches and first_step["join"] == "left" and not (join_result and join_result.type_error)
        expand(paths, row, {}, 0, matches, empty=empty)
    if first_step_state["type_error"]:
        paths = []

    paths, right_orphans = _follow_paths(profile, step_states, paths, expand, notes)
    return source_preview, paths, path_events, right_orphans


def _follow_paths(profile, step_states, paths, expand, notes):
    right_orphans: list[dict[str, Any]] = []
    for step_state in step_states:
        step_index = step_state["step"]
        step = profile["steps"][step_index]
        # Step zero has already been expanded into paths by trace_joins.
        if step_index:
            # For later steps, evaluate the join key on the left (previous right) rows.
            left_kinds = [t["left"] for t in step["keyTypes"]]
            left_table = step_state["left_table"]
            left_results: dict[str, KeyResult] = {}
            for path in paths:
                left_row = path.get("left")
                if left_row is None or left_row.address in left_results:
                    continue
                left_result = _evaluate_key(left_row, left_row.cells, step["leftKey"],
                                            left_kinds, side="left",
                                            table_name=left_table.name)
                left_results[left_row.address] = left_result
                for cell in left_result.empty_cells:
                    notes.add_issue({"code": EMPTY_KEY, "reason": "empty join component",
                                     "side": "left", "table": left_table.name,
                                     "column": cell["column"], "component": cell["component"],
                                     "address": cell["address"], "addresses": [cell["address"]],
                                     "row": left_row.index, "step": step_index,
                                     "message": "empty or whitespace-only join component"})
                for cell in left_result.type_cells:
                    notes.add_issue({"code": KEY_TYPE, **cell, "step": step_index,
                                     "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
                    step_state["type_error"] = True
                    notes.block(KEY_TYPE)
            if step_state["type_error"]:
                paths = []
                continue
            left_kept_addresses = step_state["left_kept_addresses"]
            new_paths: list[dict[str, Any]] = []
            for path in paths:
                left_row = path.get("left")
                if left_row is None:
                    left_filters = [flt for flt in step.get("filters", []) if flt.get("side") == "left"]
                    left_columns = step_state["left_table"].columns
                    passes = all(flt.get("op") == "empty" and flt.get("column") in left_columns
                                 for flt in left_filters)
                    expand(new_paths, path["source"], path, step_index, [],
                           empty=passes and step["join"] == "left",
                           drop_reason="no_match" if passes else "left_filter")
                    continue
                if left_row.address not in left_kept_addresses:
                    expand(new_paths, path["source"], path, step_index, [], drop_reason="left_filter")
                    continue
                left_result = left_results[left_row.address]
                matches = []
                if left_result.key is not None and not left_result.empty and not left_result.type_error:
                    matches = list(step_state["right_index"].get(left_result.key, []))
                expand(new_paths, path["source"], path, step_index, matches,
                       empty=not matches and step["join"] == "left")
            paths = new_paths
        if not step_state["type_error"]:
            right_orphans.extend(_orphans(step_state, step, paths))

    return paths, right_orphans


def _orphans(step_state, step, paths):
    """Preserve the original right-row order and typed key evidence."""
    table = step_state["table"]
    step_index = step_state["step"]
    matched = {p["right"].address for p in paths if p.get("right") is not None}
    kinds = [t["right"] for t in step["keyTypes"]]
    target = "path" if step_index else "source record"
    for row in step_state["right_valid_rows"].values():
        if row.address in matched:
            continue
        key = _evaluate_key(row, row.cells, step["rightKey"], kinds, side="right", table_name=table.name)
        yield {
            "code": RIGHT_ORPHAN, "side": "right", "table": table.name,
            "address": row.address, "row": row.index,
            "addresses": [row.address], "step": step_index,
            "key": [{"column": c, "value": row.cells[c].value if c in row.cells else None,
                     "type": k, "address": row.cells[c].address if c in row.cells else row.address}
                    for c, k in zip(step["rightKey"], kinds)],
            "display": list(key.display),
            "message": f"right row has no matching {target}; no contribution",
        }


def reverse_matches(profile, step_states, source_preview, source_join_keys):
    first_step_state = step_states[0]
    first_step = profile["steps"][0]
    # Right-key preview list (one entry per right row with original addresses).
    right_preview: list[dict[str, Any]] = []
    step0_table = step_states[0]["table"]
    first_types = [t["right"] for t in first_step["keyTypes"]]
    first_row_key_kinds = [dict(zip(first_step["rightKey"], first_types)).get(c, "text")
                           for c in first_step["rightRowKey"]]
    step0_excluded_right = {
        ex["address"] for ex in step_states[0].get("excluded", [])
        if ex.get("side") == "right"
    }
    step0_kept_right = {
        r.address for rows in step_states[0]["right_index"].values() for r in rows
    }
    # Index left previews by typed join key once (order-preserving) instead of
    # rescanning every source row for every right row (quadratic at 100k rows).
    source_matches_by_key: dict[tuple, list[str]] = {}
    for item in source_preview:
        sr = source_join_keys.get(item["row"])
        if sr is not None and sr.key is not None:
            source_matches_by_key.setdefault(sr.key, []).append(item["address"])
    for row in step0_table.rows:
        join_result = _evaluate_key(row, row.cells, first_step["rightKey"], first_types,
                                    side="right", table_name=step0_table.name)
        row_key = _evaluate_key(row, row.cells, first_step["rightRowKey"], first_row_key_kinds,
                                side="right", table_name=step0_table.name)
        excluded = row.address in step0_excluded_right
        matched_sources: list[str] = []
        if (join_result.key is not None and not excluded
                and not first_step_state["type_error"]
                and row.address in step0_kept_right):
            matched_sources.extend(source_matches_by_key.get(join_result.key, []))
        right_preview.append({
            "row": row.index,
            "address": row.address,
            "rowKey": [{"column": c, "value": row.cells[c].value if c in row.cells else None,
                        "address": row.cells[c].address if c in row.cells else row.address}
                       for c in first_step["rightRowKey"]],
            "rowKeyDisplay": list(row_key.display),
            "key": [{"column": c, "value": row.cells[c].value if c in row.cells else None,
                     "type": k, "address": row.cells[c].address if c in row.cells else row.address}
                    for c, k in zip(first_step["rightKey"], first_types)],
            "display": list(join_result.display),
            "matchedSources": matched_sources,
            "excluded": excluded,
        })

    return right_preview
