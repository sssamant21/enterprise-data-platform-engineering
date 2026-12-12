"""Synthetic closed shipment manifest, destination receipts and quarantine."""
import sqlite3
import unittest


def consume(db, event, supported):
    identity, schema, units = event
    with db:
        receipt = db.execute("SELECT schema,units FROM applied WHERE id=?",
                             (identity,)).fetchone()
        if receipt:
            if receipt != (schema, units):
                raise ValueError("identity conflict")
            return "already applied"
        if schema not in supported:
            db.execute("INSERT OR IGNORE INTO held VALUES (?,?,?)", event)
            original = db.execute("SELECT schema,units FROM held WHERE id=?",
                                  (identity,)).fetchone()
            if original != (schema, units):
                raise ValueError("identity conflict")
            return "held"
        original = db.execute("SELECT schema,units FROM held WHERE id=?",
                              (identity,)).fetchone()
        if original and original != (schema, units):
            raise ValueError("identity conflict")
        db.execute("INSERT INTO applied VALUES (?,?,?)", event)
        return "applied"


def differences(db, manifest):
    actual = dict(db.execute("SELECT id,units FROM applied"))
    return {key: (manifest.get(key), actual.get(key))
            for key in sorted(manifest.keys() | actual.keys())
            if manifest.get(key) != actual.get(key)}


class Recovery(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for table in ("applied", "held"):
            self.db.execute(f"CREATE TABLE {table}(id TEXT PRIMARY KEY, schema INTEGER, units INTEGER NOT NULL)")
        self.manifest = {"A": 3, "B": 5}
        consume(self.db, ("A", 1, 3), {1})
        consume(self.db, ("B", 2, 5), {1})

    def test_missing(self):
        self.assertEqual(differences(self.db, self.manifest), {"B": (5, None)})

    def test_redrive(self):
        event = self.db.execute("SELECT * FROM held WHERE id='B'").fetchone()
        self.assertEqual(consume(self.db, event, {1, 2}), "applied")
        self.assertEqual(consume(self.db, event, {1, 2}), "already applied")
        self.assertEqual(differences(self.db, self.manifest), {})

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "identity conflict"):
            consume(self.db, ("B", 2, 6), {1, 2})
        self.assertEqual(differences(self.db, self.manifest), {"B": (5, None)})

    def test_repeated_failure(self):
        self.assertEqual(consume(self.db, ("B", 2, 5), {1}), "held")
        self.assertEqual(self.db.execute("SELECT count(*) FROM held").fetchone(), (1,))

    def test_equal_totals(self):
        consume(self.db, ("C", 1, 5), {1})
        self.assertEqual(self.db.execute("SELECT sum(units) FROM applied").fetchone(), (8,))
        self.assertEqual(differences(self.db, self.manifest),
                         {"B": (5, None), "C": (None, 5)})


if __name__ == "__main__":
    unittest.main(verbosity=2)
