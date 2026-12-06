"""Synthetic catalog. Run with Python and SQLite FTS5."""
import sqlite3
import unittest


class Search(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, tenant, sku, title, rev)")
        self.db.executemany("INSERT INTO item VALUES (?,?,?,?,1)", [
            (1, "north", "A-7", "blue pump"),
            (2, "north", "A7", "blue water pump"),
            (3, "south", "B4", "blue pump"),
            (4, "north", "C8", "pump stand"),
        ])
        self.db.execute("CREATE VIRTUAL TABLE idx USING fts5(title, rev UNINDEXED)")
        self.db.execute("INSERT INTO idx(rowid,title,rev) SELECT id,title,rev FROM item")

    def find(self, query):
        rows = self.db.execute("""
            SELECT item.id FROM idx JOIN item ON item.id=idx.rowid
            WHERE idx MATCH ? AND item.tenant=? AND item.rev=idx.rev
            ORDER BY bm25(idx), item.id LIMIT 2
        """, (query, "north"))
        return [row[0] for row in rows]

    def test_phrase(self):
        self.assertEqual(self.find('"blue pump"'), [1])

    def test_terms(self):
        self.assertEqual(self.find("blue AND pump"), [1, 2])

    def test_exact(self):
        rows = self.db.execute("SELECT id FROM item WHERE tenant=? AND sku=?",
                               ("north", "A-7"))
        self.assertEqual(rows.fetchall(), [(1,)])

    def test_revocation(self):
        self.db.execute("UPDATE item SET tenant='south' WHERE id=1")
        self.assertEqual(self.find('"blue pump"'), [])

    def test_refresh(self):
        self.db.execute("UPDATE item SET title='red pump', rev=2 WHERE id=1")
        self.assertEqual(self.find('"blue pump"'), [])
        self.assertEqual(self.find("red"), [])
        self.db.execute("UPDATE idx SET title=?, rev=? WHERE rowid=1",
                        self.db.execute("SELECT title,rev FROM item WHERE id=1").fetchone())
        self.assertEqual(self.find("red"), [1])

    def test_precision_recall(self):
        relevant = {1, 2}
        hits = self.find("pump")
        correct = len(set(hits) & relevant)
        self.assertEqual(hits, [1, 4])
        self.assertEqual((correct / 2, correct / len(relevant)), (0.5, 0.5))


if __name__ == "__main__":
    unittest.main(verbosity=2)
