"""Tenant-scoped parcel tracking, synthetic records only."""
import sqlite3
import sys
import unittest


class Tracking:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE depots(
                tenant TEXT, code TEXT, PRIMARY KEY(tenant,code)
            ) STRICT;
            CREATE TABLE parcels(
                tenant TEXT, ref TEXT, depot TEXT NOT NULL, units INTEGER NOT NULL CHECK(units>0),
                PRIMARY KEY(tenant,ref),
                FOREIGN KEY(tenant,depot) REFERENCES depots(tenant,code)
            ) STRICT;
            INSERT INTO depots VALUES ('A','north'), ('B','south');
            INSERT INTO parcels VALUES ('A','p1','north',3), ('B','p1','south',8);
        """)
        if self.db.execute("PRAGMA foreign_keys").fetchone() != (1,):
            raise RuntimeError("foreign keys required")
        self.grants = {("ops", "A"): {"read", "add"}, ("ops", "B"): {"read"},
                       ("viewer", "A"): {"read"}}
        self.cache = {}

    def require(self, subject, tenant, action):
        # The trusted adapter establishes the subject. Grants are current in memory.
        if action not in self.grants.get((subject, tenant), ()):
            raise PermissionError("denied")

    def read(self, subject, tenant, ref):
        self.require(subject, tenant, "read")
        key = tenant, ref
        if key not in self.cache:
            row = self.db.execute(
                "SELECT depot,units FROM parcels WHERE tenant=? AND ref=?", key
            ).fetchone()
            if row is None:
                return None
            self.cache[key] = row
        return self.cache[key]

    def add(self, subject, tenant, items):
        self.require(subject, tenant, "add")
        with self.db:
            self.db.executemany("INSERT INTO parcels VALUES (?,?,?,?)",
                                ((tenant, ref, depot, units) for ref, depot, units in items))


class Isolation(unittest.TestCase):
    def setUp(self):
        self.api = Tracking()
        self.addCleanup(self.api.db.close)

    def test_interleaved(self):
        for tenant in "ABBA" * 25:
            expected = ("north", 3) if tenant == "A" else ("south", 8)
            self.assertEqual(self.api.read("ops", tenant, "p1"), expected)
        self.assertEqual(len(self.api.cache), 2)

    def test_scope(self):
        for tenant in ("B", None, "unknown"):
            with self.assertRaises(PermissionError):
                self.api.read("viewer", tenant, "p1")
        self.assertEqual(self.api.cache, {})

    def test_revoked(self):
        self.api.read("viewer", "A", "p1")
        self.api.grants.pop(("viewer", "A"))
        with self.assertRaises(PermissionError):
            self.api.read("viewer", "A", "p1")

    def test_read_only(self):
        with self.assertRaises(PermissionError):
            self.api.add("ops", "B", [("p2", "south", 2)])
        self.assertIsNone(self.api.read("ops", "B", "p2"))

    def test_atomic_recovery(self):
        with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
            self.api.add("ops", "A", [("p2", "north", 2), ("p3", "south", 4)])
        self.assertIsNone(self.api.read("ops", "A", "p2"))
        self.assertIsNone(self.api.read("ops", "A", "p3"))
        self.api.add("ops", "A", [("p2", "north", 2), ("p3", "north", 4)])
        self.assertEqual(self.api.read("ops", "A", "p2"), ("north", 2))
        self.assertEqual(self.api.read("ops", "A", "p3"), ("north", 4))
        self.assertIsNone(self.api.read("ops", "B", "p2"))

    def test_replay(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.api.add("ops", "A", [("p1", "north", 7)])
        self.assertEqual(self.api.read("ops", "A", "p1"), ("north", 3))


if __name__ == "__main__":
    print(sys.version.split()[0], sqlite3.sqlite_version, flush=True)
    unittest.main(verbosity=2)
