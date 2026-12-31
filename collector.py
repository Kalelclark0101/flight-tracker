#!/usr/bin/env python3
"""항공권 가격 수집기.

사용법:
  python collector.py --sample      # API 키 없이 샘플 데이터 생성 (화면 확인용)
  python collector.py               # SerpApi로 실제 가격 수집 (SERPAPI_KEY 환경변수 필요)
  python collector.py --dry-run     # 오늘 조회할 목록과 예상 호출 수만 출력

결과는 data/history.json (원본)과 data/history.js (웹 화면용)에 누적 저장됩니다.
"""
import argparse
import datetime as dt
import json
import math
import os
import random
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROUTES = ROOT / "routes.json"
HISTORY = ROOT / "data" / "history.json"
HISTORY_JS = ROOT / "data" / "history.js"
ALERT = ROOT / "alert.md"          # 목표가 알림 내용 (GitHub Actions가 이슈로 올림, 저장소에는 커밋하지 않음)
CLASSES = {1: "이코노미", 2: "프리미엄 이코노미", 3: "비즈니스", 4: "퍼스트"}
API = "https://serpapi.com/search.json"
WORKER = os.environ.get("WORKER_URL", "https://flight-tracker.kalel-flights.workers.dev")
FIELDS = ["origin", "destination", "depart_from", "depart_to", "trip_days", "travel_class", "adults"]


def set_key(s):
    """같은 노선·날짜·좌석·인원이면 같은 세트. 앱·서버와 같은 규칙."""
    s = dict(s, depart_to=s.get("depart_to") or s["depart_from"],
             trip_days=int(s.get("trip_days") or 0), travel_class=int(s.get("travel_class") or 1),
             adults=int(s.get("adults") or 1))
    return "-".join(str(s[f]) for f in FIELDS) + time_suffix(s)


def window(w):
    """[시작시, 끝시] (예: [9, 13] = 9시~13시 출발). 없거나 잘못되면 None."""
    try:
        a, b = int(w[0]), int(w[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    return (a, b) if 0 <= a < b <= 24 and (a, b) != (0, 24) else None


def time_suffix(s):
    """출발 시간대가 있으면 세트 구분에 넣는다 (같은 노선이라도 시간대가 다르면 다른 세트)."""
    o, r = window(s.get("out_time")), window(s.get("ret_time")) if int(s.get("trip_days") or 0) else None
    return (f"-o{o[0]}.{o[1]}" if o else "") + (f"-r{r[0]}.{r[1]}" if r else "")


# ---------------------------------------------------------------- 서버(Cloudflare Worker)와 주고받기

def github_oidc():
    """GitHub Actions 안에서만: GitHub이 서명한 토큰으로 서버에 이 저장소임을 증명한다."""
    url, tok = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL"), os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not tok:
        return None
    req = urllib.request.Request(url + "&audience=flight-tracker", headers={"Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["value"]


def worker(method, path, body=None):
    tok = github_oidc()
    if not tok:
        raise RuntimeError("GitHub Actions 밖에서는 서버의 세트 목록을 받을 수 없어요")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(WORKER + path, data=data, method=method, headers={
        "Authorization": "Bearer " + tok, "Content-Type": "application/json", "User-Agent": "flight-tracker-collector"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


DEVICES = {}
KST = dt.timezone(dt.timedelta(hours=9))


def kst_now():
    return dt.datetime.now(KST)


def month_plan(sets, settings):
    """모두의 세트(중복 없이) 기준 한 달 예상 조회 횟수. 앱의 '이번 달 사용량' 칸에 보여 준다."""
    per = max(1, int(settings.get("dates_per_set", 1)))
    comparisons = sum(min(per, max(0, (parse_date(s["depart_to"]) - parse_date(s["depart_from"])).days)) for s in sets)
    every = max(1, int(settings.get("booking_every_days", 1)))
    booking = 0 if settings.get("provider") == "skyscanner" else (sum(2 if int(s.get("trip_days") or 0) > 0 else 1 for s in sets) / every if settings.get("fetch_booking") else 0)
    return {"sets": len(sets), "month": round((len(sets) + comparisons + booking) * 30),
            "devices": DEVICES.get("devices"), "idle": DEVICES.get("idle", 0)}


def all_sets(cfg):
    """기본 세트(routes.json) + 모든 사람의 세트를 합쳐 중복 없이."""
    out = {}
    for s in cfg["sets"]:
        out[(set_key(s), primary_day(s))] = dict(s, key=set_key(s))
    try:
        res = worker("GET", "/internal/sets")
        DEVICES.update(devices=res.get("devices"), idle=res.get("idle", 0))
        for s in res["sets"]:
            if not s.get("go") and s["depart_from"] != s["depart_to"]:
                # 구버전 Worker가 가는 날을 전달하지 않으면 추정하지 않는다.
                if any(k[0] == s["key"] for k in out):
                    continue
                print(f"  ! 가는 날 미확인: {s['key']} — Worker 업데이트 필요")
                continue
            out.setdefault((s["key"], primary_day(s)), dict(s, name=s["key"]))
        print(f"세트 {len(out)}개 (친구들 세트 포함) · 기기 {res.get('devices', '?')}대"
              + (f", 30일 넘게 안 연 기기 {res['idle']}대는 뺌" if res.get("idle") else ""))
    except Exception as e:  # noqa: BLE001
        print(f"  ! 서버에서 세트를 못 받아 기본 세트만 모아요: {e}")
    return list(out.values())


def budget_sets(sets, settings, hist, today):
    """SerpApi 월 한도를 넘지 않게: 오늘 쓸 수 있는 만큼만, 오래 안 모은 세트부터."""
    month = today.strftime("%Y-%m")
    used = hist.get("usage", {}).get(month, 0)
    quota = settings.get("monthly_quota", 250)
    next_month = (today.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    days_left = (next_month - today).days
    allow = max(0, (quota - used) // days_left)
    sets = [s for s in sets if primary_day(s) and parse_date(primary_day(s)) > today]
    per = 1  # 가는 날 본조회가 먼저, 넓혀보기/예약 옵션은 잔여 한도만 사용
    if len(sets) * per <= allow:
        return sets, allow - len(sets) * per
    last = {}
    for r in hist["records"]:
        if r.get("source") != "google" and not r.get("sample"):
            k = (r["set_id"], r["depart"])
            last[k] = max(last.get(k, ""), r["collected"])
    order = sorted(sets, key=lambda s: last.get((s["key"], primary_day(s)), ""))
    chosen = order[: allow // per]
    print(f"  · 이번 달 남은 한도 때문에 오늘은 {len(chosen)}/{len(sets)}개 세트만 모아요")
    return chosen, 0


def load_json(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_history(hist):
    HISTORY.parent.mkdir(exist_ok=True)
    text = json.dumps(hist, ensure_ascii=False, indent=1)
    HISTORY.write_text(text, encoding="utf-8")
    # file:// 로 열어도 동작하도록 JS 파일로도 저장
    HISTORY_JS.write_text("window.FLIGHT_HISTORY = " + text + ";\n", encoding="utf-8")


def parse_date(s):
    return dt.date.fromisoformat(s)


def primary_day(s):
    """가는 날은 비교 범위와 별개로 보존. 단일 날짜의 구버전도 지원."""
    start, end, go = s.get("depart_from"), s.get("depart_to") or s.get("depart_from"), s.get("go")
    if go and start <= go <= end:
        return go
    return start if start == end else None


def pick_dates(s, n, today):
    """첫 날짜는 항상 가는 날. 나머지는 넓혀보기만 위한 순환 표본."""
    main = primary_day(s)
    if not main or parse_date(main) <= today:
        return []
    main = parse_date(main)
    start = max(parse_date(s["depart_from"]), today + dt.timedelta(days=1))
    end = parse_date(s["depart_to"])
    others = [start + dt.timedelta(days=i) for i in range(max(0, (end-start).days+1)) if start + dt.timedelta(days=i) != main]
    if not others:
        return [main]
    count = min(max(0, int(n)), len(others))
    rot = today.toordinal() % len(others)
    return [main] + [others[(rot+i) % len(others)] for i in range(count)]


def return_date(s, depart):
    td = int(s.get("trip_days") or 0)
    return depart + dt.timedelta(days=td) if td > 0 else None


def booking_today(settings, today):
    """사이트별 가격 조회는 호출이 많이 들어서 N일에 한 번만 한다."""
    every = max(1, int(settings.get("booking_every_days", 1)))
    if os.environ.get("FORCE_BOOKING") == "1":   # 직접 실행할 때 '사이트별 가격도 조회' 선택
        return True
    return bool(settings.get("fetch_booking")) and today.toordinal() % every == 0


def calls_needed(settings, sets, today):
    total = 0
    for s in sets:
        dates = pick_dates(s, settings.get("dates_per_set", 2), today)
        total += len(dates)
        if settings.get("provider") != "skyscanner" and booking_today(settings, today) and dates:
            total += 2 if int(s.get("trip_days") or 0) > 0 else 1
    return total


# ---------------------------------------------------------------- SerpApi

def serp(params, key):
    q = dict(params, api_key=key)
    q.setdefault("engine", "google_flights")
    url = API + "?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


def base_params(s, settings, depart):
    ret = return_date(s, depart)
    p = {
        "departure_id": s["origin"],
        "arrival_id": s["destination"],
        "outbound_date": depart.isoformat(),
        "currency": settings.get("currency", "KRW"),
        "hl": settings.get("hl", "ko"),
        "gl": settings.get("gl", "kr"),
        "adults": s.get("adults", 1),
        "travel_class": int(s.get("travel_class") or 1),
        "type": 1 if ret else 2,
    }
    if ret:
        p["return_date"] = ret.isoformat()
    # 출발 시간대: SerpApi는 "시작,끝" 시각(끝 시각의 59분까지 포함)이라 13시까지면 12로 보낸다
    o = window(s.get("out_time"))
    if o:
        p["outbound_times"] = f"{o[0]},{o[1] - 1}"
    r = window(s.get("ret_time")) if ret else None
    if r:
        p["return_times"] = f"{r[0]},{r[1] - 1}"
    return p


def in_window(f, w):
    """항공편 첫 구간 출발 시각이 시간대 안인지 (조회 필터가 빠졌을 때를 대비한 이중 확인)."""
    if not w:
        return True
    legs = f.get("flights") or []
    tm = ((legs[0].get("departure_airport") or {}).get("time", "") if legs else "")[11:16]
    if not tm:
        return True
    h, m = int(tm[:2]), int(tm[3:])
    return w[0] <= h and (h < w[1] or (h == w[1] and m == 0))


def cheapest(data, w=None):
    flights = (data.get("best_flights") or []) + (data.get("other_flights") or [])
    flights = [f for f in flights if f.get("price") and in_window(f, w)]
    return min(flights, key=lambda f: f["price"]) if flights else None


def airline_of(f):
    legs = f.get("flights") or []
    names = []
    for l in legs:
        a = l.get("airline")
        if a and a not in names:
            names.append(a)
    return ", ".join(names)


def itinerary(f):
    """한 방향 여정: 구간마다 출발·도착 공항과 시간, 항공사, 편명."""
    if not f:
        return None
    legs = [{
        "from": (l.get("departure_airport") or {}).get("id", ""),
        "from_name": (l.get("departure_airport") or {}).get("name", ""),
        "dep": (l.get("departure_airport") or {}).get("time", ""),
        "to": (l.get("arrival_airport") or {}).get("id", ""),
        "to_name": (l.get("arrival_airport") or {}).get("name", ""),
        "arr": (l.get("arrival_airport") or {}).get("time", ""),
        "airline": l.get("airline", ""),
        "no": l.get("flight_number", ""),
        "dur": l.get("duration"),
    } for l in f.get("flights") or []]
    if not legs:
        return None
    return {"legs": legs, "total": f.get("total_duration"),
            "layovers": [{"name": x.get("name", ""), "id": x.get("id", ""), "dur": x.get("duration")}
                         for x in f.get("layovers") or []]}


def booking_link(t):
    """구매 사이트로 넘어가는 주소. Google이 POST로만 넘겨 주므로 보낼 값(post)도 같이 저장."""
    req = t.get("booking_request") or {}
    return {"url": req.get("url", ""), "post": req.get("post_data", "")} if req.get("url") else None


def fetch_booking(params, best, key, ret_w=None):
    """최저가 일정의 사이트별 가격과 가는 편·오는 편 시간을 가져온다. (옵션 목록, 가는 편, 오는 편)"""
    token, rbest = best.get("booking_token"), None
    if not token and best.get("departure_token"):
        ret = serp(dict(params, departure_token=best["departure_token"]), key)
        rbest = cheapest(ret, ret_w)
        token = rbest and rbest.get("booking_token")
    if not token:
        return [], None, None, ""
    data = serp(dict(params, booking_token=token), key)
    # 이 항공편(가는 편+오는 편)만 골라 둔 Google 항공권 예약 화면. 여기서 '계속'을 누르면 사이트로 넘어간다
    page = (data.get("search_metadata") or {}).get("google_flights_url", "")
    sel = data.get("selected_flights") or []
    out_it = itinerary(sel[0]) if sel else itinerary(best)
    ret_it = itinerary(sel[1]) if len(sel) > 1 else itinerary(rbest)
    out = []
    for opt in data.get("booking_options") or []:
        if opt.get("together"):
            t = opt["together"]
            if not t.get("price"):
                continue
            links = [booking_link(t)]
            price = t["price"]
        else:   # 가는 편·오는 편을 따로 사는 경우
            parts = [opt.get("departing") or {}, opt.get("returning") or {}]
            parts = [x for x in parts if x.get("price")]
            if not parts or (params.get("return_date") and len(parts) != 2):
                continue
            t = parts[0]
            price = sum(x["price"] for x in parts)
            links = [booking_link(x) for x in parts]
        out.append({
            "site": t.get("book_with") or "?",
            "price": price,
            "airline_direct": bool(t.get("airline")),
            "separate": not opt.get("together"),
            "links": [l for l in links if l],
        })
    out.sort(key=lambda x: x["price"])
    return out, out_it, ret_it, page


def collect_live(cfg, hist, today, key, sets):
    settings = cfg["settings"]
    if settings.get("provider") == "skyscanner":
        from skycollector import collect
        return collect(cfg, hist, today, key, sets, serp, primary_day, pick_dates, return_date, window, itinerary)
    month = today.strftime("%Y-%m")
    usage = hist.setdefault("usage", {})
    sets, spare = budget_sets(sets, settings, hist, today)
    calls = 0
    queued = []
    fetched = {}

    def fetch_one(s, depart):
        nonlocal calls
        cache_key = (s["key"], depart)
        if cache_key in fetched:
            return fetched[cache_key]
        params = base_params(s, settings, depart)
        calls += 1
        try:
            data = serp(params, key)
        except Exception as e:
            print(f"  ! {s['name']} {depart}: {e}")
            fetched[cache_key] = (None, None, None)
            return fetched[cache_key]
        f = cheapest(data, window(s.get("out_time")))
        if not f:
            print(f"  - {s['name']} {depart}: 결과 없음")
            fetched[cache_key] = (None, None, None)
            return fetched[cache_key]
        pi = data.get("price_insights") or {}
        ret = return_date(s, depart)
        rec = {
            "collected": today.isoformat(), "set_id": s["key"], "depart": depart.isoformat(),
            "return": ret.isoformat() if ret else None, "price": f["price"], "airline": airline_of(f),
            "stops": max(0, len(f.get("flights") or []) - 1), "price_level": pi.get("price_level"),
            "typical_range": pi.get("typical_price_range"),
            "google_url": (data.get("search_metadata") or {}).get("google_flights_url", ""),
            "out": itinerary(f), "booking": [],
        }
        # 같은 날 재수집하면 이전 조회값 및 이전 예약 옵션을 섞지 않는다.
        hist["records"][:] = [r for r in hist["records"] if not (
            r["collected"] == rec["collected"] and r["set_id"] == rec["set_id"]
            and r["depart"] == rec["depart"] and not r.get("source"))]
        hist["records"].append(rec)
        if pi.get("price_history"):
            hist.setdefault("google_history", {})[f"{s['key']}|{depart.isoformat()}"] = pi["price_history"]
        print(f"  + {s['name']} {depart}: {f['price']:,} ({rec['airline']})")
        fetched[cache_key] = (rec, params, f)
        return fetched[cache_key]

    # 모든 가는 날을 먼저 조회. 넓혀보기 표본과 예약 조회는 후순위.
    for s in sets:
        dates = pick_dates(s, settings.get("dates_per_set", 1), today)
        if not dates:
            continue
        rec, params, f = fetch_one(s, dates[0])
        queued.append((s, dates, rec, params, f))

    # 사이트별 조회는 가는 날에만 수행한다. 원래 주기와 월 한도 유지.
    for s, dates, rec, params, f in queued:
        need = 2 if int(s.get("trip_days") or 0) > 0 else 1
        if not (booking_today(settings, today) and rec and not rec.get("booking") and spare >= need):
            continue
        spare -= need
        calls += need  # 상한으로 차감해 실패나 부분 성공도 월 쿼터를 초과하지 않게 함
        try:
            booking, out_it, ret_it, page = fetch_booking(params, f, key, window(s.get("ret_time")))
            if booking:
                rec["booking"] = booking
                print(f"    최저가 사이트: {booking[0]['site']} {booking[0]['price']:,}")
            if page: rec["booking_page"] = page
            if out_it: rec["out"] = out_it
            if ret_it: rec["ret"] = ret_it
        except Exception as e:
            print(f"  ! 사이트별 가격 조회 실패: {e}")

    # 넓혀보기는 남은 호출 한도 안에서만 별도 표본으로 채운다.
    for s, dates, _, _, _ in queued:
        for depart in dates[1:]:
            if (s["key"], depart) not in fetched:
                if spare < 1: continue
                spare -= 1
            fetch_one(s, depart)

    usage[month] = usage.get(month, 0) + calls
    print(f"API 호출 최대 {calls}회 (이번 달 누적 {usage[month]}/{settings.get('monthly_quota', 250)})")


# ---------------------------------------------------------------- 아침 요약 · 목표가 알림 (보내기는 Worker가 8시에)

def display_price(r):
    """예약 옵션을 확인했으면 완전한 여정의 최저 예약가, 없으면 Google 검색가."""
    options = [b for b in r.get("booking", []) if isinstance(b.get("price"), (int, float))
               and b["price"] > 0 and (not b.get("separate") or not r.get("return") or len(b.get("links") or []) >= 2)]
    if options:
        b = min(options, key=lambda b: b["price"])
        return b["price"], "booking", b.get("site")
    return r["price"], "google", None


def send_prices(hist, today, sets=None):
    """지정 가는 날의 요금만 전달 (날짜별 키 + 구버전 호환 키)."""
    if sets is None:  # 명시적으로 가는 날이 없는 로컬 테스트의 단일 여정
        sets = [{"key": r["set_id"], "depart_from": r["depart"], "depart_to": r["depart"]}
                for r in hist["records"] if r["collected"] == today.isoformat() and not r.get("source")]
    prices = {}
    anchors = {}
    for s in sets:
        go = primary_day(s)
        if go:
            anchors.setdefault(s["key"], set()).add(go)
    for sid, dates in anchors.items():
        for go in dates:
            options = [r for r in hist["records"] if r["set_id"] == sid and r["depart"] == go
                       and r["collected"] == today.isoformat() and r.get("source") != "google" and not r.get("sample")]
            if not options:
                continue
            r = min(options, key=lambda r: display_price(r)[0])
            price, kind, site = display_price(r)
            p = {"price": price, "price_kind": kind, "site": site, "google_price": r["price"], "depart": r["depart"], "return": r.get("return"), "airline": r["airline"]}
            prices[f"{sid}|{go}"] = p
            if len(dates) == 1: prices[sid] = p
    if not prices:
        return
    # 동일 출발/귀국 여정의 직전 조회일 최저가만 비교한다.
    for price_key, p in prices.items():
        sid = price_key.split("|", 1)[0]
        before = [r for r in hist["records"] if r["set_id"] == sid
                  and r["depart"] == p["depart"] and r.get("return") == p["return"]
                  and r["collected"] < today.isoformat() and r.get("source") != "google"
                  and not r.get("sample") and (p["price_kind"] == "google" or display_price(r)[1] == "booking")]
        if before:
            last = max(r["collected"] for r in before)
            p["prev"] = min((r["price"] if p["price_kind"] == "google" else display_price(r)[0])
                            for r in before if r["collected"] == last)
            p["prev_collected"] = last
    try:
        res = worker("POST", "/internal/notify", {"date": today.isoformat(), "prices": prices})
        if res.get("waiting"):
            print("🔔 아침 요약 알림은 오전 8시에 보내요")
        else:
            print(f"🔔 알림: {res.get('users', 0)}명에게 {res.get('sent', 0)}건 보냄")
    except Exception as e:  # noqa: BLE001
        print(f"  ! 알림을 보내지 못했어요: {e}")


def check_alerts(cfg, hist, today, app_url=""):
    """오늘 최저가가 목표가 이하로 내려간 세트를 찾아 alert.md 로 남긴다.
    같은 알림이 매일 반복되지 않도록, 목표가 위에서 아래로 내려온 날이나
    지난 알림보다 3% 이상 더 싸졌을 때만 알린다."""
    state = hist.setdefault("alerts", {})
    lines = []
    for s in cfg["sets"]:
        target = int(s.get("target_price") or 0)
        recs = [r for r in hist["records"] if r["set_id"] in (s["id"], set_key(s)) and r["collected"] == today.isoformat() and r["depart"] == primary_day(s)]
        if not target or not recs:
            continue
        best = min(recs, key=lambda r: display_price(r)[0])
        price, kind, site = display_price(best)
        prev = state.get(s["id"]) or {}
        if price > target:
            state[s["id"]] = {**prev, "below": False}
            continue
        if prev.get("below") and price > prev.get("price", 0) * 0.97:
            continue
        state[s["id"]] = {"below": True, "price": price, "date": today.isoformat()}
        ret = f" ~ {best['return']}" if best.get("return") else " (편도)"
        lines.append(
            f"### ✈️ {s['name']} — {price:,}원 ({site or 'Google 검색가'})\n"
            f"- 목표가 {target:,}원보다 **{target - price:,}원** 싸요\n"
            f"- {s['origin']} → {s['destination']} · {best['depart']}{ret} · "
            f"{CLASSES.get(int(s.get('travel_class') or 1), '')} · {s.get('adults', 1)}명 · {best['airline']}\n"
            + (f"- [Google Flights에서 보기]({best['google_url']})\n" if best.get("google_url") else ""))
    if lines:
        body = "목표가 아래로 내려간 항공권이 있어요.\n\n" + "\n".join(lines)
        if app_url:
            body += f"\n[앱에서 자세히 보기]({app_url})\n"
        ALERT.write_text(body, encoding="utf-8")
        print(f"🔔 목표가 알림 {len(lines)}건")


# ---------------------------------------------------------------- 샘플 데이터

SITES = ["트립닷컴", "익스피디아", "마이리얼트립", "인터파크투어", "하나투어", "항공사 직접"]
AIRLINES = ["대한항공", "아시아나항공", "제주항공", "진에어", "티웨이항공", "피치항공", "비엣젯항공"]
BASE = {"KIX": 290000, "NRT": 340000, "HND": 380000, "FUK": 230000, "DAD": 420000,
        "BKK": 450000, "TPE": 270000, "CEB": 400000}


def collect_sample(cfg, hist, today, days=60):
    hist["records"] = [r for r in hist["records"] if not r.get("sample")]
    settings = cfg["settings"]
    for s in cfg["sets"]:
        rnd = random.Random(s["id"])
        base = BASE.get(s["destination"], 380000) * (1 if s.get("trip_days") else 0.55)
        for back in range(days, -1, -1):
            day = today - dt.timedelta(days=back)
            for depart in pick_dates(s, settings.get("dates_per_set", 2), day):
                lead = (depart - day).days
                trend = 1 + max(0, 45 - lead) * 0.009          # 출발 임박 시 상승
                weekend = 1.12 if depart.weekday() in (4, 5) else 1.0
                wave = 1 + 0.08 * math.sin(back / 6 + len(s["id"]))
                price = int(base * trend * weekend * wave * rnd.uniform(0.9, 1.1) / 100) * 100
                ret = return_date(s, depart)
                booking = [] if not booking_today(settings, day) else sorted(
                    ({"site": site, "price": int(price * rnd.uniform(0.98, 1.12) / 100) * 100,
                      "airline_direct": site == "항공사 직접", "url": ""} for site in rnd.sample(SITES, 4)),
                    key=lambda b: b["price"])
                if booking:
                    price = min(price, booking[0]["price"])
                hist["records"].append({
                    "collected": day.isoformat(), "set_id": s["id"], "depart": depart.isoformat(),
                    "return": ret.isoformat() if ret else None, "price": price,
                    "airline": rnd.choice(AIRLINES), "stops": rnd.choice([0, 0, 0, 1]),
                    "price_level": None, "typical_range": [int(base * 0.85), int(base * 1.25)],
                    "google_url": "", "booking": booking, "sample": True,
                })
    print(f"샘플 데이터 {len(hist['records'])}건 생성")


def migrate_ids(cfg, hist):
    ids = {s["id"]: set_key(s) for s in cfg["sets"] if s.get("id")}
    for r in hist["records"]:
        if r["set_id"] in ids:
            r["set_id"] = ids[r["set_id"]]
    gh = hist.get("google_history", {})
    for k in list(gh):
        sid, _, d = k.partition("|")
        if sid in ids:
            gh[ids[sid] + "|" + d] = gh.pop(k)


def pending_routes(hist, today, sets):
    done = {(r["set_id"], r["depart"], r.get("return") or None)
            for r in hist["records"] if r["collected"] == today.isoformat()
            and r.get("provider") == "skyscanner" and r.get("booking")
            and r.get("price") and not r.get("source") and not r.get("sample")}
    pending = []
    for s in sets:
        go = primary_day(s)
        if go and parse_date(go) > today:
            ret = return_date(s, parse_date(go))
            if (s["key"], go, ret.isoformat() if ret else None) not in done:
                pending.append(s)
    return pending


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="샘플 데이터 생성")
    ap.add_argument("--dry-run", action="store_true", help="조회 계획만 출력")
    ap.add_argument("--today-test", action="store_true", help="기본 세트만 실제 수집, 알림 없음")
    args = ap.parse_args()

    cfg = load_json(ROUTES, None)
    if not cfg:
        sys.exit("routes.json 이 없습니다.")
    hist = load_json(HISTORY, {"records": [], "usage": {}})
    ALERT.unlink(missing_ok=True)
    migrate_ids(cfg, hist)
    today = kst_now().date()   # GitHub 서버는 세계 표준시라 한국 날짜로 바꿔서 센다

    if args.dry_run:
        for s in cfg["sets"]:
            ds = pick_dates(s, cfg["settings"].get("dates_per_set", 2), today)
            print(s["name"], [d.isoformat() for d in ds])
        month = sum(calls_needed(cfg["settings"], cfg["sets"], today + dt.timedelta(days=i)) for i in range(30))
        print("오늘 예상 API 호출:", calls_needed(cfg["settings"], cfg["sets"], today), "회 / 30일 예상:", month, "회")
        return

    if args.sample:
        collect_sample(cfg, hist, today)
    else:
        key = os.environ.get("SERPAPI_KEY")
        if not key:
            sys.exit("SERPAPI_KEY 환경변수가 없습니다. 샘플로 보려면 --sample 을 쓰세요.")
        # 샘플 기록은 지운다. 오늘 이미 모은 기록은 다시 모을 때 하나씩 바꿔 끼운다 (사이트 정보는 유지)
        hist["records"] = [r for r in hist["records"] if not r.get("sample")]
        sets = [dict(s, key=set_key(s)) for s in cfg["sets"]] if args.today_test else all_sets(cfg)
        if not args.today_test:
            hist["plan"] = month_plan(sets, cfg["settings"])
        else:
            # Keep shared-device count; estimate update for known default sets only.
            known = hist.get("plan", {})
            if known:
                hist["plan"] = dict(known, month=max(month_plan(sets, cfg["settings"])["month"], (known.get("sets", len(sets)) * 2 * 30)))
        guarded = (os.getenv("DAILY_GUARD") == "1" and not args.today_test
                   and cfg["settings"].get("provider") == "skyscanner")
        if guarded:
            pending = pending_routes(hist, today, sets)
            if not pending:
                print("오늘 지정일 조회 완료 또는 유효 노선 없음. 추가 호출 생략")
                return
            # Only the first pass samples flexible dates.
            retry = hist.get("attempt_day") == today.isoformat() or any(
                r["collected"] == today.isoformat() for r in hist["records"])
            hist["attempt_day"] = today.isoformat()
            run_cfg = dict(cfg, settings=dict(cfg["settings"], dates_per_set=0)) if retry else cfg
            collect_live(run_cfg, hist, today, key, pending)
            missing = pending_routes(hist, today, pending)
            if len(missing) == len(pending):
                save_history(hist)  # retain usage, don't advance last successful update
                sys.exit("지정일 예약가 조회 실패 또는 잔여 한도 부족")
        else:
            collect_live(cfg, hist, today, key, sets)
        if not args.today_test:
            send_prices(hist, today, sets)

    hist["sets"] = [dict(s, key=set_key(s)) for s in cfg["sets"]]
    hist["settings"] = cfg["settings"]
    hist["updated"] = kst_now().replace(tzinfo=None).isoformat(timespec="seconds")
    save_history(hist)
    if not args.sample and guarded and missing:
        sys.exit(f"지정일 예약가 {len(missing)}건 미수집")


if __name__ == "__main__":
    main()
