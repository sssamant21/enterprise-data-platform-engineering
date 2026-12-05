"""Normalize synthetic order lines and preserve the agreed price."""
from contextlib import closing
import sqlite3
import unittest


def fixture():
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE buyer(id TEXT PRIMARY KEY, name TEXT NOT NULL) STRICT;
        CREATE TABLE product(sku TEXT PRIMARY KEY, list_cents INTEGER NOT NULL
            CHECK(list_cents >= 0)) STRICT;
        CREATE TABLE orders(id TEXT PRIMARY KEY, buyer_id TEXT NOT NULL
            REFERENCES buyer(id)) STRICT;
        CREATE TABLE line(order_id TEXT NOT NULL REFERENCES orders(id),
            line_no INTEGER NOT NULL CHECK(line_no > 0),
            sku TEXT NOT NULL REFERENCES product(sku),
            qty INTEGER NOT NULL CHECK(qty > 0),
            agreed_cents INTEGER NOT NULL CHECK(agreed_cents >= 0),
            PRIMARY KEY(order_id, line_no)) STRICT;
        INSERT INTO buyer VALUES ('B1','West Depot');
        INSERT INTO product VALUES ('P1',500);
        INSERT INTO orders VALUES ('O1','B1');
        INSERT INTO line VALUES ('O1',1,'P1',2,450), ('O1',2,'P1',1,400);
        CREATE VIEW detail AS
            SELECT l.order_id, l.line_no, b.name, l.sku, p.list_cents,
                   l.qty, l.agreed_cents
            FROM line AS l JOIN orders AS o ON o.id=l.order_id
            JOIN buyer AS b ON b.id=o.buyer_id
            JOIN product AS p ON p.sku=l.sku;
    """)
    return db


def summary(db):
    return db.execute("SELECT COUNT(*), SUM(qty*agreed_cents) FROM detail").fetchone()


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.db = fixture()
        self.addCleanup(self.db.close)

    def test_join_preserves_lines(self):
        self.assertEqual(summary(self.db), (2, 1300))
        self.assertEqual(self.db.execute("SELECT line_no FROM detail ORDER BY line_no").fetchall(),
                         [(1,), (2,)])

    def test_price_change(self):
        self.db.execute("UPDATE product SET list_cents=600 WHERE sku='P1'")
        self.assertEqual(summary(self.db), (2, 1300))
        self.assertEqual(self.db.execute("SELECT DISTINCT list_cents FROM detail").fetchall(), [(600,)])

    def test_rename(self):
        self.db.execute("UPDATE buyer SET name='West Hub' WHERE id='B1'")
        self.assertEqual(self.db.execute("SELECT DISTINCT name FROM detail").fetchall(), [("West Hub",)])

    def test_duplicate_line(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO line VALUES ('O1',1,'P1',1,400)")

    def test_orphan(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO line VALUES ('O1',3,'missing',1,400)")

    def test_rollback(self):
        with self.assertRaises(sqlite3.IntegrityError), self.db:
            self.db.execute("INSERT INTO line VALUES ('O1',3,'P1',1,400)")
            self.db.execute("INSERT INTO line VALUES ('O1',4,'P1',0,400)")
        self.assertEqual(summary(self.db), (2, 1300))


if __name__ == "__main__":
    with closing(fixture()) as db:
        print("Before catalog update:", summary(db))
        db.execute("UPDATE product SET list_cents=600 WHERE sku='P1'")
        print("After catalog update:", summary(db))
