"""AU-6 registry graph slice: hierarchy, instances, documents, relations, identity decisions.

This is a synthetic registry model used with the CFIHOS-derived test model.
It is not a database implementation and not a published Standard.
"""

from __future__ import annotations

from collections import defaultdict
import re
from typing import Any, Mapping


GRAPH_SCHEMA = "audit-registry-graph-1"
POSITION_STATES = {"present", "absent_pending_review", "split", "merged"}
INSTANCE_STATES = {"active", "retired"}
RELATION_STATES = {"confirmed", "candidate"}
DECISION_KINDS = {"rename", "replacement", "split", "merge"}


class RegistryGraphError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RegistryGraphError(message)


def hierarchy_chain(graph: Mapping[str, Any], node_id: str) -> list[str]:
    """Return the hierarchy node followed by its ancestors to the root."""
    nodes = {item["id"]: item for item in graph["hierarchy"]}
    if node_id not in nodes:
        raise RegistryGraphError("UNKNOWN_HIERARCHY_NODE: " + str(node_id))
    chain = [node_id]
    while nodes[chain[-1]].get("parentId") is not None:
        chain.append(nodes[chain[-1]]["parentId"])
    return chain


def validate_registry_graph(graph: Mapping[str, Any], model: Mapping[str, Any]) -> dict[str, int]:
    """Validate structural references, hierarchy acyclicity and lifecycle decisions."""
    _need(graph.get("schema") == GRAPH_SCHEMA, "GRAPH_SCHEMA")
    classes = {item["name"] for item in model["classes"]}
    nodes = {}
    for item in graph.get("hierarchy", []):
        _need(bool(item.get("id")) and bool(item.get("kind")) and bool(item.get("name")), "HIERARCHY_FIELD")
        _need(item["id"] not in nodes, "DUPLICATE_HIERARCHY_NODE")
        nodes[item["id"]] = item
    for item in nodes.values():
        if item.get("parentId") is not None:
            _need(item["parentId"] in nodes, "UNKNOWN_HIERARCHY_PARENT: " + str(item["parentId"]))
    for node_id in nodes:
        seen = set()
        current = node_id
        while current is not None:
            _need(current not in seen, "HIERARCHY_CYCLE")
            seen.add(current)
            current = nodes[current].get("parentId")

    positions = {}
    for item in graph.get("positions", []):
        for key in ("id", "name", "className", "hierarchyId", "state"):
            _need(isinstance(item.get(key), str) and item[key], "POSITION_FIELD: " + key)
        _need(item["id"] not in positions, "DUPLICATE_POSITION")
        _need(item["className"] in classes, "UNKNOWN_CLASS: " + str(item["className"]))
        _need(item["hierarchyId"] in nodes, "UNKNOWN_POSITION_HIERARCHY")
        _need(item["state"] in POSITION_STATES, "POSITION_STATE")
        positions[item["id"]] = item

    instances = {}
    for item in graph.get("instances", []):
        for key in ("id", "positionId", "serial", "status"):
            _need(isinstance(item.get(key), str) and item[key], "INSTANCE_FIELD: " + key)
        _need(item["id"] not in instances, "DUPLICATE_INSTANCE")
        _need(item["positionId"] in positions, "UNKNOWN_INSTANCE_POSITION")
        _need(item["status"] in INSTANCE_STATES, "INSTANCE_STATUS")
        if item.get("supersededBy") is not None:
            _need(item["status"] == "retired", "SUPERSEDED_INSTANCE_ACTIVE")
            _need(item["supersededBy"] in {x["id"] for x in graph.get("instances", [])},
                  "UNKNOWN_SUPERSEDED_INSTANCE")
            successor = next(x for x in graph.get("instances", []) if x["id"] == item["supersededBy"])
            _need(successor["positionId"] == item["positionId"], "SUPERSEDE_POSITION_MISMATCH")
        instances[item["id"]] = item
    for instance_id in instances:
        seen = set()
        current = instance_id
        while current is not None:
            _need(current not in seen, "INSTANCE_SUPERSEDE_CYCLE")
            seen.add(current)
            current = instances[current].get("supersededBy")
    active = defaultdict(list)
    for item in instances.values():
        if item["status"] == "active":
            active[item["positionId"]].append(item["id"])
    for position_id, ids in active.items():
        _need(len(ids) == 1, "MULTIPLE_ACTIVE_INSTANCES: " + position_id)
    for position_id, item in positions.items():
        if item["state"] == "present":
            _need(len(active[position_id]) == 1, "ACTIVE_INSTANCE_REQUIRED: " + position_id)

    documents = {}
    for item in graph.get("documents", []):
        for key in ("id", "number", "documentType", "revision", "status", "sha256"):
            _need(isinstance(item.get(key), str) and item[key], "DOCUMENT_FIELD: " + key)
        _need(item["id"] not in documents, "DUPLICATE_DOCUMENT")
        _need(bool(re.fullmatch(r"[0-9a-fA-F]{64}", item["sha256"])), "DOCUMENT_SHA")
        links = item.get("linkedObjectIds", [])
        _need(isinstance(links, list), "DOCUMENT_LINKS")
        _need(all(ref in positions or ref in instances for ref in links), "UNKNOWN_DOCUMENT_LINK")
        documents[item["id"]] = item

    objects = set(positions) | set(instances) | set(documents)
    relations = {}
    for item in graph.get("relations", []):
        _need(bool(item.get("id")) and bool(item.get("predicate")), "RELATION_FIELD")
        _need(item["id"] not in relations, "DUPLICATE_RELATION")
        _need(item.get("fromId") in objects and item.get("toId") in objects, "UNKNOWN_RELATION_ENDPOINT")
        _need(item.get("status") in RELATION_STATES, "RELATION_STATUS")
        relations[item["id"]] = item

    decisions = {}
    for item in graph.get("identityDecisions", []):
        _need(bool(item.get("id")) and item.get("kind") in DECISION_KINDS, "DECISION_FIELD")
        _need(item["id"] not in decisions, "DUPLICATE_DECISION")
        _need(isinstance(item.get("actor"), str) and item["actor"].strip(), "DECISION_ACTOR")
        _need(isinstance(item.get("basis"), str) and item["basis"].strip(), "DECISION_BASIS")
        kind = item["kind"]
        if kind == "rename":
            _need(item.get("targetId") in positions and item.get("before") != item.get("after"),
                  "RENAME_TARGET")
        elif kind == "replacement":
            _need(item.get("targetId") in positions, "REPLACEMENT_TARGET")
            _need(item.get("oldInstanceId") in instances and item.get("newInstanceId") in instances,
                  "REPLACEMENT_INSTANCE")
            old, new = instances[item["oldInstanceId"]], instances[item["newInstanceId"]]
            _need(old["positionId"] == new["positionId"] == item["targetId"], "REPLACEMENT_POSITION")
            # A successor can itself have been replaced. The original decision
            # still identifies the next instance, never the current one by default.
            _need(old["status"] == "retired" and
                  (new["status"] == "active" or new.get("supersededBy") is not None), "REPLACEMENT_STATUS")
            _need(old.get("supersededBy") == new["id"], "REPLACEMENT_SUCCESSOR")
        elif kind == "split":
            _need(item.get("fromId") in positions and len(item.get("toIds", [])) >= 2, "SPLIT_TARGET")
            _need(set(item["toIds"]) <= set(positions) and item["fromId"] not in item["toIds"], "SPLIT_TARGET")
            _need(positions[item["fromId"]]["state"] == "split", "SPLIT_STATE")
        elif kind == "merge":
            _need(len(item.get("fromIds", [])) >= 2 and item.get("toId") in positions, "MERGE_TARGET")
            _need(set(item["fromIds"]) <= set(positions) and item["toId"] not in item["fromIds"], "MERGE_TARGET")
            _need(all(positions[ref]["state"] == "merged" for ref in item["fromIds"]), "MERGE_STATE")
        decisions[item["id"]] = item

    return {"hierarchy": len(nodes), "positions": len(positions), "instances": len(instances),
            "documents": len(documents), "relations": len(relations), "identityDecisions": len(decisions)}


def active_instance_ids(graph: Mapping[str, Any]) -> dict[str, str]:
    """Return the single active instance id for each present position."""
    active = {}
    for item in graph.get("instances", []):
        if item.get("status") == "active":
            active[item["positionId"]] = item["id"]
    return active


__all__ = ["GRAPH_SCHEMA", "RegistryGraphError", "hierarchy_chain", "validate_registry_graph",
           "active_instance_ids"]
