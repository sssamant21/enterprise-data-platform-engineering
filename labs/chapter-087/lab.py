"""Compare synthetic client snapshots in an isolated SQLite database."""
import sqlite3
import unittest
from contextlib import closing

# (tenant, client, status) and (tenant, client, plan)
REGISTRY = [("A", "01", "open"), ("A", "02", "closed"),
            ("B", "01", "open"), ("B", "03", "open")]
BILLING = [("A", "01", "plus"), ("A", "02", None),
           ("B", "01", "basic"), ("B", "03", "plus")]
GOOD = [("A", "01", "open", "plus"), ("A", "02", "closed", None),
        ("B", "01", "open", "basic"), ("B", "03", "open", "plus")]
BAD = [("A", "01", "closed", "plus"), ("A", "02", "closed", ""),
       ("B", "01", "open", "basic"), ("B", "04", "open", "plus")]

COMPARE = """
WITH expected AS (
  SELECT r.tenant, r.client, r.status, b.plan
  FROM registry r JOIN billing b USING (tenant, client)
)
SELECT COALESCE(e.tenant,c.tenant), COALESCE(e.client,c.client),
       CASE WHEN e.client IS NULL THEN 'extra'
            WHEN c.client IS NULL THEN 'missing'
            WHEN e.status IS DISTINCT FROM c.status
             AND e.plan IS DISTINCT FROM c.plan THEN 'status+plan'
            WHEN e.status IS DISTINCT FROM c.status THEN 'status'
            WHEN e.plan IS DISTINCT FROM c.plan THEN 'plan'
            ELSE 'match' END
FROM expected e FULL OUTER JOIN candidate c
ON e.tenant=c.tenant AND e.client=c.client
ORDER BY 1,2
"""


def reconcile(candidate, registry=REGISTRY, billing=BILLING,
              cuts=("R7", "R7", "R7"), expected_count=4):
    if len(cuts) != 3 or not cuts[0] or len(set(cuts)) != 1:
        raise ValueError("unaligned release")
    if not registry or len(registry) != expected_count:
        raise ValueError("registry control")
    with closing(sqlite3.connect(":memory:")) as db:
        for name, fields, rows in [
            ("registry", "status TEXT NOT NULL", registry),
            ("billing", "plan TEXT", billing),
            ("candidate", "status TEXT NOT NULL, plan TEXT", candidate),
        ]:
            db.execute(f"""CREATE TABLE {name}(
                tenant TEXT NOT NULL CHECK(length(trim(tenant))>0),
                client TEXT NOT NULL CHECK(length(trim(client))>0),
                {fields}, PRIMARY KEY(tenant,client)) STRICT""")
            marks = "?,?,?,?" if name == "candidate" else "?,?,?"
            db.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)
        gap = db.execute("""
            SELECT 1 FROM registry r FULL OUTER JOIN billing b
            ON r.tenant=b.tenant AND r.client=b.client
            WHERE r.client IS NULL OR b.client IS NULL LIMIT 1
        """).fetchone()
        if gap:
            raise ValueError("authority coverage")
        return db.execute(COMPARE).fetchall()


def decision(report):
    return "eligible" if report and all(r[2] == "match" for r in report) else "hold"


class Checks(unittest.TestCase):
    def test_equal_counts(self):
        self.assertEqual(len(BAD), len(GOOD))
        self.assertEqual(reconcile(BAD), [
            ("A", "01", "status"), ("A", "02", "plan"), ("B", "01", "match"),
            ("B", "03", "missing"), ("B", "04", "extra")])
        self.assertEqual(decision(reconcile(BAD)), "hold")

    def test_rebuild(self):
        self.assertEqual(decision(reconcile(GOOD[::-1])), "eligible")

    def test_null_vs_blank(self):
        self.assertEqual(reconcile(BAD)[1][2], "plan")
        self.assertEqual(reconcile(GOOD)[1][2], "match")

    def test_both_fields(self):
        self.assertEqual(reconcile([("A", "01", "closed", None)])[0][2], "status+plan")

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            reconcile(GOOD + GOOD[:1])

    def test_scope(self):
        with self.assertRaises(sqlite3.IntegrityError):
            reconcile([(" ", "01", "open", "plus")])

    def test_cut(self):
        with self.assertRaisesRegex(ValueError, "release"):
            reconcile(GOOD, cuts=("R7", "R6", "R7"))

    def test_missing_authority(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            reconcile(GOOD, billing=BILLING[:-1])

    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "control"):
            reconcile([], registry=[], billing=[], expected_count=0)
        self.assertEqual(decision(reconcile([])), "hold")


if __name__ == "__main__":
    for label, data in [("initial", BAD), ("rebuilt", GOOD)]:
        result = reconcile(data)
        print(label, result, decision(result), flush=True)
    unittest.main(verbosity=2)
