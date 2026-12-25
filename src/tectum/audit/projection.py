"""AU-8 local draft projections E11/E12/E13/E16 and disputed-field guard.

These are local views over evidence candidates, not external transmissions and
not accepted Contracts envelopes (all matching Contracts profiles are draft).
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence


PROJECTION_SCHEMA = "au-8-local-projection-1"
VALUE_STATUSES = {"observed", "checked", "candidate", "agreed", "disputed", "rejected"}


class ProjectionError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ProjectionError(message)


def _target_key(row: Mapping[str, Any]) -> tuple:
    if "relationId" in row:
        return ("link", row.get("objectId"), row.get("relationId"), row.get("targetId"))
    return ("value", row.get("objectId"), row.get("propertyId"))


def _validate(row: Mapping[str, Any]) -> None:
    _need(isinstance(row, Mapping), "ROW_NOT_OBJECT")
    _need(isinstance(row.get("status"), str) and row["status"] in VALUE_STATUSES, "STATUS")
    _need(isinstance(row.get("objectId"), str) and row["objectId"], "OBJECT_ID")
    _need(isinstance(row.get("classId"), str) and row["classId"], "CLASS_ID")
    if "relationId" in row:
        _need(isinstance(row.get("relationId"), str) and row["relationId"], "RELATION_ID")
        _need(isinstance(row.get("targetId"), str) and row["targetId"], "TARGET_ID")
    else:
        _need(isinstance(row.get("propertyId"), str) and row["propertyId"], "PROPERTY_ID")
        _need(type(row.get("raw")) is str and type(row.get("value")) is str, "RAW_VALUE_TEXT")
        _need(row.get("unit") is None or isinstance(row.get("unit"), str), "UNIT")
    if row["status"] == "agreed":
        _need(isinstance(row.get("decisionId"), str) and row["decisionId"], "AGREED_NEEDS_DECISION")
    elif "decisionId" in row:
        _need(row.get("decisionId") is None, "NON_AGREED_DECISION_NULL")
    _need(isinstance(row.get("evidence"), Mapping) and row["evidence"].get("locator"), "EVIDENCE_LOCATOR")


def build_local_projection(candidates: Sequence[Mapping[str, Any]], *, purpose: str) -> dict[str, Any]:
    """Build one local view: E11=all, E12=checked/agreed, E16=agreed only.

    A disputed field can never occur in E16 even if another row for the same
    field claims agreed: this raises DISPUTED_FIELD_AGREED.
    """
    _need(purpose in {"E11", "E12", "E16"}, "PURPOSE")
    rows = [deepcopy(dict(row)) for row in candidates]
    for row in rows:
        _validate(row)
    disputed = {_target_key(row)[0:3] if _target_key(row)[0] == "value" else _target_key(row)
                for row in rows if row["status"] == "disputed"}
    if purpose in {"E12", "E16"}:
        for row in rows:
            if row["status"] == "agreed":
                key = _target_key(row)
                marker = key[0:3] if key[0] == "value" else key
                _need(marker not in disputed, "DISPUTED_FIELD_AGREED")
    if purpose == "E11":
        selected = rows
    elif purpose == "E12":
        selected = [row for row in rows if row["status"] in {"checked", "agreed"}]
    else:
        selected = [row for row in rows if row["status"] == "agreed"]
    if purpose != "E11":
        seen = set()
        for row in selected:
            key = _target_key(row)
            _need(key not in seen, "DUPLICATE_PROJECTION_KEY: " + repr(key))
            seen.add(key)
    excluded = [{"kind": _target_key(row)[0], **_exclusion(row)} for row in rows
                if row not in selected]
    return {"schema": PROJECTION_SCHEMA, "purpose": purpose,
            "recipient": {"E11": "3D", "E12": "3D", "E16": "Handover"}[purpose],
            "values": [row for row in selected if "relationId" not in row],
            "links": [row for row in selected if "relationId" in row],
            "excluded": excluded, "status": "local-draft-only"}


def _exclusion(row: Mapping[str, Any]) -> dict[str, Any]:
    out = {"status": row["status"]}
    if "relationId" in row:
        out.update(objectId=row["objectId"], relationId=row["relationId"], targetId=row["targetId"])
    else:
        out.update(objectId=row["objectId"], propertyId=row["propertyId"])
    return out


def build_quality_projection(ledger_snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Local E13 quality view from an IssueLedger.snapshot() (no 3D transmission)."""
    cases = ledger_snapshot.get("cases", {})
    rows = []
    for case in cases.values():
        key = case["key"]
        state = case["state"]
        rows.append({"caseId": case["caseId"], "objectId": key["subjectId"],
                     "ruleFamily": key["ruleFamily"], "propertyId": key["propertyId"],
                     "state": state, "episode": case["episode"],
                     "reviewRequired": bool(case.get("reviewRequired")),
                     "blocking": state in {"new", "persisting", "reopened", "absent_pending_review", "review_required"}})
    rows.sort(key=lambda row: (row["objectId"], row["ruleFamily"], row["propertyId"]))
    return {"schema": PROJECTION_SCHEMA, "purpose": "E13", "recipient": "3D",
            "cases": rows, "counts": {"total": len(rows),
                                      "blocking": sum(row["blocking"] for row in rows)},
            "status": "local-draft-only"}


def sha256_json(value: Any) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def projection_digest(projection: Mapping[str, Any]) -> str:
    return sha256_json(projection)


def to_contracts_payload(
    projection: Mapping[str, Any],
    *,
    rule_revision: str | None = None,
    source_revisions: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Convert a local AU-8 projection to its Contracts payloads-0.1.3.json shape.

    Supports E11 (``observations``), E12 (``validated``), E13 (``quality``),
    and E16 (``validated``). Local draft builders are left unchanged.
    """
    _need(isinstance(projection, Mapping), "PROJECTION_NOT_OBJECT")
    purpose = projection.get("purpose")
    if purpose == "E11":
        values = deepcopy(list(projection.get("values", [])))
        links = deepcopy(list(projection.get("links", [])))
        observations = values + links
        if source_revisions is not None:
            revisions = [str(item) for item in source_revisions]
        else:
            seen: list[str] = []
            for row in observations:
                ev = row.get("evidence") if isinstance(row, Mapping) else None
                rev = ev.get("inputRevision") or ev.get("inputId") if isinstance(ev, Mapping) else None
                if isinstance(rev, str) and rev and rev not in seen:
                    seen.append(rev)
            revisions = seen
        _need(bool(revisions), "SOURCE_REVISIONS_REQUIRED")
        return {"sourceRevisions": revisions, "observations": observations}
    if purpose in {"E12", "E16"}:
        values = deepcopy(list(projection.get("values", [])))
        links = deepcopy(list(projection.get("links", [])))
        if purpose == "E16":
            _need(all(row.get("status") == "agreed" for row in values + links), "E16_ONLY_AGREED")
        return {"values": values, "links": links}
    if purpose == "E13":
        findings = deepcopy(list(projection.get("cases", [])))
        counts = projection.get("counts", {})
        total = counts.get("total", len(findings)) if isinstance(counts, Mapping) else len(findings)
        blocking = (counts.get("blocking", sum(1 for row in findings if row.get("blocking")))
                    if isinstance(counts, Mapping) else sum(1 for row in findings if row.get("blocking")))
        rev = rule_revision if rule_revision is not None else projection.get("ruleRevision", "local-draft")
        _need(isinstance(rev, str) and bool(rev), "RULE_REVISION_REQUIRED")
        return {
            "ruleRevision": rev,
            "coverage": {"total": total, "blocking": blocking},
            "findings": findings,
        }
    raise ProjectionError("UNSUPPORTED_PURPOSE: " + repr(purpose))


__all__ = [
    "PROJECTION_SCHEMA",
    "ProjectionError",
    "build_local_projection",
    "build_quality_projection",
    "projection_digest",
    "to_contracts_payload",
]
