"""Replay synthetic opening windows. Each symbol is a scoped catalog key."""
import unittest
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Item:
    kib: int
    miss_ms: int
    valid_until: int


ITEMS = {
    "A": Item(6, 12, 90),
    "B": Item(2, 30, 90),
    "C": Item(2, 20, 90),
    "D": Item(2, 80, 30),
    "E": Item(2, 16, 90),
}
HISTORY = ("AAAAABCD", "AAAAABDE", "AAAAABCD", "AAAAABCDE")
OPENING = "AAABBCD"


def plan(history, budget_kib=6, max_reads=3, horizon=30):
    if not history or min(budget_kib, max_reads, horizon) < 0:
        raise ValueError("invalid history or limits")
    seen = Counter(key for window in history for key in set(window))

    def priority(key):
        item = ITEMS[key]
        return (-Fraction(seen[key] * item.miss_ms, len(history) * item.kib), key)

    selected = []
    for key in sorted(seen, key=priority):
        item = ITEMS[key]
        if len(selected) >= max_reads:
            break
        if item.valid_until > horizon and item.kib <= budget_kib:
            selected.append(key)
            budget_kib -= item.kib
    return selected


def replay(selected, requests, failed=()):
    ready = set(selected) - set(failed)
    misses = set(requests) - ready
    return len(misses), sum(ITEMS[key].miss_ms for key in misses), len(selected) + len(misses)


class PrewarmTests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(plan(HISTORY), ["B", "C", "E"])
        self.assertEqual(plan(HISTORY, max_reads=1), ["B"])
        self.assertEqual(plan(HISTORY, budget_kib=0), [])

    def test_repeat_burst(self):
        inflated = tuple(window + "A" * 100 for window in HISTORY)
        self.assertEqual(plan(inflated), plan(HISTORY))

    def test_deadline(self):
        self.assertNotIn("D", plan(HISTORY, horizon=30))
        self.assertEqual(plan(HISTORY, horizon=29)[0], "D")

    def test_holdout(self):
        self.assertEqual(replay([], OPENING), (4, 142, 4))
        self.assertEqual(replay(["A"], OPENING), (3, 130, 4))
        self.assertEqual(replay(plan(HISTORY), OPENING), (2, 92, 5))

    def test_partial_failure(self):
        selected = plan(HISTORY)
        self.assertEqual(replay(selected, OPENING, failed={"B"}), (3, 122, 6))
        self.assertEqual(replay(selected, OPENING), (2, 92, 5))

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            plan(())
        with self.assertRaises(ValueError):
            plan(HISTORY, budget_kib=-1)


if __name__ == "__main__":
    print("Plan:", plan(HISTORY), "Replay:", replay(plan(HISTORY), OPENING), flush=True)
    unittest.main(verbosity=2)
