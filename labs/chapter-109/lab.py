"""Synthetic order settlement metrics at one approved snapshot."""
from dataclasses import dataclass, replace
from fractions import Fraction
import unittest


@dataclass(frozen=True)
class Order:
    tenant: str
    oid: str
    channel: str
    cents: int
    release: str = "r8"
    currency: str = "USD"


ROWS = (
    Order("A", "x", "store", 0),
    Order("A", "y", "web", 0),
    Order("A", "z", "web", 500),
    Order("A", "w", "web", -25),
    Order("B", "x", "store", 300),
)


@dataclass(frozen=True)
class Measure:
    hits: int
    orders: int

    @property
    def rate(self):
        return Fraction(self.hits, self.orders) if self.orders else None


def query(rows, scope, version, channel=None, release="r8"):
    # The caller supplies a verified tenant scope and complete input snapshot.
    if not scope:
        raise PermissionError("missing scope")
    if version not in ("1.0.0", "2.0.0") or channel not in (None, "store", "web"):
        raise ValueError("unsupported request")
    seen = set()
    hits = total = 0
    for row in rows:
        if row.tenant != scope:
            continue
        if row.release != release or row.currency != "USD" or type(row.cents) is not int:
            raise ValueError("invalid snapshot")
        if row.channel not in ("store", "web") or not row.oid or row.oid in seen:
            raise ValueError("invalid grain or channel")
        seen.add(row.oid)
        if channel is None or row.channel == channel:
            total += 1
            hits += (row.cents == 0 if version == "1.0.0" else row.cents <= 0)
    return Measure(hits, total)


class Contract(unittest.TestCase):
    def test_pinned_definitions(self):
        self.assertEqual(query(ROWS, "A", "1.0.0"), Measure(2, 4))
        self.assertEqual(query(ROWS, "A", "2.0.0"), Measure(3, 4))

    def test_rollup(self):
        for version in ("1.0.0", "2.0.0"):
            store, web = [query(ROWS, "A", version, c) for c in ("store", "web")]
            combined = Measure(store.hits + web.hits, store.orders + web.orders)
            self.assertEqual(combined, query(ROWS, "A", version))
            self.assertNotEqual(combined.rate, (store.rate + web.rate) / 2)

    def test_empty_vs_zero(self):
        self.assertIsNone(query(ROWS, "B", "1.0.0", "web").rate)
        self.assertEqual(query(ROWS, "B", "1.0.0").rate, 0)

    def test_scope(self):
        with self.assertRaises(PermissionError):
            query(ROWS, None, "1.0.0")
        self.assertEqual(query(ROWS, "B", "2.0.0"), Measure(0, 1))

    def test_duplicate_across_channels(self):
        with self.assertRaisesRegex(ValueError, "grain"):
            query(ROWS + (replace(ROWS[0], channel="web"),), "A", "1.0.0", "store")

    def test_reject_and_recover(self):
        for change in (dict(release="r7"), dict(currency="EUR"), dict(cents=None),
                       dict(channel="unknown")):
            with self.assertRaises(ValueError):
                query((replace(ROWS[0], **change),) + ROWS[1:], "A", "1.0.0")
        self.assertEqual(query(ROWS, "A", "1.0.0").rate, Fraction(1, 2))

    def test_unknown_request(self):
        for version, channel in (("latest", None), ("1.0.0", "region")):
            with self.assertRaises(ValueError):
                query(ROWS, "A", version, channel)

    def test_change_equals_credit_share(self):
        for cents in range(-100, 101):
            rows = (replace(ROWS[0], cents=cents),) + ROWS[1:]
            change = query(rows, "A", "2.0.0").rate - query(rows, "A", "1.0.0").rate
            self.assertEqual(change, Fraction(1 + int(cents < 0), 4))


if __name__ == "__main__":
    for v in ("1.0.0", "2.0.0"):
        for group in ("store", "web", None):
            result = query(ROWS, "A", v, group)
            print(v, group or "all", result, result.rate, flush=True)
    unittest.main(verbosity=2)
