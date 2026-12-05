"""Resolve a synthetic facility code at the shipment's business date."""
from dataclasses import dataclass, replace
from datetime import date
import unittest


@dataclass(frozen=True)
class Link:
    issuer: str
    code: str
    facility: str
    start: date
    end: date | None = None


def crosswalk(links):
    by_key = {}
    for link in links:
        if not all(isinstance(v, str) and v.strip() for v in
                   (link.issuer, link.code, link.facility)):
            raise ValueError("missing identity")
        if link.end is not None and link.end <= link.start:
            raise ValueError("empty validity interval")
        by_key.setdefault((link.issuer, link.code), []).append(link)
    for history in by_key.values():
        history.sort(key=lambda link: link.start)
        for previous, current in zip(history, history[1:]):
            if previous.end is None or previous.end > current.start:
                raise ValueError("overlapping assignments")
    return by_key


def resolve(index, issuer, code, day):
    for link in index.get((issuer, code), []):
        if link.start <= day and (link.end is None or day < link.end):
            return link.facility
    return None


JAN = date(2026, 1, 1)
JUL = date(2026, 7, 1)
JUN = date(2026, 6, 30)
LINKS = [Link("dispatch", "007", "F-A", JAN, JUL),
         Link("dispatch", "007", "F-B", JUL),
         Link("billing", "007", "F-C", JAN),
         Link("carrier", "W9", "F-A", JAN)]


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.index = crosswalk(LINKS)

    def test_boundary(self):
        self.assertEqual(resolve(self.index, "dispatch", "007", JUN), "F-A")
        self.assertEqual(resolve(self.index, "dispatch", "007", JUL), "F-B")

    def test_issuer_scope(self):
        self.assertEqual(resolve(self.index, "billing", "007", JUN), "F-C")

    def test_alias(self):
        self.assertEqual(resolve(self.index, "carrier", "W9", JUN), "F-A")

    def test_unknown_and_leading_zero(self):
        self.assertIsNone(resolve(self.index, "dispatch", "7", JUN))
        self.assertIsNone(resolve(self.index, "dispatch", "007", date(2025, 12, 31)))

    def test_overlap_rejected(self):
        with self.assertRaisesRegex(ValueError, "overlapping"):
            crosswalk(LINKS + [replace(LINKS[0], facility="F-X")])

    def test_invalid_interval(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            crosswalk([replace(LINKS[0], end=JAN)])


if __name__ == "__main__":
    index = crosswalk(LINKS)
    for day in (JUN, JUL):
        print(day, "dispatch/007 ->", resolve(index, "dispatch", "007", day))
    print(JUN, "billing/007 ->", resolve(index, "billing", "007", JUN))
