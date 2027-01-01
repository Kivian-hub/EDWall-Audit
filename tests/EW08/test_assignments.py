"""Regression checks for a scoped source in an isolated workspace."""
import hashlib
import secrets

import pytest

from tectum.audit import assignments as grants
from tectum.audit.sources import LocalFiles
from tectum.audit.web import Workspace


@pytest.fixture()
def register(tmp_path):
    w = Workspace(tmp_path / "data.db", "D", "one")
    for role in ("R01", "R02", "R05", "R11", "R14", "R17"):
        w.account(role, role, "one", secrets.token_hex(12))
    raw = b'ID;tag\n001;"A;B"\n'
    (tmp_path / "a.csv").write_bytes(raw)
    manifest = dict(format="audit-source-1", project="D", supplier="A", scope="one",
                    discipline="ME", stage="CHECK", revision="01", generation="1",
                    mode="full", previous=None, fullBase=None, rowTables=[dict(id="t", keys=["ID"])],
                    files=[dict(id="t", path="a.csv", bytes=len(raw), action="add",
                                sha256=hashlib.sha256(raw).hexdigest())])
    intake = w.sources.register(grants.dumps(manifest).encode(), LocalFiles(tmp_path).open)
    area = dict(project="D", organization="A", contract="CA", discipline="ME", module="M",
                package="PK", revision="01", status="draft", object_type="document", object_id="Doc")
    with w.store.db(write=True) as db:
        ref = grants.bind(db, "D", "one", intake["id"], "t", area, "R01", {"tag": "A;B"})
    try:
        yield w, ref, area
    finally:
        w.worker.shutdown()


def test_one_grant_per_request_and_revocation(register):
    w, ref, area = register
    owner, operator = w.get_account("R05"), w.get_account("R17")
    with w.store.db(write=True) as db:
        keys = []
        for column in ("tag", "status"):
            body = dict(action="approve", subject="R11", ref=ref,
                        actions=["card", "attachment"], fields=["id", column])
            with pytest.raises(PermissionError):
                grants.policy(db, owner, dict(body, subject="R14"))
            with pytest.raises(PermissionError):
                grants.policy(db, operator, body)
            keys.append(grants.policy(db, owner, body)["id"])
        grants.policy(db, operator, dict(action="apply", ids=keys))
    user = w.get_account("R11")
    request = dict(version="scope-1", scope=area, fields=["tag"], epoch=1, action="card")
    with w.store.db(write=True) as db:
        assert grants.project_fields(db, user, "D", request)["fields"] == {"tag": "A;B"}
        for change in (dict(action="read"), dict(epoch=True), dict(role="R05"),
                       dict(scope=dict(area, organization="B")), dict(fields=["tag", "status"])):
            with pytest.raises(PermissionError):
                grants.project_fields(db, user, "D", dict(request, **change))
        with pytest.raises(PermissionError):
            grants.attachment(db, user, ref)
        grants.policy(db, operator, dict(action="revoke", ids=keys))
        with pytest.raises(PermissionError):
            grants.project_fields(db, user, "D", request)
    with w.store.db() as db, pytest.raises(PermissionError):
        grants.project_fields(db, w.get_account("R11"), "D", dict(request, epoch=2))

