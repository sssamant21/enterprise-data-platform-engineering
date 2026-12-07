"""Two independent SQLite databases and one synthetic catalog item."""
import sqlite3
import unittest


UPSERT = """
    INSERT INTO item VALUES (?, ?, ?)
    ON CONFLICT(sku) DO UPDATE SET rev=excluded.rev, title=excluded.title
    WHERE excluded.rev > item.rev
"""


class Catalog(unittest.TestCase):
    def setUp(self):
        self.source, self.index = [sqlite3.connect(":memory:") for _ in range(2)]
        for db in (self.source, self.index):
            self.addCleanup(db.close)
            db.execute("CREATE TABLE item(sku TEXT PRIMARY KEY, rev INTEGER, title TEXT)")
        self.source.execute("CREATE TABLE events(rev INTEGER PRIMARY KEY, title TEXT)")
        self.edit(1, "Pump")

    def edit(self, rev, title, fail=False):
        with self.source:
            if not self.source.execute(UPSERT, ("A7", rev, title)).rowcount:
                raise ValueError("stale edit")
            if fail:
                raise RuntimeError("before outbox insert")
            self.source.execute("INSERT INTO events VALUES (?,?)", (rev, title))

    def deliver(self, rev):
        event = self.source.execute("SELECT rev,title FROM events WHERE rev=?", (rev,)).fetchone()
        with self.index:
            return self.index.execute(UPSERT, ("A7", *event)).rowcount

    def state(self, db):
        return db.execute("SELECT rev,title FROM item WHERE sku='A7'").fetchone()

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            self.edit(2, "Blue pump", fail=True)
        self.assertEqual(self.state(self.source), (1, "Pump"))
        self.assertEqual(self.source.execute("SELECT rev FROM events").fetchall(), [(1,)])

    def test_lag_and_repair(self):
        self.deliver(1)
        self.edit(2, "Blue pump")
        self.assertNotEqual(self.state(self.source), self.state(self.index))
        self.deliver(2)
        self.assertEqual(self.state(self.source), self.state(self.index))

    def test_duplicate(self):
        self.assertEqual(self.deliver(1), 1)
        self.assertEqual(self.deliver(1), 0)

    def test_out_of_order(self):
        self.edit(2, "Blue pump")
        self.deliver(2)
        self.assertEqual(self.deliver(1), 0)
        self.assertEqual(self.state(self.index), (2, "Blue pump"))

    def test_withdrawal(self):
        self.edit(2, None)
        self.deliver(2)
        self.deliver(1)
        self.assertEqual(self.state(self.index), (2, None))

    def test_stale_source(self):
        with self.assertRaises(ValueError):
            self.edit(1, "Conflicting name")
        self.assertEqual(self.state(self.source), (1, "Pump"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
