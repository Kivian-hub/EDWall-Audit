"""Index typed grain and join keys. Check identities before applying scope filters."""
from __future__ import annotations

from typing import Any

from .profile_tables import (
    COLUMN_MISSING, EMPTY_KEY, GRAIN_CONFLICT, KEY_TYPE, KeyResult, LEADING_ZERO_LOST,
    RIGHT_ID_CONFLICT, Row,
)
from .profile_types import _evaluate_key, _grain_kinds, apply_filters
from .profile_diagnostics import Diagnostics


def index_grain(profile, source, notes: Diagnostics):
    grain_columns = profile["grain"]
    # Source grain check: one record per grain, both duplicate addresses kept.
    grain_kinds = _grain_kinds(profile, grain_columns)
    grain_occurrences: list[dict[str, Any]] = []
    grain_seen: dict[tuple[Any, ...], list[Row]] = {}
    grain_keys_by_row: dict[int, KeyResult] = {}
    for row in source.rows:
        result = _evaluate_key(row, row.cells, grain_columns, grain_kinds,
                               side="left", table_name=source.name)
        grain_keys_by_row[row.index] = result
        for cell in result.empty_cells:
            notes.add_issue({"code": EMPTY_KEY, "reason": "empty grain component",
                             "side": "left", "column": cell["column"], "component": cell["component"],
                             "address": cell["address"], "addresses": [cell["address"]],
                             "row": row.index, "table": source.name,
                             "message": "empty or whitespace-only grain component"})
            notes.add_issue({"code": GRAIN_CONFLICT, "reason": "empty grain component",
                             "side": "left", "column": cell["column"], "component": cell["component"],
                             "address": cell["address"], "addresses": [cell["address"]],
                             "row": row.index, "table": source.name,
                             "message": "empty grain component blocks the measure total"})
            notes.block(GRAIN_CONFLICT)
        for cell in result.type_cells:
            notes.add_issue({"code": KEY_TYPE, **cell,
                             "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
            notes.block(KEY_TYPE)
        if result.empty or result.type_error or result.key is None:
            continue
        if result.key in grain_seen:
            for first in grain_seen[result.key]:
                notes.add_issue({"code": GRAIN_CONFLICT, "reason": "duplicate grain",
                                 "side": "left", "columns": list(grain_columns),
                                 "addresses": [first.address, row.address],
                                 "rows": [first.index, row.index],
                                 "display": list(result.display),
                                 "message": "duplicate grain record blocks the measure total"})
                notes.block(GRAIN_CONFLICT)
            grain_seen[result.key].append(row)
        else:
            grain_seen[result.key] = [row]
        for column, typed_value in zip(grain_columns, result.typed):
            grain_occurrences.append({"value": typed_value, "side": "left",
                                      "column": column, "address": row.cells[column].address
                                      if column in row.cells else row.address})

    return grain_keys_by_row, grain_occurrences


def _warn_numeric_ids(table, kinds, side, notes):
    for row in table.rows:
        for column, kind in kinds.items():
            cell = row.cells.get(column)
            if (kind == "text" and cell is not None and cell.source_type == "xlsx-number"
                    and isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool)):
                notes.add_warning({"code": LEADING_ZERO_LOST, "value": str(cell.value),
                                   "address": cell.address, "column": column, "side": side,
                                   "table": table.name, "row": row.index,
                                   "message": "numeric XLSX cell in identifier column; leading zeros are not restored"})


def _index_rows(step, table, source, step_state, notes):
    step_index = step_state["step"]
    right_columns = step["rightKey"]
    left_columns = step["leftKey"]
    key_types = step["keyTypes"]
    right_kinds = [t["right"] for t in key_types]
    for column in set(right_columns) | set(step["rightRowKey"]) | set(step.get("recipientKey", [])):
        if column not in table.columns:
            notes.add_issue({"code": COLUMN_MISSING, "side": "right", "table": table.name,
                             "column": column, "step": step_index,
                             "message": f"right column {column} is missing"})
            step_state["type_error"] = True
            notes.block(COLUMN_MISSING)
    for column in left_columns:
        if column not in source.columns and step_index == 0:
            notes.add_issue({"code": COLUMN_MISSING, "side": "left", "table": source.name,
                             "column": column, "step": step_index,
                             "message": f"left key column {column} is missing"})
            step_state["type_error"] = True
            notes.block(COLUMN_MISSING)

    # Right row identifier duplicates/empties; repeat of foreign key is not a conflict.
    row_key_columns = step["rightRowKey"]
    inferred_types = {column: entry["right"] for column, entry in zip(right_columns, key_types)}
    row_key_kinds = [inferred_types.get(column, "text") for column in row_key_columns]
    row_key_seen: dict[tuple[Any, ...], list[Row]] = {}
    right_key_rows: dict[int, KeyResult] = {}
    for row in table.rows:
        row_key = _evaluate_key(row, row.cells, row_key_columns, row_key_kinds,
                                side="right", table_name=table.name)
        for cell in row_key.empty_cells:
            notes.add_issue({"code": RIGHT_ID_CONFLICT, "reason": "empty right row key",
                             "side": "right", "table": table.name, "column": cell["column"],
                             "address": cell["address"], "addresses": [cell["address"]],
                             "row": row.index, "step": step_index,
                             "message": "empty right row identifier blocks the step"})
            notes.add_issue({"code": EMPTY_KEY, "reason": "empty right row key component",
                             "side": "right", "table": table.name, "column": cell["column"],
                             "address": cell["address"], "addresses": [cell["address"]],
                             "row": row.index, "step": step_index,
                             "message": "empty right row identifier"})
            notes.block(RIGHT_ID_CONFLICT)
        for cell in row_key.type_cells:
            notes.add_issue({"code": KEY_TYPE, **cell, "step": step_index,
                             "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
            step_state["type_error"] = True
            notes.block(KEY_TYPE)
        if not (row_key.empty or row_key.type_error or row_key.key is None):
            if row_key.key in row_key_seen:
                for first in row_key_seen[row_key.key]:
                    notes.add_issue({"code": RIGHT_ID_CONFLICT, "reason": "duplicate right row key",
                                     "side": "right", "table": table.name,
                                     "columns": list(row_key_columns),
                                     "addresses": [first.address, row.address],
                                     "rows": [first.index, row.index], "step": step_index,
                                     "display": list(row_key.display),
                                     "message": "duplicate right row identifier blocks the step"})
                    notes.block(RIGHT_ID_CONFLICT)
                row_key_seen[row_key.key].append(row)
            else:
                row_key_seen[row_key.key] = [row]

        join_result = _evaluate_key(row, row.cells, right_columns, right_kinds,
                                    side="right", table_name=table.name)
        right_key_rows[row.index] = join_result
        for cell in join_result.empty_cells:
            notes.add_issue({"code": EMPTY_KEY, "reason": "empty join component",
                             "side": "right", "table": table.name, "column": cell["column"],
                             "component": cell["component"], "address": cell["address"],
                             "addresses": [cell["address"]], "row": row.index,
                             "step": step_index,
                             "message": "empty or whitespace-only join component"})
        for cell in join_result.type_cells:
            notes.add_issue({"code": KEY_TYPE, **cell, "step": step_index,
                             "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
            step_state["type_error"] = True
            notes.block(KEY_TYPE)

    return right_key_rows, inferred_types, row_key_kinds


def index_steps(profile, source, resolved_right, notes: Diagnostics):
    grain_columns = profile["grain"]
    grain_kinds = _grain_kinds(profile, grain_columns)
    first_step_config = profile["steps"][0]
    source_ident_kinds: dict[str, str] = {}
    for column, kind in zip(grain_columns, grain_kinds):
        source_ident_kinds.setdefault(column, kind)
    for column, entry in zip(first_step_config["leftKey"], first_step_config["keyTypes"]):
        source_ident_kinds.setdefault(column, entry["left"])

    # Right table key/id checks and scope filters (source IDs checked before filters).
    step_states: list[dict[str, Any]] = []
    for step_index, (step, table) in enumerate(zip(profile["steps"], resolved_right)):

        step_state = {"step": step_index, "table": table, "type_error": False}
        right_key_rows, inferred_types, row_key_kinds = _index_rows(
            step, table, source, step_state, notes)
        right_columns, row_key_columns = step["rightKey"], step["rightRowKey"]
        next_left_columns: list[str] = []
        next_left_kinds: dict[str, str] = {}
        if step_index + 1 < len(profile["steps"]):
            next_step = profile["steps"][step_index + 1]
            for column, entry in zip(next_step["leftKey"], next_step["keyTypes"]):
                if column not in next_left_columns:
                    next_left_columns.append(column)
                next_left_kinds.setdefault(column, entry["left"])
        right_ident_columns: list[str] = list(right_columns)
        for column in (list(row_key_columns) + list(step.get("recipientKey", []))
                       + next_left_columns):
            if column not in right_ident_columns:
                right_ident_columns.append(column)

        kinds = {c: inferred_types.get(c) or next_left_kinds.get(c) or "text"
                 for c in right_ident_columns}
        _warn_numeric_ids(table, kinds, "right", notes)
        if step_index == 0:
            _warn_numeric_ids(source, source_ident_kinds, "left", notes)

        # Scope filters are validated on identifiers first, then applied.
        filters = step.get("filters", [])
        right_kept, right_excluded, filter_issues = apply_filters(
            table, filters, "right", key_columns=row_key_columns, key_types=row_key_kinds)
        left_table = source if step_index == 0 else resolved_right[step_index - 1]
        if step_index == 0:
            left_key_columns = list(grain_columns)
            left_key_kinds = list(grain_kinds)
        else:
            previous_step = profile["steps"][step_index - 1]
            left_key_columns = list(previous_step["rightRowKey"])
            previous_types = [t["right"] for t in previous_step["keyTypes"]]
            left_key_kinds = [
                dict(zip(previous_step["rightKey"], previous_types)).get(c, "text")
                for c in left_key_columns
            ]
        left_kept, left_excluded, left_filter_issues = apply_filters(
            left_table, filters, "left", key_columns=left_key_columns,
            key_types=left_key_kinds)
        for issue in filter_issues + left_filter_issues:
            notes.add_issue(issue)
            notes.block(issue["code"])
        step_state["excluded"] = right_excluded + left_excluded
        step_state["left_table"] = left_table
        step_state["left_kept"] = left_kept
        step_state["left_kept_addresses"] = {row.address for row in left_kept}

        # Build right join index using exact typed component tuples.
        right_index: dict[tuple[Any, ...], list[Row]] = {}
        right_valid_rows: dict[int, Row] = {}
        for row in right_kept:
            result = right_key_rows[row.index]
            if result.empty or result.type_error or result.key is None:
                continue
            right_valid_rows[row.index] = row
            right_index.setdefault(result.key, []).append(row)
        step_state["right_index"] = right_index
        step_state["right_valid_rows"] = right_valid_rows

        step_states.append(step_state)
    return step_states


def index_source_keys(profile, source, step_states, notes: Diagnostics):
    source_join_keys: dict[int, KeyResult] = {}
    step0 = profile["steps"][0]
    if all(c in source.columns for c in step0["leftKey"]):
        for row in source.rows:
            result = _evaluate_key(row, row.cells, step0["leftKey"],
                                   [t["left"] for t in step0["keyTypes"]],
                                   side="left", table_name=source.name)
            source_join_keys[row.index] = result
            for cell in result.empty_cells:
                notes.add_issue({"code": EMPTY_KEY, "reason": "empty join component",
                                 "side": "left", "table": source.name, "column": cell["column"],
                                 "component": cell["component"], "address": cell["address"],
                                 "addresses": [cell["address"]], "row": row.index,
                                 "step": 0,
                                 "message": "empty or whitespace-only join component"})
            for cell in result.type_cells:
                notes.add_issue({"code": KEY_TYPE, **cell, "step": 0,
                                 "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
                step_states[0]["type_error"] = True
                notes.block(KEY_TYPE)

    return source_join_keys
