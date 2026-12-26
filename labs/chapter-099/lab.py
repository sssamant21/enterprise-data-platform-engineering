"""Offline disposition rehearsal. No storage client, file writes or delete API."""
from dataclasses import dataclass, replace
from hashlib import sha256
import unittest


@dataclass(frozen=True)
class Version:
    key: str
    version: str
    body: bytes
    until: int = 30
    hold: bool | None = False
    references: int = 0
    restored: bool = True

    @property
    def identity(self):
        return self.key, self.version


ROWS = (Version("A/report", "v1", b"old"),
        Version("A/report", "v2", b"current", references=1),
        Version("A/case", "v3", b"evidence", hold=True),
        Version("A/other", "v4", b"pending", hold=None),
        Version("A/new", "v5", b"recent", until=60),
        Version("B/report", "v6", b"separate"))
# Fixture manifest is frozen before any test variations.
DIGESTS = {v.identity: sha256(v.body).digest() for v in ROWS}
SCOPE = frozenset(v.identity for v in ROWS[:5])


def inventory(rows):
    result = {v.identity: v for v in rows}
    if len(result) != len(rows):
        raise ValueError("duplicate identity")
    return result


def review(rows, day=40):
    data = inventory(rows)
    if set(data) != set(DIGESTS):
        raise ValueError("inventory drift")
    decisions = {}
    for key in sorted(SCOPE):
        v = data[key]
        if sha256(v.body).digest() != DIGESTS[key]:
            raise ValueError("integrity failure")
        if v.hold is not False:
            reason = "hold" if v.hold is True else "unknown"
        elif v.until is None or day < v.until:
            reason = "retention"
        elif v.references != 0:
            reason = "referenced"
        elif v.restored is not True:
            reason = "restore pending"
        else:
            reason = "candidate"
        decisions[key] = reason
    return decisions


def rehearse(rows, approval=None, day=40):
    decisions = review(rows, day)
    candidates = frozenset(k for k, v in decisions.items() if v == "candidate")
    if approval is None:
        return decisions
    if not candidates or len(candidates) > 1 or approval != candidates:
        raise ValueError("stop and review")
    # Construct a hypothetical post-state. The original tuple remains unchanged.
    return tuple(v for v in rows if v.identity not in candidates)


def reconcile(before, after, approved):
    original, observed = inventory(before), inventory(after)
    if not approved or not approved <= SCOPE or not approved <= original.keys():
        return False
    expected = {k: v for k, v in original.items() if k not in approved}
    return expected == observed


class Tests(unittest.TestCase):
    def setUp(self):
        self.approved = frozenset({("A/report", "v1")})

    def test_default(self):
        result = rehearse(ROWS)
        self.assertEqual(len(result), 5)
        self.assertNotIn(("B/report", "v6"), result)
        self.assertEqual(result[("A/other", "v4")], "unknown")

    def test_exact_version(self):
        result = rehearse(ROWS, self.approved)
        self.assertTrue(reconcile(ROWS, result, self.approved))
        self.assertIn(ROWS[1], result)
        self.assertEqual(len(ROWS), 6)

    def test_late_hold(self):
        with self.assertRaisesRegex(ValueError, "stop"):
            rehearse((replace(ROWS[0], hold=True),) + ROWS[1:], self.approved)

    def test_restore_gate(self):
        rows = (replace(ROWS[0], restored=False),) + ROWS[1:]
        self.assertEqual(review(rows)[ROWS[0].identity], "restore pending")

    def test_boundary_and_cap(self):
        self.assertEqual(review(ROWS, 29)[ROWS[0].identity], "retention")
        self.assertEqual(review(ROWS, 30)[ROWS[0].identity], "candidate")
        with self.assertRaisesRegex(ValueError, "stop"):
            rehearse(ROWS, self.approved | {ROWS[4].identity}, 60)

    def test_wrong_scope(self):
        with self.assertRaises(ValueError):
            rehearse(ROWS, frozenset({ROWS[-1].identity}))

    def test_inventory(self):
        for rows in (ROWS[:-1], ROWS + ROWS[:1]):
            with self.assertRaises(ValueError):
                review(rows)

    def test_integrity(self):
        with self.assertRaisesRegex(ValueError, "integrity"):
            review((replace(ROWS[0], body=b"bad"),) + ROWS[1:])

    def test_incomplete_or_excess(self):
        self.assertFalse(reconcile(ROWS, ROWS, self.approved))
        self.assertFalse(reconcile(ROWS, ROWS[1:-1], self.approved))


if __name__ == "__main__":
    for identity, reason in rehearse(ROWS).items():
        print(*identity, reason, flush=True)
    unittest.main(verbosity=2)
