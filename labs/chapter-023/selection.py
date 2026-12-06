"""Fixed-slot reservation experiments using a disposable database."""
import sqlite3
import tempfile
import unittest
from pathlib import Path


class Reservations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a, self.b = [
            sqlite3.connect(Path(tmp.name) / "slots.db", timeout=0, isolation_level=None)
            for _ in range(2)
        ]
        for db in (self.a, self.b):
            self.addCleanup(db.close)
            db.execute("PRAGMA foreign_keys=ON")
        self.a.executescript("""
            CREATE TABLE dock(id INTEGER PRIMARY KEY);
            INSERT INTO dock VALUES (1), (2);
            CREATE TABLE booking(
                dock INTEGER NOT NULL REFERENCES dock(id),
                slot INTEGER NOT NULL CHECK(slot >= 0),
                request TEXT NOT NULL UNIQUE,
                PRIMARY KEY(dock, slot)
            );
        """)

    def book(self, db, dock=1, slot=8, request="A"):
        db.execute("INSERT INTO booking VALUES (?, ?, ?)", (dock, slot, request))

    def test_collision(self):
        self.book(self.a)
        with self.assertRaises(sqlite3.IntegrityError):
            self.book(self.b, request="B")
        self.assertEqual(self.b.execute("SELECT request FROM booking").fetchall(), [("A",)])

    def test_parallel_capacity(self):
        self.book(self.a)
        self.book(self.b, dock=2, request="B")
        self.assertEqual(self.a.execute("SELECT count(*) FROM booking").fetchone(), (2,))

    def test_unknown_dock(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.book(self.b, dock=9)

    def test_request_reuse(self):
        self.book(self.a)
        with self.assertRaises(sqlite3.IntegrityError):
            self.book(self.b, slot=9)

    def test_rollback(self):
        self.a.execute("BEGIN")
        self.book(self.a)
        self.assertEqual(self.b.execute("SELECT count(*) FROM booking").fetchone(), (0,))
        self.a.rollback()
        self.book(self.b, request="B")

    def test_writer_retry(self):
        self.a.execute("BEGIN IMMEDIATE")
        self.book(self.a)
        with self.assertRaises(sqlite3.OperationalError) as error:
            self.book(self.b, dock=2, request="B")
        self.assertEqual(error.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
        self.a.commit()
        self.book(self.b, dock=2, request="B")
        self.assertEqual(self.b.execute("SELECT count(*) FROM booking").fetchone(), (2,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
