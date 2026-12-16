"""Reconstruct one synthetic tenant's shipment history across two tiers."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

SCHEMA = """
    CREATE TABLE revisions(
        shipment TEXT NOT NULL, recorded INTEGER NOT NULL,
        effective INTEGER NOT NULL, units INTEGER NOT NULL CHECK(units >= 0),
        PRIMARY KEY(shipment, recorded)
    ) STRICT
"""
REPORT = """
    WITH ranked AS (
        SELECT shipment, effective, units,
               ROW_NUMBER() OVER (
                   PARTITION BY shipment ORDER BY recorded DESC
               ) AS priority
        FROM history WHERE recorded < ?
    )
    SELECT shipment, units FROM ranked
    WHERE priority = 1 AND effective >= ? AND effective < ?
    ORDER BY shipment
"""


def open_report(path, expected_digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected_digest:
        raise ValueError("archive mismatch")
    db = sqlite3.connect(":memory:", uri=True)
    try:
        db.execute(SCHEMA)
        db.execute("ATTACH DATABASE ? AS cold", (path.as_uri() + "?mode=ro",))
        db.execute("""
            CREATE TEMP VIEW history AS
                SELECT * FROM cold.revisions
                UNION ALL SELECT * FROM main.revisions
        """)
        return db
    except Exception:
        db.close()
        raise


def report(db, cutoff, start=1, end=31):
    with db:
        db.execute("BEGIN")
        duplicate = db.execute("""
            SELECT shipment, recorded FROM history WHERE recorded < ?
            GROUP BY shipment, recorded HAVING count(*) > 1 LIMIT 1
        """, (cutoff,)).fetchone()
        if duplicate:
            raise ValueError("overlapping revision keys")
        return db.execute(REPORT, (cutoff, start, end)).fetchall()


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "archive.db"
        archive = sqlite3.connect(self.path)
        try:
            with archive:
                archive.execute(SCHEMA)
                archive.executemany("INSERT INTO revisions VALUES (?, ?, ?, ?)",
                                    [("A", 10, 9, 8), ("B", 29, 28, 5)])
        finally:
            archive.close()
        self.digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.db = open_report(self.path, self.digest)
        self.addCleanup(self.db.close)
        with self.db:
            self.db.executemany("INSERT INTO revisions VALUES (?, ?, ?, ?)",
                                [("A", 33, 9, 6), ("B", 34, 31, 5), ("C", 35, 30, 4)])

    def test_original_close(self):
        self.assertEqual(report(self.db, 31), [("A", 8), ("B", 5)])

    def test_knowledge_boundary(self):
        self.assertEqual(report(self.db, 33), report(self.db, 31))
        self.assertEqual(report(self.db, 34), [("A", 6), ("B", 5)])

    def test_restatement_and_adjacent_period(self):
        self.assertEqual(report(self.db, 36), [("A", 6), ("C", 4)])
        self.assertEqual(report(self.db, 36, 31, 61), [("B", 5)])

    def test_overlap_stops_report(self):
        with self.db:
            self.db.execute("INSERT INTO revisions VALUES ('A', 10, 9, 8)")
        with self.assertRaisesRegex(ValueError, "overlapping"):
            report(self.db, 31)

    def test_archive_read_only(self):
        with self.assertRaises(sqlite3.OperationalError) as error:
            self.db.execute("INSERT INTO cold.revisions VALUES ('D', 20, 20, 2)")
        self.assertEqual(error.exception.sqlite_errorname, "SQLITE_READONLY")

    def test_damage_and_reopen(self):
        damaged = self.path.with_name("damaged.db")
        damaged.write_bytes(self.path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "archive mismatch"):
            open_report(damaged, self.digest)
        restored = open_report(self.path, self.digest)
        self.addCleanup(restored.close)
        self.assertEqual(report(restored, 31), [("A", 8), ("B", 5)])


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
