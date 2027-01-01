"""Offline mapping review. All evidence and control IDs are invented."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


# Independent expected inventory for this fictional release.
CHANNELS = ("api", "csv")
NEEDS = {"minimum": ("purpose", "fields"), "defaults": ("fields", "scope")}


@dataclass(frozen=True)
class Evidence:
    channel: str
    control: str
    release: str
    result: str
    ref: str


BASE = tuple(Evidence(channel, control, "r8", "pass", f"{channel}-{control}-8")
             for channel in CHANNELS for control in ("purpose", "fields", "scope"))


def review(records, release="r8"):
    if not release:
        raise ValueError("missing release")
    index = {}
    for row in records:
        if (row.channel not in CHANNELS or row.control not in {"purpose", "fields", "scope"}
                or row.result not in {"pass", "fail"} or not row.ref or not row.release):
            raise ValueError("review metadata")
        key = row.channel, row.control, row.release
        if index.setdefault(key, row) != row:
            raise ValueError("conflicting evidence")
    report = {}
    for objective, controls in NEEDS.items():
        for channel in CHANNELS:
            gaps = []
            for control in controls:
                observation = index.get((channel, control, release))
                if observation is None:
                    gaps.append((control, "missing"))
                elif observation.result == "fail":
                    gaps.append((control, "failed"))
            report[objective, channel] = tuple(gaps)
    return report


def change(control, **updates):
    return tuple(replace(r, **updates) if r.channel == "csv" and r.control == control
                 else r for r in BASE)


CASE = tuple(replace(r, release="r7", ref="csv-fields-7") if r.control == "fields"
             and r.channel == "csv" else r for r in change("scope", result="fail"))


class Mapping(unittest.TestCase):
    def test_case(self):
        self.assertEqual(review(CASE), {
            ("minimum", "api"): (), ("minimum", "csv"): (("fields", "missing"),),
            ("defaults", "api"): (),
            ("defaults", "csv"): (("fields", "missing"), ("scope", "failed"))})

    def test_empty(self):
        self.assertEqual(sum(map(len, review([]).values())), 8)

    def test_release(self):
        self.assertEqual(sum(map(len, review(BASE, "r9").values())), 8)

    def test_replay(self):
        self.assertEqual(review(BASE + BASE), review(reversed(BASE)))

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            review(BASE + (replace(BASE[0], result="fail"),))

    def test_metadata(self):
        for bad in (dict(channel="unknown"), dict(ref=""), dict(result="pending")):
            with self.assertRaises(ValueError):
                review(change("scope", **bad))

    def test_reassessment(self):
        self.assertEqual(sum(map(len, review(change("scope", result="fail")).values())), 1)
        self.assertFalse(any(review(BASE).values()))

    def test_grid(self):
        for states in product(("pass", "fail", "missing"), repeat=6):
            rows = [replace(row, result=s) for row, s in zip(BASE, states) if s != "missing"]
            report = review(rows)
            expected = sum(weight for weight, s in zip((1, 2, 1, 1, 2, 1), states)
                           if s != "pass")
            self.assertEqual(sum(map(len, report.values())), expected)
            self.assertEqual(not any(report.values()), states == ("pass",) * 6)


if __name__ == "__main__":
    print(sys.version.split()[0])
    for (objective, channel), gaps in review(CASE).items():
        print(objective, channel, gaps or "covered")
    sys.stdout.flush()
    unittest.main(verbosity=2)
