"""Synthetic, single-writer archive rehearsal using a temporary directory."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

# Tenant, integer UTC day, string _id, signed cents. Day 30 is excluded.
ROWS = (("A", 29, "02", -200), ("B", 28, "04", 900),
        ("A", 28, "01", 2000), ("A", 29, "03", 300), ("A", 30, "05", 800))
CONTROL = [("01", 28, 2000), ("02", 29, -200), ("03", 29, 300)]
SCOPE = {"snapshot": "s1", "tenant": "A", "start": 28, "stop": 30, "schema": 1}


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def create(path, data):
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError("conflicting object")
    if path.read_bytes() != data:
        raise ValueError("readback")


def verify(root, manifest):
    if manifest["scope"] != SCOPE or len(manifest["parts"]) != 2:
        raise ValueError("wrong scope or inventory")
    result = []
    for i, entry in enumerate(manifest["parts"]):
        name = f"part-{i}.jsonl"
        if entry["key"] != name:
            raise ValueError("unexpected key")
        body = (root / name).read_bytes()
        if sha256(body).hexdigest() != entry["sha256"]:
            raise ValueError("checksum")
        for line in body.splitlines():
            doc = json.loads(line)
            if doc["tenant"] != SCOPE["tenant"]:
                raise ValueError("tenant")
            result.append((doc["_id"], int(doc["day"]["$numberInt"]),
                           int(doc["cents"]["$numberLong"])))
    if result != CONTROL:
        raise ValueError("reconciliation")
    return result


def archive(root, rows=ROWS, interrupt=False):
    chosen = sorted((day, key, amount) for tenant, day, key, amount in rows
                    if tenant == "A" and 28 <= day < 30)
    if len({key for _, key, _ in chosen}) != len(chosen):
        raise ValueError("duplicate id")
    parts = []
    for i in range(0, len(chosen), 2):
        name = f"part-{i // 2}.jsonl"
        body = b"".join(encode({"tenant": "A", "_id": key,
                                "day": {"$numberInt": str(day)},
                                "cents": {"$numberLong": str(amount)}}) + b"\n"
                        for day, key, amount in chosen[i:i+2])
        create(root / name, body)
        parts.append({"key": name, "sha256": sha256(body).hexdigest()})
        if interrupt:
            raise RuntimeError("interrupted after first part")
    manifest = {"scope": dict(SCOPE), "parts": parts}
    verify(root, manifest)
    create(root / "manifest.json", encode(manifest))


def restore(root):
    return verify(root, json.loads((root / "manifest.json").read_bytes()))


class Archive(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_cutoff_and_ties(self):
        archive(self.root)
        self.assertEqual(restore(self.root), CONTROL)

    def test_interruption(self):
        with self.assertRaises(RuntimeError):
            archive(self.root, interrupt=True)
        with self.assertRaises(FileNotFoundError):
            restore(self.root)
        archive(self.root)
        self.assertEqual(restore(self.root), CONTROL)

    def test_retry(self):
        archive(self.root)
        archive(self.root, reversed(ROWS))
        self.assertEqual(len(list(self.root.iterdir())), 3)

    def test_conflict(self):
        archive(self.root)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            archive(self.root, (("A", 29, "02", 99),) + ROWS[1:])
        self.assertEqual(restore(self.root), CONTROL)

    def test_bad_source(self):
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            archive(self.root, (("A", 29, "02", 99),) + ROWS[1:])
        self.assertFalse((self.root / "manifest.json").exists())

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            archive(self.root, ROWS + ROWS[:1])

    def test_corruption(self):
        archive(self.root)
        (self.root / "part-1.jsonl").write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "checksum"):
            restore(self.root)

    def test_scope(self):
        archive(self.root)
        doc = json.loads((self.root / "manifest.json").read_bytes())
        doc["scope"]["snapshot"] = "s2"
        with self.assertRaisesRegex(ValueError, "scope"):
            verify(self.root, doc)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        root = Path(directory)
        archive(root)
        restored = restore(root)
        print(sorted(p.name for p in root.iterdir()), flush=True)
        print(restored, sum(x[2] for x in restored), flush=True)
    print("temporary workspace removed", not root.exists(), flush=True)
    unittest.main(verbosity=2)
