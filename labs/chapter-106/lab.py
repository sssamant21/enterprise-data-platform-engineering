"""Synthetic USD settlement by order across two in-memory SQLite databases."""
from contextlib import closing
import sqlite3
import unittest

RAW = """SELECT count(*),sum(l.cents),sum(p.cents)
         FROM main.lines l LEFT JOIN billing.payments p USING(tenant,oid)
         WHERE l.tenant=?"""

REPORT = """
WITH sales AS (
    SELECT tenant,oid,sum(cents) AS billed FROM main.lines
    WHERE tenant=:tenant GROUP BY tenant,oid
), paid AS (
    SELECT tenant,oid,sum(cents) AS received FROM billing.payments
    WHERE tenant=:tenant GROUP BY tenant,oid
), keys AS (
    SELECT tenant,oid FROM sales UNION SELECT tenant,oid FROM paid
)
SELECT k.oid,s.billed,coalesce(p.received,0)
FROM keys k LEFT JOIN sales s USING(tenant,oid)
LEFT JOIN paid p USING(tenant,oid)
ORDER BY k.oid
"""


def setup():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        ATTACH DATABASE ':memory:' AS billing;
        CREATE TABLE lines(tenant TEXT,oid TEXT,id TEXT,cents INTEGER NOT NULL,
            PRIMARY KEY(tenant,oid,id)) STRICT;
        CREATE TABLE billing.payments(tenant TEXT,oid TEXT,id TEXT,cents INTEGER NOT NULL,
            PRIMARY KEY(tenant,id)) STRICT;
        CREATE TABLE billing.manifest(release INTEGER PRIMARY KEY) STRICT;
        INSERT INTO billing.manifest VALUES(7);
        INSERT INTO lines VALUES ('A','x','1',600),('A','x','2',400),
            ('A','y','1',500),('B','x','1',800);
        INSERT INTO billing.payments VALUES ('A','x','a',450),('A','x','b',450),
            ('B','x','a',800);
    """)
    return db


def report(db, tenant):
    # Sales fixture is frozen at release 7. Inputs remain fixed during a read.
    if db.execute("SELECT release FROM billing.manifest").fetchall() != [(7,)]:
        raise ValueError("incompatible release")
    rows = db.execute(REPORT, {"tenant": tenant}).fetchall()
    if any(billed is None for _, billed, _ in rows):
        raise ValueError("payment without sales")
    return [(oid, billed, paid, billed - paid) for oid, billed, paid in rows]


class Settlement(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)

    def test_fanout(self):
        self.assertEqual(self.db.execute(RAW, ("A",)).fetchone(), (5, 2500, 1800))

    def test_equal_payments_and_unpaid_order(self):
        self.assertEqual(report(self.db, "A"), [("x", 1000, 900, 100), ("y", 500, 0, 500)])

    def test_scope(self):
        self.assertEqual(report(self.db, "B"), [("x", 800, 800, 0)])
        self.assertEqual(report(self.db, "C"), [])

    def test_replay(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO billing.payments VALUES ('A','x','a',450)")

    def test_refund(self):
        self.db.execute("INSERT INTO billing.payments VALUES ('A','x','c',-100)")
        self.assertEqual(report(self.db, "A")[0], ("x", 1000, 800, 200))

    def test_orphan(self):
        self.db.execute("INSERT INTO billing.payments VALUES ('A','z','c',50)")
        with self.assertRaisesRegex(ValueError, "without sales"):
            report(self.db, "A")

    def test_release_recovery(self):
        self.db.execute("UPDATE billing.manifest SET release=8")
        with self.assertRaisesRegex(ValueError, "incompatible"):
            report(self.db, "A")
        self.db.rollback()
        self.assertEqual(sum(r[3] for r in report(self.db, "A")), 600)

    def test_unavailable(self):
        self.db.execute("DETACH DATABASE billing")
        with self.assertRaises(sqlite3.OperationalError):
            report(self.db, "A")


if __name__ == "__main__":
    with closing(setup()) as db:
        print("raw", db.execute(RAW, ("A",)).fetchone(), flush=True)
        print("orders", report(db, "A"), flush=True)
    unittest.main(verbosity=2)
