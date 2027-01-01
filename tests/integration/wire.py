"""Deterministic synthetic envelopes. Contracts always checks the actual bytes."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from tectum.audit._wire.package import inspect_package, verify_closure

BASE = Path(__file__).resolve().parents[1] / "fixtures"
FIXTURE = BASE / "audit-v2"
ADDRESS = BASE / "audit-v1" / "addressed"
PIN = json.loads((ADDRESS / "pin.json").read_bytes())
PROJECT = PIN["projectId"]
TYPES = {
    "E02": ("standard", "edwall-standard"),
    "E03": ("standard", "edwall-standard"),
    "E11": ("observations", "edwall-audit"),
    "E16": ("validated", "edwall-audit"),
    "training-conflict-return": ("conflict-review", "edwall-3d"),
}


def raw(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Wire:
    manifest: bytes
    files: dict

    def inspect(self, purpose, training=True):
        trust = ({"expected_scope": "commissioning", "expected_manifest_sha256": PIN["manifestSha256"]}
                 if purpose == "E04" else {})
        return inspect_package(self.manifest, self.files, project_id=PROJECT,
                               purpose=purpose, training=training, **trust)

    @property
    def pin(self):
        manifest = json.loads(self.manifest)
        return {key: manifest[key] for key in ("projectId", "packageId", "revision", "kind")} | {
            "manifestSha256": digest(self.manifest)}

    @property
    def payload(self):
        return json.loads(self.files["data/payload.json"])


def e04():
    path = ADDRESS / "E04"
    return Wire((path / "manifest.json").read_bytes(),
                {"data/" + p.name: p.read_bytes() for p in (path / "data").iterdir()})


def wire(purpose, revision, payload, parents=(), attachments=None):
    kind, producer = TYPES[purpose]
    files = {"data/payload.json": raw(payload), **(attachments or {})}
    manifest = {
        "projectId": PROJECT, "packageId": f"training-{purpose}-{revision}",
        "producer": producer, "kind": kind, "revision": revision, "purpose": purpose,
        "createdAt": "2026-12-26T17:00:00Z", "scope": "commissioning",
        "schemaVersion": "0.1.0", "payloadVersion": "0.1.0", "profileVersion": "0.1.0",
        "inputs": [p.pin for p in parents], "synthetic": True,
        "completeness": "complete", "limitations": [],
        "files": [{"path": path, "bytes": len(content), "sha256": digest(content)}
                  for path, content in sorted(files.items())],
    }
    return Wire(raw(manifest), files)


def closure(packet, *parents):
    library = {p.identity: p for p in parents}
    return verify_closure(packet, lambda pin: library.get(pin.identity), training=True)
