"""Audit-side intake for Contracts E02 (Standard -> Audit) payloads and native ZIP packages."""

from __future__ import annotations

from copy import deepcopy
import csv
from hashlib import sha256
import io
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Any, Mapping
import zipfile

E02_SCHEMA = "audit-e02-intake-1"
E02_ZIP_SCHEMA = "audit-e02-native-zip-1"
E02_KIND = "standard"

CHUNK_BYTES = 64 * 1024  # 64 KiB
MAX_ENTRY_BYTES = 64 * 1024 * 1024  # 64 MiB
MAX_TOTAL_BYTES = 192 * 1024 * 1024  # 192 MiB

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_REQUIRED_STANDARD_FIELDS = ("nativeVersion", "format", "publicationSha256", "rules", "unsupportedRules")
_VERSION_COLUMNS = ("version", "nativeversion", "standardversion")


class E02IntakeError(ValueError):
    """Raised when an E02 Standard payload or native CSV-in-ZIP package fails validation."""


def _require_nonempty_str(value: Any, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise E02IntakeError(code)
    return value.strip()


def _require_sha256(value: Any, code: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.match(value):
        raise E02IntakeError(code)
    return value.lower()


def _validate_manifest(manifest: Any, publication_sha256: str) -> dict[str, Any]:
    if not isinstance(manifest, Mapping):
        raise E02IntakeError("E02_MANIFEST_NOT_OBJECT")
    if "kind" in manifest and manifest["kind"] != E02_KIND:
        raise E02IntakeError("E02_MANIFEST_KIND_MISMATCH")
    if "publicationSha256" in manifest:
        manifest_pub_sha = _require_sha256(manifest["publicationSha256"], "E02_MANIFEST_SHA256_INVALID")
        if manifest_pub_sha != publication_sha256:
            raise E02IntakeError("E02_MANIFEST_SHA256_MISMATCH")
    return deepcopy(dict(manifest))


def ingest_e02_standard(
    payload: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and normalize a Contracts E02 (`kind: "standard"`) payload.

    Preserves `unsupportedRules` explicitly so unimplemented rules are never
    silently dropped.
    """
    if not isinstance(payload, Mapping):
        raise E02IntakeError("E02_PAYLOAD_NOT_OBJECT")
    if "kind" in payload and payload["kind"] != E02_KIND:
        raise E02IntakeError("E02_KIND_INVALID")
    missing = [name for name in _REQUIRED_STANDARD_FIELDS if name not in payload]
    if missing:
        raise E02IntakeError("E02_MISSING_FIELDS: " + ",".join(missing))

    native_version = _require_nonempty_str(payload["nativeVersion"], "E02_NATIVE_VERSION_REQUIRED")
    fmt = _require_nonempty_str(payload["format"], "E02_FORMAT_REQUIRED")
    publication_sha256 = _require_sha256(payload["publicationSha256"], "E02_PUBLICATION_SHA256_INVALID")

    rules = payload["rules"]
    if not isinstance(rules, (list, tuple)):
        raise E02IntakeError("E02_RULES_NOT_ARRAY")
    unsupported_rules = payload["unsupportedRules"]
    if not isinstance(unsupported_rules, (list, tuple)):
        raise E02IntakeError("E02_UNSUPPORTED_RULES_NOT_ARRAY")

    rules_copy = deepcopy(list(rules))
    unsupported_copy = deepcopy(list(unsupported_rules))

    snapshot: dict[str, Any] = {
        "schema": E02_SCHEMA,
        "status": "received",
        "kind": E02_KIND,
        "nativeVersion": native_version,
        "format": fmt,
        "publicationSha256": publication_sha256,
        "rules": rules_copy,
        "unsupportedRules": unsupported_copy,
        "ruleCount": len(rules_copy),
        "unsupportedRuleCount": len(unsupported_copy),
        "hasUnsupportedRules": bool(unsupported_copy),
    }
    if manifest is not None:
        snapshot["manifest"] = _validate_manifest(manifest, publication_sha256)
    return snapshot


def _normalize_entry_path(raw_name: str) -> str:
    if not isinstance(raw_name, str) or not raw_name or "\x00" in raw_name:
        raise E02IntakeError("E02_ZIP_ENTRY_INVALID")
    if "\\" in raw_name or raw_name.startswith("/"):
        raise E02IntakeError("E02_ZIP_PATH_TRAVERSAL: " + raw_name)
    parts = raw_name.split("/")
    for part in parts:
        if part in ("", ".", "..") or ":" in part:
            raise E02IntakeError("E02_ZIP_PATH_TRAVERSAL: " + raw_name)
    return PurePosixPath(*parts).as_posix()


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return stat.S_ISLNK(mode)


def _extract_version_from_manifest(manifest_bytes: bytes) -> str | None:
    try:
        text = manifest_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return None
    col_map = {name.strip().lower(): name for name in reader.fieldnames if isinstance(name, str)}
    target_col = next((col_map[c] for c in _VERSION_COLUMNS if c in col_map), None)
    if target_col is not None:
        for row in reader:
            val = row.get(target_col)
            if isinstance(val, str) and val.strip():
                return val.strip()
    key_col = col_map.get("key") or col_map.get("field") or col_map.get("name")
    val_col = col_map.get("value")
    if key_col and val_col:
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            k = (row.get(key_col) or "").strip().lower()
            v = (row.get(val_col) or "").strip()
            if k in _VERSION_COLUMNS and v:
                return v
    return None


def _stream_entry(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    *,
    total_so_far: int,
    capture_bytes: bool = False,
) -> tuple[int, str, bytes]:
    hasher = sha256()
    entry_bytes = 0
    captured = bytearray() if capture_bytes else b""
    with zf.open(info, "r") as stream:
        while True:
            try:
                chunk = stream.read(CHUNK_BYTES)
            except zipfile.BadZipFile as exc:
                raise E02IntakeError("E02_ZIP_INVALID") from exc
            if not chunk:
                break
            entry_bytes += len(chunk)
            if entry_bytes > MAX_ENTRY_BYTES:
                raise E02IntakeError("E02_ZIP_ENTRY_TOO_LARGE: " + info.filename)
            if total_so_far + entry_bytes > MAX_TOTAL_BYTES:
                raise E02IntakeError("E02_ZIP_TOTAL_TOO_LARGE")
            hasher.update(chunk)
            if capture_bytes:
                assert isinstance(captured, bytearray)
                captured.extend(chunk)
    return entry_bytes, hasher.hexdigest(), bytes(captured)


def ingest_e02_native_zip(raw_zip: bytes | bytearray | memoryview) -> dict[str, Any]:
    """Inspect a native Standard 1.1.0/2.0.0 CSV-in-ZIP package safely.

    Streams every entry in 64 KiB chunks with hard decompressed-size caps
    (64 MiB per entry, 192 MiB total) without trusting ZIP `file_size` headers.
    Rejects path traversal, symlinks, duplicate paths, and missing
    `Manifest.csv` or `Schema.csv`.
    """
    if not isinstance(raw_zip, (bytes, bytearray, memoryview)):
        raise E02IntakeError("E02_ZIP_BYTES_REQUIRED")
    zip_bytes = bytes(raw_zip)
    if not zip_bytes:
        raise E02IntakeError("E02_ZIP_EMPTY")

    archive_sha256 = sha256(zip_bytes).hexdigest()
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r")
    except zipfile.BadZipFile as exc:
        raise E02IntakeError("E02_ZIP_INVALID") from exc

    tables: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    total_bytes = 0
    manifest_bytes: bytes | None = None
    has_manifest = False
    has_schema = False

    with zf:
        for info in zf.infolist():
            raw_name = getattr(info, "orig_filename", info.filename)
            if _is_symlink(info):
                raise E02IntakeError("E02_ZIP_SYMLINK_REJECTED: " + raw_name)
            if "\\" in raw_name or "\\" in info.filename:
                raise E02IntakeError("E02_ZIP_PATH_TRAVERSAL: " + raw_name)
            if info.is_dir():
                if info.filename.endswith("/"):
                    _normalize_entry_path(raw_name[:-1] if raw_name.endswith("/") else raw_name)
                continue
            rel_path = _normalize_entry_path(raw_name)
            if rel_path in seen_paths:
                raise E02IntakeError("E02_ZIP_DUPLICATE_ENTRY: " + rel_path)
            seen_paths.add(rel_path)

            basename = PurePosixPath(rel_path).name
            is_manifest = basename == "Manifest.csv"
            is_schema = basename == "Schema.csv"
            entry_bytes, entry_sha256, captured = _stream_entry(
                zf,
                info,
                total_so_far=total_bytes,
                capture_bytes=is_manifest,
            )
            total_bytes += entry_bytes
            if is_manifest:
                has_manifest = True
                manifest_bytes = captured
            if is_schema:
                has_schema = True
            tables.append({
                "name": rel_path,
                "tableName": basename,
                "bytes": entry_bytes,
                "sha256": entry_sha256,
            })

    if not has_manifest:
        raise E02IntakeError("E02_ZIP_MISSING_MANIFEST_CSV")
    if not has_schema:
        raise E02IntakeError("E02_ZIP_MISSING_SCHEMA_CSV")

    tables.sort(key=lambda item: item["name"])
    version = _extract_version_from_manifest(manifest_bytes) if manifest_bytes is not None else None
    return {
        "schema": E02_ZIP_SCHEMA,
        "status": "received",
        "version": version,
        "archiveSha256": archive_sha256,
        "totalBytes": total_bytes,
        "entryCount": len(tables),
        "tables": tables,
        "hasManifest": True,
        "hasSchema": True,
    }


__all__ = [
    "CHUNK_BYTES",
    "E02IntakeError",
    "E02_KIND",
    "E02_SCHEMA",
    "E02_ZIP_SCHEMA",
    "MAX_ENTRY_BYTES",
    "MAX_TOTAL_BYTES",
    "ingest_e02_native_zip",
    "ingest_e02_standard",
]
