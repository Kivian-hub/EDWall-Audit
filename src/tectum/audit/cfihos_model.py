"""Read-only loader/validator for the AU-6 CFIHOS 2.0.0 test model.

The fixture is a representative slice derived from CFIHOS; it is not an
EDWall-published Standard.  It supplies class hierarchy, class properties and
class relationship examples for registry tests.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

SCHEMA = "audit-cfihos-2.0.0-test-model-1"
DEFAULT_FIXTURE = Path(__file__).resolve().parents[3] / "verification" / "fixtures" / "au6-cfihos-model" / "cfihos-2.0.0-test-model.json"


class StandardModelError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise StandardModelError(message)


def validate_model(model: Mapping[str, Any]) -> None:
    _require(model.get("schema") == SCHEMA, "SCHEMA")
    _require(model.get("notPublished") is True, "NOT_PUBLISHED_FLAG")
    classes = model.get("classes", [])
    props = model.get("properties", [])
    _require(classes and props, "EMPTY")
    by_name = {}
    for item in classes:
        for field in ("code", "name", "status"):
            _require(isinstance(item.get(field), str) and item[field], "CLASS_FIELD: " + str(item))
        _require(item["name"] not in by_name, "DUPLICATE_CLASS: " + item["name"])
        by_name[item["name"]] = item
    _require(len({item["code"] for item in classes}) == len(classes), "DUPLICATE_CLASS_CODE")
    for item in classes:
        if item.get("parent") is not None:
            _require(item["parent"] in by_name, "UNKNOWN_PARENT: " + str(item.get("parent")))
            seen = set()
            name = item["name"]
            while name is not None:
                _require(name not in seen, "CLASS_CYCLE")
                seen.add(name)
                name = by_name[name].get("parent")
    for item in props:
        _require(all(isinstance(item.get(k), str) and item[k].strip() for k in ("code", "name"))
                 and item.get("datatype"), "PROPERTY_FIELD")
    prop_names = {item["name"] for item in props}
    _require(len(prop_names) == len(props), "DUPLICATE_PROPERTY")
    _require(len({item["code"] for item in props}) == len(props), "DUPLICATE_PROPERTY_CODE")
    for item in model.get("classProperties", []):
        _require(item["className"] in by_name and item["property"] in prop_names, "CLASS_PROPERTY_REFERENCE")
    for item in model.get("classRelations", []):
        _require(item["fromClassName"] in by_name and item["toClassName"] in by_name, "CLASS_RELATION_REFERENCE")
    paths = model.get("hierarchyPaths", {})
    _require(set(paths) == set(by_name), "HIERARCHY_PATHS")
    for name, path in paths.items():
        expected = [name]
        while expected[-1] is not None:
            expected.append(by_name[expected[-1]].get("parent"))
        _require(path == expected[:-1], "HIERARCHY_PATH: " + name)


def load_model(path: str | Path | None = None) -> dict[str, Any]:
    actual = Path(path) if path is not None else DEFAULT_FIXTURE
    model = json.loads(actual.read_text(encoding="utf-8"))
    validate_model(model)
    return model


def class_chain(model: Mapping[str, Any], class_name: str) -> list[str]:
    """Return the class and its ancestors from most specific to root."""
    by_name = {item["name"]: item for item in model["classes"]}
    if class_name not in by_name:
        raise StandardModelError("UNKNOWN_CLASS: " + class_name)
    chain = [class_name]
    while by_name[chain[-1]].get("parent") is not None:
        chain.append(by_name[chain[-1]]["parent"])
    return chain


def class_properties(model: Mapping[str, Any], class_name: str, *, inherit: bool = True) -> list[str]:
    """Return property names assigned to the class (optionally including ancestors)."""
    chain = class_chain(model, class_name) if inherit else [class_name]
    names = [item["property"] for item in model["classProperties"] if item["className"] in chain]
    return sorted(set(names))


def has_class_relation(model: Mapping[str, Any], from_class: str, to_class: str) -> bool:
    """True only for an explicitly listed STANDARD tag→equipment class relation."""
    return any(item["fromClassName"] == from_class and item["toClassName"] == to_class
               and item.get("status") == "STANDARD" for item in model["classRelations"])


__all__ = ["SCHEMA", "DEFAULT_FIXTURE", "StandardModelError", "validate_model", "load_model",
           "class_chain", "class_properties", "has_class_relation"]
