"""Build the standalone Audit HTML with bundled Spatial Studio styles and scripts."""

import argparse
from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[2]
PORTABLE = Path(__file__).resolve().parent


def build(output):
    template = (PORTABLE / "audit.html").read_text(encoding="utf-8")
    template = template.replace("/* STANDARD_STYLES */", (PORTABLE / "standard.css").read_text(encoding="utf-8"))
    template = template.replace("<!-- STANDARD_WORKSPACE -->", (PORTABLE / "standard.html").read_text(encoding="utf-8"))
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    template = template.replace("{{AUDIT_VERSION}}", version)
    base_styles = (ROOT / "src/tectum/audit/web_assets/base.css").read_text(encoding="utf-8")
    assets = ROOT / "src/tectum/audit/web_assets"
    template = template.replace("/* APPEARANCE */", (assets / "appearance.css").read_text(encoding="utf-8"))
    core = "\n".join((PORTABLE / name).read_text(encoding="utf-8") for name in
                     ("csv.js", "tables.js", "mapping.js", "tag_register.js", "decimal.js", "reconciliation.js",
                      "source_anchor.js"))
    worker = "\n".join((PORTABLE / file).read_text(encoding="utf-8") for file in
                       ("model_profile.js", "calculation-worker.js"))
    template = template.replace("/* TABLE_CORE */", core).replace("/* CALCULATION_WORKER */", worker)
    code = "\n".join(path.read_text(encoding="utf-8") for path in [
        assets / "appearance.js", assets / "document-register.js",
        assets / "pdf-reader.js", assets / "offline-ocr.js", assets / "pdf-review.js",
        PORTABLE / "document_links.js", PORTABLE / "pdf_intake.js",
        assets / "review_export.js", assets / "preview_fields.js",
        PORTABLE / "sources.js", PORTABLE / "sources_ui.js",
        PORTABLE / "templates_office.js", PORTABLE / "templates_pdf.js",
        PORTABLE / "templates.js", PORTABLE / "templates_ui.js",
        PORTABLE / "handover_packet.js", PORTABLE / "handover_transport.js",
        PORTABLE / "review_thread.js", PORTABLE / "sheets.js", PORTABLE / "model.js", PORTABLE / "source_navigation.js",
        PORTABLE / "handover.js",
        PORTABLE / "standard_check.js", PORTABLE / "standard_links.js", PORTABLE / "standard_strings.js", PORTABLE / "standard_ui.js",
        PORTABLE / "review_focus.js", PORTABLE / "support.js", PORTABLE / "app.js",
    ])
    policy = (ROOT / "src/tectum/audit/source_policy.json").read_text(encoding="utf-8")
    code = "const sourcePolicy = " + policy.rstrip() + ";\n" + code
    html = template.replace("/* BASE_STYLES */", base_styles).replace("/* PORTABLE_CODE */", code)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    output = arguments.output.resolve()
    if not output.is_relative_to(ROOT):
        parser.error("output must be inside Audit")
    build(output)
