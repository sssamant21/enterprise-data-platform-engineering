"""Screen synthetic search layouts using integer MiB and seconds."""
from dataclasses import dataclass, replace
import unittest

GIB = 1024


@dataclass(frozen=True)
class Layout:
    primary_mib: tuple[int, ...] = (30 * GIB,) * 4
    generations: int = 7
    replicas: int = 1
    nodes: int = 4
    node_budget_mib: int = 525 * GIB
    copy_mib_s: int = 80
    copy_deadline_s: int = 480


def screen(layout, lost_nodes=0):
    positive = (*layout.primary_mib, layout.generations, layout.nodes,
                layout.node_budget_mib, layout.copy_mib_s, layout.copy_deadline_s)
    if not layout.primary_mib or any(type(n) is not int or n <= 0 for n in positive):
        raise ValueError("sizes, counts, rate and deadline must be positive integers")
    if type(layout.replicas) is not int or layout.replicas < 0:
        raise ValueError("invalid replica count")
    if type(lost_nodes) is not int or not 0 <= lost_nodes < layout.nodes:
        raise ValueError("invalid loss scenario")

    copies = layout.replicas + 1
    remaining = layout.nodes - lost_nodes
    total = sum(layout.primary_mib) * copies * layout.generations
    largest = max(layout.primary_mib)
    seconds = (largest + layout.copy_mib_s - 1) // layout.copy_mib_s
    return {
        "shard_copies": len(layout.primary_mib) * copies * layout.generations,
        "full_window_groups": len(layout.primary_mib) * layout.generations,
        "required_mib": total,
        "margin_mib": remaining * layout.node_budget_mib - total,
        "distinct_nodes_possible": remaining >= copies,
        "largest_fits_node": largest <= layout.node_budget_mib,
        "copy_seconds": seconds,
        "within_deadline": seconds <= layout.copy_deadline_s,
    }


class LayoutTests(unittest.TestCase):
    def test_baseline(self):
        result = screen(Layout())
        self.assertEqual(result["shard_copies"], 56)
        self.assertEqual(result["full_window_groups"], 28)
        self.assertEqual(result["required_mib"], 1680 * GIB)
        self.assertEqual(result["margin_mib"], 420 * GIB)

    def test_loss_and_extra_node(self):
        self.assertEqual(screen(Layout(), 1)["margin_mib"], -105 * GIB)
        self.assertEqual(screen(Layout(nodes=5), 1)["margin_mib"], 420 * GIB)

    def test_skew(self):
        skew = Layout(primary_mib=(40 * GIB, 30 * GIB, 30 * GIB, 20 * GIB))
        self.assertEqual(screen(skew)["required_mib"], screen(Layout())["required_mib"])
        self.assertEqual(screen(skew)["copy_seconds"], 512)
        self.assertFalse(screen(skew)["within_deadline"])

    def test_boundary(self):
        self.assertTrue(screen(Layout(copy_deadline_s=384))["within_deadline"])
        larger = replace(Layout(), primary_mib=(30 * GIB + 1,), copy_deadline_s=384)
        self.assertEqual(screen(larger)["copy_seconds"], 385)
        self.assertFalse(screen(larger)["within_deadline"])

    def test_placement(self):
        result = screen(Layout(nodes=2, node_budget_mib=2000 * GIB), 1)
        self.assertGreater(result["margin_mib"], 0)
        self.assertFalse(result["distinct_nodes_possible"])

    def test_invalid_inputs(self):
        for layout in (Layout(primary_mib=()), Layout(copy_mib_s=0), Layout(replicas=-1)):
            with self.assertRaises(ValueError):
                screen(layout)


if __name__ == "__main__":
    print("Baseline:", screen(Layout()), flush=True)
    print("One node lost:", screen(Layout(), 1), flush=True)
    unittest.main(verbosity=2)
