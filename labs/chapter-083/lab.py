"""Synthetic invoice snapshot loader. No filesystem or cloud data access."""
import csv
import hashlib
import io
import json
import re
import sqlite3
import unittest
from contextlib import closing

FILES = {"a.csv": b"line_id,cents\nA1,1200\nA2,800\n",
         "b.csv": b"line_id,cents\nB1,3000\nC1,-500\n"}


def manifest(files, count=4, total=4500):
    # The synthetic producer runs this before transfer.
    return {"schema": 1, "rows": count, "cents": total,
            "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}


EXPECTED = manifest(FILES)


def database():
    db = sqlite3.connect(":memory:", autocommit=False)
    db.executescript("""
        CREATE TABLE receipts(batch TEXT PRIMARY KEY, spec TEXT NOT NULL) STRICT;
        CREATE TABLE staged(batch TEXT, line_id TEXT, cents INTEGER NOT NULL,
                            source TEXT NOT NULL, record_no INTEGER NOT NULL,
                            PRIMARY KEY(batch, line_id)) STRICT;
    """)
    db.commit()
    return db


def load(db, batch, spec, files):
    if spec["schema"] != 1 or not files or set(files) != set(spec["files"]):
        raise ValueError("schema or inventory mismatch")
    for name, payload in files.items():
        if hashlib.sha256(payload).hexdigest() != spec["files"][name]:
            raise ValueError("content mismatch")
    identity = json.dumps(spec, sort_keys=True)
    with db:
        prior = db.execute("SELECT spec FROM receipts WHERE batch=?", (batch,)).fetchone()
        if prior:
            if prior[0] != identity:
                raise ValueError("batch identity conflict")
            return "already accepted"
        for name in sorted(files):
            stream = io.StringIO(files[name].decode("utf-8"), newline="")
            reader = csv.reader(stream, strict=True)
            if next(reader, None) != ["line_id", "cents"]:
                raise ValueError("unexpected header")
            for number, row in enumerate(reader, 1):
                if (len(row) != 2 or not re.fullmatch("[A-Z][0-9]{1,6}", row[0])
                        or not re.fullmatch("-?[0-9]{1,10}", row[1])):
                    raise ValueError("invalid record")
                db.execute("INSERT INTO staged VALUES (?,?,?,?,?)",
                           (batch, row[0], int(row[1]), name, number))
        actual = db.execute("SELECT COUNT(*), SUM(cents) FROM staged WHERE batch=?",
                            (batch,)).fetchone()
        if not actual[0] or actual != (spec["rows"], spec["cents"]):
            raise ValueError("control mismatch")
        db.execute("INSERT INTO receipts VALUES (?,?)", (batch, identity))
    return "accepted"


class Loader(unittest.TestCase):
    def setUp(self):
        self.db = database()
        self.addCleanup(self.db.close)

    def check_empty(self):
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM staged").fetchone(), (0,))
        self.assertIsNone(self.db.execute("SELECT * FROM receipts").fetchone())

    def test_replay(self):
        self.assertEqual(load(self.db, "42", EXPECTED, FILES), "accepted")
        self.assertEqual(load(self.db, "42", EXPECTED, FILES), "already accepted")
        self.assertEqual(self.db.execute("SELECT COUNT(*), SUM(cents) FROM staged").fetchone(),
                         (4, 4500))

    def test_inventory(self):
        for files in [{"a.csv": FILES["a.csv"]}, FILES | {"extra.csv": b""}]:
            with self.assertRaisesRegex(ValueError, "inventory"):
                load(self.db, "42", EXPECTED, files)

    def test_changed_bytes(self):
        with self.assertRaisesRegex(ValueError, "content"):
            load(self.db, "42", EXPECTED, FILES | {"b.csv": FILES["b.csv"] + b"\n"})

    def test_malformed_and_retry(self):
        bad = FILES | {"b.csv": b"line_id,cents\nB1,3.00\n"}
        with self.assertRaisesRegex(ValueError, "record"):
            load(self.db, "42", manifest(bad), bad)
        self.check_empty()
        self.assertEqual(load(self.db, "42", EXPECTED, FILES), "accepted")

    def test_duplicate(self):
        bad = FILES | {"b.csv": FILES["b.csv"].replace(b"B1", b"A1")}
        with self.assertRaises(sqlite3.IntegrityError):
            load(self.db, "42", manifest(bad), bad)
        self.check_empty()

    def test_controls(self):
        for spec in [manifest(FILES, count=3), manifest(FILES, total=4499)]:
            with self.assertRaisesRegex(ValueError, "control"):
                load(self.db, "42", spec, FILES)
            self.check_empty()

    def test_conflict(self):
        load(self.db, "42", EXPECTED, FILES)
        with self.assertRaisesRegex(ValueError, "identity"):
            load(self.db, "42", manifest(FILES, count=5), FILES)

    def test_header(self):
        bad = FILES | {"b.csv": b"cents,line_id\n3000,B1\n"}
        with self.assertRaisesRegex(ValueError, "header"):
            load(self.db, "42", manifest(bad), bad)
        self.check_empty()


if __name__ == "__main__":
    with closing(database()) as db:
        for _ in range(2):
            print(load(db, "42", EXPECTED, FILES), flush=True)
        print(db.execute("SELECT source, COUNT(*), SUM(cents) FROM staged "
                         "GROUP BY source ORDER BY source").fetchall(), flush=True)
    unittest.main(verbosity=2)
