"""Synthetic service manuals in a disposable SQLite FTS5 index."""
import sqlite3
import unittest

MANUALS = [
    (1, "A", "Scanner reset", "field procedure"),
    (2, "A", "Field procedure", "scanner reset"),
    (3, "A", "Scanner maintenance", "reset procedure"),
    (4, "B", "Scanner reset", "field procedure"),
    (5, "A", "Battery replacement", "field procedure"),
    (6, "A", "Cable inspection", "field procedure"),
    (7, "A", "Printer setup", "field procedure"),
    (8, "A", "Dock repair", "field procedure"),
]


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("""
            CREATE TABLE manuals(
                id INTEGER PRIMARY KEY, tenant TEXT NOT NULL,
                title TEXT NOT NULL, body TEXT NOT NULL
            ) STRICT
        """)
        with self.db:
            self.db.executemany("INSERT INTO manuals VALUES (?, ?, ?, ?)", MANUALS)
        self.db.execute("""
            CREATE VIRTUAL TABLE docs USING fts5(
                title, body, content='manuals', content_rowid='id', tokenize='unicode61'
            )
        """)
        self.rebuild()

    def rebuild(self):
        with self.db:
            self.db.execute("INSERT INTO docs(docs) VALUES('rebuild')")

    def search(self, expression, tenant="A", limit=10):
        rows = self.db.execute("""
            SELECT m.id FROM docs JOIN manuals AS m ON m.id = docs.rowid
            WHERE docs MATCH ? AND m.tenant = ?
            ORDER BY bm25(docs, 5.0, 1.0), m.id LIMIT ?
        """, (expression, tenant, limit))
        return [row[0] for row in rows]

    def test_conjunction(self):
        self.assertCountEqual(self.search("scanner AND reset"), [1, 2, 3])

    def test_phrase_and_ranking(self):
        self.assertEqual(self.search('"scanner reset"'), [1, 2])

    def test_scope_before_limit(self):
        self.assertEqual(self.search('"scanner reset"', "B", 1), [4])
        self.assertEqual(self.search('"scanner reset"', "C", 1), [])

    def test_missing_term(self):
        self.assertEqual(self.search("scanner AND turbine"), [])

    def test_revoked_access(self):
        with self.db:
            self.db.execute("UPDATE manuals SET tenant = 'B' WHERE id = 1")
        self.assertEqual(self.search('"scanner reset"'), [2])

    def test_stale_index_and_recovery(self):
        with self.db:
            self.db.execute("UPDATE manuals SET title = 'Scanner restart' WHERE id = 1")
        self.assertEqual(self.search('"scanner reset"'), [1, 2])
        self.assertEqual(self.search('"scanner restart"'), [])
        self.rebuild()
        self.assertEqual(self.search('"scanner reset"'), [2])
        self.assertEqual(self.search('"scanner restart"'), [1])


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
