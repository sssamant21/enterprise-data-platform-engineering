"""Offline policy exercise. No database operations."""
import sys
import unittest


def assess(ack, flushed, replayed, budget, *, fenced=True, lineage=True):
    if fenced is not True or lineage is not True:
        return "HOLD"
    if any(type(x) is not int or x < 0 for x in
           (ack, flushed, replayed, budget)):
        return "HOLD"
    if not replayed <= flushed <= ack:
        return "RECONCILE"
    if ack - flushed > budget:
        return "SEEK_COPY"
    if replayed < flushed:
        return "WAIT"
    return "REVIEW"


class Policy(unittest.TestCase):
    def test_partition(self):
        self.assertEqual(assess(8, 8, 8, 0, fenced=False), "HOLD")

    def test_lineage(self):
        self.assertEqual(assess(8, 8, 8, 0, lineage=None), "HOLD")

    def test_unknown(self):
        for value in (None, -1, True, 1.5):
            self.assertEqual(assess(value, 8, 8, 0), "HOLD")

    def test_conflict(self):
        for f, r in [(9, 8), (7, 8)]:
            self.assertEqual(assess(8, f, r, 0), "RECONCILE")

    def test_missing(self):
        self.assertEqual(assess(500, 498, 498, 0), "SEEK_COPY")

    def test_recovery(self):
        self.assertEqual([assess(500, 500, r, 0) for r in (497, 500)],
                         ["WAIT", "REVIEW"])

    def test_boundary(self):
        self.assertEqual(assess(500, 498, 498, 2), "REVIEW")

    def test_grid(self):
        for f in range(11):
            for r in range(11):
                for b in range(11):
                    actual = assess(10, f, r, b)
                    self.assertEqual(actual == "REVIEW", r == f and f + b >= 10)


if __name__ == "__main__":
    print(sys.version.split()[0], flush=True)
    for name, f, r in [("A", 500, 497), ("B", 498, 498), ("A-ready", 500, 500)]:
        print(name, assess(500, f, r, 0), flush=True)
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
