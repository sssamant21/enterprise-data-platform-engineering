"""Offline MongoDB planning arithmetic, synthetic GiB and GiB/hour."""
from dataclasses import dataclass, replace
from fractions import Fraction as F
from math import ceil
import sys
import unittest


@dataclass(frozen=True)
class Inputs:
    logical: int = 800
    data_pct: int = 50
    index_pct: int = 20
    incoming: int = 12
    apply: int = 36
    offline: int = 4
    margin: int = 2
    other: int = 64
    occupancy: int = 75
    block: int = 100


@dataclass(frozen=True)
class Plan:
    catchup: F
    window: F
    log_budget: F
    used: F
    disk: int


def size(x):
    if any(type(v) is not int or v < 0 for v in vars(x).values()):
        raise ValueError("expected nonnegative integers")
    if not (x.block and x.data_pct and 0 < x.occupancy <= 100):
        raise ValueError("invalid capacity assumptions")
    if x.apply <= x.incoming:
        raise ValueError("no positive catch-up capacity")
    catchup = F(x.incoming * x.offline, x.apply - x.incoming)
    window = x.offline + catchup + x.margin
    # Simplification: one logical GiB of oplog consumes one allocated GiB.
    log_budget = x.incoming * window
    used = x.logical * F(x.data_pct + x.index_pct, 100) + log_budget + x.other
    disk = x.block * ceil(used * 100 / (x.occupancy * x.block))
    return Plan(catchup, window, log_budget, used, disk)


BASE = Inputs()
BURST = replace(BASE, incoming=24)


class Sizing(unittest.TestCase):
    def test_base(self):
        self.assertEqual(size(BASE), Plan(2, 8, 96, 720, 1000))

    def test_burst(self):
        self.assertEqual(size(BURST), Plan(8, 14, 336, 960, 1300))

    def test_no_convergence_and_recovery(self):
        for rate in (11, 12):
            with self.assertRaisesRegex(ValueError, "catch-up"):
                size(replace(BASE, apply=rate))
        self.assertEqual(size(replace(BASE, apply=60)).catchup, 1)

    def test_indexes(self):
        self.assertEqual(size(replace(BASE, index_pct=30)).used, 800)

    def test_idle(self):
        self.assertEqual(size(replace(BASE, incoming=0)).log_budget, 0)

    def test_threshold(self):
        self.assertEqual(size(replace(BASE, other=94)).disk, 1000)
        self.assertEqual(size(replace(BASE, other=95)).disk, 1100)

    def test_bad_inputs(self):
        for change in (dict(block=0), dict(occupancy=101), dict(occupancy=0),
                       dict(offline=-1), dict(incoming=True), dict(data_pct=0)):
            with self.assertRaises(ValueError):
                size(replace(BASE, **change))

    def test_capacity_grid(self):
        for rate in range(36):
            for cap in (60, 70, 75, 80, 90):
                x = replace(BASE, incoming=rate, occupancy=cap)
                result = size(x)
                self.assertLess((result.disk - x.block) * cap, result.used * 100)
                self.assertLessEqual(result.used * 100, result.disk * cap)
                self.assertEqual(result.catchup * (x.apply - rate), rate * x.offline)


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("case catchup_h window_h oplog_GiB used_GiB member_GiB fleet_GiB")
    for label, x in (("base", BASE), ("burst", BURST)):
        p = size(x)
        print(label, p.catchup, p.window, p.log_budget, p.used, p.disk, 3 * p.disk)
    sys.stdout.flush()
    unittest.main(verbosity=2)
