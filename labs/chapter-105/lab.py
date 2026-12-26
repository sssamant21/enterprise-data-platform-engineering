"""Local keyset pagination over validated, immutable synthetic releases."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3
import unittest

# tenant, event ID, UTC minute, signed USD cents
EAST = [("A", "p1", 28, 2000), ("A", "p2", 29, -200), ("B", "p2", 29, 900)]
WEST = [("A", "p2", 29, -200), ("A", "p3", 29, 300), ("A", "p4", 31, 400)]
EXPECTED = [(28, "p1", 2000), (29, "p2", -200), (29, "p3", 300), (31, "p4", 400)]


@dataclass(frozen=True)
class Query:
    tenant: str
    release: int
    start: int = 28
    stop: int = 32


@dataclass(frozen=True)
class Cursor:
    query: Query
    last: tuple


def setup():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE releases(rev INTEGER PRIMARY KEY) STRICT;
        CREATE TABLE events(rev INTEGER, tenant TEXT, event TEXT,
            minute INTEGER NOT NULL, cents INTEGER NOT NULL,
            PRIMARY KEY(rev, tenant, event)) STRICT;
        CREATE INDEX timeline ON events(rev, tenant, minute, event);
    """)
    return db


def publish(db, rev, rows):
    with db:
        db.execute("INSERT INTO releases VALUES (?)", (rev,))
        for tenant, event, minute, cents in rows:
            key = (rev, tenant, event)
            old = db.execute("SELECT minute,cents FROM events "
                             "WHERE rev=? AND tenant=? AND event=?", key).fetchone()
            if old is None:
                db.execute("INSERT INTO events VALUES (?,?,?,?,?)", (*key, minute, cents))
            elif old != (minute, cents):
                raise ValueError("conflicting copies")


def page(db, q, size, cursor=None):
    # Trusted in-process query and cursor objects, never raw client input.
    if type(size) is not int or not 1 <= size <= 100 or q.start >= q.stop:
        raise ValueError("invalid bounds")
    if cursor and cursor.query != q:
        raise ValueError("changed query")
    if not db.execute("SELECT 1 FROM releases WHERE rev=?", (q.release,)).fetchone():
        raise LookupError("unknown release")
    sql = """SELECT minute,event,cents FROM events
             WHERE rev=? AND tenant=? AND minute>=? AND minute<?"""
    args = [q.release, q.tenant, q.start, q.stop]
    if cursor:
        sql += " AND (minute,event) > (?,?)"
        args.extend(cursor.last)
    rows = db.execute(sql + " ORDER BY minute,event LIMIT ?", (*args, size + 1)).fetchall()
    more = Cursor(q, rows[size-1][:2]) if len(rows) > size else None
    return rows[:size], more


class Paging(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)
        publish(self.db, 7, EAST + WEST)
        self.q = Query("A", 7)

    def test_all_sizes(self):
        for size in range(1, 101):
            cursor, rows = None, []
            for _ in range(4):
                batch, cursor = page(self.db, self.q, size, cursor)
                rows.extend(batch)
                if cursor is None:
                    break
            self.assertIsNone(cursor)
            self.assertEqual(rows, EXPECTED)

    def test_tie_and_retry(self):
        _, token = page(self.db, self.q, 2)
        self.assertEqual(token.last, (29, "p2"))
        for _ in range(2):
            self.assertEqual(page(self.db, self.q, 2, token), (EXPECTED[2:], None))

    def test_changed_scope(self):
        _, token = page(self.db, self.q, 1)
        for q in (Query("B", 7), Query("A", 8), Query("A", 7, 29)):
            with self.assertRaisesRegex(ValueError, "changed"):
                page(self.db, q, 2, token)

    def test_new_release(self):
        _, token = page(self.db, self.q, 2)
        publish(self.db, 8, EAST + WEST + [("A", "p0", 28, 100)])
        self.assertEqual(page(self.db, self.q, 2, token)[0], EXPECTED[2:])
        self.assertEqual(page(self.db, Query("A", 8), 1)[0], [(28, "p0", 100)])

    def test_conflict_rolls_back(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            publish(self.db, 8, EAST + [("A", "p2", 30, -200)])
        with self.assertRaises(LookupError):
            page(self.db, Query("A", 8), 1)
        publish(self.db, 8, WEST + EAST)
        self.assertEqual(page(self.db, Query("A", 8), 5)[0], EXPECTED)

    def test_tenant(self):
        self.assertEqual(page(self.db, Query("B", 7), 1), ([(29, "p2", 900)], None))

    def test_empty(self):
        self.assertEqual(page(self.db, Query("A", 7, 30, 31), 2), ([], None))

    def test_limit(self):
        for size in (0, 101, True):
            with self.assertRaises(ValueError):
                page(self.db, self.q, size)


if __name__ == "__main__":
    with closing(setup()) as db:
        publish(db, 7, EAST + WEST)
        q = Query("A", 7)
        first, token = page(db, q, 2)
        print(first, token.last, flush=True)
        print(*page(db, q, 2, token), flush=True)
    unittest.main(verbosity=2)
