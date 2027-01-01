from secrets import token_hex

import pytest
from tectum.audit import web


def test_bounded_login_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "MAX_SESSIONS", 2, raising=False)
    workspace = web.Workspace(tmp_path / "audit.sqlite", "PLANT", "DS")
    try:
        password = token_hex(16)
        workspace.account("author", "R01", "DS", password)
        first, second, third = [workspace.login(dict(name="author", password=password)) for _ in range(3)]
        with pytest.raises(web.Refused):
            workspace.identity(first)
        for session in [second, third]:
            assert workspace.identity(session)["name"] == "author"
    finally:
        workspace.worker.shutdown()


@pytest.mark.parametrize("problem", [KeyError("secret"), TypeError("file path"),
                                     ValueError("PRIVATE_RECORD"), ValueError("E16_UNKNOWN_TAG")])
def test_dispatch_discloses_only_public_categories(problem):
    class Probe:
        path = "/api/assigned"

        def dispatch(self, post):
            raise problem

        def reply(self, response, status):
            self.received = status, response

    probe = Probe()
    web.Handler.handle_dispatch(probe, False)
    assert probe.received == (400, {"error": "INVALID_REQUEST"})
    probe.path = "/api/e16"
    web.Handler.handle_dispatch(probe, False)
    assert probe.received == (400, {"error": "E16_INVALID_ENVELOPE"})
