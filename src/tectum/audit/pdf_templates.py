"""PDF text-layout templates for bounded PDF 1.4 reports."""
from __future__ import annotations

import re

from .pdf_streams import read_pages
from .templates import TemplateError, parse_limits, template_sha256


_PDF_TEMPLATE_KEYS = {"id", "version", "documentKind", "titlePattern", "pageFields",
                      "headerLabels", "dataEndPattern", "fields", "key"}
MAX_PDF_BYTES = 32 * 1024 * 1024
TOKEN = re.compile(
    r"1\s+0\s+0\s+1\s+([-0-9.]{1,24})\s+([-0-9.]{1,24})\s+Tm"
    r"|\(((?:\\.|[^\\()]){0,16384})\)\s*Tj|/([\w+.-]+)\s+[\d.]+\s+Tf"
)


def validate_pdf_template(template) -> None:
    if type(template) is not dict or set(template) != _PDF_TEMPLATE_KEYS:
        raise TemplateError("INVALID_TEMPLATE", "template",
                            "expected keys: id, version, documentKind, titlePattern, pageFields, "
                            "headerLabels, dataEndPattern, fields, key")
    if not isinstance(template["id"], str) or not template["id"].strip():
        raise TemplateError("INVALID_TEMPLATE", "id", "id must be non-empty text")
    if (not isinstance(template["version"], str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", template["version"])):
        raise TemplateError("INVALID_TEMPLATE", "version", "version must be major.minor.patch")
    if not isinstance(template["documentKind"], str) or not template["documentKind"].strip():
        raise TemplateError("INVALID_TEMPLATE", "documentKind", "documentKind must be non-empty text")
    if not isinstance(template["titlePattern"], str) or not isinstance(template["dataEndPattern"], str):
        raise TemplateError("INVALID_TEMPLATE_REGEX", "pattern", "patterns must be text")
    try:
        re.compile(template["titlePattern"])
        re.compile(template["dataEndPattern"])
    except re.error as exc:
        raise TemplateError("INVALID_TEMPLATE_REGEX", str(exc), "invalid regex") from exc
    page_fields = template["pageFields"]
    if type(page_fields) is not dict:
        raise TemplateError("INVALID_TEMPLATE", "pageFields", "pageFields must be an object")
    for name, pattern in page_fields.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(pattern, str):
            raise TemplateError("INVALID_TEMPLATE", "pageFields", "invalid page field")
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            raise TemplateError("INVALID_TEMPLATE_REGEX", name, str(exc)) from exc
        if "value" not in compiled.groupindex:
            raise TemplateError("INVALID_PAGE_PATTERN", name,
                                "page pattern needs a named group value")
    labels = template["headerLabels"]
    if (type(labels) is not list or not labels
            or not all(isinstance(x, str) and x.strip() for x in labels)
            or len(labels) != len(set(labels))):
        raise TemplateError("INVALID_TEMPLATE_HEADERS", "headerLabels",
                            "headerLabels must be unique non-empty text")
    fields = template["fields"]
    if (type(fields) is not dict or not fields
            or not all(isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
                       for k, v in fields.items())
            or not set(fields.values()) <= set(labels)):
        raise TemplateError("INVALID_TEMPLATE_FIELD", "fields",
                            "fields must map to headerLabels")
    key = template["key"]
    if (type(key) is not list or not key or len(key) != len(set(key))
            or not set(key) <= set(fields)):
        raise TemplateError("INVALID_TEMPLATE_KEY", "key", "key must be a unique subset of fields")


def _unescape(value: str) -> str:
    def replacement(match):
        escaped = match[1]
        if escaped[0] in "01234567":
            return chr(int(escaped, 8))
        return {"n": "\n", "r": "\r", "b": "\b", "f": "\f", "t": "\t"}.get(escaped, escaped)
    return re.sub(r"\\([0-7]{1,3}|.)", replacement, value)


def read_pdf(raw: bytes):
    if not isinstance(raw, (bytes, bytearray)) or not raw.startswith(b"%PDF-1.4"):
        raise TemplateError("INVALID_PDF_HEADER", "", "expected PDF-1.4 header")
    if len(raw) > MAX_PDF_BYTES:
        raise TemplateError("DOCUMENT_TOO_LARGE", "", "document exceeds the 32 MiB limit")
    start = re.search(rb"startxref\s+(\d{1,9})\b", raw)
    if start is None or raw[int(start.group(1)):int(start.group(1)) + 4] != b"xref":
        raise TemplateError("INVALID_XREF", "", "startxref does not point to xref")
    objects = {}
    previous_end = 0
    for match in re.finditer(rb"(?m)^(\d{1,9}) 0 obj\s*", raw):
        if len(objects) >= 20000:
            raise TemplateError("DOCUMENT_TOO_LARGE", "", "too many PDF objects")
        number = int(match.group(1))
        if number in objects or match.start() < previous_end:
            raise TemplateError("INVALID_PDF_OBJECT", str(number), "duplicate object")
        end = raw.find(b"endobj", match.end())
        if end == -1:
            raise TemplateError("INVALID_PDF_OBJECT", str(number), "missing endobj")
        previous_end = end + len(b"endobj")
        objects[number] = raw[match.end():end].strip(b"\r\n")
    page_numbers = sorted(number for number, body in objects.items()
                          if re.search(rb"/Type\s*/Page\b", body))
    if not page_numbers:
        raise TemplateError("NO_PAGES", "", "PDF has no page objects")
    return read_pages(objects, page_numbers)


def page_text_items(content, fonts=None):
    items = []
    x = y = charset = None
    for match in TOKEN.finditer(content):
        if match[4]:
            charset = (fonts or {}).get(match[4])
        elif match[1] is not None:
            try:
                x, y = float(match[1]), float(match[2])
            except ValueError as exc:
                raise TemplateError("INVALID_PDF_COORDINATE", "", "invalid text position coordinate") from exc
        else:
            if x is None or y is None:
                raise TemplateError("TEXT_BEFORE_POSITION", "", "Tj before Tm")
            if len(items) >= 50000:
                raise TemplateError("DOCUMENT_TOO_LARGE", "", "too many text items")
            value = _unescape(match[3])
            if charset is not None:
                try:
                    value = "".join(charset[c] for c in value)
                except KeyError as exc:
                    raise TemplateError("UNSUPPORTED_PDF_ENCODING", "", "missing character map") from exc
            if value:
                items.append({"x": x, "y": y, "text": value, "textItem": len(items) + 1})
    if not items:
        if re.search(r"\b(?:TJ|Tj)\b", content):
            raise TemplateError("UNSUPPORTED_PDF_ENCODING", "", "check the text operators manually")
        raise TemplateError("NO_TEXT", "", "no text layer found; check for a scan and review manually")
    return _join_unit_fragments(items)


def _join_unit_fragments(items):
    # A raised exponent in a unit is often a separate Tj, followed by a baseline suffix.
    output = []
    for item in items:
        prev = output[-1] if output else None
        if prev and 0 < item["x"] - prev["x"] <= 18:
            rise = item["y"] - prev["y"]
            if prev["text"] in ("m", "м") and item["text"] in ("2", "3") and 1 <= rise <= 6:
                prev["text"] += "²" if item["text"] == "2" else "³"
                continue
            if prev["text"] in ("m³", "м³") and item["text"] in ("/h", "/ч") and abs(rise) < .1:
                prev["text"] += item["text"]
                continue
        output.append(item)
    return output


def group_lines(items):
    grouped = {}
    for item in items:
        grouped.setdefault(item["y"], []).append(item)
    lines = []
    for y in sorted(grouped, reverse=True):
        row = sorted(grouped[y], key=lambda item: (item["x"], item["text"]))
        for column, item in enumerate(row, 1):
            item["column"] = column
            item["line"] = len(lines) + 1
        lines.append({"y": y, "items": row})
    for number, line in enumerate(lines, 1):
        line["line"] = number
    return lines


def _field(item, page, source):
    return {"value": item["text"], "page": page, "line": item["line"],
            "column": item["column"], "x": item["x"], "y": item["y"],
            "textItem": item["textItem"],
            "locator": (f"{source}#page={page};line={item['line']};column={item['column']}"
                        if source else f"page={page};line={item['line']};column={item['column']}")}


def extract_pdf(raw: bytes, template, *, source: str | None = None) -> dict:
    validate_pdf_template(template)
    contents = read_pdf(raw)
    pages = []
    all_lines = []
    count = 0
    for page_number, (content, fonts) in enumerate(contents, 1):
        items = page_text_items(content, fonts)
        count += len(items)
        if count > 100000:
            raise TemplateError("DOCUMENT_TOO_LARGE", "", "too many text items in document")
        lines = group_lines(items)
        pages.append(lines)
        for line in lines:
            line["page"] = page_number
            for item in line["items"]:
                item["page"] = page_number
            all_lines.append(line)

    title_hits = [(line, item) for line in all_lines for item in line["items"]
                  if re.fullmatch(template["titlePattern"], item["text"])]
    if not title_hits:
        raise TemplateError("UNSUPPORTED_DOCUMENT_KIND", "/",
                            "titlePattern did not match a text item")
    title_item = title_hits[0][1]

    document_fields = {}
    for name, pattern in template["pageFields"].items():
        rx = re.compile(pattern)
        hits = []
        for line in all_lines:
            for item in line["items"]:
                match = rx.fullmatch(item["text"])
                if match:
                    hits.append((item, match.group("value")))
        if not hits:
            raise TemplateError("MISSING_PAGE_FIELD", name, "page field was not found")
        if len(hits) != 1:
            raise TemplateError("AMBIGUOUS_PAGE_FIELD", name, "page field matched more than once")
        item, value = hits[0]
        document_fields[name] = _field(item, item["page"], source)
        document_fields[name]["value"] = value

    header = set(template["headerLabels"])
    candidates = []
    for line in all_lines:
        texts = [item["text"] for item in line["items"]]
        if len(texts) == len(header) and set(texts) == header:
            candidates.append(line)
    if not candidates:
        raise TemplateError("NO_TABLE", "", "no line has exactly the headerLabels")
    if len(candidates) != 1:
        raise TemplateError("AMBIGUOUS_TABLE",
                            ",".join(f"page={line['page']};line={line['line']}" for line in candidates),
                            "more than one header line")
    header_line = candidates[0]
    page_lines = pages[header_line["page"] - 1]
    start = header_line["line"] - 1
    end = None
    for index in range(start + 1, len(page_lines)):
        text = " ".join(item["text"] for item in page_lines[index]["items"])
        if re.fullmatch(template["dataEndPattern"], text):
            end = index
            break
    if end is None:
        raise TemplateError("MISSING_TABLE_END", "", "dataEndPattern was not found after header")
    header_texts = [item["text"] for item in header_line["items"]]
    columns = {field: header_texts.index(label) + 1 for field, label in template["fields"].items()}
    records = []
    seen = {}
    # A drawing may place notes or border marks beside its table. Ignore
    # entire lines outside the column span, never drop a cell within a row.
    xs = [item["x"] for item in header_line["items"]]
    right = xs[-1] + (xs[-1] - xs[-2]) if len(xs) >= 2 else float("inf")
    for line in page_lines[start + 1:end]:
        items = line["items"]
        if not any(xs[0] - 12 <= item["x"] < right for item in items):
            continue
        if len(items) != len(header_texts):
            raise TemplateError("RAGGED_ROW", f"line={line['line']}", "row has wrong number of items")
        record = {}
        for field, column in columns.items():
            record[field] = _field(items[column - 1], line["page"], source)
        key = tuple(record[name]["value"] for name in template["key"])
        if key in seen:
            raise TemplateError("DUPLICATE_KEY", record[template["key"][0]]["locator"],
                                f"duplicate key {list(key)}; first at {seen[key]}")
        seen[key] = record[template["key"][0]]["locator"]
        records.append(record)
    if not records:
        raise TemplateError("NO_RECORDS", "", "no records between header and end pattern")
    return {"template": {"id": template["id"], "version": template["version"],
                         "sha256": template_sha256(template)},
            "source": source, "documentKind": template["documentKind"], "pageCount": len(pages),
            "title": _field(title_item, title_item["page"], source),
            "documentFields": document_fields,
            "table": {"page": header_line["page"], "line": header_line["line"],
                      "header": header_texts, "columns": columns},
            "records": records, "parseLimits": parse_limits("pdf-layout")}


def extract_registered_pdf(source_registry, delivery_id: int, source_id: str, template) -> dict:
    source, raw = source_registry.original(delivery_id, source_id)
    result = extract_pdf(raw, template, source=source["path"])
    result["source"] = source
    result["deliveryId"] = delivery_id
    return result


__all__ = ["extract_pdf", "extract_registered_pdf", "validate_pdf_template"]
