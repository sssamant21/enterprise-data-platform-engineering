"""Offline release catalog and versioned-object model. Synthetic USD cents."""
from dataclasses import dataclass, replace
import hashlib
import json
import unittest


@dataclass(frozen=True)
class Change:
    ticket: str
    base: str
    effective: int
    line: str
    old: int
    new: int
    control: int


FIX = Change("c1", "r1", 4, "A", 2000, 2300, 4800)


class Archive:
    def __init__(self):
        self.objects = {}
        self.history = [("r1", 6, self.write({"A": 2000, "B": 2500}))]
        self.receipts = {}

    def write(self, rows):
        payload = json.dumps(rows, sort_keys=True).encode()
        version = f"v{len(self.objects) + 1}"
        self.objects[version] = payload
        return version, hashlib.sha256(payload).hexdigest()

    def read(self, ref):
        version, digest = ref
        payload = self.objects[version]
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError("digest mismatch")
        return json.loads(payload)

    def report(self, known_day, effective_day):
        for release, day, ref in reversed(self.history):
            if day <= known_day:
                rows = self.read(ref)
                return release, sum(v for k, v in rows.items()
                                    if {"A": 4, "B": 5}[k] <= effective_day)
        raise LookupError("no publication")

    def publish(self, change, day, interrupt=False):
        if change.ticket in self.receipts:
            prior, release = self.receipts[change.ticket]
            if change != prior:
                raise ValueError("ticket conflict")
            return release
        head, prior_day, ref = self.history[-1]
        if head != change.base or day <= prior_day:
            raise ValueError("stale publication")
        rows = self.read(ref)
        if (change.line != "A" or change.effective != 4
                or rows["A"] != change.old or type(change.new) is not int):
            raise ValueError("precondition")
        rows["A"] = change.new
        candidate = self.write(rows)
        if sum(self.read(candidate).values()) != change.control:
            raise ValueError("control mismatch")
        if interrupt:
            raise RuntimeError("before catalog commit")
        release = f"r{len(self.history) + 1}"
        # Single writer only. A durable catalog must commit both records atomically.
        self.history.append((release, day, candidate))
        self.receipts[change.ticket] = (change, release)
        return release


class Tests(unittest.TestCase):
    def setUp(self):
        self.a = Archive()

    def test_two_clocks(self):
        self.a.publish(FIX, 10)
        self.assertEqual(self.a.report(9, 5), ("r1", 4500))
        self.assertEqual(self.a.report(10, 5), ("r2", 4800))
        self.assertEqual(self.a.report(10, 4), ("r2", 2300))
        self.assertEqual(self.a.report(10, 3), ("r2", 0))

    def test_no_release(self):
        with self.assertRaises(LookupError):
            self.a.report(5, 5)

    def test_retry(self):
        self.a.publish(FIX, 10)
        self.assertEqual(self.a.publish(FIX, 11), "r2")
        self.assertEqual(len(self.a.objects), 2)

    def test_conflict(self):
        self.a.publish(FIX, 10)
        with self.assertRaisesRegex(ValueError, "ticket"):
            self.a.publish(replace(FIX, new=2500), 11)

    def test_stale(self):
        self.a.publish(FIX, 10)
        with self.assertRaisesRegex(ValueError, "stale"):
            self.a.publish(replace(FIX, ticket="c2"), 11)

    def test_wrong_original(self):
        with self.assertRaisesRegex(ValueError, "precondition"):
            self.a.publish(replace(FIX, old=1999), 10)

    def test_interruption(self):
        with self.assertRaises(RuntimeError):
            self.a.publish(FIX, 10, interrupt=True)
        self.assertEqual(self.a.report(10, 5), ("r1", 4500))
        self.a.publish(FIX, 11)
        self.assertEqual(self.a.history[-1][2][0], "v3")
        self.assertEqual(self.a.report(10, 5), ("r1", 4500))

    def test_failed_control(self):
        with self.assertRaisesRegex(ValueError, "control"):
            self.a.publish(replace(FIX, control=4700), 10)
        self.assertEqual(self.a.report(10, 5), ("r1", 4500))

    def test_damage(self):
        self.a.publish(FIX, 10)
        self.a.objects["v1"] = b"{}"
        with self.assertRaisesRegex(ValueError, "digest"):
            self.a.report(6, 5)
        self.assertEqual(self.a.report(10, 5), ("r2", 4800))


if __name__ == "__main__":
    demo = Archive()
    demo.publish(FIX, 10)
    for known, effective in [(6, 5), (10, 5), (10, 4)]:
        print(known, effective, demo.report(known, effective), flush=True)
    unittest.main(verbosity=2)
