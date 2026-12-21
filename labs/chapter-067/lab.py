"""Versioned full-image updates to a synthetic SQLite FTS5 projection."""
import sqlite3
import tempfile
import unittest
from itertools import permutations
from pathlib import Path


def apply(db, tenant, item, revision, title):
    """A null title is an explicit withdrawal. Caller supplies a fresh transaction."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("""
            INSERT INTO state(tenant, item, revision, title) VALUES (?, ?, ?, ?)
            ON CONFLICT(tenant, item) DO UPDATE
            SET revision = excluded.revision, title = excluded.title
            WHERE excluded.revision > state.revision
            RETURNING id
        """, (tenant, item, revision, title)).fetchone()
        if changed is None:
            current, stored = db.execute("""
                SELECT revision, title FROM state WHERE tenant = ? AND item = ?
            """, (tenant, item)).fetchone()
            if current > revision:
                return "stale"
            if stored != title:
                raise ValueError("conflicting revision")
            return "duplicate"
        row_id = changed[0]
        db.execute("DELETE FROM docs WHERE rowid = ?", (row_id,))
        if title is not None:
            db.execute("INSERT INTO docs(rowid, title) VALUES (?, ?)", (row_id, title))
    return "applied"


def search(db, tenant, term):
    return db.execute("""
        SELECT s.item, s.revision FROM docs JOIN state s ON s.id = docs.rowid
        WHERE docs MATCH ? AND s.tenant = ? AND s.title IS NOT NULL ORDER BY s.item
    """, (term, tenant)).fetchall()


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "catalog.db"
        self.connect()
        self.db.executescript("""
            CREATE TABLE state(
                id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, item INTEGER NOT NULL,
                revision INTEGER NOT NULL CHECK(revision > 0),
                title TEXT CHECK(title IS NULL OR length(title) > 0),
                UNIQUE(tenant, item)
            ) STRICT;
            CREATE VIRTUAL TABLE docs USING fts5(title);
        """)

    def connect(self):
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def test_replacement_and_delay(self):
        apply(self.db, "A", 7, 1, "pump")
        apply(self.db, "A", 7, 3, "valve")
        self.assertEqual(apply(self.db, "A", 7, 2, "motor"), "stale")
        self.assertEqual(search(self.db, "A", "pump OR motor"), [])
        self.assertEqual(search(self.db, "A", "valve"), [(7, 3)])

    def test_duplicate_and_conflict(self):
        apply(self.db, "A", 7, 3, "valve")
        self.assertEqual(apply(self.db, "A", 7, 3, "valve"), "duplicate")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            apply(self.db, "A", 7, 3, None)
        self.assertEqual(search(self.db, "A", "valve"), [(7, 3)])

    def test_withdrawal_survives_reopen(self):
        apply(self.db, "A", 7, 3, "valve")
        apply(self.db, "A", 7, 4, None)
        self.db.close()
        self.connect()
        self.assertEqual(apply(self.db, "A", 7, 3, "valve"), "stale")
        self.assertEqual(self.db.execute("SELECT count(*) FROM docs").fetchone(), (0,))
        apply(self.db, "A", 7, 5, "pump")
        self.assertEqual(search(self.db, "A", "pump"), [(7, 5)])

    def test_all_delivery_orders(self):
        events = [(1, "pump"), (2, "motor"), (3, None)]
        for item, order in enumerate(permutations(events), start=1):
            for revision, title in order:
                apply(self.db, "A", item, revision, title)
        self.assertEqual(self.db.execute("SELECT count(*) FROM state WHERE revision = 3 AND title IS NULL").fetchone(), (6,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM docs").fetchone(), (0,))

    def test_tenant_scope(self):
        apply(self.db, "A", 7, 4, None)
        apply(self.db, "B", 7, 1, "pump")
        self.assertEqual(search(self.db, "A", "pump"), [])
        self.assertEqual(search(self.db, "B", "pump"), [(7, 1)])

    def test_index_failure_rolls_back_version(self):
        apply(self.db, "A", 7, 1, "pump")
        self.db.set_authorizer(lambda action, table, *_: sqlite3.SQLITE_DENY
                               if action == sqlite3.SQLITE_DELETE and table == "docs"
                               else sqlite3.SQLITE_OK)
        with self.assertRaises(sqlite3.DatabaseError):
            apply(self.db, "A", 7, 2, "valve")
        self.db.set_authorizer(None)
        self.assertEqual(search(self.db, "A", "pump"), [(7, 1)])
        self.assertEqual(apply(self.db, "A", 7, 2, "valve"), "applied")


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
