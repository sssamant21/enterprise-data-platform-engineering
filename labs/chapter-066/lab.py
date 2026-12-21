"""Single-process model of tenant routing and a guarded alias change."""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Document:
    tenant: int
    local_id: int
    revision: int
    title: str


class Catalog:
    def __init__(self):
        self.shards = {"blue": [{}, {}], "green": [{}, {}, {}]}
        self.active = "blue"
        self.source = {}

    def bucket(self, generation, tenant):
        return self.shards[generation][tenant % len(self.shards[generation])]

    def index(self, generation, document):
        key = (document.tenant, document.local_id)
        self.bucket(generation, document.tenant)[key] = document

    def publish(self, document):
        self.source[document.tenant, document.local_id] = document
        self.index(self.active, document)

    def search(self, authorized_tenant):
        if type(authorized_tenant) is not int or authorized_tenant <= 0:
            raise PermissionError("tenant context required")
        bucket = self.bucket(self.active, authorized_tenant)
        return sorted(doc.title for doc in bucket.values()
                      if doc.tenant == authorized_tenant)

    def switch(self, expected, target):
        if self.active != expected:
            raise RuntimeError("alias changed")
        expected_shards = [{} for _ in self.shards[target]]
        for key, doc in self.source.items():
            slot = doc.tenant % len(expected_shards)
            expected_shards[slot][key] = doc
        if self.shards[target] != expected_shards:
            raise ValueError("target fails reconciliation")
        self.active = target


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog()
        for doc in (Document(1, 7, 1, "pump"), Document(3, 7, 1, "valve"),
                    Document(2, 9, 1, "sensor")):
            self.catalog.publish(doc)
            self.catalog.index("green", doc)

    def test_collision_and_scope(self):
        self.assertIs(self.catalog.bucket("blue", 1), self.catalog.bucket("blue", 3))
        self.assertEqual(self.catalog.search(1), ["pump"])
        self.assertEqual(self.catalog.search(3), ["valve"])

    def test_missing_context(self):
        for tenant in (None, 0, True):
            with self.assertRaises(PermissionError):
                self.catalog.search(tenant)

    def test_changed_placement(self):
        self.catalog.switch("blue", "green")
        self.assertIn((3, 7), self.catalog.shards["green"][0])
        self.assertEqual(self.catalog.search(3), ["valve"])

    def test_same_count_stale_content(self):
        revised = Document(1, 7, 2, "pump kit")
        self.catalog.publish(revised)
        with self.assertRaises(ValueError):
            self.catalog.switch("blue", "green")
        self.assertEqual(self.catalog.active, "blue")
        self.catalog.index("green", revised)
        self.catalog.switch("blue", "green")
        self.assertEqual(self.catalog.search(1), ["pump kit"])

    def test_guarded_return(self):
        self.catalog.switch("blue", "green")
        revised = Document(2, 9, 2, "sensor kit")
        self.catalog.publish(revised)
        with self.assertRaises(ValueError):
            self.catalog.switch("green", "blue")
        self.catalog.index("blue", revised)
        self.catalog.switch("green", "blue")
        self.assertEqual(self.catalog.search(2), ["sensor kit"])

    def test_stale_operator(self):
        self.catalog.switch("blue", "green")
        with self.assertRaises(RuntimeError):
            self.catalog.switch("blue", "green")


if __name__ == "__main__":
    unittest.main(verbosity=2)
