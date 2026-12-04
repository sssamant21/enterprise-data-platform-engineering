"""Read-only lifecycle review for synthetic service tickets."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
import unittest


@dataclass(frozen=True)
class Ticket:
    closed: date | None
    hold: bool | None
    version: int


def review(ticket, today):
    if ticket.hold is True:
        return "held"
    if ticket.hold is None:
        return "hold status unknown"
    if ticket.closed is None:
        return "open"
    if ticket.closed > today:
        return "invalid closure"
    if today < ticket.closed + timedelta(days=90):
        return "retain"
    return "eligible for review"


def reconcile(expected, receipts, version):
    """Expected copy inventory is maintained separately from receipts."""
    if not expected or set(receipts) - expected:
        raise ValueError("check inventory scope")
    return sorted(location for location in expected
                  if receipts.get(location) != (version, "verified absent"))


DAY = date(2026, 12, 4)
TICKET = Ticket(DAY - timedelta(days=90), False, 3)
COPIES = {"primary", "index", "backup"}


class LifecycleTests(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(review(TICKET, DAY - timedelta(days=1)), "retain")
        self.assertEqual(review(TICKET, DAY), "eligible for review")

    def test_hold_arrives_after_plan(self):
        self.assertEqual(review(TICKET, DAY), "eligible for review")
        self.assertEqual(review(replace(TICKET, hold=True), DAY), "held")

    def test_unknown_hold(self):
        self.assertEqual(review(replace(TICKET, hold=None), DAY), "hold status unknown")

    def test_open_and_future(self):
        self.assertEqual(review(replace(TICKET, closed=None), DAY), "open")
        self.assertEqual(review(replace(TICKET, closed=DAY + timedelta(days=1)), DAY),
                         "invalid closure")

    def test_partial_and_stale_evidence(self):
        receipts = {"primary": (3, "verified absent"), "index": (2, "verified absent")}
        self.assertEqual(reconcile(COPIES, receipts, 3), ["backup", "index"])
        for location in COPIES:
            receipts[location] = (3, "verified absent")
        self.assertEqual(reconcile(COPIES, receipts, 3), [])

    def test_unknown_scope(self):
        with self.assertRaises(ValueError):
            reconcile(set(), {}, 3)
        with self.assertRaises(ValueError):
            reconcile(COPIES, {"export": (3, "verified absent")}, 3)


if __name__ == "__main__":
    print("Ticket T17:", review(TICKET, DAY))
    print("After hold:", review(replace(TICKET, hold=True), DAY))
    print("Outstanding:", reconcile(COPIES, {"primary": (3, "verified absent")}, 3))
