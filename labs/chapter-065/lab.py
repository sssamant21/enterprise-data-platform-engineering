"""Synthetic warehouse offers. All prices are integer USD cents."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

ROWS = [
    (1, "A", "North", 1000, 2),
    (2, "A", "North", 1200, 3),
    (3, "A", "North", 1200, 1),
    (4, "A", "South", 1100, 4),
    (5, "A", "South", 1500, 8),
    (6, "A", "West", 1050, 0),
    (7, "B", "East", 1000, 7),
    (8, "A", "South", 999, 5),
]
BASE = """
    WITH eligible AS (
        SELECT * FROM offers
        WHERE tenant = :tenant AND units > 0
          AND cents >= :low AND cents < :high
    )
"""


def browse(db, tenant, zone, after=None):
    params = dict(tenant=tenant, low=1000, high=1500, zone=zone)
    with db:
        db.execute("BEGIN")
        facets = db.execute(BASE + """
            SELECT zone, count(*) FROM eligible GROUP BY zone ORDER BY zone
        """, params).fetchall()
        summary = db.execute(BASE + """
            SELECT count(*), coalesce(sum(units), 0) FROM eligible WHERE zone = :zone
        """, params).fetchone()
        cursor = ""
        if after is not None:
            params["price"], params["key"] = after
            cursor = " AND (cents, id) > (:price, :key)"
        page = db.execute(BASE + """
            SELECT cents, id FROM eligible WHERE zone = :zone
        """ + cursor + " ORDER BY cents, id LIMIT 2", params).fetchall()
    return facets, summary, page


class BrowseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "offers.db"
        self.db = sqlite3.connect(path)
        self.addCleanup(self.db.close)
        self.assertEqual(self.db.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        self.db.execute("""
            CREATE TABLE offers(
                id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, zone TEXT NOT NULL,
                cents INTEGER NOT NULL, units INTEGER NOT NULL
            ) STRICT
        """)
        with self.db:
            self.db.executemany("INSERT INTO offers VALUES (?, ?, ?, ?, ?)", ROWS)
        self.writer = sqlite3.connect(path)
        self.addCleanup(self.writer.close)

    def test_scope_and_units(self):
        facets, summary, page = browse(self.db, "A", "North")
        self.assertEqual(facets, [("North", 3), ("South", 1)])
        self.assertEqual(summary, (3, 6))
        self.assertEqual(page, [(1000, 1), (1200, 2)])

    def test_price_tie(self):
        facets, summary, page = browse(self.db, "A", "North")
        second = browse(self.db, "A", "North", page[-1])
        self.assertEqual(second, (facets, summary, [(1200, 3)]))
        self.assertEqual(browse(self.db, "A", "North", (1200, 3))[2], [])

    def test_tenant_scope(self):
        self.assertEqual(browse(self.db, "B", "East"),
                         ([("East", 1)], (1, 7), [(1000, 7)]))

    def test_no_stock(self):
        facets, summary, page = browse(self.db, "A", "West")
        self.assertEqual((summary, page), ((0, 0), []))
        self.assertEqual(facets, [("North", 3), ("South", 1)])

    def test_range_edges(self):
        self.assertEqual(browse(self.db, "A", "South")[2], [(1100, 4)])

    def test_snapshot_and_restart(self):
        self.db.execute("BEGIN")
        first = self.db.execute(BASE + "SELECT count(*) FROM eligible",
                                dict(tenant="A", low=1000, high=1500)).fetchone()
        with self.writer:
            self.writer.execute("UPDATE offers SET units = 0 WHERE id = 3")
        self.assertEqual(first, (4,))
        self.assertEqual(self.db.execute("SELECT units FROM offers WHERE id = 3").fetchone(), (1,))
        self.db.rollback()
        self.assertEqual(browse(self.db, "A", "North")[1], (2, 5))


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
