"""DOCX report templates: paragraphs, tables and structured field provenance.

A DOCX template names the report kind via a title paragraph pattern, optional
paragraph fields (named group 'value'), a table by required header labels and
fields mapped to header labels.  Every field carries its DOCX part plus
table/row/cell/paragraph indexes and an exact locator.
"""

from __future__ import annotations

from io import BytesIO
import re
from zipfile import ZipFile
from xml.etree import ElementTree as XML

from .templates import TemplateError, parse_limits, template_sha256


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PART = "word/document.xml"
_W = "{" + W + "}"
MAX_XML_BYTES = 32 * 1024 * 1024
_DOCX_TEMPLATE_KEYS = {"id", "version", "documentKind", "titlePattern", "paragraphFields",
                       "headerRow", "dataStartRow", "fields", "key"}


def validate_docx_template(template) -> None:
    if type(template) is not dict or set(template) != _DOCX_TEMPLATE_KEYS:
        raise TemplateError("INVALID_TEMPLATE", "template",
                            "expected keys: id, version, documentKind, titlePattern, "
                            "paragraphFields, headerRow, dataStartRow, fields, key")
    if not isinstance(template["id"], str) or not template["id"].strip():
        raise TemplateError("INVALID_TEMPLATE", "id", "id must be non-empty text")
    if (not isinstance(template["version"], str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", template["version"])):
        raise TemplateError("INVALID_TEMPLATE", "version", "version must be major.minor.patch")
    if not isinstance(template["documentKind"], str) or not template["documentKind"].strip():
        raise TemplateError("INVALID_TEMPLATE", "documentKind", "documentKind must be non-empty text")
    if not isinstance(template["titlePattern"], str):
        raise TemplateError("INVALID_TEMPLATE_REGEX", "titlePattern", "titlePattern must be text")
    try:
        re.compile(template["titlePattern"])
    except re.error as exc:
        raise TemplateError("INVALID_TEMPLATE_REGEX", "titlePattern", str(exc)) from exc
    paragraphs = template["paragraphFields"]
    if type(paragraphs) is not dict:
        raise TemplateError("INVALID_TEMPLATE", "paragraphFields", "paragraphFields must be an object")
    for name, pattern in paragraphs.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(pattern, str):
            raise TemplateError("INVALID_TEMPLATE", "paragraphFields", "invalid paragraph field")
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            raise TemplateError("INVALID_TEMPLATE_REGEX", name, str(exc)) from exc
        if "value" not in compiled.groupindex:
            raise TemplateError("INVALID_PARAGRAPH_PATTERN", name,
                                "paragraph pattern needs a named group value")
    fields = template["fields"]
    if (type(fields) is not dict or not fields
            or not all(isinstance(key, str) and key.strip()
                       and isinstance(value, str) and value.strip()
                       for key, value in fields.items())
            or len(set(fields.values())) != len(fields)):
        raise TemplateError("INVALID_TEMPLATE_FIELD", "fields",
                            "fields must map unique names to unique header labels")
    key = template["key"]
    if (type(key) is not list or not key or len(key) != len(set(key))
            or not set(key) <= set(fields)):
        raise TemplateError("INVALID_TEMPLATE_KEY", "key", "key must be a unique subset of fields")
    if type(template["headerRow"]) is not int or template["headerRow"] < 1:
        raise TemplateError("INVALID_TEMPLATE", "headerRow", "headerRow must be a positive integer")
    if (type(template["dataStartRow"]) is not int
            or template["dataStartRow"] <= template["headerRow"]):
        raise TemplateError("INVALID_TEMPLATE", "dataStartRow",
                            "dataStartRow must be after headerRow")


def _read_document_part(raw: bytes):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise TemplateError("DUPLICATE_PACKAGE_PART", "", "duplicate ZIP member names")
            if PART not in names:
                raise TemplateError("MISSING_DOCUMENT_PART", PART, "document part is missing")
            info = archive.getinfo(PART)
            if info.file_size > MAX_XML_BYTES:
                raise TemplateError("DOCUMENT_TOO_LARGE", PART, "document part exceeds 32 MiB")
            chunks = []
            total = 0
            with archive.open(info) as stream:
                while True:
                    chunk = stream.read(min(65536, MAX_XML_BYTES + 1 - total))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_XML_BYTES:
                        raise TemplateError("DOCUMENT_TOO_LARGE", PART,
                                            "document part exceeds 32 MiB")
                    chunks.append(chunk)
            data = b"".join(chunks)
            if b"\x00" in data or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
                raise TemplateError("UNSUPPORTED_XML_DECLARATION", PART,
                                    "DTD/entities are not supported")
            root = XML.fromstring(data)
    except TemplateError:
        raise
    except Exception as exc:
        raise TemplateError("INVALID_DOCX_PACKAGE", "", str(exc)) from exc
    if root.tag != _W + "document":
        raise TemplateError("INVALID_DOCX_ROOT", "", "document part root is not w:document")
    body = root.find(_W + "body")
    if body is None:
        raise TemplateError("INVALID_DOCX_BODY", "", "document part has no w:body")
    return root, body


def _text(node) -> str:
    return "".join(item.text or "" for item in node.iter(_W + "t"))


def _direct(node, name):
    return [child for child in list(node) if child.tag == _W + name]


def extract_docx(raw: bytes, template, *, source: str | None = None) -> dict:
    validate_docx_template(template)
    root, body = _read_document_part(raw)
    paragraphs = _direct(body, "p")
    if not any(re.fullmatch(template["titlePattern"], _text(p)) for p in paragraphs):
        raise TemplateError("UNSUPPORTED_DOCUMENT_KIND", "/", "titlePattern did not match a paragraph")
    document_fields = {}
    for name, pattern in template["paragraphFields"].items():
        rx = re.compile(pattern)
        hits = []
        for index, paragraph in enumerate(paragraphs, 1):
            match = rx.fullmatch(_text(paragraph))
            if match:
                hits.append((index, match.group("value")))
        if not hits:
            raise TemplateError("MISSING_PARAGRAPH_FIELD", name, "paragraph field was not found")
        if len(hits) != 1:
            raise TemplateError("AMBIGUOUS_PARAGRAPH_FIELD", name,
                                "paragraph field matched more than once")
        index, value = hits[0]
        locator = (f"{source}#{PART}!p[{index}]" if source else f"{PART}!p[{index}]")
        document_fields[name] = {"value": value, "part": PART, "paragraph": index,
                                 "locator": locator}

    tables = _direct(body, "tbl")
    required = set(template["fields"].values())
    candidates = []
    for number, table in enumerate(tables, 1):
        rows = _direct(table, "tr")
        if len(rows) < template["headerRow"]:
            continue
        header = [_text(cell).strip() for cell in _direct(rows[template["headerRow"] - 1], "tc")]
        if required <= set(header):
            candidates.append((number, table, rows, header))
    if not candidates:
        raise TemplateError("NO_TABLE", PART, "no table has all required header labels")
    if len(candidates) != 1:
        locator = ",".join(f"{PART}!tbl[{number}]" for number, *_ in candidates)
        raise TemplateError("AMBIGUOUS_TABLE", locator, "more than one table has the required headers")
    table_number, table, rows, header = candidates[0]

    columns = {}
    for field, label in template["fields"].items():
        positions = [index for index, name in enumerate(header, 1) if name == label]
        if not positions:
            raise TemplateError("MISSING_HEADER", label, "header label was not found")
        if len(positions) != 1:
            raise TemplateError("AMBIGUOUS_HEADER", f"{PART}!tbl[{table_number}]",
                                "header label occurs more than once")
        columns[field] = positions[0]

    records = []
    seen = {}
    for row_number in range(template["dataStartRow"], len(rows) + 1):
        cells = _direct(rows[row_number - 1], "tc")
        record = {}
        for field, cell_number in columns.items():
            if cell_number > len(cells):
                raise TemplateError("MISSING_CELL", f"tr[{row_number}]", "row has no such cell")
            cell = cells[cell_number - 1]
            cell_paragraphs = _direct(cell, "p")
            if len(cell_paragraphs) != 1:
                raise TemplateError("UNSUPPORTED_CELL_STRUCTURE",
                                    f"{PART}!tbl[{table_number}]/tr[{row_number}]/tc[{cell_number}]",
                                    "cell must contain exactly one paragraph")
            value = _text(cell).strip()
            if value == "":
                raise TemplateError("MISSING_FIELD", field, "cell text is empty")
            locator = (f"{source}#{PART}!tbl[{table_number}]/tr[{row_number}]"
                       f"/tc[{cell_number}]/p[1]" if source else
                       f"{PART}!tbl[{table_number}]/tr[{row_number}]/tc[{cell_number}]/p[1]")
            record[field] = {"value": value, "part": PART, "table": table_number,
                             "row": row_number, "cell": cell_number, "paragraph": 1,
                             "locator": locator}
        key = tuple(record[name]["value"] for name in template["key"])
        if key in seen:
            raise TemplateError("DUPLICATE_KEY", record[template["key"][0]]["locator"],
                                f"duplicate key {list(key)}; first at {seen[key]}")
        seen[key] = record[template["key"][0]]["locator"]
        records.append(record)
    if not records:
        raise TemplateError("NO_RECORDS", f"{PART}!tbl[{table_number}]", "table has no data rows")
    return {"template": {"id": template["id"], "version": template["version"],
                         "sha256": template_sha256(template)},
            "source": source, "documentKind": template["documentKind"], "part": PART,
            "documentFields": document_fields, "tableIndex": table_number,
            "header": header, "records": records, "parseLimits": parse_limits("docx-report")}


def extract_registered_docx(source_registry, delivery_id: int, source_id: str, template) -> dict:
    source, raw = source_registry.original(delivery_id, source_id)
    result = extract_docx(raw, template, source=source["path"])
    result["source"] = source
    result["deliveryId"] = delivery_id
    return result


__all__ = ["extract_docx", "extract_registered_docx", "validate_docx_template"]
