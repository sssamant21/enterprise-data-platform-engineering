"""Evaluate a title boost against three synthetic service tasks."""
import sqlite3
import unittest

DOCUMENTS = [
    (1, "A", "Service bulletin", "scanner reset"),
    (2, "A", "Scanner reset", "operator procedure"),
    (3, "A", "Parts catalog", "printer calibration"),
    (4, "A", "Printer calibration", "technician procedure"),
    (5, "A", "Emergency procedure", "battery smoke"),
    (6, "A", "Battery smoke", "training calendar"),
    (7, "B", "Battery smoke", "emergency procedure"),
]
# Each task has one approved answer, judged independently of field weights.
TASKS = [("scanner AND reset", 2), ("printer AND calibration", 4),
         ("battery AND smoke", 5)]


def rank(db, expression, title_weight, tenant="A"):
    rows = db.execute("""
        SELECT rowid FROM manuals
        WHERE manuals MATCH ? AND tenant = ?
        ORDER BY bm25(manuals, ?, 1.0, 0.0), rowid
        LIMIT 2
    """, (expression, tenant, title_weight))
    return [row[0] for row in rows]


def reciprocal_rank(hits, answer):
    return 1 / (hits.index(answer) + 1) if answer in hits else 0.0


def evaluate(db, weight):
    scores = [reciprocal_rank(rank(db, query, weight), answer)
              for query, answer in TASKS]
    return scores, sum(scores) / len(scores)


class RelevanceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("""
            CREATE VIRTUAL TABLE manuals USING fts5(title, body, tenant UNINDEXED)
        """)
        with self.db:
            self.db.executemany("INSERT INTO manuals(rowid, title, body, tenant) VALUES (?, ?, ?, ?)",
                                [(key, title, body, tenant) for key, tenant, title, body in DOCUMENTS])

    def test_baseline(self):
        scores, mean = evaluate(self.db, 1.0)
        self.assertEqual(scores, [0.5, 0.5, 1.0])
        self.assertAlmostEqual(mean, 2 / 3)

    def test_candidate(self):
        scores, mean = evaluate(self.db, 5.0)
        self.assertEqual(scores, [1.0, 1.0, 0.5])
        self.assertAlmostEqual(mean, 5 / 6)

    def test_critical_regression_and_reversal(self):
        query, answer = TASKS[2]
        self.assertNotEqual(rank(self.db, query, 5.0)[0], answer)
        self.assertEqual(rank(self.db, query, 1.0)[0], answer)

    def test_tenant_scope(self):
        query, _ = TASKS[2]
        self.assertEqual(rank(self.db, query, 5.0, "B"), [7])
        self.assertEqual(rank(self.db, query, 5.0, "A"), [6, 5])

    def test_missing_candidate(self):
        hits = rank(self.db, "scanner AND turbine", 5.0)
        self.assertEqual(hits, [])
        self.assertEqual(reciprocal_rank(hits, 2), 0.0)

    def test_membership_preserved(self):
        for query, _ in TASKS:
            self.assertCountEqual(rank(self.db, query, 1.0), rank(self.db, query, 5.0))


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
