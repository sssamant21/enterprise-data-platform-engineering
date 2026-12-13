"""Synthetic tariff history. Effective days and publication sequences are integers."""
import sqlite3
import unittest


def price(db, tenant, day, cutoff):
    row = db.execute("""
        SELECT cents FROM tariff WHERE tenant=? AND sku='A7'
          AND effective<=? AND published<=?
        ORDER BY effective DESC,published DESC LIMIT 1
    """, (tenant, day, cutoff)).fetchone()
    return None if row is None else row[0]


class History(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE tariff(tenant TEXT,sku TEXT,effective INTEGER,published INTEGER,
                                cents INTEGER NOT NULL CHECK(cents>=0),
                                PRIMARY KEY(tenant,sku,effective,published));
            INSERT INTO tariff VALUES ('west','A7',1,1,800), ('west','A7',10,2,950),
                                     ('west','A7',1,3,850), ('east','A7',1,1,700);
        """)

    def test_as_reported(self):
        self.assertEqual(price(self.db, "west", 7, 2), 800)

    def test_corrected(self):
        self.assertEqual(price(self.db, "west", 7, 3), 850)

    def test_later_effective_boundary(self):
        self.assertEqual(price(self.db, "west", 9, 3), 850)
        self.assertEqual(price(self.db, "west", 10, 3), 950)

    def test_no_known_fact(self):
        self.assertIsNone(price(self.db, "west", 0, 3))
        self.assertIsNone(price(self.db, "west", 7, 0))

    def test_scope(self):
        self.assertEqual(price(self.db, "east", 7, 3), 700)

    def test_duplicate_position(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO tariff VALUES ('west','A7',1,3,999)")
        self.assertEqual(price(self.db, "west", 7, 3), 850)


if __name__ == "__main__":
    unittest.main(verbosity=2)
