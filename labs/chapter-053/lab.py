"""Two independent SQLite sessions, ordered explicitly for reproducibility."""
import sqlite3
import tempfile
import unittest
from pathlib import Path


def available(db):
    return db.execute("SELECT units FROM stock WHERE sku = 'S'").fetchone()[0]


def reserve(db, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("quantity must be a positive integer")
    result = db.execute("""
        UPDATE stock SET units = units - ?
        WHERE sku = 'S' AND units >= ?
    """, (quantity, quantity))
    return result.rowcount == 1


class InventoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "stock.db"
        self.a = sqlite3.connect(path, isolation_level=None, timeout=0)
        self.addCleanup(self.a.close)
        self.assertEqual(self.a.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        self.a.executescript("""
            CREATE TABLE stock (
                sku TEXT PRIMARY KEY,
                units INTEGER NOT NULL CHECK (units >= 0)
            ) STRICT;
            INSERT INTO stock VALUES ('S', 5);
        """)
        self.b = sqlite3.connect(path, isolation_level=None, timeout=0)
        self.addCleanup(self.b.close)

    def test_uncommitted_change_and_rollback(self):
        self.a.execute("BEGIN IMMEDIATE")
        self.assertTrue(reserve(self.a, 4))
        self.assertEqual((available(self.a), available(self.b)), (1, 5))
        self.a.execute("ROLLBACK")
        self.assertEqual((available(self.a), available(self.b)), (5, 5))

    def test_snapshot_restart(self):
        self.a.execute("BEGIN")
        self.assertEqual(available(self.a), 5)
        self.assertTrue(reserve(self.b, 4))
        self.assertEqual((available(self.a), available(self.b)), (5, 1))
        with self.assertRaises(sqlite3.OperationalError) as error:
            reserve(self.a, 3)
        self.assertEqual(error.exception.sqlite_errorname, "SQLITE_BUSY_SNAPSHOT")
        self.a.execute("ROLLBACK")
        self.a.execute("BEGIN IMMEDIATE")
        self.assertFalse(reserve(self.a, 3))
        self.a.execute("COMMIT")
        self.assertEqual(available(self.b), 1)

    def test_writer_contention(self):
        self.a.execute("BEGIN IMMEDIATE")
        with self.assertRaises(sqlite3.OperationalError) as error:
            self.b.execute("BEGIN IMMEDIATE")
        self.assertEqual(error.exception.sqlite_errorname, "SQLITE_BUSY")
        self.a.execute("COMMIT")
        self.b.execute("BEGIN IMMEDIATE")
        self.assertTrue(reserve(self.b, 5))
        self.b.execute("COMMIT")
        self.assertEqual(available(self.a), 0)

    def test_stale_absolute_write_loses_reservation(self):
        old = available(self.a)
        self.assertTrue(reserve(self.b, 4))
        self.a.execute("UPDATE stock SET units = ? WHERE sku = 'S'", (old - 3,))
        self.assertEqual(available(self.b), 2)  # Deliberately incorrect business result.

    def test_invalid_quantity(self):
        for quantity in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                reserve(self.a, quantity)
        self.assertEqual(available(self.b), 5)


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
