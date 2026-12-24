"""Snapshot publication and OLAP using synthetic invoice lines."""
import sqlite3
import unittest
from contextlib import closing

# Invoice, line number, UTC day, region at sale, signed USD cents
BASE = [
    ("A", 1, "2026-12-01", "East", 1200),
    ("A", 2, "2026-12-01", "East", 800),
    ("B", 1, "2026-12-01", "West", 3000),
    ("C", 1, "2026-12-02", "East", -500),
]
REVISED = BASE + [("D", 1, "2026-12-01", "West", 700)]

SCHEMA = """
CREATE TABLE fact (
    batch INTEGER NOT NULL, invoice TEXT NOT NULL, line INTEGER NOT NULL,
    day TEXT NOT NULL, region TEXT NOT NULL CHECK(region IN ('East','West')),
    cents INTEGER NOT NULL, PRIMARY KEY(batch, invoice, line)
) STRICT;
CREATE TABLE publication (
    slot INTEGER PRIMARY KEY CHECK(slot=1), batch INTEGER NOT NULL
) STRICT;
CREATE VIEW current_lines AS
SELECT f.* FROM fact f JOIN publication p ON f.batch=p.batch;
"""
ROLLUP = """
SELECT day, region, COUNT(*), COUNT(DISTINCT invoice), SUM(cents)
FROM current_lines GROUP BY day, region ORDER BY day, region
"""


def warehouse():
    db = sqlite3.connect(":memory:", autocommit=False)
    db.executescript(SCHEMA)
    db.commit()
    return db


def publish(db, batch, rows, expected):
    # A single publisher owns this connection. Each delivery is a full snapshot.
    with db:
        current = db.execute("SELECT batch FROM publication").fetchone()
        if current and batch <= current[0]:
            raise ValueError("stale or repeated batch")
        db.executemany("INSERT INTO fact VALUES (?,?,?,?,?,?)",
                       [(batch, *row) for row in rows])
        totals = db.execute(
            "SELECT COUNT(*), SUM(cents) FROM fact WHERE batch=?", (batch,)
        ).fetchone()
        if totals != expected or not totals[0]:
            raise ValueError("control mismatch or empty delivery")
        db.execute("""INSERT INTO publication VALUES (1, ?)
                      ON CONFLICT(slot) DO UPDATE SET batch=excluded.batch""",
                   (batch,))


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = warehouse()
        self.addCleanup(self.db.close)
        publish(self.db, 1, BASE, (4, 4500))

    def test_rollup(self):
        self.assertEqual(self.db.execute(ROLLUP).fetchall(), [
            ("2026-12-01", "East", 2, 1, 2000),
            ("2026-12-01", "West", 1, 1, 3000),
            ("2026-12-02", "East", 1, 1, -500)])

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            publish(self.db, 2, BASE + BASE[:1], (5, 5700))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM fact").fetchone(), (4,))

    def test_replay(self):
        with self.assertRaises(ValueError):
            publish(self.db, 1, BASE, (4, 4500))

    def test_failed_control_then_recovery(self):
        with self.assertRaises(ValueError):
            publish(self.db, 2, REVISED, (5, 5201))
        self.assertEqual(self.db.execute("SELECT SUM(cents) FROM current_lines").fetchone(),
                         (4500,))
        publish(self.db, 2, REVISED, (5, 5200))
        self.assertEqual(self.db.execute("SELECT SUM(cents) FROM current_lines").fetchone(),
                         (5200,))

    def test_no_empty_publication(self):
        with self.assertRaises(ValueError):
            publish(self.db, 2, [], (0, None))

    def test_history(self):
        publish(self.db, 2, REVISED, (5, 5200))
        self.assertEqual(self.db.execute(
            "SELECT batch, SUM(cents) FROM fact GROUP BY batch ORDER BY batch"
        ).fetchall(), [(1, 4500), (2, 5200)])


if __name__ == "__main__":
    with closing(warehouse()) as connection:
        for version, data, controls in [(1, BASE, (4, 4500)), (2, REVISED, (5, 5200))]:
            publish(connection, version, data, controls)
            print(version, connection.execute(ROLLUP).fetchall(), flush=True)
    unittest.main(verbosity=2)
