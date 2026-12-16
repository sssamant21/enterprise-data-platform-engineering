"""Synthetic UTC day partitions. No database or production operations."""
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def utc_day(timestamp):
    instant = datetime.fromisoformat(timestamp)
    if instant.tzinfo is None:
        raise ValueError("offset required")
    return instant.astimezone(timezone.utc).date()


def candidates(days, cutoff, watermark, holds):
    if holds is None or watermark is None:
        return []
    return sorted(day for day in days
                  if day + timedelta(days=1) <= min(cutoff, watermark)
                  and day not in holds)


def encode(rows):
    return json.dumps(sorted(rows), separators=(",", ":")).encode("utf-8")


def verify(day, source, archive, digest):
    data = archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("archive digest mismatch")
    restored = json.loads(data)
    if encode(restored) != encode(source):
        raise ValueError("source changed")
    if any(utc_day(row[1]) != day for row in restored):
        raise ValueError("wrong partition")
    return restored


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 4, 6)
        self.rows = [[1, "2026-04-06T00:00:00Z", 8],
                     [2, "2026-04-06T23:59:59Z", -3]]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name) / "events.json"
        data = encode(self.rows)
        self.digest = hashlib.sha256(data).hexdigest()
        self.archive.write_bytes(data)

    def test_utc_boundary(self):
        self.assertEqual(utc_day("2026-04-07T01:59:59+02:00"), self.day)
        self.assertEqual(utc_day("2026-04-07T02:00:00+02:00"), date(2026, 4, 7))
        with self.assertRaises(ValueError):
            utc_day("2026-04-06T23:00:00")

    def test_scope_and_hold(self):
        days = [date(2026, 4, n) for n in range(5, 9)]
        cutoff = date(2026, 4, 8)
        watermark = date(2026, 4, 7)
        self.assertEqual(candidates(days, cutoff, watermark, {days[0]}), [self.day])
        self.assertEqual(candidates(days, cutoff, cutoff, set()), days[:3])
        self.assertEqual(candidates(days, cutoff, None, set()), [])
        self.assertEqual(candidates(days, cutoff, watermark, None), [])

    def test_restore_and_repeat(self):
        for _ in range(2):
            restored = verify(self.day, self.rows, self.archive, self.digest)
            self.assertEqual(restored, self.rows)
            self.assertEqual(sum(row[2] for row in restored), 5)

    def test_corrupted_archive(self):
        self.archive.write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            verify(self.day, self.rows, self.archive, self.digest)

    def test_late_arrival_then_reconcile(self):
        self.rows.append([3, "2026-04-06T12:00:00Z", 1])
        with self.assertRaisesRegex(ValueError, "source changed"):
            verify(self.day, self.rows, self.archive, self.digest)
        revised = self.archive.with_name("revision2.json")
        data = encode(self.rows)
        revised.write_bytes(data)
        restored = verify(self.day, self.rows, revised, hashlib.sha256(data).hexdigest())
        self.assertEqual(sum(row[2] for row in restored), 6)

    def test_misrouted_partition(self):
        with self.assertRaisesRegex(ValueError, "wrong partition"):
            verify(date(2026, 4, 7), self.rows, self.archive, self.digest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
