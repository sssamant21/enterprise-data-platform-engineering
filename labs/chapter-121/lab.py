"""Offline review of a fictional export service's control register."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Control:
    name: str
    kind: str
    dependency: str
    owner: str
    checked_day: int
    passed: bool = True


BASE = (
    Control("scope", "prevent", "policy", "identity", 92),
    Control("destination", "prevent", "registry", "storage", 96),
    Control("receipt", "detect", "ledger", "operations", 98),
    Control("hold", "recover", "dispatch", "delivery", 85),
)


def review(controls, today=100):
    if type(today) is not int or today < 0:
        raise ValueError("invalid review day")
    groups = {"prevent": set(), "detect": set(), "recover": set()}
    names = set()
    issues = []
    for c in controls:
        if (c.name in names or c.kind not in groups or
                not all(isinstance(s, str) and s.strip()
                        for s in (c.name, c.owner, c.dependency))):
            raise ValueError("invalid control metadata")
        names.add(c.name)
        if type(c.checked_day) is not int or not 0 <= c.checked_day <= today:
            raise ValueError("invalid evidence day")
        if c.passed is not True or today - c.checked_day > 30:
            issues.append("refresh " + c.name)
        else:
            groups[c.kind].add(c.dependency)
    for kind in groups:
        if len(groups[kind]) < (2 if kind == "prevent" else 1):
            issues.append("gap " + kind)
    return tuple(sorted(issues))


def changed(index, **fields):
    rows = list(BASE)
    rows[index] = replace(rows[index], **fields)
    return rows


class Register(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(review(BASE), ())

    def test_shared_dependency(self):
        self.assertEqual(review(changed(1, dependency="policy")), ("gap prevent",))

    def test_age(self):
        self.assertEqual(review(changed(2, checked_day=70)), ())
        self.assertEqual(review(changed(2, checked_day=69)),
                         ("gap detect", "refresh receipt"))

    def test_recheck(self):
        self.assertIn("gap recover", review(changed(3, passed=False)))
        self.assertEqual(review(changed(3, checked_day=100, passed=True)), ())

    def test_missing(self):
        self.assertEqual(review(()), ("gap detect", "gap prevent", "gap recover"))

    def test_metadata(self):
        for change in (dict(owner=" "), dict(dependency=""), dict(kind="unknown"),
                       dict(name="scope"), dict(checked_day=101), dict(checked_day=-1)):
            with self.assertRaises(ValueError):
                review(changed(1, **change))

    def test_order(self):
        self.assertEqual(review(BASE, 120), review(reversed(BASE), 120))

    def test_grid(self):
        for flags in product((False, True), repeat=4):
            for shared in (False, True):
                controls = [replace(c, passed=f) for c, f in zip(BASE, flags)]
                if shared:
                    controls[1] = replace(controls[1], dependency="policy")
                result = review(controls)
                self.assertEqual("gap prevent" in result, shared or not all(flags[:2]))
                self.assertEqual("gap detect" in result, not flags[2])
                self.assertEqual("gap recover" in result, not flags[3])
                self.assertEqual(result == (), all(flags) and not shared)


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("baseline", review(BASE))
    print("shared", review(changed(1, dependency="policy")))
    print("expired", review(changed(2, checked_day=69)))
    sys.stdout.flush()
    unittest.main(verbosity=2)
