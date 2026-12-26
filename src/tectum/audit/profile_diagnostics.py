"""Per-preview issues, reference checks and script diagnostics."""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from .profile_tables import (
    COLUMN_MISSING, MIXED_SCRIPT_TAG, SOURCE_HASH_MISMATCH, SOURCE_VERSION_MISMATCH, Table,
)
from .profile_types import _evaluate_key


# Cyrillic/Latin visual homoglyphs.  Only the listed pairs are treated as
# confusable when reporting MIXED_SCRIPT_TAG; no key is ever rewritten.
_CYR_TO_LAT = {
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
    "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X", "І": "I", "Ј": "J",
    "Ѕ": "S", "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s",
}
_LAT_TO_CYR = {v: k for k, v in _CYR_TO_LAT.items()}


class Diagnostics:
    """Deduplicate within one preview while retaining the first blocking order."""

    def __init__(self):
        self.issues = []
        self.warnings = []
        self.seen = set()
        self.block_reasons = []

    def add_issue(self, issue: dict[str, Any]) -> None:
        signature = (issue.get("code"), issue.get("side"), issue.get("address"),
                     issue.get("column"), issue.get("reason"), issue.get("row"),
                     issue.get("step"), tuple(issue.get("addresses") or ()),
                     tuple(issue.get("rows") or ()))
        if signature not in self.seen:
            self.seen.add(signature)
            self.issues.append(issue)

    def add_warning(self, warning: dict[str, Any]) -> None:
        signature = (warning.get("code"), warning.get("value"), warning.get("address"))
        if signature not in self.seen:
            self.seen.add(signature)
            self.warnings.append(warning)

    def block(self, code: str) -> None:
        if code not in self.block_reasons:
            self.block_reasons.append(code)


def _scan_mixed_script(occurrences: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect mixed Cyrillic/Latin lookalikes without merging keys (DEC-05)."""
    entries = list(occurrences)
    by_value: dict[str, list[dict[str, Any]]] = {}
    for item in entries:
        by_value.setdefault(item["value"], []).append(item)
    warnings: list[dict[str, Any]] = []
    emitted: set[str] = set()

    def has_latin(text: str) -> bool:
        return any(("A" <= ch <= "Z") or ("a" <= ch <= "z") for ch in text)

    def has_cyrillic(text: str) -> bool:
        return any(0x0400 <= ord(ch) <= 0x04FF for ch in text)

    def chars(text: str) -> list[dict[str, Any]]:
        result = []
        for position, ch in enumerate(text):
            if ch in _CYR_TO_LAT:
                result.append({"position": position, "char": ch,
                               "codepoint": f"U+{ord(ch):04X}", "script": "Cyrillic",
                               "latinLookalike": _CYR_TO_LAT[ch],
                               "latinLookalikeCodepoint": f"U+{ord(_CYR_TO_LAT[ch]):04X}"})
            elif ch in _LAT_TO_CYR:
                result.append({"position": position, "char": ch,
                               "codepoint": f"U+{ord(ch):04X}", "script": "Latin",
                               "cyrillicLookalike": _LAT_TO_CYR[ch],
                               "cyrillicLookalikeCodepoint": f"U+{ord(_LAT_TO_CYR[ch]):04X}"})
        return result

    def skeleton(text: str) -> str:
        return "".join(_CYR_TO_LAT.get(ch, ch) for ch in text)

    # Case 1: a single identifier mixes Cyrillic and Latin letters.
    for value, items in by_value.items():
        if has_latin(value) and has_cyrillic(value):
            emitted.add(value)
            warnings.append({
                "code": MIXED_SCRIPT_TAG,
                "value": value,
                "addresses": [i["address"] for i in items],
                "side": items[0]["side"],
                "column": items[0]["column"],
                "characters": chars(value),
                "confusableWith": [],
                "message": "identifier mixes Cyrillic and Latin characters; no automatic merge",
            })

    # Case 2: distinct identifiers collapse to the same homoglyph skeleton.
    groups: dict[str, list[str]] = {}
    for value in by_value:
        groups.setdefault(skeleton(value), []).append(value)
    for skel, values in groups.items():
        if len(values) < 2:
            continue
        if not (any(has_latin(v) for v in values) and any(has_cyrillic(v) for v in values)):
            continue
        for value in values:
            if value in emitted:
                continue
            emitted.add(value)
            items = by_value[value]
            others = [v for v in sorted(values) if v != value]
            warnings.append({
                "code": MIXED_SCRIPT_TAG,
                "value": value,
                "addresses": [i["address"] for i in items],
                "side": items[0]["side"],
                "column": items[0]["column"],
                "characters": chars(value),
                "confusableWith": others,
                "skeleton": skel,
                "message": "mixed-script lookalike identifier; no automatic merge",
            })
    warnings.sort(key=lambda w: (w["value"], w["addresses"]))
    return warnings


def _validate_ref_against_table(ref: Mapping[str, Any], table: Table, side: str,
                                issues: list[dict[str, Any]]) -> bool:
    ok = True
    if ref.get("version") and table.version and ref["version"] != table.version:
        issues.append({"code": SOURCE_VERSION_MISMATCH, "side": side,
                       "expected": ref["version"], "observed": table.version,
                       "message": f"{table.name} version differs from profile reference"})
        ok = False
    if ref.get("sha256") and table.sha256 and ref["sha256"] != table.sha256:
        issues.append({"code": SOURCE_HASH_MISMATCH, "side": side,
                       "expected": ref["sha256"], "observed": table.sha256,
                       "message": f"{table.name} SHA-256 differs from profile reference"})
        ok = False
    return ok


def check_inputs(profile, source, resolved_right, notes: Diagnostics):
    issues = notes.issues
    ref_ok = _validate_ref_against_table(profile["sourceRef"], source, "left", issues)
    if not ref_ok:
        notes.block(SOURCE_HASH_MISMATCH if any(i["code"] == SOURCE_HASH_MISMATCH for i in issues)
              else SOURCE_VERSION_MISMATCH)
    for step_index, (step, table) in enumerate(zip(profile["steps"], resolved_right)):
        before = len(issues)
        if not _validate_ref_against_table(step["rightRef"], table, "right", issues):
            for i in range(before, len(issues)):
                notes.block(issues[i]["code"])

    # Column presence checks.
    grain_columns = profile["grain"]
    for column in grain_columns:
        if column not in source.columns:
            notes.add_issue({"code": COLUMN_MISSING, "side": "left", "table": source.name,
                             "column": column, "message": f"grain column {column} is missing"})
            notes.block(COLUMN_MISSING)
    # Measure and unit columns are mandatory in the source table (complete input).
    for field_name in ("measure", "unitField"):
        column = profile[field_name]
        if column not in source.columns:
            notes.add_issue({"code": COLUMN_MISSING, "side": "left", "table": source.name,
                             "column": column, "field": field_name,
                             "message": f"{field_name} column {column} is missing"})
            notes.block(COLUMN_MISSING)


def check_scripts(profile, step_states, grain_occurrences, notes: Diagnostics):
    # Mixed-script diagnostics across all key identifiers.
    all_key_occurrences: list[dict[str, Any]] = list(grain_occurrences)
    for step_state in step_states:
        table = step_state["table"]
        step = profile["steps"][step_state["step"]]
        right_kinds = [t["right"] for t in step["keyTypes"]]
        row_key_kinds = [dict(zip(step["rightKey"], right_kinds)).get(c, "text")
                         for c in step["rightRowKey"]]
        next_left_kinds: dict[str, str] = {}
        if step_state["step"] + 1 < len(profile["steps"]):
            next_step = profile["steps"][step_state["step"] + 1]
            for column, entry in zip(next_step["leftKey"], next_step["keyTypes"]):
                next_left_kinds.setdefault(column, entry["left"])
        recipient_columns = list(step.get("recipientKey", []))
        recipient_kinds = [
            dict(zip(step["rightKey"], right_kinds)).get(c)
            or next_left_kinds.get(c) or "text"
            for c in recipient_columns
        ]
        for row in table.rows:
            join_result = _evaluate_key(row, row.cells, step["rightKey"], right_kinds,
                                        side="right", table_name=table.name)
            if join_result.key is not None:
                for column, typed_value in zip(step["rightKey"], join_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "right",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
            row_key_result = _evaluate_key(row, row.cells, step["rightRowKey"],
                                           row_key_kinds, side="right",
                                           table_name=table.name)
            if row_key_result.key is not None:
                for column, typed_value in zip(step["rightRowKey"], row_key_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "right",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
            recipient_result = _evaluate_key(row, row.cells, recipient_columns,
                                             recipient_kinds, side="right",
                                             table_name=table.name)
            if recipient_result.key is not None:
                for column, typed_value in zip(recipient_columns, recipient_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "right",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
        # Left join keys of every step: the source table for step 0 and the
        # previous right table for later steps (their own key types apply).
        left_table = step_state["left_table"]
        left_kinds = [t["left"] for t in step["keyTypes"]]
        for row in left_table.rows:
            left_result = _evaluate_key(row, row.cells, step["leftKey"],
                                        left_kinds, side="left",
                                        table_name=left_table.name)
            if left_result.key is not None:
                for column, typed_value in zip(step["leftKey"], left_result.typed):
                    all_key_occurrences.append({"value": typed_value, "side": "left",
                                                "column": column,
                                                "address": row.cells[column].address
                                                if column in row.cells else row.address})
    # Only string key values participate in homoglyph diagnostics.
    deduped_occurrences: dict[tuple[Any, ...], dict[str, Any]] = {}
    for occurrence in all_key_occurrences:
        if not isinstance(occurrence["value"], str):
            continue
        signature = (occurrence["value"], occurrence["side"], occurrence["column"],
                     occurrence["address"])
        deduped_occurrences.setdefault(signature, occurrence)
    for warning in _scan_mixed_script(deduped_occurrences.values()):
        notes.add_warning(warning)
