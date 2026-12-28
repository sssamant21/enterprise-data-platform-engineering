"""Synthetic timeline exercise. Trusted in-process objects only."""
from dataclasses import dataclass, replace
from itertools import permutations
import unittest


@dataclass(frozen=True)
class Event:
    tenant: str
    local: str
    uid: str
    revision: int
    minute: int
    label: str


@dataclass(frozen=True)
class Release:
    name: str
    archive: tuple[Event, ...] | None
    recent: tuple[Event, ...] | None


@dataclass(frozen=True)
class Query:
    tenant: str
    person: str
    start: int
    stop: int


@dataclass(frozen=True)
class Cursor:
    release: str
    query: Query
    last: tuple[int, str]


Q = Query("A", "synthetic-1", 10, 20)
PERMIT = ("A", "synthetic-1")
# Approved directory for this fixture, fixed across releases.
LINKS = {PERMIT: (("archive", "7"), ("recent", "42"))}
OLD = Event("A", "7", "e1", 1, 9, "registration")
COPY = replace(OLD, local="42")
FIX = replace(COPY, revision=2, minute=10)
SECOND = Event("A", "7", "e2", 1, 10, "document")
THIRD = Event("A", "42", "e3", 1, 19, "appointment")
R = Release("r1", (OLD, SECOND, replace(SECOND, uid="other", tenant="B")),
            (COPY, FIX, THIRD, replace(THIRD, uid="end", minute=20),
             replace(THIRD, uid="unlinked", local="7")))


def page(release, q, permit, size=2, cursor=None):
    identity = (q.tenant, q.person)
    if permit != identity or identity not in LINKS:
        raise PermissionError("scope unavailable")
    if q.start >= q.stop or type(size) is not int or not 1 <= size <= 50:
        raise ValueError("invalid bounds")
    if cursor and (cursor.release != release.name or cursor.query != q):
        raise ValueError("restart required")
    copies = {}
    for source, local in LINKS[identity]:
        rows = getattr(release, source)
        if rows is None:
            raise TimeoutError("required source unavailable")
        for row in rows:
            if (row.tenant, row.local) != (q.tenant, local):
                continue
            key = (row.uid, row.revision)
            payload, origins = copies.setdefault(key, ((row.minute, row.label), set()))
            if payload != (row.minute, row.label):
                raise ValueError("conflicting revision")
            origins.add(source)
    latest = {}
    for uid, rev in copies:
        latest[uid] = max(rev, latest.get(uid, rev))
    timeline = []
    for uid, rev in latest.items():
        (minute, label), origins = copies[uid, rev]
        if q.start <= minute < q.stop and (not cursor or (minute, uid) > cursor.last):
            timeline.append((minute, uid, rev, label, tuple(sorted(origins))))
    timeline.sort()
    more = Cursor(release.name, q, timeline[size-1][:2]) if len(timeline) > size else None
    return timeline[:size], more


EXPECTED = [(10, "e1", 2, "registration", ("recent",)),
            (10, "e2", 1, "document", ("archive",)),
            (19, "e3", 1, "appointment", ("recent",))]


class History(unittest.TestCase):
    def test_pages(self):
        for size in range(1, 51):
            rows, token = [], None
            for _ in range(3):
                batch, token = page(R, Q, PERMIT, size, token)
                rows.extend(batch)
                if token is None:
                    break
            self.assertIsNone(token)
            self.assertEqual(rows, EXPECTED)

    def test_order_independence(self):
        for seq in permutations(R.recent):
            self.assertEqual(page(replace(R, recent=seq), Q, PERMIT, 5)[0], EXPECTED)

    def test_moved_out(self):
        moved = replace(FIX, minute=21)
        r = replace(R, recent=(COPY, moved))
        self.assertEqual(page(r, replace(Q, start=9), PERMIT)[0], EXPECTED[1:2])

    def test_replica_origins(self):
        rows, _ = page(replace(R, recent=(COPY,)), replace(Q, start=9), PERMIT)
        self.assertEqual(rows[0][-1], ("archive", "recent"))

    def test_conflict(self):
        bad = replace(R, recent=(replace(COPY, minute=8), FIX))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            page(bad, Q, PERMIT)

    def test_authorization(self):
        _, token = page(R, Q, PERMIT, 1)
        for permit in (None, ("B", Q.person), ("A", "synthetic-2")):
            with self.assertRaises(PermissionError):
                page(R, Q, permit, cursor=token)

    def test_cursor(self):
        _, token = page(R, Q, PERMIT, 1)
        for r, q in ((replace(R, name="r2"), Q), (R, replace(Q, start=11))):
            with self.assertRaisesRegex(ValueError, "restart"):
                page(r, q, PERMIT, cursor=token)
        self.assertEqual(page(R, Q, PERMIT, cursor=token), (EXPECTED[1:], None))

    def test_outage_recovery(self):
        for source in ("archive", "recent"):
            with self.assertRaises(TimeoutError):
                page(replace(R, **{source: None}), Q, PERMIT)
        self.assertEqual(page(R, Q, PERMIT, 3)[0], EXPECTED)

    def test_empty_source(self):
        rows, token = page(replace(R, recent=()), Q, PERMIT)
        self.assertEqual((rows, token), (EXPECTED[1:2], None))

    def test_empty(self):
        self.assertEqual(page(R, replace(Q, start=11, stop=19), PERMIT), ([], None))

    def test_bounds(self):
        for size in (0, 51, True):
            with self.assertRaises(ValueError):
                page(R, Q, PERMIT, size)


if __name__ == "__main__":
    first, token = page(R, Q, PERMIT, 1)
    print(first, flush=True)
    print(*page(R, Q, PERMIT, cursor=token), flush=True)
    unittest.main(verbosity=2)
