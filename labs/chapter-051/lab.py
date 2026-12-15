"""Run with python lab.py. All monetary values are integer USD cents."""
import sqlite3
import unittest


class OrderLedger(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, account TEXT NOT NULL
            ) STRICT;
            CREATE TABLE lines (
                order_id INTEGER NOT NULL REFERENCES orders(id),
                line_no INTEGER NOT NULL CHECK (line_no > 0),
                qty INTEGER NOT NULL CHECK (qty > 0),
                unit_cents INTEGER NOT NULL CHECK (unit_cents >= 0),
                PRIMARY KEY (order_id, line_no)
            ) STRICT;
            INSERT INTO orders VALUES (10, 'A'), (20, 'A'), (30, 'B');
            INSERT INTO lines VALUES (10, 1, 2, 350), (10, 2, 1, 500);
        """)

    def test_order_totals_include_empty_orders(self):
        totals = self.db.execute("""
            SELECT o.id, COALESCE(SUM(l.qty * l.unit_cents), 0)
            FROM orders o LEFT JOIN lines l ON l.order_id = o.id
            GROUP BY o.id ORDER BY o.id
        """).fetchall()
        self.assertEqual(totals, [(10, 1200), (20, 0), (30, 0)])

    def test_join_changes_grain(self):
        counts = self.db.execute("""
            SELECT COUNT(*), COUNT(l.line_no), COUNT(DISTINCT o.id)
            FROM orders o LEFT JOIN lines l ON o.id = l.order_id
        """).fetchone()
        self.assertEqual(counts, (4, 2, 3))

    def test_missing_parent(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO lines VALUES (99, 1, 1, 50)")

    def test_failed_batch_rolls_back(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db:
                self.db.execute("INSERT INTO orders VALUES (40, 'C')")
                self.db.execute("INSERT INTO lines VALUES (40, 1, 1, 250)")
                self.db.execute("INSERT INTO lines VALUES (40, 1, 2, 250)")
        for table in ("orders", "lines"):
            key = "id" if table == "orders" else "order_id"
            rows = self.db.execute(f"SELECT count(*) FROM {table} WHERE {key} = 40")
            self.assertEqual(rows.fetchone(), (0,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
