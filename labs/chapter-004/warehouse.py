"""Synthetic order fulfillment, Python standard library only."""
import sqlite3
import unittest
from contextlib import closing


def warehouse():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE stock(sku TEXT PRIMARY KEY, units INTEGER NOT NULL CHECK(units >= 0));
        CREATE TABLE shipment(id TEXT PRIMARY KEY, sku TEXT NOT NULL, units INTEGER NOT NULL);
        INSERT INTO stock VALUES ('A', 10), ('B', 8);
    """)
    return db


def ship(db, shipment_id, sku, units):
    if type(units) is not int or units <= 0:
        raise ValueError("positive whole units required")
    with db:
        moved = db.execute("UPDATE stock SET units=units-? WHERE sku=? AND units>=?",
                           (units, sku, units))
        if moved.rowcount != 1:
            raise ValueError("unknown SKU or insufficient stock")
        db.execute("INSERT INTO shipment VALUES (?, ?, ?)", (shipment_id, sku, units))


def available(db, sku):
    return db.execute("SELECT units FROM stock WHERE sku=?", (sku,)).fetchone()[0]


def shipped_by_sku(db):
    return db.execute("SELECT sku, SUM(units) FROM shipment GROUP BY sku ORDER BY sku").fetchall()


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.db = warehouse()
        self.addCleanup(self.db.close)

    def test_lookup_and_report(self):
        ship(self.db, "S1", "A", 3)
        ship(self.db, "S2", "A", 2)
        self.assertEqual(available(self.db, "A"), 5)
        self.assertEqual(shipped_by_sku(self.db), [("A", 5)])

    def test_duplicate_rolls_back_decrement(self):
        ship(self.db, "S1", "A", 3)
        with self.assertRaises(sqlite3.IntegrityError):
            ship(self.db, "S1", "A", 3)
        self.assertEqual(available(self.db, "A"), 7)
        self.assertEqual(shipped_by_sku(self.db), [("A", 3)])

    def test_shortage_is_atomic(self):
        with self.assertRaises(ValueError):
            ship(self.db, "S1", "B", 9)
        self.assertEqual(available(self.db, "B"), 8)
        self.assertEqual(shipped_by_sku(self.db), [])

    def test_invalid_quantity(self):
        for value in [0, -1, 0.5, True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                ship(self.db, "S1", "A", value)
        self.assertEqual(available(self.db, "A"), 10)


if __name__ == "__main__":
    with closing(warehouse()) as db:
        for args in [("S1", "A", 3), ("S2", "B", 2), ("S3", "A", 1)]:
            ship(db, *args)
        print("Available A:", available(db, "A"))
        print("Shipped:", shipped_by_sku(db))
