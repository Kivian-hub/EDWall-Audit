"""Audit profile, key typing and join preview (A01).

The module keeps original keys and source addresses, compares composite keys
component by component without implicit normalisation, reports empty keys,
duplicates, missing matches, scope filters and mixed-script/lost-leading-zero
warnings.  It never mutates source rows.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from typing import Any, Iterable, Mapping, Sequence

KEY_TYPES = ("text", "integer", "decimal", "boolean")
JOINS = ("inner", "left")
FILTER_OPS = ("equals", "in", "interval", "empty")
FILTER_SIDES = ("left", "right")

# Error and warning codes defined by 08-LOGIC.md A01 and DEC-05.
GRAIN_CONFLICT = "GRAIN_CONFLICT"
RIGHT_ID_CONFLICT = "RIGHT_ID_CONFLICT"
EMPTY_KEY = "EMPTY_KEY"
KEY_TYPE = "KEY_TYPE"
RIGHT_ORPHAN = "RIGHT_ORPHAN"
MIXED_SCRIPT_TAG = "MIXED_SCRIPT_TAG"
LEADING_ZERO_LOST = "LEADING_ZERO_LOST"
COLUMN_MISSING = "COLUMN_MISSING"
SOURCE_HASH_MISMATCH = "SOURCE_HASH_MISMATCH"
SOURCE_VERSION_MISMATCH = "SOURCE_VERSION_MISMATCH"

_REQUIRED_TOP = (
    "profileId", "version", "sourceRef", "grain", "measure", "unitField",
    "measureKind", "steps", "allocation", "scale", "rounding",
)
_ALLOWED_STEP = (
    "rightRef", "rightRowKey", "leftKey", "rightKey", "keyTypes", "join",
    "minMatches", "maxMatches", "filters", "recipientKey",
)
_INTEGER = re.compile(r"-?(0|[1-9][0-9]*)\Z")
_DECIMAL = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?\Z")

# Cyrillic/Latin visual homoglyphs.  Only the listed pairs are treated as
# confusable when reporting MIXED_SCRIPT_TAG; no key is ever rewritten.
_CYR_TO_LAT = {
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
    "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X", "І": "I", "Ј": "J",
    "Ѕ": "S", "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s",
}
_LAT_TO_CYR = {v: k for k, v in _CYR_TO_LAT.items()}


class ProfileError(ValueError):
    """Raised for an invalid profile structure."""

    def __init__(self, code: str, locator: str, message: str):
        self.code = code
        self.locator = locator
        self.message = message
        super().__init__(f"{code} at {locator}: {message}")


@dataclass(frozen=True)
class Cell:
    value: Any
    address: str
    column: str
    row: int
    source_type: str = "csv-text"
    raw: str | None = None


@dataclass
class Row:
    index: int
    address: str
    values: dict[str, Any]
    cells: dict[str, Cell]


@dataclass
class Table:
    name: str
    columns: list[str]
    rows: list[Row]
    path: str = ""
    version: str | None = None
    sha256: str = ""


@dataclass(frozen=True)
class KeyResult:
    key: tuple[Any, ...] | None
    typed: tuple[Any, ...]
    display: tuple[str, ...]
    empty: bool
    type_error: bool
    empty_cells: tuple[dict[str, Any], ...] = ()
    type_cells: tuple[dict[str, Any], ...] = ()


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def column_letter(index: int) -> str:
    """Convert a 1-based column index to spreadsheet letters."""
    if index < 1:
        raise ValueError("column index is 1-based")
    letters = []
    while index:
        index, rem = divmod(index - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def cell_address(file_name: str, column_index: int, row_number: int) -> str:
    return f"{file_name}#{column_letter(column_index)}{row_number}"


def load_csv(path: str | Path, *, version: str | None = None, name: str | None = None) -> Table:
    """Read a UTF-8 CSV table preserving raw text and 1-based cell addresses."""
    p = Path(path)
    raw_bytes = p.read_bytes()
    text = raw_bytes.decode("utf-8-sig")
    # Feed the CSV parser a text stream directly so a quoted field keeps its
    # embedded LF/CR characters and logical record numbers match spreadsheet rows.
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration:
        raise ProfileError("INVALID_PROFILE", p.name, "CSV header is missing") from None
    if any(not h.strip() for h in header) or len(set(header)) != len(header):
        raise ProfileError("INVALID_PROFILE", p.name, "CSV header must be non-empty and unique")
    rows: list[Row] = []
    for row_number, record in enumerate(reader, start=2):
        if len(record) != len(header):
            raise ProfileError("INVALID_PROFILE", f"{p.name}#{row_number}",
                               "row width does not match header")
        values = {col: record[i] for i, col in enumerate(header)}
        cells = {
            col: Cell(value=record[i], address=cell_address(p.name, i + 1, row_number),
                      column=col, row=row_number, source_type="csv-text", raw=record[i])
            for i, col in enumerate(header)
        }
        rows.append(Row(index=row_number, address=f"{p.name}#{row_number}", values=values, cells=cells))
    return Table(name=name or p.name, columns=list(header), rows=rows,
                 path=str(p), version=version, sha256=hashlib.sha256(raw_bytes).hexdigest())


def make_table(name: str, columns: Sequence[str], rows: Sequence[Mapping[str, Any]],
               *, source_types: Mapping[tuple[int, str], str] | None = None,
               version: str | None = None, path: str = "") -> Table:
    """Build a small in-memory table for tests and previews.

    ``rows`` maps column names to exact values; ``source_types`` can mark a
    cell as ``xlsx-number`` to exercise DEC-05 warning paths.
    """
    built: list[Row] = []
    for r_index, values in enumerate(rows, start=2):
        cells: dict[str, Cell] = {}
        row_values: dict[str, Any] = {}
        for c_index, col in enumerate(columns, start=1):
            value = values.get(col)
            kind = (source_types or {}).get((r_index, col), "value" if not isinstance(value, str) else "csv-text")
            if value is None:
                kind = "null"
            address = cell_address(name, c_index, r_index)
            cells[col] = Cell(value=value, address=address, column=col, row=r_index,
                              source_type=kind, raw=None if value is None else str(value))
            row_values[col] = value
        built.append(Row(index=r_index, address=f"{name}#{r_index}", values=row_values, cells=cells))
    payload = json.dumps([dict(r.values) for r in built], ensure_ascii=False, sort_keys=True).encode("utf-8")
    return Table(name=name, columns=list(columns), rows=built, path=path, version=version,
                 sha256=hashlib.sha256(payload).hexdigest())


def file_reference(path: str | Path, version: str = "R2") -> dict[str, Any]:
    """Reference with explicit version and SHA-256 for a profile source."""
    p = Path(path)
    return {
        "path": p.name,
        "address": str(p),
        "version": version,
        "sha256": sha256_file(p),
    }


def ps01_profile(work_path: str | Path, assignments_path: str | Path, *,
                 revision: str = "R2", version: str = "1.0.0") -> dict[str, Any]:
    """Build the mandatory PS-01 profile for work.csv and assignments.csv."""
    return {
        "profileId": "PS-01",
        "version": version,
        "sourceRef": file_reference(work_path, revision),
        "grain": ["work_id"],
        "measure": "cost",
        "unitField": "currency",
        "measureKind": "sum",
        "steps": [{
            "rightRef": file_reference(assignments_path, revision),
            "rightRowKey": ["assignment_id"],
            "leftKey": ["work_id"],
            "rightKey": ["work_id"],
            "keyTypes": [{"left": "text", "right": "text"}],
            "join": "inner",
            "minMatches": 1,
            "maxMatches": 1,
            "filters": [],
            "recipientKey": ["contractor"],
        }],
        "allocation": "single",
        "scale": 2,
        "rounding": "HALF_EVEN",
    }


def derive_profile(profile: Mapping[str, Any], *, version: str,
                   profile_id: str | None = None) -> dict[str, Any]:
    """Copy an existing profile under a new version without mutating the original."""
    if not isinstance(version, str) or not version.strip():
        raise ProfileError("INVALID_PROFILE", "version", "new version is required")
    copied = json.loads(json.dumps(dict(profile), ensure_ascii=False))
    copied["version"] = version
    if profile_id is not None:
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ProfileError("INVALID_PROFILE", "profileId", "profile id is required")
        copied["profileId"] = profile_id
    validate_profile(copied)
    return copied


def _require_str(value: Any, locator: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ProfileError("INVALID_PROFILE", locator, "non-empty string required")


def _require_ref(ref: Any, locator: str) -> None:
    if not isinstance(ref, dict) or not ref:
        raise ProfileError("INVALID_PROFILE", locator, "reference object required")
    _require_str(ref.get("version"), f"{locator}.version")
    sha = ref.get("sha256")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ProfileError("INVALID_PROFILE", f"{locator}.sha256", "lower-case SHA-256 required")


def _validate_filter(flt: Any, locator: str) -> None:
    if not isinstance(flt, dict):
        raise ProfileError("INVALID_PROFILE", locator, "filter object required")
    _require_str(flt.get("column"), f"{locator}.column")
    side = flt.get("side")
    if side not in FILTER_SIDES:
        raise ProfileError("INVALID_PROFILE", f"{locator}.side", "left or right required")
    op = flt.get("op")
    if op not in FILTER_OPS:
        raise ProfileError("INVALID_PROFILE", f"{locator}.op", "equals, in, interval or empty")
    _require_str(flt.get("type"), f"{locator}.type")
    if flt["type"] not in KEY_TYPES:
        raise ProfileError("INVALID_PROFILE", f"{locator}.type", "unsupported filter type")
    if "exclude" in flt and not isinstance(flt["exclude"], list):
        raise ProfileError("INVALID_PROFILE", f"{locator}.exclude", "list required")
    if op == "equals":
        if "value" not in flt:
            raise ProfileError("INVALID_PROFILE", f"{locator}.value", "typed value required")
    elif op == "in":
        values = flt.get("values")
        if not isinstance(values, list) or not values:
            raise ProfileError("INVALID_PROFILE", f"{locator}.values", "non-empty list required")
    elif op == "interval":
        lower = flt.get("lower")
        upper = flt.get("upper")
        if lower is None and upper is None:
            raise ProfileError("INVALID_PROFILE", locator, "interval bound required")
        if lower is not None and upper is not None:
            parsed = _parse_filter_literal(lower, flt["type"], f"{locator}.lower")
            parsed_upper = _parse_filter_literal(upper, flt["type"], f"{locator}.upper")
            if parsed >= parsed_upper:
                raise ProfileError("INVALID_PROFILE", locator, "lower must be below upper")


def validate_profile(profile: Mapping[str, Any]) -> None:
    """Validate one profile object against 08-LOGIC A01 and the AuditProfile schema."""
    if not isinstance(profile, dict):
        raise ProfileError("INVALID_PROFILE", "profile", "object required")
    keys = set(profile)
    missing = [k for k in _REQUIRED_TOP if k not in keys]
    if missing:
        raise ProfileError("INVALID_PROFILE", missing[0], "required field")
    extra = sorted(keys - set(_REQUIRED_TOP))
    if extra:
        raise ProfileError("INVALID_PROFILE", extra[0], "unknown field")
    _require_str(profile["profileId"], "profileId")
    _require_str(profile["version"], "version")
    _require_ref(profile["sourceRef"], "sourceRef")
    grain = profile["grain"]
    if not isinstance(grain, list) or not grain:
        raise ProfileError("INVALID_PROFILE", "grain", "non-empty list required")
    if any(not isinstance(g, str) or not g.strip() for g in grain):
        raise ProfileError("INVALID_PROFILE", "grain", "column names required")
    if len(set(grain)) != len(grain):
        raise ProfileError("INVALID_PROFILE", "grain", "unique columns required")
    for field_name in ("measure", "unitField", "measureKind", "rounding"):
        _require_str(profile[field_name], field_name)
    allocation = profile["allocation"]
    if isinstance(allocation, str):
        _require_str(allocation, "allocation")
    elif not isinstance(allocation, dict) or not allocation:
        raise ProfileError("INVALID_PROFILE", "allocation", "string or object required")
    scale = profile["scale"]
    if type(scale) is not int or scale < 0:
        raise ProfileError("INVALID_PROFILE", "scale", "non-negative integer required")
    steps = profile["steps"]
    if not isinstance(steps, list) or not steps:
        raise ProfileError("INVALID_PROFILE", "steps", "at least one step required")
    for i, step in enumerate(steps):
        loc = f"steps[{i}]"
        if not isinstance(step, dict):
            raise ProfileError("INVALID_PROFILE", loc, "object required")
        unknown = sorted(set(step) - set(_ALLOWED_STEP))
        if unknown:
            raise ProfileError("INVALID_PROFILE", f"{loc}.{unknown[0]}", "unknown field")
        for req in ("rightRef", "rightRowKey", "leftKey", "rightKey", "join",
                    "minMatches", "maxMatches"):
            if req not in step:
                raise ProfileError("INVALID_PROFILE", f"{loc}.{req}", "required field")
        _require_ref(step["rightRef"], f"{loc}.rightRef")
        for name in ("leftKey", "rightKey", "rightRowKey", "recipientKey"):
            if name == "recipientKey" and name not in step:
                raise ProfileError("INVALID_PROFILE", f"{loc}.recipientKey", "required field")
            value = step[name]
            if not isinstance(value, list) or not value or any(
                    not isinstance(c, str) or not c.strip() for c in value):
                raise ProfileError("INVALID_PROFILE", f"{loc}.{name}",
                                   "non-empty list of column names required")
        if len(step["leftKey"]) != len(step["rightKey"]):
            raise ProfileError("INVALID_PROFILE", loc, "leftKey and rightKey length must match")
        key_types = step.get("keyTypes")
        if not isinstance(key_types, list) or len(key_types) != len(step["leftKey"]):
            raise ProfileError(KEY_TYPE, f"{loc}.keyTypes",
                               "type for every key component is required")
        for j, entry in enumerate(key_types):
            if not isinstance(entry, dict):
                raise ProfileError("INVALID_PROFILE", f"{loc}.keyTypes[{j}]", "object required")
            left_type = entry.get("left")
            right_type = entry.get("right")
            if left_type not in KEY_TYPES or right_type not in KEY_TYPES:
                raise ProfileError("INVALID_PROFILE", f"{loc}.keyTypes[{j}]",
                                   "unsupported key type")
            if left_type != right_type:
                raise ProfileError(KEY_TYPE, f"{loc}.keyTypes[{j}]",
                                   "left and right component types must match")
        join = step["join"]
        if join not in JOINS:
            raise ProfileError("INVALID_PROFILE", f"{loc}.join", "inner or left required")
        min_m = step["minMatches"]
        max_m = step["maxMatches"]
        if type(min_m) is not int or min_m < 0:
            raise ProfileError("INVALID_PROFILE", f"{loc}.minMatches",
                               "non-negative integer required")
        if max_m is not None and (type(max_m) is not int or max_m < 0):
            raise ProfileError("INVALID_PROFILE", f"{loc}.maxMatches",
                               "non-negative integer or null required")
        if max_m is not None and max_m < min_m:
            raise ProfileError("INVALID_PROFILE", f"{loc}.maxMatches",
                               "maxMatches must be >= minMatches")
        filters = step.get("filters", [])
        if not isinstance(filters, list):
            raise ProfileError("INVALID_PROFILE", f"{loc}.filters", "list required")
        for j, flt in enumerate(filters):
            _validate_filter(flt, f"{loc}.filters[{j}]")


def _as_records(profile: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Helper for validating a single profile through the shared AuditProfile schema."""
    return [json.loads(json.dumps(dict(profile), ensure_ascii=False))]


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


def _scan_mixed_script(occurrences: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect mixed Cyrillic/Latin lookalikes without merging keys (DEC-05)."""
    entries = list(occurrences)
    by_value: dict[str, list[dict[str, Any]]] = {}
    for item in entries:
        by_value.setdefault(item["value"], []).append(item)
    warnings: list[dict[str, Any]] = []
    emitted: set[str] = set()

    def has_latin(text: str) -> bool:
        return any(("A" <= ch <= "Z") or ("a" <= ch <= "z") for ch in text)

    def has_cyrillic(text: str) -> bool:
        return any(0x0400 <= ord(ch) <= 0x04FF for ch in text)

    def chars(text: str) -> list[dict[str, Any]]:
        result = []
        for position, ch in enumerate(text):
            if ch in _CYR_TO_LAT:
                result.append({"position": position, "char": ch,
                               "codepoint": f"U+{ord(ch):04X}", "script": "Cyrillic",
                               "latinLookalike": _CYR_TO_LAT[ch],
                               "latinLookalikeCodepoint": f"U+{ord(_CYR_TO_LAT[ch]):04X}"})
            elif ch in _LAT_TO_CYR:
                result.append({"position": position, "char": ch,
                               "codepoint": f"U+{ord(ch):04X}", "script": "Latin",
                               "cyrillicLookalike": _LAT_TO_CYR[ch],
                               "cyrillicLookalikeCodepoint": f"U+{ord(_LAT_TO_CYR[ch]):04X}"})
        return result

    def skeleton(text: str) -> str:
        return "".join(_CYR_TO_LAT.get(ch, ch) for ch in text)

    # Case 1: a single identifier mixes Cyrillic and Latin letters.
    for value, items in by_value.items():
        if has_latin(value) and has_cyrillic(value):
            emitted.add(value)
            warnings.append({
                "code": MIXED_SCRIPT_TAG,
                "value": value,
                "addresses": [i["address"] for i in items],
                "side": items[0]["side"],
                "column": items[0]["column"],
                "characters": chars(value),
                "confusableWith": [],
                "message": "identifier mixes Cyrillic and Latin characters; no automatic merge",
            })

    # Case 2: distinct identifiers collapse to the same homoglyph skeleton.
    groups: dict[str, list[str]] = {}
    for value in by_value:
        groups.setdefault(skeleton(value), []).append(value)
    for skel, values in groups.items():
        if len(values) < 2:
            continue
        if not (any(has_latin(v) for v in values) and any(has_cyrillic(v) for v in values)):
            continue
        for value in values:
            if value in emitted:
                continue
            emitted.add(value)
            items = by_value[value]
            others = [v for v in sorted(values) if v != value]
            warnings.append({
                "code": MIXED_SCRIPT_TAG,
                "value": value,
                "addresses": [i["address"] for i in items],
                "side": items[0]["side"],
                "column": items[0]["column"],
                "characters": chars(value),
                "confusableWith": others,
                "skeleton": skel,
                "message": "mixed-script lookalike identifier; no automatic merge",
            })
    warnings.sort(key=lambda w: (w["value"], w["addresses"]))
    return warnings


def _validate_ref_against_table(ref: Mapping[str, Any], table: Table, side: str,
                                issues: list[dict[str, Any]]) -> bool:
    ok = True
    if ref.get("version") and table.version and ref["version"] != table.version:
        issues.append({"code": SOURCE_VERSION_MISMATCH, "side": side,
                       "expected": ref["version"], "observed": table.version,
                       "message": f"{table.name} version differs from profile reference"})
        ok = False
    if ref.get("sha256") and table.sha256 and ref["sha256"] != table.sha256:
        issues.append({"code": SOURCE_HASH_MISMATCH, "side": side,
                       "expected": ref["sha256"], "observed": table.sha256,
                       "message": f"{table.name} SHA-256 differs from profile reference"})
        ok = False
    return ok


def _format_row_id(result: KeyResult) -> str:
    if len(result.typed) == 1:
        value = result.typed[0]
        if isinstance(value, str):
            return value
        return _display(value)
    return row_key_display(result)


def preview_profile(profile: Mapping[str, Any], source: Table,
                    right_tables: Mapping[str, Table] | Sequence[Table] | Table, *,
                    trace_paths: bool = False) -> dict[str, Any]:
    """Preview source/right keys, matches, multiplicity and violations.

    The preview is read-only: it never changes row values or order and never
    merges keys that differ by case, spaces, script or leading zeros.
    """
    validate_profile(profile)
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    seen_issue: set[tuple[Any, ...]] = set()

    def add_issue(issue: dict[str, Any]) -> None:
        signature = (issue.get("code"), issue.get("side"), issue.get("address"),
                     issue.get("column"), issue.get("reason"), issue.get("row"),
                     issue.get("step"), tuple(issue.get("addresses") or ()),
                     tuple(issue.get("rows") or ()))
        if signature not in seen_issue:
            seen_issue.add(signature)
            issues.append(issue)

    def add_warning(warning: dict[str, Any]) -> None:
        signature = (warning.get("code"), warning.get("value"), warning.get("address"))
        if signature not in seen_issue:
            seen_issue.add(signature)
            warnings.append(warning)

    # Resolve right tables per step.
    resolved_right: list[Table] = []
    if isinstance(right_tables, Table):
        candidates = [right_tables]
    elif isinstance(right_tables, Mapping):
        candidates = None
        for i, step in enumerate(profile["steps"]):
            ref = step["rightRef"]
            table = (right_tables.get(ref.get("path"))
                     or right_tables.get(Path(ref.get("path", "")).name)
                     or right_tables.get(i))
            if table is None:
                raise ProfileError("SOURCE_MISSING", f"steps[{i}].rightRef",
                                   f"right table {ref.get('path')} was not supplied")
            resolved_right.append(table)
    else:
        candidates = list(right_tables)
    if candidates is not None:
        if len(candidates) < len(profile["steps"]):
            raise ProfileError("SOURCE_MISSING", "steps",
                               "a right table is required for every step")
        resolved_right = candidates[:len(profile["steps"])]

    blocked = False
    block_reasons: list[str] = []

    def block(code: str) -> None:
        nonlocal blocked
        blocked = True
        if code not in block_reasons:
            block_reasons.append(code)

    ref_ok = _validate_ref_against_table(profile["sourceRef"], source, "left", issues)
    if not ref_ok:
        block(SOURCE_HASH_MISMATCH if any(i["code"] == SOURCE_HASH_MISMATCH for i in issues)
              else SOURCE_VERSION_MISMATCH)
    for step_index, (step, table) in enumerate(zip(profile["steps"], resolved_right)):
        before = len(issues)
        if not _validate_ref_against_table(step["rightRef"], table, "right", issues):
            for i in range(before, len(issues)):
                block(issues[i]["code"])

    # Column presence checks.
    grain_columns = profile["grain"]
    for column in grain_columns:
        if column not in source.columns:
            add_issue({"code": COLUMN_MISSING, "side": "left", "table": source.name,
                       "column": column, "message": f"grain column {column} is missing"})
            block(COLUMN_MISSING)
    # Measure and unit columns are mandatory in the source table (complete input).
    for field_name in ("measure", "unitField"):
        column = profile[field_name]
        if column not in source.columns:
            add_issue({"code": COLUMN_MISSING, "side": "left", "table": source.name,
                       "column": column, "field": field_name,
                       "message": f"{field_name} column {column} is missing"})
            block(COLUMN_MISSING)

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
            add_issue({"code": EMPTY_KEY, "reason": "empty grain component",
                       "side": "left", "column": cell["column"], "component": cell["component"],
                       "address": cell["address"], "addresses": [cell["address"]],
                       "row": row.index, "table": source.name,
                       "message": "empty or whitespace-only grain component"})
            add_issue({"code": GRAIN_CONFLICT, "reason": "empty grain component",
                       "side": "left", "column": cell["column"], "component": cell["component"],
                       "address": cell["address"], "addresses": [cell["address"]],
                       "row": row.index, "table": source.name,
                       "message": "empty grain component blocks the measure total"})
            block(GRAIN_CONFLICT)
        for cell in result.type_cells:
            add_issue({"code": KEY_TYPE, **cell,
                       "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
            block(KEY_TYPE)
        if result.empty or result.type_error or result.key is None:
            continue
        if result.key in grain_seen:
            for first in grain_seen[result.key]:
                add_issue({"code": GRAIN_CONFLICT, "reason": "duplicate grain",
                           "side": "left", "columns": list(grain_columns),
                           "addresses": [first.address, row.address],
                           "rows": [first.index, row.index],
                           "display": list(result.display),
                           "message": "duplicate grain record blocks the measure total"})
                block(GRAIN_CONFLICT)
            grain_seen[result.key].append(row)
        else:
            grain_seen[result.key] = [row]
        for column, typed_value in zip(grain_columns, result.typed):
            grain_occurrences.append({"value": typed_value, "side": "left",
                                      "column": column, "address": row.cells[column].address
                                      if column in row.cells else row.address})

    first_step_config = profile["steps"][0]
    source_ident_columns: list[str] = list(grain_columns)
    for column in first_step_config["leftKey"]:
        if column not in source_ident_columns:
            source_ident_columns.append(column)
    source_ident_kinds: dict[str, str] = {}
    for column, kind in zip(grain_columns, grain_kinds):
        source_ident_kinds.setdefault(column, kind)
    for column, entry in zip(first_step_config["leftKey"], first_step_config["keyTypes"]):
        source_ident_kinds.setdefault(column, entry["left"])

    # Right table key/id checks and scope filters (source IDs checked before filters).
    step_states: list[dict[str, Any]] = []
    for step_index, (step, table) in enumerate(zip(profile["steps"], resolved_right)):
        loc = f"steps[{step_index}]"
        step_state: dict[str, Any] = {"step": step_index, "table": table,
                                      "type_error": False, "blocked": False,
                                      "issues_before": len(issues)}
        right_columns = step["rightKey"]
        left_columns = step["leftKey"]
        key_types = step["keyTypes"]
        right_kinds = [t["right"] for t in key_types]
        left_kinds = [t["left"] for t in key_types]
        for column in set(right_columns) | set(step["rightRowKey"]) | set(step.get("recipientKey", [])):
            if column not in table.columns:
                add_issue({"code": COLUMN_MISSING, "side": "right", "table": table.name,
                           "column": column, "step": step_index,
                           "message": f"right column {column} is missing"})
                step_state["type_error"] = True
                block(COLUMN_MISSING)
        for column in left_columns:
            if column not in source.columns and step_index == 0:
                add_issue({"code": COLUMN_MISSING, "side": "left", "table": source.name,
                           "column": column, "step": step_index,
                           "message": f"left key column {column} is missing"})
                step_state["type_error"] = True
                block(COLUMN_MISSING)

        # Right row identifier duplicates/empties; repeat of foreign key is not a conflict.
        row_key_columns = step["rightRowKey"]
        inferred_types = {column: entry["right"] for column, entry in zip(right_columns, key_types)}
        row_key_kinds = [inferred_types.get(column, "text") for column in row_key_columns]
        row_key_seen: dict[tuple[Any, ...], list[Row]] = {}
        right_key_rows: dict[int, KeyResult] = {}
        right_occurrences: list[dict[str, Any]] = []
        for row in table.rows:
            row_key = _evaluate_key(row, row.cells, row_key_columns, row_key_kinds,
                                    side="right", table_name=table.name)
            for cell in row_key.empty_cells:
                add_issue({"code": RIGHT_ID_CONFLICT, "reason": "empty right row key",
                           "side": "right", "table": table.name, "column": cell["column"],
                           "address": cell["address"], "addresses": [cell["address"]],
                           "row": row.index, "step": step_index,
                           "message": "empty right row identifier blocks the step"})
                add_issue({"code": EMPTY_KEY, "reason": "empty right row key component",
                           "side": "right", "table": table.name, "column": cell["column"],
                           "address": cell["address"], "addresses": [cell["address"]],
                           "row": row.index, "step": step_index,
                           "message": "empty right row identifier"})
                step_state["blocked"] = True
                block(RIGHT_ID_CONFLICT)
            for cell in row_key.type_cells:
                add_issue({"code": KEY_TYPE, **cell, "step": step_index,
                           "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
                step_state["type_error"] = True
                block(KEY_TYPE)
            if not (row_key.empty or row_key.type_error or row_key.key is None):
                if row_key.key in row_key_seen:
                    for first in row_key_seen[row_key.key]:
                        add_issue({"code": RIGHT_ID_CONFLICT, "reason": "duplicate right row key",
                                   "side": "right", "table": table.name,
                                   "columns": list(row_key_columns),
                                   "addresses": [first.address, row.address],
                                   "rows": [first.index, row.index], "step": step_index,
                                   "display": list(row_key.display),
                                   "message": "duplicate right row identifier blocks the step"})
                        step_state["blocked"] = True
                        block(RIGHT_ID_CONFLICT)
                    row_key_seen[row_key.key].append(row)
                else:
                    row_key_seen[row_key.key] = [row]

            join_result = _evaluate_key(row, row.cells, right_columns, right_kinds,
                                        side="right", table_name=table.name)
            right_key_rows[row.index] = join_result
            for cell in join_result.empty_cells:
                add_issue({"code": EMPTY_KEY, "reason": "empty join component",
                           "side": "right", "table": table.name, "column": cell["column"],
                           "component": cell["component"], "address": cell["address"],
                           "addresses": [cell["address"]], "row": row.index,
                           "step": step_index,
                           "message": "empty or whitespace-only join component"})
            for cell in join_result.type_cells:
                add_issue({"code": KEY_TYPE, **cell, "step": step_index,
                           "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
                step_state["type_error"] = True
                block(KEY_TYPE)
            for column, typed_value in zip(right_columns, join_result.typed):
                if not join_result.empty and not join_result.type_error and typed_value is not None:
                    right_occurrences.append({"value": typed_value, "side": "right",
                                              "column": column,
                                              "address": row.cells[column].address
                                              if column in row.cells else row.address})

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

        # XLSX numeric cells in text identifiers may have lost leading zeros (DEC-05).
        for row in table.rows:
            for column in right_ident_columns:
                cell = row.cells.get(column)
                if cell is not None and cell.source_type == "xlsx-number" and isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                    kind = (inferred_types.get(column)
                            or next_left_kinds.get(column) or "text")
                    if kind == "text":
                        add_warning({"code": LEADING_ZERO_LOST, "value": str(cell.value),
                                     "address": cell.address, "column": column,
                                     "side": "right", "table": table.name,
                                     "row": row.index,
                                     "message": "numeric XLSX cell in identifier column; leading zeros are not restored"})
        for row in source.rows:
            for column in source_ident_columns:
                cell = row.cells.get(column)
                if cell is not None and cell.source_type == "xlsx-number" and isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                    kind = source_ident_kinds.get(column, "text")
                    if kind == "text":
                        add_warning({"code": LEADING_ZERO_LOST, "value": str(cell.value),
                                     "address": cell.address, "column": column,
                                     "side": "left", "table": source.name,
                                     "row": row.index,
                                     "message": "numeric XLSX cell in identifier column; leading zeros are not restored"})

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
            add_issue(issue)
            block(issue["code"])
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
        step_state["right_excluded_kept"] = right_kept
        step_states.append(step_state)

    # Resolve left rows per step (source for step 0, previous right rows later).
    source_preview: list[dict[str, Any]] = []
    source_join_keys: dict[int, KeyResult] = {}
    step0 = profile["steps"][0]
    if all(c in source.columns for c in step0["leftKey"]):
        for row in source.rows:
            result = _evaluate_key(row, row.cells, step0["leftKey"],
                                   [t["left"] for t in step0["keyTypes"]],
                                   side="left", table_name=source.name)
            source_join_keys[row.index] = result
            for cell in result.empty_cells:
                add_issue({"code": EMPTY_KEY, "reason": "empty join component",
                           "side": "left", "table": source.name, "column": cell["column"],
                           "component": cell["component"], "address": cell["address"],
                           "addresses": [cell["address"]], "row": row.index,
                           "step": 0,
                           "message": "empty or whitespace-only join component"})
            for cell in result.type_cells:
                add_issue({"code": KEY_TYPE, **cell, "step": 0,
                           "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
                step_states[0]["type_error"] = True
                block(KEY_TYPE)

    # Mixed-script diagnostics across all key identifiers.
    all_key_occurrences: list[dict[str, Any]] = list(grain_occurrences)
    for step_state in step_states:
        table = step_state["table"]
        step = profile["steps"][step_state["step"]]
        right_kinds = [t["right"] for t in step["keyTypes"]]
        row_key_kinds = [dict(zip(step["rightKey"], right_kinds)).get(c, "text")
                         for c in step["rightRowKey"]]
        next_left_kinds: dict[str, str] = {}
        if step_state["step"] + 1 < len(profile["steps"]):
            next_step = profile["steps"][step_state["step"] + 1]
            for column, entry in zip(next_step["leftKey"], next_step["keyTypes"]):
                next_left_kinds.setdefault(column, entry["left"])
        recipient_columns = list(step.get("recipientKey", []))
        recipient_kinds = [
            dict(zip(step["rightKey"], right_kinds)).get(c)
            or next_left_kinds.get(c) or "text"
            for c in recipient_columns
        ]
        for row in table.rows:
            join_result = _evaluate_key(row, row.cells, step["rightKey"], right_kinds,
                                        side="right", table_name=table.name)
            if join_result.key is not None:
                for column, typed_value in zip(step["rightKey"], join_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "right",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
            row_key_result = _evaluate_key(row, row.cells, step["rightRowKey"],
                                           row_key_kinds, side="right",
                                           table_name=table.name)
            if row_key_result.key is not None:
                for column, typed_value in zip(step["rightRowKey"], row_key_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "right",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
            recipient_result = _evaluate_key(row, row.cells, recipient_columns,
                                             recipient_kinds, side="right",
                                             table_name=table.name)
            if recipient_result.key is not None:
                for column, typed_value in zip(recipient_columns, recipient_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "right",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
        # Left join keys of every step: the source table for step 0 and the
        # previous right table for later steps (their own key types apply).
        left_table = step_state["left_table"]
        left_kinds = [t["left"] for t in step["keyTypes"]]
        for row in left_table.rows:
            left_result = _evaluate_key(row, row.cells, step["leftKey"],
                                        left_kinds, side="left",
                                        table_name=left_table.name)
            if left_result.key is not None:
                for column, typed_value in zip(step["leftKey"], left_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "left",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
    # Only string key values participate in homoglyph diagnostics.
    deduped_occurrences: dict[tuple[Any, ...], dict[str, Any]] = {}
    for occurrence in all_key_occurrences:
        if not isinstance(occurrence["value"], str):
            continue
        signature = (occurrence["value"], occurrence["side"], occurrence["column"],
                     occurrence["address"])
        deduped_occurrences.setdefault(signature, occurrence)
    for warning in _scan_mixed_script(deduped_occurrences.values()):
        add_warning(warning)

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

    # Further steps: continue paths for preview counts (multi-step profiles).
    step_matches: list[dict[str, Any]] = []
    right_orphans: list[dict[str, Any]] = []
    for step_state in step_states:
        step_index = step_state["step"]
        step = profile["steps"][step_index]
        table = step_state["table"]
        if step_index == 0:
            if step_state["type_error"]:
                # A KEY_TYPE conflict stops this step: no matches or orphans.
                paths = []
                continue
            # Right rows in scope not matched by any left key are orphans.
            valid_rows = step_state["right_valid_rows"]
            matched_rows: set[str] = set()
            for row in source_rows_for_join:
                jr = source_join_keys.get(row.index)
                if jr and jr.key is not None and not step_state["type_error"]:
                    for rr in step_state["right_index"].get(jr.key, []):
                        matched_rows.add(rr.address)
            for ridx, row in valid_rows.items():
                if row.address in matched_rows:
                    continue
                jk = _evaluate_key(row, row.cells, step["rightKey"],
                                   [t["right"] for t in step["keyTypes"]],
                                   side="right", table_name=table.name)
                right_orphans.append({
                    "code": RIGHT_ORPHAN, "side": "right", "table": table.name,
                    "address": row.address, "row": row.index,
                    "addresses": [row.address], "step": step_index,
                    "key": [{"column": c, "value": row.cells[c].value if c in row.cells else None,
                             "type": k, "address": row.cells[c].address if c in row.cells else row.address}
                            for c, k in zip(step["rightKey"], [t["right"] for t in step["keyTypes"]])],
                    "display": list(jk.display),
                    "message": "right row has no matching source record; no contribution",
                })
            continue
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
                add_issue({"code": EMPTY_KEY, "reason": "empty join component",
                           "side": "left", "table": left_table.name,
                           "column": cell["column"], "component": cell["component"],
                           "address": cell["address"], "addresses": [cell["address"]],
                           "row": left_row.index, "step": step_index,
                           "message": "empty or whitespace-only join component"})
            for cell in left_result.type_cells:
                add_issue({"code": KEY_TYPE, **cell, "step": step_index,
                           "message": f"value at {cell['address']} does not match declared {cell['expectedType']}"})
                step_state["type_error"] = True
                block(KEY_TYPE)
        if step_state["type_error"]:
            paths = []
            continue
        valid_right = step_state["right_valid_rows"]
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
        matched_rows = {p["right"].address for p in paths if p.get("right") is not None}
        for ridx, row in valid_right.items():
            if row.address not in matched_rows:
                jk = _evaluate_key(row, row.cells, step["rightKey"],
                                   [t["right"] for t in step["keyTypes"]],
                                   side="right", table_name=table.name)
                right_orphans.append({
                    "code": RIGHT_ORPHAN, "side": "right", "table": table.name,
                    "address": row.address, "row": row.index,
                    "addresses": [row.address], "step": step_index,
                    "key": [{"column": c, "value": row.cells[c].value if c in row.cells else None,
                             "type": k, "address": row.cells[c].address if c in row.cells else row.address}
                            for c, k in zip(step["rightKey"], [t["right"] for t in step["keyTypes"]])],
                    "display": list(jk.display),
                    "message": "right row has no matching path; no contribution",
                })

    # If a step has a type error, matching is stopped for that step.
    if any(state["type_error"] for state in step_states):
        for item in source_preview:
            # Preserve key preview, mark step as blocked through top-level flag.
            pass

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

    ordered_issues = sorted(issues, key=lambda i: (
        str(i.get("code")), str(i.get("side")), str(i.get("address")), str(i.get("column"))))
    # Ensure step state type errors imply blocked.
    if any(state["type_error"] for state in step_states):
        block(KEY_TYPE)
    matched_row_count = sum(len(item["rightAddresses"]) for item in source_preview)
    excluded_all = [ex for st in step_states for ex in st.get("excluded", [])]
    return {
        **({"pathEvents": path_events, "finalPaths": [
            {"sourceRow": path["source"].index, "trail": list(path["trail"]),
             "withinBounds": path["withinBounds"]} for path in paths
        ]} if trace_paths else {}),
        "profileId": profile["profileId"],
        "version": profile["version"],
        "measure": {
            "grain": list(grain_columns),
            "measure": profile["measure"],
            "unitField": profile["unitField"],
            "measureKind": profile["measureKind"],
        },
        "allocation": profile["allocation"],
        "scale": profile["scale"],
        "rounding": profile["rounding"],
        "blocked": blocked,
        "blockReasons": block_reasons,
        "source": {
            "name": source.name,
            "path": source.path,
            "version": source.version,
            "sha256": source.sha256,
            "rows": len(source.rows),
        },
        "right": [{
            "name": state["table"].name,
            "path": state["table"].path,
            "version": state["table"].version,
            "sha256": state["table"].sha256,
            "rows": len(state["table"].rows),
            "step": state["step"],
        } for state in step_states],
        "keys": {
            "source": source_preview,
            "right": right_preview,
        },
        "sourceKeys": source_preview,
        "rightKeys": right_preview,
        "multiplicity": [{
            "sourceAddress": item["address"],
            "sourceRow": item["row"],
            "matches": item["matches"],
            "minMatches": item["minMatches"],
            "maxMatches": item["maxMatches"],
            "withinBounds": item["withinBounds"],
            "status": item["multiplicity"],
            "rightRowIds": item["rightRowIds"],
            "rightAddresses": item["rightAddresses"],
        } for item in source_preview],
        "violations": ordered_issues,
        "rightOrphans": right_orphans,
        "warnings": sorted(warnings, key=lambda w: (str(w.get("code")), str(w.get("value")),
                                                    str(w.get("address")))),
        "excludedKeys": excluded_all,
        "totals": {
            "sourceRows": len(source.rows),
            "rightRows": len(step0_table.rows),
            "matchedRowCount": matched_row_count,
            "sourceRowsWithMatches": sum(1 for i in source_preview if i["matches"] > 0),
            "sourceRowsWithoutMatches": sum(1 for i in source_preview if i["matches"] == 0),
            "rightOrphanCount": len(right_orphans),
            "pathCount": len(paths),
            "violationCount": len(ordered_issues),
            "warningCount": len(warnings),
        },
    }


def row_key_display(result: KeyResult) -> str:
    return "|".join(result.display)


__all__ = [
    "Cell", "KeyResult", "ProfileError", "Row", "Table",
    "EMPTY_KEY", "GRAIN_CONFLICT", "KEY_TYPE", "LEADING_ZERO_LOST",
    "MIXED_SCRIPT_TAG", "RIGHT_ID_CONFLICT", "RIGHT_ORPHAN",
    "apply_filters", "cell_address", "column_letter", "derive_profile",
    "file_reference", "load_csv", "make_table", "preview_profile",
    "ps01_profile", "sha256_file", "validate_profile",
]
