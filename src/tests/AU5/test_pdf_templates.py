"""AU-5 product PDF template tests: page text layout, locators and refusals."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from tectum.audit import (
    TemplateError,
    TemplateRegistry,
    extract_json,
    extract_pdf,
    extract_registered_original,
    template_kind,
    template_sha256,
    validate_template,
)
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main
from tectum.audit.web import Workspace


ROOT = Path(__file__).resolve().parents[3]
X_POS = [72, 162, 252, 342, 432]


def template(version="1.1.0"):
    return json.loads((ROOT / "tests" / "fixtures" / "audit-v1" / "au5-pdf" /
                       f"equipment-pdf-{version}.json").read_text(encoding="utf-8"))


def _pdf_string(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_command(x, y, text, size=10):
    return ("BT /F1 %d Tf 1 0 0 1 %s %s Tm (%s) Tj ET\n"
            % (size, x, y, _pdf_string(text)))


def pdf_bytes(layout):
    commands = []
    for y, cells in layout:
        for index, cell in enumerate(cells):
            commands.append(text_command(X_POS[index], y, cell, 16 if y == 740 else 10))
    content = "".join(commands).encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % number).encode("ascii") + body + b"\nendobj\n"
    xref_at = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objects) + 1, xref_at)).encode("ascii")
    return bytes(out)


R1_LAYOUT = [
    (740, ["EDWall AU-5 synthetic equipment PDF report"]),
    (720, ["Revision: R1"]),
    (704, ["Report ID: PDF-001"]),
    (688, ["Scope: equipment"]),
    (650, ["Tag", "Service", "Power", "Unit", "Reference"]),
    (630, ["EQ-01", "Pump", "110", "kW", "D-01"]),
    (610, ["EQ-02", "Fan", "20", "kW", "D-02"]),
    (590, ["EQ-03", "Motor", "30", "kW", "D-03"]),
    (570, ["EQ-04", "Valve", "40", "kW", "D-04"]),
    (530, ["END OF REPORT"]),
]
R2_LAYOUT = [
    (740, ["EDWall AU-5 synthetic equipment PDF report"]),
    (720, ["Distribution: internal"]),
    (704, ["Revision: R2"]),
    (688, ["Report ID: PDF-002"]),
    (672, ["Scope: equipment"]),
    (650, ["Power", "Unit", "Tag", "Service", "Reference"]),
    (630, ["40", "kW", "EQ-04", "Valve", "D-04"]),
    (610, ["160", "kW", "EQ-01", "Pump", "D-01"]),
    (590, ["55", "kW", "EQ-05", "Compressor", "D-05"]),
    (570, ["30", "kW", "EQ-03", "Motor", "D-03"]),
    (550, ["20", "kW", "EQ-02", "Fan", "D-02"]),
    (510, ["END OF REPORT"]),
]
R3_LAYOUT = R1_LAYOUT[:-1] + [
    (510, ["Tag", "Service", "Power", "Unit", "Reference"]),
    (490, ["EQ-99", "Spare", "5", "kW", "D-99"]),
    (450, ["END OF REPORT"]),
]
R4_LAYOUT = [(740, ["EDWall AU-5 synthetic equipment summary"])] + R1_LAYOUT[1:]
R5_LAYOUT = R1_LAYOUT[:-1] + [
    (550, ["EQ-01", "Pump", "110", "kW", "D-01"]),
    (510, ["END OF REPORT"]),
]


def test_pdf_template_kind_validation_and_dispatch():
    value = template()
    validate_template(value)
    assert template_kind(value) == "pdf-layout"
    assert template_kind(template("1.0.0")) == "pdf-layout"
    assert len(template_sha256(value)) == 64
    bad = deepcopy(value)
    bad["pageFields"]["revision"] = "^Revision: (?P<other>R[0-9]+)$"
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_PAGE_PATTERN"
    bad = deepcopy(value)
    bad["headerLabels"] = ["Tag", "Tag"]
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_HEADERS"
    bad = deepcopy(value)
    bad["titlePattern"] = "("
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_REGEX"
    with pytest.raises(TemplateError) as error:
        extract_json({}, value)
    assert error.value.code == "TEMPLATE_KIND_MISMATCH"


def test_extract_pdf_title_page_fields_table_and_locator_provenance():
    result = extract_pdf(pdf_bytes(R1_LAYOUT), template(), source="R1/report.pdf")
    assert result["documentKind"] == "equipment-report" and result["pageCount"] == 1
    assert result["title"] == {
        "value": "EDWall AU-5 synthetic equipment PDF report", "page": 1, "line": 1,
        "column": 1, "x": 72.0, "y": 740.0, "textItem": 1,
        "locator": "R1/report.pdf#page=1;line=1;column=1",
    }
    assert result["documentFields"]["revision"] == {
        "value": "R1", "page": 1, "line": 2, "column": 1, "x": 72.0, "y": 720.0,
        "textItem": 2, "locator": "R1/report.pdf#page=1;line=2;column=1",
    }
    assert result["documentFields"]["reportId"]["line"] == 3
    assert result["table"] == {
        "page": 1, "line": 5,
        "header": ["Tag", "Service", "Power", "Unit", "Reference"],
        "columns": {"equipment": 1, "service": 2, "power": 3, "unit": 4, "reference": 5},
    }
    assert len(result["records"]) == 4
    first = result["records"][0]
    assert first["equipment"] == {
        "value": "EQ-01", "page": 1, "line": 6, "column": 1, "x": 72.0,
        "y": 630.0, "textItem": 10, "locator": "R1/report.pdf#page=1;line=6;column=1",
    }
    assert first["power"]["value"] == "110" and first["power"]["x"] == 252.0
    assert first["reference"]["textItem"] == 14
    assert [row["equipment"]["value"] for row in result["records"]] == [
        "EQ-01", "EQ-02", "EQ-03", "EQ-04"
    ]


def test_extract_pdf_r2_reorders_columns_and_subset_version():
    same = template()
    first = extract_pdf(pdf_bytes(R1_LAYOUT), same, source="R1/report.pdf")
    second = extract_pdf(pdf_bytes(R2_LAYOUT), same, source="R2/report.pdf")
    assert second["table"] == {
        "page": 1, "line": 6,
        "header": ["Power", "Unit", "Tag", "Service", "Reference"],
        "columns": {"equipment": 3, "service": 4, "power": 1, "unit": 2, "reference": 5},
    }
    assert second["documentFields"]["revision"]["line"] == 3
    assert [row["equipment"]["value"] for row in second["records"]] == [
        "EQ-04", "EQ-01", "EQ-05", "EQ-03", "EQ-02"
    ]
    assert second["records"][0]["equipment"]["textItem"] == 13
    assert second["records"][1]["power"]["value"] == "160"
    assert second["records"][1]["power"]["line"] == 8
    assert second["records"][1]["power"]["x"] == 72.0
    low = extract_pdf(pdf_bytes(R1_LAYOUT), template("1.0.0"), source="R1/report.pdf")
    assert set(low["records"][0]) == {"equipment", "power"}
    assert low["records"] == [{key: row[key] for key in ("equipment", "power")}
                              for row in first["records"]]
    assert extract_pdf(pdf_bytes(R2_LAYOUT), same, source="R2/report.pdf") == second


def test_pdf_refusals_ambiguous_table_wrong_title_and_duplicate_key():
    with pytest.raises(TemplateError) as error:
        extract_pdf(pdf_bytes(R3_LAYOUT), template())
    assert error.value.code == "AMBIGUOUS_TABLE"
    assert error.value.locator == "page=1;line=5,page=1;line=10"
    with pytest.raises(TemplateError) as error:
        extract_pdf(pdf_bytes(R4_LAYOUT), template())
    assert (error.value.code, error.value.locator) == ("UNSUPPORTED_DOCUMENT_KIND", "/")
    with pytest.raises(TemplateError) as error:
        extract_pdf(pdf_bytes(R5_LAYOUT), template(), source="R5-duplicate-row/report.pdf")
    assert error.value.code == "DUPLICATE_KEY"
    assert error.value.locator == "R5-duplicate-row/report.pdf#page=1;line=10;column=1"


def add_source(root, body):
    path = root / "originals" / "R1" / "report.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "PDF-01", "supplier": "supplier-pdf",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "PDF-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "equipment-pdf", "action": "add", "path": "R1/report.pdf",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"),
                                LocalFiles(root / "originals").open)
    return registry, receipt


def test_pdf_error_leaves_state_unchanged(tmp_path):
    body = pdf_bytes(R5_LAYOUT)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    templates.register(template(), actor="tester")
    before = (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
              sha256(database.read_bytes()).hexdigest())
    with pytest.raises(TemplateError) as error:
        extract_registered_original(registry, receipt["id"], "equipment-pdf", template())
    assert error.value.code == "DUPLICATE_KEY"
    assert before == (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
                      sha256(database.read_bytes()).hexdigest())


def test_pdf_template_registry_source_link_and_cli(tmp_path, capsys):
    body = pdf_bytes(R1_LAYOUT)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    receipt_data = templates.register(template(), actor="tester")
    assert receipt_data["created"] is True
    assert receipt_data["sha256"] == template_sha256(template())
    assert templates.get("equipment-pdf", "1.1.0")["template"] == template()
    result = extract_registered_original(registry, receipt["id"], "equipment-pdf", template())
    assert result["source"]["originalRevision"] == "R1"
    assert result["source"]["sha256"] == sha256(body).hexdigest()
    assert result["deliveryId"] == receipt["id"]
    assert result["records"][0]["equipment"]["value"] == "EQ-01"

    assert main(["--db", str(database), "extract", "--registry", str(registry.path),
                 "--delivery", str(receipt["id"]), "--source", "equipment-pdf",
                 "--template", "equipment-pdf", "--version", "1.1.0"]) == 0
    cli_result = json.loads(capsys.readouterr().out)
    assert cli_result["records"] == result["records"]


def test_workspace_extract_template_dispatches_to_pdf(tmp_path):
    workspace = Workspace(tmp_path / "workspace.sqlite3", "PDF-01", "equipment")
    body = pdf_bytes(R1_LAYOUT)
    root = tmp_path / "originals"
    path = root / "R1" / "report.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "PDF-01", "supplier": "supplier-pdf",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "PDF-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "equipment-pdf", "action": "add", "path": "R1/report.pdf",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    receipt = workspace.sources.register(json.dumps(descriptor).encode("utf-8"),
                                          LocalFiles(root).open)
    workspace.templates.register(template(), actor="author")
    result = workspace.extract_template({
        "delivery": receipt["id"], "source": "equipment-pdf",
        "template": "equipment-pdf", "version": "1.1.0",
    })
    assert result["template"]["id"] == "equipment-pdf"
    assert result["table"]["line"] == 5
    assert result["records"][0]["equipment"]["locator"] == "R1/report.pdf#page=1;line=6;column=1"
    assert result["source"]["originalRevision"] == "R1"
