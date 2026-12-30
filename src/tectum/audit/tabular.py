"""Read local flat CSV and XLSX inputs while retaining original cell addresses."""

from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from posixpath import join, normpath
import re
from xml.etree import ElementTree as XML
from zipfile import BadZipFile, ZipFile

from .profile import Cell, ProfileError, Row, Table, column_letter, load_csv


NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MAX_XML_BYTES = 32 * 1024 * 1024


def _read_bounded(stream, limit):
    chunks = []
    total = 0
    while True:
        chunk = stream.read(min(65536, limit + 1 - total))
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def _xml(archive, path):
    member = archive.getinfo(path)
    if member.file_size > MAX_XML_BYTES:
        raise ValueError(f"Oversized XLSX member {path}")
    with archive.open(member) as stream:
        data = _read_bounded(stream, MAX_XML_BYTES)
    if data is None:
        raise ValueError(f"Oversized XLSX member {path}")
    if b"\x00" in data or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError(f"Unsupported XML in {path}")
    return XML.fromstring(data)


def _relationship_target(link):
    target = link.attrib["Target"]
    path = normpath(target.lstrip("/") if target.startswith("/") else join("xl", target))
    if link.get("TargetMode") == "External" or not path.startswith("xl/"):
        raise ValueError("Expected an internal workbook relationship")
    return path


def _text(element):
    paths = (f"{{{NS}}}t", f"{{{NS}}}r/{{{NS}}}t")
    return "".join(node.text or "" for path in paths for node in element.findall(path))


def _content(node, strings, address):
    kind = node.get("t", "n")
    value = node.findtext(f"{{{NS}}}v")
    if node.find(f"{{{NS}}}f") is not None:
        raise ValueError(f"Formula cell requires a values-only copy at {address}")
    if kind == "inlineStr":
        text = _text(node.find(f"{{{NS}}}is"))
        return text, text, "xlsx-text"
    if value is None and kind in {"n", "str"}:
        return None, None, "null"
    if kind == "s" and value is not None and value.isascii() and value.isdigit():
        text = strings[int(value)]
        return text, text, "xlsx-text"
    if kind == "str":
        return value, value, "xlsx-text"
    if kind == "b" and value in {"0", "1"}:
        return value == "1", value, "xlsx-boolean"
    if kind == "n" and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value or ""):
        number = Decimal(value) if "." in value else int(value)
        return number, value, "xlsx-number"
    raise ValueError(f"Unsupported cell value at {address}")


def _rows(sheet, strings, address_prefix):
    records = {}
    for entry in sheet.findall(f"{{{NS}}}sheetData/{{{NS}}}row"):
        number = int(entry.attrib["r"])
        if not 1 <= number <= 1048576 or number in records:
            raise ValueError("Invalid or duplicate row number")
        record = records[number] = {}
        for node in entry.findall(f"{{{NS}}}c"):
            reference = node.attrib["r"]
            match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]*)", reference)
            if not match or int(match[2]) != number or match[1] in record:
                raise ValueError(f"Invalid or duplicate cell reference {reference}")
            record[match[1]] = _content(node, strings, f"{address_prefix}{reference}")
    return records


def _read_xlsx(path, version, sheet_name):
    raw = path.read_bytes()
    with ZipFile(BytesIO(raw)) as archive:
        if len(set(archive.namelist())) != len(archive.namelist()):
            raise ValueError("Duplicate workbook members")
        workbook = _xml(archive, "xl/workbook.xml")
        sheets = workbook.findall(f"{{{NS}}}sheets/{{{NS}}}sheet")
        matches = [entry for entry in sheets if sheet_name is None or entry.get("name") == sheet_name]
        if len(matches) != 1:
            raise ValueError("Select exactly one worksheet")
        selected = matches[0]
        links = _xml(archive, "xl/_rels/workbook.xml.rels")
        sheet_id = selected.attrib[f"{{{REL_NS}}}id"]
        (sheet_link,) = [link for link in links if link.get("Id") == sheet_id
                        and link.get("Type") == f"{REL_NS}/worksheet"]
        strings = []
        for link in links:
            if link.get("Type") == f"{REL_NS}/sharedStrings":
                strings = [_text(node) for node in _xml(archive, _relationship_target(link))]
                break
        sheet = _xml(archive, _relationship_target(sheet_link))
        prefix = f"{path.name}#{selected.attrib['name']}!"
        records = _rows(sheet, strings, prefix)
    header = {column: value for column, (value, _, _) in records.pop(1, {}).items()
              if value is not None}
    letters = [column_letter(index) for index in range(1, len(header) + 1)]
    if not header or set(header) != set(letters):
        raise ValueError("Expected contiguous headers starting at A1")
    columns = [header[letter] for letter in letters]
    if any(not isinstance(name, str) or not name.strip() for name in columns) or len(set(columns)) != len(columns):
        raise ValueError("Headers must be unique non-empty text")
    rows = []
    for number, record in sorted(records.items()):
        if any(column not in header and entry[0] is not None for column, entry in record.items()):
            raise ValueError(f"Unexpected populated column in row {number}")
        if not any(entry[0] is not None for entry in record.values()):
            continue
        cells = {}
        for letter, column in zip(letters, columns, strict=True):
            value, literal, kind = record.get(letter, (None, None, "null"))
            cells[column] = Cell(value, f"{prefix}{letter}{number}", column, number, kind, literal)
        rows.append(Row(number, f"{prefix}{number}", {name: cell.value for name, cell in cells.items()}, cells))
    return Table(path.name, columns, rows, str(path), version, sha256(raw).hexdigest())


def model_project_columns(columns):
    if "GlobalId" not in columns or "3D" not in columns:
        return []
    return [key for key in columns if key in ("Model project", "Проект модели")]


def model_project_value(value, csv):
    if csv and isinstance(value, str) and value.startswith(("''", "'=", "'+", "'@", "'-")):
        return value[1:]
    return value


def model_code(name):
    match = re.match(r"^\[([A-Za-z0-9][A-Za-z0-9_.-]{0,63})\] +\S", name or "")
    return match[1] if match else None


def matches_model_project(columns, value, project, csv):
    keys = model_project_columns(columns)
    ids = [k for k in columns if k in ("Project ID (v2)", "Код проекта (v2)")]
    if not keys:
        return not ids and not ("GlobalId" in columns and "3D" in columns)
    if len(keys) != 1 or not project:
        return False
    source = model_project_value(value(keys[0]), csv)
    code = model_code(source)
    if not ids:
        return not code and source == project
    return len(ids) == 1 and bool(code) and code == model_code(project) and value(ids[0]) == code


def check_model_project(table, project):
    if not ("GlobalId" in table.columns and "3D" in table.columns or
            any(k in table.columns for k in ("Project ID (v2)", "Код проекта (v2)"))):
        return
    csv = table.name.lower().endswith(".csv")
    if not table.rows or not all(matches_model_project(table.columns, row.values.get, project, csv)
                                 for row in table.rows):
        raise ValueError("MODEL_PROJECT")


def load_table(path, *, version, sheet=None):
    """Load a values-only worksheet or CSV with explicit source version."""
    path = Path(path)
    if path.suffix.lower() == ".csv" and sheet is None:
        return load_csv(path, version=version)
    if path.suffix.lower() != ".xlsx":
        raise ProfileError("UNSUPPORTED_TABLE", path.name, "expected CSV or XLSX")
    try:
        return _read_xlsx(path, version, sheet)
    except (BadZipFile, ValueError, KeyError, IndexError, TypeError, XML.ParseError) as exc:
        raise ProfileError("INVALID_XLSX", path.name, str(exc)) from exc
