"""Shared inputs for account and profile tests."""
from __future__ import annotations

from pathlib import Path


SOURCE = Path(__file__).resolve().parents[3] / "tests/fixtures/audit-v1"
INPUT = SOURCE / "contracts" / "input" / "data"
RECON_R2 = SOURCE / "contracts" / "wire" / "reconciliation-R2" / "data" / "payload.json"


def custom_profile(source: "object", right: "object", *, grain=("work_id",),
                   left=("work_id",), right_keys=("work_id",),
                   key_types=(("text", "text"),), join="inner",
                   min_matches=1, max_matches=1, filters=(), version="1.0.0",
                   row_key=("assignment_id",), profile_id="PS-01"):
    return {
        "profileId": profile_id,
        "version": version,
        "sourceRef": {"path": source.name, "address": source.name,
                      "version": source.version or "T1", "sha256": source.sha256},
        "grain": list(grain),
        "measure": "cost",
        "unitField": "currency",
        "measureKind": "sum",
        "steps": [{
            "rightRef": {"path": right.name, "address": right.name,
                         "version": right.version or "T1", "sha256": right.sha256},
            "rightRowKey": list(row_key),
            "leftKey": list(left),
            "rightKey": list(right_keys),
            "keyTypes": [{"left": a, "right": b} for a, b in key_types],
            "join": join,
            "minMatches": min_matches,
            "maxMatches": max_matches,
            "filters": list(filters),
            "recipientKey": ["contractor"],
        }],
        "allocation": "single",
        "scale": 2,
        "rounding": "HALF_EVEN",
    }


def codes(result):
    return [item["code"] for item in result["violations"]]
