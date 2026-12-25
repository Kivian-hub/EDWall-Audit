"""Namespace-aware XML extraction templates (AU-5 product slice).

An XML template names a namespace, a record element path, optional relative
where paths and field paths.  Paths match elements only in that namespace;
a terminal @name selects an attribute.  Every field carries its xpath and
locator, as produced by the verified au5-xml-02 probe.
"""

from __future__ import annotations

from hashlib import sha256
import re
from xml.etree import ElementTree as XML

from .templates import TemplateError, parse_limits, template_sha256


_XML_TEMPLATE_KEYS = {"id", "version", "documentKind", "namespace", "records", "where", "fields"}
_XML_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
MAX_XML_BYTES = 32 * 1024 * 1024


def _path_tokens(path, *, absolute: bool):
    if type(path) is not str or not path:
        raise TemplateError("INVALID_TEMPLATE", "path", "path must be non-empty text")
    if path.startswith("/") != absolute:
        raise TemplateError("INVALID_TEMPLATE", path,
                            "absolute and relative paths must not be mixed")
    parts = path[1:].split("/") if absolute else path.split("/")
    for index, part in enumerate(parts):
        if part.startswith("@"):
            if absolute or index != len(parts) - 1 or not _XML_NAME.fullmatch(part[1:]):
                raise TemplateError("INVALID_TEMPLATE_PATH", path, "invalid attribute token")
        elif not _XML_NAME.fullmatch(part):
            raise TemplateError("INVALID_TEMPLATE_PATH", path, "invalid element name")
    return parts


def validate_xml_template(template) -> None:
    if type(template) is not dict or set(template) != _XML_TEMPLATE_KEYS:
        raise TemplateError("INVALID_TEMPLATE", "template",
                            "expected keys: id, version, documentKind, namespace, records, where, fields")
    if not isinstance(template["id"], str) or not template["id"].strip():
        raise TemplateError("INVALID_TEMPLATE", "id", "id must be non-empty text")
    if (not isinstance(template["version"], str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", template["version"])):
        raise TemplateError("INVALID_TEMPLATE", "version", "version must be major.minor.patch")
    if not isinstance(template["documentKind"], str) or not _XML_NAME.fullmatch(template["documentKind"]):
        raise TemplateError("INVALID_TEMPLATE", "documentKind", "documentKind must be an XML name")
    if not isinstance(template["namespace"], str) or not template["namespace"].strip():
        raise TemplateError("INVALID_TEMPLATE", "namespace", "namespace must be non-empty text")
    _path_tokens(template["records"], absolute=True)
    where = template["where"]
    if type(where) is not dict or not where:
        raise TemplateError("INVALID_TEMPLATE", "where", "where must be a non-empty object")
    for path, expected in where.items():
        _path_tokens(path, absolute=False)
        if type(expected) is not str:
            raise TemplateError("INVALID_TEMPLATE", "where", f"selector {path} must be text")
    fields = template["fields"]
    if type(fields) is not dict or not fields:
        raise TemplateError("INVALID_TEMPLATE", "fields", "fields must be a non-empty object")
    for name, rule in fields.items():
        if (not isinstance(name, str) or not name.strip() or type(rule) is not dict
                or set(rule) != {"path", "nullable"} or type(rule["nullable"]) is not bool):
            raise TemplateError("INVALID_TEMPLATE_FIELD", name, "expected path and nullable")
        _path_tokens(rule["path"], absolute=False)


def parse_xml(raw: bytes):
    if not isinstance(raw, (bytes, bytearray)):
        raise TemplateError("INVALID_XML", "", "document must be bytes")
    if len(raw) > MAX_XML_BYTES:
        raise TemplateError("DOCUMENT_TOO_LARGE", "", "document exceeds the 32 MiB limit")
    if b"\x00" in raw or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise TemplateError("UNSUPPORTED_XML_DECLARATION", "", "DTD/entities are not supported")
    try:
        return XML.fromstring(raw)
    except XML.ParseError as exc:
        raise TemplateError("INVALID_XML", "", str(exc)) from exc


def element_path(root, node) -> str:
    if node is root:
        return "/" + root.tag.rsplit("}", 1)[-1]
    parents = {child: parent for parent in root.iter() for child in list(parent)}
    parts = []
    while node is not root:
        parent = parents[node]
        same = [child for child in list(parent) if child.tag == node.tag]
        piece = node.tag.rsplit("}", 1)[-1]
        if len(same) > 1:
            piece += f"[{same.index(node) + 1}]"
        parts.append(piece)
        node = parent
    parts.append(root.tag.rsplit("}", 1)[-1])
    return "/" + "/".join(reversed(parts))


def lookup(root, record, path, namespace: str, *, nullable: bool):
    """Resolve a relative element path or terminal @attribute to text."""
    tokens = path.split("/")
    current = record
    for index, token in enumerate(tokens):
        if token.startswith("@"):
            if index != len(tokens) - 1:
                raise TemplateError("INVALID_TEMPLATE_PATH", path, "attribute must be terminal")
            name = token[1:]
            address = element_path(root, current) + "/@" + name
            if name not in current.attrib:
                raise TemplateError("MISSING_FIELD", address, "attribute is missing")
            return current.attrib[name], address
        matches = [child for child in list(current)
                   if child.tag == "{" + namespace + "}" + token]
        address = element_path(root, current) + "/" + token
        if not matches:
            raise TemplateError("MISSING_FIELD", address, "element is missing")
        if len(matches) != 1:
            raise TemplateError("AMBIGUOUS_FIELD", address, "more than one matching element")
        current = matches[0]
    address = element_path(root, current)
    if list(current):
        raise TemplateError("UNSUPPORTED_FIELD_TYPE", address, "field must be leaf text")
    if current.text is None:
        if not nullable:
            raise TemplateError("UNSUPPORTED_FIELD_TYPE", address, "field text is null")
        return None, address
    return current.text, address


def extract_xml(raw: bytes, template, *, source: str | None = None) -> dict:
    validate_xml_template(template)
    root = parse_xml(raw)
    wanted = "{" + template["namespace"] + "}" + template["documentKind"]
    if root.tag != wanted:
        if root.tag.rsplit("}", 1)[-1] == template["documentKind"]:
            raise TemplateError("UNSUPPORTED_NAMESPACE", "/", "namespace does not match the template")
        raise TemplateError("UNSUPPORTED_DOCUMENT_KIND", element_path(root, root),
                            "document element kind does not match the template")
    tokens = template["records"].lstrip("/").split("/")
    if tokens and tokens[0] == template["documentKind"]:
        tokens = tokens[1:]
    current = [root]
    for token in tokens:
        current = [child for node in current for child in list(node)
                   if child.tag == "{" + template["namespace"] + "}" + token]
    if not current:
        raise TemplateError("UNSUPPORTED_STRUCTURE", template["records"], "records path found nothing")
    records = []
    for record in current:
        matched = True
        for path, expected in template["where"].items():
            value, _ = lookup(root, record, path, template["namespace"], nullable=False)
            if value != expected:
                matched = False
                break
        if not matched:
            continue
        fields = {}
        for name, rule in template["fields"].items():
            value, address = lookup(root, record, rule["path"], template["namespace"],
                                    nullable=rule["nullable"])
            fields[name] = {"value": value, "xpath": address,
                            "locator": f"{source}#{address}" if source else address}
        records.append(fields)
    if not records:
        raise TemplateError("NO_MATCH", template["records"], "no records matched the template")
    return {"template": {"id": template["id"], "version": template["version"],
                         "sha256": template_sha256(template)},
            "source": source, "documentKind": template["documentKind"],
            "parseLimits": parse_limits("xml-namespaced"),
            "namespace": template["namespace"], "document": dict(root.attrib),
            "records": records, "filteredOut": len(current) - len(records)}


def extract_registered_xml(source_registry, delivery_id: int, source_id: str, template) -> dict:
    source, raw = source_registry.original(delivery_id, source_id)
    result = extract_xml(raw, template, source=source["path"])
    result["source"] = source
    result["deliveryId"] = delivery_id
    return result


__all__ = ["element_path", "extract_registered_xml", "extract_xml", "validate_xml_template"]
