import datetime as dt
import json
import unittest
from unittest.mock import patch
import collector as c


class DailyGuard(unittest.TestCase):
    def test_partial_and_complete(self):
        today = dt.date(2026, 12, 31)
        sets = [dict(key=k, go="2027-03-06", depart_from="2027-03-04",
                     depart_to="2027-03-06", trip_days=3) for k in ("A","B")]
        quote = dict(collected=str(today), set_id="A", provider="skyscanner",
                     depart="2027-03-06", price=100, booking=[{"site":"test"}],
                     **{"return":"2027-03-09"})
        hist = {"records":[quote, dict(quote,set_id="B",depart="2027-03-05")]}
        self.assertEqual(c.pending_routes(hist,today,sets), sets[1:])
        hist["records"].append(dict(quote,set_id="B"))
        self.assertFalse(c.pending_routes(hist,today,sets))
        self.assertEqual(c.pending_routes(hist,today+dt.timedelta(days=1),sets),sets)

    def test_quota(self):
        cfg = json.loads(c.ROUTES.read_text())
        hist = {"records":[], "usage":{"2026-12":250}}
        sets = [dict(s,key=c.set_key(s)) for s in cfg["sets"]]
        with patch.object(c,"serp") as api:
            c.collect_live(cfg,hist,dt.date(2026,12,31),"test",sets)
            api.assert_not_called()
