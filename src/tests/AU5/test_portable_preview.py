"""AU-5 Portable preview bundle contract."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[3]


def test_portable_preview_is_bundled_in_the_offline_standalone_html():
    # build.py requires its output inside Audit.  A pytest tmp_path is not
    # inside Audit when the default system basetemp is used; use an allowed
    # per-run temp directory instead so the standard `python -m pytest -q` works.
    temp_root = ROOT / ".local" / "checks"
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="au5-portable-preview-", dir=temp_root) as temp:
        output = Path(temp) / "Audit.html"
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "src" / "portable" / "build.py"), str(output)],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
        html = output.read_text(encoding="utf-8")
    assert "connect-src 'none'" in html
    assert html.count('id="workspace-') == 3
    for marker in ('id="preview-page"', 'id="preview-template"', 'id="preview-original"',
                   'id="preview-fields"', 'data-msg="previewLimits"'):
        assert marker in html
    assert "class PortableTemplates" in html
    assert "async function extractJson(document, template, source = null)" in html
    assert "Portable preview supports JSON-pointer templates only" in html
    assert "initializePortableTemplates();" in html
