"""Synthetic release acceptance tests using SQLite, in memory."""
import sqlite3
import unittest


class Releases(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE facts(line TEXT, rev INTEGER, day TEXT, cents INTEGER,
                               batch INTEGER, PRIMARY KEY(line,rev));
            CREATE TABLE published(batch INTEGER PRIMARY KEY);
            INSERT INTO facts VALUES ('A',1,'2026-11-30',1200,1),
                                     ('B',1,'2026-11-30',800,1),
                                     ('A',2,'2026-11-30',900,2),
                                     ('C',1,'2026-12-01',400,2);
            INSERT INTO published VALUES (1);
        """)

    def report(self, cutoff):
        return self.db.execute("""
            WITH ranked AS (
                SELECT day, cents, row_number() OVER
                  (PARTITION BY line ORDER BY rev DESC) AS position
                FROM facts JOIN published USING(batch) WHERE batch <= ?
            )
            SELECT day, count(*), sum(cents) FROM ranked
            WHERE position=1 GROUP BY day ORDER BY day
        """, (cutoff,)).fetchall()

    def test_staging_hidden(self):
        self.assertEqual(self.report(2), [("2026-11-30", 2, 2000)])

    def test_correction(self):
        self.db.execute("INSERT INTO published VALUES (2)")
        self.assertEqual(self.report(2), [("2026-11-30", 2, 1700),
                                          ("2026-12-01", 1, 400)])

    def test_pinned(self):
        before = self.report(1)
        self.db.execute("INSERT INTO published VALUES (2)")
        self.assertEqual(self.report(1), before)

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO facts VALUES ('A',2,'2026-11-30',900,2)")

    def test_failed_publish(self):
        with self.assertRaises(RuntimeError):
            with self.db:
                self.db.execute("INSERT INTO published VALUES (2)")
                raise RuntimeError("synthetic validation failure")
        self.assertEqual(self.report(2), [("2026-11-30", 2, 2000)])

    def test_day_change(self):
        self.db.executescript("""
            INSERT INTO published VALUES (2);
            INSERT INTO facts VALUES ('B',2,'2026-12-01',800,3);
            INSERT INTO published VALUES (3);
        """)
        self.assertEqual(self.report(3), [("2026-11-30", 1, 900),
                                          ("2026-12-01", 2, 1200)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
