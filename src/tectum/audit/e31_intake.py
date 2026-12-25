"""Audit-side intake for E31 (3D -> Audit, draft/training-only) conflict review."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

E31_SCHEMA = "audit-e31-intake-1"
E31_PURPOSE = "E31"
_REQUIRED_CHECK_STATE = "unresolved"
_OPTIONAL_FIELDS = ("reviewedInputs", "notReturned", "limitations")


class E31IntakeError(ValueError):
    """Raised when an E31 conflict-review payload violates draft/training-only rules."""


def _require_nonempty_str(value: Any, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise E31IntakeError(code)
    return value.strip()


def _validate_observation(item: Any, index: int) -> dict[str, Any]:
    if not isinstance(item, Mapping):
        raise E31IntakeError(f"E31_OBSERVATION_NOT_OBJECT[{index}]")
    origin_root = _require_nonempty_str(
        item.get("originRoot"),
        f"E31_OBSERVATION_ORIGIN_ROOT_REQUIRED[{index}]",
    )
    derived_from_audit = item.get("derivedFromAudit")
    if not isinstance(derived_from_audit, bool):
        raise E31IntakeError(f"E31_OBSERVATION_DERIVED_FLAG_INVALID[{index}]")
    counted_independent = item.get("countedIndependent")
    if not isinstance(counted_independent, bool):
        raise E31IntakeError(f"E31_OBSERVATION_COUNTED_INDEPENDENT_INVALID[{index}]")
    if derived_from_audit and counted_independent:
        raise E31IntakeError(f"E31_DERIVED_OBSERVATION_CANNOT_BE_INDEPENDENT[{index}]")

    normalized = deepcopy(dict(item))
    normalized["originRoot"] = origin_root
    normalized["derivedFromAudit"] = derived_from_audit
    normalized["countedIndependent"] = counted_independent
    return normalized


def _validate_check(item: Any, index: int) -> dict[str, Any]:
    if not isinstance(item, Mapping):
        raise E31IntakeError(f"E31_CHECK_NOT_OBJECT[{index}]")
    if item.get("adjudicated") is not False:
        raise E31IntakeError(f"E31_CHECK_ADJUDICATED_MUST_BE_FALSE[{index}]")
    if item.get("state") != _REQUIRED_CHECK_STATE:
        raise E31IntakeError(f"E31_CHECK_STATE_MUST_BE_UNRESOLVED[{index}]")
    if "status" in item and item["status"] != _REQUIRED_CHECK_STATE:
        raise E31IntakeError(f"E31_CHECK_STATUS_MUST_BE_UNRESOLVED[{index}]")
    return deepcopy(dict(item))


def ingest_e31_conflict_review(
    payload: Mapping[str, Any],
    *,
    synthetic: bool = True,
) -> dict[str, Any]:
    """Validate and normalize a draft/training-only E31 (3D -> Audit) conflict review.

    Enforces:
    - `synthetic is True` (E31 is strictly draft/training-only).
    - Every observation preserves `originRoot`, `derivedFromAudit`, and
      `countedIndependent`; Audit-derived observations cannot be counted as
      independent.
    - Every check has `adjudicated is False` and `state == "unresolved"`.
    """
    if synthetic is not True:
        raise E31IntakeError("E31_SYNTHETIC_REQUIRED")
    if not isinstance(payload, Mapping):
        raise E31IntakeError("E31_PAYLOAD_NOT_OBJECT")

    observations = payload.get("observations")
    if not isinstance(observations, (list, tuple)):
        raise E31IntakeError("E31_OBSERVATIONS_NOT_ARRAY")
    checks = payload.get("checks")
    if not isinstance(checks, (list, tuple)):
        raise E31IntakeError("E31_CHECKS_NOT_ARRAY")

    normalized_observations = [
        _validate_observation(item, idx) for idx, item in enumerate(observations)
    ]
    normalized_checks = [
        _validate_check(item, idx) for idx, item in enumerate(checks)
    ]

    result: dict[str, Any] = {
        "schema": E31_SCHEMA,
        "purpose": E31_PURPOSE,
        "trainingOnly": True,
        "autoResolved": False,
        "requiresHumanReview": True,
        "synthetic": True,
        "observations": normalized_observations,
        "checks": normalized_checks,
        "independentCount": sum(
            1 for obs in normalized_observations if obs["countedIndependent"] is True
        ),
        "derivedCount": sum(
            1 for obs in normalized_observations if obs["derivedFromAudit"] is True
        ),
        "unresolvedCount": len(normalized_checks),
    }
    for field in _OPTIONAL_FIELDS:
        if field in payload:
            result[field] = deepcopy(payload[field])
    return result


__all__ = [
    "E31IntakeError",
    "E31_PURPOSE",
    "E31_SCHEMA",
    "ingest_e31_conflict_review",
]
