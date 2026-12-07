"""Synthetic JSON Lines objects and a trusted release manifest."""
import hashlib
import json
import unittest


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_release(objects, manifest):
    seen = set()
    rows = {}
    for key, expected, count in manifest:
        if key in seen:
            raise ValueError("repeated key")
        seen.add(key)
        data = objects[key]
        if digest(data) != expected:
            raise ValueError("digest mismatch")
        lines = data.decode("utf-8").splitlines()
        if len(lines) != count:
            raise ValueError("row count")
        for line in lines:
            row = json.loads(line)
            if (type(row) is not dict or set(row) != {"id", "cents"}
                    or type(row["id"]) is not str or not row["id"]
                    or type(row["cents"]) is not int):
                raise ValueError("schema")
            if row["id"] in rows:
                raise ValueError("duplicate id")
            rows[row["id"]] = row["cents"]
    return len(rows), sum(rows.values())


class Release(unittest.TestCase):
    def setUp(self):
        self.data = {"r1/a": b'{"id":"A","cents":1200}\n',
                     "r1/b": b'{"id":"B","cents":800}\n'}
        self.manifest = [(k, digest(v), 1) for k, v in self.data.items()]

    def read(self):
        return read_release(self.data, self.manifest)

    def test_unlisted_retry(self):
        self.data["r1/retry"] = self.data["r1/a"]
        self.assertEqual(self.read(), (2, 2000))

    def test_missing_and_restore(self):
        saved = self.data.pop("r1/b")
        with self.assertRaises(KeyError):
            self.read()
        self.data["r1/b"] = saved
        self.assertEqual(self.read(), (2, 2000))

    def test_corrupt(self):
        self.data["r1/a"] = self.data["r1/a"].replace(b"1200", b"1201")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.read()

    def test_repeated_key(self):
        self.manifest.append(self.manifest[0])
        with self.assertRaisesRegex(ValueError, "repeated key"):
            self.read()

    def test_duplicate_id(self):
        self.data["r1/b"] = self.data["r1/a"]
        self.manifest[1] = ("r1/b", digest(self.data["r1/b"]), 1)
        with self.assertRaisesRegex(ValueError, "duplicate id"):
            self.read()

    def test_schema(self):
        self.data["r1/b"] = b'{"id":"B","cents":true}\n'
        self.manifest[1] = ("r1/b", digest(self.data["r1/b"]), 1)
        with self.assertRaisesRegex(ValueError, "schema"):
            self.read()

    def test_count(self):
        self.manifest[0] = ("r1/a", digest(self.data["r1/a"]), 2)
        with self.assertRaisesRegex(ValueError, "row count"):
            self.read()


if __name__ == "__main__":
    unittest.main(verbosity=2)
