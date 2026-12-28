"""Fixed worker placement model. Synthetic one-minute demand samples."""
import sys
import unittest

TRACE = {"A": (90, 20, 20, 20), "B": (20, 90, 20, 20), "C": (30, 30, 80, 30)}
PLANS = {"shared": ("ABC",), "hybrid": ("AB", "C"), "dedicated": ("A", "B", "C")}
BUDGET = 80  # uniform jobs per worker-minute at planning utilization
PRICE = 120  # illustrative cents per provisioned worker-hour


def plan(trace, groups, exclusive=()):
    # Tenant IDs in this fixture are single characters.
    members = "".join(groups)
    if not trace or not all(groups) or sorted(members) != sorted(trace):
        raise ValueError("assign each tenant exactly once")
    if not set(exclusive) <= set(groups):
        raise ValueError("dedicated group required")
    lengths = {len(row) for row in trace.values()}
    if len(lengths) != 1 or 0 in lengths:
        raise ValueError("align samples")
    if any(type(x) is not int or x < 0 for row in trace.values() for x in row):
        raise ValueError("invalid demand")
    pools = {}
    for group in groups:
        peak = max(map(sum, zip(*(trace[t] for t in group))))
        active = max(1, (peak + BUDGET - 1) // BUDGET)
        pools[group] = (peak, active + 1)  # one extra worker for failure
    return pools


def cost(pools):
    return PRICE * sum(count for peak, count in pools.values())


def shortfall(peak, count, failed):
    return max(0, peak - max(0, count - failed) * BUDGET)


class Placement(unittest.TestCase):
    def test_prices(self):
        self.assertEqual([cost(plan(TRACE, p)) for p in PLANS.values()], [360, 600, 960])

    def test_hybrid(self):
        self.assertEqual(plan(TRACE, ("AB", "C"), ("C",)), {"AB": (110, 3), "C": (80, 2)})

    def test_exclusive(self):
        with self.assertRaisesRegex(ValueError, "dedicated"):
            plan(TRACE, ("ABC",), ("C",))

    def test_coverage(self):
        for groups in (("AB",), ("AB", "BC"), ("ABC", ""), ("ABCD",)):
            with self.assertRaises(ValueError):
                plan(TRACE, groups)

    def test_samples(self):
        for row in ((), (1,), (0, -1, 0, 0), (True, 1, 1, 1)):
            with self.assertRaises(ValueError):
                plan(dict(TRACE, C=row), ("ABC",))

    def test_one_failure(self):
        for groups in PLANS.values():
            for peak, count in plan(TRACE, groups).values():
                self.assertEqual(shortfall(peak, count, 1), 0)

    def test_second_loss_and_recovery(self):
        pool = plan(TRACE, ("ABC",))["ABC"]
        self.assertEqual([shortfall(*pool, n) for n in (1, 2, 1)], [0, 60, 0])

    def test_aligned_bursts(self):
        aligned = {t: tuple(sorted(row, reverse=True)) for t, row in TRACE.items()}
        self.assertEqual(plan(aligned, ("ABC",)), {"ABC": (260, 5)})
        self.assertEqual(cost(plan(aligned, ("A", "B", "C"))), 960)

    def test_minimum_size(self):
        for demand in range(401):
            peak, count = plan({"A": (demand,)}, ("A",))["A"]
            self.assertGreaterEqual(count, 2)
            self.assertEqual(shortfall(peak, count, 1), 0)
            if count > 2:
                self.assertGreater(shortfall(peak, count - 1, 1), 0)


if __name__ == "__main__":
    print(sys.version.split()[0], flush=True)
    for name, groups in PLANS.items():
        pools = plan(TRACE, groups)
        print(name, pools, cost(pools), flush=True)
    unittest.main(verbosity=2)
