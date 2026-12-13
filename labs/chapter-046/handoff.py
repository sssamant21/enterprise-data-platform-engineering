"""Synthetic snapshot plus ordered changes, with opaque checkpoint labels."""
import sqlite3
import unittest


def deliver(db, previous, token, sku, units, interrupt=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT token FROM checkpoint").fetchone()[0]
        if current == token:
            return "replay"
        if current != previous:
            raise ValueError("unexpected predecessor")
        db.execute("INSERT INTO stock VALUES (?,?) ON CONFLICT(sku) "
                   "DO UPDATE SET units=excluded.units", (sku, units))
        if interrupt:
            raise RuntimeError("before checkpoint")
        db.execute("UPDATE checkpoint SET token=?", (token,))
    return "applied"


class Handoff(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE stock(sku TEXT PRIMARY KEY, units INTEGER);
            CREATE TABLE checkpoint(token TEXT);
        """)
        with self.db:
            self.db.executemany("INSERT INTO stock VALUES (?,?)", [("A", 8), ("B", 3)])
            self.db.execute("INSERT INTO checkpoint VALUES ('snapshot')")

    def visible(self):
        return self.db.execute("SELECT sku,units FROM stock WHERE units IS NOT NULL "
                               "ORDER BY sku").fetchall()

    def test_handoff(self):
        deliver(self.db, "snapshot", "z", "A", 5)
        deliver(self.db, "z", "b", "B", None)
        deliver(self.db, "b", "x", "C", 0)
        self.assertEqual(self.visible(), [("A", 5), ("C", 0)])

    def test_duplicate(self):
        deliver(self.db, "snapshot", "z", "A", 5)
        self.assertEqual(deliver(self.db, "snapshot", "z", "A", 5), "replay")

    def test_gap(self):
        with self.assertRaises(ValueError):
            deliver(self.db, "z", "b", "B", None)
        self.assertEqual(self.visible(), [("A", 8), ("B", 3)])

    def test_recovery(self):
        with self.assertRaises(RuntimeError):
            deliver(self.db, "snapshot", "z", "A", 5, True)
        self.assertEqual(self.visible(), [("A", 8), ("B", 3)])
        self.assertEqual(deliver(self.db, "snapshot", "z", "A", 5), "applied")


if __name__ == "__main__":
    unittest.main(verbosity=2)
