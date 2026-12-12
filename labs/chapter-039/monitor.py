"""Synthetic five-minute batches. Time is measured in UTC epoch seconds."""
import unittest


def audit(outcome):
    if outcome not in ("committed", "denied", "invalid"):
        raise ValueError("unknown outcome")
    return {"pipeline": "dispatch", "stage": "publish", "outcome": outcome}


def accept(identity, batch, receipts):
    if identity != "dispatch-publisher":
        return audit("denied")
    end = batch.get("window_end")
    if type(end) is not int or end < 0 or end % 300:
        return audit("invalid")
    receipts.add(end)
    return audit("committed")


def status(expected_end, now, observed_at, receipts):
    if observed_at is None or not 0 <= now - observed_at <= 60:
        return "unknown"
    if expected_end in receipts:
        return "complete"
    return "overdue" if now >= expected_end + 120 else "waiting"


class Monitoring(unittest.TestCase):
    def setUp(self):
        self.receipts = set()
        self.batch = {"window_end": 300, "note": "synthetic dock label"}

    def test_allowed_fields(self):
        event = accept("dispatch-publisher", self.batch, self.receipts)
        self.assertEqual(event, {"pipeline": "dispatch", "stage": "publish",
                                 "outcome": "committed"})
        self.assertEqual(status(300, 420, 420, self.receipts), "complete")

    def test_deny(self):
        self.assertEqual(accept("observer", self.batch, self.receipts)["outcome"], "denied")
        self.assertEqual(self.receipts, set())

    def test_invalid_window(self):
        self.batch["window_end"] = 301
        self.assertEqual(accept("dispatch-publisher", self.batch, self.receipts)["outcome"], "invalid")
        self.assertFalse(self.receipts)

    def test_later_window(self):
        self.receipts.add(600)
        self.assertEqual(status(300, 650, 650, self.receipts), "overdue")

    def test_deadline(self):
        self.assertEqual(status(300, 419, 419, set()), "waiting")
        self.assertEqual(status(300, 420, 420, set()), "overdue")

    def test_monitor_silence(self):
        for observed in (None, 359, 421):
            self.assertEqual(status(300, 420, observed, {300}), "unknown")

    def test_retry(self):
        for _ in range(2):
            accept("dispatch-publisher", self.batch, self.receipts)
        self.assertEqual(self.receipts, {300})


if __name__ == "__main__":
    unittest.main(verbosity=2)
