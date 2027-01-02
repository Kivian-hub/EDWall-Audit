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


def call(web, method, path, token=None, body=None, *, background=False):
    connection = http.client.HTTPConnection("127.0.0.1", web["server"].server_port, timeout=10)
    headers = {}
    if background:
        headers["Prefer"] = "respond-async"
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
        assert 'id="interface"' not in html and 'data-interface="studio"' in html and 'id="theme"' in html
        assert '/appearance.css' in html
        if route == "/":
            assert 'src="/workspace.js"' in html
            code, mime, workspace = raw_get("/workspace.js")
            assert code == 200 and mime.startswith("text/javascript")
            assert raw_get("/appearance.js")[2] in workspace
            assert raw_get("/assignment_terms.js")[2] in workspace
            assert raw_get("/assigned_actions.js")[2] in workspace
        else:
            assert '/appearance.js' in html
        assert status == 200 and content_type.startswith("text/html")
    assert raw_get("/api/me?lang=ru&theme=dark")[0] == 401
    status, _, body = raw_get("/api/templates")
    assert status == 401 and "SIGN_IN_REQUIRED" in body


def test_forbidden_large_e16_submission_returns_complete_json(web):
    token = login(web, "reader")
    status, result = call(web, "POST", "/api/e16", token, {"E11": "A" * 1_200_000})
    assert status == 403 and result["error"] == "ACCESS_DENIED"
    assert web["workspace"].e16.list() == []


def test_issue_register_replay_scope_and_history(web):
    ws = web["workspace"]
    for name, role in [("checking", "reviewer"), ("factory", "supplier"), ("other", "supplier")]:
        ws.account(name, role, "equipment", PASSWORD)
    tokens = {n: login(web, n) for n in ("author", "reader", "checking", "factory", "other", "outsider", "operator")}

    def issues(user, data=None, status=200):
        result, body = call(web, "GET" if data is None else "POST", "/api/issues", tokens[user], data)
        assert result == status, body
        return body

    row = dict(subjectId="Unit-001", propertyId="temperature", ruleFamily="maximum", supplierId="factory",
               scopeId="equipment", subjectKind="motor", occurrenceId=0, outcome="fail",
               refs={"documents": [{"locator": "Motor.csv#B2"}]})
    other = dict(row, subjectId="Unit-002", outcome="pass")
    first = dict(projectId="JSON-01", supplierId="factory", scopeId="equipment", action="observe",
                 run="R1", ruleVersion="1.0", full=True, observations=[row, other])
    issues("operator", status=403)
    issues("outsider", status=403)
    issues("reader", first, 403)
    issues("author", dict(first, projectId="outside"), 400)
    entry, = issues("author", first)
    for _ in range(3):
        assert issues("author", dict(first, observations=[other, row])) == [entry]
    issues("author", dict(first, observations=[other]), 409)
    assert issues("factory") == []
    case = entry["caseId"]
    assign = dict(action="assign", requestId="one", expected=1, caseId=case, owner="Engineer", due="2027-01-15")
    assigned = issues("checking", assign)
    assert issues("checking", assign) == assigned
    issues("checking", dict(assign, requestId="wrong"), 409)
    issues("checking", dict(action="return", requestId="two", caseId=case, expected=2, text="Check value"))
    assert not issues("other")
    assert len(issues("factory")[0]["timeline"]) == 1
    assert call(web, "GET", "/api/jobs", tokens["factory"])[0] == 403
    response = dict(action="respond", requestId="reply", caseId=case, expected=3, text="Repaired")
    issues("other", response, 403)
    assert issues("factory", response) == []
    assert issues("checking")[0]["state"] == "new"
    for i, observations in enumerate(([other, row], [other], [dict(row, outcome="pass")], [row]), 2):
        issues("author", dict(first, run="R"+str(i), observations=observations))
    restored = Workspace(web["database"], ws.project, ws.scope)
    try:
        final, = restored.issues.access(restored.get_account("reader"))
        assert final["caseId"] == case and final["episode"] == 2
        assert [item["state"] for item in final["timeline"] if item["action"] == "observe"] == [
            "new", "persisting", "absent_pending_review", "corrected", "reopened"]
        assert final["assignment"] is None
        assert len(final["timeline"]) == 8
        ws.remove("reader")
        issues("reader", status=401)
    finally:
        restored.worker.shutdown()


def test_issue_retirement_requires_evidence_and_current_observation(web):
    ws = web["workspace"]
    ws.account("review", "reviewer", "equipment", PASSWORD)
    author, reviewer = (ws.get_account(name) for name in ("author", "review"))
    missing = dict(subjectId="Unit-10", propertyId="power", ruleFamily="maximum", supplierId="factory",
                   scopeId=ws.scope, subjectKind="motor", occurrenceId=0, outcome="absent")
    first = dict(projectId=ws.project, supplierId="factory", scopeId=ws.scope, action="observe",
                 run="R1", ruleVersion="1.0", full=False, observations=[missing])
    case, = ws.issues.access(author, first)
    retire = dict(action="retire", requestId="retire", caseId=case["caseId"], expected=1, text="")
    with pytest.raises(ValueError):
        ws.issues.access(reviewer, retire)
    result, = ws.issues.access(reviewer, dict(retire, text="Removed by approved design"))
    assert result["state"] == "retired" and result["timeline"][-1]["text"] == "Removed by approved design"
    result, = ws.issues.access(author, dict(first, run="R2", observations=[dict(missing, outcome="fail")]))
    assert result["state"] == "reopened" and result["timeline"][1]["action"] == "retire"


def test_document_register_access_atomicity_and_replay(web):
    route = "/api/document-links"
    author, reader, operator = (login(web, role) for role in ("author", "reader", "operator"))
    assert call(web, "GET", route)[0] == 401
    assert call(web, "GET", route, operator)[0] == 403
    state = {"project": "JSON-01", "schema": "edwall.document-links.v1", "events": []}
    assert call(web, "GET", route, reader) == (200, state)
    link = dict(id="L1", parent="", tag="T-01", document="Pump Data.pdf", revision="B", locator="section 2",
                origin="mention", action="found", module="Audit", sha256="a"*64, page=3, fragment="T-01 and T-02",
                note="", author="", at="")
    second = dict(link, id="L2", tag="T-02")
    batch = dict(project="JSON-01", expected=0, events=[link, second])
    assert call(web, "POST", route, author, dict(batch, events=[link, dict(second, module="3D")]))[0] == 400
    assert call(web, "POST", route, reader, batch)[0] == 403
    assert call(web, "POST", route, author, dict(batch, project="Other"))[0] == 400
    assert call(web, "POST", route, author, dict(batch, events=[link, dict(second, page=True)]))[0] == 400
    assert call(web, "GET", route, reader) == (200, state)
    for _ in range(2):
        assert call(web, "POST", route, author, batch) == (200, dict(state, events=batch["events"]))
    decision = dict(link, parent="L1", id="C1", action="confirm", module="Audit",
                    author="Inspector", at="2026-12-29T08:00:00Z", note="Confirmed on page 3.")
    assert call(web, "POST", route, author, dict(batch, events=[decision]))[0] == 409
    for tampered in (dict(decision, tag="Other"), dict(decision, page=4), dict(decision, parent="absent"),
                     dict(decision, sha256="b"*64), dict(decision, at=""), dict(decision, id="L2")):
        assert call(web, "POST", route, author, dict(batch, expected=2, events=[tampered]))[0] == 400
    assert call(web, "POST", route, author, dict(batch, expected=2, events=[decision]))[0] == 200
    assert call(web, "GET", route, reader) == (200, dict(state, events=[link, second, decision]))
    # Restart the service against the same workspace and verify the private audit trail.
    reopened = Workspace(web["database"], "JSON-01", "equipment")
    try:
        with reopened.store.db() as db:
            records = db.execute("SELECT recorded_by,body FROM document_link_event ORDER BY sequence").fetchall()
            assert [x["recorded_by"] for x in records] == ["author"] * 3
            assert [json.loads(x["body"]) for x in records] == [link, second, decision]
    finally:
        reopened.worker.shutdown(cancel_futures=True)


def test_pdf_inbox_keeps_revisions_and_rejects_changed_machine_results(web, monkeypatch):
    from tectum.audit import pdf_inbox
    ws, folder = web["workspace"], web["tmp_path"] / "input"
    ws.account("engineer", "reviewer", "equipment", PASSWORD)
    engineer = login(web, "engineer")
    route = "/api/pdf-inbox"
    assert call(web, "GET", route, login(web, "reader"))[0] == 403
    assert call(web, "GET", route, engineer) == (200, {"enabled": False})
    folder.mkdir()
    rules = folder / "standard.xlsx"
    rules.write_bytes(b"R2")
    source = folder / "Sheet.PDF"
    source.write_bytes(b"First")
    monkeypatch.setattr(pdf_inbox, "browser", lambda: "local")
    def analyze(engine, pdf, rules, config, stop):
        inspection = dict(ocr=[1], rules=[], at="", reviewer="", comment="", masks=[], seen=[])
        doc = dict(name=config["name"], sha256=sha256(pdf).hexdigest(), items=[], inspection=inspection,
                   pages=1, unreadable=[1], unsupported=[])
        return dict(schema="edwall.pdf-review.v1", project=ws.project, documents=[doc])
    monkeypatch.setattr(pdf_inbox, "analyze", analyze)
    with pytest.raises(ValueError):
        pdf_inbox.Inbox(ws,folder,rules,0)
    with pytest.raises(ValueError):
        pdf_inbox.Inbox(ws,folder,rules,5,"25:30")
    queue = ws.pdf_inbox = pdf_inbox.Inbox(ws, folder, rules, 5, "02:00")
    queue.scan()
    queue.scan()
    item, = queue.listing()["items"]
    assert item["state"] == "working"
    key = item["id"]
    path = route + "/" + key
    assert call(web, "GET", path + "/report", login(web,"reader"))[0] == 403
    record = call(web, "GET", path + "/report", engineer)[1]
    meta = record["report"]["documents"][0]["inspection"]
    meta["comment"] = "Blank page"
    assert call(web, "POST", path, engineer, record)[0] == 200
    assert call(web, "POST", path, engineer, record)[0] == 409
    record["version"] = 2
    meta["rules"] = ["unapproved"]
    assert call(web, "POST", path, engineer, record)[0] == 400
    meta.update(rules=[], at="2026-12-29T11:30:02Z", reviewer="engineer")
    assert call(web, "POST", path, engineer, record)[0] == 400
    source.write_bytes(b"Second")
    queue.scan()
    assert queue.get(key,"file") == b"First"
    assert len(queue.listing()["items"]) == 2
    assert not list(queue.outbox.iterdir())

    started, release = threading.Event(), threading.Event()

    def final_review(*args):
        started.set()
        assert release.wait(5)
        return {"links": {}, "clean": {}}

    monkeypatch.setattr(pdf_inbox, "analyze", final_review)
    meta.update(seen=[1])
    other = login(web, "author")
    try:
        status, receipt = call(web, "POST", path, engineer, record, background=True)
        assert status == 202 and started.wait(2)
        progress = path + "/progress/" + receipt["ticket"]
        assert call(web, "GET", progress, engineer) == (202, receipt)
        assert call(web, "GET", progress, other)[0] == 404
        assert call(web, "POST", path, engineer, record, background=True)[0] == 409
        assert call(web, "POST", path, engineer, record)[0] == 409
        assert call(web, "POST", "/api/logout", engineer, {})[0] == 200
    finally:
        release.set()
        queue.reviews.close()
    # A sign-out while checking a PDF invalidates the pending write and receipt.
    assert call(web, "GET", progress, engineer)[0] == 401
    assert call(web, "GET", progress, login(web, "engineer"))[0] == 404
    assert call(web, "GET", path + "/report", other)[1]["version"] == 2
    assert not list(queue.outbox.iterdir())
