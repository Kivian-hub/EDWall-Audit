"""Qualify the same local extraction and preview against two layouts per supported document type."""
from hashlib import sha256
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading

from tectum.audit.sources import LocalFiles
from tectum.audit.web import Handler, Workspace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/tests/AU5"))
import test_docx_templates as docx
import test_pdf_templates as pdf
import test_template_web as web
import test_xlsx_templates as xlsx
import test_xml_templates as xml


def synthetic_documents():
    for index in (1, 2, 3):
        name = f"R{index}"
        layout = getattr(pdf, name + "_LAYOUT")
        yield name + ".pdf", pdf.pdf_bytes([(740, ["Equipment PDF report"])] + layout[1:])
        blocks = getattr(docx, name + "_BLOCKS")
        yield name + ".docx", docx.docx_bytes([("p", "Equipment report")] + blocks[1:])
        rows = (xlsx.R1_ROWS, xlsx.R2_ROWS, xlsx.AMBIGUOUS_ROWS)[index - 1]
        yield name + ".xlsx", xlsx.workbook_bytes(rows)
        facts = (xml.R1_FACTS, xml.R2_FACTS, xml.R2_FACTS)[index - 1]
        yield name + ".xml", xml.document(facts, name, "urn:other" if index == 3 else xml.NS)
    yield "Readings.json", json.dumps(web.document()).encode()


def setup(target, ws):
    definitions = {}
    for kind, module in [("pdf", pdf), ("docx", docx), ("xlsx", xlsx), ("xml", xml), ("json", web)]:
        template = module.template()
        if "titlePattern" in template:
            template["titlePattern"] = template["titlePattern"].replace("EDWall AU-5 synthetic equipment", "Equipment")
        if kind == "json":
            (target / "template.json").write_text(json.dumps(template), encoding="utf8")
        ws.templates.register(template, actor="Alice")
        definitions[kind] = template["id"]
    desc = {"format": "audit-source-1", "project": "Training", "supplier": "Plant",
            "scope": "Pumps", "discipline": "mechanical", "stage": "design",
            "generation": "Originals", "revision": "Delivery", "mode": "full",
            "fullBase": None, "previous": None, "files": []}
    for name, data in synthetic_documents():
        (target / name).write_bytes(data)
        desc["files"].append({"id": name.replace(".", "-"), "action": "add", "path": name, "bytes": len(data),
                              "sha256": sha256(data).hexdigest()})
    ws.sources.register(json.dumps(desc).encode(), LocalFiles(target).open)
    desc["files"] = desc["files"][-1:]
    (target / "delivery.json").write_text(json.dumps(desc), encoding="utf8")
    (target / "names.json").write_text(json.dumps(definitions), encoding="utf8")


def main(target, portable):
    target.mkdir()
    ws = Workspace(target / "work.sqlite", "Training", "Pumps")
    password = secrets.token_urlsafe(20)
    for name, role in [("Alice", "author"), ("Olga", "operator"), ("Carol", "reader")]:
        ws.account(name, role, "Pumps", password)
    setup(target, ws)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.workspace = ws
        server.origin = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), server.origin, str(target),
                            str(portable)], check=True, timeout=180, env={**os.environ, "TRAINING_LOGIN": password})
        finally:
            server.shutdown()
            thread.join()
            ws.worker.shutdown()


if __name__ == "__main__":
    main(*[Path(arg).resolve() for arg in sys.argv[1:]])
