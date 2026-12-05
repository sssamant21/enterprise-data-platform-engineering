"""Build a bounded dispatch card from one parcel's authoritative scans."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Scan:
    parcel: str
    sequence: int
    station: str


def card(parcel, scans, limit=2):
    if type(limit) is not int or limit < 1:
        raise ValueError("positive display limit required")
    by_sequence = {}
    for scan in scans:
        if scan.parcel != parcel or type(scan.sequence) is not int or scan.sequence < 1:
            raise ValueError("invalid parcel or sequence")
        if scan.sequence in by_sequence and by_sequence[scan.sequence] != scan:
            raise ValueError("conflicting source revision")
        by_sequence[scan.sequence] = scan
    ordered = sorted(by_sequence.values(), key=lambda s: s.sequence)
    if ordered and len(ordered) != ordered[-1].sequence:
        raise ValueError("incomplete source history")
    return {"parcel": parcel, "scan_count": len(ordered),
            "through_sequence": ordered[-1].sequence if ordered else 0,
            "recent": [{"seq": s.sequence, "station": s.station} for s in ordered[-limit:]]}


SCANS = [Scan("P7", 1, "intake"), Scan("P7", 2, "sort"), Scan("P7", 3, "dock")]


class CardTests(unittest.TestCase):
    def test_bound_and_total(self):
        doc = card("P7", SCANS)
        self.assertEqual((doc["scan_count"], doc["through_sequence"]), (3, 3))
        self.assertEqual([s["seq"] for s in doc["recent"]], [2, 3])

    def test_reordered_replay(self):
        self.assertEqual(card("P7", SCANS[::-1] + SCANS), card("P7", SCANS))

    def test_conflicting_sequence(self):
        with self.assertRaisesRegex(ValueError, "conflicting"):
            card("P7", SCANS + [replace(SCANS[1], station="unknown")])

    def test_gap_and_repair(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            card("P7", SCANS[1:])
        self.assertEqual(card("P7", SCANS)["through_sequence"], 3)

    def test_wrong_parent(self):
        with self.assertRaises(ValueError):
            card("P8", SCANS)

    def test_empty_and_invalid_limit(self):
        self.assertEqual(card("P7", [])["recent"], [])
        with self.assertRaises(ValueError):
            card("P7", SCANS, 0)


if __name__ == "__main__":
    doc = card("P7", SCANS)
    print("Total scans:", doc["scan_count"])
    print("Embedded stations:", [s["station"] for s in doc["recent"]])
