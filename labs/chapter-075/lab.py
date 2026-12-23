"""Local model of a version fence and a disposable price entry."""
import sqlite3
import tempfile
import unittest
from itertools import permutations
from pathlib import Path

KEY = ("north", "A")


def invalidate(db, key, revision):
    with db:
        db.execute("""
            INSERT INTO fence VALUES (?, ?, ?)
            ON CONFLICT(tenant, sku) DO UPDATE SET rev = excluded.rev
            WHERE excluded.rev > fence.rev
        """, (*key, revision))
        db.execute("DELETE FROM price WHERE tenant=? AND sku=? AND rev < ?",
                   (*key, revision))


def fill(db, key, revision, cents):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT rev FROM fence WHERE tenant=? AND sku=?", key).fetchone()
        if row and revision < row[0]:
            return "stale"
        prior = db.execute("SELECT rev, cents FROM price WHERE tenant=? AND sku=?", key).fetchone()
        if prior and prior[0] == revision:
            if prior[1] != cents:
                raise ValueError("conflicting price")
            return "duplicate"
        db.execute("""
            INSERT INTO fence VALUES (?, ?, ?)
            ON CONFLICT(tenant, sku) DO UPDATE SET rev = excluded.rev
        """, (*key, revision))
        db.execute("""
            INSERT INTO price VALUES (?, ?, ?, ?)
            ON CONFLICT(tenant, sku) DO UPDATE SET rev=excluded.rev, cents=excluded.cents
        """, (*key, revision, cents))
    return "stored"


def read(db, key):
    return db.execute("SELECT rev, cents FROM price WHERE tenant=? AND sku=?", key).fetchone()


class FenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "cache.db"
        self.connect()
        self.db.executescript("""
            CREATE TABLE fence(tenant TEXT, sku TEXT, rev INTEGER NOT NULL CHECK(rev > 0),
                               PRIMARY KEY(tenant, sku)) STRICT;
            CREATE TABLE price(tenant TEXT, sku TEXT, rev INTEGER NOT NULL,
                               cents INTEGER NOT NULL CHECK(cents >= 0),
                               PRIMARY KEY(tenant, sku)) STRICT;
        """)

    def connect(self):
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def test_delayed_fill(self):
        fill(self.db, KEY, 7, 1200)
        invalidate(self.db, KEY, 8)
        self.assertIsNone(read(self.db, KEY))
        self.assertEqual(fill(self.db, KEY, 7, 1200), "stale")
        self.assertEqual(fill(self.db, KEY, 8, 1350), "stored")

    def test_all_orders(self):
        for sku, order in enumerate(permutations(("old", "event", "new"))):
            key = ("north", str(sku))
            for action in order:
                if action == "event":
                    invalidate(self.db, key, 8)
                elif action == "old":
                    fill(self.db, key, 7, 1200)
                else:
                    fill(self.db, key, 8, 1350)
            self.assertEqual(read(self.db, key), (8, 1350))

    def test_duplicate_and_conflict(self):
        fill(self.db, KEY, 8, 1350)
        invalidate(self.db, KEY, 8)
        self.assertEqual(fill(self.db, KEY, 8, 1350), "duplicate")
        with self.assertRaises(ValueError):
            fill(self.db, KEY, 8, 999)
        self.assertEqual(read(self.db, KEY), (8, 1350))

    def test_eviction_and_reopen(self):
        fill(self.db, KEY, 9, 1400)
        with self.db:
            self.db.execute("DELETE FROM price WHERE tenant=? AND sku=?", KEY)
        self.db.close()
        self.connect()
        invalidate(self.db, KEY, 8)
        self.assertEqual(fill(self.db, KEY, 8, 1350), "stale")
        self.assertIsNone(read(self.db, KEY))
        self.assertEqual(fill(self.db, KEY, 9, 1400), "stored")

    def test_failed_fill_rolls_back_fence(self):
        with self.assertRaises(sqlite3.IntegrityError):
            fill(self.db, KEY, 10, -1)
        self.assertEqual(fill(self.db, KEY, 9, 1400), "stored")

    def test_tenant_scope(self):
        invalidate(self.db, KEY, 8)
        other = ("south", "A")
        self.assertEqual(fill(self.db, other, 2, 900), "stored")
        self.assertEqual(read(self.db, other), (2, 900))


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
