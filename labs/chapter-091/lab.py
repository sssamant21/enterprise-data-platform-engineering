"""Offline, single-process publication model. No network or credentials."""
import hashlib
import json
import unittest

PARTS = {"east": b"A,2000\nC,300\n", "west": b"B,2500\nD,-200\n"}


class Store:
    def __init__(self):
        self.objects = {}

    def create(self, key, body):
        # Model create-if-absent followed by comparison on an existing key.
        if self.objects.setdefault(key, body) != body:
            raise ValueError("conflicting content")

    def get(self, key):
        if key not in self.objects:
            raise LookupError("unavailable object")
        return self.objects[key]


def metadata(body):
    return [len(body), hashlib.sha256(body).hexdigest()]


def manifest(parts):
    if set(parts) != {"east", "west"} or not all(parts.values()):
        raise ValueError("incomplete inventory")
    return json.dumps({name: metadata(body) for name, body in parts.items()},
                      sort_keys=True, separators=(",", ":")).encode()


def publish(store, release, parts, interrupt=False):
    expected = manifest(parts)
    for name in sorted(parts):
        store.create(f"{release}/{name}.csv", parts[name])
    if interrupt:
        raise RuntimeError("before publication")
    store.create(f"{release}/manifest.json", expected)


def read(store, release):
    spec = json.loads(store.get(f"{release}/manifest.json"))
    if not isinstance(spec, dict) or set(spec) != {"east", "west"}:
        raise ValueError("invalid manifest")
    result = {}
    for name in sorted(spec):
        body = store.get(f"{release}/{name}.csv")
        if metadata(body) != spec[name]:
            raise ValueError("integrity mismatch")
        result[name] = body
    return result


def totals(parts):
    return {name: sum(int(line.split(b",")[1]) for line in body.splitlines())
            for name, body in parts.items()}


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.s = Store()
        publish(self.s, "r1", PARTS)

    def test_totals(self):
        self.assertEqual(totals(read(self.s, "r1")), {"east": 2300, "west": 2300})

    def test_interruption_and_retry(self):
        with self.assertRaises(RuntimeError):
            publish(self.s, "r2", PARTS, interrupt=True)
        with self.assertRaises(LookupError):
            read(self.s, "r2")
        self.assertEqual(read(self.s, "r1"), PARTS)
        publish(self.s, "r2", PARTS)
        self.assertEqual(read(self.s, "r2"), PARTS)

    def test_reordered_retry(self):
        publish(self.s, "r1", dict(reversed(list(PARTS.items()))))
        self.assertEqual(len(self.s.objects), 3)

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            publish(self.s, "r1", PARTS | {"east": b"A,100\n"})
        self.assertEqual(read(self.s, "r1"), PARTS)

    def test_missing_part(self):
        self.s.objects.pop("r1/west.csv")
        with self.assertRaises(LookupError):
            read(self.s, "r1")

    def test_equal_length_change(self):
        self.s.objects["r1/east.csv"] = PARTS["east"].replace(b"300", b"301")
        with self.assertRaisesRegex(ValueError, "integrity"):
            read(self.s, "r1")

    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError, "inventory"):
            publish(self.s, "r2", {"east": PARTS["east"]})
        self.assertEqual(len(self.s.objects), 3)

    def test_unlisted(self):
        self.s.create("r1/notes.txt", b"ignore")
        self.assertEqual(read(self.s, "r1"), PARTS)


if __name__ == "__main__":
    demo = Store()
    publish(demo, "r1", PARTS)
    print(sorted(demo.objects), flush=True)
    print(totals(read(demo, "r1")), flush=True)
    unittest.main(verbosity=2)
