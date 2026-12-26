"""AU-5 product XLSX two-row header template tests."""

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
    extract_json,
    extract_registered_original,
    extract_xlsx,
    template_kind,
    template_sha256,
    validate_template,
)
from tectum.audit.profile import column_letter
from tectum.audit.sources import LocalFiles, SourceRegistry
from tectum.audit.template_cli import main
from tectum.audit.web import Workspace


ROOT = Path(__file__).resolve().parents[3]
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"


def template(version="1.1.0"):
    return json.loads((ROOT / "tests" / "fixtures" / "audit-v1" / "au5-xlsx" /
                       f"equipment-two-row-{version}.json").read_text(encoding="utf-8"))


def workbook_bytes(rows, merges=("A1:B1", "C1:D1")):
    """Minimal two-sheet XLSX matching the verified AU-5 XLSX probe."""
    sheets = [
        {"name": "Readme", "rows": [["Synthetic AU-5 XLSX probe"], ["Other sheet."]], "merges": []},
        {"name": "Equipment", "rows": rows, "merges": list(merges)},
    ]
    content = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{content}.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    members = {
        "[Content_Types].xml": (
            f'<Types xmlns="{PKG}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{content}.sheet.main+xml"/>'
            f'{overrides}</Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{PKG}/relationships">'
            f'<Relationship Id="rId1" Type="{REL_NS}/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{NS}" xmlns:r="{REL_NS}"><sheets>'
            + "".join(f'<sheet name="{escape(sheet["name"])}" sheetId="{i}" r:id="rId{i}"/>'
                      for i, sheet in enumerate(sheets, 1))
            + '</sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{PKG}/relationships">'
            + "".join(
                f'<Relationship Id="rId{i}" Type="{REL_NS}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                for i in range(1, len(sheets) + 1)
            )
            + '</Relationships>'
        ),
    }
    for i, sheet in enumerate(sheets, 1):
        row_parts = []
        for number, row in enumerate(sheet["rows"], 1):
            cells = []
            for index, value in enumerate(row, 1):
                if value is None:
                    continue
                address = f"{column_letter(index)}{number}"
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    cells.append(f'<c r="{address}"><v>{value}</v></c>')
                else:
                    cells.append(
                        f'<c r="{address}" t="inlineStr"><is><t xml:space="preserve">'
                        f'{escape(str(value))}</t></is></c>'
                    )
            row_parts.append(f'<row r="{number}">{"".join(cells)}</row>')
        merge_xml = ""
        if sheet["merges"]:
            merge_xml = (f'<mergeCells count="{len(sheet["merges"])}">'
                         + "".join(f'<mergeCell ref="{ref}"/>' for ref in sheet["merges"])
                         + '</mergeCells>')
        members[f"xl/worksheets/sheet{i}.xml"] = (
            f'<worksheet xmlns="{NS}"><sheetData>{"".join(row_parts)}</sheetData>{merge_xml}</worksheet>'
        )
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            info = ZipInfo(name)
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data.encode("utf-8"))
    return buffer.getvalue()


R1_ROWS = [
    ["Equipment", None, "Rating", None, "Document"],
    ["Tag", "Service", "Power", "Unit", "Ref"],
    ["EQ-01", "Pump", 110, "kW", "D-01"],
    ["EQ-02", "Fan", 20, "kW", "D-02"],
    ["EQ-03", "Motor", 30, "kW", "D-03"],
    ["EQ-04", "Valve", 40, "kW", "D-04"],
]
R2_ROWS = [
    ["Rating", None, "Equipment", None, "Document"],
    ["Power", "Unit", "Tag", "Service", "Ref"],
    [160, "kW", "EQ-01", "Pump", "D-01"],
    [20, "kW", "EQ-02", "Fan", "D-02"],
    [30, "kW", "EQ-03", "Motor", "D-03"],
    [40, "kW", "EQ-04", "Valve", "D-04"],
    [55, "kW", "EQ-05", "Compressor", "D-05"],
]
AMBIGUOUS_ROWS = [row + extra for row, extra in zip(R1_ROWS, [
    ["Rating"], ["Power"], [999], [998], [997], [996],
])]


def test_xlsx_template_kind_validation_and_dispatch():
    value = template()
    validate_template(value)
    assert template_kind(value) == "xlsx-two-row"
    assert template_kind(template("1.0.0")) == "xlsx-two-row"
    assert len(template_sha256(value)) == 64
    bad = deepcopy(value)
    bad["headerRows"] = [1, 3]
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE"
    bad = deepcopy(value)
    bad["fields"]["power"] = ["Rating"]
    with pytest.raises(TemplateError) as error:
        validate_template(bad)
    assert error.value.code == "INVALID_TEMPLATE_FIELD"
    with pytest.raises(TemplateError) as error:
        extract_json({}, value)
    assert error.value.code == "TEMPLATE_KIND_MISMATCH"


def test_extract_xlsx_resolves_two_row_header_and_cell_provenance():
    result = extract_xlsx(workbook_bytes(R1_ROWS), template(), source="R1/workbook.xlsx")
    assert result["sheet"] == "Equipment"
    assert result["workbookSheets"] == ["Readme", "Equipment"]
    assert result["headerRows"] == [1, 2] and result["dataStartRow"] == 3
    assert result["columns"]["equipment"]["column"] == "A"
    assert result["columns"]["equipment"]["topAnchor"] == "A1"
    assert result["columns"]["equipment"]["leafCell"] == "A2"
    assert result["columns"]["power"] == {
        "path": ["Rating", "Power"], "column": "C", "topAnchor": "C1", "leafCell": "C2"
    }
    assert [record["power"]["value"] for record in result["records"]] == [110, 20, 30, 40]
    assert result["records"][0]["equipment"] == {
        "value": "EQ-01", "sheet": "Equipment", "cell": "A3",
        "locator": "R1/workbook.xlsx#Equipment!A3",
    }
    assert result["records"][0]["power"]["locator"] == "R1/workbook.xlsx#Equipment!C3"
    assert result["extraHeaders"] == []
    assert result["template"]["sha256"] == template_sha256(template())


def test_extract_xlsx_reordered_columns_with_same_template_and_subset_version():
    same = template()
    first = extract_xlsx(workbook_bytes(R1_ROWS), same, source="R1/workbook.xlsx")
    second = extract_xlsx(workbook_bytes(R2_ROWS), same, source="R2/workbook.xlsx")
    assert second["columns"]["equipment"]["column"] == "C"
    assert second["columns"]["power"]["column"] == "A"
    assert second["records"][0]["power"]["value"] == 160
    assert second["records"][0]["equipment"]["locator"] == "R2/workbook.xlsx#Equipment!C3"
    assert second["records"][0]["power"]["locator"] == "R2/workbook.xlsx#Equipment!A3"
    assert [record["equipment"]["value"] for record in second["records"]] == [
        "EQ-01", "EQ-02", "EQ-03", "EQ-04", "EQ-05"
    ]
    low = extract_xlsx(workbook_bytes(R1_ROWS), template("1.0.0"), source="R1/workbook.xlsx")
    assert set(low["records"][0]) == {"row", "equipment", "power"}
    assert low["records"] == [{key: row[key] for key in ("row", "equipment", "power")}
                              for row in first["records"]]
    assert len(low["extraHeaders"]) == 3
    assert extract_xlsx(workbook_bytes(R2_ROWS), same, source="R2/workbook.xlsx") == second


def test_xlsx_ambiguous_header_refused_and_missing_header_named():
    with pytest.raises(TemplateError) as error:
        extract_xlsx(workbook_bytes(AMBIGUOUS_ROWS), template())
    assert error.value.code == "AMBIGUOUS_HEADER"
    assert error.value.locator == "Rating → Power"
    assert "C2 and F2" in error.value.message
    missing = deepcopy(template())
    missing["fields"]["voltage"] = ["Rating", "Voltage"]
    with pytest.raises(TemplateError) as error:
        extract_xlsx(workbook_bytes(R1_ROWS), missing)
    assert error.value.code == "MISSING_HEADER"
    assert "voltage" in error.value.locator


def add_source(root, body):
    path = root / "originals" / "R1" / "workbook.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "XLSX-01", "supplier": "supplier-x",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "XLSX-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "workbook", "action": "add", "path": "R1/workbook.xlsx",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    registry = SourceRegistry(root / "sources.sqlite3")
    receipt = registry.register(json.dumps(descriptor).encode("utf-8"),
                               LocalFiles(root / "originals").open)
    return registry, receipt


def test_xlsx_template_registry_source_link_and_cli(tmp_path, capsys):
    body = workbook_bytes(R1_ROWS)
    registry, receipt = add_source(tmp_path, body)
    database = tmp_path / "templates.sqlite3"
    templates = TemplateRegistry(database)
    receipt_data = templates.register(template(), actor="tester")
    assert receipt_data["created"] is True
    assert receipt_data["sha256"] == template_sha256(template())
    assert templates.get("equipment-two-row", "1.1.0")["template"] == template()
    result = extract_registered_original(registry, receipt["id"], "workbook", template())
    assert result["source"]["originalRevision"] == "R1"
    assert result["source"]["sha256"] == sha256(body).hexdigest()
    assert result["deliveryId"] == receipt["id"]
    assert result["records"][0]["equipment"]["value"] == "EQ-01"
    before = (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
              sha256(database.read_bytes()).hexdigest())
    with pytest.raises(TemplateError) as error:
        extract_registered_original(registry, receipt["id"], "workbook",
                                    {**template(), "fields": {**template()["fields"],
                                                              "voltage": ["Rating", "Voltage"]}})
    assert error.value.code == "MISSING_HEADER"
    after = (sha256((tmp_path / "sources.sqlite3").read_bytes()).hexdigest(),
             sha256(database.read_bytes()).hexdigest())
    assert before == after

    file = tmp_path / "template.json"
    file.write_text(json.dumps(template()), encoding="utf-8")
    assert main(["--db", str(database), "register", str(file), "--actor", "tester"]) == 0
    assert json.loads(capsys.readouterr().out)["created"] is False
    assert main(["--db", str(database), "extract", "--registry", str(registry.path),
                 "--delivery", str(receipt["id"]), "--source", "workbook",
                 "--template", "equipment-two-row", "--version", "1.1.0"]) == 0
    cli_result = json.loads(capsys.readouterr().out)
    assert cli_result["records"] == result["records"]


def test_workspace_extract_template_dispatches_to_xlsx(tmp_path):
    workspace = Workspace(tmp_path / "workspace.sqlite3", "XLSX-01", "equipment")
    body = workbook_bytes(R1_ROWS)
    root = tmp_path / "originals"
    path = root / "R1" / "workbook.xlsx"
    path.parent.mkdir(parents=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": "XLSX-01", "supplier": "supplier-x",
        "scope": "equipment", "discipline": "mechanical", "stage": "design",
        "generation": "XLSX-probe", "revision": "R1", "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "workbook", "action": "add", "path": "R1/workbook.xlsx",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    receipt = workspace.sources.register(json.dumps(descriptor).encode("utf-8"),
                                          LocalFiles(root).open)
    workspace.templates.register(template(), actor="author")
    result = workspace.extract_template({
        "delivery": receipt["id"], "source": "workbook",
        "template": "equipment-two-row", "version": "1.1.0",
    })
    assert result["template"]["id"] == "equipment-two-row"
    assert result["records"][0]["equipment"]["locator"] == "R1/workbook.xlsx#Equipment!A3"
    assert result["source"]["originalRevision"] == "R1"
