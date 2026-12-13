"""Fixed, single-history timeline in synthetic milliseconds; three data-bearing voters."""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Replica:
    durable: int
    applied: int


NODES = {"A": Replica(4, 5), "B": Replica(18, 32), "C": Replica(70, 85)}


def acknowledge(copies, deadline):
    reached = sorted(node.durable for node in NODES.values())
    if copies not in (1, 2, 3):
        raise ValueError("invalid copy count")
    return reached[copies - 1] <= deadline


def read(node, at, minimum_revision=0):
    visible = int(at >= NODES[node].applied)
    if visible < minimum_revision:
        raise TimeoutError("required revision unavailable at observation time")
    return visible


class Timeline(unittest.TestCase):
    def test_majority_boundary(self):
        self.assertFalse(acknowledge(2, 17))
        self.assertTrue(acknowledge(2, 18))

    def test_secondary_after_ack(self):
        self.assertTrue(acknowledge(2, 20))
        self.assertEqual(read("B", 20), 0)
        self.assertEqual(read("B", 32), 1)

    def test_minimum_revision(self):
        with self.assertRaises(TimeoutError):
            read("C", 84, 1)
        self.assertEqual(read("C", 85, 1), 1)

    def test_uncertain_outcome(self):
        self.assertFalse(acknowledge(2, 10))
        self.assertTrue(acknowledge(2, 25))
        self.assertEqual(read("A", 25, 1), 1)

    def test_copy_latency(self):
        self.assertTrue(acknowledge(1, 10))
        self.assertFalse(acknowledge(3, 69))
        self.assertTrue(acknowledge(3, 70))


if __name__ == "__main__":
    unittest.main(verbosity=2)
