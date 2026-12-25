"""XLSX two-row header extraction templates (AU-5 product slice).

Uses the existing tabular XML/row helpers.  A template names the sheet, the two
consecutive header rows, the data start row and a header path for every field.
The header path is resolved once per workbook; the header cells are merged
(group row) and leaf row.  Field provenance is sheet + exact cell address.
"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO
import re
from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree as XML

from .profile import column_letter
from .tabular import NS, REL_NS, _relationship_target, _rows, _text, _xml
from .templates import TemplateError, parse_limits, template_sha256


_XLSX_TEMPLATE_KEYS = {"id", "version", "sheet", "headerRows", "dataStartRow", "key", "fields"}
MAX_MERGE_CELLS = 100_000


def validate_xlsx_template(template) -> None:
    if type(template) is not dict or set(template) != _XLSX_TEMPLATE_KEYS:
        raise TemplateError("INVALID_TEMPLATE", "template",
                            "expected keys: id, version, sheet, headerRows, dataStartRow, key, fields")
    if not isinstance(template["id"], str) or not template["id"].strip():
        raise TemplateError("INVALID_TEMPLATE", "id", "id must be non-empty text")
    if (not isinstance(template["version"], str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", template["version"])):
        raise TemplateError("INVALID_TEMPLATE", "version", "version must be major.minor.patch")
    if not isinstance(template["sheet"], str) or not template["sheet"].strip():
        raise TemplateError("INVALID_TEMPLATE", "sheet", "sheet must be text")
    rows = template["headerRows"]
    if (type(rows) is not list or len(rows) != 2 or any(type(x) is not int for x in rows)
            or rows[0] < 1 or rows[1] != rows[0] + 1):
        raise TemplateError("INVALID_TEMPLATE", "headerRows",
                            "headerRows must be two consecutive positive integers")
    if (type(template["dataStartRow"]) is not int
            or template["dataStartRow"] <= rows[-1]):
        raise TemplateError("INVALID_TEMPLATE", "dataStartRow",
                            "dataStartRow must be after the header rows")
    fields = template["fields"]
    if type(fields) is not dict or not fields:
        raise TemplateError("INVALID_TEMPLATE", "fields", "fields must be a non-empty object")
    for name, labels in fields.items():
        if (not isinstance(name, str) or not name.strip() or type(labels) is not list
                or len(labels) != 2 or not all(isinstance(x, str) and x.strip() for x in labels)):
            raise TemplateError("INVALID_TEMPLATE_FIELD", name,
                                "expected two non-empty header labels")
    key = template["key"]
    if (type(key) is not list or not key or len(key) != len(set(key))
            or not set(key) <= set(fields)):
        raise TemplateError("INVALID_TEMPLATE_KEY", "key", "key must name template fields")


def _read_workbook(raw: bytes) -> dict:
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names):
                raise ValueError("Duplicate workbook members")
            workbook = _xml(archive, "xl/workbook.xml")
            links = _xml(archive, "xl/_rels/workbook.xml.rels")
            strings = []
            for link in links:
                if link.get("Type") == f"{REL_NS}/sharedStrings":
                    strings = [_text(node) for node in _xml(archive, _relationship_target(link))]
                    break
            sheets = {}
            order = []
            for entry in workbook.findall(f"{{{NS}}}sheets/{{{NS}}}sheet"):
                name = entry.attrib.get("name")
                if not name or name in sheets:
                    raise ValueError("Invalid or duplicate sheet name")
                sheet_id = entry.attrib.get(f"{{{REL_NS}}}id")
                link = next((item for item in links
                             if item.get("Id") == sheet_id
                             and item.get("Type") == f"{REL_NS}/worksheet"), None)
                if link is None:
                    raise ValueError("Missing worksheet relationship")
                root = _xml(archive, _relationship_target(link))
                cells = _rows(root, strings, "")
                rows = {number: {letter: cell[0] for letter, cell in record.items()}
                        for number, record in cells.items()}
                merges = [merge.attrib.get("ref", "")
                          for merge in root.findall(f"{{{NS}}}mergeCells/{{{NS}}}mergeCell")]
                sheets[name] = {"rows": rows, "merges": merges}
                order.append(name)
        return {"sheets": sheets, "order": order}
    except TemplateError:
        raise
    except (BadZipFile, KeyError, IndexError, ValueError, TypeError, XML.ParseError) as exc:
        raise TemplateError("INVALID_XLSX", "", str(exc)) from exc


def _column_number(letters: str) -> int:
    value = 0
    for char in letters:
        value = value * 26 + ord(char) - 64
    return value


def _split_cell(reference: str):
    match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]*)", reference)
    if not match:
        raise TemplateError("INVALID_CELL_REFERENCE", reference, "not a cell reference")
    return match.group(1), int(match.group(2))


def _resolve_header(template, book):
    name = template["sheet"]
    if name not in book["sheets"]:
        raise TemplateError("MISSING_SHEET", name, "worksheet is not in the workbook")
    sheet = book["sheets"][name]
    top_row, leaf_row = template["headerRows"]
    rows = {number: dict(record) for number, record in sheet["rows"].items()}
    anchors = {}
    for number, record in rows.items():
        for letter in record:
            anchors[(letter, number)] = f"{letter}{number}"
    for reference in sheet.get("merges", []):
        if ":" not in reference:
            raise TemplateError("INVALID_MERGE", reference, "merge range has no colon")
        start, end = reference.split(":", 1)
        start_letter, start_row = _split_cell(start)
        end_letter, end_row = _split_cell(end)
        start_col, end_col = _column_number(start_letter), _column_number(end_letter)
        if (start_row > end_row or start_col > end_col
                or (end_row - start_row + 1) * (end_col - start_col + 1) > MAX_MERGE_CELLS):
            raise TemplateError("INVALID_MERGE", reference, "merge range is invalid or too large")
        anchor = rows.get(start_row, {}).get(start_letter)
        if anchor is None:
            raise TemplateError("EMPTY_MERGE_ANCHOR", f"{name}!{start}", "merge anchor is empty")
        for number in range(start_row, end_row + 1):
            for index in range(start_col, end_col + 1):
                letter = column_letter(index)
                current = rows.setdefault(number, {}).get(letter)
                if current is not None and current != anchor:
                    raise TemplateError("CONFLICTING_MERGE", f"{name}!{letter}{number}",
                                        "merge conflicts with an existing value")
                rows.setdefault(number, {})[letter] = anchor
                anchors[(letter, number)] = start
    columns = sorted({letter for row in (top_row, leaf_row) for letter in rows.get(row, {})},
                     key=_column_number)
    candidates = {}
    for letter in columns:
        top = rows.get(top_row, {}).get(letter)
        leaf = rows.get(leaf_row, {}).get(letter)
        if top is None and leaf is None:
            continue
        if not (isinstance(top, str) and top.strip() and isinstance(leaf, str) and leaf.strip()):
            raise TemplateError("INCOMPLETE_HEADER", f"{name}!{letter}{top_row}",
                                "both header rows must have non-empty text")
        path = (top, leaf)
        leaf_cell = f"{letter}{leaf_row}"
        if path in candidates:
            previous = candidates[path]
            raise TemplateError("AMBIGUOUS_HEADER", " → ".join(path),
                                f"same two-row header path at {previous['leafCell']} and {leaf_cell}")
        candidates[path] = {"column": letter,
                            "topAnchor": anchors.get((letter, top_row), f"{letter}{top_row}"),
                            "leafCell": leaf_cell}
    resolved = {}
    for field, labels in template["fields"].items():
        key = tuple(labels)
        if key not in candidates:
            raise TemplateError("MISSING_HEADER", field + ": " + " → ".join(labels),
                                "header path was not found")
        hit = candidates[key]
        resolved[field] = {"path": list(labels), "column": hit["column"],
                           "topAnchor": hit["topAnchor"], "leafCell": hit["leafCell"]}
    used = {tuple(labels) for labels in template["fields"].values()}
    extra = [{"path": list(path), "column": hit["column"]}
             for path, hit in candidates.items() if path not in used]
    return {"sheet": name, "headerRows": list(template["headerRows"]),
            "columns": resolved, "extraHeaders": extra}


def extract_xlsx(raw: bytes, template, *, source: str | None = None) -> dict:
    validate_xlsx_template(template)
    book = _read_workbook(raw)
    name = template["sheet"]
    header = _resolve_header(template, book)
    sheet = book["sheets"][name]
    if not sheet["rows"]:
        raise TemplateError("NO_DATA_ROWS", name, "sheet has no rows")
    records = []
    for number in sorted(n for n in sheet["rows"] if n >= template["dataStartRow"]):
        row = sheet["rows"][number]
        if not any(value is not None for value in row.values()):
            continue
        record = {"row": number}
        for field, column in header["columns"].items():
            letter = column["column"]
            value = sheet["rows"].get(number, {}).get(letter)
            if value is None:
                raise TemplateError("MISSING_FIELD", f"{name}!{letter}{number}",
                                    f"field {field} has no value")
            if isinstance(value, Decimal):
                value = str(value)
            cell = f"{letter}{number}"
            record[field] = {"value": value, "sheet": name, "cell": cell,
                             "locator": f"{source}#{name}!{cell}" if source else f"{name}!{cell}"}
        records.append(record)
    if not records:
        raise TemplateError("NO_DATA_ROWS", name, "no data rows")
    keys = [tuple(record[name]["value"] for name in template["key"]) for record in records]
    if len(keys) != len(set(keys)):
        raise TemplateError("DUPLICATE_KEY", name, "record key is not unique")
    return {"template": {"id": template["id"], "version": template["version"],
                         "sha256": template_sha256(template)},
            "source": source, "sheet": name, "headerRows": list(template["headerRows"]),
            "dataStartRow": template["dataStartRow"], "columns": header["columns"],
            "extraHeaders": header["extraHeaders"], "workbookSheets": book["order"],
            "records": records, "parseLimits": parse_limits("xlsx-two-row")}


def extract_registered_xlsx(source_registry, delivery_id: int, source_id: str, template) -> dict:
    source, raw = source_registry.original(delivery_id, source_id)
    result = extract_xlsx(raw, template, source=source["path"])
    result["source"] = source
    result["deliveryId"] = delivery_id
    return result


__all__ = ["extract_registered_xlsx", "extract_xlsx", "validate_xlsx_template"]
