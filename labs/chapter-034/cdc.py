"""One synthetic, ordered, dense delivery stream. Sequence numbers are not LSNs."""
import sqlite3
import unittest


def apply(db, seq, key, value, fail=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT pos FROM progress").fetchone()[0]
        if seq <= last:
            return "replay"
        if seq != last + 1:
            raise ValueError("missing delivery")
        if value is not None:
            op = value["op"]
            if op == "d":
                units = None
            elif op in ("r", "c", "u"):
                units = value["after"]["units"]
                if type(units) is not int or units < 0:
                    raise ValueError("invalid units")
            else:
                raise ValueError("unsupported operation")
            db.execute("INSERT INTO inventory VALUES (?,?) ON CONFLICT(sku) "
                       "DO UPDATE SET units=excluded.units", (key, units))
        if fail:
            raise RuntimeError("before checkpoint")
        db.execute("UPDATE progress SET pos=?", (seq,))
    return "applied"


class Capture(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE inventory(sku TEXT PRIMARY KEY, units INTEGER);
            CREATE TABLE progress(pos INTEGER);
            INSERT INTO progress VALUES (0);
        """)
        apply(self.db, 1, "A", {"op": "r", "after": {"units": 8}})

    def state(self):
        return (self.db.execute("SELECT pos FROM progress").fetchone()[0],
                self.db.execute("SELECT * FROM inventory WHERE units IS NOT NULL "
                                "ORDER BY sku").fetchall())

    def test_snapshot_and_tail(self):
        apply(self.db, 2, "A", {"op": "u", "after": {"units": 5}})
        apply(self.db, 3, "B", {"op": "c", "after": {"units": 0}})
        self.assertEqual(self.state(), (3, [("A", 5), ("B", 0)]))

    def test_delete_and_tombstone(self):
        apply(self.db, 2, "A", {"op": "d"})
        self.assertEqual(self.state(), (2, []))
        apply(self.db, 3, "A", None)
        self.assertEqual(self.state(), (3, []))

    def test_old_replay(self):
        apply(self.db, 2, "A", {"op": "d"})
        result = apply(self.db, 1, "A", {"op": "r", "after": {"units": 8}})
        self.assertEqual(result, "replay")
        self.assertEqual(self.state(), (2, []))

    def test_gap(self):
        with self.assertRaisesRegex(ValueError, "missing delivery"):
            apply(self.db, 3, "A", None)
        self.assertEqual(self.state(), (1, [("A", 8)]))

    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            apply(self.db, 2, "A", {"op": "d"}, fail=True)
        self.assertEqual(self.state(), (1, [("A", 8)]))
        apply(self.db, 2, "A", {"op": "d"})
        self.assertEqual(self.state(), (2, []))

    def test_unknown(self):
        with self.assertRaises(ValueError):
            apply(self.db, 2, "A", {"op": "?"})
        self.assertEqual(self.state(), (1, [("A", 8)]))

    def test_invalid_image(self):
        with self.assertRaises(ValueError):
            apply(self.db, 2, "A", {"op": "u", "after": {"units": None}})
        self.assertEqual(self.state(), (1, [("A", 8)]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
