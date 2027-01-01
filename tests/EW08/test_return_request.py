"""Addresses are checked against an existing local release, never just a parent supplied by a sender."""
from base64 import b64encode
import json
from types import SimpleNamespace

import pytest

from tectum.audit import return_request


def request(**changes):
    pin = {"manifestSha256": "1" * 64, "packageId": "checked", "revision": "02"}
    target = dict(owner="Audit", propertyId="power", parent=pin, decisionId="D1", objectId="P1",
                  slot="A3", objectRevision="01", classId="pump", tag="P-101", document="Q",
                  edition="01", page=1, sha256="e" * 64, projectCode="A")
    detail = dict(target, dueAt="2027-01-01T00:00:00Z")
    detail.update(changes)
    envelope = dict(manifest="", files={"data/detail.json": b64encode(json.dumps(detail).encode()).decode(),
                                        "data/payload.json": ""})
    item = SimpleNamespace(envelope=envelope, manifest=dict(createdAt="2026-12-01T00:00:00Z", inputs=[pin]),
                           payload=dict(actorId="sender", subjectId="P1", status="open", reason="Review"))
    return return_request.review_request(item, lambda _: dict(standard=dict(manifestSha256="a" * 64),
                                                             fields={"power": target}))


def test_prior_edition():
    pin, row = request()
    assert pin == "a" * 64 and row["releaseRevision"] == "02"
    assert row["sourceStatus"] == "open" and "approval" not in row


@pytest.mark.parametrize("change", [
    {"tag": "P-102"}, {"owner": "Model"}, {"slot": "A1"}, {"page": True}, {"document": "B"},
    {"objectRevision": "02"}, {"decisionId": "D2"}, {"dueAt": "2026-11-01T00:00:00Z"}, {"extra": True},
])
def test_refuse_wrong_target(change):
    with pytest.raises(ValueError):
        request(**change)

