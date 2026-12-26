"""The E16 register keeps review decisions and exact export bytes immutable."""
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
import json
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from tectum.audit.e16_review import E16Register
from tectum.audit.server import AuditServer

ORIGINAL = b"tag,value\nP-01,55\n"


def envelope(purpose, package, inputs=(), rows=()):
    files = {"data/payload.json": json.dumps({"observations": rows}).encode(), "data/input.csv": ORIGINAL}
    manifest = {"purpose": purpose, "scope": "demo", "packageId": package, "inputs": inputs, "revision": "R2",
                "payloadSha256": sha256(files["data/payload.json"]).hexdigest()}
    return {"manifest": b64encode(json.dumps(manifest).encode()).decode(),
            "files": {name: b64encode(raw).decode() for name, raw in files.items()}}


def observation(tag, status="checked", proof=None):
    return {"objectId": tag, "classId": "pump", "propertyId": "ratedPower", "raw": "55", "value": "55",
            "unit": "kW", "status": status,
            "evidence": {"locator": "data/input.csv#row=2", "fileSha256": proof or sha256(ORIGINAL).hexdigest()}}


@pytest.fixture
def review_case(tmp_path, monkeypatch):
    # The canonical Contracts inspector is exercised in the full browser-to-Handover gate.
    # This fixture isolates the local state machine from the separately installed component.
    def inspect(raw, files, *, project_id, purpose, training, **trust):
        if purpose == "E04":
            assert trust["expected_scope"] == "demo"
            assert "expected_manifest_sha256" in trust
        else:
            assert not trust
        manifest = json.loads(raw)
        assert manifest["purpose"] == purpose
        reference = manifest["packageId"]
        return SimpleNamespace(package_id=reference, revision=manifest["revision"], project_id=project_id,
                               kind={"E04": "standard", "E11": "observations", "E16": "validated"}[purpose],
                               synthetic=training, partial=False, inputs=tuple(manifest["inputs"]),
                               manifest_sha256=sha256(raw).hexdigest(), reference=reference)

    monkeypatch.setattr(E16Register, "importer", lambda self: inspect)
    registry = E16Register(AuditServer(tmp_path / "e16.sqlite"), "QA", "demo", training=True)
    standard = envelope("E04", "STD")
    sources = envelope("E11", "OBS", ["STD"], [observation("P-01"), observation("P-02"),
                       observation("P-02"), observation("P-03", "disputed")])
    return registry, {"E04": standard, "E11": sources}


def test_e16_review_pins_original_excludes_disputes_and_is_immutable(review_case):
    registry, inputs = review_case
    draft = registry.submit(inputs, "data-author")
    key = draft["id"]
    assert registry.submit(inputs, "data-author") == draft
    assert [row["eligible"] for row in draft["observations"]] == [True, False, False, False]
    assert registry.original(key, 0) == ORIGINAL
    with pytest.raises(ValueError, match="E16_NOT_PUBLISHED"):
        registry.archive(key)
    intent = {"approved": [0], "reason": "Verified against vendor data", "outcome": "publish"}
    with pytest.raises(PermissionError, match="E16_SELF_REVIEW"):
        registry.review(key, intent, "data-author")
    with pytest.raises(ValueError, match="E16_INELIGIBLE_OBSERVATION"):
        registry.review(key, intent | {"approved": [0, 1]}, "reviewer")
    assert registry.get(key)["decision"] is None
    reviewed = registry.review(key, intent, "reviewer")
    archive = registry.archive(key)
    assert registry.review(key, intent, "reviewer") == reviewed
    assert registry.archive(key) == archive
    for changed in (intent | {"reason": "Different reason"}, intent | {"approved": [2]}):
        with pytest.raises(ValueError, match="E16_REVISION_CONFLICT"):
            registry.review(key, changed, "reviewer")
    with ZipFile(BytesIO(archive)) as zipped:
        release = json.loads(zipped.read("manifest.json"))
        output = json.loads(zipped.read("files/data/payload.json"))
        decision = json.loads(zipped.read("files/data/review.json"))
    assert release["inputs"] == [draft["standardPin"], draft["observationsPin"]]
    assert [row["objectId"] for row in output["values"]] == ["P-01"]
    assert output["values"][0]["decisionId"] == decision["id"] == reviewed["decision"]["id"]
    assert output["values"][0]["evidence"]["locator"] == "data/payload.json#/observations/0"
    assert registry.list()[0]["state"] == "published"


def test_e16_rejects_missing_original_and_reserves_revision(review_case):
    registry, inputs = review_case
    wrong_proof = envelope("E11", "OBS", ["STD"], [observation("P-01", proof="0" * 64)])
    with pytest.raises(ValueError, match="E16_ORIGINAL_REQUIRED"):
        registry.submit(inputs | {"E11": wrong_proof}, "data-author")
    assert registry.list() == []
    draft = registry.submit(inputs, "data-author")
    registry.review(draft["id"], {"approved": [], "reason": "Need corrected revision",
                                  "outcome": "changes_requested"}, "reviewer")
    assert registry.list()[0]["state"] == "changes_requested"
    with pytest.raises(ValueError, match="E16_NOT_PUBLISHED"):
        registry.archive(draft["id"])
    fixed_source = envelope("E11", "OBS", ["STD"], [observation("P-01")])
    with pytest.raises(ValueError, match="E16_REVISION_CONFLICT"):
        registry.submit(inputs | {"E11": fixed_source}, "data-author")



def test_recipient_pin_is_independent_of_request_and_fails_closed(review_case):
    from base64 import b64decode
    registry, inputs = review_case
    pin = sha256(b64decode(inputs["E04"]["manifest"])).hexdigest()
    def pinned(value):
        return E16Register(registry.store, "QA", "demo", training=True, expected_manifest_sha256=value)

    with pytest.raises(ValueError, match="E04_INVALID_TRUST_PIN"):
        pinned("not-a-sha")
    with pytest.raises(ValueError, match="E16_INVALID_ENVELOPE"):
        registry.submit(inputs | {"expected_manifest_sha256": pin}, "author")
    with pytest.raises(ValueError, match="E04_DIGEST_MISMATCH"):
        pinned("f" * 64).submit(inputs, "author")
    assert registry.list() == []
    draft = pinned(pin).submit(inputs, "author")
    with pytest.raises(ValueError, match="E04_DIGEST_MISMATCH"):
        pinned("e" * 64).review(draft["id"], {
            "approved": [0], "reason": "Test", "outcome": "publish"}, "reviewer")
    assert registry.get(draft["id"])["decision"] is None
