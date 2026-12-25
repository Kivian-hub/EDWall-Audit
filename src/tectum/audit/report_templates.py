"""Minimal AU-8 report templates over the CFIHOS test model and issue ledger.

The four templates are deterministic, drill-down reports by discipline, source,
quality/state and case dynamics. They are local report definitions, not UI.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
import csv
from io import StringIO
from typing import Any, Mapping


REPORT_TEMPLATES = {
    "discipline": {"version": "1.0.0", "title": "Issues by discipline",
                   "columns": ["discipline", "cases", "blocking", "everReopened", "maxEpisode", "caseIds"]},
    "source": {"version": "1.0.0", "title": "Issues by source scope and rule family",
               "columns": ["supplierId", "scopeId", "ruleFamily", "cases", "blocking",
                           "sourceRevisions", "caseIds"]},
    "quality": {"version": "1.0.0", "title": "Quality state distribution and drilldown",
                "columns": ["state", "cases", "blocking", "reviewRequired", "caseIds"]},
    "dynamics": {"version": "1.0.0", "title": "Issue dynamics by run",
                 "columns": ["run", "events", "new", "persisting", "corrected", "absent_pending_review",
                             "retired", "reopened", "review_required", "episodeIncrements"]},
}
STATE_ORDER = ("new", "persisting", "reopened", "absent_pending_review", "review_required",
               "corrected", "retired")
BLOCKING_STATES = frozenset({"new", "persisting", "reopened", "absent_pending_review", "review_required"})


class ReportTemplateError(ValueError):
    pass


def _cases(snapshot: Mapping[str, Any]):
    cases = snapshot.get("cases", {})
    if not isinstance(cases, Mapping):
        raise ReportTemplateError("LEDGER_CASES_INVALID")
    return list(cases.values())


def _chain_for(model: Mapping[str, Any], subject_kind: str):
    from .cfihos_model import class_chain
    try:
        return list(class_chain(model, subject_kind))
    except Exception:
        return []


def _discipline(case: Mapping[str, Any], model: Mapping[str, Any]) -> tuple[str, list[str]]:
    chain = _chain_for(model, case["key"].get("subjectKind", ""))
    mechanical = any("mechanical equipment" in item.lower() for item in chain)
    return ("Mechanical" if mechanical else "Unclassified"), chain


def _source_revisions(case: Mapping[str, Any]) -> list[str]:
    revisions = set()
    for observation in case.get("observations", []):
        for document in observation.get("refs", {}).get("documents", []):
            if isinstance(document, Mapping) and document.get("revision"):
                revisions.add(str(document["revision"]))
    return sorted(revisions)


def _discipline_report(cases, model):
    groups = defaultdict(lambda: {"cases": 0, "blocking": 0, "everReopened": 0,
                                  "maxEpisode": 0, "caseIds": [], "classChains": {}})
    for case in cases:
        discipline, chain = _discipline(case, model)
        row = groups[discipline]
        row["cases"] += 1
        row["blocking"] += int(case.get("state") in BLOCKING_STATES)
        row["everReopened"] += int(any(h.get("state") == "reopened" for h in case.get("history", [])))
        row["maxEpisode"] = max(row["maxEpisode"], case.get("episode", 0))
        row["caseIds"].append(case["caseId"])
        if chain:
            row["classChains"][case["key"].get("subjectKind", "")] = chain
    rows = [{"discipline": d, **v} for d, v in sorted(groups.items())]
    return rows, {"cases": len(cases), "blocking": sum(r["blocking"] for r in rows)}


def _source_report(cases):
    groups = defaultdict(lambda: {"cases": 0, "blocking": 0, "revisions": set(), "caseIds": []})
    for case in cases:
        key = case["key"]
        name = (str(key.get("supplierId")), str(key.get("scopeId")), str(key.get("ruleFamily")))
        row = groups[name]
        row["cases"] += 1
        row["blocking"] += int(case.get("state") in BLOCKING_STATES)
        row["revisions"].update(_source_revisions(case))
        row["caseIds"].append(case["caseId"])
    rows = []
    for (supplier, scope, rule), value in sorted(groups.items()):
        rows.append({"supplierId": supplier, "scopeId": scope, "ruleFamily": rule,
                     "cases": value["cases"], "blocking": value["blocking"],
                     "sourceRevisions": sorted(value["revisions"]), "caseIds": value["caseIds"]})
    return rows, {"cases": len(cases), "blocking": sum(r["blocking"] for r in rows)}


def _quality_report(cases):
    groups = defaultdict(lambda: {"cases": 0, "blocking": 0, "reviewRequired": 0, "caseIds": []})
    for case in cases:
        state = case.get("state", "unknown")
        row = groups[state]
        row["cases"] += 1
        row["blocking"] += int(state in BLOCKING_STATES)
        row["reviewRequired"] += int(bool(case.get("reviewRequired")))
        row["caseIds"].append(case["caseId"])
    rows = [{"state": state, **groups.get(state, {})} for state in STATE_ORDER
            if state in groups]
    rows += [{"state": state, **groups[state]} for state in sorted(groups) if state not in STATE_ORDER]
    return rows, {"cases": len(cases), "blocking": sum(r["blocking"] for r in rows),
                  "reviewRequired": sum(r["reviewRequired"] for r in rows)}


def _dynamics_report(snapshot, cases):
    run_order = list(snapshot.get("runs", []))
    for case in cases:
        for history in case.get("history", []):
            if history.get("run") not in run_order:
                run_order.append(history.get("run"))
    groups = {run: Counter() for run in run_order}
    increments = Counter()
    events = []
    for case in cases:
        previous_episode = None
        for history in case.get("history", []):
            run, state = history.get("run"), history.get("state")
            groups.setdefault(run, Counter())[state] += 1
            changed = previous_episode is not None and history.get("episode", 0) != previous_episode
            if changed:
                increments[run] += 1
            events.append({"run": run, "caseId": case["caseId"], "state": state,
                           "episode": history.get("episode", 0), "episodeIncremented": changed})
            previous_episode = history.get("episode", 0)
    rows = []
    for run in run_order:
        counts = groups.get(run, Counter())
        row = {"run": run, "events": sum(counts.values()),
               **{state: counts.get(state, 0) for state in STATE_ORDER},
               "episodeIncrements": increments.get(run, 0)}
        rows.append(row)
    return rows, {"runs": len(rows), "events": sum(r["events"] for r in rows)}, events


def build_report(template_id: str, ledger_snapshot: Mapping[str, Any], model: Mapping[str, Any]) -> dict[str, Any]:
    if template_id not in REPORT_TEMPLATES:
        raise ReportTemplateError("UNKNOWN_REPORT_TEMPLATE: " + str(template_id))
    template = REPORT_TEMPLATES[template_id]
    cases = _cases(ledger_snapshot)
    if template_id == "discipline":
        rows, totals = _discipline_report(cases, model)
        events = None
    elif template_id == "source":
        rows, totals = _source_report(cases)
        events = None
    elif template_id == "quality":
        rows, totals = _quality_report(cases)
        events = None
    else:
        rows, totals, events = _dynamics_report(ledger_snapshot, cases)
    report = {"schema": "au-8-local-report-1",
              "template": {"id": template_id, "version": template["version"], "title": template["title"]},
              "columns": list(template["columns"]), "rows": rows, "totals": totals,
              "source": {"ledgerSchema": ledger_snapshot.get("schema"),
                         "runs": list(ledger_snapshot.get("runs", [])),
                         "modelSchema": model.get("schema"), "notPublishedModel": model.get("notPublished")},
              "drilldown": True}
    if events is not None:
        report["events"] = events
    return report


def to_csv(report: Mapping[str, Any]) -> str:
    columns = report["columns"]
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in report["rows"]:
        flat = {key: (";".join(row[key]) if isinstance(row.get(key), list) else row.get(key, ""))
                for key in columns}
        writer.writerow(flat)
    return stream.getvalue()


__all__ = ["REPORT_TEMPLATES", "ReportTemplateError", "build_report", "to_csv"]
