"""AU-5 product DOCX template tests: paragraphs, tables, locators, refusals."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest

from tectum.audit import (
    TemplateError,
    TemplateRegistry,
    extract_docx,
    extract_json,
    extract_registered_original,
    template_kind,
    template_sha256,
    validate_template,
)
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main
from tectum.audit.web import Workspace


ROOT = Path(__file__).resolve().parents[3]
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"


def template(version="1.1.0"):
    return json.loads((ROOT / "tests" / "fixtures" / "audit-v1" / "au5-docx" /
                       f"equipment-docx-{version}.json").read_text(encoding="utf-8"))


def _paragraph_xml(text):
    return ('<w:p><w:r><w:t xml:space="preserve">' + escape(text)
            + '</w:t></w:r></w:p>')


def _table_xml(rows):
    out = ['<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid>']
    out.extend('<w:gridCol w:w="2000"/>' for _ in rows[0])
    out.append('</w:tblGrid>')
    for row in rows:
        out.append('<w:tr>')
        for value in row:
            out.append('<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr>')
            out.append(_paragraph_xml(value))
            out.append('</w:tc>')
        out.append('</w:tr>')
    out.append('</w:tbl>')
    return ''.join(out)


def docx_bytes(blocks):
    body = [_paragraph_xml(value) if kind == "p" else _table_xml(value)
            for kind, value in blocks]
    body.append('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>')
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<w:document xmlns:w="{W}" xmlns:r="{REL}"><w:body>'
                + ''.join(body) + '</w:body></w:document>')
    content_types = (f'<Types xmlns="{PKG}/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/word/document.xml" '
                     'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                     '</Types>')
    root_rels = (f'<Relationships xmlns="{PKG}/relationships">'
                 f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/>'
                 '</Relationships>')
    members = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "word/document.xml": document,
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{PKG}/relationships"/>',
    }
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            info = ZipInfo(name)
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data.encode("utf-8"))
    return buffer.getvalue()


R1_BLOCKS = [
    ("p", "EDWall AU-5 synthetic equipment report"),
    ("p", "Revision: R1"),
    ("p", "Report ID: DOCX-001"),
    ("p", "Scope: equipment"),
    ("tbl", [
        ["Tag", "Service", "Power", "Unit", "Reference"],
        ["EQ-01", "Pump", "110", "kW", "D-01"],
        ["EQ-02", "Fan", "20", "kW", "D-02"],
        ["EQ-03", "Motor", "30", "kW", "D-03"],
        ["EQ-04", "Valve", "40", "kW", "D-04"],
    ]),
    ("p", "End of report."),
]
R2_BLOCKS = [
    ("p", "EDWall AU-5 synthetic equipment report"),
    ("p", "Distribution: internal"),
    ("p", "Revision: R2"),
    ("p", "Report ID: DOCX-002"),
    ("p", "Scope: equipment"),
    ("tbl", [
        ["Note", "Value"],
        ["Synthetic", "true"],
        ["Distribution", "internal"],
    ]),
    ("tbl", [
        ["Power", "Unit", "Tag", "Service", "Reference"],
        ["40", "kW", "EQ-04", "Valve", "D-04"],
        ["160", "kW", "EQ-01", "Pump", "D-01"],
        ["55", "kW", "EQ-05", "Compressor", "D-05"],
        ["30", "kW", "EQ-03", "Motor", "D-03"],
        ["20", "kW", "EQ-02", "Fan", "D-02"],
    ]),
    ("p", "End of report."),
]
R3_BLOCKS = (R1_BLOCKS[:-1] + [("tbl", [
    ["Tag", "Service", "Power", "Unit", "Reference"],
    ["EQ-99", "Spare", "5", "kW", "D-99"],
])] + [R1_BLOCKS[-1]])
R4_BLOCKS = [("p", "EDWall AU-5 synthetic equipment summary")] + list(R1_BLOCKS[1:])
R5_BLOCKS = list(R1_BLOCKS)
R5_BLOCKS[4] = ("tbl", R1_BLOCKS[4][1] + [["EQ-04", "Valve", "40", "kW", "D-04"]])


def test_docx_template_kind_validation_and_dispatch():
    value = template()
    validate_template(value)
    assert template_kind(value) == "docx-report"
    assert template_kind(template("1.0.0")) == "docx-report"
    assert len(template_sha256(value)) == 64
    bad = deepcopy(value)
    bad["titlePattern"] = "("
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_REGEX"
    bad = deepcopy(value)
    bad["paragraphFields"]["revision"] = "^Revision: (?P<other>R[0-9]+)$"
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_PARAGRAPH_PATTERN"
    bad = deepcopy(value)
    bad["fields"]["unit"] = "Power"
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_FIELD"
    with pytest.raises(TemplateError) as error:
        extract_json({}, value)
    assert error.value.code == "TEMPLATE_KIND_MISMATCH"


def test_extract_docx_paragraphs_table_and_locator_provenance():
    result = extract_docx(docx_bytes(R1_BLOCKS), template(), source="R1/equipment.docx")
    assert result["documentKind"] == "equipment-report" and result["part"] == "word/document.xml"
    assert result["tableIndex"] == 1
    assert result["header"] == ["Tag", "Service", "Power", "Unit", "Reference"]
    assert result["documentFields"]["revision"] == {
        "value": "R1", "part": "word/document.xml", "paragraph": 2,
        "locator": "R1/equipment.docx#word/document.xml!p[2]",
    }
    assert result["documentFields"]["reportId"]["paragraph"] == 3
    assert len(result["records"]) == 4
    first = result["records"][0]
    assert first["equipment"] == {
        "value": "EQ-01", "part": "word/document.xml", "table": 1, "row": 2,
        "cell": 1, "paragraph": 1,
        "locator": "R1/equipment.docx#word/document.xml!tbl[1]/tr[2]/tc[1]/p[1]",
    }
    assert first["power"]["cell"] == 3 and first["power"]["value"] == "110"
    assert first["reference"]["cell"] == 5 and first["reference"]["value"] == "D-01"
    assert [row["equipment"]["value"] for row in result["records"]] == [
        "EQ-01", "EQ-02", "EQ-03", "EQ-04"
    ]


def test_extract_docx_r2_selects_second_table_and_subset_version():
    same = template()
    first = extract_docx(docx_bytes(R1_BLOCKS), same, source="R1/equipment.docx")
    second = extract_docx(docx_bytes(R2_BLOCKS), same, source="R2/equipment.docx")
    assert second["tableIndex"] == 2
    assert second["header"] == ["Power", "Unit", "Tag", "Service", "Reference"]
    assert second["documentFields"]["revision"]["paragraph"] == 3
    assert second["documentFields"]["reportId"]["paragraph"] == 4
    assert [row["equipment"]["value"] for row in second["records"]] == [
        "EQ-04", "EQ-01", "EQ-05", "EQ-03", "EQ-02"
    ]
    assert second["records"][1]["power"]["value"] == "160"
    assert second["records"][0]["equipment"]["locator"] == (
        "R2/equipment.docx#word/document.xml!tbl[2]/tr[2]/tc[3]/p[1]"
    )
    low = extract_docx(docx_bytes(R1_BLOCKS), template("1.0.0"), source="R1/equipment.docx")
    assert set(low["records"][0]) == {"equipment", "power"}
    assert low["records"] == [{key: row[key] for key in ("equipment", "power")}
                              for row in first["records"]]
    assert extract_docx(docx_bytes(R2_BLOCKS), same, source="R2/equipment.docx") == second


def test_docx_refusals_ambiguous_table_wrong_title_and_duplicate_key():
    with pytest.raises(TemplateError) as error:
        extract_docx(docx_bytes(R3_BLOCKS), template())
    assert error.value.code == "AMBIGUOUS_TABLE"
    assert error.value.locator == "word/document.xml!tbl[1],word/document.xml!tbl[2]"
    with pytest.raises(TemplateError) as error:
        extract_docx(docx_bytes(R4_BLOCKS), template())
    assert (error.value.code, error.value.locator) == ("UNSUPPORTED_DOCUMENT_KIND", "/")
    with pytest.raises(TemplateError) as error:
        extract_docx(docx_bytes(R5_BLOCKS), template(), source="R5-duplicate-row/equipment.docx")
    assert error.value.code == "DUPLICATE_KEY"
    assert error.value.locator == (
        "R5-duplicate-row/equipment.docx#word/document.xml!tbl[1]/tr[6]/tc[1]/p[1]"
    )


def add_source(root, body):
    path = root / "originals" / "R1" / "equipment.docx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "DOCX-01", "supplier": "supplier-docx",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "DOCX-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "equipment-docx", "action": "add", "path": "R1/equipment.docx",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"),
                                LocalFiles(root / "originals").open)
    return registry, receipt


def test_docx_error_leaves_state_unchanged(tmp_path):
    body = docx_bytes(R5_BLOCKS)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    templates.register(template(), actor="tester")
    before = (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
              sha256(database.read_bytes()).hexdigest())
    with pytest.raises(TemplateError) as error:
        extract_registered_original(registry, receipt["id"], "equipment-docx", template())
    assert error.value.code == "DUPLICATE_KEY"
    assert before == (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
                      sha256(database.read_bytes()).hexdigest())


def test_docx_template_registry_source_link_and_cli(tmp_path, capsys):
    body = docx_bytes(R1_BLOCKS)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    receipt_data = templates.register(template(), actor="tester")
    assert receipt_data["created"] is True
    assert receipt_data["sha256"] == template_sha256(template())
    assert templates.get("equipment-docx", "1.1.0")["template"] == template()
    result = extract_registered_original(registry, receipt["id"], "equipment-docx", template())
    assert result["source"]["originalRevision"] == "R1"
    assert result["source"]["sha256"] == sha256(body).hexdigest()
    assert result["deliveryId"] == receipt["id"]
    assert result["records"][0]["equipment"]["value"] == "EQ-01"

    assert main(["--db", str(database), "extract", "--registry", str(registry.path),
                 "--delivery", str(receipt["id"]), "--source", "equipment-docx",
                 "--template", "equipment-docx", "--version", "1.1.0"]) == 0
    cli_result = json.loads(capsys.readouterr().out)
    assert cli_result["records"] == result["records"]


def test_workspace_extract_template_dispatches_to_docx(tmp_path):
    workspace = Workspace(tmp_path / "workspace.sqlite3", "DOCX-01", "equipment")
    body = docx_bytes(R1_BLOCKS)
    root = tmp_path / "originals"
    path = root / "R1" / "equipment.docx"
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "DOCX-01", "supplier": "supplier-docx",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "DOCX-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "equipment-docx", "action": "add", "path": "R1/equipment.docx",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    receipt = workspace.sources.register(json.dumps(descriptor).encode("utf-8"),
                                          LocalFiles(root).open)
    workspace.templates.register(template(), actor="author")
    result = workspace.extract_template({
        "delivery": receipt["id"], "source": "equipment-docx",
        "template": "equipment-docx", "version": "1.1.0",
    })
    assert result["template"]["id"] == "equipment-docx"
    assert result["tableIndex"] == 1
    assert result["records"][0]["equipment"]["locator"] == (
        "R1/equipment.docx#word/document.xml!tbl[1]/tr[2]/tc[1]/p[1]"
    )
    assert result["source"]["originalRevision"] == "R1"
