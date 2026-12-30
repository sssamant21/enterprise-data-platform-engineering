"""Synthetic delegated export decisions. No credentials or identity services."""
from dataclasses import dataclass, replace
from itertools import product
import sys
import unittest


@dataclass(frozen=True)
class Principal:
    issuer: str
    subject: str


@dataclass(frozen=True)
class Job:
    requester: Principal
    actor: Principal
    tenant: str
    report: str
    destination: str
    grant_id: str
    start: int
    stop: int


USER = Principal("staff", "17")
WORKER = Principal("jobs", "exporter")
JOB = Job(USER, WORKER, "A", "daily", "inbox-A", "g1", 10, 40)


def decide(job, actor, now, grants, routes):
    """All inputs are trusted internal records. None represents missing context."""
    if actor is None:
        return "no_identity"
    if actor != job.actor:
        return "deny_actor"
    if not job.start <= now < job.stop:
        return "expired_or_early"
    if grants is None or routes is None:
        return "hold"
    key = (job.requester, job.tenant, job.report, "export")
    if not job.grant_id or grants.get(key) != job.grant_id:
        return "deny_grant"
    if (actor, job.tenant, job.destination, "deliver") not in routes:
        return "deny_route"
    return "permit"


GRANTS = {(USER, "A", "daily", "export"): "g1"}
ROUTES = {(WORKER, "A", "inbox-A", "deliver")}


def check(job=JOB, actor=WORKER, now=15, grants=GRANTS, routes=ROUTES):
    return decide(job, actor, now, grants, routes)


class Delegation(unittest.TestCase):
    def test_window(self):
        self.assertEqual([check(now=t) for t in (9, 10, 39, 40)],
                         ["expired_or_early", "permit", "permit", "expired_or_early"])

    def test_issuer_scope(self):
        other = Principal("partner", "17")
        self.assertEqual(check(replace(JOB, requester=other)), "deny_grant")

    def test_actor(self):
        self.assertEqual(check(actor=None), "no_identity")
        self.assertEqual(check(actor=USER), "deny_actor")

    def test_scope(self):
        self.assertEqual(check(replace(JOB, tenant="B")), "deny_grant")
        self.assertEqual(check(replace(JOB, report="annual")), "deny_grant")
        self.assertEqual(check(replace(JOB, destination="inbox-B")), "deny_route")

    def test_regrant(self):
        current = dict.fromkeys(GRANTS, "g2")
        self.assertEqual(check(grants={}), "deny_grant")
        self.assertEqual(check(grants=current), "deny_grant")
        self.assertEqual(check(replace(JOB, grant_id="g2"), grants=current), "permit")

    def test_outage(self):
        self.assertEqual(check(grants=None), "hold")
        self.assertEqual(check(routes=None), "hold")
        self.assertEqual(check(now=39), "permit")
        self.assertEqual(check(now=40), "expired_or_early")

    def test_delivery_recheck(self):
        self.assertEqual(check(now=12), "permit")
        self.assertEqual(check(now=13, routes=set()), "deny_route")

    def test_matrix(self):
        allowed = 0
        for actor, now, grants, routes in product(
                (None, USER, WORKER), (9, 10, 39, 40),
                (None, {}, GRANTS), (None, set(), ROUTES)):
            actual = check(actor=actor, now=now, grants=grants, routes=routes)
            expected = actor == WORKER and now in (10, 39) and bool(grants) and bool(routes)
            self.assertEqual(actual == "permit", expected)
            allowed += actual == "permit"
        self.assertEqual(allowed, 2)


if __name__ == "__main__":
    print(sys.version.split()[0])
    current = dict.fromkeys(GRANTS, "g2")
    print("original", check())
    print("unavailable", check(grants=None))
    print("revoked", check(grants={}))
    print("old job after regrant", check(grants=current))
    print("new approval", check(replace(JOB, grant_id="g2"), grants=current))
    sys.stdout.flush()
    unittest.main(verbosity=2)
