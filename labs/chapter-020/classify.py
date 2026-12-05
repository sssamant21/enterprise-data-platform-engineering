"""Evaluate declared access paths for a synthetic inspection service."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Dataset:
    name: str
    operations: frozenset
    fields: frozenset
    audiences: frozenset
    authority: bool
    max_lag_s: int | None


@dataclass(frozen=True)
class Work:
    operation: str
    fields: frozenset
    audience: str
    max_age_s: int


def evaluate(dataset, work):
    reasons = []
    if type(work.max_age_s) is not int or work.max_age_s < 0:
        raise ValueError("invalid freshness requirement")
    if dataset.max_lag_s is not None and (
            type(dataset.max_lag_s) is not int or dataset.max_lag_s < 0):
        raise ValueError("invalid lag bound")
    if work.operation not in dataset.operations:
        reasons.append("operation")
    if work.operation == "release" and not dataset.authority:
        reasons.append("authority")
    if not work.fields <= dataset.fields:
        reasons.append("fields")
    if work.audience not in dataset.audiences:
        reasons.append("audience")
    if dataset.max_lag_s is None or dataset.max_lag_s > work.max_age_s:
        reasons.append("freshness")
    return reasons


def members(*values):
    return frozenset(values)


LEDGER = Dataset("release ledger", members("release", "lookup"), members("lot", "status"),
                 members("quality"), True, 0)
BOARD = Dataset("loading board", members("lookup"), members("lot", "status"),
                members("dispatch", "quality"), False, 15)
ROLLUP = Dataset("daily summary", members("aggregate"), members("day", "count"),
                 members("planning"), False, 86400)
RELEASE = Work("release", members("lot", "status"), "quality", 0)
LOOKUP = Work("lookup", members("lot", "status"), "dispatch", 15)
PLAN = Work("aggregate", members("day", "count"), "planning", 86400)


class ClassificationTests(unittest.TestCase):
    def test_baseline(self):
        for work, expected in [(RELEASE, LEDGER), (LOOKUP, BOARD), (PLAN, ROLLUP)]:
            self.assertEqual([d for d in (LEDGER, BOARD, ROLLUP) if not evaluate(d, work)], [expected])

    def test_fast_copy_cannot_authorize(self):
        fast = replace(BOARD, operations=members("release"), max_lag_s=0)
        self.assertEqual(evaluate(fast, RELEASE), ["authority"])

    def test_missing_and_excess_lag(self):
        for bound in (None, 16):
            self.assertEqual(evaluate(replace(BOARD, max_lag_s=bound), LOOKUP), ["freshness"])

    def test_restricted_field(self):
        self.assertEqual(evaluate(BOARD, replace(LOOKUP, fields=members("note"))), ["fields"])

    def test_wrong_audience(self):
        self.assertEqual(evaluate(LEDGER, replace(RELEASE, audience="dispatch")), ["audience"])

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            evaluate(BOARD, replace(LOOKUP, max_age_s=-1))


if __name__ == "__main__":
    for work in (RELEASE, LOOKUP, PLAN):
        eligible = [d.name for d in (LEDGER, BOARD, ROLLUP) if not evaluate(d, work)]
        print(work.operation, "->", eligible)
