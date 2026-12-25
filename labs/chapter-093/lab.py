"""Offline byte-range lookup for immutable, uncompressed UTF-8 records."""
import hashlib
import json
import unittest
from dataclasses import dataclass, replace

ROWS = [("A", "01", "caf\u00e9"), ("A", "02", "blue"), ("B", "02", "gold")]


@dataclass(frozen=True)
class Entry:
    key: str
    start: int
    size: int
    digest: bytes


def pack(release, rows):
    buffers, index = {}, {}
    for tenant, code, note in sorted(rows):
        identity = (release, tenant, code)
        if identity in index:
            raise ValueError("duplicate identity")
        key = f"{release}/{tenant}/part-000.jsonl"
        buf = buffers.setdefault(key, bytearray())
        payload = json.dumps([tenant, code, note], ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8") + b"\n"
        index[identity] = Entry(key, len(buf), len(payload), hashlib.sha256(payload).digest())
        buf.extend(payload)
    return {k: bytes(v) for k, v in buffers.items()}, index


def lookup(objects, index, release, tenant, code):
    # The application supplies an already authorized tenant and pinned release.
    entry = index[release, tenant, code]
    if entry.key != f"{release}/{tenant}/part-000.jsonl":
        raise ValueError("scope mismatch")
    body = objects[entry.key]
    end = entry.start + entry.size
    if entry.start < 0 or entry.size <= 0 or end > len(body):
        raise ValueError("invalid extent")
    payload = body[entry.start:end]
    if hashlib.sha256(payload).digest() != entry.digest:
        raise ValueError("checksum mismatch")
    row = json.loads(payload)
    if row[:2] != [tenant, code]:
        raise ValueError("wrong identity")
    return row


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.objects, self.index = pack("r1", ROWS)
        self.key = ("r1", "A", "02")

    def test_bytes(self):
        first = self.objects["r1/A/part-000.jsonl"].splitlines(keepends=True)[0]
        self.assertEqual(self.index[self.key].start, len(first))
        self.assertEqual(len(first), len(first.decode()) + 1)

    def test_tenants(self):
        self.assertEqual(lookup(self.objects, self.index, *self.key)[2], "blue")
        self.assertEqual(lookup(self.objects, self.index, "r1", "B", "02")[2], "gold")

    def test_wrong_record(self):
        self.index[self.key] = self.index["r1", "A", "01"]
        with self.assertRaisesRegex(ValueError, "identity"):
            lookup(self.objects, self.index, *self.key)

    def test_stale_release(self):
        self.index[self.key] = replace(self.index[self.key], key="r2/A/part-000.jsonl")
        with self.assertRaisesRegex(ValueError, "scope"):
            lookup(self.objects, self.index, *self.key)

    def test_truncated(self):
        k = self.index[self.key].key
        self.objects[k] = self.objects[k][:-1]
        with self.assertRaisesRegex(ValueError, "extent"):
            lookup(self.objects, self.index, *self.key)

    def test_damage_and_rebuild(self):
        k = self.index[self.key].key
        self.objects[k] = self.objects[k].replace(b"blue", b"plum")
        with self.assertRaisesRegex(ValueError, "checksum"):
            lookup(self.objects, self.index, *self.key)
        restored, index = pack("r2", ROWS)
        self.assertEqual(lookup(restored, index, "r2", "A", "02")[2], "blue")

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            pack("r1", ROWS + ROWS[:1])

    def test_missing(self):
        with self.assertRaises(KeyError):
            lookup(self.objects, self.index, "r1", "B", "01")


if __name__ == "__main__":
    objects, index = pack("r1", ROWS)
    for identity, item in index.items():
        print(identity, item.key, f"bytes={item.start}-{item.start + item.size - 1}",
              lookup(objects, index, *identity), flush=True)
    unittest.main(verbosity=2)
