"""Validate original package bytes, including pins outside the ordinary parent list."""

from dataclasses import dataclass
import json

from .e02_intake import ingest_e02_standard
from .e16_review import PAYLOAD, decode
from .inbound_register import validate_e14_snapshot
from .return_intake import validate_return_data_payload
from .server import digest, encode

ROUTES = {"inbound": ("E02", "E10", "E14", "E15", "E18"), "outbound": ("E11", "E12", "E13")}


class ExchangeError(ValueError):
    def __init__(self, code="INVALID_PACKAGE", status=400):
        self.code, self.status = code, status
        super().__init__(code)


def require(value, code="INVALID_PACKAGE"):
    if not value:
        raise ExchangeError(code)


@dataclass(frozen=True)
class Inspected:
    packet: object
    manifest: dict
    payload: dict
    envelope: dict


def inspect(envelope, project, scope, training, purpose=None):
    # The optional exchange runtime must not become a dependency of ordinary jobs.
    from edwall_contracts.package import inspect_package
    raw, files = decode(envelope)
    manifest = json.loads(raw)
    packet = inspect_package(raw, files, project_id=project, expected_scope=scope,
                             purpose=purpose or manifest["purpose"], training=training)
    require(not packet.partial, "INCOMPLETE_PACKAGE")
    return Inspected(packet, manifest, json.loads(files[PAYLOAD]), envelope)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def summarize(kind, item, snapshot):
    data = item.payload
    if kind == "E02":
        rules = ingest_e02_standard(data, manifest=item.manifest)
        return {"rows": rules["ruleCount"], "unsupported": rules["unsupportedRuleCount"],
                "publicationSha256": rules["publicationSha256"]}
    if kind == "E10":
        objects, model = data["objects"], data["snapshot"]
        require(model.get("modelRevision", data["modelRevision"]) == data["modelRevision"])
        require(type(model.get("elementCount", 0)) is int and model.get("elementCount", len(objects)) == len(objects))
        # Earlier fact files have record IDs but no explicit element IDs. Keep
        # those facts, without ever using a record ID as a link to geometry.
        require(all(isinstance(row, dict) for row in objects))
        keys = [row.get("elementId", row.get("id")) for row in objects]
        require(all(text(key) for key in keys) and len(set(keys)) == len(objects))
        return {"rows": len(objects), "modelRevision": data["modelRevision"],
                "withoutElement": sum("elementId" not in row for row in objects)}
    if kind == "E14":
        pin = data["snapshot"].get("snapshotSha256")
        require(text(pin), "SNAPSHOT_REQUIRED")
        source = snapshot(pin)
        require(source and source.packet.purpose == "E10" and source.packet.manifest_sha256 == pin,
                "SNAPSHOT_REQUIRED")
        validate_e14_snapshot(source.payload, data, e10_manifest_sha256=pin)
        links = data["links"]
        require(all(all(text(link.get(key)) for key in ("objectId", "actorId", "reason", "status"))
                    for link in links))
        keys = [(link["objectId"], link["elementId"]) for link in links]
        require(len(keys) == len(set(keys)))
        return {"rows": len(links), "snapshotSha256": pin, "modelRevision": source.payload["modelRevision"],
                "candidates": sum(link["status"] == "candidate" for link in links),
                "ambiguous": len(keys) - len({object_id for object_id, _ in keys})}
    if kind == "E15":
        return {"rows": 1, "subjectId": data["subjectId"], "sourceStatus": data["status"]}
    if kind == "E18":
        validate_return_data_payload(data)
        return {"rows": 1, **{key: data[key] for key in ("releaseId", "releaseRevision", "baselineId",
                "baselineRevision", "subject", "responsibleId", "dueAt")}, "sourceStatus": data["status"]}
    fields = {"E11": ("observations",), "E12": ("values", "links"), "E13": ("findings",)}[kind]
    rows = [row for field in fields for row in data[field]]
    require(all(isinstance(row, dict) for row in rows))
    return {"rows": len(rows)}


def check_package(body, direction, project, scope, training, registered):
    from edwall_contracts.package import verify_closure
    require(isinstance(body, dict) and body.keys() <= {"kind", "manifest", "files", "parents"})
    kind = body["kind"]
    require(kind in ROUTES[direction])
    root = inspect({k: body[k] for k in ("manifest", "files")}, project, scope, training,
                   "training-return-data" if kind == "E18" else kind)
    # A staged outgoing file is never a way to create a production approval.
    if direction == "outbound":
        require(root.packet.synthetic and training, "SAMPLE_REQUIRED")
    parents = body.get("parents", [])
    require(isinstance(parents, list) and len(parents) <= 128)
    supplied = {}
    for envelope in parents:
        item = inspect(envelope, project, scope, training)
        key = item.packet.identity
        require(key not in supplied and key != root.packet.identity)
        supplied[key] = item
    known = {}

    def resolve(pin):
        item = registered(pin.manifest_sha256)
        if item:
            require(pin.identity not in supplied or supplied[pin.identity].packet.reference == pin)
        else:
            # A child cannot silently register its own observations in the sender's journal.
            require(not (kind in ("E12", "E13") and pin.kind == "observations"), "REVISION_UNAVAILABLE")
            item = supplied.get(pin.identity)
        if item:
            known[pin.identity] = item
            return item.packet
        return None

    chain = verify_closure(root.packet, resolve, training=training)
    require(supplied.keys() <= known.keys())
    if kind in ("E12", "E13"):
        require({"standard", "observations"} <= {pin.kind for pin in root.packet.inputs}, "REVISION_UNAVAILABLE")
        for pin in root.packet.inputs:
            if pin.kind == "standard":
                require(known[pin.identity].packet.purpose == "E03")
    summary = summarize(kind, root, registered)
    pins = {entry.manifest_sha256 for entry in chain[:-1]}
    if kind == "E14":
        pins.add(summary["snapshotSha256"])
    summary.update(payloadCanonicalSha256=digest(encode(root.payload).encode()),
                   dependencies=len(pins), limitations=len(root.manifest["limitations"]))
    return root, summary, known
