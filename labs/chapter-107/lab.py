"""Offline policy exercise. All subjects and records are synthetic."""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Grant:
    tenant: str
    role: str
    expires: int  # exclusive minute on the lab clock


@dataclass(frozen=True)
class Scope:
    tenant: str
    fields: tuple[str, ...]


RULES = {
    ("support", "list"): ("order", "state"),
    ("finance", "list"): ("order", "state", "balance"),
    ("finance", "sum"): ("balance",),
}
ROWS = (
    dict(tenant="A", order="x", state="open", balance=100, note="internal"),
    dict(tenant="A", order="y", state="open", balance=500, note="internal"),
    dict(tenant="B", order="x", state="closed", balance=-25, note="internal"),
)


class Directory:
    def __init__(self):
        self.available = True
        self.grants = {"s": Grant("A", "support", 60),
                       "f": Grant("A", "finance", 60),
                       "b": Grant("B", "finance", 60)}

    def decide(self, subject, tenant, action, minute):
        if not self.available:
            raise TimeoutError("directory unavailable")
        grant = self.grants.get(subject)
        if grant is None or grant.tenant != tenant or minute >= grant.expires:
            return None
        fields = RULES.get((grant.role, action))
        return Scope(grant.tenant, fields) if fields else None


class Service:
    def __init__(self):
        self.directory = Directory()
        self.audit = []
        self.reads = 0

    def request(self, subject, tenant, action, minute):
        # A trusted adapter supplies the verified subject and clock.
        try:
            scope = self.directory.decide(subject, tenant, action, minute)
        except TimeoutError:
            self.audit.append("unavailable")
            raise
        if scope is None:
            self.audit.append("denied")
            raise PermissionError("denied")
        self.audit.append("permitted")
        self.reads += 1
        selected = [{k: row[k] for k in scope.fields}
                    for row in ROWS if row["tenant"] == scope.tenant]
        if action == "sum":
            return sum(row["balance"] for row in selected)
        return selected


class Access(unittest.TestCase):
    def setUp(self):
        self.api = Service()

    def test_support_projection(self):
        self.assertEqual(self.api.request("s", "A", "list", 0),
                         [{"order": x, "state": "open"} for x in "xy"])

    def test_finance_projection(self):
        self.assertEqual(self.api.request("f", "A", "list", 1),
                         [dict(order="x", state="open", balance=100),
                          dict(order="y", state="open", balance=500)])

    def test_totals(self):
        self.assertEqual(self.api.request("f", "A", "sum", 1), 600)
        self.assertEqual(self.api.request("b", "B", "sum", 1), -25)

    def test_shared_order_id(self):
        self.assertEqual(self.api.request("b", "B", "list", 1),
                         [dict(order="x", state="closed", balance=-25)])

    def test_matrix(self):
        expected = {("s", "A", "list"), ("f", "A", "list"), ("f", "A", "sum"),
                    ("b", "B", "list"), ("b", "B", "sum")}
        for subject in ("s", "f", "b", "unknown"):
            for tenant in ("A", "B", "C"):
                for action in ("list", "sum", "export"):
                    key = subject, tenant, action
                    with self.subTest(key=key):
                        if key in expected:
                            self.api.request(*key, 1)
                        else:
                            with self.assertRaises(PermissionError):
                                self.api.request(*key, 1)
        self.assertEqual(self.api.reads, 5)
        self.assertEqual(self.api.audit.count("denied"), 31)

    def test_expiry(self):
        self.api.request("f", "A", "sum", 59)
        with self.assertRaises(PermissionError):
            self.api.request("f", "A", "sum", 60)
        self.assertEqual(self.api.reads, 1)

    def test_revocation(self):
        self.api.request("s", "A", "list", 2)
        self.api.directory.grants.pop("s")
        with self.assertRaises(PermissionError):
            self.api.request("s", "A", "list", 2)
        self.assertEqual(self.api.audit, ["permitted", "denied"])

    def test_timeout_recovery(self):
        self.api.directory.available = False
        with self.assertRaises(TimeoutError):
            self.api.request("f", "A", "sum", 2)
        self.assertEqual(self.api.reads, 0)
        self.api.directory.available = True
        self.assertEqual(self.api.request("f", "A", "sum", 3), 600)
        self.assertEqual(self.api.audit, ["unavailable", "permitted"])


if __name__ == "__main__":
    api = Service()
    print(api.request("s", "A", "list", 1), flush=True)
    print(api.request("f", "A", "sum", 1), flush=True)
    unittest.main(verbosity=2)
