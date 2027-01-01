"""Read-only review of a fictional release. No deployment or external calls."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Target:
    tenant: str
    channel: str
    release: str
    policy: str


@dataclass(frozen=True)
class Check:
    target: Target
    control: str
    source: str
    minute: int
    passed: bool
    reference: str


# Expected source label and maximum age in minutes, inclusive.
REQUIRED = {
    "threat": ("security", 1440),
    "identity": ("access", 15),
    "encryption": ("storage", 60),
    "network": ("platform", 15),
    "fields": ("product", 60),
    "lineage": ("catalog", 60),
    "retention": ("records", 15),
    "mapping": ("governance", 1440),
    "duties": ("directory", 15),
}
CSV = Target("A", "csv", "r8", "v3")
BASE = tuple(Check(CSV, name, source, 95, True, "ref-" + name)
             for name, (source, age) in REQUIRED.items())


def review(target, checks, now):
    if type(now) is not int or now < 0:
        raise ValueError("invalid review clock")
    records = {}
    for item in checks:
        if item.target != target:
            continue
        if (item.control not in REQUIRED or type(item.passed) is not bool
                or type(item.minute) is not int or item.minute < 0
                or not item.reference.strip()):
            raise ValueError("invalid evidence")
        if records.setdefault(item.control, item) != item:
            raise ValueError("conflicting evidence")
    failures, gaps = [], []
    for name, (source, age) in REQUIRED.items():
        item = records.get(name)
        if item is None:
            gaps.append((name, "missing"))
        elif item.source != source or item.minute > now:
            gaps.append((name, "unverified"))
        elif not item.passed:
            failures.append(name)
        elif now - item.minute > age:
            gaps.append((name, "stale"))
    status = "block" if failures else "hold" if gaps else "ready_for_review"
    return status, tuple(failures), tuple(gaps)


def change(name, rows=BASE, **fields):
    return tuple(replace(row, **fields) if row.control == name else row for row in rows)


CASE = change("identity", change("network", passed=False), minute=84)
CASE = change("fields", CASE, target=replace(CSV, release="r7"))
FIXED = change("network", CASE, passed=True, minute=101, reference="recheck-net")
FRESH = change("identity", FIXED, minute=102, reference="recheck-access")
FRESH = change("fields", FRESH, target=CSV, minute=102, reference="recheck-fields")


class Acceptance(unittest.TestCase):
    def test_findings(self):
        self.assertEqual(review(CSV, CASE, 100),
                         ("block", ("network",), (("identity", "stale"), ("fields", "missing"))))

    def test_reassessment(self):
        self.assertEqual(review(CSV, FIXED, 101)[0], "hold")
        self.assertEqual(review(CSV, FRESH, 102), ("ready_for_review", (), ()))
        self.assertEqual(review(CSV, CASE, 102)[0], "block")

    def test_scope(self):
        for field in ("tenant", "channel", "release", "policy"):
            other = replace(CSV, **{field: "other"})
            self.assertEqual(len(review(other, BASE, 100)[2]), 9)

    def test_expiry(self):
        for age, expected in ((15, "ready_for_review"), (16, "hold")):
            self.assertEqual(review(CSV, change("duties", minute=100-age), 100)[0], expected)
        self.assertEqual(review(CSV, change("network", minute=0, passed=False), 100)[0], "block")

    def test_sources(self):
        for row in (change("identity", source="other"), change("identity", minute=101)):
            self.assertEqual(review(CSV, row, 100)[2], (("identity", "unverified"),))

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            review(CSV, BASE + (replace(BASE[0], passed=False),), 100)
        self.assertEqual(review(CSV, BASE + BASE, 100), review(CSV, reversed(BASE), 100))

    def test_invalid(self):
        for fields in (dict(passed=1), dict(reference=" "), dict(minute=-1)):
            with self.assertRaises(ValueError):
                review(CSV, change("fields", **fields), 100)

    def test_subsets(self):
        for flags in product((False, True), repeat=9):
            rows = [row for row, include in zip(BASE, flags) if include]
            status, failures, gaps = review(CSV, rows, 100)
            self.assertEqual(len(gaps), 9 - sum(flags))
            self.assertEqual(failures, ())
            self.assertEqual(status, "ready_for_review" if all(flags) else "hold")


if __name__ == "__main__":
    print(sys.version.split()[0])
    for minute, rows in ((100, CASE), (101, FIXED), (102, FRESH)):
        print(minute, review(CSV, rows, minute))
    sys.stdout.flush()
    unittest.main(verbosity=2)
