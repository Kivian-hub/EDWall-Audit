"""Issue an Audit E26 from separately selected, pinned packages."""
from hashlib import sha256
import json
from .assignments import dumps, require


def _load(pair, project, purpose):
    from edwall_contracts.package import inspect_package
    raw, files = pair
    packet = inspect_package(raw, files, project_id=project, purpose=purpose, training=True)
    require(packet.synthetic and not packet.partial)
    return packet, json.loads(raw), json.loads(files["data/payload.json"])


def _reference(packet):
    return dict(projectId=packet.project_id, packageId=packet.package_id, revision=packet.revision,
                kind=packet.kind, manifestSha256=packet.manifest_sha256)


def _details(packages, scope, project, pins):
    inputs, profiles, facts, seen = [], [], [], set()
    sources, rules, results = [], [], []
    inspected = {}
    for purpose, pair in sorted(packages, key=lambda item: item[0]):
        packet, meta, body = _load(pair, project, purpose)
        require(packet.identity not in inspected and packet.manifest_sha256 in pins and meta["scope"] == scope)
        inspected[packet.identity] = packet
        ref = _reference(packet)
        inputs.append(ref)
        if purpose in ("E02", "E03"):
            rules.append(ref)
            continue
        require(purpose in ("E10", "E11", "E12", "E13", "E14", "E15", "E16", "E22"))
        results.append(ref)
        if purpose in ("E10", "E11", "E14", "E15"):
            sources.append(ref)
        profile = {k: meta[k] for k in ("kind", "producer", "profileVersion", "purpose")}
        if profile not in profiles:
            profiles.append(profile)
        if purpose == "E16":
            for key, kind, extra in (("values", "value", ("propertyId",)), ("links", "link", ("relationId", "targetId"))):
                for row in body[key]:
                    require(row["status"] == "agreed" and row["decisionId"] and row["evidence"])
                    link = {k: row[k] for k in ("objectId", "decisionId", *extra)}
                    require(dumps(link) not in seen)
                    seen.add(dumps(link))
                    facts.append(dict(link, kind=kind, packageId=packet.package_id,
                                      revision=packet.revision, manifestSha256=packet.manifest_sha256))
    require(sources and rules and results and profiles and len(pins) == len(inspected))
    return inspected, inputs, dict(sourceRevisions=sources, rules=rules, profiles=profiles,
                                   resultHashes=results, agreedFacts=facts)


def issue(packages, project, scope, pins, *, identifier, revision, created):
    """Synthetic inventories only. Callers must select a single authorized scope."""
    from edwall_contracts.package import verify_closure
    inspected, inputs, data = _details(packages, scope, project, pins)
    data["limitations"] = ["Synthetic references only", "Source bytes remain in Audit", "No acceptance receipt"]
    payload = dumps(data).encode()
    meta = dict(schemaVersion="0.1.0", payloadVersion="0.1.0", profileVersion="0.1.0", kind="data-inventory",
                producer="edwall-audit", purpose="E26", projectId=project, packageId=identifier, revision=revision,
                scope=scope, synthetic=True, createdAt=created, inputs=inputs, completeness="complete",
                limitations=["Local synthetic interoperability check"],
                files=[dict(path="data/payload.json", bytes=len(payload), sha256=sha256(payload).hexdigest())])
    pair = dumps(meta).encode(), {"data/payload.json": payload}
    root, _, _ = _load(pair, project, "E26")
    require(len(verify_closure(root, lambda pin: inspected.get(pin.identity), training=True)) == len(inspected) + 1)
    return pair


def check_inventory(pair, packages, project, scope, pins, expected):
    from edwall_contracts.package import verify_closure
    require(sha256(pair[0]).hexdigest() == expected)
    root, meta, actual = _load(pair, project, "E26")
    require(meta["scope"] == scope)
    inspected, _, description = _details(packages, scope, project, pins)
    require(set(actual) == set(description) | {"limitations"})
    for notes in (meta["limitations"], actual["limitations"]):
        require(type(notes) is list and notes and all(type(v) is str and v.strip() for v in notes))
    for key, values in description.items():
        require(type(actual[key]) is list and sorted(map(dumps, actual[key])) == sorted(map(dumps, values)))
    chain = verify_closure(root, lambda pin: inspected.get(pin.identity), training=True)
    # Legacy E26 links some source revisions only in the payload. Their own
    # parents are still required even when outside the manifest closure.
    closure_ids = {packet.identity for packet in chain}
    for packet in inspected.values():
        if packet.identity not in closure_ids:
            verify_closure(packet, lambda pin: inspected.get(pin.identity), training=True)
    for row in actual["agreedFacts"]:
        require((project, row["packageId"], row["revision"]) in closure_ids)
    return {"project": project, "closure": len(chain), "sha256": expected,
            "counts": {k: len(v) for k, v in actual.items()}}

