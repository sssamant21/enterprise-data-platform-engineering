"""Compare explicit identifier and prose mappings on synthetic catalog rows."""
import re
import sqlite3
import unittest

ROWS = [
    (1, "A", "AX-007", "Café pump", "North Bay"),
    (2, "A", "AX 007", "Cafe filter", "North Bay"),
    (3, "A", "AX-7", "Water pump", "South Bay"),
    (4, "B", "AX-007", "Café pump", "East Bay"),
]


def code_key(value):
    if not re.fullmatch(r"[A-Za-z]{2}[- ][0-9]{1,3}", value):
        raise ValueError("invalid catalog code")
    return value.upper()


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE parts(
                id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, code TEXT NOT NULL,
                title TEXT NOT NULL, zone TEXT NOT NULL, UNIQUE(tenant, code)
            ) STRICT;
            CREATE VIRTUAL TABLE prose USING fts5(
                title, code, tokenize='unicode61 remove_diacritics 2'
            );
            CREATE VIRTUAL TABLE terms USING fts5vocab(prose, 'instance');
        """)
        with self.db:
            for row in ROWS:
                self.db.execute("INSERT INTO parts VALUES (?, ?, ?, ?, ?)", row)
            self.db.execute("INSERT INTO prose(rowid, title, code) SELECT id, title, code FROM parts")

    def lookup(self, tenant, code):
        return self.db.execute("SELECT id FROM parts WHERE tenant = ? AND code = ?",
                               (tenant, code_key(code))).fetchone()

    def search(self, expression):
        return self.db.execute("""
            SELECT p.id FROM prose JOIN parts p ON p.id = prose.rowid
            WHERE prose MATCH ? AND p.tenant = 'A' ORDER BY p.id
        """, (expression,)).fetchall()

    def test_tokens(self):
        tokens = self.db.execute("""
            SELECT term, offset FROM terms WHERE doc = 1 AND col = 'code' ORDER BY offset
        """).fetchall()
        self.assertEqual(tokens, [("ax", 0), ("007", 1)])

    def test_phrase_collision(self):
        self.assertEqual(self.search('code : "AX-007"'), [(1,), (2,)])

    def test_exact_scope_and_padding(self):
        self.assertEqual(self.lookup("A", "ax-007"), (1,))
        self.assertEqual(self.lookup("A", "AX 007"), (2,))
        self.assertEqual(self.lookup("A", "AX-7"), (3,))
        self.assertEqual(self.lookup("B", "AX-007"), (4,))
        self.assertIsNone(self.lookup("A", "AX-07"))

    def test_invalid_input(self):
        for value in ("AX007", " AX-007", "AX-００７"):
            with self.assertRaises(ValueError):
                self.lookup("A", value)

    def test_analyzer_migration(self):
        self.assertEqual(self.search("title : cafe"), [(1,), (2,)])
        self.db.execute("""
            CREATE VIRTUAL TABLE candidate USING fts5(
                title, tokenize='unicode61 remove_diacritics 0'
            )
        """)
        with self.db:
            self.db.execute("INSERT INTO candidate(rowid, title) SELECT id, title FROM parts")
        result = self.db.execute("""
            SELECT p.id FROM candidate JOIN parts p ON p.id = candidate.rowid
            WHERE candidate MATCH 'cafe' AND p.tenant = 'A' ORDER BY p.id
        """).fetchall()
        self.assertEqual(result, [(2,)])
        self.assertEqual(self.search("title : cafe"), [(1,), (2,)])

    def test_whole_zone_facet(self):
        groups = self.db.execute("""
            SELECT zone, count(*) FROM parts WHERE tenant = 'A' GROUP BY zone ORDER BY zone
        """).fetchall()
        self.assertEqual(groups, [("North Bay", 2), ("South Bay", 1)])


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
