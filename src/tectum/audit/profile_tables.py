"""Source rows, addresses, provenance and shared diagnostic codes."""
from __future__ import annotations

from dataclasses import dataclass
import csv
import hashlib
import io
import json
from pathlib import Path
from typing import Any, Mapping, Sequence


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


def csv_delimiter(text: str) -> str:
    quoted = False
    counts = {c: 0 for c in ",;\t"}
    header = None
    rows = 0
    for char in text:
        if char == '"':
            quoted = not quoted
        elif not quoted and char in "\n\r":
            if not any(counts.values()):
                continue
            if header is None:
                header = {c: n for c, n in counts.items() if n}
            else:
                header = {c: n for c, n in header.items() if counts[c] == n}
            if len(header) <= 1 or rows >= 15:
                break
            rows += 1
            counts = dict.fromkeys(counts, 0)
        elif not quoted and char in counts:
            counts[char] += 1
    if header is None:
        header = {c: n for c, n in counts.items() if n}
    elif len(header) > 1 and any(counts.values()):
        header = {c: n for c, n in header.items() if counts[c] == n}
    return next(iter(header)) if len(header) == 1 else ","


def load_csv(path: str | Path, *, version: str | None = None, name: str | None = None) -> Table:
    """Read a UTF-8 CSV table preserving raw text and 1-based cell addresses."""
    p = Path(path)
    raw_bytes = p.read_bytes()
    text = raw_bytes.decode("utf-8-sig")
    # Feed the CSV parser a text stream directly so a quoted field keeps its
    # embedded LF/CR characters and logical record numbers match spreadsheet rows.
    delimiter = csv_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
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
