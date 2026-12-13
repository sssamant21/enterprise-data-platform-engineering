"""Land JSON Lines, reconcile a closed manifest, publish and reopen receipts."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


def ingest(source, database, batch, manifest, interrupt=False):
    payload = source.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    rows = {}
    for line in payload.decode("utf-8").splitlines():
        record = json.loads(line)
        key, units = record["shipment"], record["units"]
        if type(key) is not str or not key or key in rows:
            raise ValueError("invalid or duplicate shipment")
        if type(units) is not int or units < 1:
            raise ValueError("invalid units")
        rows[key] = units
    if rows != manifest:
        raise ValueError("manifest mismatch")
    with closing(sqlite3.connect(database)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS receipt(batch TEXT PRIMARY KEY, digest TEXT);
            CREATE TABLE IF NOT EXISTS shipment(id TEXT PRIMARY KEY, units INTEGER, batch TEXT);
        """)
        with db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT digest FROM receipt WHERE batch=?", (batch,)).fetchone()
            if old:
                if old != (digest,):
                    raise ValueError("conflicting batch")
                return "replay"
            db.executemany("INSERT INTO shipment VALUES (?,?,?)",
                           ((key, units, batch) for key, units in rows.items()))
            if interrupt:
                raise RuntimeError("interrupted")
            db.execute("INSERT INTO receipt VALUES (?,?)", (batch, digest))
    return "committed"


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "landed.jsonl"
        self.database = Path(tmp.name) / "warehouse.db"
        self.source.write_bytes(b'{"shipment":"A","units":3}\n{"shipment":"B","units":5}\n')
        self.manifest = {"A": 3, "B": 5}

    def load(self, **kwargs):
        return ingest(self.source, self.database, "W1", self.manifest, **kwargs)

    def report(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute("SELECT count(*),sum(units) FROM shipment").fetchone()

    def test_publication_and_replay(self):
        self.assertEqual(self.load(), "committed")
        self.assertEqual(self.load(), "replay")
        self.assertEqual(self.report(), (2, 8))

    def test_rollback_and_restart(self):
        with self.assertRaises(RuntimeError):
            self.load(interrupt=True)
        self.assertEqual(self.report(), (0, None))
        self.assertEqual(self.load(), "committed")
        self.assertEqual(self.report(), (2, 8))

    def test_equal_total_substitution(self):
        self.source.write_bytes(self.source.read_bytes().replace(b'"B"', b'"C"'))
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.load()

    def test_duplicate(self):
        self.source.write_bytes(self.source.read_bytes().replace(b'"B"', b'"A"'))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.load()

    def test_changed_bytes(self):
        self.load()
        # Equivalent JSON content with different bytes on the first line.
        self.source.write_bytes(self.source.read_bytes().replace(b'"A"', b' "A"'))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.load()
        self.assertEqual(self.report(), (2, 8))


if __name__ == "__main__":
    unittest.main(verbosity=2)
