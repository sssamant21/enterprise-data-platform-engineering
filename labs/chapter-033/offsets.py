"""One poll per partition. Local model, no Kafka connection."""
import unittest


class Batch:
    def __init__(self, offsets, next_position):
        self.offsets = tuple(offsets)
        if not self.offsets or sorted(set(self.offsets)) != list(self.offsets):
            raise ValueError("expected a nonempty ordered batch")
        if next_position <= self.offsets[-1]:
            raise ValueError("invalid next position")
        self.next_position = next_position
        self.done = set()
        self.active = True

    def finish(self, offset):
        if not self.active or offset not in self.offsets:
            raise ValueError("stale or unknown completion")
        self.done.add(offset)

    def checkpoint(self):
        if not self.active:
            raise ValueError("ownership lost")
        return next((n for n in self.offsets if n not in self.done), self.next_position)


class Checks(unittest.TestCase):
    def test_gap_in_work(self):
        b = Batch([10, 11, 12], 13)
        b.finish(12)
        self.assertEqual(b.checkpoint(), 10)
        b.finish(10)
        self.assertEqual(b.checkpoint(), 11)
        b.finish(11)
        self.assertEqual(b.checkpoint(), 13)

    def test_sparse_offsets(self):
        b = Batch([20, 24], 27)
        b.finish(20)
        self.assertEqual(b.checkpoint(), 24)
        b.finish(24)
        self.assertEqual(b.checkpoint(), 27)

    def test_independent_partitions(self):
        a, b = Batch([0], 1), Batch([0], 1)
        a.finish(0)
        self.assertEqual((a.checkpoint(), b.checkpoint()), (1, 0))

    def test_independent_groups(self):
        commits = {("audit", 0): 10, ("dispatch", 0): 10}
        b = Batch([10], 11)
        b.finish(10)
        commits["dispatch", 0] = b.checkpoint()
        self.assertEqual(commits["audit", 0], 10)

    def test_replay(self):
        b = Batch([10, 11, 12], 13)
        b.finish(10)
        b.finish(12)
        replay = [n for n in b.offsets if n >= b.checkpoint()]
        self.assertEqual(replay, [11, 12])
        self.assertEqual(b.done.intersection(replay), {12})

    def test_lost_ownership(self):
        b = Batch([10], 11)
        b.active = False
        with self.assertRaises(ValueError):
            b.finish(10)
        with self.assertRaises(ValueError):
            b.checkpoint()

    def test_invalid_batch(self):
        for offsets, position in (([], 1), ([2, 1], 3), ([1, 1], 2), ([5], 5)):
            with self.assertRaises(ValueError):
                Batch(offsets, position)


if __name__ == "__main__":
    unittest.main(verbosity=2)
