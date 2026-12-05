"""Quality-gated publication of a synthetic shift total."""
from collections import Counter
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Batch:
    run: str
    roster_version: str
    counts_version: str
    expected: tuple
    rows: tuple


def publish(catalog, batch):
    if not batch.expected or len(set(batch.expected)) != len(batch.expected):
        raise ValueError("invalid roster")
    observed = Counter(site for site, _ in batch.rows)
    issues = []
    for site in sorted(set(batch.expected) - observed.keys()):
        issues.append("missing " + site)
    for site, frequency in sorted(observed.items()):
        if site not in batch.expected:
            issues.append("unexpected " + site)
        if frequency > 1:
            issues.append("duplicate " + site)
    if any(type(n) is not int or n < 0 for _, n in batch.rows):
        issues.append("invalid carton count")
    if issues:
        raise ValueError(", ".join(issues))
    record = (batch, "sum-cartons/v1", sum(n for _, n in batch.rows))
    if batch.run in catalog and catalog[batch.run] != record:
        raise ValueError("run identity conflict")
    catalog[batch.run] = record
    return record[2]


GOOD = Batch("R1", "roster/4", "counts/7", ("A", "B", "C"),
             (("A", 12), ("B", 12), ("C", 6)))
BAD = replace(GOOD, run="R2", counts_version="counts/8",
              rows=(("A", 12), ("A", 12), ("C", 6)))


class QualityTests(unittest.TestCase):
    def test_evidence(self):
        catalog = {}
        self.assertEqual(publish(catalog, GOOD), 30)
        self.assertEqual(catalog["R1"], (GOOD, "sum-cartons/v1", 30))

    def test_offsetting_errors(self):
        catalog = {}
        publish(catalog, GOOD)
        with self.assertRaisesRegex(ValueError, "missing B, duplicate A"):
            publish(catalog, BAD)
        self.assertEqual(list(catalog), ["R1"])

    def test_corrected_snapshot(self):
        catalog = {}
        repaired = replace(BAD, run="R3", counts_version="counts/9", rows=GOOD.rows)
        self.assertEqual(publish(catalog, repaired), 30)
        self.assertEqual(catalog["R3"][0].counts_version, "counts/9")

    def test_replay_and_conflict(self):
        catalog = {}
        publish(catalog, GOOD)
        publish(catalog, GOOD)
        with self.assertRaisesRegex(ValueError, "conflict"):
            publish(catalog, replace(GOOD, counts_version="counts/9"))
        self.assertEqual(len(catalog), 1)

    def test_zero_and_invalid(self):
        self.assertEqual(publish({}, replace(GOOD, rows=(("A", 0), ("B", 0), ("C", 0)))), 0)
        with self.assertRaisesRegex(ValueError, "invalid carton"):
            publish({}, replace(GOOD, rows=(("A", True), ("B", 12), ("C", 6))))

    def test_unexpected_site(self):
        with self.assertRaisesRegex(ValueError, "unexpected D"):
            publish({}, replace(GOOD, rows=GOOD.rows + (("D", 1),)))


if __name__ == "__main__":
    catalog = {}
    print("Published R1:", publish(catalog, GOOD), "cartons")
    try:
        publish(catalog, BAD)
    except ValueError as error:
        print("Held R2:", error)
    print("Published runs:", sorted(catalog))
