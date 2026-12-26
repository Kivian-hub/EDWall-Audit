"""Profile construction and validation before any joins are attempted."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any, Mapping

from .profile_tables import (
    FILTER_OPS, FILTER_SIDES, JOINS, KEY_TYPE, KEY_TYPES, ProfileError, file_reference,
)
from .profile_types import _parse_filter_literal


_REQUIRED_TOP = (
    "profileId", "version", "sourceRef", "grain", "measure", "unitField",
    "measureKind", "steps", "allocation", "scale", "rounding",
)
_ALLOWED_STEP = (
    "rightRef", "rightRowKey", "leftKey", "rightKey", "keyTypes", "join",
    "minMatches", "maxMatches", "filters", "recipientKey",
)


def ps01_profile(work_path: str | Path, assignments_path: str | Path, *,
                 revision: str = "R2", version: str = "1.0.0") -> dict[str, Any]:
    """Build the mandatory PS-01 profile for work.csv and assignments.csv."""
    return {
        "profileId": "PS-01",
        "version": version,
        "sourceRef": file_reference(work_path, revision),
        "grain": ["work_id"],
        "measure": "cost",
        "unitField": "currency",
        "measureKind": "sum",
        "steps": [{
            "rightRef": file_reference(assignments_path, revision),
            "rightRowKey": ["assignment_id"],
            "leftKey": ["work_id"],
            "rightKey": ["work_id"],
            "keyTypes": [{"left": "text", "right": "text"}],
            "join": "inner",
            "minMatches": 1,
            "maxMatches": 1,
            "filters": [],
            "recipientKey": ["contractor"],
        }],
        "allocation": "single",
        "scale": 2,
        "rounding": "HALF_EVEN",
    }


def derive_profile(profile: Mapping[str, Any], *, version: str,
                   profile_id: str | None = None) -> dict[str, Any]:
    """Copy an existing profile under a new version without mutating the original."""
    if not isinstance(version, str) or not version.strip():
        raise ProfileError("INVALID_PROFILE", "version", "new version is required")
    copied = json.loads(json.dumps(dict(profile), ensure_ascii=False))
    copied["version"] = version
    if profile_id is not None:
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise ProfileError("INVALID_PROFILE", "profileId", "profile id is required")
        copied["profileId"] = profile_id
    validate_profile(copied)
    return copied


def _require_str(value: Any, locator: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ProfileError("INVALID_PROFILE", locator, "non-empty string required")


def _require_ref(ref: Any, locator: str) -> None:
    if not isinstance(ref, dict) or not ref:
        raise ProfileError("INVALID_PROFILE", locator, "reference object required")
    _require_str(ref.get("version"), f"{locator}.version")
    sha = ref.get("sha256")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ProfileError("INVALID_PROFILE", f"{locator}.sha256", "lower-case SHA-256 required")


def _validate_filter(flt: Any, locator: str) -> None:
    if not isinstance(flt, dict):
        raise ProfileError("INVALID_PROFILE", locator, "filter object required")
    _require_str(flt.get("column"), f"{locator}.column")
    side = flt.get("side")
    if side not in FILTER_SIDES:
        raise ProfileError("INVALID_PROFILE", f"{locator}.side", "left or right required")
    op = flt.get("op")
    if op not in FILTER_OPS:
        raise ProfileError("INVALID_PROFILE", f"{locator}.op", "equals, in, interval or empty")
    _require_str(flt.get("type"), f"{locator}.type")
    if flt["type"] not in KEY_TYPES:
        raise ProfileError("INVALID_PROFILE", f"{locator}.type", "unsupported filter type")
    if "exclude" in flt and not isinstance(flt["exclude"], list):
        raise ProfileError("INVALID_PROFILE", f"{locator}.exclude", "list required")
    if op == "equals":
        if "value" not in flt:
            raise ProfileError("INVALID_PROFILE", f"{locator}.value", "typed value required")
    elif op == "in":
        values = flt.get("values")
        if not isinstance(values, list) or not values:
            raise ProfileError("INVALID_PROFILE", f"{locator}.values", "non-empty list required")
    elif op == "interval":
        lower = flt.get("lower")
        upper = flt.get("upper")
        if lower is None and upper is None:
            raise ProfileError("INVALID_PROFILE", locator, "interval bound required")
        if lower is not None and upper is not None:
            parsed = _parse_filter_literal(lower, flt["type"], f"{locator}.lower")
            parsed_upper = _parse_filter_literal(upper, flt["type"], f"{locator}.upper")
            if parsed >= parsed_upper:
                raise ProfileError("INVALID_PROFILE", locator, "lower must be below upper")


def validate_profile(profile: Mapping[str, Any]) -> None:
    """Validate one profile object against 08-LOGIC A01 and the AuditProfile schema."""
    if not isinstance(profile, dict):
        raise ProfileError("INVALID_PROFILE", "profile", "object required")
    keys = set(profile)
    missing = [k for k in _REQUIRED_TOP if k not in keys]
    if missing:
        raise ProfileError("INVALID_PROFILE", missing[0], "required field")
    extra = sorted(keys - set(_REQUIRED_TOP))
    if extra:
        raise ProfileError("INVALID_PROFILE", extra[0], "unknown field")
    _require_str(profile["profileId"], "profileId")
    _require_str(profile["version"], "version")
    _require_ref(profile["sourceRef"], "sourceRef")
    grain = profile["grain"]
    if not isinstance(grain, list) or not grain:
        raise ProfileError("INVALID_PROFILE", "grain", "non-empty list required")
    if any(not isinstance(g, str) or not g.strip() for g in grain):
        raise ProfileError("INVALID_PROFILE", "grain", "column names required")
    if len(set(grain)) != len(grain):
        raise ProfileError("INVALID_PROFILE", "grain", "unique columns required")
    for field_name in ("measure", "unitField", "measureKind", "rounding"):
        _require_str(profile[field_name], field_name)
    allocation = profile["allocation"]
    if isinstance(allocation, str):
        _require_str(allocation, "allocation")
    elif not isinstance(allocation, dict) or not allocation:
        raise ProfileError("INVALID_PROFILE", "allocation", "string or object required")
    scale = profile["scale"]
    if type(scale) is not int or scale < 0:
        raise ProfileError("INVALID_PROFILE", "scale", "non-negative integer required")
    steps = profile["steps"]
    if not isinstance(steps, list) or not steps:
        raise ProfileError("INVALID_PROFILE", "steps", "at least one step required")
    for i, step in enumerate(steps):
        loc = f"steps[{i}]"
        if not isinstance(step, dict):
            raise ProfileError("INVALID_PROFILE", loc, "object required")
        unknown = sorted(set(step) - set(_ALLOWED_STEP))
        if unknown:
            raise ProfileError("INVALID_PROFILE", f"{loc}.{unknown[0]}", "unknown field")
        for req in ("rightRef", "rightRowKey", "leftKey", "rightKey", "join",
                    "minMatches", "maxMatches"):
            if req not in step:
                raise ProfileError("INVALID_PROFILE", f"{loc}.{req}", "required field")
        _require_ref(step["rightRef"], f"{loc}.rightRef")
        for name in ("leftKey", "rightKey", "rightRowKey", "recipientKey"):
            if name == "recipientKey" and name not in step:
                raise ProfileError("INVALID_PROFILE", f"{loc}.recipientKey", "required field")
            value = step[name]
            if not isinstance(value, list) or not value or any(
                    not isinstance(c, str) or not c.strip() for c in value):
                raise ProfileError("INVALID_PROFILE", f"{loc}.{name}",
                                   "non-empty list of column names required")
        if len(step["leftKey"]) != len(step["rightKey"]):
            raise ProfileError("INVALID_PROFILE", loc, "leftKey and rightKey length must match")
        key_types = step.get("keyTypes")
        if not isinstance(key_types, list) or len(key_types) != len(step["leftKey"]):
            raise ProfileError(KEY_TYPE, f"{loc}.keyTypes",
                               "type for every key component is required")
        for j, entry in enumerate(key_types):
            if not isinstance(entry, dict):
                raise ProfileError("INVALID_PROFILE", f"{loc}.keyTypes[{j}]", "object required")
            left_type = entry.get("left")
            right_type = entry.get("right")
            if left_type not in KEY_TYPES or right_type not in KEY_TYPES:
                raise ProfileError("INVALID_PROFILE", f"{loc}.keyTypes[{j}]",
                                   "unsupported key type")
            if left_type != right_type:
                raise ProfileError(KEY_TYPE, f"{loc}.keyTypes[{j}]",
                                   "left and right component types must match")
        join = step["join"]
        if join not in JOINS:
            raise ProfileError("INVALID_PROFILE", f"{loc}.join", "inner or left required")
        min_m = step["minMatches"]
        max_m = step["maxMatches"]
        if type(min_m) is not int or min_m < 0:
            raise ProfileError("INVALID_PROFILE", f"{loc}.minMatches",
                               "non-negative integer required")
        if max_m is not None and (type(max_m) is not int or max_m < 0):
            raise ProfileError("INVALID_PROFILE", f"{loc}.maxMatches",
                               "non-negative integer or null required")
        if max_m is not None and max_m < min_m:
            raise ProfileError("INVALID_PROFILE", f"{loc}.maxMatches",
                               "maxMatches must be >= minMatches")
        filters = step.get("filters", [])
        if not isinstance(filters, list):
            raise ProfileError("INVALID_PROFILE", f"{loc}.filters", "list required")
        for j, flt in enumerate(filters):
            _validate_filter(flt, f"{loc}.filters[{j}]")
