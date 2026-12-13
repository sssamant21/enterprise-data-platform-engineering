"""Exercise document reads and conditional updates in SQLite JSON."""
import json
import sqlite3
import unittest


class Orders(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE orders(tenant TEXT, id TEXT, body TEXT NOT NULL CHECK(json_valid(body)),
                                PRIMARY KEY(tenant,id));
            CREATE INDEX by_status ON orders(tenant,json_extract(body,'$.status'));
        """)
        order = {"status": "open", "revision": 1, "lines": [
            {"sku": "A7", "pieces": 2, "price_cents": 350},
            {"sku": "B8", "pieces": 1, "price_cents": 200}]}
        for tenant in ("west", "east"):
            self.db.execute("INSERT INTO orders VALUES (?,?,?)", (tenant, "17", json.dumps(order)))
        self.db.commit()

    def ship(self, tenant, revision):
        with self.db:
            result = self.db.execute("""
                UPDATE orders SET body=json_set(body,'$.status','shipped','$.revision',?)
                WHERE tenant=? AND id='17' AND json_extract(body,'$.revision')=?
                  AND json_extract(body,'$.status')='open'
            """, (revision + 1, tenant, revision))
        return result.rowcount

    def test_total(self):
        total = self.db.execute("""
            SELECT sum(json_extract(line.value,'$.pieces')*json_extract(line.value,'$.price_cents'))
            FROM orders,json_each(body,'$.lines') AS line WHERE tenant='west' AND orders.id='17'
        """).fetchone()[0]
        self.assertEqual(total, 900)

    def test_stale_editor(self):
        self.assertEqual(self.ship("west", 1), 1)
        self.assertEqual(self.ship("west", 1), 0)
        self.assertEqual(self.db.execute("""
            SELECT json_extract(body,'$.revision') FROM orders WHERE tenant='west'
        """).fetchone()[0], 2)

    def test_tenant_scope(self):
        self.ship("west", 1)
        self.assertEqual(self.db.execute("""
            SELECT id FROM orders WHERE tenant='east' AND json_extract(body,'$.status')='open'
        """).fetchall(), [("17",)])

    def test_invalid_json(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO orders VALUES ('west','18','broken')")

    def test_absent_and_null(self):
        kinds = self.db.execute("""SELECT json_type('{}','$.dock'),
                                    json_type('{"dock":null}','$.dock')""").fetchone()
        self.assertEqual(kinds, (None, "null"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
