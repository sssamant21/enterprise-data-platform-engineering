"""Reconcile one synthetic SKU at one agreed snapshot instant."""
import unittest

# Each key selects an immutable packaging definition for this SKU.
EACH_PER_UNIT = {"each-v1": 1, "case-v1": 12, "case-v2": 10}


def total_each(expected_sites, observations):
    """Rows contain site, nonnegative whole-unit count, packaging definition."""
    counts = {}
    for site, quantity, definition in observations:
        if site not in expected_sites:
            raise ValueError("unexpected site")
        if type(quantity) is not int or quantity < 0:
            raise ValueError("invalid count")
        if definition not in EACH_PER_UNIT:
            raise ValueError("unknown packaging definition")
        observation = (quantity, definition)
        if site in counts and counts[site] != observation:
            raise ValueError("conflicting observation")
        counts[site] = observation
    if not expected_sites or counts.keys() != expected_sites:
        raise ValueError("incomplete scope")
    return sum(q * EACH_PER_UNIT[d] for q, d in counts.values())


SITES = {"north", "south"}
ROWS = [("north", 4, "case-v1"), ("south", 25, "each-v1")]


class SnapshotTests(unittest.TestCase):
    def test_mixed_units(self):
        self.assertEqual(total_each(SITES, ROWS), 73)

    def test_version_change(self):
        self.assertEqual(total_each(SITES, [("north", 4, "case-v2"), ROWS[1]]), 65)

    def test_redelivery(self):
        self.assertEqual(total_each(SITES, ROWS + [ROWS[0]]), 73)

    def test_missing_vs_zero(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            total_each(SITES, ROWS[:1])
        self.assertEqual(total_each(SITES, [ROWS[0], ("south", 0, "each-v1")]), 48)

    def test_invalid_inputs(self):
        for row in [("west", 2, "each-v1"), ("south", None, "each-v1"),
                    ("south", 2, "box"), ("south", -1, "each-v1")]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                total_each(SITES, [ROWS[0], row])

    def test_conflict_and_replay(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            total_each(SITES, ROWS + [("north", 5, "case-v1")])
        self.assertEqual(total_each(SITES, ROWS), 73)


if __name__ == "__main__":
    print(f"On hand: {total_each(SITES, ROWS)} each")
