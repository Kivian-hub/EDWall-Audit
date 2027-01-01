"""Build reconciliation and compare an exported detail view by record identity."""

from collections import Counter
import argparse
import csv
from datetime import date
from decimal import Decimal, localcontext
from io import StringIO
import json
import re
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from ._wire.validation import SCHEMAS, validate

from .contributions import audit_contributions
from .measures import DirectRate, audit_ratio, convert_total
from .profile import ProfileError, validate_profile
from .tabular import check_model_project, load_table


FIELDS = ("record", "sourceKey", "step", "path", "assignment", "recipient", "unit",
          "amount", "distribution", "addresses", "details")


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=_decimal)


def _decimal(value):
    if not isinstance(value, Decimal):
        raise TypeError(f"Unexpected report value {type(value).__name__}")
    return format(value, "f")


def build_report(profile, source, right, *, scope, as_of, shares=()):
    """Return the saved profile, draft reconciliation projection and detail records."""
    result = audit_contributions(profile, source, right, shares=shares)
    last = {row.index: row for row in right[-1].rows}
    recipient_columns = profile["steps"][-1]["recipientKey"]
    details = []
    contributions = []
    for row in result["contributions"]:
        key = row["key"]
        locators = [row["measureAddress"], row["unitAddress"]]
        fields = {"sourceKey": _json(key), "unit": row["unit"], "distribution": row["distribution"]}
        details.append({
            **fields, "record": "source", "amount": _decimal(row["source"]),
            "addresses": _json([row["address"], *locators]),
            "details": _json({"joined": row["joined"], "roundingRemainder": row["roundingRemainder"]}),
        })
        for event in row["pathJournal"]:
            details.append({
                **fields, "record": "transition", "step": str(event["step"]),
                "path": _json([item["key"] if item else None for item in event["incoming"]]),
                "amount": _decimal(event["joined"]), "addresses": _json(event["rightAddresses"]),
                "details": _json(event),
            })
        for path in row["paths"]:
            path_addresses = [hop["address"] for hop in path["trail"]] + path["recipientAddresses"]
            locators.extend(path_addresses)
            target = last[path["trail"][-1]["row"]]
            details.append({
                **fields, "record": "recipient", "step": str(len(profile["steps"])),
                "path": path["pathId"], "assignment": path["id"],
                "recipient": _json([target.cells[column].value for column in recipient_columns]),
                "amount": _decimal(path.get("roundedAmount", row["source"])),
                "addresses": _json(path_addresses),
                "details": _json({name: path[name] for name in ("complete", "share", "exactAmount")
                                  if name in path}),
            })
        contributions.append({
            "id": key[0] if len(key) == 1 and isinstance(key[0], str) else _json(key),
            "source": _decimal(row["source"]), "unit": row["unit"], "matches": row["matches"],
            "joined": _decimal(row["joined"]), "distribution": row["distribution"],
            "locators": list(dict.fromkeys(locators)),
        })
    for field in ("excludedKeys", "rightOrphans"):
        for item in result["preview"][field]:
            details.append({"record": field, "addresses": _json([item["address"]]), "details": _json(item)})
    # The wire aggregate groups unique and explicitly allocated measures under assigned.
    totals = []
    for row in result["totals"]:
        with localcontext() as context:
            context.prec = max(len(row[name].as_tuple().digits) for name in ("unique", "allocated")) + 13
            assigned = row["unique"] + row["allocated"]
        totals.append({"id": row["unit"], "assigned": _decimal(assigned),
                       **{name: _decimal(row[name]) for name in ("source", "joined", "ambiguous", "unassigned")}})
    reconciliation = {
        "kind": "reconciliation",
        "meta": {"asOf": as_of, "engine": "1.0.0", "profile": profile["profileId"],
                 "scope": scope, "mode": "full", "snapshot": None},
        "contributions": contributions, "totals": totals, "decisions": [], "attributes": [],
    }
    validate(reconciliation, SCHEMAS["reconciliation"])
    return {"profile": profile, "reconciliation": reconciliation, "details": details,
            "calculation": {name: result[name] for name in (
                "approvalBlocked", "blocked", "completeTotals", "combinedStatus", "blockReasons", "issues",
            )}}


_CSV_PREFIX = re.compile(r"^(?:'|[\s\ufeff]*[=+@-]|[ \ufeff]*[\t\r\n])")


def _detail_rows(report):
    """Encode only the spreadsheet view, including literal quotes to avoid collisions."""
    for row in report["details"]:
        yield {name: "'" + value if isinstance(value, str) and _CSV_PREFIX.match(value) else value
               for name, value in row.items()}


def detail_csv(report):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, FIELDS, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(_detail_rows(report))
    return output.getvalue()


def compare_detail(report, csv_text, *, sample_limit=10):
    """Count missing and additional records, including duplicate and changed paths."""
    if sample_limit < 0:
        raise ValueError("sample_limit must be non-negative")
    expected = Counter(tuple(row.get(name, "") for name in FIELDS) for row in _detail_rows(report))
    reader = csv.reader(StringIO(csv_text, newline=""), strict=True)
    actual = Counter()
    try:
        if next(reader, None) != list(FIELDS):
            raise ValueError("Unexpected detail columns")
        for row in reader:
            if len(row) != len(FIELDS):
                raise ValueError(f"Invalid detail width at CSV line {reader.line_num}")
            actual[tuple(row)] += 1
    except (csv.Error, ValueError) as exc:
        return {"status": "VIEW_MISMATCH", "approvalBlocked": True, "differenceCount": None,
                "samples": [], "error": str(exc)}
    missing, additional = expected - actual, actual - expected
    count = missing.total() + additional.total()
    samples = []
    for direction, entries in (("missing", missing), ("additional", additional)):
        samples.extend({"direction": direction, "count": multiplicity,
                        "record": dict(zip(FIELDS, record, strict=True))}
                       for record, multiplicity in sorted(entries.items())[:sample_limit])
    return {"status": "VIEW_MISMATCH" if count else "MATCH",
            "approvalBlocked": bool(count) or report["calculation"]["approvalBlocked"],
            "differenceCount": count, "samples": samples}


def calculate_report(profile, source, right, *, scope, as_of, shares=(), options=None):
    """Keep ratio and conversion results beside the additive audit projection."""
    options = options or {}
    additive = {**profile, "measureKind": "sum"} if profile["measureKind"] == "ratio" else profile
    report = build_report(additive, source, right, scope=scope, as_of=as_of, shares=shares)
    report["profile"] = profile
    measures = {}
    if profile["measureKind"] == "ratio":
        ratio = audit_ratio(profile, source, right, denominator=options.get("denominator"), shares=shares)
        measures["ratio"] = {name: ratio[name] for name in ("status", "approvalBlocked", "blockReasons", "ratios")}
        measures["ratio"]["inputs"] = [{
            "key": top["key"], "unit": top["unit"],
            "numerator": top["source"], "numeratorAddress": top["measureAddress"],
            "denominator": bottom["source"], "denominatorAddress": bottom["measureAddress"],
            "confirmed": top["distribution"] in {"unique", "allocated"}
                         and bottom["distribution"] in {"unique", "allocated"},
        } for top, bottom in zip(ratio["numerator"]["contributions"], ratio["denominator"]["contributions"])]
        report["calculation"]["approvalBlocked"] |= ratio["approvalBlocked"]
    if options.get("conversion") is not None:
        conversion = options["conversion"]
        source_totals = {item["id"]: Decimal(item["source"]) for item in report["reconciliation"]["totals"]}
        result = convert_total(source_totals, target=conversion["target"],
                               effective_on=date.fromisoformat(conversion["effectiveOn"]), version=conversion["version"],
                               rates=[DirectRate(rate["source"], rate["target"], rate["factor"], rate["version"],
                                                 date.fromisoformat(rate["from"]), date.fromisoformat(rate["until"]))
                                      for rate in conversion["rates"]])
        result["effectiveOn"] = result["effectiveOn"].isoformat()
        result["rates"] = [{"source": rate.source_unit, "target": rate.target_unit, "factor": rate.factor,
                            "version": rate.version, "from": rate.valid_from.isoformat(), "until": rate.valid_until.isoformat()}
                           for rate in result["rates"]]
        measures["conversion"] = result
        if result["status"] == "UNIT_CONFLICT" or result["value"] is None:
            report["calculation"]["approvalBlocked"] = True
    if measures:
        report["measures"] = measures
    return report


def main():
    parser = argparse.ArgumentParser(description="Produce a local Audit reconciliation and detail CSV.")
    parser.add_argument("profile", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--right", type=Path, action="append", required=True)
    parser.add_argument("--source-sheet")
    parser.add_argument("--right-sheet", action="append")
    parser.add_argument("--scope")
    parser.add_argument("--project", help="Exact model project name for EDWall 3D input files")
    parser.add_argument("--as-of")
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--shares", type=Path, help="JSON array of path ID and decimal share pairs")
    args = parser.parse_args()
    try:
        saved = json.loads(args.profile.read_text(encoding="utf-8-sig"))
        portable = isinstance(saved, dict) and saved.get("format") == "audit-portable-profile-1"
        profile = saved["profile"] if portable else saved
        validate_profile(profile)
        if portable:
            selection = saved["inputSelection"]
            source_sheet = selection["sourceSheet"]
            sheets = selection["rightSheets"]
            if ((args.source_sheet is not None and args.source_sheet != source_sheet)
                    or (args.right_sheet is not None and args.right_sheet != sheets)):
                raise ValueError("WORKSHEET_MISMATCH")
        else:
            source_sheet = args.source_sheet
            sheets = args.right_sheet or [None] * len(args.right)
        scope = args.scope if args.scope is not None else saved.get("scope") if portable else None
        as_of = args.as_of if args.as_of is not None else saved.get("asOf") if portable else None
        if not scope or not as_of:
            raise ValueError("Scope and as-of time are required")
        source = load_table(args.source, version=profile["sourceRef"]["version"], sheet=source_sheet)
        right = [load_table(path, version=step["rightRef"]["version"], sheet=sheet or None)
                 for path, step, sheet in zip(args.right, profile["steps"], sheets, strict=True)]
        for table in (source, *right):
            check_model_project(table, args.project if args.project is not None else scope)
        options = saved.get("calculationOptions", {}) if portable else {}
        shares = json.loads(args.shares.read_text(encoding="utf-8-sig")) if args.shares else options.get("shares", ())
        report = calculate_report(profile, source, right, scope=scope, as_of=as_of, shares=shares, options=options)
        report["inputSelection"] = {"sourceSheet": source_sheet, "rightSheets": sheets}
        if args.compare:
            report["comparison"] = compare_detail(report, args.compare.read_bytes().decode("utf-8-sig"))
        output = args.output.absolute()
        if output.exists():
            raise FileExistsError(output)
        with TemporaryDirectory(dir=output.parent, prefix=".audit-report-") as directory:
            staged = Path(directory) / "report"
            staged.mkdir()
            (staged / "report.json").write_text(_json(report) + "\n", encoding="utf-8")
            (staged / "reconciliation.json").write_text(_json(report["reconciliation"]) + "\n", encoding="utf-8")
            (staged / "detail.csv").write_bytes(detail_csv(report).encode("utf-8"))
            staged.rename(output)
        status = report.get("comparison", {}).get("status")
        if status:
            print(status)
        return 2 if status == "VIEW_MISMATCH" or report["calculation"]["blocked"] else 0
    except (OSError, ProfileError, KeyError, TypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
