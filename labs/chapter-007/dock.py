"""Single-process consumer of a synthetic dock status interface."""
import unittest

TYPE = "dock.status.v1"
FIRST = {"type": TYPE, "dock": "D4", "revision": 1, "state": "open"}


def apply(view, message):
    if message.get("type") != TYPE:
        raise ValueError("unsupported message type")
    dock = message.get("dock")
    revision = message.get("revision")
    state = message.get("state")
    if not isinstance(dock, str) or not dock.strip():
        raise ValueError("invalid dock")
    if type(revision) is not int or revision < 1 or state not in ("open", "closed"):
        raise ValueError("invalid status")
    previous = view.get(dock)
    if previous:
        if revision < previous[0]:
            return "stale"
        if revision == previous[0]:
            if state != previous[1]:
                raise ValueError("conflicting revision")
            return "duplicate"
    view[dock] = (revision, state)
    return "applied"


class InterfaceTests(unittest.TestCase):
    def test_additive_field(self):
        view = {}
        self.assertEqual(apply(view, dict(FIRST, note="shift change")), "applied")
        self.assertEqual(view["D4"], (1, "open"))

    def test_retry(self):
        view = {}
        apply(view, FIRST)
        self.assertEqual(apply(view, FIRST), "duplicate")

    def test_gap_then_late_snapshot(self):
        view = {}
        apply(view, FIRST)
        apply(view, dict(FIRST, revision=3, state="closed"))
        self.assertEqual(apply(view, dict(FIRST, revision=2)), "stale")
        self.assertEqual(view["D4"], (3, "closed"))

    def test_conflict(self):
        view = {}
        apply(view, FIRST)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            apply(view, dict(FIRST, state="closed"))
        self.assertEqual(view["D4"], (1, "open"))

    def test_invalid_message_preserves_view(self):
        view = {"D4": (1, "open")}
        for change in [dict(type="dock.status.v2"), dict(revision=True),
                       dict(state="reserved"), dict(dock="")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                apply(view, dict(FIRST, **change))
        self.assertEqual(view, {"D4": (1, "open")})


if __name__ == "__main__":
    view = {}
    for message in [FIRST, FIRST, dict(FIRST, revision=3, state="closed"),
                    dict(FIRST, revision=2)]:
        print(apply(view, message))
    print(view["D4"])
