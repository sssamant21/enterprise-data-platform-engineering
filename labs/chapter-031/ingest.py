"""Single producer, immutable shipment IDs, one SQLite destination."""
import csv
import hashlib
import io
import re
import sqlite3
import unittest

DATA = b'id,units,note\r\n001,3,"dock,\r\nwest"\r\n002,5,east\r\n'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(db, batch, data, expected, count, total, fail=False):
    if sha(data) != expected:
        raise ValueError("digest")
    reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    if next(reader, None) != ["id", "units", "note"]:
        raise ValueError("header")
    rows = []
    for key, units, note in reader:
        if not re.fullmatch("[0-9]{3}", key) or not re.fullmatch("[1-9][0-9]{0,5}", units):
            raise ValueError("field")
        rows.append((key, int(units), note, batch))
    if (len(rows), sum(row[1] for row in rows)) != (count, total):
        raise ValueError("controls")
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT digest FROM receipt WHERE batch=?", (batch,)).fetchone()
        if old:
            if old != (expected,):
                raise ValueError("batch conflict")
            return "replay"
        db.executemany("INSERT INTO shipment VALUES (?,?,?,?)", rows)
        if fail:
            raise RuntimeError("interrupted")
        db.execute("INSERT INTO receipt VALUES (?,?)", (batch, expected))
    return "committed"


class Delivery(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE shipment(id TEXT PRIMARY KEY, units INTEGER, note TEXT, batch TEXT);
            CREATE TABLE receipt(batch TEXT PRIMARY KEY, digest TEXT);
        """)

    def send(self, data=DATA, **kwargs):
        return load(self.db, "B1", data, sha(data), 2, 8, **kwargs)

    def test_csv(self):
        self.assertEqual(self.send(), "committed")
        self.assertEqual(self.db.execute("SELECT id,note FROM shipment ORDER BY id").fetchone(),
                         ("001", "dock,\r\nwest"))

    def test_lost_ack(self):
        self.send()
        self.assertEqual(self.send(), "replay")
        self.assertEqual(self.db.execute("SELECT sum(units) FROM shipment").fetchone(), (8,))

    def test_conflict(self):
        self.send()
        with self.assertRaisesRegex(ValueError, "batch conflict"):
            self.send(DATA.replace(b"east", b"north"))

    def test_digest(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            load(self.db, "B1", DATA[:-2], sha(DATA), 2, 8)

    def test_controls(self):
        with self.assertRaisesRegex(ValueError, "controls"):
            load(self.db, "B1", DATA, sha(DATA), 2, 9)

    def test_invalid_units(self):
        with self.assertRaisesRegex(ValueError, "field"):
            self.send(DATA.replace(b",3,", b",3.0,"))

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.send(DATA.replace(b"002", b"001"))
        self.assertEqual(self.db.execute("SELECT count(*) FROM shipment").fetchone(), (0,))

    def test_recovery(self):
        with self.assertRaises(RuntimeError):
            self.send(fail=True)
        self.assertEqual(self.db.execute("SELECT count(*) FROM receipt").fetchone(), (0,))
        self.assertEqual(self.send(), "committed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
