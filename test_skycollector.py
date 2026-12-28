import datetime as dt
import unittest
import collector as c
import skycollector as sky

D=dt.date(2027,3,6); R=dt.date(2027,3,9); TODAY=dt.date(2026,12,28)
S={"name":"Osaka","origin":"ICN","destination":"KIX","go":str(D),"depart_from":"2027-03-04",
   "depart_to":str(D),"trip_days":3,"out_time":[9,13],"ret_time":[11,19],"adults":1,"travel_class":1}
S["key"]=c.set_key(S)

def leg(a,b,date,h):
    dep={"id":a,"time":f"{date} {h:02}:00"}; arr={"id":b,"time":f"{date} {h:02}:55"}
    return {"departure_airport":dep,"arrival_airport":arr,"duration":55,
            "flights":[{"departure_airport":dep,"arrival_airport":arr,"airline":"Test","flight_number":"TT1","duration":55}]}
def option(p,url="https://www.skyscanner.com/transport_deeplink/test"):
    return {"agent":"Test seller","price":p,"link":url}
def it(p,ret=R,out=D,h=10,rh=14):
    return {"legs":[leg("ICN","KIX",out,h),leg("KIX","ICN",ret,rh)],"booking_options":[option(p)]}

class Tests(unittest.TestCase):
    def test_cheapest_complete_exact_roundtrip(self):
        data={"search_parameters":{"currency":"KRW"},"itineraries":[it(1,ret=dt.date(2027,3,8)),it(2,h=13),it(3,rh=20),it(200000),it(190000)]}
        got=sky.best_quote(data,S,D,R,(9,13),(11,19))
        self.assertEqual(got[0],190000)
        self.assertEqual(got[2][0]["site"],"Test seller")
    def test_reject_missing_booking_or_link(self):
        i=it(1); i["booking_options"]=[option(1,"")]
        self.assertIsNone(sky.best_quote({"search_parameters":{"currency":"KRW"},"itineraries":[i]},S,D,R,None,None))
    def test_city_id_not_airport(self):
        self.assertEqual(sky.resolve_airport({"suggestions":[{"type":"city","code":"KIX","id":"111"},{"type":"airport","code":"KIX","id":"222"}]},"KIX"),"222")
    def test_quota_and_primary_priority(self):
        cfg={"settings":{"monthly_quota":250,"provider":"skyscanner","dates_per_set":1},"sets":[S]}
        hist={"usage":{"2026-12":246},"records":[],"skyscanner_airports":{"ICN":"1","KIX":"2"}}
        called=[]
        def request(params,key):
            called.append(params)
            self.assertEqual(params["outbound_date"],str(D))
            return {"search_parameters":{"currency":"KRW"},"itineraries":[it(200000)]}
        sky.collect(cfg,hist,TODAY,"fake",[S],request,c.primary_day,c.pick_dates,c.return_date,c.window,c.itinerary)
        self.assertEqual(len(called),1)
        self.assertEqual(hist["usage"]["2026-12"],247)
        self.assertEqual(hist["records"][0]["booking"][0]["price"],200000)
        self.assertEqual(hist["records"][0]["provider"],"skyscanner")
        self.assertEqual(hist["records"][0]["depart"],str(D))
        self.assertEqual(hist["records"][0]["return"],str(R))
    def test_march_6_no_other_date_when_failed(self):
        cfg={"settings":{"monthly_quota":250,"provider":"skyscanner","dates_per_set":0},"sets":[S]}
        hist={"usage":{"2026-12":246},"records":[],"skyscanner_airports":{"ICN":"1","KIX":"2"}}
        sky.collect(cfg,hist,TODAY,"fake",[S],lambda p,k:{"search_parameters":{"currency":"KRW"},"itineraries":[it(1,out=dt.date(2027,3,5))]},c.primary_day,c.pick_dates,c.return_date,c.window,c.itinerary)
        self.assertFalse(hist["records"])
        self.assertEqual(hist["usage"]["2026-12"],247)

if __name__=="__main__": unittest.main()
