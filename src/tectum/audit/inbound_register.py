"""AU-8 inbound E10/E14/E15 acceptance register with exact duplicate protection.

No message is transmitted here and no receiver-side semantics are claimed; this
is the local idempotent acceptance boundary for model facts, links and scene notes.
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from typing import Any, Mapping


INBOUND_KINDS = frozenset({"E10", "E14", "E15"})


class InboundConflict(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class InboundRegister:
    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []

    def accept(self, kind: str, package_id: str, revision: str,
               payload: Mapping[str, Any]) -> dict[str, Any]:
        """Accept once; an exact repeat returns the same receipt and counts nothing twice."""
        if kind not in INBOUND_KINDS:
            raise InboundConflict("UNKNOWN_INBOUND_KIND: " + str(kind))
        if not isinstance(package_id, str) or not package_id:
            raise InboundConflict("PACKAGE_ID_REQUIRED")
        if not isinstance(revision, str) or not revision:
            raise InboundConflict("REVISION_REQUIRED")
        if not isinstance(payload, Mapping):
            raise InboundConflict("PAYLOAD_NOT_OBJECT")
        digest = sha256(_canonical(payload).encode("utf-8")).hexdigest()
        key = (kind, package_id, revision)
        previous = self._by_key.get(key)
        if previous is not None:
            if previous["manifestSha256"] == digest:
                return {"accepted": False, "duplicate": True,
                        "receipt": deepcopy(previous["receipt"])}
            raise InboundConflict("PACKAGE_REVISION_CONFLICT: " + "/".join(key))
        receipt = {"id": "rcpt-" + digest[:16], "kind": kind, "packageId": package_id,
                   "revision": revision, "manifestSha256": digest}
        self._by_key[key] = {"manifestSha256": digest, "payload": deepcopy(dict(payload)),
                             "receipt": receipt}
        self._events.append({"kind": kind, "packageId": package_id, "revision": revision,
                             "manifestSha256": digest})
        return {"accepted": True, "duplicate": False, "receipt": deepcopy(receipt)}

    def counts(self) -> dict[str, int]:
        return {kind: sum(1 for record in self._by_key.values()
                          if record["receipt"]["kind"] == kind)
                for kind in sorted(INBOUND_KINDS)}

    def snapshot(self) -> dict[str, Any]:
        return {"schema": "au-8-inbound-register-1",
                "records": [deepcopy(record) for record in self._by_key.values()],
                "events": deepcopy(self._events), "counts": self.counts()}




def validate_e14_snapshot(e10_payload: Mapping[str, Any], e14_payload: Mapping[str, Any], *,
                          e10_manifest_sha256: str) -> dict[str, Any]:
    """Check that E14's snapshot names the E10 manifest/payload being accepted."""
    if not isinstance(e10_payload, Mapping) or not isinstance(e14_payload, Mapping):
        raise InboundConflict("SNAPSHOT_NOT_OBJECT")
    snapshot = e14_payload.get("snapshot")
    if not isinstance(snapshot, Mapping):
        raise InboundConflict("SNAPSHOT_REQUIRED")
    if snapshot.get("snapshotSha256") != e10_manifest_sha256:
        raise InboundConflict("SNAPSHOT_SHA_MISMATCH")
    model_revision = snapshot.get("modelRevision")
    if not isinstance(model_revision, str) or not model_revision.strip():
        raise InboundConflict("SNAPSHOT_MODEL_REVISION_REQUIRED")
    if model_revision != e10_payload.get("modelRevision"):
        raise InboundConflict("SNAPSHOT_MODEL_REVISION_MISMATCH")
    e10_snapshot = e10_payload.get("snapshot")
    if isinstance(e10_snapshot, Mapping) and "modelRevision" in e10_snapshot:
        if model_revision != e10_snapshot.get("modelRevision"):
            raise InboundConflict("SNAPSHOT_MODEL_REVISION_MISMATCH")
    objects = e10_payload.get("objects", [])
    if not isinstance(objects, list):
        raise InboundConflict("E10_OBJECTS_REQUIRED")
    if isinstance(e10_snapshot, Mapping) and "elementCount" in e10_snapshot:
        if e10_snapshot.get("elementCount") != len(objects):
            raise InboundConflict("SNAPSHOT_ELEMENT_COUNT_MISMATCH")
    element_ids = set()
    for item in objects:
        if not isinstance(item, Mapping):
            raise InboundConflict("E10_OBJECT_INVALID")
        eid = item.get("elementId")
        if not isinstance(eid, str) or not eid.strip():
            raise InboundConflict("E10_ELEMENT_ID_REQUIRED")
        element_ids.add(eid)
    links = e14_payload.get("links", [])
    if not isinstance(links, list):
        raise InboundConflict("E14_LINKS_REQUIRED")
    missing = []
    for link in links:
        eid = link.get("elementId") if isinstance(link, Mapping) else None
        if not isinstance(eid, str) or not eid.strip():
            raise InboundConflict("E14_ELEMENT_ID_REQUIRED")
        if eid not in element_ids:
            missing.append(eid)
    if missing:
        raise InboundConflict("SNAPSHOT_ELEMENT_UNKNOWN: " + repr(missing))
    return {"passed": True, "snapshotSha256": snapshot["snapshotSha256"],
            "modelRevision": model_revision,
            "elementCount": len(objects), "linkedElementIds": sorted(
                {link["elementId"] for link in links}),
            "missingElementIds": []}


__all__ = ["INBOUND_KINDS", "InboundConflict", "InboundRegister", "validate_e14_snapshot"]
