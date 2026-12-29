"""The browser shares a cookie between tabs, but not their account views."""

from contextlib import closing
from http.client import HTTPConnection
import json
from secrets import token_urlsafe
from threading import Thread

import pytest

from tectum.audit.web import Handler, LocalServer, Workspace


@pytest.mark.parametrize("role", ["author", "reader"])
def test_upload_rechecks_identity_and_logs_a_safe_reason(tmp_path, capsys, role):
    space = Workspace(tmp_path / "requests.sqlite", "Training", "Pumps")
    secret = token_urlsafe(24)
    space.account(role, role, "Pumps", secret)
    token = space.login(dict(name=role, password=secret))

    class TestHandler(Handler):
        def read_upload(self, **kwargs):
            data = super().read_upload(**kwargs)
            space.remove("author")
            return data

    with LocalServer(("127.0.0.1", 0), TestHandler) as server:
        server.workspace = space
        server.origin = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03})
        thread.start()
        try:
            template = dict(id="private-marker", version="1.0.0", documentKind="delivery", records="/facts",
                            where={}, fields={"unit": {"pointer": "/unit", "nullable": False}})
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
                client.request("POST", "/api/templates?view=private-query", json.dumps({"template": template}),
                               {"Content-Type": "application/json", "Origin": server.origin,
                                "Cookie": "audit_session=" + token})
                reply = client.getresponse()
                expected = (401, "SIGN_IN_REQUIRED") if role == "author" else (403, "ACCESS_DENIED")
                assert (reply.status, json.loads(reply.read())["error"]) == expected
            assert space.templates.catalog() == []
        finally:
            server.shutdown()
            thread.join()
            space.worker.shutdown()
    log = capsys.readouterr().err
    assert "Templates" in log
    assert ("Sign-in required" if role == "author" else "Account permissions or scope") in log
    for private in ("private-marker", "private-query", "audit_session", token, role):
        assert private not in log


@pytest.mark.parametrize("replacement", ["second", "first"])
def test_stale_page_cannot_sign_out_replacement(tmp_path, replacement):
    space = Workspace(tmp_path / "jobs.sqlite", "Training", "Pumps")
    secret = token_urlsafe(24)
    try:
        for name in ("first", "second"):
            space.account(name, "reader", "Pumps", secret)
        with LocalServer(("127.0.0.1", 0), Handler) as server:
            server.workspace = space
            server.origin = f"http://127.0.0.1:{server.server_port}"
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.03})
            thread.start()
            try:
                def request(route, body=None, **headers):
                    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
                        client.request("POST" if body is not None else "GET", "/api/" + route,
                                       None if body is None else json.dumps(body),
                                       {"Content-Type": "application/json", "Origin": server.origin, **headers})
                        reply = client.getresponse()
                        return reply.status, reply.headers, json.loads(reply.read())

                def sign_in(name, **headers):
                    code, response, _ = request("login", dict(name=name, password=secret), **headers)
                    assert code == 200
                    cookie = response["Set-Cookie"].split(";", 1)[0]
                    code, response, user = request("me", Cookie=cookie)
                    assert code == 200 and user["name"] == name and response["Audit-View"]
                    return cookie, response["Audit-View"]

                old_cookie, old_view = sign_in("first")
                new_cookie, new_view = sign_in(replacement, Cookie=old_cookie)
                assert request("me", Cookie=old_cookie)[0] == 401
                stale = {"Audit-View": old_view, "Cookie": new_cookie}
                current = {"Audit-View": new_view, "Cookie": new_cookie}
                for endpoint, body in (("jobs", None), ("logout", {}), ("logout", {})):
                    code, response, data = request(endpoint, body, **stale)
                    assert code == 401 and data == {"error": "SIGN_IN_REQUIRED"}
                    assert "Set-Cookie" not in response
                    assert request("me", **current)[2]["name"] == replacement
                assert request("logout", {}, **current)[0] == 200
                assert request("me", **current)[0] == 401
                cookie, _ = sign_in("second")
                assert request("logout", {}, Cookie=cookie)[0] == 200
                assert request("me", Cookie=cookie)[0] == 401
            finally:
                server.shutdown()
                thread.join()
    finally:
        space.worker.shutdown()
