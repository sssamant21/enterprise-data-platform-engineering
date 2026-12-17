"""Local recovery drill using only disposable SQLite files."""
import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

EXPECTED = [("east", 7), ("west", 5)]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def balances(db):
    return db.execute("SELECT depot, units FROM stock ORDER BY depot").fetchall()


def validate(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("structural failure")
    if db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("orphan stock")
    if balances(db) != EXPECTED:
        raise ValueError("ledger mismatch")


def restore(source, trusted_digest, target):
    if digest(source) != trusted_digest:
        raise ValueError("digest mismatch")
    # Reserve a new path exclusively. A previous recovery must remain intact.
    target.touch(exist_ok=False)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as backup:
        with closing(sqlite3.connect(target)) as destination:
            backup.backup(destination)
    with closing(sqlite3.connect(target)) as reopened:
        validate(reopened)
        return balances(reopened)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.base = root / "base.db"
        self.target = root / "recovered.db"
        self.live = sqlite3.connect(root / "live.db")
        self.addCleanup(self.live.close)
        self.live.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE depot(name TEXT PRIMARY KEY) STRICT;
            CREATE TABLE stock(depot TEXT PRIMARY KEY REFERENCES depot(name),
                               units INTEGER NOT NULL CHECK(units >= 0)) STRICT;
            INSERT INTO depot VALUES ('east'), ('west');
            INSERT INTO stock VALUES ('east', 7), ('west', 5);
        """)
        with closing(sqlite3.connect(self.base)) as backup:
            self.live.backup(backup)
        self.trusted = digest(self.base)

    def test_restore_before_bad_update(self):
        with self.live:
            self.live.execute("UPDATE stock SET units = 0")
        self.assertEqual(restore(self.base, self.trusted, self.target), EXPECTED)
        self.assertEqual(balances(self.live), [("east", 0), ("west", 0)])

    def test_newer_receipt_needs_reconciliation(self):
        with self.live:
            self.live.execute("UPDATE stock SET units = units + 2 WHERE depot = 'west'")
        restored = restore(self.base, self.trusted, self.target)
        self.assertEqual(dict(balances(self.live))["west"] - dict(restored)["west"], 2)

    def test_damaged_copy_stops_before_restore(self):
        damaged = self.base.with_name("damaged.db")
        damaged.write_bytes(self.base.read_bytes()[:128])
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            restore(damaged, self.trusted, self.target)
        self.assertFalse(self.target.exists())

    def test_preserve_existing_target(self):
        self.target.write_bytes(b"prior drill")
        with self.assertRaises(FileExistsError):
            restore(self.base, self.trusted, self.target)
        self.assertEqual(self.target.read_bytes(), b"prior drill")

    def test_balanced_but_wrong(self):
        with self.live:
            self.live.execute("UPDATE stock SET units = 6")
        self.assertEqual(sum(units for _, units in balances(self.live)), 12)
        with self.assertRaisesRegex(ValueError, "ledger mismatch"):
            validate(self.live)

    def test_orphan_detected(self):
        self.live.execute("PRAGMA foreign_keys = OFF")
        with self.live:
            self.live.execute("INSERT INTO stock VALUES ('unknown', 1)")
        with self.assertRaisesRegex(ValueError, "orphan stock"):
            validate(self.live)


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
