"""Offline RACI review for a synthetic staffing report."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Task:
    name: str
    accountable: tuple[str, ...]
    responsible: tuple[str, ...]
    consulted: tuple[str, ...] = ()
    informed: tuple[str, ...] = ()


TASKS = (
    Task("define", ("owner",), ("steward",), ("privacy",), ("engineer",)),
    Task("repair", ("lead",), ("engineer",), ("steward",), ("owner",)),
    Task("release", ("owner",), ("engineer",), ("privacy", "steward"), ("planner",)),
)
REQUIRED = {"define", "repair", "release"}
ROSTER = {"owner": "p1", "steward": "p2", "privacy": "p3",
          "engineer": "p4", "lead": "p5", "planner": "p6"}


def review(tasks, roster):
    # A trusted directory has already resolved active duty assignments.
    names = [t.name for t in tasks]
    if len(names) != len(set(names)) or set(names) != REQUIRED:
        raise ValueError("reconcile task inventory")
    issues = []
    for t in tasks:
        a, r = t.accountable, t.responsible
        roles = a + r + t.consulted + t.informed
        if len(a) != 1:
            issues.append((t.name, "accountability"))
        if not r:
            issues.append((t.name, "execution"))
        if len(set(roles)) != len(roles):
            issues.append((t.name, "duplicate role"))
        for role in sorted(set(roles)):
            if not roster.get(role):
                issues.append((t.name, "vacant " + role))
        if t.name == "release":
            if "privacy" not in t.consulted:
                issues.append((t.name, "consult privacy"))
            approvers = {roster[x] for x in a if roster.get(x)}
            executors = {roster[x] for x in r if roster.get(x)}
            if approvers & executors:
                issues.append((t.name, "separate duties"))
    return sorted(issues)


def release(**changes):
    return TASKS[:2] + (replace(TASKS[2], **changes),)


class Governance(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(review(TASKS, ROSTER), [])

    def test_missing_task(self):
        for rows in (TASKS[:2], TASKS + TASKS[:1]):
            with self.assertRaises(ValueError):
                review(rows, ROSTER)

    def test_accountability(self):
        for roles in ((), ("owner", "lead")):
            self.assertEqual(review(release(accountable=roles), ROSTER),
                             [("release", "accountability")])

    def test_vacancy(self):
        self.assertEqual(review(TASKS, dict(ROSTER, owner=None)),
                         [("define", "vacant owner"), ("release", "vacant owner"),
                          ("repair", "vacant owner")])

    def test_duplicate_role(self):
        self.assertIn(("release", "duplicate role"),
                      review(release(informed=("engineer",)), ROSTER))

    def test_reassignment(self):
        self.assertEqual(review(TASKS, dict(ROSTER, owner="p4")),
                         [("release", "separate duties")])
        self.assertEqual(review(TASKS, dict(ROSTER, owner="p7")), [])

    def test_consultation(self):
        self.assertEqual(review(release(consulted=("steward",)), ROSTER),
                         [("release", "consult privacy")])

    def test_grid(self):
        for a, r, privacy, person in product(
                ((), ("owner",), ("owner", "lead")),
                ((), ("engineer",)), (False, True), (None, "p1", "p4", "p7")):
            rows = release(accountable=a, responsible=r,
                           consulted=("privacy", "steward") if privacy else ("steward",))
            actual = review(rows, dict(ROSTER, owner=person))
            clean = len(a) == 1 and bool(r) and privacy and person in ("p1", "p7")
            self.assertEqual(actual == [], clean)


if __name__ == "__main__":
    print(sys.version.split()[0])
    for label, person in (("normal", "p1"), ("vacancy", None),
                          ("conflict", "p4"), ("alternate", "p7")):
        print(label, review(TASKS, dict(ROSTER, owner=person)))
    sys.stdout.flush()
    unittest.main(verbosity=2)
