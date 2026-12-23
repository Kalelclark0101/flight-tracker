"""Regression tests; no network requests or notification delivery."""
import datetime as dt
import unittest
from unittest.mock import patch

import collector


class FareComparisonTests(unittest.TestCase):
    def test_same_itinerary_only(self):
        def record(collected, depart, returning, price, **kw):
            return dict(set_id="FUK", collected=collected, depart=depart,
                        **{"return": returning}, price=price, airline="example", **kw)
        records = [
            record("2026-12-20", "2027-03-06", "2027-03-09", 365948),
            record("2026-12-22", "2027-03-05", "2027-03-08", 425700),
            record("2026-12-22", "2027-03-06", "2027-03-10", 200000),
            record("2026-12-22", "2027-03-06", "2027-03-09", 150000, source="google"),
            record("2026-12-23", "2027-03-06", "2027-03-09", 383700),
        ]
        with patch.object(collector, "worker", return_value={}) as send:
            collector.send_prices({"records": records}, dt.date(2026, 12, 23))
        args = send.call_args.args
        self.assertEqual(args[:2], ("POST", "/internal/notify"))
        fare = args[2]["prices"]["FUK"]
        self.assertEqual(fare["price"] - fare["prev"], 17752)
        self.assertEqual(fare["prev_collected"], "2026-12-20")
        self.assertEqual(fare["return"], "2027-03-09")

    def test_new_itinerary_and_one_way(self):
        rows = [
            dict(set_id="one", collected="2026-12-22", depart="2027-03-06",
                 price=100000, airline="example"),
            dict(set_id="one", collected="2026-12-23", depart="2027-03-06",
                 price=110000, airline="example", **{"return": None}),
            dict(set_id="new", collected="2026-12-23", depart="2027-03-05",
                 price=200000, airline="example", **{"return": "2027-03-08"}),
        ]
        with patch.object(collector, "worker", return_value={}) as send:
            collector.send_prices({"records": rows}, dt.date(2026, 12, 23))
        prices = send.call_args.args[2]["prices"]
        self.assertEqual(prices["one"]["prev"], 100000)
        self.assertNotIn("prev", prices["new"])
        self.assertNotIn("prev_collected", prices["new"])


if __name__ == "__main__":
    unittest.main()
