"""AU-5 HTTP boundary: template catalog, registration and registered-source extraction."""

from __future__ import annotations

from hashlib import sha256
import http.client
import json
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer

import pytest

from tectum.audit import TemplateError, TemplateRegistry, template_sha256
from tectum.audit.sources import LocalFiles
from tectum.audit.web import Handler, Workspace


PASSWORD = "correct-horse-battery-staple"


def template(version="1.0.0"):
    return {
        "id": "equipment-power",
        "version": version,
        "documentKind": "delivery",
        "records": "/facts",
        "where": {"/source": "equipment", "/field": "power"},
        "fields": {
            "equipment": {"pointer": "/subject", "nullable": False},
            "power": {"pointer": "/value", "nullable": True},
            "unit": {"pointer": "/unit", "nullable": True},
        },
    }


def document():
    return {"kind": "delivery", "facts": [
        {"source": "equipment", "field": "power", "subject": "EQ-01", "value": None,
         "unit": "kW", "cell": "D2"},
        {"source": "equipment", "field": "power", "subject": "EQ-02", "value": "110",
         "unit": "kW", "cell": "D3"},
        {"source": "equipment", "field": "current", "subject": "EQ-01", "value": "8",
         "unit": "A", "cell": "D2"},
        {"source": "equipment", "field": "power", "subject": "EQ-03", "value": "60",
         "unit": "kW", "cell": "D4"},
    ]}


@pytest.fixture
def web(tmp_path):
    database = tmp_path / "audit.sqlite3"
    workspace = Workspace(database, "JSON-01", "equipment")
    for name, role in (("author", "author"), ("reader", "reader"), ("operator", "operator")):
        workspace.account(name, role, "equipment", PASSWORD)
    workspace.account("outsider", "reader", "other-scope", PASSWORD)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.workspace = workspace
    server.origin = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield {"workspace": workspace, "server": server, "tmp_path": tmp_path,
               "database": database}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        workspace.worker.shutdown(cancel_futures=True)


def login(web, name):
    return web["workspace"].login({"name": name, "password": PASSWORD})


def call(web, method, path, token=None, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", web["server"].server_port, timeout=10)
    headers = {}
    if token:
        headers["Cookie"] = "audit_session=" + token
    data = None
    if method == "POST":
        headers["Content-Type"] = "application/json"
        headers["Origin"] = web["server"].origin
        data = json.dumps(body).encode("utf-8")
    connection.request(method, path, data, headers)
    response = connection.getresponse()
    raw = response.read()
    status = response.status
    connection.close()
    return status, json.loads(raw)


def add_source(web, payload, project="JSON-01", scope="equipment", revision="R1"):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    root = web["tmp_path"] / "originals"
    path = root / revision / "payload.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    descriptor = {
        "format": "audit-source-1", "project": project, "supplier": "supplier-json",
        "scope": scope, "discipline": "mechanical", "stage": "design",
        "generation": "JSON-test", "revision": revision, "mode": "full",
        "fullBase": None, "previous": None,
        "files": [{"id": "payload", "action": "add", "path": f"{revision}/payload.json",
                   "bytes": len(body), "sha256": sha256(body).hexdigest()}],
    }
    return web["workspace"].sources.register(
        json.dumps(descriptor).encode("utf-8"), LocalFiles(root).open)


def register_template(web, value, actor_token):
    return call(web, "POST", "/api/templates", actor_token, {"template": value})


def test_http_templates_requires_login_and_author_for_registration(web):
    status, body = call(web, "GET", "/api/templates")
    assert (status, body.get("error")) == (401, "SIGN_IN_REQUIRED")

    reader = login(web, "reader")
    status, body = call(web, "GET", "/api/templates", reader)
    assert (status, body) == (200, [])
    status, body = call(web, "POST", "/api/templates", reader, {"template": template()})
    assert (status, body) == (403, {"error": "ACCESS_DENIED"})
    operator = login(web, "operator")
    status, body = call(web, "POST", "/api/templates", operator, {"template": template()})
    assert (status, body) == (403, {"error": "ACCESS_DENIED"})

    outsider = login(web, "outsider")
    status, body = call(web, "GET", "/api/templates", outsider)
    assert (status, body["error"]) == (403, "ACCESS_DENIED")

    author = login(web, "author")
    status, body = register_template(web, template(), author)
    assert status == 201 and body["created"] is True


def test_http_template_versions_are_immutable_and_readable(web):
    author = login(web, "author")
    status, body = register_template(web, template(), author)
    assert status == 201 and body["sha256"] == template_sha256(template())
    status, body = register_template(web, template(), author)
    assert status == 200 and body["created"] is False

    changed = template()
    changed["fields"]["unit"]["nullable"] = False
    status, body = register_template(web, changed, author)
    assert status == 400 and "TEMPLATE_VERSION_CONFLICT" in body["error"]

    status, body = register_template(web, template("1.1.0"), author)
    assert status == 201
    catalog = call(web, "GET", "/api/templates", author)[1]
    assert [(item["id"], item["version"]) for item in catalog] == [
        ("equipment-power", "1.0.0"), ("equipment-power", "1.1.0")
    ]
    assert {item["actor"] for item in catalog} == {"author"}
    status, detail = call(web, "GET", "/api/templates/equipment-power/1.1.0", author)
    assert status == 200 and detail["template"] == template("1.1.0")
    status, versions = call(web, "GET", "/api/templates/equipment-power", author)
    assert status == 200 and [item["version"] for item in versions] == ["1.0.0", "1.1.0"]


def test_http_extract_uses_registered_original_and_role_boundaries(web):
    receipt = add_source(web, document())
    author = login(web, "author")
    register_template(web, template(), author)
    payload = {"delivery": receipt["id"], "source": "payload",
               "template": "equipment-power", "version": "1.0.0"}

    status, body = call(web, "POST", "/api/templates/extract", None, payload)
    assert (status, body["error"]) == (401, "SIGN_IN_REQUIRED")
    status, body = call(web, "POST", "/api/templates/extract", author, payload)
    assert (status, body) == (403, {"error": "ACCESS_DENIED"})

    source_record = web["workspace"].sources.original(receipt["id"], "payload")[0]
    for name in ("reader", "operator"):
        token = login(web, name)
        status, body = call(web, "POST", "/api/templates/extract", token, payload)
        assert status == 200
        assert body["source"] == source_record
        assert body["source"]["originalRevision"] == "R1"
        assert body["deliveryId"] == receipt["id"]
        assert [item["equipment"]["value"] for item in body["records"]] == ["EQ-01", "EQ-02", "EQ-03"]
        assert body["records"][1]["power"]["locator"] == "R1/payload.json#/facts/1/value"

    foreign = add_source(web, document(), project="OTHER-01")
    status, body = call(web, "POST", "/api/templates/extract", login(web, "reader"),
                        {**payload, "delivery": foreign["id"]})
    assert (status, body["error"]) == (404, "DELIVERY_NOT_FOUND")


def test_http_extract_error_leaves_state_unchanged(web):
    bad = add_source(web, {"kind": "delivery", "facts": {"unexpected": []}})
    author = login(web, "author")
    register_template(web, template(), author)
    reader = login(web, "reader")
    before = sha256(web["database"].read_bytes()).hexdigest()
    payload = {"delivery": bad["id"], "source": "payload",
               "template": "equipment-power", "version": "1.0.0"}
    status, body = call(web, "POST", "/api/templates/extract", reader, payload)
    assert status == 400 and "UNSUPPORTED_STRUCTURE" in body["error"]
    assert sha256(web["database"].read_bytes()).hexdigest() == before

def test_http_templates_are_scoped_to_workspace_project_and_scope(web):
    author = login(web, "author")
    reader = login(web, "reader")
    assert (web["workspace"].templates.project, web["workspace"].templates.scope) == (
        "JSON-01", "equipment"
    )
    status, body = register_template(web, template(), author)
    assert status == 201
    assert (body["project"], body["scope"]) == ("JSON-01", "equipment")

    foreign = TemplateRegistry(web["database"], "OTHER-01", "equipment")
    changed = template()
    changed["where"]["/field"] = "current"
    assert foreign.register(changed, actor="foreign-author")["created"] is True
    foreign_only = template()
    foreign_only["id"] = "foreign-only"
    assert foreign.register(foreign_only, actor="foreign-author")["created"] is True

    status, catalog = call(web, "GET", "/api/templates", reader)
    assert status == 200
    assert [(item["id"], item["version"]) for item in catalog] == [
        ("equipment-power", "1.0.0")
    ]
    assert (catalog[0]["project"], catalog[0]["scope"]) == ("JSON-01", "equipment")
    assert catalog[0]["sha256"] == template_sha256(template())
    status, detail = call(web, "GET", "/api/templates/equipment-power/1.0.0", reader)
    assert status == 200 and detail["template"] == template()
    assert (detail["project"], detail["scope"]) == ("JSON-01", "equipment")
    status, error = call(web, "GET", "/api/templates/foreign-only/1.0.0", reader)
    assert status == 400 and "TEMPLATE_NOT_FOUND" in error["error"]

    receipt = add_source(web, document())
    status, error = call(web, "POST", "/api/templates/extract", reader, {
        "delivery": receipt["id"], "source": "payload",
        "template": "foreign-only", "version": "1.0.0",
    })
    assert status == 400 and "TEMPLATE_NOT_FOUND" in error["error"]
    outsider = login(web, "outsider")
    status, body = call(web, "GET", "/api/templates", outsider)
    assert (status, body["error"]) == (403, "ACCESS_DENIED")


def test_preview_ui_assets_are_routed_and_api_still_requires_auth(web):
    def raw_get(path):
        connection = http.client.HTTPConnection("127.0.0.1", web["server"].server_port, timeout=10)
        connection.request("GET", path)
        response = connection.getresponse()
        body = response.read().decode("utf-8")
        status, content_type = response.status, response.getheader("Content-Type")
        connection.close()
        return status, content_type, body

    status, content_type, page = raw_get("/preview")
    assert status == 200 and content_type.startswith("text/html")
    assert "Extraction preview" in page and "/preview.js" in page and "/preview.css" in page
    status, _, main = raw_get("/")
    assert status == 200 and 'href="/preview"' in main
    status, content_type, script = raw_get("/preview.js")
    assert status == 200 and content_type.startswith("text/javascript")
    assert "/api/templates/extract" in script and "preview-template-upload" in script
    status, content_type, style = raw_get("/preview.css")
    assert status == 200 and content_type.startswith("text/css")
    assert ".preview-summary" in style
    for route in ("/", "/preview", "/preview.html", "/e16"):
        status, content_type, html = raw_get(route + "?lang=ru&theme=dark&ui=eims")
        assert 'id="interface"' in html and 'id="theme"' in html
        assert '/appearance.css' in html and '/appearance.js' in html
        assert status == 200 and content_type.startswith("text/html")
    assert raw_get("/api/me?lang=ru&theme=dark")[0] == 401
    status, _, body = raw_get("/api/templates")
    assert status == 401 and "SIGN_IN_REQUIRED" in body


def test_forbidden_large_e16_submission_returns_complete_json(web):
    token = login(web, "reader")
    status, result = call(web, "POST", "/api/e16", token, {"E11": "A" * 1_200_000})
    assert status == 403 and result["error"] == "ACCESS_DENIED"
    assert web["workspace"].e16.list() == []
