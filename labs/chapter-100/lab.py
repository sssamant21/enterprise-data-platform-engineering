"""Local lifecycle rehearsal. Only call with a disposable fixture directory."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

SOURCE = {1: [("A", "01", 2000), ("A", "02", 2500), ("B", "01", 900)],
          2: [("A", "01", 2300), ("A", "02", 2500), ("B", "01", 900)]}
CONTROL = {1: [("01", 2000), ("02", 2500)], 2: [("01", 2300), ("02", 2500)]}


def setup(root):
    with closing(sqlite3.connect(root / "catalog.db")) as db:
        db.executescript("""
            CREATE TABLE release_log(rev INTEGER PRIMARY KEY, digest TEXT NOT NULL);
            CREATE TABLE locator(rev INTEGER, code TEXT, pos INTEGER, size INTEGER,
                                 PRIMARY KEY(rev, code)) STRICT;
        """)


def check(body, rev):
    rows = [json.loads(line) for line in body.splitlines()]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE restored(tenant TEXT, code TEXT, cents INTEGER, "
                   "PRIMARY KEY(tenant,code), CHECK(tenant='A')) STRICT")
        db.executemany("INSERT INTO restored VALUES (?,?,?)", rows)
        actual = db.execute("SELECT code,cents FROM restored ORDER BY code").fetchall()
        if actual != CONTROL[rev]:
            raise ValueError("source control")
        return sum(amount for _, amount in actual)


def publish(root, rev, source, interrupt=False):
    if rev not in CONTROL:
        raise ValueError("unknown release")
    data, locators = bytearray(), []
    for tenant, code, cents in sorted(source):
        if tenant != "A":
            continue
        line = json.dumps([tenant, code, cents], separators=(",", ":")).encode() + b"\n"
        locators.append((rev, code, len(data), len(line)))
        data.extend(line)
    path = root / f"r{rev}.jsonl"
    try:
        with path.open("xb") as stream:
            stream.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError("conflicting retry")
    body = path.read_bytes()
    if body != data:
        raise ValueError("readback")
    check(body, rev)
    digest = sha256(body).hexdigest()
    with closing(sqlite3.connect(root / "catalog.db")) as db, db:
        old = db.execute("SELECT digest FROM release_log WHERE rev=?", (rev,)).fetchone()
        if old:
            if old != (digest,):
                raise ValueError("catalog conflict")
            return "already published"
        head = db.execute("SELECT COALESCE(MAX(rev),0) FROM release_log").fetchone()[0]
        if rev != head + 1:
            raise ValueError("missing predecessor")
        db.executemany("INSERT INTO locator VALUES (?,?,?,?)", locators)
        if interrupt:
            raise RuntimeError("before receipt")
        db.execute("INSERT INTO release_log VALUES (?,?)", (rev, digest))
    return "published"


def read(root, rev=None, code=None):
    with closing(sqlite3.connect(root / "catalog.db")) as db:
        if rev is None:
            rev = db.execute("SELECT MAX(rev) FROM release_log").fetchone()[0]
        receipt = db.execute("SELECT digest FROM release_log WHERE rev=?", (rev,)).fetchone()
        if not receipt:
            raise LookupError("unpublished")
        body = (root / f"r{rev}.jsonl").read_bytes()
        if sha256(body).hexdigest() != receipt[0]:
            raise ValueError("integrity")
        if code is None:
            return rev, check(body, rev)
        hit = db.execute("SELECT pos,size FROM locator WHERE rev=? AND code=?",
                         (rev, code)).fetchone()
        if not hit:
            raise LookupError("missing code")
        pos, size = hit
        row = json.loads(body[pos:pos + size])
        if row[:2] != ["A", code]:
            raise ValueError("wrong locator")
        return rev, row[2]


def review(root, rev, day, hold, referenced):
    # Dry run only. Day 60 is a synthetic review boundary.
    read(root, rev)
    if hold is not False or referenced is not False or day < 60 or rev == read(root)[0]:
        return "preserve"
    return "review only"


class Lifecycle(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        setup(self.root)
        publish(self.root, 1, SOURCE[1])

    def test_history(self):
        publish(self.root, 2, SOURCE[2])
        self.assertEqual(read(self.root), (2, 4800))
        self.assertEqual(read(self.root, 1), (1, 4500))
        self.assertEqual(read(self.root, code="01"), (2, 2300))

    def test_interrupt(self):
        with self.assertRaises(RuntimeError):
            publish(self.root, 2, SOURCE[2], True)
        self.assertTrue((self.root / "r2.jsonl").exists())
        self.assertEqual(read(self.root), (1, 4500))
        with self.assertRaises(LookupError):
            read(self.root, 2)
        self.assertEqual(publish(self.root, 2, SOURCE[2]), "published")

    def test_replay(self):
        self.assertEqual(publish(self.root, 1, reversed(SOURCE[1])), "already published")

    def test_conflict(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            publish(self.root, 1, SOURCE[2])

    def test_equal_total(self):
        with self.assertRaisesRegex(ValueError, "control"):
            publish(self.root, 2, [("A", "01", 2400), ("A", "02", 2400)])
        self.assertEqual(read(self.root), (1, 4500))

    def test_duplicate(self):
        with self.assertRaises(sqlite3.IntegrityError):
            publish(self.root, 2, SOURCE[2] + SOURCE[2][:1])

    def test_corruption(self):
        (self.root / "r1.jsonl").write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "integrity"):
            read(self.root)

    def test_locator(self):
        with closing(sqlite3.connect(self.root / "catalog.db")) as db, db:
            db.execute("UPDATE locator SET pos=0 WHERE code='02'")
        with self.assertRaisesRegex(ValueError, "locator"):
            read(self.root, code="02")

    def test_disposition(self):
        publish(self.root, 2, SOURCE[2])
        for hold, ref in [(True, False), (None, False), (False, True)]:
            self.assertEqual(review(self.root, 1, 60, hold, ref), "preserve")
        self.assertEqual(review(self.root, 2, 60, False, False), "preserve")
        self.assertEqual(review(self.root, 1, 59, False, False), "preserve")
        self.assertEqual(review(self.root, 1, 60, False, False), "review only")
        self.assertEqual(read(self.root, 1), (1, 4500))


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        root = Path(folder)
        setup(root)
        for revision in (1, 2):
            print(publish(root, revision, SOURCE[revision]), read(root), flush=True)
        print("original", read(root, 1), "current line", read(root, code="01"), flush=True)
        print("held", review(root, 1, 60, True, False), flush=True)
    print("workspace removed", not root.exists(), flush=True)
    unittest.main(verbosity=2)
