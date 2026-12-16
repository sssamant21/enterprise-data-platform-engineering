"""Bounded SQLite checkout demonstration. Only the tests own these handles."""
import queue
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


@contextmanager
def checkout(pool, timeout=0.05):
    try:
        connection = pool.get(timeout=timeout)
    except queue.Empty as error:
        raise TimeoutError("checkout expired") from error
    try:
        yield connection
    finally:
        # A failed rollback propagates and keeps this handle out of circulation.
        connection.rollback()
        pool.put_nowait(connection)


class PoolTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "inventory.db"
        self.pool = queue.Queue(maxsize=2)
        for _ in range(2):
            db = sqlite3.connect(path, check_same_thread=False)
            self.addCleanup(db.close)
            self.pool.put_nowait(db)
        with checkout(self.pool) as db:
            db.execute("CREATE TABLE inventory(units INTEGER NOT NULL CHECK(units >= 0))")
            db.execute("INSERT INTO inventory VALUES (10)")
            db.commit()

    def read_units(self):
        with checkout(self.pool) as db:
            return db.execute("SELECT units FROM inventory").fetchone()[0]

    def test_saturation_then_recovery(self):
        with ThreadPoolExecutor(max_workers=1) as worker:
            with checkout(self.pool) as first, checkout(self.pool) as second:
                self.assertIsNot(first, second)
                request = worker.submit(self.read_units)
                with self.assertRaisesRegex(TimeoutError, "checkout expired"):
                    request.result(timeout=5)
            self.assertEqual(worker.submit(self.read_units).result(timeout=5), 10)

    def test_exception_rolls_back_on_same_handle(self):
        with checkout(self.pool):
            with self.assertRaises(sqlite3.IntegrityError):
                with checkout(self.pool) as writer:
                    writer.execute("UPDATE inventory SET units = 7")
                    writer.execute("UPDATE inventory SET units = -1")
            with checkout(self.pool) as reused:
                self.assertIs(writer, reused)
                self.assertFalse(reused.in_transaction)
                self.assertEqual(reused.execute("SELECT units FROM inventory").fetchone(), (10,))

    def test_explicit_commit_survives_return(self):
        with checkout(self.pool) as db:
            db.execute("UPDATE inventory SET units = 7")
            db.commit()
        self.assertEqual(self.read_units(), 7)

    def test_uncommitted_work_is_discarded(self):
        with checkout(self.pool) as db:
            db.execute("UPDATE inventory SET units = 1")
        self.assertEqual(self.read_units(), 10)

    def test_session_state_survives_rollback(self):
        with checkout(self.pool):
            with checkout(self.pool) as db:
                db.execute("CREATE TEMP TABLE marker(value INTEGER)")
                db.execute("INSERT INTO marker VALUES (42)")
                db.commit()
            with checkout(self.pool) as reused:
                self.assertIs(db, reused)
                self.assertEqual(reused.execute("SELECT value FROM marker").fetchone(), (42,))


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
