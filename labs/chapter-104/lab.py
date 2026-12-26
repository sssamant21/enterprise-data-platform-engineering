"""Synthetic two-tier retrieval over a pinned, reconciled release."""
import sqlite3
import unittest
from contextlib import closing
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Release:
    revision: int = 7
    start: int = 20
    split: int = 30
    stop: int = 35
    history_end: int = 31
    recent_start: int = 29
    history_ready: bool = True


R7 = Release()
# (tenant, day, identifier, signed USD cents)
EVENTS = [("A", 28, "p1", 2000), ("A", 29, "p2", -200),
          ("A", 30, "p3", 300), ("A", 31, "p4", 400),
          ("B", 30, "p3", 900)]


def setup():
    db = sqlite3.connect(":memory:")
    for table, subset in [("history", [e for e in EVENTS if e[1] < 31]),
                          ("recent", [e for e in EVENTS if e[1] >= 29])]:
        db.execute(f"""CREATE TABLE {table}(
            rev INTEGER, tenant TEXT, day INTEGER, event TEXT, cents INTEGER,
            PRIMARY KEY(rev, tenant, day, event)) STRICT""")
        db.executemany(f"INSERT INTO {table} VALUES(7,?,?,?,?)", subset)
    db.commit()
    return db


def retrieve(db, tenant, start, stop, release=R7):
    # Tenant comes from trusted application context. Only R7 is loaded.
    if not tenant or start >= stop:
        raise ValueError("invalid request")
    if release.revision != 7 or not release.start <= start < stop <= release.stop:
        raise LookupError("unverified coverage")
    if not release.recent_start <= release.split <= release.history_end:
        raise LookupError("unsafe handoff")
    plan = [("history", start, min(stop, release.split)),
            ("recent", max(start, release.split), stop)]
    used, result, seen = [], [], set()
    for table, lo, hi in plan:
        if lo >= hi:
            continue
        if table == "history" and not release.history_ready:
            raise RuntimeError("restore pending")
        used.append((table, lo, hi))
        for day, event, cents in db.execute(
            f"SELECT day,event,cents FROM {table} WHERE rev=? AND tenant=? "
            "AND day>=? AND day<? ORDER BY day,event",
            (release.revision, tenant, lo, hi)):
            if event in seen:
                raise ValueError("duplicate event")
            seen.add(event)
            result.append((day, event, cents))
    return used, result


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)

    def test_spanning(self):
        plan, rows = retrieve(self.db, "A", 28, 32)
        self.assertEqual(plan, [("history", 28, 30), ("recent", 30, 32)])
        self.assertEqual(rows, [e[1:] for e in EVENTS if e[0] == "A"])
        self.assertEqual(sum(row[2] for row in rows), 2500)

    def test_all_intervals(self):
        for split in (29, 30, 31):
            for lo in range(20, 35):
                for hi in range(lo + 1, 36):
                    expected = [e[1:] for e in EVENTS if e[0] == "A" and lo <= e[1] < hi]
                    self.assertEqual(retrieve(self.db, "A", lo, hi, replace(R7, split=split))[1],
                                     expected)

    def test_tenant(self):
        self.assertEqual(retrieve(self.db, "B", 30, 31)[1], [(30, "p3", 900)])

    def test_restore(self):
        pending = replace(R7, history_ready=False)
        with self.assertRaisesRegex(RuntimeError, "pending"):
            retrieve(self.db, "A", 29, 32, pending)
        self.assertEqual(retrieve(self.db, "A", 30, 31, pending)[0], [("recent", 30, 31)])
        self.assertEqual(len(retrieve(self.db, "A", 29, 32)[1]), 3)

    def test_gap(self):
        with self.assertRaisesRegex(LookupError, "handoff"):
            retrieve(self.db, "A", 28, 32, replace(R7, history_end=29))

    def test_unknown_release(self):
        with self.assertRaises(LookupError):
            retrieve(self.db, "A", 28, 32, replace(R7, revision=8))

    def test_empty_vs_unknown(self):
        self.assertEqual(retrieve(self.db, "A", 32, 35)[1], [])
        with self.assertRaises(LookupError):
            retrieve(self.db, "A", 32, 36)

    def test_duplicate(self):
        self.db.execute("INSERT INTO recent VALUES(7,'A',32,'p1',2000)")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            retrieve(self.db, "A", 28, 33)


if __name__ == "__main__":
    with closing(setup()) as db:
        plan, rows = retrieve(db, "A", 28, 32)
        print(plan, rows, sum(r[2] for r in rows), flush=True)
    unittest.main(verbosity=2)
