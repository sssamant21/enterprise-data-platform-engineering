"""Synthetic single-bin ledger. Each accepted movement has one durable receipt."""
import sqlite3
import unittest


def apply(db, event_id, seq, delta, interrupt=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        receipt = db.execute("SELECT seq,delta,balance FROM receipt WHERE id=?",
                             (event_id,)).fetchone()
        if receipt:
            if receipt[:2] != (seq, delta):
                raise ValueError("identity conflict")
            return receipt[2]
        version, balance = db.execute("SELECT seq,balance FROM bin").fetchone()
        if seq != version + 1:
            raise ValueError("unexpected sequence")
        balance += delta
        if balance < 0:
            raise ValueError("insufficient stock")
        db.execute("UPDATE bin SET seq=?,balance=?", (seq, balance))
        if interrupt:
            raise RuntimeError("before receipt")
        db.execute("INSERT INTO receipt VALUES (?,?,?,?)", (event_id, seq, delta, balance))
    return balance


class Movement(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE bin(seq INTEGER, balance INTEGER);
            INSERT INTO bin VALUES (0,2);
            CREATE TABLE receipt(id TEXT PRIMARY KEY, seq INTEGER UNIQUE, delta INTEGER,
                                 balance INTEGER);
        """)

    def test_gap_then_retry(self):
        with self.assertRaisesRegex(ValueError, "sequence"):
            apply(self.db, "pick", 2, -4)
        self.assertEqual(apply(self.db, "arrival", 1, 5), 7)
        self.assertEqual(apply(self.db, "pick", 2, -4), 3)

    def test_original_receipt(self):
        apply(self.db, "arrival", 1, 5)
        apply(self.db, "pick", 2, -4)
        self.assertEqual(apply(self.db, "arrival", 1, 5), 7)
        self.assertEqual(self.db.execute("SELECT * FROM bin").fetchone(), (2, 3))

    def test_conflicting_intent(self):
        apply(self.db, "arrival", 1, 5)
        with self.assertRaisesRegex(ValueError, "identity conflict"):
            apply(self.db, "arrival", 1, 6)

    def test_competing_identity(self):
        apply(self.db, "arrival", 1, 5)
        with self.assertRaisesRegex(ValueError, "sequence"):
            apply(self.db, "other", 1, 5)

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            apply(self.db, "arrival", 1, 5, interrupt=True)
        self.assertEqual(self.db.execute("SELECT * FROM bin").fetchone(), (0, 2))
        self.assertEqual(apply(self.db, "arrival", 1, 5), 7)

    def test_negative_balance(self):
        with self.assertRaisesRegex(ValueError, "stock"):
            apply(self.db, "pick", 1, -3)
        self.assertEqual(self.db.execute("SELECT count(*) FROM receipt").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
