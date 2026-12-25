"""Self-contained unit tests for E02 (Standard -> Audit) and E31 (3D -> Audit) intake."""

from __future__ import annotations

from hashlib import sha256
import io
import stat
import struct
import zipfile

import pytest

from tectum.audit import (
    E02IntakeError,
    E02_SCHEMA,
    E02_ZIP_SCHEMA,
    E31IntakeError,
    E31_PURPOSE,
    E31_SCHEMA,
    ingest_e02_native_zip,
    ingest_e02_standard,
    ingest_e31_conflict_review,
)
from tectum.audit import e02_intake


def _sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def _make_zip(entries: list[tuple[str, bytes | str, int | None]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content, mode in entries:
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            if mode is not None:
                info.external_attr = mode << 16
            raw = content.encode("utf-8") if isinstance(content, str) else content
            zf.writestr(info, raw)
    return buf.getvalue()


def _patch_central_dir_file_size(zip_bytes: bytes, fake_size: int) -> bytes:
    """Rewrite uncompressed size fields in local and central headers to simulate lying headers."""
    data = bytearray(zip_bytes)
    pos = 0
    while True:
        pos = data.find(b"PK\x03\x04", pos)
        if pos == -1:
            break
        struct.pack_into("<I", data, pos + 22, fake_size)
        pos += 4
    pos = 0
    while True:
        pos = data.find(b"PK\x01\x02", pos)
        if pos == -1:
            break
        struct.pack_into("<I", data, pos + 24, fake_size)
        pos += 4
    return bytes(data)


# --- E02 Standard JSON payload tests ---


def test_ingest_e02_standard_valid_and_preserves_unsupported_rules():
    pub_sha = "A" * 64
    payload = {
        "kind": "standard",
        "nativeVersion": "2.0.0",
        "format": "csv-zip",
        "publicationSha256": pub_sha,
        "rules": [{"id": "R-01", "expr": "required"}],
        "unsupportedRules": [{"id": "U-01", "reason": "not-implemented"}],
    }
    manifest = {"kind": "standard", "publicationSha256": pub_sha.lower(), "packageId": "E02-01"}
    snap = ingest_e02_standard(payload, manifest=manifest)

    assert snap["schema"] == E02_SCHEMA
    assert snap["status"] == "received"
    assert snap["kind"] == "standard"
    assert snap["nativeVersion"] == "2.0.0"
    assert snap["format"] == "csv-zip"
    assert snap["publicationSha256"] == pub_sha.lower()
    assert snap["ruleCount"] == 1
    assert snap["unsupportedRuleCount"] == 1
    assert snap["hasUnsupportedRules"] is True
    assert snap["unsupportedRules"] == [{"id": "U-01", "reason": "not-implemented"}]
    assert snap["manifest"]["packageId"] == "E02-01"

    # Mutating caller inputs must not affect the returned snapshot.
    payload["rules"].append({"id": "R-02"})
    payload["unsupportedRules"].clear()
    manifest["packageId"] = "MUTATED"
    assert len(snap["rules"]) == 1
    assert len(snap["unsupportedRules"]) == 1
    assert snap["manifest"]["packageId"] == "E02-01"


@pytest.mark.parametrize(
    "bad_payload,match",
    [
        ("not-a-dict", "E02_PAYLOAD_NOT_OBJECT"),
        ({"kind": "links", "nativeVersion": "2.0.0", "format": "csv-zip", "publicationSha256": "a" * 64, "rules": [], "unsupportedRules": []}, "E02_KIND_INVALID"),
        ({"nativeVersion": "2.0.0"}, "E02_MISSING_FIELDS"),
        ({"nativeVersion": "  ", "format": "csv-zip", "publicationSha256": "a" * 64, "rules": [], "unsupportedRules": []}, "E02_NATIVE_VERSION_REQUIRED"),
        ({"nativeVersion": "2.0.0", "format": "", "publicationSha256": "a" * 64, "rules": [], "unsupportedRules": []}, "E02_FORMAT_REQUIRED"),
        ({"nativeVersion": "2.0.0", "format": "csv-zip", "publicationSha256": "not-hex", "rules": [], "unsupportedRules": []}, "E02_PUBLICATION_SHA256_INVALID"),
        ({"nativeVersion": "2.0.0", "format": "csv-zip", "publicationSha256": "a" * 63, "rules": [], "unsupportedRules": []}, "E02_PUBLICATION_SHA256_INVALID"),
        ({"nativeVersion": "2.0.0", "format": "csv-zip", "publicationSha256": "a" * 64, "rules": {}, "unsupportedRules": []}, "E02_RULES_NOT_ARRAY"),
        ({"nativeVersion": "2.0.0", "format": "csv-zip", "publicationSha256": "a" * 64, "rules": [], "unsupportedRules": "none"}, "E02_UNSUPPORTED_RULES_NOT_ARRAY"),
    ],
)
def test_ingest_e02_standard_rejects_invalid_inputs(bad_payload, match):
    with pytest.raises(E02IntakeError, match=match):
        ingest_e02_standard(bad_payload)


def test_ingest_e02_standard_rejects_mismatched_manifest():
    payload = {
        "nativeVersion": "1.1.0",
        "format": "csv-zip",
        "publicationSha256": "b" * 64,
        "rules": [],
        "unsupportedRules": [],
    }
    with pytest.raises(E02IntakeError, match="E02_MANIFEST_KIND_MISMATCH"):
        ingest_e02_standard(payload, manifest={"kind": "delivery"})
    with pytest.raises(E02IntakeError, match="E02_MANIFEST_SHA256_MISMATCH"):
        ingest_e02_standard(payload, manifest={"publicationSha256": "c" * 64})


# --- E02 Native CSV-in-ZIP tests ---


def test_ingest_e02_native_zip_valid():
    manifest_csv = b"version,name\n2.0.0,standard-demo\n"
    schema_csv = b"table,column,type\nClasses,id,string\n"
    classes_csv = b"id,name\nC1,Pump\n"
    raw = _make_zip([
        ("Manifest.csv", manifest_csv, 0o100644),
        ("Schema.csv", schema_csv, 0o100644),
        ("Classes.csv", classes_csv, 0o100644),
    ])
    result = ingest_e02_native_zip(raw)

    assert result["schema"] == E02_ZIP_SCHEMA
    assert result["status"] == "received"
    assert result["version"] == "2.0.0"
    assert result["archiveSha256"] == _sha(raw)
    assert result["hasManifest"] is True
    assert result["hasSchema"] is True
    assert result["entryCount"] == 3
    assert result["totalBytes"] == len(manifest_csv) + len(schema_csv) + len(classes_csv)
    by_name = {item["tableName"]: item for item in result["tables"]}
    assert by_name["Manifest.csv"]["sha256"] == _sha(manifest_csv)
    assert by_name["Schema.csv"]["sha256"] == _sha(schema_csv)
    assert by_name["Classes.csv"]["sha256"] == _sha(classes_csv)


def test_ingest_e02_native_zip_rejects_traversal_symlink_and_missing_tables():
    with pytest.raises(E02IntakeError, match="E02_ZIP_PATH_TRAVERSAL"):
        ingest_e02_native_zip(_make_zip([
            ("Manifest.csv", "version\n1.1.0\n", 0o100644),
            ("Schema.csv", "table\n", 0o100644),
            ("../escape.csv", "x", 0o100644),
        ]))

    with pytest.raises(E02IntakeError, match="E02_ZIP_PATH_TRAVERSAL"):
        ingest_e02_native_zip(_make_zip([
            ("Manifest.csv", "version\n1.1.0\n", 0o100644),
            ("/abs.csv", "x", 0o100644),
        ]))

    backslash_zip = _make_zip([
        ("dirXManifest.csv", "version\n1.1.0\n", 0o100644),
        ("Schema.csv", "table\n", 0o100644),
    ]).replace(b"dirXManifest.csv", b"dir\\Manifest.csv")
    with pytest.raises(E02IntakeError, match="E02_ZIP_PATH_TRAVERSAL"):
        ingest_e02_native_zip(backslash_zip)

    with pytest.raises(E02IntakeError, match="E02_ZIP_SYMLINK_REJECTED"):
        ingest_e02_native_zip(_make_zip([
            ("Manifest.csv", "version\n1.1.0\n", stat.S_IFLNK | 0o777),
            ("Schema.csv", "table\n", 0o100644),
        ]))

    with pytest.raises(E02IntakeError, match="E02_ZIP_MISSING_MANIFEST_CSV"):
        ingest_e02_native_zip(_make_zip([("Schema.csv", "table\n", 0o100644)]))

    with pytest.raises(E02IntakeError, match="E02_ZIP_MISSING_SCHEMA_CSV"):
        ingest_e02_native_zip(_make_zip([("Manifest.csv", "version\n2.0.0\n", 0o100644)]))

    with pytest.raises(E02IntakeError, match="E02_ZIP_INVALID"):
        ingest_e02_native_zip(b"not-a-zip")

    with pytest.raises(E02IntakeError, match="E02_ZIP_EMPTY"):
        ingest_e02_native_zip(b"")


def test_ingest_e02_native_zip_enforces_streaming_caps_ignoring_spoofed_headers(monkeypatch):
    monkeypatch.setattr(e02_intake, "CHUNK_BYTES", 1024)
    monkeypatch.setattr(e02_intake, "MAX_ENTRY_BYTES", 4096)
    monkeypatch.setattr(e02_intake, "MAX_TOTAL_BYTES", 6000)

    oversized_entry = _make_zip([
        ("Manifest.csv", "version\n2.0.0\n", 0o100644),
        ("Schema.csv", "table\n", 0o100644),
        ("Big.csv", b"A" * 5000, 0o100644),
    ])
    with pytest.raises(E02IntakeError, match="E02_ZIP_ENTRY_TOO_LARGE"):
        ingest_e02_native_zip(oversized_entry)

    # Spoofed tiny header fails safely as E02IntakeError (never leaks raw BadZipFile).
    spoofed = _patch_central_dir_file_size(oversized_entry, 1)
    with pytest.raises(E02IntakeError, match="E02_ZIP_INVALID"):
        ingest_e02_native_zip(spoofed)

    oversized_total = _make_zip([
        ("Manifest.csv", "version\n2.0.0\n", 0o100644),
        ("Schema.csv", "table\n", 0o100644),
        ("A.csv", b"A" * 3500, 0o100644),
        ("B.csv", b"B" * 3500, 0o100644),
    ])
    with pytest.raises(E02IntakeError, match="E02_ZIP_TOTAL_TOO_LARGE"):
        ingest_e02_native_zip(oversized_total)


# --- E31 draft/training-only conflict review tests ---


def test_ingest_e31_conflict_review_valid():
    payload = {
        "observations": [
            {
                "objectId": "P-102",
                "originRoot": "AU8-E11-01#observations/2",
                "derivedFromAudit": True,
                "countedIndependent": False,
            },
            {
                "objectId": "P-103",
                "originRoot": "3D-SCENE-01#node/7",
                "derivedFromAudit": False,
                "countedIndependent": True,
            },
        ],
        "checks": [
            {
                "conflictId": "CONF-P101",
                "objectId": "P-101",
                "propertyId": "power",
                "state": "unresolved",
                "adjudicated": False,
            }
        ],
        "limitations": ["training-only"],
    }
    res = ingest_e31_conflict_review(payload, synthetic=True)
    assert res["schema"] == E31_SCHEMA
    assert res["purpose"] == E31_PURPOSE
    assert res["trainingOnly"] is True
    assert res["autoResolved"] is False
    assert res["requiresHumanReview"] is True
    assert res["synthetic"] is True
    assert res["derivedCount"] == 1
    assert res["independentCount"] == 1
    assert res["unresolvedCount"] == 1
    assert res["observations"][0]["originRoot"] == "AU8-E11-01#observations/2"
    assert res["observations"][0]["countedIndependent"] is False
    assert res["limitations"] == ["training-only"]


def test_ingest_e31_conflict_review_guards():
    base = {
        "observations": [
            {
                "originRoot": "AU8-E11-01#observations/1",
                "derivedFromAudit": True,
                "countedIndependent": False,
            }
        ],
        "checks": [{"conflictId": "C1", "state": "unresolved", "adjudicated": False}],
    }
    with pytest.raises(E31IntakeError, match="E31_SYNTHETIC_REQUIRED"):
        ingest_e31_conflict_review(base, synthetic=False)
    with pytest.raises(E31IntakeError, match="E31_SYNTHETIC_REQUIRED"):
        ingest_e31_conflict_review(base, synthetic="true")  # type: ignore[arg-type]

    inflated = {
        "observations": [
            {
                "originRoot": "AU8-E11-01#observations/1",
                "derivedFromAudit": True,
                "countedIndependent": True,
            }
        ],
        "checks": [],
    }
    with pytest.raises(E31IntakeError, match="E31_DERIVED_OBSERVATION_CANNOT_BE_INDEPENDENT"):
        ingest_e31_conflict_review(inflated)

    adjudicated = {
        "observations": [],
        "checks": [{"conflictId": "C1", "state": "unresolved", "adjudicated": True}],
    }
    with pytest.raises(E31IntakeError, match="E31_CHECK_ADJUDICATED_MUST_BE_FALSE"):
        ingest_e31_conflict_review(adjudicated)

    smuggled_agreed = {
        "observations": [],
        "checks": [{"conflictId": "C1", "state": "agreed", "adjudicated": False}],
    }
    with pytest.raises(E31IntakeError, match="E31_CHECK_STATE_MUST_BE_UNRESOLVED"):
        ingest_e31_conflict_review(smuggled_agreed)

    smuggled_status = {
        "observations": [],
        "checks": [{"conflictId": "C1", "state": "unresolved", "status": "agreed", "adjudicated": False}],
    }
    with pytest.raises(E31IntakeError, match="E31_CHECK_STATUS_MUST_BE_UNRESOLVED"):
        ingest_e31_conflict_review(smuggled_status)
