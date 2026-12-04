"""One synthetic equipment manual, two revisions, three read paths."""
from hashlib import sha256
import unittest

MANUAL = "pump-7"
REVISIONS = {(MANUAL, 1): b"amber valve", (MANUAL, 2): b"blue valve"}


def build_index(current, revisions):
    postings = {}
    for manual, version in current.items():
        for term in revisions[manual, version].decode("utf-8").lower().split():
            postings.setdefault(term, set()).add((manual, version))
    return postings


def read_revision(key, cache, revisions):
    if key in cache:
        return cache[key], "hit"
    payload = revisions[key]
    cache[key] = payload
    return payload, "miss"


def restore(key, objects, manifest):
    payload = objects[key]
    if sha256(payload).hexdigest() != manifest[key]:
        raise ValueError("archive checksum mismatch")
    return payload


class ReadPathTests(unittest.TestCase):
    def test_rebuild_replaces_old_term(self):
        old = build_index({MANUAL: 1}, REVISIONS)
        new = build_index({MANUAL: 2}, REVISIONS)
        self.assertIn((MANUAL, 1), old["amber"])
        self.assertNotIn("amber", new)
        self.assertEqual(new["blue"], {(MANUAL, 2)})

    def test_cache_separates_versions(self):
        cache = {}
        for v in (1, 2):
            key = MANUAL, v
            self.assertEqual(read_revision(key, cache, REVISIONS), (REVISIONS[key], "miss"))
            self.assertEqual(read_revision(key, cache, REVISIONS), (REVISIONS[key], "hit"))

    def test_cold_cache_recovers(self):
        key = MANUAL, 2
        self.assertEqual(read_revision(key, {}, REVISIONS), (b"blue valve", "miss"))

    def test_archive_restore_and_corruption(self):
        key = MANUAL, 1
        manifest = {key: sha256(b"amber valve").hexdigest()}
        self.assertEqual(restore(key, REVISIONS, manifest), b"amber valve")
        with self.assertRaisesRegex(ValueError, "checksum"):
            restore(key, {key: b"blue valve"}, manifest)

    def test_missing_archive(self):
        with self.assertRaises(KeyError):
            restore((MANUAL, 1), {}, {})


if __name__ == "__main__":
    index = build_index({MANUAL: 1}, REVISIONS)
    print("Index before refresh:", sorted(index.get("blue", set())))
    index = build_index({MANUAL: 2}, REVISIONS)
    key, = index["blue"]
    cache = {}
    print("First and second read:", *(read_revision(key, cache, REVISIONS)[1] for _ in range(2)))
    old = MANUAL, 1
    manifest = {old: sha256(b"amber valve").hexdigest()}
    print("Restored revision 1:", restore(old, REVISIONS, manifest).decode())
