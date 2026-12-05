"""Two-date lookup for one synthetic depot's handling rate."""
from dataclasses import dataclass
from datetime import date
import unittest


@dataclass(frozen=True)
class Rate:
    start: date
    end: date
    cents: int


class Ledger:
    def __init__(self):
        self._editions = {}

    def publish(self, recorded, rates):
        edition = tuple(sorted(rates, key=lambda r: r.start))
        for row in edition:
            if row.end <= row.start or type(row.cents) is not int or row.cents < 0:
                raise ValueError("invalid rate interval")
        if any(left.end > right.start for left, right in zip(edition, edition[1:])):
            raise ValueError("overlapping intervals")
        if recorded in self._editions:
            if self._editions[recorded] != edition:
                raise ValueError("conflicting publication")
            return
        if self._editions and recorded < max(self._editions):
            raise ValueError("record date cannot be backdated")
        self._editions[recorded] = edition

    def lookup(self, service_day, known_on):
        eligible = [day for day in self._editions if day <= known_on]
        if eligible:
            for rate in self._editions[max(eligible)]:
                if rate.start <= service_day < rate.end:
                    return rate.cents
        return None


day = date.fromisoformat
JAN, FEB, MAR = map(day, ("2026-01-01", "2026-02-01", "2026-03-01"))
CORRECTION = day("2026-02-10")
ORIGINAL = [Rate(JAN, MAR, 120)]
REVISED = [Rate(JAN, FEB, 120), Rate(FEB, MAR, 150)]


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.book = Ledger()
        self.book.publish(JAN, ORIGINAL)
        self.book.publish(CORRECTION, REVISED)

    def test_original_and_restatement(self):
        self.assertEqual(self.book.lookup(FEB, FEB), 120)
        self.assertEqual(self.book.lookup(FEB, CORRECTION), 150)

    def test_unaffected_day(self):
        self.assertEqual(self.book.lookup(JAN, CORRECTION), 120)

    def test_unknown_and_exclusive_end(self):
        self.assertIsNone(self.book.lookup(FEB, day("2025-12-31")))
        self.assertIsNone(self.book.lookup(MAR, CORRECTION))

    def test_replay_and_conflict(self):
        self.book.publish(CORRECTION, reversed(REVISED))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.book.publish(CORRECTION, ORIGINAL)
        self.assertEqual(self.book.lookup(FEB, CORRECTION), 150)

    def test_backdated_record(self):
        with self.assertRaisesRegex(ValueError, "backdated"):
            self.book.publish(FEB, REVISED)

    def test_overlap_rejected_atomically(self):
        with self.assertRaisesRegex(ValueError, "overlapping"):
            self.book.publish(MAR, ORIGINAL + REVISED)
        self.assertEqual(self.book.lookup(FEB, MAR), 150)


if __name__ == "__main__":
    ledger = Ledger()
    ledger.publish(JAN, ORIGINAL)
    ledger.publish(CORRECTION, REVISED)
    for cutoff in (FEB, CORRECTION):
        print("Feb 1 service, known on", cutoff, ":", ledger.lookup(FEB, cutoff), "cents/carton")
