import datetime as dt
import unittest
from unittest.mock import patch
import collector

class BookingPriceTests(unittest.TestCase):
    def record(self, date, price, booking=None):
        return dict(set_id="route", collected=date, depart="2027-03-06",
                    price=price, airline="x", booking=booking or [], **{"return":"2027-03-09"})
    def test_site_quote_and_search_quote_are_separate(self):
        today = self.record("2026-12-25",346800,[dict(site="Booking.com",price=318049),dict(site="Agoda",price=318762)])
        old_search = self.record("2026-12-23",334800)
        old_booking = self.record("2026-12-20",340000,[dict(site="Other",price=325000)])
        hist={"records":[today,old_search,old_booking]}
        sets=[dict(key="route",go="2027-03-06",depart_from="2027-03-04",depart_to="2027-03-06")]
        with patch.object(collector,"worker",return_value={}) as send:
            collector.send_prices(hist,dt.date(2026,12,25),sets)
        fare=send.call_args.args[2]["prices"]["route"]
        self.assertEqual(fare["price"],318049)
        self.assertEqual(fare["google_price"],346800)
        self.assertEqual(fare["site"],"Booking.com")
        self.assertEqual(fare["prev"],325000)
        self.assertEqual(fare["prev_collected"],"2026-12-20")
        self.assertEqual(today["price"],346800)
    def test_incomplete_round_trip_option_is_excluded(self):
        r=self.record("2026-12-25",346800,[dict(site="A",price=100000,separate=True,links=[{}])])
        self.assertEqual(collector.display_price(r),(346800,"google",None))
    def test_no_site_quote_is_explicitly_google(self):
        self.assertEqual(collector.display_price(self.record("2026-12-25",346800)),(346800,"google",None))

    def test_google_fallback_uses_last_saved_google_search_even_with_booking(self):
        records=[self.record("2026-12-26",330000),self.record("2026-12-25",346800,[dict(site="Booking.com",price=318049)]),self.record("2026-12-23",334800)]
        sets=[dict(key="route",go="2027-03-06",depart_from="2027-03-04",depart_to="2027-03-06")]
        with patch.object(collector,"worker",return_value={}) as send:
            collector.send_prices({"records":records},dt.date(2026,12,26),sets)
        fare=send.call_args.args[2]["prices"]["route"]
        self.assertEqual(fare["price_kind"],"google")
        self.assertEqual(fare["prev"],346800)
        self.assertEqual(fare["prev_collected"],"2026-12-25")
