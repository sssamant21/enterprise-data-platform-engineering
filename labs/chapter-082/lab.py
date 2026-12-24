"""Deterministic single-lane scheduling exercise, not a Snowflake simulator."""
import unittest

TRACE = [(0, "load", 120), (5, "bi", 5), (15, "bi", 5), (25, "bi", 5)]


def replay(trace, split=False, idle=30, boot=5):
    """Seconds from trace start. Equal arrival times retain input order."""
    if any(type(n) is not int or n < 0 for n in (idle, boot)):
        raise ValueError("invalid timing policy")
    lanes = {}
    responses = []
    previous = -1
    for arrival, kind, duration in trace:
        if (type(arrival) is not int or arrival < 0 or arrival < previous
                or kind not in ("load", "bi") or type(duration) is not int
                or duration <= 0):
            raise ValueError("invalid or unordered job")
        previous = arrival
        runs = lanes.setdefault(kind if split else "shared", [])
        # Each run holds its resume request time and last job finish time.
        if not runs or arrival >= runs[-1][1] + idle:
            runs.append([arrival, arrival + boot])
        start = max(arrival, runs[-1][1])
        runs[-1][1] = start + duration
        if kind == "bi":
            responses.append(start + duration - arrival)
    seconds = {name: sum(max(60, end + idle - begin) for begin, end in runs)
               for name, runs in lanes.items()}
    return responses, seconds


class TestReplay(unittest.TestCase):
    def test_shared(self):
        self.assertEqual(replay(TRACE), ([125, 120, 115], {"shared": 170}))

    def test_split(self):
        self.assertEqual(replay(TRACE, True), ([10, 5, 5], {"load": 155, "bi": 60}))

    def test_restart_floor(self):
        self.assertEqual(replay([(0, "bi", 1), (90, "bi", 1)]),
                         ([6, 6], {"shared": 120}))

    def test_exact_suspend_boundary(self):
        self.assertEqual(replay([(0, "bi", 5), (40, "bi", 5)]),
                         ([10, 10], {"shared": 120}))

    def test_warm(self):
        self.assertEqual(replay([(0, "bi", 5), (39, "bi", 5)]),
                         ([10, 5], {"shared": 74}))

    def test_empty(self):
        self.assertEqual(replay([]), ([], {}))

    def test_bad_input(self):
        for jobs in [TRACE[::-1], [(0, "load", 0)], [(1, "unknown", 3)]]:
            with self.assertRaises(ValueError):
                replay(jobs)


if __name__ == "__main__":
    for name, split, idle in [("shared", False, 30), ("split", True, 30),
                              ("split-long", True, 120)]:
        times, seconds = replay(TRACE, split, idle)
        print(name, times, seconds, "total", sum(seconds.values()), flush=True)
    unittest.main(verbosity=2)
