"""Synthetic monthly capacity scenarios. Rates in requests/s, storage in GiB."""
from fractions import Fraction as F
from math import ceil
import sys
import unittest


def model(growth, launch=0, months=6, life=3):
    if any(type(x) is not int or x < 0 for x in (growth, launch, months, life)):
        raise ValueError("expected nonnegative integers")
    if life < 1 or life > 3:
        raise ValueError("insufficient history or invalid retention")
    cohorts = [80, 90]  # months -2 and -1
    rows = []
    for m in range(months + 1):
        factor = F(100 + growth, 100) ** m
        extra = launch if m >= 3 else 0
        rate = 400 * factor + extra
        cohorts.append(100 * factor + F(extra, 4))
        retained = sum(cohorts[-life:])
        workers = ceil(rate / 120) + 1
        # Two copies, 25% index overhead and a 75% occupancy ceiling.
        blocks = ceil(retained * 2 * F(5, 4) / (500 * F(3, 4)))
        rows.append((m, rate, retained, workers, blocks))
    return rows


def trigger(rows, column, installed, lead):
    for row in rows:
        if row[column] > installed:
            return row[0], row[0] - lead
    return None


def backtest(series, growth, horizon):
    if not 1 <= horizon < len(series):
        raise ValueError("need held-out observations")
    factor = F(100 + growth, 100) ** horizon
    errors = [actual - origin * factor
              for origin, actual in zip(series, series[horizon:])]
    return sum(map(abs, errors)) / len(errors), max(0, max(errors))


HISTORY = [250, 275, 300, 330, 365, 400]


class Capacity(unittest.TestCase):
    def test_start(self):
        self.assertEqual(model(10)[0], (0, 400, 270, 5, 2))

    def test_expiry(self):
        self.assertEqual([row[2] for row in model(0)[:4]], [270, 290, 300, 300])
        self.assertEqual(model(0, life=1)[0][2], 100)

    def test_threshold(self):
        self.assertEqual(model(0, 80)[3][3], 5)
        self.assertEqual(model(0, 81)[3][3], 6)

    def test_launch(self):
        base, high = model(10), model(10, 120)
        self.assertEqual(base[:3], high[:3])
        self.assertEqual([h[2] - b[2] for b, h in zip(base[3:], high[3:])],
                         [30, 60, 90, 90])

    def test_lead(self):
        self.assertEqual(trigger(model(10), 3, 5, 2), (2, 0))
        self.assertEqual(trigger(model(10), 3, 5, 3), (2, -1))
        self.assertIsNone(trigger(model(0), 3, 5, 2))

    def test_invalid(self):
        for args in ((-1,), (10, 0, 6, 4), (10, 0, 6, 0), (True,)):
            with self.assertRaises(ValueError):
                model(*args)
        with self.assertRaises(ValueError):
            backtest(HISTORY, 10, 6)

    def test_backtest(self):
        self.assertEqual(backtest([100, 110, 125], 10, 2), (4, 4))
        self.assertEqual(backtest([100, 110, 120], 10, 2), (1, 0))

    def test_minimality(self):
        for growth in range(21):
            for m, rate, retained, workers, blocks in model(growth, 120):
                self.assertLess((workers - 2) * 120, rate)
                self.assertLessEqual(rate, (workers - 1) * 120)
                self.assertLess((blocks - 1) * 375, retained * F(5, 2))
                self.assertLessEqual(retained * F(5, 2), blocks * 375)


if __name__ == "__main__":
    print(sys.version.split()[0])
    for g in (0, 10):
        print("growth, MAE, worst underforecast", g, *backtest(HISTORY, g, 2))
    for label, launch in (("base", 0), ("launch", 120)):
        rows = model(10, launch)
        print(label, "month rate retained workers blocks")
        for m, rate, retained, workers, blocks in rows:
            print(m, round(float(rate), 2), round(float(retained), 2), workers, blocks)
        print("breach, start", trigger(rows, 3, 5, 2), trigger(rows, 4, 3, 1))
    sys.stdout.flush()
    unittest.main(verbosity=2)
