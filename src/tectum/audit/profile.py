"""Audit profile, key typing and join preview (A01).

The module keeps original keys and source addresses, compares composite keys
component by component without implicit normalisation, reports empty keys,
duplicates, missing matches, scope filters and mixed-script/lost-leading-zero
warnings.  It never mutates source rows.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from .profile_tables import (
    COLUMN_MISSING, Cell, EMPTY_KEY, FILTER_OPS, FILTER_SIDES, GRAIN_CONFLICT, JOINS, KEY_TYPE,
    KEY_TYPES, KeyResult, LEADING_ZERO_LOST, MIXED_SCRIPT_TAG, ProfileError, RIGHT_ID_CONFLICT,
    RIGHT_ORPHAN, Row, SOURCE_HASH_MISMATCH, SOURCE_VERSION_MISMATCH, Table, cell_address,
    column_letter, file_reference, load_csv, make_table, sha256_file,
)
from .profile_types import apply_filters, row_key_display
from .profile_schema import derive_profile, ps01_profile, validate_profile
from .profile_diagnostics import Diagnostics, check_inputs, check_scripts
from .profile_index import index_grain, index_source_keys, index_steps
from .profile_paths import reverse_matches, trace_joins


def _resolve_tables(profile, right_tables):
    # Resolve right tables per step.
    resolved_right: list[Table] = []
    if isinstance(right_tables, Table):
        candidates = [right_tables]
    elif isinstance(right_tables, Mapping):
        candidates = None
        for i, step in enumerate(profile["steps"]):
            ref = step["rightRef"]
            table = (right_tables.get(ref.get("path"))
                     or right_tables.get(Path(ref.get("path", "")).name)
                     or right_tables.get(i))
            if table is None:
                raise ProfileError("SOURCE_MISSING", f"steps[{i}].rightRef",
                                   f"right table {ref.get('path')} was not supplied")
            resolved_right.append(table)
    else:
        candidates = list(right_tables)
    if candidates is not None:
        if len(candidates) < len(profile["steps"]):
            raise ProfileError("SOURCE_MISSING", "steps",
                               "a right table is required for every step")
        resolved_right = candidates[:len(profile["steps"])]

    return resolved_right


def preview_profile(profile: Mapping[str, Any], source: Table,
                    right_tables: Mapping[str, Table] | Sequence[Table] | Table, *,
                    trace_paths: bool = False) -> dict[str, Any]:
    """Preview source/right keys, matches, multiplicity and violations.

    The preview is read-only: it never changes row values or order and never
    merges keys that differ by case, spaces, script or leading zeros.
    """
    validate_profile(profile)

    notes = Diagnostics()
    resolved_right = _resolve_tables(profile, right_tables)
    check_inputs(profile, source, resolved_right, notes)
    grain_keys, grain_occurrences = index_grain(profile, source, notes)
    step_states = index_steps(profile, source, resolved_right, notes)
    source_keys = index_source_keys(profile, source, step_states, notes)
    check_scripts(profile, step_states, grain_occurrences, notes)
    source_preview, paths, path_events, right_orphans = trace_joins(
        profile, step_states, grain_keys, source_keys, trace_paths, notes)
    right_preview = reverse_matches(profile, step_states, source_preview, source_keys)

    grain_columns = profile["grain"]
    step0_table = step_states[0]["table"]
    issues, warnings = notes.issues, notes.warnings
    ordered_issues = sorted(issues, key=lambda i: (
        str(i.get("code")), str(i.get("side")), str(i.get("address")), str(i.get("column"))))
    # Ensure step state type errors imply blocked.
    if any(state["type_error"] for state in step_states):
        notes.block(KEY_TYPE)
    matched_row_count = sum(len(item["rightAddresses"]) for item in source_preview)
    excluded_all = [ex for st in step_states for ex in st.get("excluded", [])]
    return {
        **({"pathEvents": path_events, "finalPaths": [
            {"sourceRow": path["source"].index, "trail": list(path["trail"]),
             "withinBounds": path["withinBounds"]} for path in paths
        ]} if trace_paths else {}),
        "profileId": profile["profileId"],
        "version": profile["version"],
        "measure": {
            "grain": list(grain_columns),
            "measure": profile["measure"],
            "unitField": profile["unitField"],
            "measureKind": profile["measureKind"],
        },
        "allocation": profile["allocation"],
        "scale": profile["scale"],
        "rounding": profile["rounding"],
        "blocked": bool(notes.block_reasons),
        "blockReasons": notes.block_reasons,
        "source": {
            "name": source.name,
            "path": source.path,
            "version": source.version,
            "sha256": source.sha256,
            "rows": len(source.rows),
        },
        "right": [{
            "name": state["table"].name,
            "path": state["table"].path,
            "version": state["table"].version,
            "sha256": state["table"].sha256,
            "rows": len(state["table"].rows),
            "step": state["step"],
        } for state in step_states],
        "keys": {
            "source": source_preview,
            "right": right_preview,
        },
        "sourceKeys": source_preview,
        "rightKeys": right_preview,
        "multiplicity": [{
            "sourceAddress": item["address"],
            "sourceRow": item["row"],
            "matches": item["matches"],
            "minMatches": item["minMatches"],
            "maxMatches": item["maxMatches"],
            "withinBounds": item["withinBounds"],
            "status": item["multiplicity"],
            "rightRowIds": item["rightRowIds"],
            "rightAddresses": item["rightAddresses"],
        } for item in source_preview],
        "violations": ordered_issues,
        "rightOrphans": right_orphans,
        "warnings": sorted(warnings, key=lambda w: (str(w.get("code")), str(w.get("value")),
                                                    str(w.get("address")))),
        "excludedKeys": excluded_all,
        "totals": {
            "sourceRows": len(source.rows),
            "rightRows": len(step0_table.rows),
            "matchedRowCount": matched_row_count,
            "sourceRowsWithMatches": sum(1 for i in source_preview if i["matches"] > 0),
            "sourceRowsWithoutMatches": sum(1 for i in source_preview if i["matches"] == 0),
            "rightOrphanCount": len(right_orphans),
            "pathCount": len(paths),
            "violationCount": len(ordered_issues),
            "warningCount": len(warnings),
        },
    }


__all__ = [
    "Cell", "KeyResult", "ProfileError", "Row", "Table",
    "EMPTY_KEY", "GRAIN_CONFLICT", "KEY_TYPE", "LEADING_ZERO_LOST",
    "MIXED_SCRIPT_TAG", "RIGHT_ID_CONFLICT", "RIGHT_ORPHAN",
    "apply_filters", "cell_address", "column_letter", "derive_profile",
    "file_reference", "load_csv", "make_table", "preview_profile",
    "ps01_profile", "sha256_file", "validate_profile",
]
