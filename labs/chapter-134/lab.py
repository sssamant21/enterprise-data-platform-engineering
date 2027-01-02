"""Synthetic recovery drill. Each connection owns a private memory database."""
import sqlite3
import sys
import unittest
from contextlib import closing

BASE = ((1, "A", 1200), (2, "B", 800))
LOG = ((3, "A", 300), (4, "C", 700), (5, "A", 90000))
RECEIPTS = ((1, "A", 1200), (2, "B", 800), (3, "A", 300), (4, "C", 700))
INSERT = "INSERT INTO charge VALUES (?, ?, ?)"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def drill(log=LOG, target=4, receipts=RECEIPTS):
    check(type(target) is int and target >= 2, "target")
    with (closing(sqlite3.connect(":memory:")) as source,
          closing(sqlite3.connect(":memory:")) as backup,
          closing(sqlite3.connect(":memory:")) as restored):
        source.execute("CREATE TABLE charge(id INTEGER PRIMARY KEY, "
                       "carrier TEXT NOT NULL, cents INTEGER CHECK(cents > 0))")
        with source:
            source.executemany(INSERT, BASE)
        source.backup(backup)
        with source:
            source.executemany(INSERT, LOG)
        backup.backup(restored)
        next_id = 3
        with restored:
            for row in log:
                if next_id > target:
                    break
                check(row[0] == next_id, "sequence")
                restored.execute(INSERT, row)
                next_id += 1
            check(next_id == target + 1, "incomplete")
        check(restored.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
              "structure")
        rows = tuple(restored.execute("SELECT * FROM charge ORDER BY id"))
        check(rows == receipts, "receipts")
        return len(rows), sum(row[2] for row in rows)


class Recovery(unittest.TestCase):
    def test_clean_cut(self):
        self.assertEqual(drill(), (4, 3000))

    def test_base_only(self):
        self.assertEqual(drill(target=2, receipts=BASE), (2, 2000))

    def test_gap(self):
        with self.assertRaisesRegex(ValueError, "sequence"):
            drill(LOG[1:])

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "sequence"):
            drill(LOG[:1] + LOG)

    def test_short_archive(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            drill(LOG[:1])

    def test_equal_total_wrong_carrier(self):
        with self.assertRaisesRegex(ValueError, "receipts"):
            drill(((3, "B", 300), LOG[1]))

    def test_overshoot(self):
        with self.assertRaisesRegex(ValueError, "receipts"):
            drill(target=5)

    def test_before_base(self):
        with self.assertRaisesRegex(ValueError, "target"):
            drill(target=1)


if __name__ == "__main__":
    print("Python", sys.version.split()[0], "SQLite", sqlite3.sqlite_version)
    print("Recovered rows and cents", drill())
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
