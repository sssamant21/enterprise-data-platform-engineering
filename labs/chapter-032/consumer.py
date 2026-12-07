"""Synthetic scan stream. Times are seconds after midnight UTC."""
import sqlite3
import unittest


def consume(db, source, event_id, second, units, fail=False):
    if not source or not event_id or type(second) is not int or not 0 <= second < 86400:
        raise ValueError("identity or time")
    if type(units) is not int or units <= 0:
        raise ValueError("units")
    start = second // 300 * 300
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT second,units FROM inbox WHERE source=? AND id=?",
                         (source, event_id)).fetchone()
        if old:
            if old != (second, units):
                raise ValueError("identity conflict")
            return "duplicate"
        db.execute("INSERT INTO inbox VALUES (?,?,?,?)", (source, event_id, second, units))
        if fail:
            raise RuntimeError("before aggregate")
        db.execute("""
            INSERT INTO totals VALUES (?, ?, 1)
            ON CONFLICT(start) DO UPDATE SET units=totals.units+excluded.units,
                                            revision=totals.revision+1
        """, (start, units))
    return "applied"


class Stream(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE inbox(source TEXT, id TEXT, second INTEGER, units INTEGER,
                               PRIMARY KEY(source,id));
            CREATE TABLE totals(start INTEGER PRIMARY KEY, units INTEGER, revision INTEGER);
        """)

    def rows(self):
        return self.db.execute("SELECT * FROM totals ORDER BY start").fetchall()

    def test_boundary_and_late(self):
        consume(self.db, "west", "A", 299, 3)
        consume(self.db, "west", "B", 300, 5)
        consume(self.db, "west", "C", 240, 2)
        self.assertEqual(self.rows(), [(0, 5, 2), (300, 5, 1)])

    def test_lost_ack(self):
        event = ("west", "A", 299, 3)
        self.assertEqual(consume(self.db, *event), "applied")
        self.assertEqual(consume(self.db, *event), "duplicate")
        self.assertEqual(self.rows(), [(0, 3, 1)])

    def test_sources(self):
        for source in ("west", "east"):
            consume(self.db, source, "A", 299, 3)
        self.assertEqual(self.rows(), [(0, 6, 2)])

    def test_conflict(self):
        consume(self.db, "west", "A", 299, 3)
        with self.assertRaisesRegex(ValueError, "identity conflict"):
            consume(self.db, "west", "A", 299, 4)
        self.assertEqual(self.rows(), [(0, 3, 1)])

    def test_recovery(self):
        with self.assertRaises(RuntimeError):
            consume(self.db, "west", "A", 299, 3, fail=True)
        self.assertEqual(self.rows(), [])
        self.assertEqual(consume(self.db, "west", "A", 299, 3), "applied")
        self.assertEqual(self.rows(), [(0, 3, 1)])

    def test_invalid(self):
        for second, units in ((-1, 3), (86400, 1), (0, True), (0, 0)):
            with self.assertRaises(ValueError):
                consume(self.db, "west", "A", second, units)
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
