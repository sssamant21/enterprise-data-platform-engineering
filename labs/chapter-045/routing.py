"""Fixed tenant bucket directory. Values name physical shards."""
import hashlib
import unittest


DIRECTORY = {"west": ("s1", "s2", "s1", "s2"), "east": ("s1",)}


def locate(tenant, order):
    owners = DIRECTORY[tenant]
    digest = hashlib.sha256(order.encode("utf-8")).digest()
    return owners[int.from_bytes(digest[:4], "big") % len(owners)]


class Store:
    def __init__(self):
        self.shards = {"s1": {}, "s2": {}}

    def put(self, tenant, order, due):
        self.shards[locate(tenant, order)][tenant, order] = due

    def page(self, tenant, limit):
        if limit <= 0:
            raise ValueError("positive limit required")
        candidates = []
        for owner in set(DIRECTORY[tenant]):
            rows = [(due, order) for (scope, order), due in self.shards[owner].items()
                    if scope == tenant]
            candidates.extend(sorted(rows)[:limit])
        return sorted(candidates)[:limit]


class Routing(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        for i in range(40):
            self.store.put("west", str(i), i % 3)
        self.store.put("east", "0", -1)

    def test_merge(self):
        expected = sorted((i % 3, str(i)) for i in range(40))[:5]
        self.assertEqual(self.store.page("west", 5), expected)

    def test_scope(self):
        self.assertEqual(self.store.page("east", 5), [(-1, "0")])
        self.assertTrue(all(due >= 0 for due, _ in self.store.page("west", 40)))

    def test_target(self):
        owner = locate("west", "7")
        self.assertEqual(self.store.shards[owner]["west", "7"], 1)
        self.assertEqual({locate("west", str(i)) for i in range(40)}, {"s1", "s2"})

    def test_unknown(self):
        with self.assertRaises(KeyError):
            self.store.page("unassigned", 5)

    def test_failed_shard(self):
        self.store.shards.pop("s2")
        with self.assertRaises(KeyError):
            self.store.page("west", 5)
        self.assertEqual(self.store.page("east", 1), [(-1, "0")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
