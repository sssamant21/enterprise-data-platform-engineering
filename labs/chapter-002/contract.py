"""Measure demand for a booking board using synthetic observations."""
import unittest


def good_read(latency_ms, watermark_age_s, succeeded=True):
    """A missing measurement or impossible duration fails the contract."""
    return (succeeded and latency_ms is not None and watermark_age_s is not None
            and 0 <= latency_ms <= 400 and 0 <= watermark_age_s <= 30)


def report(reads):
    total = len(reads)
    good = sum(good_read(*read) for read in reads)
    if not total:
        return "NO DATA"
    verdict = "PASS" if 100 * good >= 99 * total else "FAIL"
    return f"{good}/{total} good reads: {verdict}"


class ContractTests(unittest.TestCase):
    def test_inclusive_limits(self):
        self.assertTrue(good_read(400, 30))

    def test_hidden_failures(self):
        for read in [(401, 30), (400, 31), (None, 0), (0, None),
                     (-1, 2), (20, -1), (10, 2, False)]:
            with self.subTest(read=read):
                self.assertFalse(good_read(*read))

    def test_budget_boundary(self):
        self.assertEqual(report([(400, 30)] * 99 + [(401, 30)]), "99/100 good reads: PASS")

    def test_empty_window(self):
        self.assertEqual(report([]), "NO DATA")


if __name__ == "__main__":
    print(report([(180, 8)] * 990 + [(450, 9)] * 6 + [(120, 45)] * 4))
    print(report([(180, 8)] * 989 + [(450, 9)] * 6 + [(120, 45)] * 5))
