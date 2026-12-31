"""Synthetic weekly parcel planning view. No files, logs or network calls."""
from dataclasses import dataclass, replace
import sys
import unittest


@dataclass(frozen=True)
class Scope:
    tenant: str
    week: int
    purpose: str = "staffing"


A = Scope("A", 12)
FIELDS = {"tenant", "week", "parcel", "account", "depot", "note"}
DEPOTS = ("east", "west")


def fixture(n, depot="east"):
    return [dict(tenant="A", week=12, parcel=f"{depot}-{i}", account=f"acct-{i}",
                 depot=depot, note="synthetic-only") for i in range(n)]


ROWS = fixture(5) + fixture(4, "west") + [
    dict(fixture(1)[0], tenant="B"), dict(fixture(1)[0], week=11)]


def planning_view(rows, scope):
    # Trusted adapter supplies the authorized tenant and week.
    if not isinstance(scope, Scope) or scope.purpose != "staffing":
        raise PermissionError("scope unavailable")
    counts = {d: 0 for d in DEPOTS}
    accounts = {d: set() for d in DEPOTS}
    seen = set()
    for row in rows:
        if set(row) != FIELDS:
            raise ValueError("review schema")
        if (row["tenant"], row["week"]) != (scope.tenant, scope.week):
            continue
        depot = row["depot"]
        if depot not in DEPOTS or not all(isinstance(row[k], str) and row[k].strip()
                                          for k in ("account", "parcel")):
            raise ValueError("invalid grouping data")
        if row["parcel"] in seen:
            raise ValueError("duplicate parcel")
        seen.add(row["parcel"])
        counts[depot] += 1
        if len(accounts[depot]) < 5:
            accounts[depot].add(row["account"])
    output = []
    for depot in DEPOTS:
        band = "withheld"
        if len(accounts[depot]) >= 5:
            band = "standard" if counts[depot] < 10 else "extra"
        output.append(dict(week=scope.week, depot=depot, staffing=band))
    return output


class Planning(unittest.TestCase):
    def test_projection(self):
        self.assertEqual(planning_view(ROWS, A), [
            dict(week=12, depot="east", staffing="standard"),
            dict(week=12, depot="west", staffing="withheld")])

    def test_other_scope(self):
        self.assertEqual(planning_view(ROWS, A), planning_view(ROWS[:9], A))

    def test_purpose(self):
        for scope in (None, replace(A, purpose="marketing")):
            with self.assertRaises(PermissionError):
                planning_view(ROWS, scope)

    def test_schema_recovery(self):
        with self.assertRaisesRegex(ValueError, "review schema"):
            planning_view([dict(ROWS[0], extra="unclassified")], A)
        self.assertEqual(planning_view(ROWS, A)[0]["staffing"], "standard")

    def test_invalid(self):
        for change in (dict(depot="unknown"), dict(account=""), dict(parcel=None)):
            with self.assertRaises(ValueError):
                planning_view([dict(ROWS[0], **change)], A)

    def test_replay(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            planning_view(ROWS + [ROWS[0]], A)

    def test_notes(self):
        changed = [dict(r, note="different synthetic text") for r in reversed(ROWS)]
        self.assertEqual(planning_view(changed, A), planning_view(ROWS, A))

    def test_grid(self):
        for n in range(1, 21):
            for distinct in range(1, n + 1):
                rows = fixture(n)
                for i, row in enumerate(rows):
                    row["account"] = f"acct-{i % distinct}"
                band = planning_view(rows, A)[0]["staffing"]
                expected = "withheld" if distinct < 5 else ("extra" if n >= 10 else "standard")
                self.assertEqual(band, expected)
        self.assertEqual(planning_view([], A)[0]["staffing"], "withheld")


if __name__ == "__main__":
    print(sys.version.split()[0])
    print(planning_view(ROWS, A))
    sys.stdout.flush()
    unittest.main(verbosity=2)
