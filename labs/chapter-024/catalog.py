"""Sequential model of conditional writes and an asynchronous index."""
import unittest
from copy import deepcopy


class Catalog:
    def __init__(self):
        self.docs = {}
        self.index = {}

    def put(self, key, expected, doc):
        current = self.docs.get(key, (0, None))[0]
        if current != expected:
            return False
        self.docs[key] = (current + 1, deepcopy(doc))
        return True

    def project(self, key):
        version, doc = self.docs[key]
        self.index[key] = (version, doc["category"])

    def browse(self, tenant, category):
        return sorted(sku for (owner, sku), (_, value) in self.index.items()
                      if owner == tenant and value == category)


class Checks(unittest.TestCase):
    def setUp(self):
        self.c = Catalog()
        self.key = ("north", "A7")
        self.doc = {"category": "tools", "spec": {"mass_g": 300}}
        self.assertTrue(self.c.put(self.key, 0, self.doc))

    def test_duplicate_create(self):
        self.assertFalse(self.c.put(self.key, 0, self.doc))

    def test_stale_editor(self):
        self.assertTrue(self.c.put(self.key, 1, {"category": "parts"}))
        self.assertFalse(self.c.put(self.key, 1, self.doc))
        self.assertEqual(self.c.docs[self.key], (2, {"category": "parts"}))

    def test_snapshot(self):
        self.doc["spec"]["mass_g"] = 900
        self.assertEqual(self.c.docs[self.key][1]["spec"]["mass_g"], 300)

    def test_tenant_scope(self):
        self.c.project(self.key)
        self.assertEqual(self.c.browse("south", "tools"), [])

    def test_repair(self):
        self.c.project(self.key)
        self.c.put(self.key, 1, {"category": "parts"})
        self.assertEqual(self.c.browse("north", "tools"), ["A7"])
        self.c.project(self.key)
        self.c.project(self.key)
        self.assertEqual(self.c.browse("north", "tools"), [])
        self.assertEqual(self.c.browse("north", "parts"), ["A7"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
