import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from risk import TrailingEquity


class TestTrailingEquity(unittest.TestCase):
    def test_open_peak_then_loss(self):
        ledger = TrailingEquity()
        self.assertTrue(ledger.mark(5_070_000))
        self.assertTrue(ledger.mark(4_985_000))
        self.assertEqual(ledger.max_drawdown_cents, 85_000)
        self.assertEqual(ledger.floor_cents, 4_870_000)
        self.assertEqual(ledger.remaining_cents, 115_000)

    def test_exact_floor_terminal(self):
        ledger = TrailingEquity()
        self.assertTrue(ledger.mark(5_100_000))
        self.assertFalse(ledger.mark(4_900_000))
        self.assertTrue(ledger.breached)
        with self.assertRaises(RuntimeError):
            ledger.mark(5_200_000)

    def test_peak_never_falls(self):
        ledger = TrailingEquity()
        ledger.mark(5_050_000)
        ledger.mark(4_950_000)
        ledger.mark(5_020_000)
        self.assertEqual(ledger.high_cents, 5_050_000)
        self.assertEqual(ledger.max_drawdown_cents, 100_000)

    def test_integer_cents(self):
        with self.assertRaises(TypeError):
            TrailingEquity().mark(5_000_000.0)


if __name__ == "__main__":
    unittest.main()
