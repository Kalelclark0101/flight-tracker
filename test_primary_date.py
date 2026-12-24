import datetime as dt
import unittest
from unittest.mock import patch
import collector

TODAY = dt.date(2026, 12, 25)
SET = dict(key="route", name="Osaka", go="2027-03-06", depart_from="2027-03-04",
           depart_to="2027-03-06", trip_days=3)

class PrimaryDateTests(unittest.TestCase):
    def test_main_never_rotates(self):
        for n in range(7):
            dates = collector.pick_dates(SET, 1, TODAY + dt.timedelta(days=n))
            self.assertEqual(dates[0], dt.date(2027, 3, 6))
            self.assertEqual(len(dates), 2)
            self.assertNotEqual(dates[1], dates[0])
        self.assertIsNone(collector.primary_day(dict(SET, go=None)))
    def test_alert_ignores_cheaper_alternatives(self):
        def rec(day, depart, ret, price):
            return dict(set_id="route", collected=day, depart=depart, price=price, airline="x", **{"return":ret})
        history = {"records":[rec("2026-12-25","2027-03-05","2027-03-08",100),
                              rec("2026-12-25","2027-03-06","2027-03-09",200),
                              rec("2026-12-23","2027-03-06","2027-03-09",300)]}
        with patch.object(collector,"worker",return_value={}) as send:
            collector.send_prices(history,TODAY,[SET])
        prices=send.call_args.args[2]["prices"]
        self.assertEqual(prices["route"]["price"],200)
        self.assertEqual(prices["route|2027-03-06"]["prev"],300)
    def test_primary_before_comparisons_and_booking(self):
        calls=[]
        settings={"dates_per_set":1,"monthly_quota":250}
        hist={"records":[],"usage":{}}
        def fake_serp(params,key):
            calls.append(("fare",params["outbound_date"]))
            return {"best_flights":[{"price":100}], "search_metadata": {}}
        with patch.object(collector,"budget_sets",return_value=([SET],3)), patch.object(collector,"booking_today",return_value=True), patch.object(collector,"base_params",side_effect=lambda s,settings,d:{"outbound_date":d.isoformat()}), patch.object(collector,"serp",side_effect=fake_serp),patch.object(collector,"cheapest",return_value={"price":100}),patch.object(collector,"airline_of",return_value="x"),patch.object(collector,"itinerary",return_value={}),patch.object(collector,"fetch_booking",side_effect=lambda params,*args:(calls.append(("booking",params["outbound_date"])) or ([],None,None,""))):
            collector.collect_live({"settings":settings},hist,TODAY,"x",[SET])
        self.assertEqual(calls[0],("fare","2027-03-06"))
        self.assertEqual(calls[1],("booking","2027-03-06"))
        self.assertNotEqual(calls[2][1],"2027-03-06")
        self.assertEqual(len(hist["records"]),2)

if __name__ == "__main__":
    unittest.main()
