"""AU-8 minimal report templates: discipline, source, quality and dynamics."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tectum.audit import (REPORT_TEMPLATES, ReportTemplateError, build_report,
                          load_model, to_csv)

ROOT = Path(__file__).resolve().parents[3]
LEDGER = ROOT / ".local" / "checks" / "au7-issue-ledger" / "issue-ledger.json"

EXPECTED_COLUMNS = {
    "discipline": ["discipline", "cases", "blocking", "everReopened", "maxEpisode", "caseIds"],
    "source": ["supplierId", "scopeId", "ruleFamily", "cases", "blocking", "sourceRevisions", "caseIds"],
    "quality": ["state", "cases", "blocking", "reviewRequired", "caseIds"],
    "dynamics": ["run", "events", "new", "persisting", "corrected", "absent_pending_review",
                 "retired", "reopened", "review_required", "episodeIncrements"],
}


def snapshot():
    return json.loads(LEDGER.read_bytes())


def report(template):
    return build_report(template, snapshot(), load_model())


def test_four_report_templates_are_registered_and_rendered():
    assert set(REPORT_TEMPLATES) == set(EXPECTED_COLUMNS)
    for template, columns in EXPECTED_COLUMNS.items():
        value = report(template)
        assert value["schema"] == "au-8-local-report-1"
        assert value["template"]["id"] == template
        assert value["columns"] == columns
        assert value["rows"] and value["drilldown"] is True
        assert value["source"]["ledgerSchema"] == "au-7-issue-ledger-1"


def test_discipline_template_uses_cfihos_test_model_chain():
    rows = {row["discipline"]: row for row in report("discipline")["rows"]}
    assert set(rows) == {"Mechanical", "Unclassified"}
    assert rows["Mechanical"]["cases"] == 2 and rows["Mechanical"]["blocking"] == 1
    assert rows["Mechanical"]["everReopened"] == 1 and rows["Mechanical"]["maxEpisode"] == 2
    assert "mechanical equipment class" in rows["Mechanical"]["classChains"]["pump"]
    assert rows["Unclassified"]["cases"] == 1 and rows["Unclassified"]["blocking"] == 1
    all_ids = [cid for row in rows.values() for cid in row["caseIds"]]
    assert len(all_ids) == 3 and len(set(all_ids)) == 3


def test_source_quality_and_dynamics_reports_have_expected_snapshot_rows():
    sources = {row["ruleFamily"]: row for row in report("source")["rows"]}
    assert sources["pump-power"]["cases"] == 2 and sources["pump-power"]["blocking"] == 1
    assert sources["pump-power"]["sourceRevisions"] == ["R1", "R2"]
    assert sources["load-power"]["cases"] == 1 and sources["load-power"]["sourceRevisions"] == ["R2"]

    quality = {row["state"]: row for row in report("quality")["rows"]}
    assert set(quality) == {"new", "persisting", "retired"}
    assert quality["new"]["blocking"] == 1 and quality["persisting"]["blocking"] == 1
    assert quality["retired"]["blocking"] == 0
    assert report("quality")["totals"] == {"cases": 3, "blocking": 2, "reviewRequired": 0}

    dynamics = report("dynamics")
    by_run = {row["run"]: row for row in dynamics["rows"]}
    assert by_run["R1"]["new"] == 2
    assert by_run["R2"]["events"] == 3 and by_run["R2"]["corrected"] == 1
    assert by_run["R2"]["absent_pending_review"] == 1 and by_run["R2"]["new"] == 1
    assert by_run["R3-reopen"]["reopened"] == 1 and by_run["R3-reopen"]["episodeIncrements"] == 1
    assert by_run["R4-persist"]["persisting"] == 1
    assert by_run["decision"]["retired"] == 1
    assert dynamics["totals"] == {"runs": 5, "events": 8}


def test_report_csv_and_unknown_template_guard():
    csv_text = to_csv(report("quality"))
    assert csv_text.splitlines()[0].split(",") == EXPECTED_COLUMNS["quality"]
    assert "persisting,1,1,0,case-0c3c90814f5ebaca" in csv_text
    with pytest.raises(ReportTemplateError, match="UNKNOWN_REPORT_TEMPLATE"):
        build_report("unknown", snapshot(), load_model())
