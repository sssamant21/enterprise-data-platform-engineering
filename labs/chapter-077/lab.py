"""Synthetic policy exercise. No external services, identities or health records."""
import unittest
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Grant:
    tenant: str
    epoch: int
    scopes: frozenset[str]


class Portal:
    def __init__(self):
        both = frozenset({"template", "restricted"})
        self.grants = {"worker1": Grant("north", 1, both),
                       "worker2": Grant("south", 1, both)}
        self.templates = {("north", "7"): "Blue form", ("south", "7"): "Green form"}
        self.cache = {}
        self.metrics = Counter()
        self.policy_online = True
        self.cache_online = True

    def authorize(self, worker, kind):
        if not self.policy_online:
            raise PermissionError("policy unavailable")
        grant = self.grants.get(worker)
        if grant is None or kind not in grant.scopes:
            raise PermissionError("access denied")
        return grant

    def read(self, worker, kind, item, after_load=None):
        grant = self.authorize(worker, kind)
        if kind == "restricted":
            self.metrics["bypass"] += 1
            return "synthetic restricted response", "no-store"
        if kind != "template":
            raise PermissionError("unsupported resource")
        key = (grant.tenant, grant.epoch, kind, item)
        if self.cache_online and key in self.cache:
            self.metrics["hit"] += 1
            return self.cache[key], "no-store"

        self.metrics["load"] += 1
        value = self.templates[grant.tenant, item]
        if after_load:
            after_load()
        if self.authorize(worker, kind) != grant:
            raise PermissionError("grant changed")
        if self.cache_online:
            self.cache[key] = value
        return value, "no-store"


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.portal = Portal()

    def test_same_local_id(self):
        for worker, expected in (("worker1", "Blue form"), ("worker2", "Green form")):
            for _ in range(2):
                self.assertEqual(self.portal.read(worker, "template", "7")[0], expected)
        self.assertEqual(self.portal.metrics, {"load": 2, "hit": 2})

    def test_revocation_on_hit(self):
        self.portal.read("worker1", "template", "7")
        del self.portal.grants["worker1"]
        with self.assertRaises(PermissionError):
            self.portal.read("worker1", "template", "7")
        self.assertEqual(self.portal.metrics["hit"], 0)

    def test_policy_outage(self):
        self.portal.read("worker1", "template", "7")
        self.portal.policy_online = False
        with self.assertRaises(PermissionError):
            self.portal.read("worker1", "template", "7")
        self.portal.policy_online = True
        self.assertEqual(self.portal.read("worker1", "template", "7")[0], "Blue form")

    def test_change_during_load(self):
        def change():
            self.portal.grants["worker1"] = Grant("south", 2, frozenset({"template"}))

        with self.assertRaises(PermissionError):
            self.portal.read("worker1", "template", "7", after_load=change)
        self.assertFalse(self.portal.cache)
        self.assertEqual(self.portal.read("worker1", "template", "7")[0], "Green form")

    def test_restricted_bypass(self):
        for _ in range(2):
            _, directive = self.portal.read("worker1", "restricted", "synthetic-id")
            self.assertEqual(directive, "no-store")
        self.assertFalse(self.portal.cache)
        self.assertEqual(self.portal.metrics, {"bypass": 2})

    def test_cache_outage(self):
        self.portal.cache_online = False
        self.assertEqual(self.portal.read("worker1", "template", "7")[0], "Blue form")
        self.assertFalse(self.portal.cache)
        self.portal.cache_online = True
        self.portal.read("worker1", "template", "7")
        self.assertEqual(self.portal.metrics["load"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
