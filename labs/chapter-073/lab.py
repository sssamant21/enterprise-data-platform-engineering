"""Model a byte-limited price cache on one synthetic monotonic timeline."""
import json
import unittest
from collections import OrderedDict
from dataclasses import dataclass


def key(tenant, sku, currency="USD", schema="v1"):
    fields = [schema, tenant, sku, currency]
    if any(not isinstance(field, str) or not field for field in fields):
        raise ValueError("missing key component")
    return json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class Entry:
    payload: bytes
    deadline: int


class Cache:
    def __init__(self, budget):
        self.budget = budget
        self.used = 0
        self.items = OrderedDict()
        self.evictions = 0

    def remove(self, name):
        entry = self.items.pop(name)
        self.used -= len(name) + len(entry.payload)

    def get(self, name, now):
        entry = self.items.get(name)
        if entry is None:
            return None
        if now >= entry.deadline:
            self.remove(name)
            return None
        self.items.move_to_end(name)
        return entry

    def put(self, name, entry, now):
        size = len(name) + len(entry.payload)
        if name in self.items:
            self.remove(name)
        if size > self.budget or entry.deadline <= now:
            return False
        for old in list(self.items):
            if self.items[old].deadline <= now:
                self.remove(old)
        while self.used + size > self.budget:
            self.remove(next(iter(self.items)))
            self.evictions += 1
        self.items[name] = entry
        self.used += size
        return True


A, B, C = (key("north", sku) for sku in "ABC")


class PolicyTests(unittest.TestCase):
    def test_component_boundaries(self):
        self.assertNotEqual(key("a:b", "c"), key("a", "b:c"))
        self.assertNotEqual(A, key("north", "A", "EUR"))
        self.assertNotEqual(A, key("north", "A", schema="v2"))
        with self.assertRaises(ValueError):
            key("", "A")

    def test_promotion_keeps_deadline(self):
        shared, local = Cache(100), Cache(100)
        shared.put(A, Entry(b"1200", 30), 6)
        local.put(A, shared.get(A, 28), 28)
        self.assertEqual(local.get(A, 29).payload, b"1200")
        self.assertIsNone(local.get(A, 30))
        self.assertFalse(local.put(A, Entry(b"1200", 30), 31))

    def test_byte_pressure(self):
        cache = Cache(2 * (len(A) + 4))
        for name in (A, B):
            cache.put(name, Entry(b"1200", 30), 0)
        cache.get(A, 1)
        cache.put(C, Entry(b"1400", 30), 2)
        self.assertEqual(list(cache.items), [A, C])
        self.assertEqual(cache.used, cache.budget)
        self.assertEqual(cache.evictions, 1)

    def test_oversize_replacement(self):
        cache = Cache(100)
        cache.put(A, Entry(b"1200", 30), 0)
        cache.put(B, Entry(b"1000", 30), 0)
        self.assertFalse(cache.put(A, Entry(b"x" * 101, 40), 2))
        self.assertIsNone(cache.get(A, 2))
        self.assertEqual(cache.used, len(B) + 4)
        self.assertEqual(cache.evictions, 0)

    def test_expired_before_live(self):
        cache = Cache(2 * (len(A) + 4))
        cache.put(A, Entry(b"1200", 30), 0)
        cache.put(B, Entry(b"1000", 5), 0)
        cache.put(C, Entry(b"1100", 35), 5)
        self.assertEqual(list(cache.items), [A, C])
        self.assertEqual(cache.evictions, 0)

    def test_key_bytes(self):
        self.assertEqual(len(key("café", "A")), len(key("cafe", "A")) + 1)


if __name__ == "__main__":
    print("Key bytes:", len(A), "Two-entry budget:", 2 * (len(A) + 4), flush=True)
    unittest.main(verbosity=2)
