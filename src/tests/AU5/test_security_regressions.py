"""Focused regression tests for AU-C1, AU-H2, AU-H3, AU-H4, and AU-M1."""

from datetime import date
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from tectum.audit import docx_templates, pdf_templates, tabular, templates, xlsx_templates, xml_templates
from tectum.audit.inbound_register import InboundConflict, validate_e14_snapshot
from tectum.audit.issue_ledger import IssueLedger, IssueLedgerError
from tectum.audit.profile import load_csv
from tectum.audit.projection import ProjectionError, build_local_projection
from tectum.audit.registry_graph import RegistryGraphError, validate_registry_graph
from tectum.audit.report import calculate_report
from tectum.audit.server import AuditServer, digest
from tectum.audit.sources import SourceRegistry
from tectum.audit.standard_rules import StandardRuleError, evaluate_standard
from tectum.audit.templates import TemplateError, TemplateRegistry
from tectum.audit import ps01_profile

@pytest.fixture
def ps01_inputs(tmp_path):
    work = tmp_path / "work.csv"
    work.write_text("work_id,cost,currency\nW-1,125,USD\n", encoding="utf-8")
    assignments = tmp_path / "assignments.csv"
    assignments.write_text(
        "assignment_id,work_id,contractor\nA-1,W-1,CONTRACTOR-1\n",
        encoding="utf-8",
    )
    return work, assignments


def _row(status, decision_id=None):
    return {
        "objectId": "pos-1",
        "classId": "CFIHOS-30000521",
        "propertyId": "power",
        "raw": "160",
        "value": "160",
        "unit": "kW",
        "status": status,
        "decisionId": decision_id,
        "evidence": {
            "inputId": "PS-01-R1",
            "inputRevision": "R1",
            "fileSha256": "a" * 64,
            "locator": "doc#A1",
        },
    }


def test_au_c1_unit_conflict_sets_approval_blocked(ps01_inputs):
    work, assignments = ps01_inputs
    profile = ps01_profile(work, assignments)
    source = load_csv(work)
    right = [load_csv(assignments)]
    report = calculate_report(
        profile,
        source,
        right,
        scope="S",
        as_of="2026-12-25T00:00:00Z",
        options={
            "conversion": {
                "target": "EUR",
                "effectiveOn": date(2026, 12, 25).isoformat(),
                "version": "v1",
                "rates": [],
            }
        },
    )
    assert report["measures"]["conversion"]["status"] == "UNIT_CONFLICT"
    assert report["measures"]["conversion"]["value"] is None
    assert report["calculation"]["approvalBlocked"] is True


def test_au_c1_review_rejects_approval_blocked_when_not_hard_blocked(tmp_path, ps01_inputs):
    work, assignments = ps01_inputs
    server = AuditServer(tmp_path / "audit.sqlite3")
    profile = ps01_profile(work, assignments)
    saved = server.register(profile, expected=0, actor="author")
    job_id = server.enqueue(
        saved["id"], saved["revision"], work, [assignments],
        actor="author", scope="S", as_of="2026-12-25T00:00:00Z",
    )
    report_bytes = json.dumps({
        "calculation": {"blocked": False, "approvalBlocked": True},
        "comparison": {"status": "MATCH"},
    }).encode("utf-8")
    report_sha = digest(report_bytes)
    with server.db(write=True) as db:
        db.execute(
            "INSERT INTO artifact (job_id, name, sha, bytes) VALUES (?,?,?,?)",
            (job_id, "report.json", report_sha, report_bytes),
        )
        db.execute(
            "UPDATE job SET state='completed', report_sha=? WHERE id=?",
            (report_sha, job_id),
        )
    status = server.status(job_id)
    with pytest.raises(ValueError, match="REPORT_REQUIRES_CHANGES"):
        server.review(
            job_id, expected=status["revision"], actor="reviewer",
            decision="verified", reason="attempt", report_sha=report_sha,
        )


def test_au_h3_e12_rejects_disputed_field_with_agreed_row():
    with pytest.raises(ProjectionError, match="DISPUTED_FIELD_AGREED"):
        build_local_projection([_row("agreed", "DEC-1"), _row("disputed")], purpose="E12")


def test_au_h2_tabular_xml_bounded_read_ignores_spoofed_file_size(monkeypatch):
    monkeypatch.setattr(tabular, "MAX_XML_BYTES", 32)

    class FakeArchive:
        def getinfo(self, path):
            return SimpleNamespace(filename=path, file_size=4)

        def open(self, member):
            return BytesIO(b"<root>" + b"a" * 64 + b"</root>")

    with pytest.raises(ValueError, match="Oversized XLSX member"):
        tabular._xml(FakeArchive(), "xl/workbook.xml")


def test_au_h2_docx_bounded_read_ignores_spoofed_file_size(monkeypatch):
    monkeypatch.setattr(docx_templates, "MAX_XML_BYTES", 32)
    payload = b"<w:document xmlns:w='urn:w'><w:body>" + b"x" * 64 + b"</w:body></w:document>"

    class FakeZipFile:
        def __init__(self, fileobj):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def namelist(self):
            return [docx_templates.PART]

        def getinfo(self, path):
            return SimpleNamespace(filename=path, file_size=4)

        def open(self, info):
            return BytesIO(payload)

    monkeypatch.setattr(docx_templates, "ZipFile", FakeZipFile)
    with pytest.raises(TemplateError) as exc:
        docx_templates._read_document_part(b"unused")
    assert exc.value.code == "DOCUMENT_TOO_LARGE"


def test_au_h2_xlsx_rejects_huge_merge_and_handles_sparse_rows(monkeypatch):
    template = {
        "id": "t",
        "version": "1.0.0",
        "sheet": "S",
        "headerRows": [1, 2],
        "dataStartRow": 3,
        "key": ["tag"],
        "fields": {"tag": ["Group", "Tag"]},
    }
    huge_book = {
        "sheets": {
            "S": {
                "rows": {1: {"A": "Group"}, 2: {"A": "Tag"}},
                "merges": ["A1:Z5000"],
            }
        }
    }
    with pytest.raises(TemplateError) as exc:
        xlsx_templates._resolve_header(template, huge_book)
    assert exc.value.code == "INVALID_MERGE"

    sparse_book = {
        "sheets": {
            "S": {
                "rows": {1: {"A": "Group"}, 2: {"A": "Tag"}, 1_000_000: {"A": "EQ-01"}},
                "merges": [],
            }
        },
        "order": ["S"],
    }
    monkeypatch.setattr(xlsx_templates, "_read_workbook", lambda raw: sparse_book)
    result = xlsx_templates.extract_xlsx(b"unused", template)
    assert [row["row"] for row in result["records"]] == [1_000_000]
    assert result["records"][0]["tag"]["value"] == "EQ-01"


def test_au_m1_utf16_xml_rejected_in_xml_and_docx_templates():
    utf16 = '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE r><r/>'.encode("utf-16")
    with pytest.raises(TemplateError) as exc:
        xml_templates.parse_xml(utf16)
    assert exc.value.code == "UNSUPPORTED_XML_DECLARATION"

    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(docx_templates.PART, utf16)
    with pytest.raises(TemplateError) as exc:
        docx_templates._read_document_part(buffer.getvalue())
    assert exc.value.code == "UNSUPPORTED_XML_DECLARATION"


def test_au_m2_pdf_invalid_tm_coordinate_and_sanitized_worker_error(monkeypatch):
    with pytest.raises(TemplateError) as exc:
        pdf_templates.page_text_items("1 0 0 1 . -- Tm (Hello) Tj")
    assert exc.value.code == "INVALID_PDF_COORDINATE"

    drive = "C" + ":" + "\\"

    def fake_run(*args, **kwargs):
        return SimpleNamespace(
            returncode=2,
            stdout=b"",
            stderr=f"Traceback {drive}secret\\local\\path.py boom".encode("ascii"),
        )

    monkeypatch.setattr(templates.subprocess, "run", fake_run)
    with pytest.raises(TemplateError) as exc:
        templates._run_limited_worker("regex-text", {}, 5, "TIMEOUT")
    assert exc.value.code == "EXTRACTION_WORKER_FAILED"
    assert f"{drive}secret" not in exc.value.message
    assert "exit 2" in exc.value.message


def test_au_m3_select_job_switches_from_sources_tab():
    app_js = (Path(__file__).resolve().parents[2] / "tectum" / "audit" / "web_assets" / "app.js").read_text(
        encoding="utf-8"
    )
    fn_start = app_js.index("function selectJob(jobId)")
    fn_end = app_js.index("\n}", fn_start)
    body = app_js[fn_start:fn_end]
    assert 'if (tab === "sources") tab = "jobs";' in body
    assert body.index('tab = "jobs"') < body.index("refresh()")


def test_au_m4_issue_ledger_retired_stays_retired_and_sod_strips_creator():
    ledger = IssueLedger()
    obs = {
        "supplierId": "s1", "scopeId": "sc1", "ruleFamily": "rf",
        "subjectKind": "pump", "subjectId": "EQ-1", "propertyId": "power",
        "occurrenceId": 0, "outcome": "absent", "raisedBy": "  Alice  ",
    }
    changed = ledger.observe("R1", [obs])
    cid = changed[0]["caseId"]
    with pytest.raises(IssueLedgerError, match="SEPARATION_OF_DUTIES"):
        ledger.retire(cid, actor="alice", role="reviewer", basis="same person")
    ledger.retire(cid, actor="bob", role="reviewer", basis="approved removal")
    assert ledger.cases[cid]["state"] == "retired"
    ledger.observe("R2", [obs])
    assert ledger.cases[cid]["state"] == "retired"


def test_au_m4_inbound_snapshot_rejects_empty_model_revision_and_element_id():
    sha = "a" * 64
    with pytest.raises(InboundConflict, match="SNAPSHOT_MODEL_REVISION_REQUIRED"):
        validate_e14_snapshot(
            {"modelRevision": None, "objects": []},
            {"snapshot": {"snapshotSha256": sha, "modelRevision": None}, "links": []},
            e10_manifest_sha256=sha,
        )
    with pytest.raises(InboundConflict, match="E10_ELEMENT_ID_REQUIRED"):
        validate_e14_snapshot(
            {"modelRevision": "R1", "objects": [{"elementId": ""}]},
            {"snapshot": {"snapshotSha256": sha, "modelRevision": "R1"}, "links": []},
            e10_manifest_sha256=sha,
        )
    with pytest.raises(InboundConflict, match="E14_ELEMENT_ID_REQUIRED"):
        validate_e14_snapshot(
            {"modelRevision": "R1", "objects": [{"elementId": "E-1"}]},
            {"snapshot": {"snapshotSha256": sha, "modelRevision": "R1"}, "links": [{"elementId": None}]},
            e10_manifest_sha256=sha,
        )


def test_au_m4_standard_rules_rejects_duplicate_entity_and_non_finite_decimals():
    std = {"revision": "STD-1", "class_rules": [{"kind": "pump", "field": "power"}]}
    with pytest.raises(StandardRuleError, match="duplicate equipment entity_id"):
        evaluate_standard(
            std,
            [
                {"entity_id": "E1", "kind": "pump", "power": "10", "unit": "kW"},
                {"entity_id": "E1", "kind": "pump", "power": "20", "unit": "kW"},
            ],
        )
    for bad_value in ("Infinity", "NaN"):
        result = evaluate_standard(std, [{"entity_id": "E1", "kind": "pump", "power": bad_value, "unit": "kW"}])
        assert result["outcomes"]["E1"]["outcome"] == "fail"
        assert result["outcomes"]["E1"]["checks"][0]["code"] == "NOT_NUMERIC"


def test_au_m4_registry_graph_rejects_supersede_cycle_and_non_hex_sha():
    model = {"classes": [{"name": "Pump"}]}
    base = {
        "schema": "audit-registry-graph-1",
        "hierarchy": [{"id": "h1", "kind": "site", "name": "Site"}],
        "positions": [{"id": "p1", "name": "P1", "className": "Pump", "hierarchyId": "h1", "state": "absent_pending_review"}],
        "instances": [
            {"id": "i1", "positionId": "p1", "serial": "S1", "status": "retired", "supersededBy": "i2"},
            {"id": "i2", "positionId": "p1", "serial": "S2", "status": "retired", "supersededBy": "i1"},
        ],
        "documents": [],
    }
    with pytest.raises(RegistryGraphError, match="INSTANCE_SUPERSEDE_CYCLE"):
        validate_registry_graph(base, model)

    bad_sha = {
        **base,
        "instances": [{"id": "i1", "positionId": "p1", "serial": "S1", "status": "retired"}],
        "documents": [
            {"id": "d1", "number": "D1", "documentType": "spec", "revision": "R1",
             "status": "issued", "sha256": "z" * 64, "linkedObjectIds": []},
        ],
    }
    with pytest.raises(RegistryGraphError, match="DOCUMENT_SHA"):
        validate_registry_graph(bad_sha, model)


def test_au_m4_sqlite_wal_and_busy_timeout(tmp_path):
    audit = AuditServer(tmp_path / "audit.sqlite3")
    sources = SourceRegistry(tmp_path / "sources.sqlite3")
    tpls = TemplateRegistry(tmp_path / "templates.sqlite3")
    for ctx in (audit.db(), sources._db(), tpls._db()):
        with ctx as conn:
            assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
            assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
