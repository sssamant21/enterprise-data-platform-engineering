"""Offline policy model for synthetic, fixed-scope reporting releases."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Approval:
    account: str
    tenant: str
    release: str
    start: int
    end: int
    revoked: bool = False


# UTC hours from a fixed synthetic epoch. The caller represents trusted context.
GRANT = Approval("partner-a", "A", "R7", 8, 16)
OTHER = Approval("partner-b", "B", "R7", 8, 16)
ROWS = (
    ("A", "01", "open", "plus"), ("A", "02", "closed", None),
    ("A", "03", "open", "basic"), ("B", "01", "open", "basic"),
    ("B", "02", "open", "plus"),
)


def report(account, hour, approvals=(GRANT, OTHER), snapshot=("R7", ROWS)):
    if not account or type(hour) is not int or approvals is None or snapshot is None:
        return "unavailable", None
    release, rows = snapshot
    matches = [a for a in approvals if a.account == account and
               not a.revoked and a.start <= hour < a.end]
    if len(matches) != 1 or matches[0].release != release:
        return "denied", None
    scoped = [(client, state) for tenant, client, state, _ in rows
              if tenant == matches[0].tenant]
    if (len({client for client, _ in scoped}) != len(scoped)
            or any(not client or state not in ("open", "closed")
                   for client, state in scoped)):
        return "invalid", None
    if len(scoped) < 3:
        return "suppressed", None
    return "allowed", {"release": release, "accounts": len(scoped)}


class Sharing(unittest.TestCase):
    def test_projection_and_scope(self):
        self.assertEqual(report("partner-a", 8),
                         ("allowed", {"release": "R7", "accounts": 3}))

    def test_small_group(self):
        self.assertEqual(report("partner-b", 10), ("suppressed", None))

    def test_expiry(self):
        for hour in (7, 16, 17):
            self.assertEqual(report("partner-a", hour), ("denied", None))

    def test_unknown(self):
        self.assertEqual(report("other", 9), ("denied", None))

    def test_revoke_and_reapprove(self):
        self.assertEqual(report("partner-a", 9, [replace(GRANT, revoked=True)]),
                         ("denied", None))
        renewed = replace(GRANT, start=10, end=12)
        self.assertEqual(report("partner-a", 10, [renewed])[0], "allowed")

    def test_ambiguous(self):
        self.assertEqual(report("partner-a", 10, [GRANT, replace(GRANT, tenant="B")]),
                         ("denied", None))

    def test_version(self):
        self.assertEqual(report("partner-a", 10, snapshot=("R8", ROWS)),
                         ("denied", None))

    def test_duplicate(self):
        self.assertEqual(report("partner-b", 10, snapshot=("R7", ROWS + ROWS[-1:])),
                         ("invalid", None))

    def test_unavailable(self):
        self.assertEqual(report("partner-a", 9, None), ("unavailable", None))
        self.assertEqual(report("partner-a", 9, snapshot=None), ("unavailable", None))


if __name__ == "__main__":
    for name, hour in [("partner-a", 8), ("partner-b", 8), ("partner-a", 16)]:
        print(name, hour, report(name, hour), flush=True)
    unittest.main(verbosity=2)
