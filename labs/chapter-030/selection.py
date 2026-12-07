"""Synthetic selection exercise. Costs in USD, latency in ms, lag in seconds."""
from dataclasses import dataclass, replace
from math import isfinite
import unittest


@dataclass(frozen=True)
class Option:
    name: str
    monthly: int
    setup: int
    order_p99: int
    search_p95: int
    relevance_pct: int
    fresh_pct: int
    isolation: bool


SHARED = Option("shared", 1200, 0, 180, 240, 92, 100, True)
REPLICA = Option("replica", 2100, 0, 120, 250, 91, 99, True)
SPECIALIST = Option("specialist", 3700, 12000, 110, 170, 97, 100, True)
OPTIONS = (SHARED, REPLICA, SPECIALIST)


def eligible(o):
    values = (o.monthly, o.setup, o.order_p99, o.search_p95,
              o.relevance_pct, o.fresh_pct)
    return (o.isolation is True
            and all(type(x) in (int, float) and isfinite(x) and x >= 0 for x in values)
            and o.order_p99 < 150 and o.search_p95 < 300
            and 90 <= o.relevance_pct <= 100 and 99 <= o.fresh_pct <= 100)


def shortlist(options, extra_orders=0):
    if type(extra_orders) is not int or extra_orders < 0:
        raise ValueError("expected a nonnegative monthly order count")
    costs = {}
    for o in options:
        if eligible(o):
            benefit = 8 * extra_orders if o.name == "specialist" else 0
            costs[o.name] = 12 * (o.monthly - benefit) + o.setup
    return sorted(k for k, v in costs.items() if v == min(costs.values()))


class Selection(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(shortlist(OPTIONS), ["replica"])

    def test_break_even(self):
        self.assertEqual(shortlist(OPTIONS, 324), ["replica"])
        self.assertEqual(shortlist(OPTIONS, 325), ["replica", "specialist"])
        self.assertEqual(shortlist(OPTIONS, 326), ["specialist"])

    def test_isolation(self):
        self.assertFalse(eligible(replace(SPECIALIST, isolation=False)))

    def test_missing_or_invalid(self):
        for value in (None, float("nan"), -1, True):
            self.assertFalse(eligible(replace(REPLICA, search_p95=value)))

    def test_limits(self):
        self.assertFalse(eligible(replace(REPLICA, order_p99=150)))
        self.assertFalse(eligible(replace(REPLICA, search_p95=300)))
        self.assertTrue(eligible(replace(REPLICA, relevance_pct=90, fresh_pct=99)))

    def test_no_candidate(self):
        self.assertEqual(shortlist((SHARED, replace(REPLICA, fresh_pct=98))), [])

    def test_bad_forecast(self):
        with self.assertRaises(ValueError):
            shortlist(OPTIONS, -1)


if __name__ == "__main__":
    for n in (0, 324, 325, 326):
        print(n, shortlist(OPTIONS, n), flush=True)
    unittest.main(verbosity=2)
