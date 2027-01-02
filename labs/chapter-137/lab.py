"""Bounded replay of one synthetic partition into an isolated projection."""
import sqlite3
import sys
import unittest
from contextlib import closing

POSITIONS = (40, 42, 43, 47)
EVENTS = ((40, "a", "D1", 900), (42, "b", "D2", 500),
          (43, "a", "D1", 900), (47, "c", "D1", -100))
CONTROL = {"a": ("D1", 900), "b": ("D2", 500), "c": ("D1", -100)}


def create(db):
    with db:
        db.execute("CREATE TABLE ledger(id TEXT PRIMARY KEY NOT NULL, "
                   "dock TEXT NOT NULL, cents INTEGER NOT NULL)")
        db.execute("CREATE TABLE progress(next_pos INTEGER NOT NULL)")
        db.execute("INSERT INTO progress VALUES (40)")


def state(db):
    rows = {k: (dock, cents) for k, dock, cents in db.execute("SELECT * FROM ledger")}
    return db.execute("SELECT next_pos FROM progress").fetchone()[0], rows


def reconcile(rows):
    return (sorted(CONTROL.keys() - rows.keys()),
            sorted(rows.keys() - CONTROL.keys()),
            sorted(k for k in rows.keys() & CONTROL.keys() if rows[k] != CONTROL[k]))


def replay(db, events=EVENTS, fail_after=None):
    if tuple(e[0] for e in events) != POSITIONS:
        raise ValueError("coverage")
    with db:
        for i, (_, key, dock, cents) in enumerate(events, 1):
            old = db.execute("SELECT dock, cents FROM ledger WHERE id=?", (key,)).fetchone()
            if old is None:
                db.execute("INSERT INTO ledger VALUES (?, ?, ?)", (key, dock, cents))
            elif old != (dock, cents):
                raise ValueError("conflict")
            if i == fail_after:
                raise RuntimeError("interruption")
        if any(reconcile(state(db)[1])):
            raise ValueError("controls")
        db.execute("UPDATE progress SET next_pos=48")
        if fail_after == 5:
            raise RuntimeError("before commit")


class Replay(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", autocommit=False)
        self.addCleanup(self.db.close)
        create(self.db)

    def test_window(self):
        replay(self.db)
        self.assertEqual(state(self.db), (48, CONTROL))

    def test_retry(self):
        for _ in range(3):
            replay(self.db)
        self.assertEqual(state(self.db), (48, CONTROL))

    def test_missing_duplicate(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            replay(self.db, EVENTS[:2] + EVENTS[3:])

    def test_order(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            replay(self.db, EVENTS[::-1])

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflict"):
            replay(self.db, EVENTS[:2] + ((43, "a", "D1", 901), EVENTS[3]))
        self.assertEqual(state(self.db), (40, {}))

    def test_equal_total(self):
        with self.assertRaisesRegex(ValueError, "controls"):
            replay(self.db, EVENTS[:3] + ((47, "c", "D2", -100),))
        self.assertEqual(state(self.db), (40, {}))

    def test_diff(self):
        self.assertEqual(reconcile({"a": ("D2", 900), "x": ("D1", 400)}),
                         (["b", "c"], ["x"], ["a"]))

    def test_rollback(self):
        for step in range(1, 6):
            with self.assertRaises(RuntimeError):
                replay(self.db, fail_after=step)
            self.assertEqual(state(self.db), (40, {}))
        replay(self.db)
        self.assertEqual(state(self.db), (48, CONTROL))


if __name__ == "__main__":
    print("Python", sys.version.split()[0], "SQLite", sqlite3.sqlite_version)
    with closing(sqlite3.connect(":memory:", autocommit=False)) as db:
        create(db)
        replay(db)
        position, rows = state(db)
        print("next", position, "events", len(rows), "cents", sum(v for _, v in rows.values()))
        print("missing, extra, changed", reconcile(rows))
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
