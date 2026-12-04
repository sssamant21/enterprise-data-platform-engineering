"""Size a plant's store-and-forward buffer, using whole MiB and seconds."""
from dataclasses import dataclass
import unittest


@dataclass(frozen=True)
class Estimate:
    required_mib: int
    headroom_mib: int
    drain_seconds: int | None


def estimate(ingest_mib_s, outage_s, forward_mib_s, usable_mib):
    values = (ingest_mib_s, outage_s, forward_mib_s, usable_mib)
    if any(type(value) is not int or value < 0 for value in values):
        raise ValueError("rates, duration and usable space must be nonnegative integers")
    backlog = ingest_mib_s * outage_s
    spare = forward_mib_s - ingest_mib_s
    if backlog == 0:
        drain = 0
    elif spare <= 0:
        drain = None
    else:
        drain = (backlog + spare - 1) // spare
    return Estimate(backlog, usable_mib - backlog, drain)


class BufferTests(unittest.TestCase):
    def test_planned_outage(self):
        self.assertEqual(estimate(4, 900, 10, 4096), Estimate(3600, 496, 600))

    def test_capacity_boundary(self):
        self.assertEqual(estimate(4, 900, 10, 3600).headroom_mib, 0)
        self.assertEqual(estimate(4, 901, 10, 3600).headroom_mib, -4)

    def test_no_spare_throughput(self):
        for rate in (3, 4):
            self.assertIsNone(estimate(4, 900, rate, 4096).drain_seconds)

    def test_no_backlog(self):
        self.assertEqual(estimate(4, 0, 0, 100).drain_seconds, 0)

    def test_round_up(self):
        self.assertEqual(estimate(1, 5, 3, 10).drain_seconds, 3)

    def test_invalid_input(self):
        for value in (-1, 1.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                estimate(4, value, 10, 4096)


if __name__ == "__main__":
    for rate in (10, 4):
        print(f"Forwarding {rate} MiB/s:", estimate(4, 900, rate, 4096))
