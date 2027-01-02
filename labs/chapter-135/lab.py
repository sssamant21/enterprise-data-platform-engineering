"""Offline regional capacity model. Times in seconds, rates in jobs/second."""
import sys
import unittest


def plan(capacity=350, arrivals=200, gap=45, *, fenced=True, keys=True,
         scale=150, backlog=0):
    if fenced is not True or keys is not True:
        return "HOLD", None, None
    if any(type(v) is not int or v < 0
           for v in (capacity, arrivals, gap, scale, backlog)):
        return "UNKNOWN", None, None
    if gap > 60:
        return "RPO", None, None
    # Detection, parallel recovery paths, then routing and application checks.
    ready = 60 + max(90 + 120, scale, 75) + 30
    queued = backlog + arrivals * ready
    spare = capacity - arrivals
    if spare < 0 or (spare == 0 and queued):
        return "SATURATED", ready, None
    drain = (queued + spare - 1) // spare if queued else 0
    current = ready + drain
    if ready > 360:
        return "RTO", ready, current
    return ("LATE" if current > 900 else "REVIEW"), ready, current


class Recovery(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(plan(), ("REVIEW", 300, 700))

    def test_dependencies(self):
        for kw in (dict(keys=False), dict(fenced=None)):
            self.assertEqual(plan(**kw), ("HOLD", None, None))

    def test_unknown(self):
        for value in (None, -1, False, 3.5):
            self.assertEqual(plan(gap=value)[0], "UNKNOWN")

    def test_loss_budget(self):
        self.assertEqual(plan(gap=60)[0], "REVIEW")
        self.assertEqual(plan(gap=61)[0], "RPO")

    def test_capacity(self):
        for rate in (199, 200):
            self.assertEqual(plan(rate), ("SATURATED", 300, None))

    def test_deadline(self):
        self.assertEqual(plan(300), ("REVIEW", 300, 900))
        self.assertEqual(plan(300, backlog=1), ("LATE", 300, 901))

    def test_slow_scale(self):
        self.assertEqual(plan(500, scale=270)[0], "REVIEW")
        self.assertEqual(plan(500, scale=271)[0], "RTO")

    def test_discrete_simulation(self):
        for arrivals in range(1, 21):
            for spare in range(1, 21):
                waiting = 300 * arrivals + 7
                elapsed = 300
                while waiting > 0:
                    waiting -= spare
                    elapsed += 1
                self.assertEqual(plan(arrivals + spare, arrivals, backlog=7)[2],
                                 elapsed)


if __name__ == "__main__":
    print("Python", sys.version.split()[0])
    for rate in (350, 280, 200):
        print(rate, plan(rate))
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
