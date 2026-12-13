"""Read-only archive eligibility preview and version-pinned restore."""
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import unittest


@dataclass(frozen=True)
class Entry:
    tenant: str
    key: str
    version: str
    digest: str
    count: int
    retain_until: int
    hold: bool = False
    verified: bool = False


def restore(entry, tenant, objects):
    if entry.tenant != tenant:
        raise PermissionError("scope mismatch")
    payload = objects[entry.tenant, entry.key, entry.version]
    if sha256(payload).hexdigest() != entry.digest:
        raise ValueError("digest mismatch")
    rows = json.loads(payload)
    if not isinstance(rows, list) or len(rows) != entry.count:
        raise ValueError("count mismatch")
    return rows


def preview(entry, day):
    return entry.verified and not entry.hold and day >= entry.retain_until


class Archive(unittest.TestCase):
    def setUp(self):
        payload = b'[{"shipment":"A","units":3}]'
        self.entry = Entry("west", "window-7", "v1", sha256(payload).hexdigest(), 1, 90)
        self.objects = {("west", "window-7", "v1"): payload,
                        ("west", "window-7", "v2"): b'[]'}

    def test_pinned_restore(self):
        self.assertEqual(restore(self.entry, "west", self.objects), [{"shipment":"A","units":3}])

    def test_cross_tenant(self):
        with self.assertRaises(PermissionError):
            restore(self.entry, "east", {})

    def test_integrity(self):
        self.objects["west", "window-7", "v1"] = b'[]'
        with self.assertRaisesRegex(ValueError, "digest"):
            restore(self.entry, "west", self.objects)

    def test_control_total(self):
        with self.assertRaisesRegex(ValueError, "count"):
            restore(replace(self.entry, count=2), "west", self.objects)

    def test_preview(self):
        self.assertFalse(preview(self.entry, 100))
        verified = replace(self.entry, verified=True)
        self.assertFalse(preview(verified, 89))
        self.assertTrue(preview(verified, 90))
        self.assertFalse(preview(replace(verified, hold=True), 100))
        self.assertEqual(len(self.objects), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
