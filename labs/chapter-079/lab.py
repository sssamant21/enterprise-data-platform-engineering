"""Offline cache experiment. Each row is one scheduled application read."""
from collections import Counter
import unittest

# (cache outcome, elapsed milliseconds from scheduled arrival)
CONTROL = [("hit", 4)] * 950 + [("miss", 40)] * 50
CANDIDATE = [("hit", 3)] * 970 + [("miss", 40)] * 10 + [("timeout", 120)] * 20


def report(rows, scheduled=1000, seconds=10):
    if len(rows) != scheduled or scheduled <= 0 or seconds <= 0:
        raise ValueError("incomplete window or invalid duration")
    counts = Counter()
    times = []
    for outcome, ms in rows:
        if outcome not in ("hit", "miss", "timeout") or type(ms) is not int or ms < 0:
            raise ValueError("unexpected observation")
        counts[outcome] += 1
        times.append(ms)
    times.sort()
    answered = counts["hit"] + counts["miss"]
    good = sum(kind != "timeout" and ms <= 50 for kind, ms in rows)
    # Each miss and timeout starts one origin request, including late work.
    origin = counts["miss"] + counts["timeout"]
    return dict(hit_pct=100 * counts["hit"] / answered if answered else None,
                p99_ms=times[(99 * scheduled - 1) // 100],
                good_pct=100 * good / scheduled,
                origin_rps=origin / seconds,
                timeouts=counts["timeout"],
                accept=100 * good >= 99 * scheduled and origin <= 6 * seconds)


class Experiment(unittest.TestCase):
    def test_control(self):
        self.assertEqual(report(CONTROL), dict(hit_pct=95, p99_ms=40, good_pct=100,
                                               origin_rps=5, timeouts=0, accept=True))

    def test_regression(self):
        result = report(CANDIDATE)
        self.assertAlmostEqual(result["hit_pct"], 98.97959184)
        self.assertEqual(result["p99_ms"], 120)
        self.assertEqual(result["good_pct"], 98)
        self.assertEqual(result["origin_rps"], 3)
        self.assertFalse(result["accept"])

    def test_no_answers(self):
        self.assertIsNone(report([("timeout", 120)], 1)["hit_pct"])

    def test_boundary(self):
        rows = [("hit", 50)] * 99 + [("hit", 51)]
        self.assertEqual(report(rows, 100)["p99_ms"], 50)
        self.assertTrue(report(rows, 100)["accept"])

    def test_origin_limit(self):
        self.assertFalse(report([("miss", 30)] * 61, 61)["accept"])

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            report(CANDIDATE[:-20])

    def test_invalid(self):
        for row in [("other", 1), ("hit", -1)]:
            with self.assertRaises(ValueError):
                report([row], 1)


if __name__ == "__main__":
    for name, rows in [("control", CONTROL), ("candidate", CANDIDATE)]:
        print(name, report(rows), flush=True)
    unittest.main(verbosity=2)
