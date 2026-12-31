"""Offline audit and lineage reconciliation over synthetic tenant records."""
from dataclasses import dataclass, replace
from itertools import permutations
import sys
import unittest


@dataclass(frozen=True)
class Run:
    tenant: str
    attempt: str
    inputs: tuple[str, ...]
    output: str
    rule: str


@dataclass(frozen=True)
class Event:
    tenant: str
    eid: str
    actor: str
    asset: str
    outcome: str


ROOTS = {"parcels@7", "parcels@8", "roster@2"}
RUNS = (
    Run("A", "r1", ("parcels@7", "roster@2"), "counts@1", "count-v1"),
    Run("A", "r2", ("counts@1",), "staffing@1", "band-v1"),
    Run("A", "r3", ("parcels@8", "roster@2"), "counts@2", "count-v1"),
    Run("A", "r4", ("counts@2",), "staffing@2", "band-v1"),
)
EVENTS = (
    Event("A", "e1", "planner-1", "staffing@1", "served"),
    Event("A", "e2", "planner-2", "staffing@1", "denied"),
    Event("A", "e3", "planner-1", "staffing@2", "served"),
    Event("B", "e1", "planner-3", "staffing@1", "served"),
)


def reconcile(tenant, source, roots, runs, events):
    # Caller supplies authorized tenant and its independently verified roots.
    if source not in roots:
        raise ValueError("unknown source")
    producers, attempts = {}, set()
    for run in runs:
        if run.tenant != tenant:
            continue
        if (not run.inputs or not run.rule or run.attempt in attempts
                or run.output in roots or run.output in producers):
            raise ValueError("invalid producer")
        producers[run.output] = run
        attempts.add(run.attempt)
    lineage = {root: {root} for root in roots}
    pending = dict(producers)
    while pending:
        ready = [r for r in pending.values() if all(i in lineage for i in r.inputs)]
        if not ready:
            raise ValueError("missing input or cycle")
        for run in ready:
            lineage[run.output] = set().union(*(lineage[i] for i in run.inputs))
            pending.pop(run.output)
    affected = {asset for asset in producers if source in lineage[asset]}
    unique = {}
    for event in events:
        if event.tenant != tenant:
            continue
        if event.outcome not in ("served", "denied", "unknown"):
            raise ValueError("unknown outcome")
        if unique.setdefault(event.eid, event) != event:
            raise ValueError("event conflict")
        if event.asset not in lineage:
            raise ValueError("unresolved asset")
    groups = {state: [] for state in ("served", "denied", "unknown")}
    for event in unique.values():
        if event.asset in affected:
            groups[event.outcome].append(event.eid)
    return sorted(affected), {k: sorted(v) for k, v in groups.items()}


def report(runs=RUNS, events=EVENTS, source="parcels@7"):
    return reconcile("A", source, ROOTS, runs, events)


class Evidence(unittest.TestCase):
    def test_scope_and_outcomes(self):
        self.assertEqual(report(), (["counts@1", "staffing@1"],
                         {"served": ["e1"], "denied": ["e2"], "unknown": []}))

    def test_shared_root(self):
        assets, groups = report(source="roster@2")
        self.assertEqual(len(assets), 4)
        self.assertEqual(groups["served"], ["e1", "e3"])

    def test_replay(self):
        self.assertEqual(report(events=EVENTS + EVENTS), report())
        with self.assertRaisesRegex(ValueError, "conflict"):
            report(events=EVENTS + (replace(EVENTS[0], actor="other"),))

    def test_unknown(self):
        pending = replace(EVENTS[0], eid="e4", outcome="unknown")
        self.assertEqual(report(events=EVENTS + (pending,))[1]["unknown"], ["e4"])

    def test_missing_then_recovered(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            report(RUNS[1:])
        self.assertEqual(report()[1]["served"], ["e1"])

    def test_cycle(self):
        with self.assertRaisesRegex(ValueError, "cycle"):
            report((replace(RUNS[0], inputs=("staffing@1",)),) + RUNS[1:])

    def test_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "producer"):
            report(RUNS + (replace(RUNS[0], attempt="r5"),))
        with self.assertRaisesRegex(ValueError, "unresolved"):
            report(events=(replace(EVENTS[0], asset="absent"),))

    def test_order(self):
        expected = report()
        for runs in permutations(RUNS):
            for events in permutations(EVENTS):
                self.assertEqual(report(runs, events), expected)


if __name__ == "__main__":
    print(sys.version.split()[0])
    for source in ("parcels@7", "roster@2"):
        print(source, *report(source=source))
    sys.stdout.flush()
    unittest.main(verbosity=2)
