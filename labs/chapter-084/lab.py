"""Resolve a synthetic invoice snapshot against effective-dated accounts."""
import sqlite3
import unittest
from contextlib import closing

# Integer days since 2026-12-01 UTC. End day is exclusive.
VERSIONS = [(11, "P", "East", 0, 1), (12, "P", "West", 1, None),
            (21, "Q", "North", 0, None)]
LINES = [("A1", "P", 0, 1200), ("A2", "P", 0, 800),
         ("B1", "Q", 0, 3000), ("C1", "P", 1, -500)]

SCHEMA = """
CREATE TABLE account (
  sk INTEGER PRIMARY KEY, code TEXT NOT NULL, region TEXT NOT NULL,
  start_day INTEGER NOT NULL, end_day INTEGER,
  CHECK(end_day IS NULL OR start_day < end_day)
) STRICT;
CREATE TABLE incoming (
  line TEXT PRIMARY KEY, code TEXT NOT NULL, posted INTEGER NOT NULL,
  cents INTEGER NOT NULL
) STRICT;
CREATE TABLE fact (
  line TEXT PRIMARY KEY, account_sk INTEGER NOT NULL REFERENCES account(sk),
  posted INTEGER NOT NULL, cents INTEGER NOT NULL
) STRICT;
CREATE VIEW matches AS
SELECT i.line, i.posted, i.cents, a.sk
FROM incoming i LEFT JOIN account a
  ON i.code = a.code AND i.posted >= a.start_day
 AND (a.end_day IS NULL OR i.posted < a.end_day);
"""
REPORT = """
SELECT a.region, COUNT(*), SUM(f.cents)
FROM fact f JOIN account a ON f.account_sk = a.sk
GROUP BY a.region ORDER BY a.region
"""
WRONG = """
SELECT COUNT(*), SUM(i.cents)
FROM incoming i JOIN account a ON i.code = a.code
"""


def setup():
    db = sqlite3.connect(":memory:", autocommit=True)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    db.autocommit = False
    return db


def build(db, versions=VERSIONS, lines=LINES):
    # One fresh candidate database per snapshot.
    with db:
        db.executemany("INSERT INTO account VALUES (?,?,?,?,?)", versions)
        db.executemany("INSERT INTO incoming VALUES (?,?,?,?)", lines)
        overlap = db.execute("""
            SELECT a.sk, b.sk FROM account a JOIN account b
              ON a.code = b.code AND a.sk < b.sk
             AND (a.end_day IS NULL OR b.start_day < a.end_day)
             AND (b.end_day IS NULL OR a.start_day < b.end_day)
            LIMIT 1
        """).fetchone()
        if overlap:
            raise ValueError("overlap")
        bad = db.execute("""
            SELECT line FROM matches GROUP BY line HAVING COUNT(sk) <> 1
        """).fetchone()
        if bad:
            raise ValueError("unresolved line")
        db.execute("INSERT INTO fact SELECT line, sk, posted, cents FROM matches")
        if db.execute("SELECT COUNT(*), SUM(cents) FROM fact").fetchone() != (4, 4500):
            raise ValueError("snapshot controls")


class Model(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)

    def test_report(self):
        build(self.db)
        self.assertEqual(self.db.execute(REPORT).fetchall(),
                         [("East", 2, 2000), ("North", 1, 3000), ("West", 1, -500)])

    def test_fanout(self):
        build(self.db)
        self.assertEqual(self.db.execute(WRONG).fetchone(), (7, 6000))

    def test_boundary(self):
        build(self.db, lines=LINES[::-1])
        self.assertEqual(self.db.execute(
            "SELECT account_sk FROM fact WHERE line='C1'").fetchone(), (12,))

    def test_unused_overlap(self):
        with self.assertRaisesRegex(ValueError, "overlap"):
            build(self.db, VERSIONS + [(13, "P", "South", 8, 9)])

    def test_gap_then_recovery(self):
        with self.assertRaisesRegex(ValueError, "unresolved"):
            build(self.db, [VERSIONS[0], VERSIONS[2]])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM account").fetchone(), (0,))
        build(self.db)

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            build(self.db, lines=LINES + LINES[:1])

    def test_controls(self):
        with self.assertRaisesRegex(ValueError, "controls"):
            build(self.db, lines=LINES[:-1])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fact").fetchone(), (0,))


if __name__ == "__main__":
    with closing(setup()) as db:
        build(db)
        print("Code-only join", db.execute(WRONG).fetchone(), flush=True)
        print("Posting region", db.execute(REPORT).fetchall(), flush=True)
    unittest.main(verbosity=2)
