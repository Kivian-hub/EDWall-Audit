"""Audit-side intake for Contracts training-return-data packages (E18 analogue).

The caller first validates the envelope with Contracts inspect_package(
purpose="training-return-data", training=True) and verify_closure. This module
only records the already-inspected return and guarantees idempotent local intake:
an exact repeat does not count twice, and conflicting bytes for the same
project/package/revision are rejected without mutation. It never closes a case,
edits an E16, publishes data, or turns a training return into accepted evidence.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from typing import Any, Mapping

RETURN_DATA_KIND = "return-data"
RETURN_DATA_PURPOSE = "training-return-data"
RETURN_DATA_STATUSES = frozenset({"open", "reopened", "resolved", "withdrawn"})
REQUIRED_FIELDS = frozenset({"releaseId", "releaseRevision", "baselineId", "baselineRevision",
                            "subject", "reason", "responsibleId", "dueAt", "status", "evidence"})


class ReturnDataConflict(ValueError):
    """A return-data record conflicts with an already accepted identity or shape."""


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_subject(subject: Any) -> None:
    if not isinstance(subject, Mapping) or subject.get("kind") not in ("attribute", "relation"):
        raise ReturnDataConflict("RETURN_SUBJECT_INVALID")
    expected = ({"kind", "objectId", "propertyId"} if subject["kind"] == "attribute"
                else {"kind", "objectId", "relationId", "targetId"})
    if set(subject) != expected or not all(_nonempty(subject[k]) for k in expected if k != "kind"):
        raise ReturnDataConflict("RETURN_SUBJECT_INVALID")


def validate_return_data_payload(payload: Mapping[str, Any]) -> None:
    """Guard the return-data fields used by the Audit intake; Contracts does the full envelope check."""
    if not isinstance(payload, Mapping):
        raise ReturnDataConflict("RETURN_PAYLOAD_NOT_OBJECT")
    if set(payload) != REQUIRED_FIELDS:
        raise ReturnDataConflict("RETURN_DATA_FIELDS")
    for name in ("releaseId", "releaseRevision", "baselineId", "baselineRevision", "reason",
                 "responsibleId", "dueAt", "status"):
        if not _nonempty(payload[name]):
            raise ReturnDataConflict("RETURN_FIELD_REQUIRED: " + name)
    _validate_subject(payload["subject"])
    if payload["status"] not in RETURN_DATA_STATUSES:
        raise ReturnDataConflict("RETURN_STATUS_UNKNOWN")
    evidence = payload["evidence"]
    if not isinstance(evidence, list) or not evidence or not all(_nonempty(v) for v in evidence):
        raise ReturnDataConflict("RETURN_EVIDENCE_REQUIRED")


class ReturnDataIntake:
    """Local idempotent receipt log for already-inspected training return-data packages."""

    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []

    def accept(self, inspected: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Accept once the *training-only* inspected return-data package; repeat is idempotent."""
        if getattr(inspected, "kind", None) != RETURN_DATA_KIND:
            raise ReturnDataConflict("RETURN_DATA_KIND_REQUIRED")
        if getattr(inspected, "purpose", None) != RETURN_DATA_PURPOSE:
            raise ReturnDataConflict("TRAINING_RETURN_DATA_PURPOSE_REQUIRED")
        if getattr(inspected, "synthetic", None) is not True or getattr(inspected, "partial", None) is not False:
            raise ReturnDataConflict("RETURN_DATA_MUST_BE_COMPLETE_SYNTHETIC_TRAINING")
        project_id = getattr(inspected, "project_id", None)
        package_id = getattr(inspected, "package_id", None)
        revision = getattr(inspected, "revision", None)
        manifest_sha256 = getattr(inspected, "manifest_sha256", None)
        if not (_nonempty(project_id) and _nonempty(package_id) and _nonempty(revision)
                and _nonempty(manifest_sha256)):
            raise ReturnDataConflict("INSPECTED_IDENTITY_REQUIRED")
        validate_return_data_payload(payload)
        payload_copy = deepcopy(dict(payload))
        payload_sha256 = sha256(_canonical(payload_copy).encode("utf-8")).hexdigest()
        key = (project_id, package_id, revision)
        previous = self._by_key.get(key)
        if previous is not None:
            if (previous["manifestSha256"] == manifest_sha256
                    and previous["payloadCanonicalSha256"] == payload_sha256):
                return {"accepted": False, "duplicate": True, "receipt": deepcopy(previous["receipt"])}
            raise ReturnDataConflict("RETURN_DATA_IDENTITY_CONFLICT: " + "/".join(key))
        receipt = {
            "receiptId": "return-data-" + manifest_sha256[:16], "projectId": project_id,
            "packageId": package_id, "revision": revision,
            "kind": RETURN_DATA_KIND, "purpose": RETURN_DATA_PURPOSE,
            "manifestSha256": manifest_sha256, "payloadCanonicalSha256": payload_sha256,
            "subject": deepcopy(payload_copy["subject"]), "status": payload_copy["status"],
            "responsibleId": payload_copy["responsibleId"], "dueAt": payload_copy["dueAt"],
            "evidence": deepcopy(payload_copy["evidence"]), "trainingOnly": True,
        }
        self._by_key[key] = {"manifestSha256": manifest_sha256, "payloadCanonicalSha256": payload_sha256,
                             "payload": payload_copy, "receipt": receipt}
        self._events.append({"projectId": project_id, "packageId": package_id, "revision": revision,
                             "manifestSha256": manifest_sha256, "payloadCanonicalSha256": payload_sha256})
        return {"accepted": True, "duplicate": False, "receipt": deepcopy(receipt)}

    def counts(self) -> dict[str, int]:
        return {"return-data": len(self._by_key)}

    def snapshot(self) -> dict[str, Any]:
        return {"schema": "ew04-return-data-intake-1",
                "records": [deepcopy(record) for record in self._by_key.values()],
                "events": deepcopy(self._events), "counts": self.counts()}


__all__ = ["RETURN_DATA_KIND", "RETURN_DATA_PURPOSE", "RETURN_DATA_STATUSES", "ReturnDataConflict",
           "ReturnDataIntake", "validate_return_data_payload"]
