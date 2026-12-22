"""Single-threaded catalog cache with a manually controlled monotonic clock."""
import unittest
from collections import OrderedDict
from dataclasses import dataclass


@dataclass(frozen=True)
class Key:
    tenant: str
    sku: str
    locale: str = "en"


class Cache:
    def __init__(self, capacity, ttl):
        if type(capacity) is not int or capacity <= 0 or type(ttl) is not int or ttl <= 0:
            raise ValueError("capacity and TTL must be positive integers")
        self.capacity = capacity
        self.ttl = ttl
        self.entries = OrderedDict()
        self.now = 0
        self.hits = self.misses = self.evictions = self.expirations = 0

    def advance(self, seconds):
        if type(seconds) is not int or seconds < 0:
            raise ValueError("clock must move forward in whole seconds")
        self.now += seconds

    def read(self, key, load):
        if key in self.entries:
            value, deadline = self.entries[key]
            if self.now < deadline:
                self.entries.move_to_end(key)
                self.hits += 1
                return value
            del self.entries[key]
            self.expirations += 1

        self.misses += 1
        value = load(key)
        # Sweep only on successful fills. This is linear in the small lab capacity.
        expired = [k for k, (_, end) in self.entries.items() if end <= self.now]
        for old in expired:
            del self.entries[old]
            self.expirations += 1
        if len(self.entries) == self.capacity:
            self.entries.popitem(last=False)
            self.evictions += 1
        self.entries[key] = (value, self.now + self.ttl)
        return value


A, B, C = (Key("north", sku) for sku in ("A", "B", "C"))


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.cache = Cache(capacity=2, ttl=10)
        self.source = {A: "pump", B: "motor", C: "valve"}

    def read(self, key):
        return self.cache.read(key, self.source.__getitem__)

    def test_recency_trace(self):
        for key in (A, B, A, C, B):
            self.read(key)
        self.assertEqual(list(self.cache.entries), [C, B])
        self.assertEqual((self.cache.hits, self.cache.misses, self.cache.evictions), (1, 4, 2))

    def test_fixed_expiry(self):
        self.read(A)
        self.source[A] = "pump kit"
        self.cache.advance(9)
        self.assertEqual(self.read(A), "pump")
        self.cache.advance(1)
        self.assertEqual(self.read(A), "pump kit")
        self.assertEqual(self.cache.expirations, 1)

    def test_expired_recent_entry_before_live_victim(self):
        self.read(A)
        self.cache.advance(5)
        self.read(B)
        self.read(A)
        self.cache.advance(5)
        self.read(C)
        self.assertEqual(list(self.cache.entries), [B, C])
        self.assertEqual((self.cache.expirations, self.cache.evictions), (1, 0))

    def test_tenant_and_locale(self):
        self.source[Key("south", "A")] = "seal"
        self.source[Key("north", "A", "fr")] = "pompe"
        self.assertEqual(self.read(A), "pump")
        self.assertEqual(self.read(Key("south", "A")), "seal")
        self.assertEqual(self.read(Key("north", "A", "fr")), "pompe")

    def test_loader_failure_and_retry(self):
        self.read(A)
        self.read(B)
        del self.source[C]
        with self.assertRaises(KeyError):
            self.read(C)
        self.assertEqual(list(self.cache.entries), [A, B])
        self.source[C] = "valve"
        self.assertEqual(self.read(C), "valve")

    def test_invalid_limits(self):
        for capacity, ttl in [(0, 1), (1, 0), (-1, 1)]:
            with self.assertRaises(ValueError):
                Cache(capacity, ttl)
        with self.assertRaises(ValueError):
            self.cache.advance(-1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
