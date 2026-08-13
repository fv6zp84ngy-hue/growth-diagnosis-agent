import unittest
from decimal import Decimal

from growth_diagnosis.aggregation import ratio, sum_decimal


class AggregationTests(unittest.TestCase):
    def test_ratio_uses_aggregate_numerator_and_denominator(self) -> None:
        numerator = sum_decimal([1, 1])
        denominator = sum_decimal([2, 8])
        value, reason = ratio(numerator, denominator)
        self.assertEqual(value, Decimal("0.2"))
        self.assertIsNone(reason)

    def test_invalid_decimal_is_null(self) -> None:
        self.assertIsNone(sum_decimal(["10", "bad"]))


if __name__ == "__main__":
    unittest.main()
