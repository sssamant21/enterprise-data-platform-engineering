"""Compare three access paths for the same synthetic dispatch query."""
import sqlite3
import unittest


QUERY = """SELECT id,due,units FROM orders WHERE tenant=? AND state=?
           ORDER BY due,id LIMIT 5"""


class Plans(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE orders(id INTEGER PRIMARY KEY,tenant,state,due,units)")
        self.rows = [(i, "west" if i % 4 else "east", "open" if i % 5 else "closed",
                      i % 13, i % 7 + 1) for i in range(1, 2001)]
        self.db.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", self.rows)

    def check(self, label):
        args = ("west", "open")
        plan = [r[3] for r in self.db.execute("EXPLAIN QUERY PLAN " + QUERY, args)]
        print(label, plan, flush=True)
        expected = sorted(((i, due, units) for i, tenant, state, due, units in self.rows
                           if (tenant, state) == args), key=lambda row: (row[1], row[0]))[:5]
        self.assertEqual(self.db.execute(QUERY, args).fetchall(), expected)

    def test_access_paths(self):
        self.check("baseline")
        self.db.execute("CREATE INDEX by_filter ON orders(tenant,state)")
        self.check("filter")
        self.db.execute("CREATE INDEX queue ON orders(tenant,state,due,id,units)")
        self.check("covering")

    def test_empty(self):
        self.assertEqual(self.db.execute(QUERY, ("south", "open")).fetchall(), [])

    def test_index_tracks_edits(self):
        self.db.execute("CREATE INDEX queue ON orders(tenant,state,due,id,units)")
        first = self.db.execute(QUERY, ("west", "open")).fetchone()[0]
        self.db.execute("UPDATE orders SET state='closed' WHERE id=?", (first,))
        self.assertNotIn(first, [r[0] for r in self.db.execute(QUERY, ("west", "open"))])


if __name__ == "__main__":
    unittest.main(verbosity=2)
