"""Offline pipeline arithmetic. Binary MiB, seconds, synthetic inputs."""
from dataclasses import dataclass, replace
from fractions import Fraction as F
from math import ceil
import sys
import unittest


@dataclass(frozen=True)
class Inputs:
    average: int = 4
    peak: int = 12
    per_partition: int = 3
    consumers: int = 6
    copies: int = 3
    kafka_hours: int = 48
    s3_days: int = 30
    batch: int = 300
    target: int = 120
    runtime: int = 30
    credits_hour: int = 2


@dataclass(frozen=True)
class Plan:
    partitions: int
    kafka_gib: F
    objects_day: int
    s3_gib: F
    credits_day: F


def plan(x):
    if any(type(v) is not int or v <= 0 for v in vars(x).values()):
        raise ValueError("positive integers required")
    if x.peak < x.average or 86400 % x.batch:
        raise ValueError("invalid peak or batch interval")
    if x.runtime >= x.batch:
        raise ValueError("no scheduling slack")
    partitions = max(x.consumers, ceil(F(x.peak, x.per_partition)))
    kafka = F(x.average * 3600 * x.kafka_hours * x.copies, 1024)
    batches = 86400 // x.batch
    # One writer group pools all partitions. Final files use half the log bytes.
    batch_mib = F(x.average * x.batch, 2)
    objects = batches * ceil(batch_mib / x.target)
    stored = batch_mib * batches * x.s3_days / 1024
    # Independent resumes, immediate suspension after each run.
    credits = F(batches * max(60, x.runtime) * x.credits_hour, 3600)
    return Plan(partitions, kafka, objects, stored, credits)


def catchup(rate, drain, outage):
    if rate <= 0 or drain <= rate or outage < 0:
        raise ValueError("invalid demand or insufficient drain")
    return F(rate * outage, drain - rate)


BASE = Inputs()


class Pipeline(unittest.TestCase):
    def test_base(self):
        self.assertEqual(plan(BASE), Plan(6, 2025, 1440, F(10125, 2), F(48, 5)))

    def test_peak(self):
        result = plan(replace(BASE, peak=19))
        self.assertEqual(result.partitions, 7)
        self.assertEqual(result.kafka_gib, 2025)

    def test_small_files(self):
        result = plan(replace(BASE, target=30))
        self.assertEqual(result.objects_day, 5760)
        self.assertEqual(result.s3_gib, plan(BASE).s3_gib)

    def test_billing(self):
        self.assertEqual(plan(replace(BASE, runtime=60)).credits_day, F(48, 5))
        self.assertEqual(plan(replace(BASE, runtime=90)).credits_day, F(72, 5))

    def test_retention(self):
        self.assertEqual(plan(replace(BASE, copies=2)).kafka_gib, 1350)
        self.assertEqual(plan(replace(BASE, s3_days=60)).s3_gib, 10125)

    def test_recovery(self):
        for drain in (3, 4):
            with self.assertRaises(ValueError):
                catchup(4, drain, 1800)
        self.assertEqual(catchup(4, 10, 1800), 1200)

    def test_invalid(self):
        for change in (dict(peak=3), dict(batch=301), dict(runtime=300),
                       dict(copies=0), dict(target=True)):
            with self.assertRaises(ValueError):
                plan(replace(BASE, **change))

    def test_grid(self):
        for interval in (60, 120, 300, 600, 900):
            for target in range(30, 151):
                result = plan(replace(BASE, batch=interval, target=target))
                files, remainder = divmod(result.objects_day, 86400 // interval)
                self.assertEqual(remainder, 0)
                self.assertLess((files - 1) * target, 2 * interval)
                self.assertGreaterEqual(files * target, 2 * interval)
                self.assertEqual(result.s3_gib, F(10125, 2))


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("batch_s partitions kafka_GiB objects/day S3_GiB credits/day")
    for seconds in (60, 300, 600):
        p = plan(replace(BASE, batch=seconds))
        print(seconds, p.partitions, p.kafka_gib, p.objects_day,
              float(p.s3_gib), float(p.credits_day))
    print("catchup_s", catchup(4, 10, 1800))
    sys.stdout.flush()
    unittest.main(verbosity=2)
