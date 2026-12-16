"""Synthetic device assignments. Run with Python 3.13."""
import sqlite3
import unittest


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE device (
                tenant TEXT NOT NULL,
                asset TEXT NOT NULL,
                PRIMARY KEY (tenant, asset)
            ) STRICT;
            CREATE TABLE assignment (
                id INTEGER PRIMARY KEY,
                tenant TEXT NOT NULL,
                asset TEXT NOT NULL,
                team TEXT NOT NULL,
                start_s INTEGER NOT NULL CHECK (start_s >= 0),
                end_s INTEGER CHECK (end_s > start_s),
                FOREIGN KEY (tenant, asset) REFERENCES device(tenant, asset)
            ) STRICT;
            CREATE UNIQUE INDEX one_open ON assignment(tenant, asset)
                WHERE end_s IS NULL;
            INSERT INTO device VALUES ('A','7'), ('B','7'), ('B','8');
            INSERT INTO assignment VALUES (1,'A','7','red',100,NULL);
        """)
        self.assertEqual(self.db.execute("PRAGMA foreign_keys").fetchone(), (1,))

    def assign(self, tenant, asset, start, end=None):
        self.db.execute("""
            INSERT INTO assignment(tenant, asset, team, start_s, end_s)
            VALUES (?, ?, 'blue', ?, ?)
        """, (tenant, asset, start, end))

    def test_duplicate_open(self):
        with self.assertRaises(sqlite3.IntegrityError) as error:
            self.assign("A", "7", 120)
        self.assertEqual(error.exception.sqlite_errorname, "SQLITE_CONSTRAINT_UNIQUE")

    def test_same_label_other_tenant(self):
        self.assign("B", "7", 120)
        self.assertEqual(self.db.execute("SELECT count(*) FROM assignment").fetchone(), (2,))

    def test_wrong_tenant(self):
        with self.assertRaises(sqlite3.IntegrityError) as error:
            self.assign("A", "8", 120)
        self.assertEqual(error.exception.sqlite_errorname, "SQLITE_CONSTRAINT_FOREIGNKEY")

    def test_invalid_times(self):
        for start, end in [(None, 90), (-1, 90), (90, 90), (91, 90)]:
            with self.subTest(start=start, end=end):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.assign("B", "8", start, end)

    def transfer(self, start):
        with self.db:
            updated = self.db.execute("""
                UPDATE assignment SET end_s = 160
                WHERE id = 1 AND tenant = 'A' AND end_s IS NULL
            """)
            if updated.rowcount != 1:
                raise ValueError("stale assignment")
            self.assign("A", "7", start)

    def test_recovery_and_stale_retry(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.transfer(-1)
        query = "SELECT team, start_s, end_s FROM assignment ORDER BY id"
        self.assertEqual(self.db.execute(query).fetchall(), [("red", 100, None)])
        self.transfer(160)
        with self.assertRaises(ValueError):
            self.transfer(160)
        self.assertEqual(self.db.execute(query).fetchall(),
                         [("red", 100, 160), ("blue", 160, None)])

    def test_closed_overlap_is_permitted(self):
        self.assign("A", "7", 110, 150)
        self.assertEqual(self.db.execute("SELECT count(*) FROM assignment").fetchone(), (2,))


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
