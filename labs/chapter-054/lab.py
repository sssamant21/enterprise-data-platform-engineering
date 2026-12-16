"""Compare ordered inventory event queries on a deterministic SQLite fixture."""
import sqlite3
import unittest

QUERY = """
    SELECT id, tick, delta FROM events
    WHERE tenant = ? AND sku = ? AND tick >= ? AND tick < ?
    ORDER BY tick DESC, id DESC LIMIT 5
"""
KEY = (3, 7, 20, 80)
INDEX = "CREATE INDEX feed ON events(tenant, sku, tick DESC, id DESC, delta)"


def plan(db):
    return [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + QUERY, KEY)]


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("""
            CREATE TABLE events(
                id INTEGER PRIMARY KEY, tenant INTEGER NOT NULL,
                sku INTEGER NOT NULL, tick INTEGER NOT NULL, delta INTEGER NOT NULL
            ) STRICT
        """)
        rows = ((tenant, sku, tick, delta)
                for tenant in range(10) for sku in range(20)
                for tick in range(100) for delta in (-1, 2))
        with self.db:
            self.db.executemany("INSERT INTO events VALUES(NULL, ?, ?, ?, ?)", rows)

    def feed(self, key=KEY):
        return self.db.execute(QUERY, key).fetchall()

    def test_access_path(self):
        before = plan(self.db)
        expected = self.feed()
        self.db.execute(INDEX)
        self.db.execute("ANALYZE")
        after = plan(self.db)
        print("Before:", before, "After:", after, flush=True)
        self.assertEqual(self.feed(), expected)
        self.assertTrue(any("SCAN events" in detail for detail in before))
        self.assertTrue(any("TEMP B-TREE" in detail for detail in before))
        self.assertTrue(any("SEARCH events USING COVERING INDEX feed" in detail
                            for detail in after))
        self.assertFalse(any("TEMP B-TREE" in detail for detail in after))

    def test_tie_break_and_upper_bound(self):
        self.db.execute(INDEX)
        self.assertEqual(self.feed(), [(13560, 79, 2), (13559, 79, -1),
                                       (13558, 78, 2), (13557, 78, -1),
                                       (13556, 77, 2)])

    def test_lower_bound_and_empty_window(self):
        self.db.execute(INDEX)
        self.assertEqual(self.feed((3, 7, 20, 21)), [(13442, 20, 2), (13441, 20, -1)])
        self.assertEqual(self.feed((3, 7, 20, 20)), [])

    def test_rollback_restores_feed(self):
        self.db.execute(INDEX)
        original = self.feed()
        self.db.execute("INSERT INTO events VALUES(50000, 3, 7, 79, 9)")
        self.assertEqual(self.feed()[0], (50000, 79, 9))
        self.db.rollback()
        self.assertEqual(self.feed(), original)


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
