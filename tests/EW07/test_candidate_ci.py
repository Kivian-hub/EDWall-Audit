"""Self-contained EW-07 candidate smoke tests (no legacy/.local fixtures required)."""
from pathlib import Path
import tectum.audit as audit
from tectum.audit import load_csv, ps01_profile, preview_profile, validate_profile
from tectum.audit.web import Workspace

ROOT=Path(__file__).resolve().parents[2]

def test_candidate_files_present():
    for name in ("README.md","LICENSE","NOTICE","CHANGELOG.md",".github/workflows/ci.yml","requirements-dev.txt","tools/ci_check.py","tools/scan_secrets.py"):
        p=ROOT/name
        assert p.is_file() and p.stat().st_size>0, name

def test_small_reconciliation_roundtrip(tmp_path: Path):
    work=tmp_path/"work.csv"; assignments=tmp_path/"assignments.csv"
    work.write_text("work_id,cost,currency\nW-1,10.50,CU\nW-2,20.00,CU\n",encoding="utf-8")
    assignments.write_text("assignment_id,work_id,contractor\na1,W-1,Contr-A\n",encoding="utf-8")
    profile=ps01_profile(work,assignments)
    validate_profile(profile)
    result=preview_profile(profile,load_csv(work,version="R2"),[load_csv(assignments,version="R2")])
    assert result["blocked"] is False
    assert result["totals"]["sourceRows"]==2
    assert result["totals"]["rightRows"]==1
    assert result["totals"]["matchedRowCount"]==1
    by_key={x["typedKey"][0]:x for x in result["sourceKeys"]}
    assert by_key["W-1"]["matches"]==1
    assert by_key["W-2"]["matches"]==0

def test_workspace_initializes_sqlite(tmp_path: Path):
    workspace=Workspace(tmp_path/"audit-ci.sqlite3","EW07-CI","demo")
    workspace.account("ci-author","author",workspace.scope,"ci-only-synthetic-password")
    assert workspace.scope=="demo"

def test_public_api_imports():
    for name in ("validate_profile","load_csv","ps01_profile","preview_profile","TemplateRegistry","IssueLedger","ReturnDataIntake","build_report"):
        assert hasattr(audit,name), name


def test_ntpath_reserved_names_python312_compat():
    from tectum.audit.windows_names import is_reserved_name as is_reserved
    for name in ("CON", "com1.txt", "NUL", "COM\u00b2", "aux .csv", " ."):
        assert is_reserved(name), name
    for name in ("normal.csv", ".", ".."):
        assert not is_reserved(name), name


def test_ew08_accessible_scroll_regions_and_community_files():
    web=ROOT/"src"/"tectum"/"audit"/"web_assets"
    index=(web/"index.html").read_text(encoding="utf-8")
    preview=(web/"preview.html").read_text(encoding="utf-8")
    assert index.count('class="scroll" role="region" aria-labelledby=')==2
    assert preview.count('class="scroll" role="region" aria-labelledby=')==1
    for name in (".github/CODEOWNERS",".github/pull_request_template.md",".github/ISSUE_TEMPLATE/bug_report.yml",".github/ISSUE_TEMPLATE/feature_request.yml",".github/ISSUE_TEMPLATE/config.yml","CONTRIBUTING.md","SECURITY.md"):
        p=ROOT/name; assert p.is_file() and p.stat().st_size>0, name
    codeowners = (ROOT / ".github/CODEOWNERS").read_text(encoding="utf-8")
    assert "* @Kivian-hub" in codeowners
