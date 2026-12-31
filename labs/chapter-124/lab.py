"""Offline readiness review. Synthetic labels only. No network activity."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Path:
    zone: str
    endpoint: str
    resolver: str
    private_dns: bool = True
    route_ready: bool = True
    peer_verified: bool = True
    grant_current: bool = True
    age: int = 0  # minutes since evidence collection


APPROVED = {"east": "store-e", "west": "store-w"}
EAST = Path("east", "store-e", "dns-e")
WEST = Path("west", "store-w", "dns-w")


def review(paths, public_disabled):
    """Evaluate change-readiness evidence, never issue access grants."""
    seen = set()
    eligible = []
    for p in paths:
        if p.zone not in APPROVED or p.zone in seen or not p.resolver.strip():
            raise ValueError("invalid inventory")
        if type(p.age) is not int or p.age < 0:
            raise ValueError("invalid age")
        seen.add(p.zone)
        checks = (p.private_dns, p.route_ready, p.peer_verified, p.grant_current)
        if (p.endpoint == APPROVED[p.zone] and p.age <= 15
                and all(item is True for item in checks)):
            eligible.append(p)
    if public_disabled is not True or not eligible:
        return "hold"
    if len({p.resolver for p in eligible}) < 2:
        return "degraded"
    return "ready"


class Readiness(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(review([WEST, EAST], True), "ready")

    def test_public_policy(self):
        for state in (None, False, 1):
            self.assertEqual(review([EAST, WEST], state), "hold")

    def test_shared_resolver(self):
        self.assertEqual(review([EAST, replace(WEST, resolver="dns-e")], True), "degraded")

    def test_endpoint(self):
        self.assertEqual(review([replace(EAST, endpoint="unverified")], True), "hold")

    def test_freshness(self):
        self.assertEqual(review([replace(EAST, age=15), WEST], True), "ready")
        self.assertEqual(review([replace(EAST, age=16), WEST], True), "degraded")

    def test_recovery(self):
        states = [review(paths, True) for paths in ([], [WEST], [EAST, WEST])]
        self.assertEqual(states, ["hold", "degraded", "ready"])

    def test_inventory(self):
        for paths in ([EAST, EAST], [replace(EAST, resolver="")],
                      [replace(WEST, age=-1)], [replace(WEST, zone="other")]):
            with self.assertRaises(ValueError):
                review(paths, True)

    def test_matrix(self):
        def fixture(p, flags):
            return replace(p, private_dns=flags[0], route_ready=flags[1],
                           peer_verified=flags[2], grant_current=flags[3])
        counts = dict(ready=0, degraded=0, hold=0)
        for bits in product((False, True), repeat=9):
            paths = [fixture(EAST, bits[:4]), fixture(WEST, bits[4:8])]
            result = review(paths, bits[8])
            passes = int(all(bits[:4])) + int(all(bits[4:8]))
            expected = ("hold", "degraded", "ready")[passes] if bits[8] else "hold"
            self.assertEqual(result, expected)
            counts[result] += 1
        self.assertEqual(counts, dict(ready=1, degraded=30, hold=481))


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("baseline", review([EAST, WEST], True))
    print("shared resolver", review([EAST, replace(WEST, resolver="dns-e")], True))
    print("unknown public policy", review([EAST, WEST], None))
    sys.stdout.flush()
    unittest.main(verbosity=2)
