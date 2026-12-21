"""Read-only historical routing model. Times are integer UTC hours from an epoch."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Generation:
    name: str
    rolled_at: int | None
    bounds: tuple[int, int] | None
    events: tuple[tuple[str, int, str], ...]
    available: bool = True


CATALOG = (
    Generation("g1", 24, (20, 24), (("A", 20, "a"), ("A", 23, "b"))),
    Generation("g2", 48, (22, 31), (("A", 22, "late"), ("B", 22, "private"),
                                    ("A", 30, "c"))),
    Generation("g3", None, None, (("A", 55, "d"),)),
)


def eligible_phase(generation, now):
    if generation.rolled_at is None:
        return "hot"
    age = now - generation.rolled_at
    if age < 0:
        raise ValueError("future rollover")
    if age >= 72:
        return "cold"
    return "warm" if age >= 24 else "hot"


def search(catalog, tenant, start, end):
    if start >= end:
        raise ValueError("invalid interval")
    hits = []
    visited = []
    for generation in catalog:
        if generation.rolled_at is not None and generation.bounds is not None:
            low, high = generation.bounds
            if high <= low:
                raise ValueError("invalid bounds")
            if high <= start or low >= end:
                continue
        if not generation.available:
            raise RuntimeError("incomplete history: " + generation.name)
        visited.append(generation.name)
        for owner, hour, key in generation.events:
            if owner == tenant and start <= hour < end:
                hits.append((hour, key))
    return visited, sorted(hits)


class HistoryTests(unittest.TestCase):
    def test_rollover_clock(self):
        self.assertEqual([eligible_phase(g, 96) for g in CATALOG], ["cold", "warm", "hot"])
        self.assertEqual(eligible_phase(CATALOG[0], 95), "warm")
        self.assertEqual(eligible_phase(CATALOG[1], 72), "warm")

    def test_late_event_and_scope(self):
        visited, hits = search(CATALOG, "A", 22, 24)
        self.assertEqual(visited, ["g1", "g2", "g3"])
        self.assertEqual(hits, [(22, "late"), (23, "b")])

    def test_half_open_edges(self):
        self.assertEqual(search(CATALOG, "A", 24, 30), (["g2", "g3"], []))
        self.assertEqual(search(CATALOG, "A", 30, 31)[1], [(30, "c")])

    def test_unknown_bounds(self):
        unknown = replace(CATALOG[0], bounds=None)
        self.assertEqual(search((unknown,), "A", 50, 60), (["g1"], []))

    def test_outage_and_recovery(self):
        offline = replace(CATALOG[0], available=False)
        with self.assertRaisesRegex(RuntimeError, "g1"):
            search((offline, *CATALOG[1:]), "A", 22, 24)
        self.assertEqual(search((offline, *CATALOG[1:]), "A", 54, 56)[1], [(55, "d")])
        self.assertEqual(len(search(CATALOG, "A", 22, 24)[1]), 2)

    def test_invalid_intervals(self):
        with self.assertRaises(ValueError):
            search(CATALOG, "A", 24, 24)
        with self.assertRaises(ValueError):
            search((replace(CATALOG[0], bounds=(24, 20)),), "A", 22, 24)


if __name__ == "__main__":
    unittest.main(verbosity=2)
