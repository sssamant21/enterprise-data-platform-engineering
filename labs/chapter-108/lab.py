"""Offline release selection. All amounts are synthetic USD cents."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Snapshot:
    tenant: str
    release: str  # approved manifest ID
    cutoff: int   # exclusive UTC second
    cents: int
    complete: bool = True


@dataclass(frozen=True)
class Result:
    status: str
    release: str | None = None
    age: int | None = None
    balance: int | None = None


SALES = Snapshot("A", "r8", 970, 1500)
PAID = Snapshot("A", "r8", 970, 900)
OLD = (Snapshot("A", "r7", 820, 1200), Snapshot("A", "r7", 820, 800))


def evaluate(tenant, now, pair, *, authorized, dashboard=False, fallback=None):
    """Trusted caller supplies current authorization and validated manifest data."""
    if authorized is not True:
        raise PermissionError("no current permit")
    candidates = []
    for source in (pair, fallback):
        if source is None:
            continue
        sales, paid = source
        if sales is None or paid is None:
            continue
        if not (sales.complete and paid.complete and sales.tenant == paid.tenant == tenant):
            continue
        if not sales.release or (sales.release, sales.cutoff) != (paid.release, paid.cutoff):
            continue
        age = now - sales.cutoff
        if 0 <= age <= (300 if dashboard else 60):
            candidates.append(Result("fresh" if age <= 60 else "stale",
                                     sales.release, age, sales.cents - paid.cents))
    # Preserve primary preference for ties. A fallback can be fresher.
    return min(candidates, key=lambda r: r.age, default=Result("unavailable"))


def read(pair, now=1000, dashboard=True, fallback=OLD):
    return evaluate("A", now, pair, authorized=True, dashboard=dashboard, fallback=fallback)


class Reliability(unittest.TestCase):
    def test_fresh(self):
        self.assertEqual(read((SALES, PAID)), Result("fresh", "r8", 30, 600))

    def test_missing_payment(self):
        self.assertEqual(read((SALES, None)), Result("stale", "r7", 180, 400))
        self.assertEqual(read((SALES, None), dashboard=False), Result("unavailable"))

    def test_zero_is_data(self):
        self.assertEqual(read((SALES, replace(PAID, cents=0))).balance, 1500)
        self.assertIsNone(read((SALES, None), fallback=None).balance)

    def test_incompatible(self):
        for bad in (replace(PAID, release="r9"), replace(PAID, cutoff=969),
                    replace(PAID, complete=False), replace(PAID, tenant="B")):
            self.assertEqual(read((SALES, bad)).release, "r7")

    def test_all_ages(self):
        for age in range(-1, 302):
            for dashboard in (False, True):
                result = read((SALES, PAID), 970 + age, dashboard, None)
                expected = "unavailable"
                if age in range(61):
                    expected = "fresh"
                elif dashboard and age in range(61, 301):
                    expected = "stale"
                self.assertEqual(result.status, expected, (age, dashboard))

    def test_wrong_tenant_fallback(self):
        other = tuple(replace(s, tenant="B") for s in OLD)
        self.assertEqual(read(None, fallback=other), Result("unavailable"))

    def test_permit_required(self):
        for permit in (False, None):
            with self.assertRaises(PermissionError):
                evaluate("A", 1000, None, authorized=permit, dashboard=True, fallback=OLD)

    def test_recovery(self):
        self.assertEqual(read(None, 1120).age, 300)
        self.assertEqual(read(None, 1121), Result("unavailable"))
        recovered = tuple(replace(s, cutoff=1100, release="r9") for s in (SALES, PAID))
        self.assertEqual(read(recovered, 1121), Result("fresh", "r9", 21, 600))

    def test_delayed_primary(self):
        self.assertEqual(read(OLD, fallback=(SALES, PAID)).release, "r8")


if __name__ == "__main__":
    for result in (read((SALES, PAID)), read((SALES, None)),
                   read((SALES, None), dashboard=False)):
        print(result, flush=True)
    unittest.main(verbosity=2)
