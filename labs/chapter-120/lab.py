"""Synthetic multi-tenant capacity calculator. No provisioning."""
import argparse
from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil
import sys
import unittest


@dataclass(frozen=True)
class Tenant:
    name: str
    rates: tuple[int, ...]  # aligned requests/s
    memory: int            # GiB
    disk: int              # GiB, includes copies
    exclusive: bool = False


DATA = (Tenant("A", (90, 20, 20), 8, 150),
        Tenant("B", (20, 90, 20), 10, 130),
        Tenant("C", (40, 40, 40), 24, 90, True))
BUDGET = (100, 16, 200)
LABELS = ("rate", "memory", "disk")
PRICE = 120  # cents per node-hour
HYBRID = (("A", "B"), ("C",))
DEDICATED = (("A",), ("B",), ("C",))


def calculate(data, groups, growth=0):
    if type(growth) is not int or growth < 0:
        raise ValueError("growth must be a nonnegative integer")
    people = {t.name: t for t in data}
    names = [name for group in groups for name in group]
    if (not data or len(people) != len(data) or not all(groups)
            or sorted(names) != sorted(people)):
        raise ValueError("assign every unique tenant exactly once")
    if len({len(t.rates) for t in data}) != 1 or not data[0].rates:
        raise ValueError("align nonempty rate samples")
    for t in data:
        if any(type(x) is not int or x < 0 for x in (*t.rates, t.memory, t.disk)):
            raise ValueError("invalid demand")
    factor = Fraction(100 + growth, 100)
    rows = []
    for group in groups:
        members = [people[n] for n in group]
        if len(group) > 1 and any(t.exclusive for t in members):
            raise ValueError("exclusive tenant in shared pool")
        peak = max(map(sum, zip(*(t.rates for t in members))))
        need = (peak, sum(t.memory for t in members), sum(t.disk for t in members))
        counts = tuple(ceil(v * factor / b) for v, b in zip(need, BUDGET))
        active = max(1, *counts)
        binding = "+".join(k for k, n in zip(LABELS, counts) if n == active)
        rows.append(("+".join(group), counts, binding or "floor", active + 1))
    return rows


def demo(growth, aligned):
    data = DATA
    if aligned:
        data = (DATA[0], replace(DATA[1], rates=(90, 20, 20)), DATA[2])
    for name, groups in (("hybrid", HYBRID), ("dedicated", DEDICATED)):
        rows = calculate(data, groups, growth)
        for group, counts, binding, nodes in rows:
            print(name, group, counts, binding, nodes)
        total = sum(row[-1] for row in rows)
        print(name, "nodes", total, "cents/hour", total * PRICE)


class Capacity(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(calculate(DATA, HYBRID),
                         [("A+B", (2, 2, 2), "rate+memory+disk", 3),
                          ("C", (1, 2, 1), "memory", 3)])

    def test_exclusive(self):
        with self.assertRaisesRegex(ValueError, "exclusive"):
            calculate(DATA, (("A", "B", "C"),))

    def test_assignment(self):
        for groups in ((("A",),), HYBRID + (("A",),), HYBRID + ((),)):
            with self.assertRaises(ValueError):
                calculate(DATA, groups)

    def test_alignment(self):
        aligned = (DATA[0], replace(DATA[1], rates=DATA[0].rates), DATA[2])
        self.assertEqual(calculate(aligned, HYBRID, 25)[0][1], (3, 2, 2))
        self.assertEqual(calculate(DATA, HYBRID, 25)[0][1], (2, 2, 2))

    def test_dedicated(self):
        self.assertEqual(sum(r[-1] for r in calculate(DATA, DEDICATED)), 7)

    def test_boundary(self):
        self.assertEqual(calculate(DATA, HYBRID, 33)[1][-1], 3)
        self.assertEqual(calculate(DATA, HYBRID, 34)[1][-1], 4)

    def test_bad_input(self):
        for bad in (replace(DATA[0], rates=(1,)), replace(DATA[0], disk=-1), DATA[1]):
            with self.assertRaises(ValueError):
                calculate((bad,) + DATA[1:], HYBRID)
        with self.assertRaises(ValueError):
            calculate(DATA, HYBRID, -1)

    def test_grid(self):
        for g in range(101):
            for row, need in zip(calculate(DATA, HYBRID, g), ((110, 18, 280), (40, 24, 90))):
                nodes = row[-1]
                def fits(n):
                    return all(v * (100 + g) <= n * b * 100 for v, b in zip(need, BUDGET))
                self.assertTrue(fits(nodes - 1))
                self.assertFalse(fits(nodes - 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--growth", type=int, default=0)
    parser.add_argument("--aligned", action="store_true")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    print(sys.version.split()[0], flush=True)
    if args.test:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
    else:
        demo(args.growth, args.aligned)
