"""Local federation and materialized release exercise, synthetic USD cents."""
from contextlib import closing
import sqlite3
import unittest

SCHEMA = """
ATTACH DATABASE ':memory:' AS billing;
ATTACH DATABASE ':memory:' AS cash;
CREATE TABLE billing.lines(tenant TEXT, invoice TEXT, line INTEGER, cents INTEGER,
                           PRIMARY KEY(tenant,invoice,line)) STRICT;
CREATE TABLE cash.payments(tenant TEXT, invoice TEXT, receipt INTEGER, cents INTEGER,
                           PRIMARY KEY(tenant,invoice,receipt)) STRICT;
INSERT INTO billing.lines VALUES ('A','01',1,2000),('A','01',2,2500),
                                 ('A','02',1,800),('B','01',1,900);
INSERT INTO cash.payments VALUES ('A','01',1,1000),('A','01',2,500),('B','01',1,900);
CREATE TABLE main.summary(rev INTEGER, tenant TEXT, invoice TEXT, balance INTEGER,
                          PRIMARY KEY(rev,tenant,invoice)) STRICT;
CREATE TABLE main.publication(rev INTEGER PRIMARY KEY, cutoff INTEGER NOT NULL);
"""
LIVE = """
WITH billed AS (
    SELECT tenant, invoice, SUM(cents) AS due FROM billing.lines
    WHERE tenant=? GROUP BY tenant, invoice
), paid AS (
    SELECT tenant, invoice, SUM(cents) AS amount FROM cash.payments
    WHERE tenant=? GROUP BY tenant, invoice
)
SELECT b.invoice, b.due-COALESCE(p.amount,0)
FROM billed b LEFT JOIN paid p USING(tenant,invoice) ORDER BY b.invoice
"""
CONTROL = {1: [("01", 3000), ("02", 800)], 2: [("01", 2600), ("02", 800)]}


def setup():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    return db


def live(db, tenant="A"):
    return db.execute(LIVE, (tenant, tenant)).fetchall()


def refresh(db, rev, cuts, fail=False):
    # Trusted fixture supplies the source cutoffs for one immutable input pair.
    if cuts != (rev * 10, rev * 10):
        raise ValueError("unaligned sources")
    with db:
        rows = live(db)
        if rows != CONTROL[rev]:
            raise ValueError("control mismatch")
        db.executemany("INSERT INTO main.summary VALUES (?,?,?,?)",
                       [(rev, "A", key, cents) for key, cents in rows])
        if fail:
            raise RuntimeError("interrupted refresh")
        db.execute("INSERT INTO main.publication VALUES (?,?)", (rev, cuts[0]))


def served(db, now):
    head = db.execute("SELECT rev,cutoff FROM main.publication ORDER BY rev DESC LIMIT 1").fetchone()
    if not head or not 0 <= now - head[1] <= 15:
        raise ValueError("no fresh release")
    return head[0], db.execute(
        "SELECT invoice,balance FROM main.summary WHERE rev=? AND tenant='A' ORDER BY invoice",
        (head[0],)).fetchall()


def advance(db):
    with db:
        db.execute("INSERT INTO cash.payments VALUES ('A','01',3,400)")


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = setup()
        self.addCleanup(self.db.close)
        refresh(self.db, 1, (10, 10))

    def test_equivalence(self):
        self.assertEqual(served(self.db, 10), (1, live(self.db)))

    def test_other_tenant(self):
        self.assertEqual(live(self.db, "B"), [("01", 0)])

    def test_fanout(self):
        wrong = self.db.execute("""
            SELECT SUM(l.cents)-SUM(p.cents) FROM billing.lines l
            JOIN cash.payments p USING(tenant,invoice)
            WHERE l.tenant='A' AND l.invoice='01'
        """).fetchone()
        self.assertEqual(wrong, (6000,))

    def test_refresh_retry(self):
        advance(self.db)
        with self.assertRaises(RuntimeError):
            refresh(self.db, 2, (20, 20), True)
        self.assertEqual(served(self.db, 20), (1, CONTROL[1]))
        refresh(self.db, 2, (20, 20))
        self.assertEqual(served(self.db, 21), (2, CONTROL[2]))

    def test_skew(self):
        with self.assertRaisesRegex(ValueError, "unaligned"):
            refresh(self.db, 2, (20, 10))

    def test_control(self):
        with self.assertRaisesRegex(ValueError, "control"):
            refresh(self.db, 2, (20, 20))

    def test_expiry(self):
        self.assertEqual(served(self.db, 25)[0], 1)
        with self.assertRaises(ValueError):
            served(self.db, 26)

    def test_source_outage(self):
        self.db.execute("DETACH DATABASE cash")
        with self.assertRaises(sqlite3.OperationalError):
            live(self.db)
        self.assertEqual(served(self.db, 20), (1, CONTROL[1]))


if __name__ == "__main__":
    with closing(setup()) as conn:
        refresh(conn, 1, (10, 10))
        advance(conn)
        print("live", live(conn), "published", served(conn, 20), flush=True)
        refresh(conn, 2, (20, 20))
        print("refreshed", served(conn, 21), flush=True)
    unittest.main(verbosity=2)
