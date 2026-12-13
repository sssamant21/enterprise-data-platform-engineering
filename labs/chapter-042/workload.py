"""Compare a full-order read and a bounded dispatch projection."""
import json
import sqlite3
import unittest


def card(body):
    return body["state"], body["due"], sum(line["units"] for line in body["lines"])


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE orders(tenant TEXT, id TEXT, body TEXT, PRIMARY KEY(tenant,id));
            CREATE TABLE cards(tenant TEXT, id TEXT, state TEXT, due INTEGER, units INTEGER,
                               PRIMARY KEY(tenant,id));
            CREATE INDEX dispatch_queue ON cards(tenant,state,due,id);
        """)
        for tenant, key, due in [("west","B",8), ("west","A",8), ("west","C",9),
                                 ("east","A",7)]:
            self.save(tenant, key, {"state": "open", "due": due, "lines": [{"units": 3}]})

    def save(self, tenant, key, body, interrupt=False):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO orders VALUES (?,?,?)",
                            (tenant, key, json.dumps(body)))
            if interrupt:
                raise RuntimeError("before projection")
            self.db.execute("INSERT OR REPLACE INTO cards VALUES (?,?,?,?,?)",
                            (tenant, key, *card(body)))

    def queue(self):
        return self.db.execute("""
            SELECT id,due,units FROM cards WHERE tenant='west' AND state='open'
            ORDER BY due,id LIMIT 2
        """).fetchall()

    def reference(self):
        rows = []
        for key, raw in self.db.execute("SELECT id,body FROM orders WHERE tenant='west'"):
            state, due, units = card(json.loads(raw))
            if state == "open":
                rows.append((key, due, units))
        return sorted(rows, key=lambda row: (row[1], row[0]))[:2]

    def test_queue(self):
        self.assertEqual(self.queue(), [("A", 8, 3), ("B", 8, 3)])
        self.assertEqual(self.queue(), self.reference())

    def test_close(self):
        self.save("west", "A", {"state": "closed", "due": 8, "lines": [{"units": 3}]})
        self.assertEqual(self.queue(), [("B", 8, 3), ("C", 9, 3)])

    def test_line_change(self):
        self.save("west", "B", {"state": "open", "due": 7, "lines": [{"units": 3}, {"units": 2}]})
        self.assertEqual(self.queue()[0], ("B", 7, 5))
        self.assertEqual(self.queue(), self.reference())

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            self.save("west", "A", {"state": "closed", "due": 8, "lines": []}, True)
        self.assertEqual(self.queue(), self.reference())
        self.assertEqual(self.queue()[0], ("A", 8, 3))


if __name__ == "__main__":
    unittest.main(verbosity=2)
