"""Synthetic availability accounting. Each tick represents one second."""
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Incident:
    domain: str
    start: int
    stop: int


ZONES = ("A", "B", "C")
LOSS = Incident("A", 0, 600)
SHARED = Incident("directory", 300, 360)
DEMAND = (120,) * 600


def impact(demand, incidents, capacity=50):
    if type(capacity) is not int or capacity <= 0:
        raise ValueError("invalid capacity")
    if any(type(n) is not int or n < 0 for n in demand):
        raise ValueError("invalid demand")
    outages = tuple(incidents)
    for event in outages:
        if (event.domain not in (*ZONES, "directory")
                or type(event.start) is not int or type(event.stop) is not int
                or not 0 <= event.start < event.stop <= len(demand)):
            raise ValueError("invalid incident")
    bad = 0
    for t, offered in enumerate(demand):
        down = {e.domain for e in outages if e.start <= t < e.stop}
        healthy = sum(z not in down for z in ZONES)
        limit = 0 if "directory" in down else healthy * capacity
        bad += max(0, offered - limit)
    return bad


def window(eligible, bad):
    if type(eligible) is not int or type(bad) is not int or not 0 <= bad <= eligible:
        raise ValueError("invalid counts")
    if not eligible:
        return None
    return Fraction(eligible - bad, eligible), eligible // 1000 - bad


class Reliability(unittest.TestCase):
    def test_healthy(self):
        self.assertEqual(impact(DEMAND, []), 0)

    def test_overlap(self):
        self.assertEqual(impact(DEMAND, [LOSS]), 12000)
        self.assertEqual(impact(DEMAND, [SHARED]), 7200)
        self.assertEqual(impact(DEMAND, [LOSS, SHARED]), 18000)

    def test_repeated_signal(self):
        self.assertEqual(impact(DEMAND, [SHARED, LOSS, LOSS]), 18000)

    def test_recovery(self):
        self.assertEqual(impact([120, 120, 120], [Incident("A", 1, 2)]), 20)
        self.assertEqual(impact(DEMAND, [LOSS, SHARED], 60), 7200)

    def test_budget(self):
        self.assertEqual(window(20000000, 18000), (Fraction(9991, 10000), 2000))
        self.assertEqual(window(999, 1)[1], -1)
        self.assertEqual(window(1000, 1)[1], 0)
        self.assertIsNone(window(0, 0))

    def test_weighting(self):
        self.assertEqual(impact([20, 120], [Incident("A", 0, 1)]), 0)
        self.assertEqual(impact([20, 120], [Incident("A", 1, 2)]), 20)

    def test_invalid(self):
        for event in (Incident("X", 0, 1), Incident("A", 1, 1), Incident("B", 0, 2)):
            with self.assertRaises(ValueError):
                impact([10], [event])
        with self.assertRaises(ValueError):
            window(10, 11)

    def test_grid(self):
        for flags in product((False, True), repeat=4):
            events = [Incident(d, 0, 1) for d, down in zip((*ZONES, "directory"), flags)
                      if down]
            for offered in range(201):
                bad = impact([offered], events)
                available = 0 if flags[3] else (3 - sum(flags[:3])) * 50
                self.assertEqual(offered - bad, min(offered, available))


if __name__ == "__main__":
    print(sys.version.split()[0])
    for capacity in (50, 60):
        bad = impact(DEMAND, [LOSS, SHARED], capacity)
        ratio, left = window(20000000, bad)
        print(capacity, bad, f"{float(ratio):.3%}", left)
    sys.stdout.flush()
    unittest.main(verbosity=2)
