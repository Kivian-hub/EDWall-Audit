"""Exact key typing, filter literals and scoped row selection."""
from __future__ import annotations

from decimal import Decimal
import json
import re
from typing import Any, Mapping, Sequence

from .profile_tables import COLUMN_MISSING, Cell, KEY_TYPE, KeyResult, ProfileError, Row, Table


_INTEGER = re.compile(r"-?(0|[1-9][0-9]*)\Z")
_DECIMAL = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?\Z")


def _parse_filter_literal(value: Any, kind: str, locator: str) -> Any:
    if isinstance(value, str):
        if kind == "text":
            return value
        if value.strip() == "" and kind != "text":
            raise ProfileError("INVALID_PROFILE", locator, "empty interval bound")
        if kind == "integer":
            if not _INTEGER.fullmatch(value):
                raise ProfileError("INVALID_PROFILE", locator, "integer literal required")
            return int(value)
        if kind == "decimal":
            if not _DECIMAL.fullmatch(value):
                raise ProfileError("INVALID_PROFILE", locator, "decimal literal required")
            return Decimal(value)
        if kind == "boolean":
            if value not in ("true", "false"):
                raise ProfileError("INVALID_PROFILE", locator, "boolean literal required")
            return value == "true"
    if kind == "integer" and type(value) is int:
        return value
    if kind == "decimal" and type(value) is int:
        return Decimal(value)
    if kind == "decimal" and isinstance(value, Decimal):
        return value
    if kind == "boolean" and type(value) is bool:
        return value
    if kind == "text" and isinstance(value, str):
        return value
    raise ProfileError("INVALID_PROFILE", locator, f"{kind} literal required")


def _is_empty_value(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _display(value: Any) -> str:
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False, default=str)


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if type(value) is int:
        return "integer"
    if isinstance(value, str):
        return "text"
    if isinstance(value, Decimal):
        return "decimal"
    if isinstance(value, float):
        return "number"
    return type(value).__name__


def _typed_component(cell: Cell, kind: str) -> tuple[Any, str | None]:
    """Return (typed value, issue code).  ``EMPTY`` is signalled by None/KEY_TYPE.

    The caller distinguishes empty via ``_is_empty_value`` before calling.
    """
    value = cell.value
    if kind == "text":
        if isinstance(value, str):
            return value, None
        if cell.source_type == "xlsx-number" and type(value) in (int, float):
            if type(value) is float and value.is_integer():
                return str(int(value)), None
            return str(value), None
        return None, KEY_TYPE
    if kind == "integer":
        if type(value) is int:
            return value, None
        if isinstance(value, str) and _INTEGER.fullmatch(value):
            return int(value), None
        if cell.source_type == "xlsx-number" and type(value) is float and value.is_integer():
            return int(value), None
        return None, KEY_TYPE
    if kind == "decimal":
        if isinstance(value, str) and _DECIMAL.fullmatch(value):
            return Decimal(value), None
        if type(value) is int:
            return Decimal(value), None
        if cell.source_type == "xlsx-number" and type(value) is float:
            return Decimal(str(value)), None
        if isinstance(value, Decimal):
            return value, None
        return None, KEY_TYPE
    if kind == "boolean":
        if type(value) is bool:
            return value, None
        if isinstance(value, str) and value in ("true", "false"):
            return value == "true", None
        return None, KEY_TYPE
    return None, KEY_TYPE


def _evaluate_key(row: Row, cells: Mapping[str, Cell], columns: Sequence[str],
                  kinds: Sequence[str], *, side: str, table_name: str,
                  component_offset: int = 0) -> KeyResult:
    typed: list[Any] = []
    display: list[str] = []
    empty_cells: list[dict[str, Any]] = []
    type_cells: list[dict[str, Any]] = []
    for index, (column, kind) in enumerate(zip(columns, kinds)):
        cell = cells.get(column)
        if cell is None:
            type_cells.append({"component": index, "column": column, "address": row.address,
                               "addresses": [row.address], "row": row.index,
                               "expectedType": kind, "observedType": "missing",
                               "side": side, "table": table_name})
            continue
        if _is_empty_value(cell.value):
            empty_cells.append({"component": index + component_offset, "column": column,
                                "address": cell.address, "addresses": [cell.address],
                                "row": row.index, "side": side, "table": table_name})
            typed.append(None)
            display.append(_display(cell.value))
            continue
        value, error = _typed_component(cell, kind)
        if error:
            type_cells.append({"component": index + component_offset, "column": column,
                               "address": cell.address, "addresses": [cell.address],
                               "row": row.index, "expectedType": kind,
                               "observedType": _type_name(cell.value),
                               "observed": repr(cell.value), "side": side, "table": table_name})
            typed.append(None)
            display.append(_display(cell.value))
            continue
        typed.append(value)
        display.append(_display(value))
    empty = bool(empty_cells)
    type_error = bool(type_cells)
    key = None if (empty or type_error) else tuple(typed)
    return KeyResult(key=key, typed=tuple(typed), display=tuple(display),
                     empty=empty, type_error=type_error,
                     empty_cells=tuple(empty_cells), type_cells=tuple(type_cells))


def _grain_kinds(profile: Mapping[str, Any], columns: Sequence[str]) -> list[str]:
    kinds: dict[str, str] = {}
    # Grain columns belong to the source table (the left side of step 0).
    # Later steps join on columns of the previous right table, so a shared
    # column name there must not change the source grain type.
    first_step = profile["steps"][0]
    for column, entry in zip(first_step["leftKey"], first_step["keyTypes"]):
        kinds.setdefault(column, entry["left"])
    result = []
    for column in columns:
        result.append(kinds.get(column, "text"))
    return result


def _apply_filter(row: Row, flt: Mapping[str, Any], types: Mapping[str, str],
                  index: int) -> tuple[bool, Any]:
    column = flt["column"]
    cell = row.cells.get(column)
    if cell is None:
        raise ProfileError(COLUMN_MISSING, f"filters[{index}].column",
                           f"column {column} is missing in {row.address}")
    op = flt["op"]
    kind = flt["type"]
    if _is_empty_value(cell.value):
        return op == "empty", None
    if op == "empty":
        return False, _typed_component(cell, kind)[0]
    value, error = _typed_component(cell, kind)
    if error:
        raise ProfileError(KEY_TYPE, f"filters[{index}].column",
                           f"value at {cell.address} does not match declared {kind}")
    if op == "equals":
        target = _parse_filter_literal(flt["value"], kind, f"filters[{index}].value")
        return value == target, value
    if op == "in":
        targets = [_parse_filter_literal(v, kind, f"filters[{index}].values")
                   for v in flt["values"]]
        return value in targets, value
    if op == "interval":
        lower = (None if flt.get("lower") is None else
                 _parse_filter_literal(flt["lower"], kind, f"filters[{index}].lower"))
        upper = (None if flt.get("upper") is None else
                 _parse_filter_literal(flt["upper"], kind, f"filters[{index}].upper"))
        if lower is not None and value < lower:
            return False, value
        if upper is not None and not (value < upper):
            return False, value
        return True, value
    return False, value


def apply_filters(table: Table, filters: Sequence[Mapping[str, Any]], side: str, *,
                  key_columns: Sequence[str] | None = None,
                  key_types: Sequence[str] | None = None) -> tuple[list[Row], list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply AND-ed scope filters for one side; returns kept rows, excluded rows, issues.

    Each excluded row keeps the typed parameters of the failed condition, its
    side and, when ``key_columns`` is supplied, the original row key components.
    """
    selected = [flt for flt in filters if flt.get("side") == side]
    if not selected:
        return list(table.rows), [], []
    kept: list[Row] = []
    excluded: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for row in table.rows:
        ok = True
        for idx, flt in enumerate(selected):
            if flt["column"] not in table.columns:
                issues.append({"code": COLUMN_MISSING, "side": side, "column": flt["column"],
                               "message": f"filter column {flt['column']} is missing in {table.name}",
                               "address": row.address})
                ok = False
                break
            passed, typed_value = _apply_filter(row, flt, {}, idx)
            if not passed:
                ok = False
                entry = {"side": side, "table": table.name, "address": row.address,
                         "row": row.index, "column": flt["column"],
                         "op": flt["op"], "value": typed_value,
                         "display": _display(typed_value) if typed_value is not None else None}
                if key_columns:
                    kinds = (list(key_types) if key_types is not None
                             else ["text"] * len(key_columns))
                    key_result = _evaluate_key(row, row.cells, key_columns, kinds,
                                               side=side, table_name=table.name)
                    entry["key"] = [
                        {"column": column,
                         "value": row.cells[column].value if column in row.cells else None,
                         "type": kind,
                         "address": row.cells[column].address if column in row.cells else row.address}
                        for column, kind in zip(key_columns, kinds)
                    ]
                    entry["typedKey"] = list(key_result.typed)
                    entry["keyDisplay"] = list(key_result.display)
                excluded.append(entry)
                break
        if ok:
            kept.append(row)
    return kept, excluded, issues


def _format_row_id(result: KeyResult) -> str:
    if len(result.typed) == 1:
        value = result.typed[0]
        if isinstance(value, str):
            return value
        return _display(value)
    return row_key_display(result)


def row_key_display(result: KeyResult) -> str:
    return "|".join(result.display)
