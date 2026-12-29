"""Offline PostgreSQL 17 planning scenarios. All quantities are synthetic."""
from dataclasses import dataclass, replace
from math import ceil
from fractions import Fraction
import sys
import unittest


@dataclass(frozen=True)
class Load:
    reports: int = 16
    extra_workers: int = 2
    work_mib: int = 32
    transactions: int = 16
    wal_gib_per_hour: int = 20
    stalled_hours: int = 6
    scratch_gib: int = 80


def estimate(x):
    if any(type(v) is not int or v < 0 for v in vars(x).values()) or not x.work_mib:
        raise ValueError("invalid planning input")
    # Fixed MiB allowances: shared buffers, OS, other processes, maintenance.
    fixed = 8192 + 8192 + 4096 + 2048
    # One sort per transaction. Each report participant has two private
    # sorts and one private hash table at multiplier 2, all overlapping.
    units = x.transactions + x.reports * (1 + x.extra_workers) * (2 + 2)
    memory = fixed + units * x.work_mib
    # One volume. Baseline and stalled WAL cover overlapping history.
    wal = max(32, x.wal_gib_per_hour * x.stalled_hours)
    used = 480 + wal + x.scratch_gib + 40
    disk = 100 * ceil(Fraction(used, 75))
    return memory, 32768 - memory, wal, used, disk


BASE = Load()
LARGE = replace(BASE, work_mib=64)


class Budget(unittest.TestCase):
    def test_base(self):
        self.assertEqual(estimate(BASE), (29184, 3584, 120, 720, 1000))

    def test_concurrency_boundary(self):
        self.assertEqual(estimate(replace(LARGE, reports=12))[1], 0)
        self.assertEqual(estimate(replace(LARGE, reports=13))[1], -768)

    def test_mitigation(self):
        self.assertEqual(estimate(LARGE)[1], -3072)
        self.assertEqual(estimate(replace(LARGE, reports=8))[1], 3072)

    def test_serial(self):
        self.assertEqual(estimate(replace(BASE, extra_workers=0))[0], 25088)

    def test_wal_floor(self):
        self.assertEqual(estimate(replace(BASE, stalled_hours=0))[2], 32)

    def test_disk_threshold(self):
        self.assertEqual(estimate(replace(BASE, scratch_gib=110))[4], 1000)
        self.assertEqual(estimate(replace(BASE, scratch_gib=111))[4], 1100)

    def test_invalid(self):
        for change in (dict(reports=-1), dict(work_mib=0), dict(stalled_hours=True)):
            with self.assertRaises(ValueError):
                estimate(replace(BASE, **change))

    def test_grid(self):
        for n in range(33):
            for hours in range(13):
                memory, margin, wal, used, disk = estimate(
                    replace(BASE, reports=n, stalled_hours=hours))
                self.assertEqual(memory, 23040 + 384 * n)
                self.assertEqual(memory + margin, 32768)
                self.assertGreaterEqual(wal, hours * 20)
                self.assertLess((disk - 100) * 3, used * 4)
                self.assertLessEqual(used * 4, disk * 3)


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("case memory_MiB margin_MiB WAL_GiB used_GiB disk_GiB")
    for label, load in (("base", BASE), ("large", LARGE),
                        ("limited", replace(LARGE, reports=8)),
                        ("stall", replace(BASE, stalled_hours=12))):
        print(label, *estimate(load))
    sys.stdout.flush()
    unittest.main(verbosity=2)
