"""Model a publisher consuming one immutable source snapshot at a time."""
import sqlite3
import unittest


def publish(db, target, snapshots, interrupt=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        base = db.execute("SELECT version FROM cursor").fetchone()[0]
        if target < base:
            raise ValueError("older snapshot")
        before, after = snapshots[base], snapshots[target]
        for sku in sorted(before.keys() | after.keys()):
            if before.get(sku) != after.get(sku):
                db.execute("INSERT INTO publication VALUES (?,?,?)",
                           (target, sku, after.get(sku)))
        if interrupt:
            raise RuntimeError("interrupted before checkpoint")
        db.execute("UPDATE cursor SET version=?", (target,))


class Publication(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE cursor(version INTEGER);
            INSERT INTO cursor VALUES (0);
            CREATE TABLE publication(version INTEGER, sku TEXT, units INTEGER,
                                     PRIMARY KEY(version,sku));
        """)
        self.snapshots = [{"A": 8}, {"A": 6, "B": 0}, {"A": 5}]

    def rows(self):
        return self.db.execute("SELECT * FROM publication ORDER BY version,sku").fetchall()

    def test_net_change(self):
        publish(self.db, 2, self.snapshots)
        self.assertEqual(self.rows(), [(2, "A", 5)])

    def test_two_intervals(self):
        publish(self.db, 1, self.snapshots)
        publish(self.db, 2, self.snapshots)
        self.assertEqual(self.rows(), [(1, "A", 6), (1, "B", 0),
                                      (2, "A", 5), (2, "B", None)])

    def test_retry(self):
        publish(self.db, 2, self.snapshots)
        publish(self.db, 2, self.snapshots)
        self.assertEqual(self.rows(), [(2, "A", 5)])

    def test_rollback_and_recovery(self):
        with self.assertRaises(RuntimeError):
            publish(self.db, 1, self.snapshots, True)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.db.execute("SELECT version FROM cursor").fetchone(), (0,))
        publish(self.db, 1, self.snapshots)
        self.assertEqual(len(self.rows()), 2)

    def test_older_snapshot(self):
        publish(self.db, 2, self.snapshots)
        with self.assertRaises(ValueError):
            publish(self.db, 1, self.snapshots)


if __name__ == "__main__":
    unittest.main(verbosity=2)
