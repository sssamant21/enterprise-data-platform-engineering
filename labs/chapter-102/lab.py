"""Local release-aware query routing. Milliseconds are synthetic charges."""
from dataclasses import dataclass
import json
import sqlite3
import unittest


@dataclass(frozen=True)
class Key:
    tenant: str
    release: int
    code: str


@dataclass(frozen=True)
class Route:
    name: str
    scope: tuple
    complete: bool
    cost: int
    fetch: object


GRANTS = {"finance": ("A", {1, 2}), "support": ("A", {2}), "branch": ("B", {1})}


def route(principal, revision, code, routes, budget=80):
    grant = GRANTS.get(principal)
    if grant is None or revision not in grant[1]:
        return "denied", None, []
    key = Key(grant[0], revision, code)
    attempts = []
    for source in routes:
        if source.scope != (key.tenant, key.release) or source.cost > budget:
            continue
        attempts.append(source.name)
        budget -= source.cost
        try:
            row = source.fetch(key)
        except TimeoutError:
            continue
        if row is None:
            if source.complete:
                return "absent", None, attempts
            continue
        actual, cents = row
        if actual != key or type(cents) is not int:
            return "invalid", None, attempts
        return "found", cents, attempts
    return "unavailable", None, attempts


def fixture():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE line(tenant TEXT, rev INTEGER, code TEXT, cents INTEGER, "
               "PRIMARY KEY(tenant,rev,code)) STRICT")
    db.executemany("INSERT INTO line VALUES(?,?,?,?)",
                   [("A", 2, "01", 2300), ("A", 2, "02", 2500), ("B", 1, "01", 900)])
    db.commit()
    cache = {Key("A", 2, "01"): 2300}
    archive = b'[["A",1,"01",2000],["A",1,"02",2500]]'

    def cached(key):
        return (key, cache[key]) if key in cache else None

    def sql(key):
        row = db.execute("SELECT tenant,rev,code,cents FROM line "
                         "WHERE tenant=? AND rev=? AND code=?",
                         (key.tenant, key.release, key.code)).fetchone()
        return (Key(*row[:3]), row[3]) if row else None

    def historical(key):
        for tenant, rev, code, cents in json.loads(archive):
            if Key(tenant, rev, code) == key:
                return Key(tenant, rev, code), cents
        return None

    routes = [Route("cache", ("A", 2), False, 5, cached),
              Route("sql", ("A", 2), True, 25, sql),
              Route("branch-sql", ("B", 1), True, 25, sql),
              Route("archive", ("A", 1), True, 70, historical)]
    return db, routes


def timeout(key):
    raise TimeoutError


class Routing(unittest.TestCase):
    def setUp(self):
        db, self.routes = fixture()
        self.addCleanup(db.close)

    def test_hit(self):
        self.assertEqual(route("support", 2, "01", self.routes), ("found", 2300, ["cache"]))

    def test_partial_miss(self):
        self.assertEqual(route("finance", 2, "02", self.routes), ("found", 2500, ["cache", "sql"]))

    def test_known_absence(self):
        self.assertEqual(route("finance", 2, "99", self.routes)[0], "absent")

    def test_history(self):
        self.assertEqual(route("finance", 1, "01", self.routes), ("found", 2000, ["archive"]))

    def test_tenant(self):
        self.assertEqual(route("branch", 1, "01", self.routes), ("found", 900, ["branch-sql"]))

    def test_denial(self):
        self.assertEqual(route("support", 1, "01", self.routes), ("denied", None, []))

    def test_budget(self):
        self.assertEqual(route("finance", 2, "02", self.routes, 29),
                         ("unavailable", None, ["cache"]))
        self.assertEqual(route("finance", 2, "02", self.routes, 30)[0], "found")

    def test_timeout_then_recovery(self):
        self.routes[0] = Route("cache", ("A", 2), False, 5, timeout)
        self.assertEqual(route("finance", 2, "01", self.routes), ("found", 2300, ["cache", "sql"]))
        self.assertEqual(route("finance", 2, "01", self.routes[:1])[0], "unavailable")

    def test_wrong_revision(self):
        self.routes[0] = Route("cache", ("A", 2), False, 5, lambda k: (Key("A", 1, k.code), 2000))
        self.assertEqual(route("finance", 2, "01", self.routes), ("invalid", None, ["cache"]))


if __name__ == "__main__":
    db, routes = fixture()
    try:
        for query in [("support", 2, "01"), ("finance", 2, "02"), ("finance", 1, "01")]:
            print(route(*query, routes), flush=True)
    finally:
        db.close()
    unittest.main(verbosity=2)
