"""Audit with module-local validation."""
from base64 import b64decode, b64encode
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from tectum.audit.e16_review import E16Register
from tectum.audit.server import AuditServer
from tectum.audit._wire.validation import ContractError

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "audit-v1" / "addressed"
PIN = json.loads((FIXTURE / "pin.json").read_bytes())


def envelope(name):
    folder = FIXTURE / name
    return {"manifest": b64encode((folder / "manifest.json").read_bytes()).decode(),
            "files": {p.relative_to(folder).as_posix(): b64encode(p.read_bytes()).decode()
                      for p in (folder / "data").glob("*")}}


def test_pinned_contracts_version():
    from tectum.audit._wire import package, profiles, validation
    from tectum.audit import __file__ as app
    path = Path(app).resolve().parent / "_wire"
    assert all(Path(m.__file__).resolve().parent == path for m in (package, profiles, validation))
    assert validation.SCHEMAS["manifest"]
    assert validation.LOGICAL["AuditProfile"]


@pytest.mark.parametrize("scope,pin,tamper,error", [
    ("commissioning", None, False, "ACCESS_DENIED"),
    ("other", PIN["manifestSha256"], False, "SCOPE_MISMATCH"),
    ("commissioning", PIN["manifestSha256"], True, "DIGEST_MISMATCH"),
    ("commissioning", PIN["manifestSha256"], False, None),
])
def test_review_addressed_packet(tmp_path, scope, pin, tamper, error):
    reg = E16Register(AuditServer(tmp_path / "audit.db"), PIN["projectId"], scope,
                      training=True, expected_manifest_sha256=pin)
    body = {key: envelope(key) for key in ("E04", "E11")}
    if tamper:
        body["E04"]["manifest"] = b64encode(b64decode(body["E04"]["manifest"]) + b" ").decode()
    if error:
        with pytest.raises((ValueError, ContractError), match=error):
            reg.submit(body, "author")
        assert reg.list() == []
        return
    draft = reg.submit(body, "author")
    assert draft["standardPin"] == PIN
    reg.review(draft["id"], {"outcome": "publish", "approved": [0, 1],
                              "reason": "Verified original"}, "reviewer")
    with ZipFile(io.BytesIO(reg.archive(draft["id"]))) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert manifest["inputs"][0] == PIN and manifest["purpose"] == "E16"
        assert json.loads(z.read("files/data/payload.json"))["values"][0]["value"] == "90"
