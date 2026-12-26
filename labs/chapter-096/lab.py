"""Offline two-connection archival drill using SQLite WAL and a disposable restore."""
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = """
CREATE TABLE invoice(
    tenant TEXT, id INTEGER, closed_day INTEGER NOT NULL, cents INTEGER NOT NULL,
    PRIMARY KEY(tenant,id)
) STRICT;
CREATE TABLE item(
    tenant TEXT, invoice_id INTEGER, seq INTEGER, cents INTEGER NOT NULL,
    PRIMARY KEY(tenant,invoice_id,seq),
    FOREIGN KEY(tenant,invoice_id) REFERENCES invoice(tenant,id)
) STRICT;
"""
HEADERS = """SELECT tenant,id,closed_day,cents FROM invoice
             WHERE tenant='A' AND closed_day<30 ORDER BY id"""
LINES = """SELECT i.tenant,i.invoice_id,i.seq,i.cents FROM item i
           JOIN invoice h ON h.tenant=i.tenant AND h.id=i.invoice_id
           WHERE h.tenant='A' AND h.closed_day<30 ORDER BY i.invoice_id,i.seq"""
EXPECTED = ([("A", 1, 29, 1800)], [("A", 1, 1, 2000), ("A", 1, 2, -200)])


def extract(path, pinned=True):
    with closing(sqlite3.connect(path, isolation_level=None)) as reader, closing(
            sqlite3.connect(path, isolation_level=None)) as writer:
        if reader.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("WAL unavailable")
        reader.executescript(SCHEMA)
        reader.executescript("""
            INSERT INTO invoice VALUES ('A',1,29,1800),('A',2,30,700),('B',1,29,900);
            INSERT INTO item VALUES ('A',1,1,2000),('A',1,2,-200),
                                    ('A',2,1,700),('B',1,1,900);
        """)
        if pinned:
            reader.execute("BEGIN")
        headers = reader.execute(HEADERS).fetchall()
        writer.executescript("""
            BEGIN;
            UPDATE invoice SET cents=1900 WHERE tenant='A' AND id=1;
            INSERT INTO item VALUES ('A',1,3,100);
            COMMIT;
        """)
        lines = reader.execute(LINES).fetchall()
        if pinned:
            reader.execute("COMMIT")
        return headers, lines


def restore(headers, lines):
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        db.execute("BEGIN")
        try:
            db.executemany("INSERT INTO invoice VALUES (?,?,?,?)", headers)
            db.executemany("INSERT INTO item VALUES (?,?,?,?)", lines)
            invalid = db.execute("""
                SELECT h.id FROM invoice h LEFT JOIN item i
                ON h.tenant=i.tenant AND h.id=i.invoice_id
                GROUP BY h.tenant,h.id,h.cents
                HAVING COUNT(i.seq)=0 OR SUM(i.cents)<>h.cents
            """).fetchall()
            if invalid:
                raise ValueError("unbalanced invoice")
            actual = (db.execute("SELECT * FROM invoice ORDER BY tenant,id").fetchall(),
                      db.execute("SELECT * FROM item ORDER BY tenant,invoice_id,seq").fetchall())
            if actual != EXPECTED:
                raise ValueError("snapshot control")
            db.execute("COMMIT")
            return sum(row[3] for row in actual[0])
        except Exception:
            db.execute("ROLLBACK")
            raise


class Archive(unittest.TestCase):
    def test_snapshot(self):
        with TemporaryDirectory() as folder:
            result = extract(Path(folder) / "source.db")
            self.assertEqual(result, EXPECTED)
            self.assertEqual(restore(*result), 1800)

    def test_mixed_then_retry(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "unbalanced"):
                restore(*extract(Path(folder) / "mixed.db", False))
            self.assertEqual(restore(*extract(Path(folder) / "fresh.db")), 1800)

    def test_orphan(self):
        with self.assertRaises(sqlite3.IntegrityError):
            restore([], EXPECTED[1])

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            restore(EXPECTED[0], EXPECTED[1] * 2)

    def test_no_lines(self):
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            restore(EXPECTED[0], [])

    def test_balanced_substitution(self):
        with self.assertRaisesRegex(ValueError, "control"):
            restore(EXPECTED[0], [("A", 1, 1, 1900), ("A", 1, 2, -100)])

    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "control"):
            restore([], [])


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    with TemporaryDirectory() as folder:
        for pinned in (False, True):
            h, items = extract(Path(folder) / f"{pinned}.db", pinned)
            print("pinned", pinned, "header", h[0][3], "lines",
                  sum(row[3] for row in items), flush=True)
        print("restored cents", restore(h, items), flush=True)
    print("workspace removed", not Path(folder).exists(), flush=True)
    unittest.main(verbosity=2)
