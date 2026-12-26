"""Offline lifecycle planning. Synthetic cost units, no cloud operations."""
from dataclasses import dataclass, replace
from fractions import Fraction
import unittest


@dataclass(frozen=True)
class Cohort:
    gib: int = 1000
    objects: int = 1000
    days: int = 120            # remaining residence after transition
    restore_gib: int = 100     # cumulative volume, including repeats
    restore_minutes: int = 240
    verify_minutes: int = 30
    deadline: int = 360
    approved: bool = True
    dependency: bool = False   # must stay online for other releases


def plan(c):
    amounts = (c.gib, c.objects, c.days, c.restore_gib, c.restore_minutes,
               c.verify_minutes, c.deadline)
    if any(type(x) is not int or x < 0 for x in amounts) or min(amounts[:3]) == 0:
        raise ValueError("invalid cohort")
    online = Fraction(c.gib * 3 * c.days, 30)
    archive = (Fraction(c.gib * max(90, c.days), 30)
               + Fraction(c.objects, 100) + 5 * c.restore_gib)
    if c.approved is not True or c.dependency is not False:
        reason = "protected"
    elif c.restore_minutes + c.verify_minutes > c.deadline:
        reason = "deadline"
    elif archive >= online:
        reason = "cost"
    else:
        reason = "candidate"
    return reason, online, archive


BASE = Cohort()
CASES = {"baseline": BASE, "urgent": replace(BASE, deadline=60),
         "short": replace(BASE, days=30), "many": replace(BASE, objects=1000000),
         "index": replace(BASE, dependency=True)}


class Policy(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(plan(BASE), ("candidate", 12000, 4510))

    def test_protected(self):
        for c in (CASES["index"], replace(BASE, approved=False),
                  replace(BASE, approved=None)):
            self.assertEqual(plan(c)[0], "protected")

    def test_deadline(self):
        self.assertEqual(plan(replace(BASE, deadline=269))[0], "deadline")
        self.assertEqual(plan(replace(BASE, deadline=270))[0], "candidate")

    def test_minimum(self):
        self.assertEqual(plan(CASES["short"]), ("cost", 3000, 3510))

    def test_requests(self):
        self.assertEqual(plan(CASES["many"])[2], 14500)

    def test_tie(self):
        self.assertEqual(plan(replace(BASE, restore_gib=1598)), ("cost", 12000, 12000))

    def test_invalid(self):
        for c in (replace(BASE, days=0), replace(BASE, objects=-1),
                  replace(BASE, restore_minutes=1.5)):
            with self.assertRaises(ValueError):
                plan(c)

    def test_reassess(self):
        self.assertEqual(plan(replace(BASE, restore_minutes=350))[0], "deadline")
        self.assertEqual(plan(BASE)[0], "candidate")


if __name__ == "__main__":
    for label, cohort in CASES.items():
        print(label, *plan(cohort), flush=True)
    unittest.main(verbosity=2)
