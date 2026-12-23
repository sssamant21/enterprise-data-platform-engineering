"""Synthetic Redis planning exercise. Sizes are MiB, rates MiB/s, times seconds."""
from dataclasses import dataclass, replace
import unittest

GIB = 1024


@dataclass(frozen=True)
class Scenario:
    node: int = 16 * GIB
    dataset: int = 10 * GIB
    overhead: int = 1536
    transient: int = 2 * GIB
    system: int = GIB
    backlog: int = GIB
    stream_rate: int = 12
    disconnected: int = 90
    prior_gap: int = 0
    apply_rate: int = 30
    replicas: int = 2
    sentinels: int = 3
    quorum: int = 2
    reachable: int = 2


def assess(s):
    if any(type(n) is not int or n < 0 for n in vars(s).values()):
        raise ValueError("expected nonnegative integers")
    if not 1 <= s.quorum <= s.sentinels or s.reachable > s.sentinels:
        raise ValueError("invalid Sentinel topology")
    gap = s.prior_gap + s.stream_rate * s.disconnected
    surplus = s.apply_rate - s.stream_rate
    seconds = 0 if gap == 0 else None
    if gap and gap <= s.backlog and surplus > 0:
        seconds = (gap + surplus - 1) // surplus
    return {
        "node_margin_mib": s.node - sum((s.dataset, s.overhead, s.transient, s.system, s.backlog)),
        "fleet_dataset_mib": s.dataset * (1 + s.replicas),
        "gap_mib": gap,
        "backlog_margin_mib": s.backlog - gap,
        "partial_catchup_seconds": seconds,
        "enough_voters": s.reachable >= max(s.quorum, s.sentinels // 2 + 1),
    }


BASE = Scenario()
LARGER = replace(BASE, backlog=1536)


class CapacityTests(unittest.TestCase):
    def test_baseline(self):
        result = assess(BASE)
        self.assertEqual(result["node_margin_mib"], 512)
        self.assertEqual(result["fleet_dataset_mib"], 30720)
        self.assertEqual(result["backlog_margin_mib"], -56)
        self.assertIsNone(result["partial_catchup_seconds"])

    def test_expanded_backlog(self):
        result = assess(LARGER)
        self.assertEqual(result["node_margin_mib"], 0)
        self.assertEqual(result["partial_catchup_seconds"], 60)
        self.assertEqual(assess(replace(LARGER, node=20 * GIB))["node_margin_mib"], 4096)

    def test_preexisting_lag(self):
        self.assertEqual(assess(replace(LARGER, prior_gap=1))["partial_catchup_seconds"], 61)
        self.assertIsNone(assess(replace(LARGER, prior_gap=457))["partial_catchup_seconds"])

    def test_no_surplus(self):
        self.assertIsNone(assess(replace(LARGER, apply_rate=12))["partial_catchup_seconds"])

    def test_quorum_and_majority(self):
        self.assertTrue(assess(BASE)["enough_voters"])
        self.assertFalse(assess(replace(BASE, sentinels=5))["enough_voters"])
        self.assertFalse(assess(replace(BASE, quorum=3))["enough_voters"])

    def test_invalid_inputs(self):
        for scenario in (replace(BASE, stream_rate=-1), replace(BASE, reachable=4)):
            with self.assertRaises(ValueError):
                assess(scenario)


if __name__ == "__main__":
    print("Baseline", assess(BASE), flush=True)
    print("Larger backlog", assess(LARGER), flush=True)
    unittest.main(verbosity=2)
