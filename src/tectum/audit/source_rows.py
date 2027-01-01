"""CSV row operations for explicitly configured source tables."""

import csv
from io import StringIO
import json
from pathlib import PurePosixPath
from .profile import column_letter
from .profile_tables import csv_delimiter
from .tabular import model_project_columns, matches_model_project


def project_rows(data, before, lookup, require):
    prior = {table["id"]: table for table in before.get("tables", [])}
    tables = dict(prior) if data["mode"] == "delta" else {}
    changes = []
    entries = {entry["id"]: entry for entry in data["files"]}
    rules = data.get("rowTables", [])
    for rule in rules:
        source_id, keys = rule["id"], rule["keys"]
        previous = prior.get(source_id)
        delta = data["mode"] == "delta"
        if delta:
            require(previous is not None, "ROW_BASE_MISSING", source_id)
        if previous:
            require(previous["keys"] == keys, "ROW_KEY_CONFLICT", source_id)
        source, raw = lookup(source_id)
        try:
            text = raw.decode("utf-8-sig")
            reader = csv.reader(StringIO(text, newline=""), delimiter=csv_delimiter(text), strict=True)
            columns = next(reader, [])
            require(bool(columns) and len(columns) == len(set(columns)) and all(name.strip() for name in columns)
                    and all(key in columns for key in keys), "ROW_HEADER_INVALID", source_id)
            projects = model_project_columns(columns)
            require(len(projects) <= 1, "MODEL_PROJECT", source_id)
            action_offset = columns.index("_op") if "_op" in columns else None
            require(delta == (action_offset is not None), "ROW_OPERATION_HEADER", source_id)
            values = [name for name in columns if name != "_op"]
            if delta:
                require(values == previous["columns"], "ROW_COLUMNS_MISMATCH", source_id)
            old = {tuple(row["key"]): row for row in previous["rows"]} if previous else {}
            current = dict(old) if delta else {}
            seen = set()
            prefix = PurePosixPath(source["path"]).name
            for number, record in enumerate(reader, start=2):
                loc = f"{prefix}#{number}"
                require(len(record) == len(columns), "ROW_WIDTH_INVALID", loc)
                key = tuple(record[columns.index(column)] for column in keys)
                require(all(value.strip() for value in key), "ROW_KEY_MISSING", loc)
                require(key not in seen, "ROW_KEY_DUPLICATE", loc)
                seen.add(key)
                operation = record[action_offset] if delta else "snapshot"
                if operation != "remove":
                    require(matches_model_project(columns, lambda k: record[columns.index(k)], data["project"], True), "MODEL_PROJECT", loc)
                if delta:
                    require(operation in ("add", "replace", "remove"), "ROW_OPERATION_INVALID", loc)
                    require((key in current) == (operation != "add"), "ROW_ACTION_CONFLICT", loc)
                if operation == "remove":
                    require(all(not record[i] for i, name in enumerate(columns) if name not in keys and name != "_op"),
                            "ROW_REMOVE_HAS_VALUES", loc)
                    removed = current.pop(key)
                    changes.append({"id": source_id, "key": key, "state": "absent_pending_review",
                                    "evidence": {**source, "address": loc}, "previous": removed["evidence"]})
                    continue
                current[key] = {"key": key,
                                "evidence": {**source, "address": loc},
                                "cells": [{"column": name, "raw": record[i],
                                           "address": f"{prefix}#{column_letter(i + 1)}{number}"}
                                          for i, name in enumerate(columns) if name != "_op"]}
            if not delta:
                for key, entry in old.items():
                    if key not in current:
                        changes.append({"id": source_id, "key": key, "state": "absent_pending_review",
                                        "evidence": source, "previous": entry["evidence"]})
            tables[source_id] = {"id": source_id, "keys": keys, "columns": values, "rows": list(current.values())}
        except (UnicodeError, csv.Error) as exc:
            raise ValueError(f"ROW_PARSE_FAILED: {source_id}") from exc
    if data["mode"] == "delta":
        affected = set(prior) & entries.keys()
        require(affected <= {rule["id"] for rule in rules}, "ROW_RULE_REQUIRED", ",".join(sorted(affected)))
    return {"tables": [tables[name] for name in sorted(tables)], "changes": changes}


def row_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
