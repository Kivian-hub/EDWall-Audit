"""Bounded PDF 1.4 text streams and simple, single-byte ToUnicode maps."""
from base64 import a85decode
import re
import zlib

from .templates import TemplateError

MAX_PAGE = 8 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_CMAP = 256 * 1024


def _stream(body, number, limit):
    header, separator, data = body.partition(b"stream")
    length = re.search(rb"/Length\s+([0-9]{1,9})\b", header)
    if not length:
        raise TemplateError("MISSING_LENGTH", str(number), "stream has no direct Length")
    if not separator or not data.startswith((b"\n", b"\r\n")):
        raise TemplateError("MISSING_STREAM", str(number), "stream not found")
    size = int(length[1])
    offset = 2 if data.startswith(b"\r\n") else 1
    content = data[offset:offset + size]
    if len(content) != size or not data[offset + size:].lstrip().startswith(b"endstream"):
        raise TemplateError("SHORT_STREAM", str(number), "stream length mismatch")
    filters = []
    if b"/Filter" in header:
        match = re.search(rb"/Filter\s*(\[[^]]{1,128}\]|/[A-Za-z0-9]+)", header)
        filters = re.findall(rb"/([A-Za-z0-9]+)", match[1]) if match else []
        if (filters not in ([b"FlateDecode"], [b"ASCII85Decode"],
                            [b"ASCII85Decode", b"FlateDecode"]) or b"/DecodeParms" in header):
            raise TemplateError("UNSUPPORTED_PDF_FILTER", str(number), "check the original manually")
    try:
        if b"ASCII85Decode" in filters:
            if len(content) > 2 * 1024 * 1024 or content.count(b"z") > MAX_PAGE // 8:
                raise TemplateError("DOCUMENT_TOO_LARGE", str(number), "ASCII85 input exceeds limit")
            content = a85decode(content.rstrip(), adobe=True)
        if b"FlateDecode" in filters:
            stream = zlib.decompressobj()
            content = stream.decompress(content, limit + 1)
            if len(content) <= limit and (not stream.eof or stream.unused_data):
                raise ValueError("incomplete or concatenated Flate stream")
    except (ValueError, zlib.error) as exc:
        if isinstance(exc, TemplateError):
            raise
        raise TemplateError("INVALID_PDF_STREAM", str(number), str(exc)) from exc
    if len(content) > limit:
        raise TemplateError("DOCUMENT_TOO_LARGE", str(number), "decoded stream exceeds limit")
    return content


def _charset(raw, number):
    if b"beginbfrange" in raw or b"beginbfchar" not in raw:
        raise TemplateError("UNSUPPORTED_PDF_ENCODING", str(number), "expected single-byte bfchar")
    mapping = {}
    for block in raw.split(b"beginbfchar")[1:]:
        for line in block.partition(b"endbfchar")[0].splitlines():
            if not line.strip():
                continue
            pair = re.fullmatch(rb"\s*<([\da-fA-F]{2})>\s*<([\da-fA-F]{4})>\s*", line)
            if not pair or int(pair[1], 16) in mapping or 0xD800 <= int(pair[2], 16) <= 0xDFFF:
                raise TemplateError("UNSUPPORTED_PDF_ENCODING", str(number), "unsupported Unicode map")
            mapping[chr(int(pair[1], 16))] = chr(int(pair[2], 16))
    return mapping


def read_pages(objects, page_numbers):
    remaining = MAX_TOTAL
    maps = {}
    if len(page_numbers) > 512:
        raise TemplateError("DOCUMENT_TOO_LARGE", "", "too many pages")
    for page in page_numbers:
        body = objects[page]
        match = re.search(rb"/Contents\s+(\d{1,9})\s+0\s+R", body)
        if not match or int(match[1]) not in objects:
            raise TemplateError("MISSING_CONTENTS", str(page), "expected one direct stream reference")
        number = int(match[1])
        content = _stream(objects[number], number, min(remaining, MAX_PAGE))
        remaining -= len(content)
        ref = re.search(rb"/Font\s+(\d{1,9})\s+0\s+R", body)
        resources = objects.get(int(ref[1]), b"") if ref else body
        if len(resources) > MAX_CMAP:
            raise TemplateError("DOCUMENT_TOO_LARGE", str(page), "font dictionary exceeds limit")
        fonts = {}
        for name, ref in re.findall(rb"/([\w+.-]+)\s+(\d{1,9})\s+0\s+R", resources):
            font = objects.get(int(ref), b"")
            if not re.search(rb"/Type\s*/Font\b", font[:4096]):
                continue
            if len(font) > MAX_CMAP or len(fonts) >= 128:
                raise TemplateError("DOCUMENT_TOO_LARGE", str(page), "font limit")
            target = re.search(rb"/ToUnicode\s+(\d{1,9})\s+0\s+R", font)
            if not target:
                if b"/TrueType" in font or b"/Type0" in font:
                    raise TemplateError("UNSUPPORTED_PDF_ENCODING", str(page), "no usable ToUnicode map")
                continue
            key = int(target[1])
            if key not in maps:
                raw = _stream(objects.get(key, b""), key, min(remaining, MAX_CMAP))
                remaining -= len(raw)
                maps[key] = _charset(raw, key)
            fonts[name.decode("ascii")] = maps[key]
        yield content.decode("latin-1"), fonts
