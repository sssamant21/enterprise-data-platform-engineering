"""One local transaction and an independently retried handoff."""
import sqlite3
import unittest
from contextlib import closing


def setup():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE releases(lot TEXT PRIMARY KEY NOT NULL);
        CREATE TABLE outbox(lot TEXT PRIMARY KEY NOT NULL, sent INTEGER DEFAULT 0);
    """)
    return db


def release(db, lot, fail=False):
    with db:
        db.execute("INSERT INTO releases VALUES (?)", (lot,))
        if fail:
            raise RuntimeError("interrupted before outbox insert")
        db.execute("INSERT INTO outbox(lot) VALUES (?)", (lot,))


def deliver(db, board, available=True, lose_ack=False):
    pending = db.execute("SELECT lot FROM outbox WHERE sent=0 ORDER BY lot").fetchall()
    for (lot,) in pending:
        if not available:
            raise ConnectionError("board unavailable")
        board.add(lot)
        if lose_ack:
            raise TimeoutError("acknowledgement lost")
        with db:
            db.execute("UPDATE outbox SET sent=1 WHERE lot=?", (lot,))
    return len(pending)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)
        self.board = set()

    def test_interrupted_commit(self):
        with self.assertRaises(RuntimeError):
            release(self.db, "L7", fail=True)
        self.assertEqual(self.db.execute("SELECT * FROM releases").fetchall(), [])
        self.assertEqual(deliver(self.db, self.board), 0)

    def test_outage_recovery(self):
        release(self.db, "L7")
        with self.assertRaises(ConnectionError):
            deliver(self.db, self.board, available=False)
        self.assertFalse(self.board)
        self.assertEqual(self.db.execute("SELECT lot FROM releases").fetchall(), [("L7",)])
        self.assertEqual(deliver(self.db, self.board), 1)
        self.assertEqual(self.board, {"L7"})

    def test_lost_ack(self):
        release(self.db, "L7")
        with self.assertRaises(TimeoutError):
            deliver(self.db, self.board, lose_ack=True)
        self.assertEqual(deliver(self.db, self.board), 1)
        self.assertEqual(self.board, {"L7"})
        self.assertEqual(deliver(self.db, self.board), 0)

    def test_distinct_lots(self):
        for lot in ("L7", "L8"):
            release(self.db, lot)
        self.assertEqual(deliver(self.db, self.board), 2)
        self.assertEqual(self.board, {"L7", "L8"})


if __name__ == "__main__":
    with closing(setup()) as db:
        board = set()
        release(db, "L7")
        print("Committed lots:", db.execute("SELECT COUNT(*) FROM releases").fetchone()[0])
        print("Visible before relay:", len(board))
        deliver(db, board)
        print("Visible after relay:", sorted(board))
