"""Compare a synthetic dispatch board to an authoritative snapshot."""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Decision:
    revision: int
    state: str

    def __post_init__(self):
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("invalid revision")
        if self.state not in ("released", "recalled"):
            raise ValueError("unknown decision")


def differences(source, board):
    result = {}
    for lot in sorted(source.keys() | board.keys()):
        if lot not in source:
            result[lot] = "unverified extra"
        elif lot not in board:
            result[lot] = "missing"
        elif board[lot].revision < source[lot].revision:
            result[lot] = "behind"
        elif board[lot].revision > source[lot].revision:
            result[lot] = "ahead of snapshot"
        elif board[lot].state != source[lot].state:
            result[lot] = "same revision conflict"
    return result


def rebuild(source, board):
    issues = differences(source, board)
    if any(reason not in ("missing", "behind") for reason in issues.values()):
        raise ValueError("investigate before publishing")
    return dict(source)


SOURCE = {"L7": Decision(2, "recalled"), "L8": Decision(1, "released")}
BOARD = {"L7": Decision(1, "released")}


class ReconciliationTests(unittest.TestCase):
    def test_missing_and_behind(self):
        self.assertEqual(differences(SOURCE, BOARD), {"L7": "behind", "L8": "missing"})

    def test_rebuild_and_replay(self):
        rebuilt = rebuild(SOURCE, BOARD)
        self.assertEqual(rebuilt["L7"].state, "recalled")
        self.assertEqual(rebuild(SOURCE, rebuilt), rebuilt)
        self.assertEqual(BOARD["L7"].revision, 1)

    def test_newer_board(self):
        with self.assertRaises(ValueError):
            rebuild(SOURCE, {"L7": Decision(3, "released")})

    def test_same_revision_conflict(self):
        with self.assertRaises(ValueError):
            rebuild(SOURCE, {"L7": Decision(2, "released")})

    def test_unknown_lot(self):
        with self.assertRaises(ValueError):
            rebuild(SOURCE, {"L9": Decision(1, "released")})

    def test_invalid_decision(self):
        with self.assertRaises(ValueError):
            Decision(1, "pending")


if __name__ == "__main__":
    print("Before:", differences(SOURCE, BOARD))
    repaired = rebuild(SOURCE, BOARD)
    print("After:", differences(SOURCE, repaired))
    print("Released:", [lot for lot, row in repaired.items() if row.state == "released"])
