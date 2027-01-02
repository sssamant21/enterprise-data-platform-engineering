"""Synthetic recovery planner. All times are integer minutes."""
from dataclasses import dataclass, replace
import sys
import unittest


@dataclass(frozen=True)
class Step:
    minutes: int
    parents: tuple = ()


STEPS = {
    "detect": Step(4),
    "isolate": Step(6, ("detect",)),
    "keys": Step(5, ("isolate",)),
    "network": Step(8, ("isolate",)),
    "restore": Step(20, ("keys", "network")),
    "policy": Step(12, ("network",)),
    "reconcile": Step(9, ("restore", "policy")),
    "serve": Step(5, ("reconcile",)),
}
# Shared release IDs with verified cutoffs, not independent wall-clock samples.
CUTOFFS = {"r1": 570, "r2": 588, "r3": 596, "r4": 598}
VERIFIED = {"orders": {"r1", "r2", "r3"}, "ledger": {"r1", "r2", "r4"}}


def recovery_point(verified, incident=600):
    if set(verified) != {"orders", "ledger"}:
        raise ValueError("missing or unexpected store")
    for releases in verified.values():
        if not releases <= CUTOFFS.keys():
            raise ValueError("unknown release")
    common = set.intersection(*verified.values())
    eligible = [r for r in common if CUTOFFS[r] <= incident]
    if not eligible:
        raise ValueError("no common recovery point")
    release = max(eligible, key=CUTOFFS.get)
    return release, incident - CUTOFFS[release]


def schedule(steps):
    if set(steps) != set(STEPS):
        raise ValueError("incomplete inventory")
    pending = dict(steps)
    finish = {}
    while pending:
        ready = [n for n, s in pending.items() if all(p in finish for p in s.parents)]
        if not ready:
            raise ValueError("missing dependency or cycle")
        for name in ready:
            step = pending.pop(name)
            if type(step.minutes) is not int or step.minutes < 0:
                raise ValueError("invalid duration")
            finish[name] = step.minutes + max((finish[p] for p in step.parents), default=0)
    return finish


def assess(verified, steps):
    release, gap = recovery_point(verified)
    elapsed = schedule(steps)["serve"]
    return release, gap, elapsed, gap <= 15, elapsed <= 60


def timed(**durations):
    return {n: replace(s, minutes=durations.get(n, s.minutes)) for n, s in STEPS.items()}


class Recovery(unittest.TestCase):
    def test_base(self):
        self.assertEqual(assess(VERIFIED, STEPS), ("r2", 12, 52, True, True))

    def test_independent_goals(self):
        older = dict(VERIFIED, ledger={"r1"})
        self.assertEqual(assess(older, STEPS)[3:], (False, True))
        self.assertEqual(assess(VERIFIED, timed(keys=20))[3:], (True, False))

    def test_point_boundary(self):
        self.assertEqual(recovery_point(VERIFIED, 603), ("r2", 15))
        self.assertEqual(recovery_point(VERIFIED, 587), ("r1", 17))

    def test_invalid_manifests(self):
        for v in ({"ledger": {"r1"}}, dict(VERIFIED, ledger={"r4"}),
                  dict(VERIFIED, orders={"other"})):
            with self.assertRaises(ValueError):
                recovery_point(v)

    def test_graph_errors(self):
        for s in (Step(1, ("absent",)), Step(1, ("serve",)), Step(-1)):
            with self.assertRaises(ValueError):
                schedule(dict(STEPS, detect=s))

    def test_order(self):
        self.assertEqual(schedule(STEPS), schedule(dict(reversed(STEPS.items()))))

    def test_recovery(self):
        self.assertEqual(schedule(timed(keys=20))["serve"], 64)
        self.assertEqual(schedule(timed(keys=16))["serve"], 60)

    def test_grid(self):
        for keys in range(31):
            for policy in range(31):
                result = assess(VERIFIED, timed(keys=keys, policy=policy))
                expected = max(44 + keys, 52, 32 + policy)
                self.assertEqual(result[2], expected)
                self.assertEqual(result[4], expected <= 60)


if __name__ == "__main__":
    print(sys.version.split()[0])
    for name, v, s in (("baseline", VERIFIED, STEPS),
                       ("older", dict(VERIFIED, ledger={"r1"}), STEPS),
                       ("delay", VERIFIED, timed(keys=20)),
                       ("boundary", VERIFIED, timed(keys=16))):
        print(name, *assess(v, s))
    sys.stdout.flush()
    unittest.main(verbosity=2)
