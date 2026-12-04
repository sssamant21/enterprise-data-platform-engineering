import unittest
from capacity import calculate


class CapacityTests(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(calculate(50, 10, 2),
                         dict(recent=10, older_active=0, archive=40, online=10))

    def test_active_history(self):
        result = calculate(50, 10, 3, 0.1)
        self.assertAlmostEqual(result['online'], 18.5)
        self.assertAlmostEqual(result['archive'], 31.5)
        self.assertAlmostEqual(result['online'] + result['archive'], 50)

    def test_no_archival(self):
        self.assertEqual(calculate(50, 10, 10)['archive'], 0)
        self.assertEqual(calculate(50, 10, 2, 1)['archive'], 0)

    def test_invalid_input(self):
        for args in [(-1,10,2,0),(50,0,2,0),(50,10,11,0),
                     (50,10,2,1.1),(float('nan'),10,2,0),(50,10,-1,0)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                calculate(*args)
