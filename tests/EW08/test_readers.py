"""Current reader behavior without private probe databases or web services."""
from hashlib import sha256
import json
from pathlib import Path
import zlib

import pytest

from tectum.audit import TemplateError, extract_pdf
from tectum.audit.pdf_streams import _charset, _stream
from tectum.audit.pdf_templates import page_text_items

BASE = Path(__file__).resolve().parents[1] / "fixtures"
FIXTURES = BASE / "audit-v1"
PDF = FIXTURES / "au5-pdf"


def test_fixture_set_matches_exact_inventory():
    files = {p.relative_to(FIXTURES).as_posix(): sha256(p.read_bytes()).hexdigest()
             for p in FIXTURES.rglob("*") if p.is_file()}
    assert files == json.loads((BASE / "manifest-v1.json").read_bytes())


@pytest.mark.parametrize("name", ["control-en-0", "control-en-1", "control-ru-0", "control-ru-1"])
def test_pdf_streams_and_unicode_map_retain_page_and_values(name):
    template = json.loads((PDF / "controls.json").read_bytes())[name]
    result = extract_pdf((PDF / (name + ".pdf")).read_bytes(), template, source="input.pdf")
    row, = result["records"]
    assert row["Tag"]["value"] == "0101-P-101"
    assert row["head"]["value"] == "35"
    assert row["head"]["locator"] == "input.pdf#page=1;line=4;column=2"


def test_decoded_stream_size_and_error_causes():
    payload = zlib.compress(b"A" * 4096)
    raw = b"<< /Filter /FlateDecode /Length %d >>\nstream\n" % len(payload) + payload + b"\nendstream"
    assert _stream(raw, 1, 4096) == b"A" * 4096
    with pytest.raises(TemplateError, match="DOCUMENT_TOO_LARGE"):
        _stream(raw, 1, 4095)
    with pytest.raises(TemplateError, match="UNSUPPORTED_PDF_FILTER"):
        _stream(raw.replace(b"FlateDecode", b"DCTDecode"), 1, 4096)
    with pytest.raises(TemplateError, match="UNSUPPORTED_PDF_ENCODING"):
        _charset(b"1 beginbfrange", 2)
    with pytest.raises(TemplateError, match="NO_TEXT"):
        page_text_items("q /Image1 Do Q")
    with pytest.raises(TemplateError, match="UNSUPPORTED_PDF_ENCODING"):
        page_text_items("BT [<0001>] TJ ET")
