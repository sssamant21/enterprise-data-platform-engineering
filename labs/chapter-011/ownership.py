"""Route a synthetic shortage discrepancy using pinned source revisions."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Fact:
    line: str
    revision: int
    units: int

    def __post_init__(self):
        if (not self.line or type(self.revision) is not int or self.revision < 1
                or type(self.units) is not int or self.units < 0):
            raise ValueError("invalid source fact")


@dataclass(frozen=True)
class Shortage:
    line: str
    used: tuple
    units: int


def build(order, shipment):
    if order.line != shipment.line:
        raise ValueError("line identity mismatch")
    return Shortage(order.line, (order.revision, shipment.revision),
                    max(order.units - shipment.units, 0))


def diagnose(order, shipment, published):
    expected = build(order, shipment)
    if published.line != expected.line:
        raise ValueError("published line identity mismatch")
    if any(used > current for used, current in zip(published.used, expected.used, strict=True)):
        return "obtain source history"
    if published.used != expected.used:
        return "analytics: refresh and reconcile"
    if published.units != expected.units:
        return "analytics: inspect transformation"
    return "reconciled at these revisions"


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.order = Fact("L7", 1, 10)
        self.shipment = Fact("L7", 1, 6)
        self.report = build(self.order, self.shipment)

    def test_initial_balance(self):
        self.assertEqual(self.report.units, 4)
        self.assertEqual(diagnose(self.order, self.shipment, self.report),
                         "reconciled at these revisions")

    def test_upstream_correction(self):
        corrected = Fact("L7", 2, 8)
        self.assertEqual(diagnose(self.order, corrected, self.report),
                         "analytics: refresh and reconcile")
        self.assertEqual(build(self.order, corrected).units, 2)

    def test_transformation_error(self):
        self.assertEqual(diagnose(self.order, self.shipment, replace(self.report, units=0)),
                         "analytics: inspect transformation")

    def test_missing_history(self):
        self.assertEqual(diagnose(self.order, self.shipment, replace(self.report, used=(1, 2))),
                         "obtain source history")

    def test_identity_and_units(self):
        with self.assertRaises(ValueError):
            build(self.order, Fact("L8", 1, 6))
        with self.assertRaises(ValueError):
            Fact("L7", 1, -1)

    def test_overshipment_is_zero_shortage(self):
        self.assertEqual(build(self.order, Fact("L7", 2, 12)).units, 0)


if __name__ == "__main__":
    order = Fact("L7", 1, 10)
    report = build(order, Fact("L7", 1, 6))
    corrected = Fact("L7", 2, 8)
    print("Published shortage:", report.units)
    print(diagnose(order, corrected, report))
    print("Rebuilt shortage:", build(order, corrected).units)
