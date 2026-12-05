"""Evaluate a synthetic recovery drill against its owner's contract."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Contract:
    audience: str
    max_outage_min: int
    max_loss_min: int
    permitted_routes: frozenset


@dataclass(frozen=True)
class Drill:
    route: str
    outage_min: int | None
    loss_min: int | None
    reconciled: bool | None


def findings(contract, drill):
    issues = []
    if drill.route not in contract.permitted_routes:
        issues.append("restore destination outside approved scope")
    for name, observed, limit in (
        ("outage", drill.outage_min, contract.max_outage_min),
        ("loss", drill.loss_min, contract.max_loss_min),
    ):
        if type(limit) is not int or limit < 0:
            raise ValueError("invalid contract duration")
        if observed is None:
            issues.append(f"{name} unmeasured")
        elif type(observed) is not int or observed < 0:
            raise ValueError("invalid measured duration")
        elif observed > limit:
            issues.append(f"{name} exceeds target")
    if drill.reconciled is not True:
        issues.append("integrity unverified")
    return issues


BOARD = Contract("public", 15, 2, frozenset({"public-board", "isolated-drill"}))
BIDS = Contract("restricted", 240, 60, frozenset({"procurement-vault"}))
TRIAL = Drill("isolated-drill", 12, 3, True)


class DrillTests(unittest.TestCase):
    def test_public_board_misses_loss_target(self):
        self.assertEqual(findings(BOARD, TRIAL), ["loss exceeds target"])

    def test_restricted_route(self):
        self.assertEqual(findings(BIDS, TRIAL), ["restore destination outside approved scope"])

    def test_boundary(self):
        self.assertEqual(findings(BOARD, Drill("public-board", 15, 2, True)), [])

    def test_unverified_data(self):
        self.assertEqual(findings(BOARD, Drill("public-board", 4, None, None)),
                         ["loss unmeasured", "integrity unverified"])

    def test_negative_duration(self):
        with self.assertRaises(ValueError):
            findings(BOARD, replace(TRIAL, outage_min=-1))

    def test_corrected_drill(self):
        self.assertEqual(findings(BIDS, replace(TRIAL, route="procurement-vault")), [])


if __name__ == "__main__":
    print("Public board:", findings(BOARD, TRIAL))
    print("Sealed bids:", findings(BIDS, TRIAL))
