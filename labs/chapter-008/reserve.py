"""Deterministic trace of a reservation under partial failure.

The authority is a single serialized state machine. Replication, persistence
and elections are outside this model. A follower sees only copied snapshots.
"""
import unittest


class Authority:
    def __init__(self, units):
        self.units = units
        self.revision = 0
        self.receipts = {}

    def reserve(self, request_id, quantity):
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("positive whole units required")
        if request_id in self.receipts:
            original, result = self.receipts[request_id]
            if original != quantity:
                raise ValueError("request identity reused with changed intent")
            return result
        granted = quantity <= self.units
        if granted:
            self.units -= quantity
        self.revision += 1
        result = ("granted" if granted else "declined", self.revision)
        self.receipts[request_id] = (quantity, result)
        return result

    def snapshot(self):
        return self.revision, self.units


def send(authority, request_id, quantity, fault=None):
    if fault == "request lost":
        raise TimeoutError("outcome unknown")
    result = authority.reserve(request_id, quantity)
    if fault == "reply lost":
        raise TimeoutError("outcome unknown")
    return result


class FailureTests(unittest.TestCase):
    def test_lost_request_can_be_retried(self):
        service = Authority(5)
        with self.assertRaises(TimeoutError):
            send(service, "R1", 2, "request lost")
        self.assertEqual(service.snapshot(), (0, 5))
        self.assertEqual(send(service, "R1", 2), ("granted", 1))

    def test_lost_reply_returns_original_receipt(self):
        service = Authority(5)
        with self.assertRaises(TimeoutError):
            send(service, "R1", 2, "reply lost")
        self.assertEqual(service.snapshot(), (1, 3))
        self.assertEqual(send(service, "R1", 2), ("granted", 1))
        self.assertEqual(service.snapshot(), (1, 3))

    def test_changed_intent(self):
        service = Authority(5)
        send(service, "R1", 2)
        with self.assertRaises(ValueError):
            send(service, "R1", 3)
        self.assertEqual(service.snapshot(), (1, 3))

    def test_stale_reader_and_declined_retry(self):
        service = Authority(5)
        follower = service.snapshot()
        send(service, "R1", 4)
        self.assertEqual(follower, (0, 5))
        self.assertEqual(send(service, "R2", 3), ("declined", 2))
        self.assertEqual(send(service, "R2", 3), ("declined", 2))
        self.assertEqual(service.snapshot(), (2, 1))


if __name__ == "__main__":
    authority = Authority(5)
    follower = authority.snapshot()
    try:
        send(authority, "R1", 2, "reply lost")
    except TimeoutError as error:
        print(error)
    print("retry:", send(authority, "R1", 2))
    print("follower before catch-up:", follower)
    follower = authority.snapshot()
    print("follower after catch-up:", follower)
