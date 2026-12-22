"""Rebuild a disposable search projection while the source changes."""
import sqlite3
import unittest
from time import perf_counter


def seed(db, count):
    db.execute("CREATE TABLE source(id INTEGER PRIMARY KEY, title TEXT NOT NULL)")
    with db:
        db.executemany("INSERT INTO source VALUES (?, ?)",
                       ((n, f"pump model {n}") for n in range(1, count + 1)))
    db.execute("CREATE VIRTUAL TABLE blue USING fts5(title)")
    db.execute("CREATE VIRTUAL TABLE green USING fts5(title)")
    with db:
        db.execute("INSERT INTO blue(rowid, title) SELECT id, title FROM source")
        db.execute("CREATE VIEW live AS SELECT rowid AS id, title FROM blue")


def rebuild(db, interrupt=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM green")
        db.execute("INSERT INTO green(rowid, title) SELECT id, title FROM source")
        if interrupt:
            raise RuntimeError("interrupted copy")


def change(db):
    with db:
        db.execute("UPDATE source SET title = 'valve kit' WHERE id = 1")
        db.execute("UPDATE blue SET title = 'valve kit' WHERE rowid = 1")


def promote(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        for query in (
            "SELECT id, title FROM source EXCEPT SELECT rowid, title FROM green",
            "SELECT rowid, title FROM green EXCEPT SELECT id, title FROM source",
        ):
            if db.execute(query).fetchone() is not None:
                raise ValueError("candidate differs from source")
        db.execute("INSERT INTO green(green) VALUES('integrity-check')")
        db.execute("DROP VIEW live")
        db.execute("CREATE VIEW live AS SELECT rowid AS id, title FROM green")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        seed(self.db, 100)

    def test_interrupted_copy_and_retry(self):
        with self.assertRaises(RuntimeError):
            rebuild(self.db, interrupt=True)
        self.assertEqual(self.db.execute("SELECT count(*) FROM green").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM live").fetchone(), (100,))
        rebuild(self.db)
        promote(self.db)
        self.assertEqual(self.db.execute("SELECT count(*) FROM live").fetchone(), (100,))

    def test_same_count_drift_and_replay(self):
        rebuild(self.db)
        change(self.db)
        with self.assertRaises(ValueError):
            promote(self.db)
        self.assertEqual(self.db.execute("SELECT title FROM live WHERE id=1").fetchone(),
                         ("valve kit",))
        with self.db:
            self.db.execute("UPDATE green SET title = (SELECT title FROM source WHERE id=1) WHERE rowid=1")
        promote(self.db)
        self.assertEqual(self.db.execute("SELECT rowid FROM green WHERE green MATCH 'valve'").fetchall(),
                         [(1,)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM green WHERE green MATCH 'pump'").fetchone(),
                         (99,))

    def test_live_view_uses_promoted_copy(self):
        rebuild(self.db)
        promote(self.db)
        with self.db:
            self.db.execute("UPDATE blue SET title = 'retired' WHERE rowid = 1")
        self.assertEqual(self.db.execute("SELECT title FROM live WHERE id = 1").fetchone(),
                         ("pump model 1",))

    def test_extra_document(self):
        rebuild(self.db)
        with self.db:
            self.db.execute("INSERT INTO green(rowid, title) VALUES (101, 'unexpected')")
        with self.assertRaises(ValueError):
            promote(self.db)

    def test_missing_document(self):
        rebuild(self.db)
        with self.db:
            self.db.execute("DELETE FROM green WHERE rowid=1")
        with self.assertRaises(ValueError):
            promote(self.db)


def timed_drill():
    db = sqlite3.connect(":memory:")
    try:
        seed(db, 20000)
        start = perf_counter()
        rebuild(db)
        copied = perf_counter()
        promote(db)
        end = perf_counter()
        print(f"20000 rows: copy {copied-start:.4f}s, verify and switch {end-copied:.4f}s",
              flush=True)
    finally:
        db.close()


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    timed_drill()
    unittest.main(verbosity=2)
