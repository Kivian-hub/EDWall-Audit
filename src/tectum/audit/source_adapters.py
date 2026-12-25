"""Preconfigured Server source adapters."""

from contextlib import closing, contextmanager
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import sqlite3

from .sources import LocalFiles, MAX_FILE, checked_path, require


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


class SQLiteFiles:
    """Expose configured tables as exact UTF-8 CSV from one read-only snapshot."""

    def __init__(self, config):
        data = json.loads(config.read_text(encoding="utf-8"))
        path = Path(data["database"])
        self.path = (config.parent / path).resolve()
        self.tables = data["tables"]
        require(type(self.tables) is dict and bool(self.tables), "INVALID_ADAPTER", config.name)
        for path, spec in self.tables.items():
            checked_path(path)
            columns, key = spec["columns"], spec["key"]
            require(isinstance(spec["table"], str) and bool(spec["table"]) and
                    type(columns) is list and bool(columns) and
                    all(type(column) is str and column and "\x00" not in column for column in columns) and
                    len(set(columns)) == len(columns) and type(key) is list and bool(key) and
                    all(column in columns for column in key) and len(set(key)) == len(key) and
                    Path(path).suffix.lower() == ".csv", "INVALID_ADAPTER", path)

    @contextmanager
    def snapshot(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")

            @contextmanager
            def opener(path):
                require(path in self.tables, "SOURCE_NOT_ALLOWED", path)
                spec = self.tables[path]
                binding = db.execute("SELECT type,sql FROM sqlite_schema WHERE name=?", (spec["table"],)).fetchone()
                require(binding is not None and binding[0] == "table" and
                        binding[1].upper().startswith("CREATE TABLE"), "SOURCE_NOT_ALLOWED", path)
                columns, keys = spec["columns"], spec["key"]
                export = ",".join(map(quoted, columns))
                order = ",".join(quoted(key) + " COLLATE BINARY" for key in keys)
                query = f"SELECT {export} FROM {quoted(spec['table'])} ORDER BY {order}"
                positions = [columns.index(key) for key in keys]
                output = BytesIO()
                line = StringIO(newline="")
                writer = csv.writer(line, lineterminator="\r\n")

                def write(row):
                    writer.writerow(row)
                    content = line.getvalue().encode("utf-8")
                    require(output.tell() + len(content) <= MAX_FILE, "SOURCE_LIMIT", path)
                    output.write(content)
                    line.seek(0)
                    line.truncate()

                try:
                    write(columns)
                    previous = None
                    for row in db.execute(query):
                        require(all(type(value) in (str, int) for value in row),
                                "UNSUPPORTED_DB_VALUE", path)
                        key = tuple(row[index] for index in positions)
                        require(key != previous, "DUPLICATE_DB_KEY", path)
                        write(row)
                        previous = key
                    output.seek(0)
                    yield output
                finally:
                    output.close()

            yield opener


class SourceAdapters:
    def __init__(self, folders=(), databases=(), *, registry=None):
        self.adapters = {}
        for kind, definitions in (("folder", folders), ("sqlite", databases)):
            for definition in definitions:
                alias, separator, path = definition.partition("=")
                require(bool(separator and path and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", alias))
                        and alias not in self.adapters, "INVALID_ADAPTER", alias)
                adapter = LocalFiles(path) if kind == "folder" else SQLiteFiles(Path(path))
                if kind == "sqlite":
                    require(adapter.path != registry, "REGISTRY_IS_NOT_A_SOURCE", alias)
                self.adapters[alias] = (kind, adapter)

    def list(self):
        return [{"id": alias, "kind": kind} for alias, (kind, _) in sorted(self.adapters.items())]

    @contextmanager
    def open(self, alias):
        require(isinstance(alias, str) and alias in self.adapters, "ADAPTER_NOT_ALLOWED", "adapter")
        kind, adapter = self.adapters[alias]
        if kind == "folder":
            yield kind, adapter.open
        else:
            with adapter.snapshot() as opener:
                yield kind, opener
