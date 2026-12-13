"""Discrete one-second queue model. Rates and outages are synthetic."""
import unittest


def replay(windows):
    backlog = 0
    history = []
    for seconds, arrivals, capacity in windows:
        if any(type(x) is not int or x < 0 for x in (seconds, arrivals, capacity)):
            raise ValueError("expected nonnegative integer counts")
        for _ in range(seconds):
            backlog = max(0, backlog + arrivals - capacity)
            history.append(backlog)
    return history


def burn(good, total, target=0.999):
    if not (0 <= good <= total and 0 < target < 1):
        raise ValueError("invalid counts or target")
    if total == 0:
        return None
    return ((total - good) / total) / (1 - target)


class Capacity(unittest.TestCase):
    def test_recovery(self):
        history = replay([(10, 80, 0), (20, 80, 120)])
        self.assertEqual(history[9], 800)
        self.assertEqual(history[-2:], [40, 0])

    def test_no_spare_capacity(self):
        self.assertEqual(replay([(10, 80, 0), (20, 80, 80)])[-1], 800)

    def test_retry_load(self):
        self.assertEqual(replay([(10, 80, 0), (20, 100, 120)])[-1], 400)

    def test_error_budget(self):
        self.assertAlmostEqual(burn(9980, 10000), 2)
        self.assertEqual(burn(0, 0), None)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            replay([(5, 80, -1)])
        with self.assertRaises(ValueError):
            burn(11, 10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
