"""Deterministic analysis of a locally approved, already scoped CSV extract."""
from collections import defaultdict
from decimal import Decimal
from io import StringIO
import csv
import re

from .assignments import require
from .profile_tables import csv_delimiter


def extract(raw):
    require(0 < len(raw) <= 8 * 1024 * 1024)
    text = raw.decode("utf-8-sig")
    reader = csv.reader(StringIO(text, newline=""), delimiter=csv_delimiter(text), strict=True)
    columns = next(reader, [])
    require(0 < len(columns) <= 64 and len(columns) == len(set(columns))
            and all(c.strip() and len(c) <= 120 for c in columns))
    rows = []
    for number, values in enumerate(reader, 2):
        require(number <= 12001 and len(values) == len(columns) and all(len(x) <= 4096 for x in values))
        rows.append((number, dict(zip(columns, values))))
    return columns, rows


def aggregate(raw, options):
    """Record every contributing row. A distinct key belongs to just one group."""
    columns, entries = extract(raw)
    require(type(options) is dict and set(options) == {"group", "filter", "key", "measure", "unit"})
    group, where, key, measure, unit = (options[k] for k in ("group", "filter", "key", "measure", "unit"))
    require(group in columns and type(where) is dict and set(where) <= set(columns)
            and all(isinstance(v, str) for v in where.values()))
    require(isinstance(key, list) and all(f in columns for f in key) and len(set(key)) == len(key))
    require((measure is None and unit is None) or measure in columns and unit in columns)
    seen, groups, sources = {}, defaultdict(list), {}
    for index, row in entries:
        if any(row[k] != v for k, v in where.items()):
            continue
        identity = tuple(row[k] for k in key) if key else (index,)
        require(all(identity))
        name = row[group], row[unit] if unit else None
        amount = Decimal(1)
        if measure:
            require(bool(name[1]) and re.fullmatch(r"-?[0-9]{1,14}(?:\.[0-9]{1,8})?", row[measure]))
            amount = Decimal(row[measure])
        if identity in seen:
            require(seen[identity] == (name, amount))
            continue
        seen[identity] = name, amount
        groups[name].append((index, amount))
        sources[index] = row
    return dict(columns=columns, count=len(seen), sources=sources, groups=[
        dict(label=label, unit=u, value=format(sum(v for _, v in points), "f"),
             rows=[n for n, _ in points])
        for (label, u), points in sorted(groups.items())])

