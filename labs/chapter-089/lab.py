"""Synthetic recovery drill. All times are elapsed minutes, amounts USD cents."""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Plan:
    days: int = 2
    age: int = 1560       # clean point to incident declaration
    capture: int = 20     # declaration to isolated candidate
    replay: int = 35
    verify: int = 15
    switch: int = 10
    rto: int = 90
    reserve: int = 120
    active_gib: int = 500
    churn_gib: int = 12   # new historical bytes per day, in GiB


def assess(p):
    if any(type(x) is not int or x < 0 for x in vars(p).values()) or p.days > 90:
        raise ValueError("invalid permanent table scenario")
    margin = p.days * 1440 - p.age - p.capture
    elapsed = p.capture + p.replay + p.verify + p.switch
    return (margin, elapsed, margin > p.reserve and elapsed <= p.rto,
            p.active_gib + p.churn_gib * (p.days + 7))


# Authoritative opening balances and independently approved adjustments.
BASE = {"East": 2000, "West": 2500}
EVENTS = [(1, "East", 300), (2, "West", -200)]
CONTROL = {"East": 2300, "West": 2300}


def rebuild(events, cutoff=2):
    candidate = BASE.copy()
    seen = {}
    for seq, region, amount in events:
        if type(seq) is not int or not 1 <= seq <= cutoff:
            raise ValueError("outside approved range")
        if region not in BASE or type(amount) is not int:
            raise ValueError("invalid adjustment")
        if seq in seen:
            if seen[seq] != (region, amount):
                raise ValueError("conflicting replay")
            continue
        seen[seq] = (region, amount)
        candidate[region] += amount
    if set(seen) != set(range(1, cutoff + 1)):
        raise ValueError("missing adjustment")
    if candidate != CONTROL:
        raise ValueError("regional mismatch")
    return candidate


class Drill(unittest.TestCase):
    def test_window(self):
        self.assertEqual(assess(Plan(days=1)), (-140, 80, False, 596))
        self.assertEqual(assess(Plan()), (1300, 80, True, 608))

    def test_reserve(self):
        self.assertFalse(assess(Plan(age=2740))[2])

    def test_slow_replay(self):
        self.assertFalse(assess(Plan(replay=50))[2])

    def test_invalid(self):
        for days in (-1, 91):
            with self.assertRaises(ValueError):
                assess(Plan(days=days))

    def test_retry(self):
        self.assertEqual(rebuild(EVENTS[::-1] + EVENTS), CONTROL)
        self.assertEqual(BASE, {"East": 2000, "West": 2500})

    def test_gap_then_recovery(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            rebuild(EVENTS[:1])
        self.assertEqual(rebuild(EVENTS), CONTROL)

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            rebuild(EVENTS + [(1, "East", 301)])

    def test_wrong_allocation(self):
        with self.assertRaisesRegex(ValueError, "regional"):
            rebuild([(1, "East", 400), (2, "West", -300)])

    def test_future(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            rebuild(EVENTS + [(3, "West", 100)])


if __name__ == "__main__":
    for days in (1, 2, 7):
        print(days, assess(Plan(days=days)), flush=True)
    print("candidate", rebuild(EVENTS), flush=True)
    unittest.main(verbosity=2)
