"""Read-only disposition planning with synthetic metadata. No storage adapter."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Copy:
    tenant: str
    version: str
    due: int
    holds: tuple[str, ...] = ()
    approved_early: bool = False
    locked: bool = False


ROWS = (
    Copy("A", "report@1", 90),
    Copy("A", "report@2", 100, ("case1", "case2")),
    Copy("A", "report@3", 130),
    Copy("A", "index@1", 130, approved_early=True),
    Copy("A", "backup@1", 80, locked=True),
    Copy("B", "report@1", 80),
)


def preview(rows, tenant, day, snapshot, current, *, authorized=False, limit=10):
    # Trusted caller supplies approved decisions and a combined inventory,
    # policy and hold generation. None indicates unavailable metadata.
    if authorized is not True or not tenant:
        raise PermissionError("review access required")
    if type(snapshot) is not int or type(current) is not int or snapshot != current or current < 0:
        raise ValueError("refresh inventory")
    if type(day) is not int or day < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("invalid bounds")
    plan = {}
    for item in rows:
        if item.tenant != tenant:
            continue
        if (not item.version or item.version in plan or type(item.due) is not int
                or item.due < 0 or type(item.holds) is not tuple
                or type(item.approved_early) is not bool or type(item.locked) is not bool):
            raise ValueError("review inventory")
        if len(plan) >= limit:
            raise ValueError("scope too large")
        if item.holds:
            state = "preserve"
        elif item.locked:
            state = "restricted"
        elif item.approved_early or day >= item.due:
            state = "candidate"
        else:
            state = "retain"
        plan[item.version] = state
    return dict(sorted(plan.items()))


def demo(rows=ROWS, **options):
    return preview(rows, "A", 100, 7, 7, authorized=True, **options)


class Planning(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(demo(), {"report@1": "candidate", "report@2": "preserve",
                                  "report@3": "retain", "index@1": "candidate",
                                  "backup@1": "restricted"})

    def test_overlap(self):
        row = replace(ROWS[1], holds=("case2",))
        self.assertEqual(demo([row])[row.version], "preserve")
        self.assertEqual(demo([replace(row, holds=())])[row.version], "candidate")

    def test_review_only(self):
        with self.assertRaises(PermissionError):
            preview(ROWS, "A", 100, 7, 7)

    def test_refresh(self):
        for generation in (None, 8):
            with self.assertRaisesRegex(ValueError, "refresh"):
                preview(ROWS, "A", 100, 7, generation, authorized=True)
        updated = [replace(ROWS[0], holds=("case3",))]
        self.assertEqual(preview(updated, "A", 100, 8, 8, authorized=True),
                         {"report@1": "preserve"})

    def test_limit(self):
        with self.assertRaisesRegex(ValueError, "scope"):
            demo(limit=4)
        self.assertEqual(len(demo(limit=5)), 5)

    def test_inventory(self):
        for rows in (ROWS + ROWS, [replace(ROWS[0], holds=None)],
                     [replace(ROWS[0], locked=None)]):
            with self.assertRaises(ValueError):
                demo(rows)

    def test_repeat(self):
        self.assertEqual(demo(), demo(reversed(ROWS)))

    def test_matrix(self):
        for due, holds, locked, approval in product(
                (99, 100, 101), ((), ("a",), ("a", "b")), (False, True), (False, True)):
            row = Copy("A", "v", due, holds, approval, locked)
            result = demo([row])["v"]
            self.assertEqual(result == "candidate",
                             not holds and not locked and (approval or due <= 100))
            self.assertEqual(result == "preserve", bool(holds))


if __name__ == "__main__":
    print(sys.version.split()[0])
    print("preview only", demo(), flush=True)
    unittest.main(verbosity=2)
