"""Local query comparison on fixed-width UTC timestamps."""
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from statistics import median
from time import perf_counter_ns

START = datetime(2026, 12, 1)
DAY = "2026-12-15"
STOP = "2026-12-16"
BASE = "SELECT id, cents FROM posting WHERE substr(ts,1,10)=?"
RANGE = "SELECT id, cents FROM posting WHERE ts>=? AND ts<?"
A = (BASE, (DAY,))
B = (RANGE, (DAY + "T00:00:00Z", STOP + "T00:00:00Z"))


def stamp(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def setup():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE posting(id INTEGER PRIMARY KEY, ts TEXT, cents INTEGER)")
    db.executemany("INSERT INTO posting VALUES (?,?,?)",
                   ((i, stamp(START + timedelta(minutes=i)), i % 5 - 2)
                    for i in range(30 * 1440)))
    db.execute("INSERT INTO posting VALUES (43200,NULL,999)")
    db.execute("CREATE INDEX by_time ON posting(ts)")
    db.commit()
    return db


def rows(db, spec):
    return db.execute(*spec).fetchall()


def profile(db, spec):
    sql, args = spec
    plan = db.execute("EXPLAIN QUERY PLAN " + sql, args).fetchall()
    ticks = 0

    def tick():
        nonlocal ticks
        ticks += 1
        return 0

    db.set_progress_handler(tick, 100)
    try:
        result = rows(db, spec)
    finally:
        db.set_progress_handler(None, 0)
    return plan, ticks, result


def compare(db):
    a, b = profile(db, A), profile(db, B)
    if sorted(a[2]) != sorted(b[2]):
        raise ValueError("different invoice lines")
    print("rows and cents", len(b[2]), sum(v for _, v in b[2]), flush=True)
    times = {A: [], B: []}
    for i in range(10):
        for spec in ((A, B) if i % 2 == 0 else (B, A)):
            start = perf_counter_ns()
            result = rows(db, spec)
            elapsed = perf_counter_ns() - start
            times[spec].append(elapsed / 1e6)
            del result
    for name, spec, report in (("date prefix", A, a), ("range", B, b)):
        print(name, report[0], "ticks", report[1],
              "median ms", round(median(times[spec]), 3), flush=True)


class QueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = setup()
        cls.addClassCleanup(cls.db.close)

    def test_multiset(self):
        self.assertEqual(sorted(rows(self.db, A)), sorted(rows(self.db, B)))

    def test_exact_day(self):
        ids = sorted(i for i, _ in rows(self.db, B))
        self.assertEqual(ids, list(range(20160, 21600)))

    def test_net(self):
        self.assertEqual(sum(v for _, v in rows(self.db, B)), 0)

    def test_null(self):
        self.assertNotIn((43200, 999), rows(self.db, B))

    def test_inclusive_error(self):
        bad = (RANGE.replace("ts<?", "ts<=?"), B[1])
        self.assertEqual(len(rows(self.db, bad)), 1441)

    def test_empty(self):
        self.assertEqual(rows(self.db, (RANGE, (B[1][0], B[1][0]))), [])

    def test_cancel_then_recover(self):
        self.db.set_progress_handler(lambda: 1, 100)
        try:
            with self.assertRaisesRegex(sqlite3.OperationalError, "interrupted"):
                rows(self.db, A)
        finally:
            self.db.set_progress_handler(None, 0)
        self.assertEqual(len(rows(self.db, B)), 1440)


if __name__ == "__main__":
    with closing(setup()) as db:
        compare(db)
    unittest.main(verbosity=2)
