"""Use the same offline browser probe on local builds and extracted releases."""
from pathlib import Path
import subprocess

import pytest

from portable.build import build


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_filtered_source_subtotal(tmp_path, lang):
    app = tmp_path / "Audit-Portable.html"
    build(app)
    subprocess.run(["node", str(Path(__file__).with_name("portable_subtotal.cjs")),
                    str(app), lang], check=True, timeout=90)
