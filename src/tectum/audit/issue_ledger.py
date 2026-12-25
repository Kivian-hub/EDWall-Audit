"""AU-7 H02 issue ledger: issue lifecycle, independent status board and role-scoped actions."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from typing import Any, Iterable, Mapping


CASE_STATES = {"new", "persisting", "corrected", "absent_pending_review", "retired",
               "reopened", "review_required"}
OPEN_STATES = {"new", "persisting", "reopened", "absent_pending_review", "review_required"}
OUTCOMES = {"fail", "pass", "absent", "unknown"}
KEY_FIELDS = ("supplierId", "scopeId", "ruleFamily", "subjectKind", "subjectId", "propertyId",
              "occurrenceId")
ROLE_ACTIONS = {"supplier": {"respond"}, "reviewer": {"retire"},
                "handover": {"note"}, "reader": set()}


class IssueLedgerError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise IssueLedgerError(message)


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def issue_key(observation: Mapping[str, Any]) -> dict[str, Any]:
    """Exact H02 case-key tuple; revision and row number are deliberately absent."""
    key = {}
    for name in KEY_FIELDS:
        value = observation.get(name)
        _require(isinstance(value, str) and bool(value) if name != "occurrenceId"
                 else isinstance(value, int) and not isinstance(value, bool),
                 "INVALID_CASE_KEY: " + name)
        key[name] = value
    return key


def issue_id(key: Mapping[str, Any]) -> str:
    return "case-" + sha256(_canonical(key).encode("utf-8")).hexdigest()[:16]


def _observation(observation: Mapping[str, Any], run: str) -> dict[str, Any]:
    outcome = observation.get("outcome")
    _require(outcome in OUTCOMES, "INVALID_OUTCOME")
    reasons = observation.get("reasons", [])
    _require(isinstance(reasons, list), "REASONS")
    refs = observation.get("refs", {})
    _require(isinstance(refs, dict), "REFS")
    return {**observation, "run": run, "outcome": outcome, "reasons": deepcopy(reasons),
            "refs": deepcopy(refs)}


def _base_case(key: Mapping[str, Any], observation: Mapping[str, Any], state: str,
               episode: int) -> dict[str, Any]:
    return {"caseId": issue_id(key), "key": dict(key), "state": state, "episode": episode,
            "createdBy": observation.get("raisedBy"),
            "reviewRequired": state == "review_required", "observations": [observation],
            "history": [{"run": observation["run"], "state": state, "episode": episode}],
            "supplierResponses": [], "handoverNotes": [], "retirement": None}


class IssueLedger:
    """In-memory H02 ledger. Callers persist snapshot() as evidence."""

    def __init__(self) -> None:
        self.cases: dict[str, dict[str, Any]] = {}
        self._runs: dict[str, str] = {}

    def observe(self, run: str, observations: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Apply one full observation round; repeating the same run is idempotent."""
        _require(isinstance(run, str) and bool(run.strip()), "RUN_REQUIRED")
        observations = list(observations)
        signature = _canonical(sorted((dict(x) for x in observations),
                                      key=lambda x: issue_id(issue_key(x))))
        if run in self._runs:
            _require(self._runs[run] == signature, "RUN_ALREADY_OBSERVED_DIFFERENT")
            return []
        by_case: dict[str, Mapping[str, Any]] = {}
        for item in observations:
            key = issue_key(item)
            _require(item.get("outcome") in OUTCOMES, "INVALID_OUTCOME")
            _require(issue_id(key) not in by_case, "DUPLICATE_CASE_OBSERVATION: " + issue_id(key))
            by_case[issue_id(key)] = item
        changed = []
        for cid, item in by_case.items():
            observation = _observation(item, run)
            outcome = observation["outcome"]
            case = self.cases.get(cid)
            if case is None:
                if outcome == "pass":
                    continue
                state = {"fail": "new", "absent": "absent_pending_review",
                         "unknown": "review_required"}[outcome]
                self.cases[cid] = _base_case(issue_key(observation), observation, state, 1)
                changed.append(self.cases[cid])
                continue
            old_state = case["state"]
            episode = case["episode"]
            review = case.get("reviewRequired", False)
            if outcome == "unknown":
                review = True
                state = old_state  # preserve the previous state and only raise the flag
            elif outcome == "fail":
                if old_state in ("corrected", "retired"):
                    state = "reopened"
                    episode += 1
                elif old_state == "review_required":
                    state = "new"
                else:
                    state = "persisting"
                review = False
            elif outcome == "pass":
                state = "corrected" if old_state in OPEN_STATES else old_state
                review = False
            else:  # absent
                state = "retired" if old_state == "retired" else "absent_pending_review"
                review = False
            case.update(state=state, episode=episode, reviewRequired=review)
            case["observations"].append(observation)
            case["history"].append({"run": run, "state": state, "episode": episode})
            changed.append(case)
        self._runs[run] = signature
        return changed

    def _case(self, case_id: str) -> dict[str, Any]:
        _require(case_id in self.cases, "UNKNOWN_CASE: " + str(case_id))
        return self.cases[case_id]

    def supplier_response(self, case_id: str, *, actor: str, role: str, text: str,
                          evidence: Any = None) -> dict[str, Any]:
        """Supplier response is evidence only; it does not close or change the issue state."""
        case = self._case(case_id)
        _require(isinstance(actor, str) and actor.strip(), "ACTOR_REQUIRED")
        _require(role in ROLE_ACTIONS and "respond" in ROLE_ACTIONS[role], "ROLE_FORBIDDEN: respond")
        _require(isinstance(text, str) and text.strip(), "RESPONSE_REQUIRED")
        record = {"actor": actor, "role": role, "text": text, "evidence": deepcopy(evidence),
                  "stateAtResponse": case["state"]}
        case["supplierResponses"].append(record)
        return record

    def handover_note(self, case_id: str, *, actor: str, role: str, text: str,
                      evidence: Any = None) -> dict[str, Any]:
        """Handover note is a separate source note and never a field/link status change."""
        case = self._case(case_id)
        _require(isinstance(actor, str) and actor.strip(), "ACTOR_REQUIRED")
        _require(role in ROLE_ACTIONS and "note" in ROLE_ACTIONS[role], "ROLE_FORBIDDEN: note")
        _require(isinstance(text, str) and text.strip(), "NOTE_REQUIRED")
        record = {"actor": actor, "role": role, "text": text, "evidence": deepcopy(evidence),
                  "stateAtNote": case["state"]}
        case["handoverNotes"].append(record)
        return record

    def retire(self, case_id: str, *, actor: str, role: str, basis: str) -> dict[str, Any]:
        """Only a reviewer may retire an absent_pending_review case with an explicit basis."""
        case = self._case(case_id)
        _require(isinstance(actor, str) and actor.strip(), "ACTOR_REQUIRED")
        _require(role in ROLE_ACTIONS and "retire" in ROLE_ACTIONS[role], "ROLE_FORBIDDEN: retire")
        _require(isinstance(basis, str) and basis.strip(), "BASIS_REQUIRED")
        _require(case["state"] == "absent_pending_review", "RETIRE_REQUIRES_ABSENT")
        _require(actor.strip().casefold() != str(case.get("createdBy", "")).strip().casefold(),
                 "SEPARATION_OF_DUTIES")
        case["state"] = "retired"
        case["retirement"] = {"actor": actor, "basis": basis}
        case["history"].append({"run": "decision", "state": "retired", "episode": case["episode"]})
        return case

    def snapshot(self) -> dict[str, Any]:
        return {"schema": "au-7-issue-ledger-1", "cases": deepcopy(self.cases),
                "runs": sorted(self._runs)}


class StatusBoard:
    """Independent statuses for fields and links. One target never changes the other."""

    def __init__(self) -> None:
        self.fields: dict[str, dict[str, Any]] = {}
        self.links: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _record(stage: str, verification: str, decision: str, publications: Iterable[str]) -> dict[str, Any]:
        return {"stage": stage, "verification": verification, "decision": decision,
                "publications": list(publications)}

    def set_field(self, target: str, *, stage: str, verification: str, decision: str,
                  publications: Iterable[str] = ()) -> dict[str, Any]:
        record = self._record(stage, verification, decision, publications)
        self.fields[target] = record
        return record

    def set_link(self, target: str, *, stage: str, verification: str, decision: str,
                 publications: Iterable[str] = ()) -> dict[str, Any]:
        record = self._record(stage, verification, decision, publications)
        self.links[target] = record
        return record

    def snapshot(self) -> dict[str, Any]:
        return {"schema": "au-7-status-board-1", "fields": deepcopy(self.fields),
                "links": deepcopy(self.links)}


__all__ = ["CASE_STATES", "OPEN_STATES", "ROLE_ACTIONS", "IssueLedgerError", "issue_key",
           "issue_id", "IssueLedger", "StatusBoard"]
