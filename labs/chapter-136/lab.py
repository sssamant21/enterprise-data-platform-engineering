"""Single-resource state machine. Each method models one atomic transition."""
import sys
import unittest
from itertools import permutations


class Dock:
    def __init__(self):
        self.grant = (7, "A")
        self.booking = None

    def install(self, epoch, owner, *, authorized):
        # Only the trusted grant path can call this in the model.
        if authorized is not True or type(epoch) is not int:
            return "HOLD"
        if epoch <= self.grant[0] or owner not in ("A", "B"):
            return "HOLD"
        self.grant = (epoch, owner)
        return "INSTALLED"

    def book(self, epoch, owner, request, truck):
        if type(epoch) is not int or (epoch, owner) != self.grant:
            return "FENCED"
        if self.booking is None:
            self.booking = (request, truck)
            return "ACCEPT"
        if self.booking[0] != request:
            return "OCCUPIED"
        return "REPLAY" if self.booking[1] == truck else "MISMATCH"


def trace():
    d = Dock()
    return (d.install(8, "B", authorized=True),
            d.book(7, "A", "r1", "T1"),
            d.book(8, "B", "r2", "T2"),
            d.book(8, "B", "r2", "T2"))


class Protection(unittest.TestCase):
    def test_delay(self):
        self.assertEqual(trace(), ("INSTALLED", "FENCED", "ACCEPT", "REPLAY"))

    def test_no_grant(self):
        d = Dock()
        self.assertEqual(d.install(8, "B", authorized=None), "HOLD")
        self.assertEqual(d.book(8, "B", "r2", "T2"), "FENCED")

    def test_owner(self):
        self.assertEqual(Dock().book(7, "B", "r1", "T1"), "FENCED")

    def test_stale_install(self):
        d = Dock()
        for epoch in (6, 7, 8.0):
            self.assertEqual(d.install(epoch, "B", authorized=True), "HOLD")
        self.assertEqual(d.grant, (7, "A"))

    def test_prior_commit(self):
        d = Dock()
        d.book(7, "A", "r1", "T1")
        d.install(8, "B", authorized=True)
        self.assertEqual(d.book(8, "B", "r2", "T2"), "OCCUPIED")
        self.assertEqual(d.book(8, "B", "r1", "T1"), "REPLAY")

    def test_changed_payload(self):
        d = Dock()
        d.book(7, "A", "r1", "T1")
        self.assertEqual(d.book(7, "A", "r1", "T2"), "MISMATCH")
        self.assertEqual(d.booking, ("r1", "T1"))

    def test_return(self):
        d = Dock()
        d.install(8, "B", authorized=True)
        d.install(9, "A", authorized=True)
        self.assertEqual(d.book(7, "A", "r1", "T1"), "FENCED")
        self.assertEqual(d.book(9, "A", "r1", "T1"), "ACCEPT")

    def test_orders(self):
        for order in permutations("Iabcd"):
            d = Dock()
            installed = False
            accepted = []
            for action in order:
                if action == "I":
                    d.install(8, "B", authorized=True)
                    installed = True
                    continue
                old = action in "ab"
                args = (7, "A", "r1", "T1") if old else (8, "B", "r2", "T2")
                result = d.book(*args)
                self.assertEqual(result == "FENCED", old == installed)
                if result == "ACCEPT":
                    accepted.append(args[2:])
                self.assertLessEqual(len(accepted), 1)
                self.assertEqual(d.booking, accepted[0] if accepted else None)
            before, after = "".join(order).split("I")
            eligible = bool(set(before) & set("ab") or set(after) & set("cd"))
            self.assertEqual(len(accepted), int(eligible))


if __name__ == "__main__":
    print("Python", sys.version.split()[0])
    print(*trace())
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
