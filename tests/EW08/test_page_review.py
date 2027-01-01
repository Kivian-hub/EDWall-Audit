"""Page location and uncertainty checks shared by browser and local inbox."""
import pytest

from tectum.audit.pdf_inbox import _needs_original


@pytest.mark.parametrize("finding", [
    {"tag": "РC-010"},
    {"tag": "PC-010", "literal": "РС-010"},
    {"tag": "PC- 010"},
    {"tag": "PC-010", "alternative": "PC-01O"},
    {"tag": "PC-010", "bounds": [.98, .15, .02, .05]},
    {"tag": "PC-010", "recognition": {"joined": True, "score": 96}},
    {"tag": "PC-010", "recognition": {"joined": False, "score": None}},
    {"tag": "CiW-010", "method": "ocr", "kind": "near"},
])
def test_disputed_readings_require_the_original(finding):
    assert _needs_original(finding)
    assert not _needs_original({"tag": "CW-010", "bounds": [.2, .2, .11, .13]})

