"""Skyscanner route search: one call returns complete itineraries and seller quotes."""
import datetime as dt
import math
from urllib.parse import urlparse


def valid_price(p):
    return isinstance(p, (int, float)) and not isinstance(p, bool) and math.isfinite(p) and p > 0


def valid_url(url):
    if not isinstance(url, str):
        return False
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.hostname)


def resolve_airport(data, code):
    # Never silently substitute another airport or a city; selected IATA is exact.
    return next((str(x["id"]) for x in data.get("suggestions", [])
                 if x.get("type") == "airport" and x.get("code", "").upper() == code.upper()
                 and str(x.get("id", "")).isdigit()), None)


def leg_matches(leg, origin, destination, day, window):
    dep, arr = leg.get("departure_airport") or {}, leg.get("arrival_airport") or {}
    if dep.get("id") != origin or arr.get("id") != destination or not leg.get("flights"):
        return False
    try:
        tm = dt.datetime.fromisoformat(dep.get("time", "").replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return False
    if tm.date() != day:
        return False
    # Treat configured end as exclusive, matching Google outbound_times filter.
    if window and not (window[0] <= tm.hour < window[1]):
        return False
    # Require first/last flight segment to match the itinerary endpoints.
    flights = leg["flights"]
    return ((flights[0].get("departure_airport") or {}).get("id") == origin
            and (flights[-1].get("arrival_airport") or {}).get("id") == destination)


def sellers(it, roundtrip):
    out = []
    for b in it.get("booking_options") or []:
        if b.get("tickets"):
            # Multiple tickets may cover multiple connections, not necessarily two directions.
            # Keep only complete options with all links and prices.
            tickets = b["tickets"]
            if not isinstance(tickets, list) or len(tickets) < (2 if roundtrip else 1):
                continue
            if any(not valid_price(t.get("price")) or not valid_url(t.get("link")) or not t.get("agent") for t in tickets):
                continue
            total = sum(t["price"] for t in tickets)
            if valid_price(b.get("price")) and abs(b["price"] - total) > 1:
                continue
            out.append({"site": " / ".join(t["agent"] for t in tickets), "price": round(total),
                        "airline_direct": all(t.get("airline") for t in tickets), "separate": True,
                        "links": [{"url": t["link"], "post": ""} for t in tickets]})
        elif valid_price(b.get("price")) and valid_url(b.get("link")) and b.get("agent"):
            out.append({"site": b["agent"], "price": round(b["price"]),
                        "airline_direct": bool(b.get("airline")), "separate": False,
                        "links": [{"url": b["link"], "post": ""}]})
    return sorted(out, key=lambda b: b["price"])


def best_quote(data, s, depart, ret, out_w, ret_w):
    matches = []
    params = data.get("search_parameters") or {}
    if params.get("currency") != "KRW":
        raise ValueError("KRW currency not confirmed")
    for it in data.get("itineraries") or []:
        legs = it.get("legs") or []
        if len(legs) != (2 if ret else 1):
            continue
        if not leg_matches(legs[0], s["origin"], s["destination"], depart, out_w):
            continue
        if ret and not leg_matches(legs[1], s["destination"], s["origin"], ret, ret_w):
            continue
        options = sellers(it, bool(ret))
        if options:
            matches.append((options[0]["price"], it, options))
    return min(matches, key=lambda m: m[0]) if matches else None


def collect(cfg, hist, today, key, sets, request, primary_day, pick_dates, return_date, window, itinerary):
    settings = cfg["settings"]
    month = today.strftime("%Y-%m")
    usage = hist.setdefault("usage", {})
    next_month = (today.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    # All calls (including errors and newly resolved airports) count conservatively.
    allow = max(0, (int(settings.get("monthly_quota", 250)) - usage.get(month, 0)) // (next_month - today).days)
    calls = 0
    cache = hist.setdefault("skyscanner_airports", {})
    defaults = {(s["key"], primary_day(s)) for s in sets[:len(cfg["sets"])]}
    # all_sets() returns configured sets first. Main dates are always before flexibility.
    valid = [s for s in sets if primary_day(s) and dt.date.fromisoformat(primary_day(s)) > today]
    last = {}
    for r in hist.get("records", []):
        k = (r["set_id"], r["depart"])
        if not r.get("sample") and r.get("source") != "google":
            last[k] = max(last.get(k, ""), r["collected"])
    def call(params):
        nonlocal calls
        if calls >= allow:
            raise RuntimeError("daily quota reached")
        calls += 1
        return request(params, key)
    def airport(code):
        if code not in cache:
            data = call({"engine": "skyscanner_autocomplete", "q": code, "type": "flights", "gl": "kr", "hl": "ko-KR"})
            found = resolve_airport(data, code)
            if not found:
                raise ValueError("exact airport not found")
            cache[code] = found
        return cache[code]
    def fetch(s, depart):
        missing = len({s["origin"], s["destination"]} - cache.keys())
        if calls + missing + 1 > allow:
            print(f"  - {s['name']} {depart}: quota reserved")
            return
        try:
            ret = return_date(s, depart)
            params = {"engine": "skyscanner_flights", "departure_id": airport(s["origin"]),
                      "arrival_id": airport(s["destination"]), "outbound_date": depart.isoformat(),
                      "adults": int(s.get("adults") or 1), "travel_class": int(s.get("travel_class") or 1),
                      "gl": "kr", "hl": "ko-KR", "currency": "KRW", "sort_by": "cheapest", "no_cache": "true"}
            if ret:
                params["return_date"] = ret.isoformat()
            data = call(params)
            found = best_quote(data, s, depart, ret, window(s.get("out_time")), window(s.get("ret_time")) if ret else None)
            if not found:
                print(f"  - {s['name']} {depart}: no valid exact-date/time seller quote")
                return
            price, it, opts = found
            legs = it["legs"]
            out_it, ret_it = itinerary(dict(legs[0], total_duration=legs[0].get("duration"))), itinerary(dict(legs[1], total_duration=legs[1].get("duration"))) if ret else None
            if not out_it or (ret and not ret_it):
                return
            names = list(dict.fromkeys(f.get("airline") for leg in legs for f in leg.get("flights", []) if f.get("airline")))
            rec = {"collected": today.isoformat(), "set_id": s["key"], "depart": depart.isoformat(),
                   "return": ret.isoformat() if ret else None, "price": price, "provider": "skyscanner",
                   "airline": ", ".join(names), "stops": max(0, max(len(l.get("flights", [])) - 1 for l in legs)),
                   "price_level": None, "typical_range": None, "google_url": "",
                   "search_url": (data.get("search_metadata") or {}).get("skyscanner_flights_url", ""),
                   "out": out_it, "ret": ret_it, "booking": opts}
            hist["records"][:] = [r for r in hist["records"] if not (
                r["collected"] == rec["collected"] and r["set_id"] == rec["set_id"]
                and r["depart"] == rec["depart"] and (r.get("return") or None) == rec["return"] and not r.get("source"))]
            hist["records"].append(rec)
            print(f"  + {s['name']} {depart} ~ {ret}: {price:,} ({opts[0]['site']}) [{len(opts)} sellers, {len(data.get('itineraries') or [])} returned itineraries]")
        except Exception as e:
            # Never print request URL, API key, or vendor links into logs.
            print(f"  ! {s['name']} {depart}: {type(e).__name__}" + (f" HTTP {e.code}" if hasattr(e, "code") else ""))
    ordered = sorted(valid, key=lambda s: ((s["key"], primary_day(s)) not in defaults, last.get((s["key"], primary_day(s)), "")))
    queued = []
    for s in ordered:
        dates = pick_dates(s, settings.get("dates_per_set", 1), today)
        if dates:
            fetch(s, dates[0])
            queued += [(s, d) for d in dates[1:]]
    for s, depart in sorted(queued, key=lambda x: last.get((x[0]["key"], x[1].isoformat()), "")):
        fetch(s, depart)
    usage[month] = usage.get(month, 0) + calls
    print(f"API calls maximum {calls}, monthly {usage[month]}/{settings.get('monthly_quota', 250)}")
