"""Replay synthetic committed batches into a file-backed SQLite projection."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

TRANSFER = (("east", -3), ("west", 3))


def apply_batch(db, sequence, changes):
    """One ordered stream with immutable, consecutive batch numbers starting at 1."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT position FROM cursor_state WHERE id = 1").fetchone()[0]
        if sequence <= last:
            return "replay"
        if sequence != last + 1:
            raise ValueError("missing batch")
        for depot, delta in changes:
            result = db.execute("UPDATE stock SET units = units + ? WHERE depot = ?",
                                (delta, depot))
            if result.rowcount != 1:
                raise ValueError("unknown depot")
        db.execute("UPDATE cursor_state SET position = ? WHERE id = 1", (sequence,))
    return "committed"


class ReplayTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "projection.db"
        self.connect()
        self.db.executescript("""
            CREATE TABLE stock(depot TEXT PRIMARY KEY,
                               units INTEGER NOT NULL CHECK(units >= 0)) STRICT;
            CREATE TABLE cursor_state(id INTEGER PRIMARY KEY CHECK(id = 1),
                                      position INTEGER NOT NULL) STRICT;
            INSERT INTO stock VALUES ('east', 10), ('west', 2);
            INSERT INTO cursor_state VALUES (1, 0);
        """)

    def connect(self):
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def state(self):
        units = self.db.execute("SELECT units FROM stock ORDER BY depot").fetchall()
        position = self.db.execute("SELECT position FROM cursor_state").fetchone()[0]
        return units[0][0], units[1][0], position

    def test_transfer(self):
        self.assertEqual(apply_batch(self.db, 1, TRANSFER), "committed")
        self.assertEqual(self.state(), (7, 5, 1))

    def test_lost_acknowledgement(self):
        apply_batch(self.db, 1, TRANSFER)
        self.db.close()
        self.connect()
        self.assertEqual(apply_batch(self.db, 1, TRANSFER), "replay")
        self.assertEqual(self.state(), (7, 5, 1))

    def test_failed_second_change(self):
        with self.assertRaisesRegex(ValueError, "unknown depot"):
            apply_batch(self.db, 1, (("east", -3), ("missing", 3)))
        self.assertEqual(self.state(), (10, 2, 0))

    def test_gap_then_catch_up(self):
        receipt = (("west", 4),)
        with self.assertRaisesRegex(ValueError, "missing batch"):
            apply_batch(self.db, 2, receipt)
        self.assertEqual(self.state(), (10, 2, 0))
        apply_batch(self.db, 1, TRANSFER)
        apply_batch(self.db, 2, receipt)
        self.assertEqual(apply_batch(self.db, 1, TRANSFER), "replay")
        self.assertEqual(self.state(), (7, 9, 2))

    def test_constraint_failure(self):
        with self.assertRaises(sqlite3.IntegrityError):
            apply_batch(self.db, 1, (("west", 11), ("east", -11)))
        self.assertEqual(self.state(), (10, 2, 0))


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
