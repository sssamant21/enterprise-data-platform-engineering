"""Synthetic Elasticsearch hot-tier model, three zones and one replica."""
from collections import Counter
from dataclasses import dataclass
from math import ceil
from fractions import Fraction
import sys
import unittest


@dataclass(frozen=True)
class Plan:
    daily: int
    shard_gib: Fraction
    slots: int
    normal_nodes: int
    resilient_nodes: int
    rebuild_seconds: int


def plan(primary=120, days=7, target=40, disk=500, reserve=55, speed=160):
    values = (primary, days, target, disk, reserve, speed)
    if any(type(v) is not int or v <= 0 for v in values):
        raise ValueError("positive integer inputs required")
    daily = ceil(Fraction(primary, target))
    shard = Fraction(primary, daily)
    slots = (Fraction(3 * disk, 4) - reserve) // shard
    if slots < 1:
        raise ValueError("no shard fits")
    count = daily * days
    # Rotate the omitted zone. Each pair has copies in two distinct zones.
    lost = count - count // 3
    seconds = ceil(lost * shard * 1024 / speed)
    return Plan(daily, shard, slots, ceil(Fraction(lost, slots)),
                ceil(Fraction(count, slots)), seconds)


def verify(count, slots, nodes, failed=None):
    # Construct an equal-size layout. Keep surviving copies in their zones.
    load = Counter()
    moved = 0
    for i in range(count):
        zones = {0, 1, 2} - {i % 3}
        if failed in zones:
            zones.remove(failed)
            zones.add(i % 3)
            moved += 1
        for zone in zones:
            load[zone] += 1
    return moved, max(load.values()) <= nodes * slots


class Tier(unittest.TestCase):
    def test_base(self):
        self.assertEqual(plan(), Plan(3, 40, 8, 2, 3, 3584))

    def test_steady_only(self):
        self.assertEqual(verify(21, 8, 2), (0, True))
        self.assertEqual(verify(21, 8, 2, 0), (14, False))

    def test_recovery(self):
        for zone in range(3):
            self.assertEqual(verify(21, 8, 3, zone), (14, True))

    def test_retention(self):
        self.assertEqual(plan(days=8).resilient_nodes, 3)
        self.assertEqual(plan(days=9).resilient_nodes, 4)

    def test_bandwidth(self):
        self.assertEqual(plan(speed=80).rebuild_seconds, 7168)

    def test_rounding(self):
        self.assertEqual(plan(primary=121).daily, 4)
        self.assertEqual(plan(primary=121).shard_gib, Fraction(121, 4))

    def test_invalid(self):
        for kwargs in (dict(days=0), dict(speed=-1), dict(disk=100), dict(primary=True)):
            with self.assertRaises(ValueError):
                plan(**kwargs)

    def test_layout_grid(self):
        for count in range(1, 101):
            p = plan(primary=40, days=count)
            self.assertTrue(verify(count, p.slots, p.normal_nodes)[1])
            self.assertFalse(verify(count, p.slots, p.normal_nodes - 1)[1])
            for zone in range(3):
                self.assertTrue(verify(count, p.slots, p.resilient_nodes, zone)[1])
                self.assertFalse(verify(count, p.slots, p.resilient_nodes - 1, zone)[1])


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("days primaries/day GiB/shard slots normal/zone resilient/zone seconds")
    for days in (7, 8, 9):
        p = plan(days=days)
        print(days, p.daily, p.shard_gib, p.slots, p.normal_nodes,
              p.resilient_nodes, p.rebuild_seconds)
    sys.stdout.flush()
    unittest.main(verbosity=2)
