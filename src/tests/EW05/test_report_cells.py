from csv import DictReader
from email.message import Message
from io import StringIO
from types import SimpleNamespace

import pytest

from tectum.audit.report import compare_detail, detail_csv
from tectum.audit.web import Handler, Refused


@pytest.mark.parametrize("value", ["=1", " \t+2", "\rtext", " \ntext", "  @name", "-2+3", "'=1", "\ufeff  =2"])
def test_quoted_cells_remain_distinct_and_reconcile(value):
    report = {"details": [{"record": value, "sourceKey": "01-10-CW-P-101A"}],
              "calculation": {"approvalBlocked": False}}
    exported = detail_csv(report)
    row = next(DictReader(StringIO(exported, newline="")))
    assert row["record"] == "'" + value
    assert row["sourceKey"] == "01-10-CW-P-101A"
    assert report["details"][0]["record"] == value
    assert compare_detail(report, exported)["status"] == "MATCH"
    report["details"][0]["record"] = "'" + value
    assert compare_detail(report, exported)["status"] == "VIEW_MISMATCH"


@pytest.mark.parametrize("size", ["", "1.0", "+2", "１", "9"*15])
def test_body_size_errors_are_handled_before_reading(size):
    headers = Message()
    headers["Content-Length"] = size
    with pytest.raises(Refused) as exc:
        Handler.read_upload(SimpleNamespace(headers=headers))
    assert exc.value.status == 400
    assert exc.value.code == "INVALID_BODY_SIZE"
