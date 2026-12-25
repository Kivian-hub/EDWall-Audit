"""Register original source bytes and immutable full/delta delivery revisions."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
from .windows_names import is_reserved_name as isreserved
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
import sys
from tempfile import TemporaryDirectory

from .tabular import load_table
from .source_rows import project_rows, row_json


POLICY = json.loads(Path(__file__).with_name("source_policy.json").read_text(encoding="utf-8"))
DIMENSIONS = tuple(POLICY["dimensions"])
MAX_FILE = POLICY["maxFile"]
MAX_TOTAL = POLICY["maxTotal"]
MAX_DESCRIPTOR = POLICY["maxDescriptor"]
CHUNK = 1024 * 1024


SCHEMA = """
CREATE TABLE IF NOT EXISTS stream (
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, supplier TEXT NOT NULL, scope TEXT NOT NULL,
 discipline TEXT NOT NULL, stage TEXT NOT NULL, UNIQUE(project,supplier,scope,discipline,stage)
);
CREATE TABLE IF NOT EXISTS delivery (
 id INTEGER PRIMARY KEY, stream_id INTEGER NOT NULL REFERENCES stream(id), revision TEXT NOT NULL,
 generation TEXT NOT NULL, mode TEXT NOT NULL, predecessor INTEGER REFERENCES delivery(id),
 base INTEGER REFERENCES delivery(id), sha TEXT NOT NULL, descriptor BLOB NOT NULL,
 UNIQUE(stream_id,revision)
);
CREATE TABLE IF NOT EXISTS original (
 id INTEGER PRIMARY KEY, sha TEXT NOT NULL UNIQUE, size INTEGER NOT NULL, bytes BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS source (
 id INTEGER PRIMARY KEY, delivery_id INTEGER NOT NULL REFERENCES delivery(id), logical_id TEXT NOT NULL,
 path TEXT NOT NULL, blob_id INTEGER NOT NULL REFERENCES original(id),
 UNIQUE(delivery_id,logical_id)
);
CREATE TABLE IF NOT EXISTS membership (
 delivery_id INTEGER NOT NULL REFERENCES delivery(id), logical_id TEXT NOT NULL,
 source_id INTEGER NOT NULL REFERENCES source(id),
 PRIMARY KEY(delivery_id,logical_id)
);
CREATE TABLE IF NOT EXISTS intake_origin (
 delivery_id INTEGER PRIMARY KEY REFERENCES delivery(id), actor TEXT NOT NULL,
 adapter TEXT NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS row_projection (
 delivery_id INTEGER PRIMARY KEY REFERENCES delivery(id), body TEXT NOT NULL
);
"""


class IntakeError(ValueError):
    def __init__(self, code, locator):
        self.code, self.locator = code, locator
        super().__init__(f"{code}: {locator}")


def require(condition, code, locator):
    if not condition:
        raise IntakeError(code, locator)


def checked_path(path):
    # Local file selections preserve the supplier's relative name. The wire
    # package's data/ naming convention applies at the exchange boundary.
    parts = path.split("/")
    require(len(path) <= 512 and "\\" not in path and
            all(part and part not in (".", "..") and not isreserved(part) for part in parts),
            "UNSAFE_SOURCE_PATH", path)
    return parts


def descriptor(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(pairs) == len(result), "DUPLICATE_FIELD", "descriptor")
        return result

    require(isinstance(raw, bytes) and len(raw) <= MAX_DESCRIPTOR, "DESCRIPTOR_LIMIT", "descriptor")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise IntakeError("INVALID_DESCRIPTOR", "descriptor") from exc
    fields = {*DIMENSIONS, "format", "revision", "generation", "mode", "previous", "fullBase", "files"}
    require(type(data) is dict and fields <= data.keys() <= fields | {"rowTables"} and data["format"] == POLICY["format"],
            "INVALID_DESCRIPTOR", "descriptor")
    for key in (*DIMENSIONS, "revision", "generation"):
        value = data[key]
        require(type(value) is str and 0 < len(value) <= 160 and value == value.strip(),
                "INVALID_IDENTITY", key)
    require(data["mode"] in ("full", "delta"), "INVALID_MODE", "mode")
    for key in ("previous", "fullBase"):
        ref = data[key]
        if ref is not None:
            require(type(ref) is dict and ref.keys() == {"revision", "sha256"} and
                    isinstance(ref["revision"], str) and isinstance(ref["sha256"], str) and
                    bool(re.fullmatch("[0-9a-f]{64}", ref["sha256"])),
                    "INVALID_REFERENCE", key)
    if data["mode"] == "delta":
        require(data["previous"] is not None and data["fullBase"] is not None,
                "DELTA_REQUIRES_BASE_AND_PREVIOUS", "descriptor")
    else:
        require(data["fullBase"] is None, "FULL_HAS_NO_BASE_REFERENCE", "fullBase")
    entries = data["files"]
    require(type(entries) is list and 0 < len(entries) <= POLICY["maxFiles"], "INVALID_INVENTORY", "files")
    seen, paths = set(), set()
    total = 0
    for item in entries:
        require(type(item) is dict and {"id", "action"} <= item.keys(), "INVALID_FILE", "files")
        name, action = item["id"], item["action"]
        require(type(name) is str and 0 < len(name) <= 160 and name == name.strip(), "INVALID_SOURCE_ID", "files")
        require(name not in seen, "DUPLICATE_SOURCE", name)
        seen.add(name)
        require(action in ("add", "replace", "remove") and (data["mode"] == "delta" or action == "add"),
                "INVALID_ACTION", name)
        if action == "remove":
            require(item.keys() == {"id", "action"}, "INVALID_REMOVE", name)
            continue
        require(item.keys() == {"id", "action", "path", "bytes", "sha256"} and
                type(item["path"]) is str and type(item["bytes"]) is int and 0 <= item["bytes"] <= MAX_FILE and
                isinstance(item["sha256"], str) and bool(re.fullmatch("[0-9a-f]{64}", item["sha256"])),
                "INVALID_FILE", name)
        checked_path(item["path"])
        normalized = item["path"].casefold()
        require(normalized not in paths, "DUPLICATE_PATH", item["path"])
        paths.add(normalized)
        total += item["bytes"]
        require(total <= MAX_TOTAL, "DELIVERY_LIMIT", "files")
    row_tables = data.get("rowTables", [])
    require(type(row_tables) is list, "INVALID_ROW_TABLES", "rowTables")
    registered = {item["id"]: item for item in entries}
    row_ids = set()
    for rule in row_tables:
        require(type(rule) is dict and rule.keys() == {"id", "keys"} and isinstance(rule["id"], str),
                "INVALID_ROW_RULE", "rowTables")
        name, keys = rule["id"], rule["keys"]
        require(name not in row_ids and type(keys) is list and bool(keys) and
                all(type(key) is str and key.strip() and key != "_op" for key in keys) and
                len(keys) == len(set(keys)), "INVALID_ROW_RULE", name)
        row_ids.add(name)
        entry = registered.get(name)
        require(entry is not None and entry["action"] == ("replace" if data["mode"] == "delta" else "add") and
                PurePosixPath(entry["path"]).suffix.lower() == ".csv", "ROW_RULE_WITHOUT_CSV", name)
    return data


class LocalFiles:
    """Adapter for a preselected filesystem root. Paths in descriptors are relative."""

    def __init__(self, root):
        self.root = Path(root).absolute()

    @contextmanager
    def open(self, relative):
        parts = checked_path(relative)
        path = self.root
        for candidate in (*reversed(self.root.parents), self.root):
            self._check(candidate, stat.S_ISDIR)
        for index, part in enumerate(parts):
            path /= part
            self._check(path, stat.S_ISREG if index == len(parts) - 1 else stat.S_ISDIR)
        with path.open("rb") as stream:
            yield stream

    @staticmethod
    def _check(path, kind):
        entry = path.lstat()
        require(kind(entry.st_mode) and not getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "UNSAFE_SOURCE_PATH", path.name)


class SourceRegistry:
    def __init__(self, database):
        self.path = Path(database).resolve()
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self, write=False):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA busy_timeout=5000")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def register(self, raw, opener, *, origin=None):
        data = descriptor(raw)
        sha = sha256(raw).hexdigest()
        with self._db(write=True) as db:
            identity = tuple(data[key] for key in DIMENSIONS)
            db.execute("INSERT OR IGNORE INTO stream(project,supplier,scope,discipline,stage) VALUES (?,?,?,?,?)", identity)
            stream_id = db.execute("""SELECT id FROM stream WHERE project=? AND supplier=? AND scope=?
                                     AND discipline=? AND stage=?""", identity).fetchone()[0]
            prior = db.execute("SELECT id,sha FROM delivery WHERE stream_id=? AND revision=?",
                               (stream_id, data["revision"])).fetchone()
            if prior:
                require(prior["sha"] == sha and self._delivery(db, prior["id"])["descriptor"] == raw,
                        "REVISION_CONFLICT", data["revision"])
                for item in data["files"]:
                    if item["action"] != "remove":
                        self._store_original(db, item, opener, replay=True)
                return self._receipt(db, prior["id"], repeated=True)
            head = db.execute("SELECT id,revision,sha,generation,base FROM delivery WHERE stream_id=? ORDER BY id DESC LIMIT 1",
                              (stream_id,)).fetchone()
            previous_id = self._predecessor(db, stream_id, head, data["previous"])
            base_id = None
            if data["mode"] == "delta":
                require(head["generation"] == data["generation"], "GENERATION_MISMATCH", data["generation"])
                base_id = head["base"] or head["id"]
                base = self._delivery(db, base_id)
                require(data["fullBase"] == self._ref(base), "FULL_BASE_MISMATCH", "fullBase")
            delivery_id = db.execute("""INSERT INTO delivery(stream_id,revision,generation,mode,predecessor,base,sha,descriptor)
                                        VALUES (?,?,?,?,?,?,?,?)""",
                                     (stream_id, data["revision"], data["generation"], data["mode"],
                                      previous_id, base_id, sha, raw)).lastrowid
            if origin is not None:
                db.execute("INSERT INTO intake_origin VALUES (?,?,?,?)",
                           (delivery_id, origin["actor"], origin["adapter"], origin["kind"]))
            if base_id is not None:
                db.execute("""INSERT INTO membership SELECT ?,logical_id,source_id FROM membership WHERE delivery_id=?""",
                           (delivery_id, previous_id))
            for item in data["files"]:
                self._apply(db, delivery_id, item, opener)
            previous_rows = self._rows(db, previous_id)
            if data.get("rowTables") or previous_rows["tables"]:
                def lookup(name):
                    return self._original(db, delivery_id, name)
                projection = project_rows(data, previous_rows, lookup, require)
                db.execute("INSERT INTO row_projection VALUES (?,?)", (delivery_id, row_json(projection)))
            return self._receipt(db, delivery_id)

    def _predecessor(self, db, stream_id, head, reference):
        if reference is None:
            require(head is None, "PREDECESSOR_REQUIRED", "previous")
            return None
        previous = db.execute("SELECT id,revision,sha FROM delivery WHERE stream_id=? AND revision=?",
                              (stream_id, reference["revision"])).fetchone()
        require(previous is not None, "MISSING_PREDECESSOR", reference["revision"])
        require(self._ref(previous) == reference, "PREDECESSOR_HASH_MISMATCH", reference["revision"])
        require(head["id"] == previous["id"], "STALE_PREDECESSOR", reference["revision"])
        return previous["id"]

    def _apply(self, db, delivery_id, item, opener):
        name, action = item["id"], item["action"]
        prior = db.execute("SELECT 1 FROM membership WHERE delivery_id=? AND logical_id=?",
                           (delivery_id, name)).fetchone()
        require(bool(prior) == (action != "add"), "ACTION_CONFLICT", name)
        if action == "remove":
            db.execute("DELETE FROM membership WHERE delivery_id=? AND logical_id=?", (delivery_id, name))
            return
        blob_id = self._store_original(db, item, opener)
        source_id = db.execute("INSERT INTO source(delivery_id,logical_id,path,blob_id) VALUES (?,?,?,?)",
                               (delivery_id, name, item["path"], blob_id)).lastrowid
        db.execute("INSERT OR REPLACE INTO membership VALUES (?,?,?)", (delivery_id, name, source_id))

    def _store_original(self, db, item, opener, *, replay=False):
        existing = db.execute("SELECT id,size FROM original WHERE sha=?", (item["sha256"],)).fetchone()
        require(not replay or existing is not None, "ORIGINAL_NOT_FOUND", item["path"])
        if existing:
            require(existing["size"] == item["bytes"], "SIZE_MISMATCH", item["path"])
            blob_id = existing["id"]
        else:
            blob_id = db.execute("INSERT INTO original(sha,size,bytes) VALUES (?,?,zeroblob(?))",
                                 (item["sha256"], item["bytes"], item["bytes"])).lastrowid
        hash_value = sha256()
        remaining = item["bytes"]
        try:
            with opener(item["path"]) as stream, db.blobopen("original", "bytes", blob_id, readonly=bool(existing)) as blob:
                while remaining:
                    block = stream.read(min(remaining, CHUNK))
                    require(type(block) is bytes and 0 < len(block) <= remaining, "SOURCE_TRUNCATED", item["path"])
                    hash_value.update(block)
                    if existing:
                        require(blob.read(len(block)) == block, "ORIGINAL_CONFLICT", item["path"])
                    else:
                        blob.write(block)
                    remaining -= len(block)
                require(stream.read(1) == b"", "SIZE_MISMATCH", item["path"])
        except FileNotFoundError as exc:
            raise IntakeError("MISSING_FILE", item["path"]) from exc
        except OSError as exc:
            raise IntakeError("SOURCE_READ_FAILED", item["path"]) from exc
        require(hash_value.hexdigest() == item["sha256"], "DIGEST_MISMATCH", item["path"])
        return blob_id

    @staticmethod
    def _ref(row):
        return {"revision": row["revision"], "sha256": row["sha"]}

    @staticmethod
    def _delivery(db, delivery_id):
        row = db.execute("SELECT * FROM delivery WHERE id=?", (delivery_id,)).fetchone()
        require(row is not None, "DELIVERY_NOT_FOUND", delivery_id)
        return row

    def _receipt(self, db, delivery_id, repeated=False):
        row = self._delivery(db, delivery_id)
        source_rows = db.execute("""SELECT m.logical_id AS id,s.path,o.sha AS sha256,o.size AS bytes,
                                   d.revision AS originalRevision,d.sha AS originalDescriptorSha256
                                   FROM membership m JOIN source s ON s.id=m.source_id
                                   JOIN original o ON o.id=s.blob_id JOIN delivery d ON d.id=s.delivery_id
                                   WHERE m.delivery_id=? ORDER BY m.logical_id""", (delivery_id,))
        origin = db.execute("SELECT actor,adapter,kind FROM intake_origin WHERE delivery_id=?", (delivery_id,)).fetchone()
        return {"id": delivery_id, **self._ref(row), "mode": row["mode"], "generation": row["generation"],
                "stream": dict(db.execute("SELECT * FROM stream WHERE id=?", (row["stream_id"],)).fetchone()),
                "previous": self._ref(self._delivery(db, row["predecessor"])) if row["predecessor"] else None,
                "fullBase": self._ref(self._delivery(db, row["base"] or delivery_id)),
                "repeated": repeated, "sources": list(map(dict, source_rows)),
                **({"origin": dict(origin)} if origin else {})}

    def list_deliveries(self, project, scope):
        with self._db() as db:
            return list(map(dict, db.execute(
                """SELECT d.id,d.revision,d.generation,d.mode,d.sha AS sha256,s.supplier,s.discipline,s.stage
                   FROM delivery d JOIN stream s ON s.id=d.stream_id WHERE s.project=? AND s.scope=?
                   ORDER BY d.id DESC LIMIT 100""", (project, scope))))

    def within_scope(self, delivery_id, project, scope):
        with self._db() as db:
            return db.execute("""SELECT 1 FROM delivery d JOIN stream s ON s.id=d.stream_id
                               WHERE d.id=? AND s.project=? AND s.scope=?""",
                              (delivery_id, project, scope)).fetchone() is not None

    def receipt(self, delivery_id):
        with self._db() as db:
            return self._receipt(db, delivery_id)

    def history(self, delivery_id):
        with self._db() as db:
            delivery = self._delivery(db, delivery_id)
            chain = list(map(dict, db.execute(
                """SELECT id,revision,sha AS sha256,mode,generation,predecessor,COALESCE(base,id) AS full_base
                   FROM delivery WHERE stream_id=? ORDER BY id""", (delivery["stream_id"],))))
            return {"stream": delivery["stream_id"], "head": chain[-1]["id"], "revisions": chain}

    def original_descriptor(self, delivery_id):
        with self._db() as db:
            row = self._delivery(db, delivery_id)
            raw = row["descriptor"]
        require(sha256(raw).hexdigest() == row["sha"], "DESCRIPTOR_HASH_MISMATCH", delivery_id)
        return raw

    def original(self, delivery_id, logical_id):
        with self._db() as db:
            return self._original(db, delivery_id, logical_id)

    def _original(self, db, delivery_id, logical_id):
        identity = next((item for item in self._receipt(db, delivery_id)["sources"] if item["id"] == logical_id), None)
        require(identity is not None, "SOURCE_NOT_FOUND", logical_id)
        data = db.execute("SELECT bytes FROM original WHERE sha=?", (identity["sha256"],)).fetchone()[0]
        require(len(data) == identity["bytes"] and sha256(data).hexdigest() == identity["sha256"],
                "ORIGINAL_HASH_MISMATCH", logical_id)
        return identity, data

    def _rows(self, db, delivery_id):
        row = db.execute("SELECT body FROM row_projection WHERE delivery_id=?", (delivery_id,)).fetchone()
        return json.loads(row["body"]) if row else {"tables": [], "changes": []}

    def rows(self, delivery_id):
        with self._db() as db:
            self._delivery(db, delivery_id)
            return self._rows(db, delivery_id)

    def cell(self, delivery_id, logical_id, row, column, *, sheet=None):
        identity, raw = self.original(delivery_id, logical_id)
        with TemporaryDirectory(dir=self.path.parent, prefix=".audit-cell-") as directory:
            path = Path(directory) / PurePosixPath(identity["path"]).name
            path.write_bytes(raw)
            table = load_table(path, version=identity["originalRevision"], sheet=sheet)
        record = next((entry for entry in table.rows if entry.index == row), None)
        require(record is not None and column in record.cells, "CELL_NOT_FOUND", f"{column}#{row}")
        evidence = record.cells[column]
        return {**identity, "address": evidence.address, "column": column,
                "raw": evidence.raw, "value": evidence.value, "requestedDelivery": delivery_id}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    register = commands.add_parser("register")
    register.add_argument("descriptor", type=Path)
    register.add_argument("root", type=Path)
    receipt = commands.add_parser("receipt")
    receipt.add_argument("delivery", type=int)
    history = commands.add_parser("history")
    history.add_argument("delivery", type=int)
    rows = commands.add_parser("rows")
    rows.add_argument("delivery", type=int)
    cell = commands.add_parser("cell")
    cell.add_argument("delivery", type=int)
    cell.add_argument("source")
    cell.add_argument("row", type=int)
    cell.add_argument("column")
    cell.add_argument("--sheet")
    original = commands.add_parser("original")
    original.add_argument("delivery", type=int)
    original.add_argument("source")
    original.add_argument("output", type=Path)
    manifest = commands.add_parser("descriptor")
    manifest.add_argument("delivery", type=int)
    manifest.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        registry = SourceRegistry(args.db)
        if args.command == "register":
            with args.descriptor.open("rb") as stream:
                raw = stream.read(MAX_DESCRIPTOR + 1)
            result = registry.register(raw, LocalFiles(args.root).open)
        elif args.command == "receipt":
            result = registry.receipt(args.delivery)
        elif args.command == "history":
            result = registry.history(args.delivery)
        elif args.command == "rows":
            result = registry.rows(args.delivery)
        elif args.command == "cell":
            result = registry.cell(args.delivery, args.source, args.row, args.column, sheet=args.sheet)
        else:
            if args.command == "original":
                result, raw = registry.original(args.delivery, args.source)
            else:
                raw = registry.original_descriptor(args.delivery)
                result = {"sha256": sha256(raw).hexdigest()}
            with args.output.open("xb") as stream:
                stream.write(raw)
        print(json.dumps(result, ensure_ascii=False, default=str))
        return 0
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
