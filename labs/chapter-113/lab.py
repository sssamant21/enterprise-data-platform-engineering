"""Synthetic SQLite lookup benchmark and deterministic queue replay."""
from contextlib import closing
import sqlite3
import sys
from time import perf_counter_ns
import unittest

SQL = "SELECT units FROM parcels WHERE tenant=? AND ref=?"
KEYS = [(i % 5, (i * 37) % 1000) for i in range(200)]


def percentile(values, p):
    if not values or not 1 <= p <= 100:
        raise ValueError("need observations and a percentile from 1 to 100")
    return sorted(values)[(len(values) * p + 99) // 100 - 1]


def setup(indexed):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE parcels(tenant INTEGER, ref INTEGER, units INTEGER)")
    db.executemany("INSERT INTO parcels VALUES (?,?,?)",
                   ((t, r, t * 1000 + r) for t in range(5) for r in range(1000)))
    if indexed:
        db.execute("CREATE UNIQUE INDEX route ON parcels(tenant,ref)")
    db.commit()
    return db


def lookup(db, key):
    start = perf_counter_ns()
    rows = db.execute(SQL, key).fetchall()
    elapsed = perf_counter_ns() - start
    if rows != [(key[0] * 1000 + key[1],)]:
        raise ValueError("incorrect result")
    return elapsed


def benchmark():
    with closing(setup(False)) as scan, closing(setup(True)) as seek:
        cases = [("scan", scan), ("index", seek)]
        for name, db in cases:
            print(name, db.execute("EXPLAIN QUERY PLAN " + SQL, KEYS[0]).fetchone()[3])
            for key in KEYS:
                lookup(db, key)
        for run in range(1, 5):
            for name, db in cases:
                times = [lookup(db, key) for key in KEYS]
                print(run, name, len(times), percentile(times, 50), percentile(times, 95))
            cases.reverse()


def replay(arrivals, service, limit=20):
    # One FIFO worker, milliseconds, no abandonment. Late work still completes.
    if len(arrivals) != len(service) or not arrivals or sorted(arrivals) != arrivals:
        raise ValueError("invalid trace")
    finish = 0
    latency = []
    for at, duration in zip(arrivals, service):
        if at < 0 or duration <= 0:
            raise ValueError("invalid time")
        finish = max(finish, at) + duration
        latency.append(finish - at)
    return percentile(latency, 95), sum(x <= limit for x in latency), finish


STEADY = list(range(0, 1000, 10))
BURST = [i // 10 * 100 for i in range(100)]
SERVICE = [4] * 100


class Checks(unittest.TestCase):
    def test_rank(self):
        self.assertEqual(percentile(list(range(100, 0, -1)), 95), 95)
        self.assertEqual(percentile([8, 1, 2], 95), 8)

    def test_empty(self):
        with self.assertRaises(ValueError):
            percentile([], 95)

    def test_steady(self):
        self.assertEqual(replay(STEADY, SERVICE), (4, 100, 994))

    def test_burst(self):
        self.assertEqual(replay(BURST, SERVICE), (40, 50, 940))

    def test_drain(self):
        self.assertEqual(replay([0, 1, 20], [6, 6, 2], 6), (11, 2, 22))

    def test_trace(self):
        for times, costs in (([1, 0], [2, 2]), ([0], []), ([0], [0])):
            with self.assertRaises(ValueError):
                replay(times, costs)

    def test_results(self):
        for indexed in (True, False):
            with closing(setup(indexed)) as db:
                for key in KEYS:
                    self.assertGreaterEqual(lookup(db, key), 0)

    def test_incorrect(self):
        with closing(setup(False)) as db:
            with self.assertRaisesRegex(ValueError, "incorrect"):
                lookup(db, (5, 0))


if __name__ == "__main__":
    print(sys.version.split()[0], sqlite3.sqlite_version)
    print("steady", replay(STEADY, SERVICE), "burst", replay(BURST, SERVICE))
    print("run case count p50_ns p95_ns")
    benchmark()
    sys.stdout.flush()
    unittest.main(verbosity=2)
