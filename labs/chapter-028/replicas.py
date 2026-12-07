"""One synthetic stock record. All times are simulated milliseconds."""
import unittest


class Stock:
    def __init__(self):
        self.primary = self.local = (0, 1)
        self.receipts = {}

    def reserve(self, request, lose_reply=False):
        if request not in self.receipts:
            version, units = self.primary
            if not units:
                raise ValueError("sold out")
            self.primary = (version + 1, units - 1)
            self.receipts[request] = self.primary
        if lose_reply:
            raise TimeoutError("reply lost")
        return self.receipts[request]

    def apply(self, snapshot):
        if snapshot[0] > self.local[0]:
            self.local = snapshot

    def read(self, minimum=0, budget=100, remote_ms=70):
        if budget < 5:
            raise TimeoutError("local deadline")
        if self.local[0] >= minimum:
            return self.local, 5
        if remote_ms is None or 5 + remote_ms > budget:
            raise TimeoutError("no eligible route")
        if self.primary[0] < minimum:
            raise TimeoutError("revision unavailable")
        return self.primary, 5 + remote_ms


class Policy(unittest.TestCase):
    def setUp(self):
        self.s = Stock()
        self.token, _ = self.s.reserve("A")

    def test_stale_browse(self):
        self.assertEqual(self.s.read(), ((0, 1), 5))

    def test_exact_deadline(self):
        self.assertEqual(self.s.read(self.token, 75), ((1, 0), 75))
        with self.assertRaises(TimeoutError):
            self.s.read(self.token, 74)

    def test_partition(self):
        with self.assertRaises(TimeoutError):
            self.s.read(self.token, remote_ms=None)
        self.assertEqual(self.s.read(remote_ms=None), ((0, 1), 5))

    def test_catch_up_and_reordering(self):
        self.s.apply(self.s.primary)
        self.s.apply((0, 1))
        self.assertEqual(self.s.read(self.token, remote_ms=None), ((1, 0), 5))

    def test_lost_reply(self):
        stock = Stock()
        with self.assertRaises(TimeoutError):
            stock.reserve("B", lose_reply=True)
        self.assertEqual(stock.reserve("B"), (1, 0))
        self.assertEqual(stock.primary, (1, 0))

    def test_second_buyer(self):
        with self.assertRaisesRegex(ValueError, "sold out"):
            self.s.reserve("B")

    def test_future_revision(self):
        with self.assertRaises(TimeoutError):
            self.s.read(2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
