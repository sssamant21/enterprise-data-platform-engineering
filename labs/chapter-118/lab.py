"""Synthetic Redis cache budgets. No server or client required."""
from dataclasses import dataclass, replace
import sys
import unittest

MIB = 2**20
FAMILIES = ((8 * MIB, 512), (MIB, 2048))  # live keys, estimated bytes/key


@dataclass(frozen=True)
class Limits:
    cap: int = 3072
    host: int = 6144
    counted_other: int = 256
    excluded: int = 256
    rss_gap: int = 384
    cow: int = 1024
    system: int = 512
    origin: int = 1500


def dataset(families):
    total = 0
    for count, size in families:
        if type(count) is not int or type(size) is not int or count < 0 or size <= 0:
            raise ValueError("invalid sample")
        total += count * size
    return (total + MIB - 1) // MIB


def evaluate(parts, hit_pct, limits=Limits(), requests=20000):
    if not parts or any(type(x) is not int or x < 0 for x in parts):
        raise ValueError("invalid shard sizes")
    if type(hit_pct) is not int or not 0 <= hit_pct <= 100:
        raise ValueError("invalid hit rate")
    if any(type(x) is not int or x < 0 for x in (*vars(limits).values(), requests)):
        raise ValueError("invalid budget")
    cache = limits.cap - limits.counted_other - max(parts)
    host = limits.host - (limits.cap + limits.excluded + limits.rss_gap
                          + limits.cow + limits.system)
    misses = (requests * (100 - hit_pct) + 99) // 100
    return cache, host, limits.origin - misses


TOTAL = dataset(FAMILIES)
BALANCED = (TOTAL // 3,) * 3
SKEW = (TOTAL // 2, TOTAL // 4, TOTAL // 4)


class Cache(unittest.TestCase):
    def test_bytes(self):
        self.assertEqual(TOTAL, 6144)
        self.assertEqual(dataset([(1, MIB + 1)]), 2)
        self.assertEqual(sum(BALANCED), sum(SKEW))

    def test_balanced(self):
        self.assertEqual(evaluate(BALANCED, 96), (768, 896, 700))

    def test_skew_and_rebalance(self):
        self.assertEqual(evaluate(SKEW, 96)[0], -256)
        self.assertGreater(evaluate(BALANCED, 96)[0], 0)

    def test_host(self):
        self.assertEqual(evaluate(BALANCED, 96, Limits(host=5120))[1], -128)
        self.assertEqual(evaluate(BALANCED, 96, Limits(cow=1920))[1], 0)

    def test_cap_tradeoff(self):
        self.assertEqual(evaluate(SKEW, 96, Limits(cap=3584)), (256, 384, 700))

    def test_cold_start(self):
        self.assertEqual(evaluate(BALANCED, 0)[2], -18500)
        self.assertEqual(evaluate(BALANCED, 85)[2], -1500)

    def test_grid(self):
        for hit in range(101):
            for cap in range(2048, 4097, 128):
                cache, host, origin = evaluate(BALANCED, hit, replace(Limits(), cap=cap))
                self.assertEqual(cache, cap - 2304)
                self.assertEqual(host, 3968 - cap)
                self.assertEqual(origin, 200 * hit - 18500)

    def test_invalid(self):
        for parts, hit in (((), 80), ((-1,), 50), (BALANCED, 101), (BALANCED, True)):
            with self.assertRaises(ValueError):
                evaluate(parts, hit)
        with self.assertRaises(ValueError):
            dataset([(-1, 512)])


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("case cache_MiB host_MiB origin_requests_per_second")
    for name, parts, hit in (("balanced", BALANCED, 96), ("skew", SKEW, 96),
                             ("churn", BALANCED, 85), ("cold", BALANCED, 0)):
        print(name, *evaluate(parts, hit))
    sys.stdout.flush()
    unittest.main(verbosity=2)
