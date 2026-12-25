"""Execute the companion SQL unchanged against disposable SQLite sessions."""
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

SQL = Path(__file__).with_name("lab.sql").read_text(encoding="utf-8")
SETUP, ATTEMPTS = SQL.split("-- attempt 1")
BASE = [(1, "East", 1, 2000), (1, "West", 1, 2500)]
FINAL = [(3, "East", 2, 2300), (3, "West", 2, 2300)]


def execute(db, script):
    statement = ""
    for line in script.splitlines(keepends=True):
        if line.lstrip().startswith("--"):
            continue
        statement += line
        if sqlite3.complete_statement(statement):
            cur = db.execute(statement)
            if cur.description:
                yield cur.fetchall()
            statement = ""
    if statement.strip():
        raise ValueError("incomplete SQL")


def session():
    return sqlite3.connect(":memory:", isolation_level=None)


class Integration(unittest.TestCase):
    def setUp(self):
        self.db = session()
        self.addCleanup(self.db.close)
        list(execute(self.db, SETUP))

    def test_release_sequence(self):
        self.assertEqual(list(execute(self.db, ATTEMPTS)), [
            BASE, [(2, "East", "control"), (2, "West", "control")],
            BASE, FINAL, BASE, FINAL, [(1,), (3,)]])

    def test_retry(self):
        list(execute(self.db, ATTEMPTS))
        self.assertEqual(list(execute(self.db, ATTEMPTS))[-1], [(1,), (3,)])

    def test_equal_grand_total(self):
        self.assertEqual(self.db.execute(
            "SELECT SUM(cents) FROM ch090_lines GROUP BY batch_id ORDER BY batch_id"
        ).fetchall(), [(4500,), (4600,), (4600,)])

    def check_hold(self, sql):
        self.db.execute(sql)
        self.assertEqual(list(execute(self.db, ATTEMPTS))[-1], [(1,)])

    def test_duplicate_line(self):
        self.check_hold("UPDATE ch090_lines SET line_id='A' WHERE batch_id=3 AND line_id='C'")

    def test_duplicate_control(self):
        self.check_hold("INSERT INTO ch090_controls VALUES(3,'East',2,2300)")

    def test_unexpected_region(self):
        self.check_hold("INSERT INTO ch090_lines VALUES(3,'E','North',0)")

    def test_missing_region(self):
        self.check_hold("INSERT INTO ch090_controls VALUES(3,'North',1,0)")


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    with closing(session()) as connection:
        for result in execute(connection, SQL):
            print(result, flush=True)
    unittest.main(verbosity=2)
