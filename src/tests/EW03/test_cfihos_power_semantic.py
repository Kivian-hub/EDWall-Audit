"""EW-03 Audit acceptance of Standard's training-only CFIHOS power semantic reference."""

from __future__ import annotations

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
STD = ROOT.parent / "Standard"
OUT = ROOT / ".local" / "checks" / "ew03-cfihos-power-semantic"
WIRE = ROOT / ".local" / "checks" / "au8-wire"
MAP = STD / "src" / "schemas" / "cfihos" / "2.0.0" / "property-mappings.json"
ADAPTER = STD / "src" / "src" / "adapters" / "cfihos_mapping.py"


def acceptance():
    return json.loads((OUT / "acceptance.json").read_bytes())


def test_semantic_acceptance_is_training_only_and_payloads_unchanged():
    raw = (OUT / "acceptance.json").read_bytes()
    assert sha256(raw).hexdigest() == "d68d85267cfa89dd2321070408f7032941173987518c7b74db893d06eb3d4209"
    value = acceptance()
    assert value["result"] == "accepted-training-semantic-reference"
    assert value["semanticStatus"] == "training-only"
    assert value["boundary"]["trainingOnly"] is True
    assert value["boundary"]["productAcceptance"] is False and value["boundary"]["publication"] is False
    assert value["payloadsUnchanged"] is True
    assert sha256((WIRE / "AU8-E12-01" / "files" / "data" / "payload.json").read_bytes()).hexdigest() == value["wirePayloadSha256"]["E12"]
    assert sha256((WIRE / "AU8-E16-01" / "files" / "data" / "payload.json").read_bytes()).hexdigest() == value["wirePayloadSha256"]["E16"]
    assert all(row["manifestSha256"] and row["payloadSha256"] for row in value["appliesTo"])


def test_power_mapping_points_to_cfihos_rated_power_consumption():
    raw = MAP.read_bytes()
    assert sha256(raw).hexdigest() == "872741377b3ae41f175a210f679da99ba46f022b43aadc5b52abf7355282fd4c"
    doc = json.loads(raw)
    assert doc["state"] == "training-mapping-not-published"
    m = doc["mappings"][0]
    assert m["localPropertyId"] == "power" and m["class"]["code"] == "CFIHOS-30000521"
    assert m["target"]["code"] == "CFIHOS-40000524"
    assert m["target"]["name"] == "rated power consumption"
    assert m["unitAlignment"]["local"] == "kW" and m["target"]["unitDimensionCode"] == "POWER"
    assert m["relation"] == "direct-class-property"
    assert doc["exactMatchesInClassPropertySheets"] == 0 and doc["exactMatchesInPropertySheet"] == 0


def test_standard_adapter_resolves_power_and_not_unknown_property():
    spec = importlib.util.spec_from_file_location("ew03_audit_cfihos_mapping_adapter", ADAPTER)
    adapter = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(adapter)
    hit = adapter.resolve_property("CFIHOS-30000521", "power")
    assert hit["target"]["code"] == "CFIHOS-40000524"
    assert adapter.resolve_property("CFIHOS-30000521", "not_power") is None
    assert adapter.resolve_property("not-a-class", "power") is None


def test_acceptance_applies_to_all_three_e12_e16_values_and_fixture_remains_unchanged():
    value = acceptance()
    applies = value["appliesTo"]
    assert len(applies) == 3
    assert [(r["package"], r["objectId"], r["value"], r["status"]) for r in applies] == [
        ("E12", "pos-p102", "160", "agreed"), ("E12", "pos-p103", "55", "checked"),
        ("E16", "pos-p102", "160", "agreed")]
    assert all(r["classId"] == "CFIHOS-30000521" and r["localPropertyId"] == "power"
               and r["unit"] == "kW" and r["semanticTarget"]["code"] == "CFIHOS-40000524" for r in applies)
    assert value["fixture"]["powerInFixtureResolved"] is False
    assert value["fixture"]["centrifugalPumpResolvedProperties"] == 10
    assert value["fixture"]["sha256"] == "b62ab4cca43a55a93345d6efff57c7ceac0d245a7fb281af67aae3aa4429bb8b"
