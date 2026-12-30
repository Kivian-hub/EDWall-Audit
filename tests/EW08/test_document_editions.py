"""Replay immutable editions across a batch boundary, without a query per row."""
from contextlib import closing
import sqlite3

import pytest

from tectum.audit import document_links as links


def test_replay_and_conflict_in_later_batch():
    rows = [dict(document=str(i), revision="", sha256="a" * 64, publication="P",
                 at="2026-12-30", author="A", number="N") for i in range(805)]
    with closing(sqlite3.connect(":memory:")) as db:
        links.initialize(db)
        with db:
            links.add_editions(db, rows)
        statements = []
        db.set_trace_callback(statements.append)
        with db:
            links.add_editions(db, [dict(reversed(item.items())) for item in rows])
        db.set_trace_callback(None)
        assert sum(sql.startswith("SELECT") for sql in statements) <= 3
        assert not any(sql.startswith(("UPDATE", "INSERT", "DELETE")) for sql in statements)
        conflict = [dict(rows[0], revision="new"), *rows[1:-1], dict(rows[-1], author="B")]
        with pytest.raises(ValueError, match="INVALID_DOCUMENT_LINKS"), db:
            links.add_editions(db, conflict)
        assert links.editions(db) == rows


@pytest.mark.parametrize("sequence", ["0", "01", "1000000000", "a", 1])
def test_invalid_publication_order(sequence):
    row = dict(document="D", revision="", sha256="a" * 64, publication="P",
               at="2026-12-30", author="A", number="N", sequence=sequence)
    with pytest.raises(ValueError, match="INVALID_DOCUMENT_LINKS"):
        links.validate_editions([row])
