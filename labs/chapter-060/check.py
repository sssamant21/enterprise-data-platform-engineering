"""Offline checks of shared SQL fragments only. PostgreSQL runs lab.sql."""
import sqlite3
import unittest
from pathlib import Path

SQL = Path(__file__).with_name("lab.sql").read_text(encoding="utf-8")


def statement(prefix):
    start = SQL.index(prefix)
    return SQL[start:SQL.index(";", start) + 1]


class FragmentTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA foreign_keys = ON")
        for table in ("stock", "requests", "outbox"):
            self.db.execute(statement("CREATE TEMP TABLE " + table))
        self.db.execute(statement("INSERT INTO stock"))
        self.db.commit()

    def test_guard(self):
        update = statement("UPDATE stock SET").replace("p_qty", ":qty").replace("p_sku", ":sku")
        self.assertEqual(self.db.execute(update, {"qty": 4, "sku": "S"}).rowcount, 1)
        self.assertEqual(self.db.execute(update, {"qty": 3, "sku": "S"}).rowcount, 0)
        self.assertEqual(self.db.execute("SELECT units FROM stock").fetchone(), (1,))

    def test_claim_once(self):
        claim = statement("INSERT INTO requests").replace("p_token", "?")
        claim = claim.replace("p_sku", "?").replace("p_qty", "?")
        self.assertEqual(self.db.execute(claim, ("R1", "S", 4)).rowcount, 1)
        self.assertEqual(self.db.execute(claim, ("R1", "S", 4)).rowcount, 0)

    def test_invalid_quantity(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO requests VALUES ('R1', 'S', 0, 'pending')")

    def test_orphan_event(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO outbox VALUES ('missing', 'reserved')")


if __name__ == "__main__":
    print("Offline SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
