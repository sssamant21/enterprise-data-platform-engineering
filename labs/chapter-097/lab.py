"""Offline historical search coverage model. Integer UTC days, exclusive ends."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Generation:
    name: str
    rollover: int | None
    low: int
    high: int
    # (tenant, event_id, event_day)
    rows: tuple
    ready: bool = True
    failed_shards: int = 0
    timed_out: bool = False


OLD = Generation("g1", 10, 1, 10, (("A", "e1", 4), ("B", "e2", 5)))
MID = Generation("g2", 35, 10, 35, (("A", "e3", 15),))
WRITE = Generation("g3", None, 4, 43, (("A", "e4", 4), ("A", "e5", 42)))
CATALOG = (OLD, MID, WRITE)
# Independent inventory and completeness claim for a fixed source snapshot.
EXPECTED = {"g1", "g2", "g3"}
COMPLETE_BEFORE = 40


def target(g, now=43):
    if g.rollover is None:
        return "hot"
    age = now - g.rollover
    if age < 0:
        raise ValueError("future rollover")
    return "cold" if age >= 30 else "warm" if age >= 7 else "hot"


def search(catalog, tenant, start, stop):
    if not tenant or start >= stop:
        raise ValueError("invalid scope")
    if stop > COMPLETE_BEFORE:
        raise RuntimeError("source incomplete")
    if len(catalog) != len(EXPECTED) or {g.name for g in catalog} != EXPECTED:
        raise RuntimeError("inventory mismatch")
    selected, hits = [], []
    for g in catalog:
        # Full validation belongs at publication time in a real system.
        if g.low >= g.high or any(not g.low <= day < g.high for _, _, day in g.rows):
            raise RuntimeError("invalid bounds")
        if g.high <= start or g.low >= stop:
            continue
        if not g.ready or g.failed_shards or g.timed_out:
            raise RuntimeError("partial search")
        selected.append(g.name)
        hits.extend(key for owner, key, day in g.rows if owner == tenant and start <= day < stop)
    if len(hits) != len(set(hits)):
        raise RuntimeError("duplicate event")
    return selected, sorted(hits)


class Lifecycle(unittest.TestCase):
    def test_late_arrival(self):
        self.assertEqual(search(CATALOG, "A", 4, 6), (["g1", "g3"], ["e1", "e4"]))

    def test_boundary(self):
        self.assertEqual(search(CATALOG, "A", 5, 15)[1], [])
        self.assertEqual(search(CATALOG, "A", 15, 16)[1], ["e3"])

    def test_ages(self):
        self.assertEqual([target(OLD, d) for d in (16, 17, 39, 40)],
                         ["hot", "warm", "warm", "cold"])
        self.assertEqual(target(WRITE), "hot")

    def test_missing(self):
        with self.assertRaisesRegex(RuntimeError, "inventory"):
            search((OLD, MID), "A", 4, 6)

    def test_partial_and_retry(self):
        for bad in (replace(OLD, ready=False), replace(OLD, failed_shards=1),
                    replace(OLD, timed_out=True)):
            with self.assertRaisesRegex(RuntimeError, "partial"):
                search((bad, MID, WRITE), "A", 4, 6)
        self.assertEqual(len(search(CATALOG, "A", 4, 6)[1]), 2)

    def test_duplicate(self):
        bad = replace(WRITE, rows=WRITE.rows + (OLD.rows[0],))
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            search((OLD, MID, bad), "A", 4, 6)

    def test_bounds(self):
        with self.assertRaisesRegex(RuntimeError, "bounds"):
            search((OLD, MID, replace(WRITE, low=35)), "A", 4, 6)

    def test_watermark(self):
        self.assertEqual(search(CATALOG, "A", 39, 40)[1], [])
        with self.assertRaisesRegex(RuntimeError, "source"):
            search(CATALOG, "A", 39, 41)


if __name__ == "__main__":
    print([(g.name, target(g)) for g in CATALOG], flush=True)
    print(search(CATALOG, "A", 4, 6), flush=True)
    unittest.main(verbosity=2)
