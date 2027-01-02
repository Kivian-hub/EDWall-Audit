"""Only generated unit fixtures, never the interactive workflow database."""

from secrets import token_urlsafe
import pytest
from tectum.audit import epc_dispatch as mail
from tectum.audit.web import Workspace


@pytest.fixture
def work(tmp_path, monkeypatch):
    ws = Workspace(tmp_path / "unit.db", "N", "DS")
    ws.epc_manifest = "a" * 64
    ws.epc_mail = True
    for account in mail.PARTIES | {"R05", "R17", "R03", "R03-Intake"}:
        ws.account("N-" + account, account[:3], "DS", token_urlsafe(20))
    notes = {
        code: dict(
            id="N-" + code,
            code=code,
            fields=["controlled"],
            sender=sender,
            recipient=peer,
            references=[],
        )
        for code, (sender, peer) in mail.ROUTES.items()
    }
    monkeypatch.setattr(mail, "checked_files", lambda *_: None)
    monkeypatch.setattr(mail, "read_notes", lambda *_: notes)

    def run(account, action, **kwargs):
        return mail.dispatch(
            ws, ws.get_account("N-" + account), dict(action=action, **kwargs)
        )

    registered = run("R03-Intake", "register", files={})
    approved = run("R05", "approve", parent=registered["id"])
    with pytest.raises(PermissionError):
        run("R21", "list")
    applied = run("R17", "apply", parent=approved["id"])
    return ws, run, applied


def test_continuity_and_revoke(work):
    ws, run, applied = work
    with pytest.raises(PermissionError):
        run("R03", "list")
    assert not run("R17", "list")["items"]
    assert run("R21", "list")["rows"]
    old = ws.get_account("N-R21")
    assert not mail.enabled(ws, dict(old, name="Other-R21"))
    assert not mail.enabled(ws, dict(old, scope="OTHER"))
    with pytest.raises(PermissionError):
        run("R05", "revoke", parent=applied["id"])
    request = run("R05", "withdraw", parent=applied["id"])
    assert run("R21", "list")["rows"]
    run("R17", "revoke", parent=request["id"])
    with pytest.raises(PermissionError):
        run("R21", "list")
    with pytest.raises(PermissionError):
        mail.dispatch(ws, old, dict(action="list"))


def test_failed_test_fields_and_prior_receipts(work):
    ws, run, _ = work

    def send(code):
        note = next(
            row for row in run("R22", "list")["rows"] if row["record"]["code"] == code
        )
        return run("R22", "issue", code=code, sha256=note["sha256"], parent=None)

    def missing():
        return next(row["pending"] for row in run("R22", "list")["rows"]
                    if row["record"]["code"] == "10.09")

    assert missing() == ["N-10.06", "N-10.07", "N-10.08"]
    assert send("10.09") == dict(waiting=True)
    assert not run("R15", "list")["rows"]
    sent = send("10.06")
    notification = run("R15", "list")["rows"][0]
    assert notification["record"]["fields"] == []
    assert notification["pending"] == []
    assert "N-10.06" in missing()
    with pytest.raises(PermissionError):
        run("R15", "receive", code="10.06", sha256=sent["sha256"], parent=None)
    assert (
        run("R15", "receive", code="10.06", sha256=sent["sha256"], parent=sent["id"])[
            "parent"
        ]
        == sent["id"]
    )
    assert missing() == ["N-10.07", "N-10.08"]
    ws.account("N-R22", "R22", "DS", token_urlsafe(20))
    with pytest.raises(PermissionError):
        run("R15", "list")
    ws.epc_mail = False
    with pytest.raises(PermissionError):
        run("R05", "list")


def test_delivery_checklist_and_content_errors_are_separate_from_permission_checks():
    from hashlib import sha256
    from tectum.audit import epc, epc_intake

    names = epc_intake.required_files("Plant", mail.ROUTES)
    assert len(names) == len(set(names)) == 20
    assert "12_EPC/09/Plant-EPC-0901-R00.pdf" in names
    assert "12_EPC/10/Plant-EPC-1001-R00.pdf" not in names
    codes = {c for group in epc.RECIPIENTS.values() for c in group.split()}
    extracts = epc_intake.required_files("Plant", codes, epc_intake.BOOKS)
    assert len(extracts) == len(set(extracts)) == 1 + len(codes) + 2 * len({c[:2] for c in codes})
    assert set(epc_intake.BOOKS.values()) <= set(extracts)
    assert not any("0412-R00.pdf" in path for path in extracts)
    data = b"fixture"
    manifest = (sha256(data).hexdigest() + "  sample.csv").encode()
    pin = sha256(manifest).hexdigest()
    files = {"SHA256SUMS.txt": manifest}
    for sources in ({}, files, {**files, "sample.csv": b"other"}):
        with pytest.raises(PermissionError, match="^EPC_FILES$"):
            epc_intake.checked_files(sources, pin)("sample.csv")
    assert epc_intake.checked_files({**files, "sample.csv": data}, pin)("sample.csv") == data


def test_extract_download_metadata_uses_only_permitted_record_fields():
    from tectum.audit.assignments import attachment_metadata

    item = dict(id="Plant-A-EPC-0905", revision="00", object_type="epc", document="private.pdf")
    assert attachment_metadata(item) == ("application/json", "Plant-A-EPC-0905-R00.json")
    default = ("application/octet-stream", "source.bin")
    for change in (dict(id="../Other-EPC-0905"), dict(id='X"\n-EPC-0905'), dict(id="Plant-EPC-0905.exe"),
                   dict(revision="../01"), dict(object_type="passport"), dict(id=""), dict(revision=None)):
        assert attachment_metadata(dict(item, **change)) == default
    for key in ("revision", "id", "object_type"):
        assert attachment_metadata({k:v for k,v in item.items() if k != key}) == default


def test_attachment_download_rechecks_visibility_and_preserves_exact_bytes(monkeypatch):
    from unittest.mock import Mock
    from tectum.audit import assignments

    db, user, ref = Mock(), object(), "b" * 32
    data = b'{"schema":"edwall.audit.epc/1"}'
    db.execute.return_value.fetchone.return_value = (data,)
    fields = dict(id="Plant-EPC-0905", revision="00", object_type="epc")
    visible = Mock(side_effect=[
        iter([({"fields": '["attachment"]', "blob": 12}, fields)]),
        iter([]),
        iter([({"fields": '["id"]', "blob": 12}, fields)]),
    ])
    monkeypatch.setattr(assignments, "visible", visible)
    result = assignments.attachment_file(db, user, ref)
    assert result == (data, "application/json", "Plant-EPC-0905-R00.json")
    with pytest.raises(PermissionError):
        assignments.attachment_file(db, user, ref)
    with pytest.raises(PermissionError):
        assignments.attachment(db, user, ref)
    assert len(visible.call_args_list) == 3
    assert all(c.args == (db, user, "attachment", ref) for c in visible.call_args_list)
    db.execute.assert_called_once()
