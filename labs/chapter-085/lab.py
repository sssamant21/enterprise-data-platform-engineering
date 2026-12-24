"""Synthetic change windows. No Snowflake connection or scheduler."""
import sqlite3
import unittest
from contextlib import closing

# Each tuple is (action, region, signed line amount in USD cents).
WINDOWS = {
    1: [("INSERT", "East", 1200), ("INSERT", "East", 800),
        ("INSERT", "North", 3000), ("INSERT", "West", -500)],
    2: [("DELETE", "East", 800), ("INSERT", "West", 900),
        ("DELETE", "West", -500)],
    3: [],
}

SCHEMA = """
CREATE TABLE progress(consumer TEXT PRIMARY KEY, position INTEGER NOT NULL) STRICT;
CREATE TABLE totals(
    consumer TEXT, region TEXT, n INTEGER NOT NULL CHECK(n >= 0),
    cents INTEGER NOT NULL, PRIMARY KEY(consumer, region),
    CHECK(n <> 0 OR cents = 0)
) STRICT;
CREATE TABLE delta(
    action TEXT NOT NULL CHECK(action IN ('INSERT','DELETE')),
    region TEXT NOT NULL CHECK(region IN ('East','West','North')),
    cents INTEGER NOT NULL
) STRICT;
"""
GROUPS = """
SELECT region, SUM(CASE action WHEN 'INSERT' THEN 1 ELSE -1 END),
       SUM(CASE action WHEN 'INSERT' THEN cents ELSE -cents END)
FROM delta GROUP BY region ORDER BY region
"""


def setup():
    db = sqlite3.connect(":memory:", autocommit=False)
    db.executescript(SCHEMA)
    db.commit()
    return db


def state(db, name):
    return db.execute("SELECT region,n,cents FROM totals WHERE consumer=? "
                      "ORDER BY region", (name,)).fetchall()


def apply(db, name, position, windows=WINDOWS, interrupt=False):
    # Single writer, immutable windows, gapless identifiers supplied by the lab.
    with db:
        db.execute("INSERT OR IGNORE INTO progress VALUES (?,0)", (name,))
        last = db.execute("SELECT position FROM progress WHERE consumer=?",
                          (name,)).fetchone()[0]
        if position <= last:
            return "already applied"
        if position != last + 1:
            raise ValueError("missing window")
        db.executemany("INSERT INTO delta VALUES (?,?,?)", windows[position])
        for region, dn, dc in db.execute(GROUPS).fetchall():
            db.execute("INSERT OR IGNORE INTO totals VALUES (?,?,0,0)", (name, region))
            db.execute("UPDATE totals SET n=n+?, cents=cents+? "
                       "WHERE consumer=? AND region=?", (dn, dc, name, region))
        db.execute("DELETE FROM delta")  # Disposable in-memory scratch rows only.
        if interrupt:
            raise RuntimeError("simulated interruption before checkpoint")
        db.execute("UPDATE progress SET position=? WHERE consumer=?", (position, name))
    return "applied"


FINAL = [("East", 1, 1200), ("North", 1, 3000), ("West", 1, 900)]


class Propagation(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)
        apply(self.db, "report", 1)

    def test_correction(self):
        apply(self.db, "report", 2)
        self.assertEqual(state(self.db, "report"), FINAL)

    def test_rollback_and_retry(self):
        before = state(self.db, "report")
        with self.assertRaises(RuntimeError):
            apply(self.db, "report", 2, interrupt=True)
        self.assertEqual(state(self.db, "report"), before)
        self.assertEqual(apply(self.db, "report", 2), "applied")
        self.assertEqual(state(self.db, "report"), FINAL)

    def test_lost_ack(self):
        apply(self.db, "report", 2)
        self.assertEqual(apply(self.db, "report", 2), "already applied")
        self.assertEqual(state(self.db, "report"), FINAL)

    def test_independent(self):
        apply(self.db, "report", 2)
        apply(self.db, "audit", 1)
        self.assertEqual(sum(r[2] for r in state(self.db, "audit")), 4500)

    def test_gap(self):
        with self.assertRaises(ValueError):
            apply(self.db, "report", 3)

    def test_empty(self):
        apply(self.db, "report", 2)
        apply(self.db, "report", 3)
        self.assertEqual(apply(self.db, "report", 3), "already applied")
        self.assertEqual(state(self.db, "report"), FINAL)

    def test_underflow(self):
        with self.assertRaises(sqlite3.IntegrityError):
            apply(self.db, "report", 2, {2: [("DELETE", "North", 3000)] * 2})


if __name__ == "__main__":
    with closing(setup()) as db:
        for number in (1, 2, 2, 3):
            print(number, apply(db, "report", number), state(db, "report"), flush=True)
    unittest.main(verbosity=2)
