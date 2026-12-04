"""Compare synthetic board designs under explicit acceptance limits."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Option:
    name: str
    latency_ms: int | None
    age_s: int | None
    monthly_usd: int


OPTIONS = (
    Option("primary", 310, 0, 800),
    Option("replica", 175, 8, 1100),
    Option("projection", 90, 24, 950),
)


def issues(option, max_latency_ms, max_age_s):
    problems = []
    for label, value, limit in (("latency", option.latency_ms, max_latency_ms),
                                ("age", option.age_s, max_age_s)):
        if type(limit) is not int or limit < 0:
            raise ValueError("limits must be nonnegative integers")
        if value is None:
            problems.append(f"{label} unknown")
        elif type(value) is not int or value < 0:
            raise ValueError("measurements must be nonnegative integers or None")
        elif value > limit:
            problems.append(f"{label} exceeds limit")
    if type(option.monthly_usd) is not int or option.monthly_usd < 0:
        raise ValueError("invalid monthly cost")
    return problems


def cheapest(options, max_latency_ms, max_age_s):
    feasible = [o for o in options if not issues(o, max_latency_ms, max_age_s)]
    if not feasible:
        return []
    lowest = min(o.monthly_usd for o in feasible)
    return sorted(o.name for o in feasible if o.monthly_usd == lowest)


class DecisionTests(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(cheapest(OPTIONS, 200, 10), ["replica"])

    def test_relaxed_age(self):
        self.assertEqual(cheapest(OPTIONS, 200, 30), ["projection"])

    def test_exact_limits(self):
        self.assertEqual(issues(OPTIONS[1], 175, 8), [])

    def test_missing_evidence(self):
        self.assertEqual(issues(replace(OPTIONS[1], age_s=None), 200, 10), ["age unknown"])

    def test_empty_and_tied_choices(self):
        self.assertEqual(cheapest(OPTIONS, 50, 1), [])
        tied = replace(OPTIONS[2], monthly_usd=1100)
        self.assertEqual(cheapest((OPTIONS[1], tied), 200, 30), ["projection", "replica"])

    def test_negative_measurement(self):
        with self.assertRaises(ValueError):
            issues(replace(OPTIONS[2], age_s=-1), 200, 30)


if __name__ == "__main__":
    for age in (10, 30):
        print(f"Age limit {age}s:", cheapest(OPTIONS, 200, age))
