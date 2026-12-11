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


def pick_dates(s, n, today):
    """출발일 범위에서 n개 날짜를 고르되, 매일 조금씩 밀어서 며칠이면 범위 전체를 훑도록 한다."""
    start = max(parse_date(s["depart_from"]), today + dt.timedelta(days=1))
    end = parse_date(s["depart_to"])
    span = (end - start).days + 1
    if span <= 0:
        return []
    n = max(1, min(n, span))
    step = span / n
    rot = today.toordinal() % max(1, math.ceil(step))
    days = sorted({int(k * step + rot) % span for k in range(n)})
    return [start + dt.timedelta(days=d) for d in days]


def return_date(s, depart):
    td = int(s.get("trip_days") or 0)
    return depart + dt.timedelta(days=td) if td > 0 else None


def booking_today(settings, today):
    """사이트별 가격 조회는 호출이 많이 들어서 N일에 한 번만 한다."""
    every = max(1, int(settings.get("booking_every_days", 1)))
    return bool(settings.get("fetch_booking")) and today.toordinal() % every == 0


def calls_needed(settings, sets, today):
    total = 0
    for s in sets:
        dates = pick_dates(s, settings.get("dates_per_set", 2), today)
        total += len(dates)
        if booking_today(settings, today) and dates:
            total += 2 if int(s.get("trip_days") or 0) > 0 else 1
    return total


# ---------------------------------------------------------------- SerpApi

def serp(params, key):
    q = dict(params, engine="google_flights", api_key=key)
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
    return p


def cheapest(data):
    flights = (data.get("best_flights") or []) + (data.get("other_flights") or [])
    flights = [f for f in flights if f.get("price")]
    return min(flights, key=lambda f: f["price"]) if flights else None


def airline_of(f):
    legs = f.get("flights") or []
    names = []
    for l in legs:
        a = l.get("airline")
        if a and a not in names:
            names.append(a)
    return ", ".join(names)


def fetch_booking(params, best, key):
    """최저가 일정의 사이트별 가격(booking_options)을 가져온다."""
    token = best.get("booking_token")
    if not token and best.get("departure_token"):
        ret = serp(dict(params, departure_token=best["departure_token"]), key)
        rbest = cheapest(ret)
        token = rbest and rbest.get("booking_token")
    if not token:
        return []
    data = serp(dict(params, booking_token=token), key)
    out = []
    for opt in data.get("booking_options") or []:
        t = opt.get("together") or opt.get("departing") or {}
        if not t.get("price"):
            continue
        req = t.get("booking_request") or {}
        out.append({
            "site": t.get("book_with") or "?",
            "price": t["price"],
            "airline_direct": bool(t.get("airline")),
            "url": req.get("url", ""),
        })
    out.sort(key=lambda x: x["price"])
    return out


def collect_live(cfg, hist, today, key):
    settings, sets = cfg["settings"], cfg["sets"]
    month = today.strftime("%Y-%m")
    usage = hist.setdefault("usage", {})
    need = calls_needed(settings, sets, today)
    quota = settings.get("monthly_quota", 250)
    if usage.get(month, 0) + need > quota:
        sys.exit(f"이번 달 사용량 {usage.get(month, 0)}회 + 오늘 {need}회가 한도 {quota}회를 넘어 중단합니다.")

    calls = 0
    for s in sets:
        best_rec, best_params, best_flight = None, None, None
        for depart in pick_dates(s, settings.get("dates_per_set", 2), today):
            params = base_params(s, settings, depart)
            try:
                data = serp(params, key)
            except Exception as e:  # noqa: BLE001
                print(f"  ! {s['name']} {depart}: {e}")
                calls += 1
                continue
            calls += 1
            f = cheapest(data)
            pi = data.get("price_insights") or {}
            if not f:
                print(f"  - {s['name']} {depart}: 결과 없음")
                continue
            ret = return_date(s, depart)
            rec = {
                "collected": today.isoformat(),
                "set_id": s["id"],
                "depart": depart.isoformat(),
                "return": ret.isoformat() if ret else None,
                "price": f["price"],
                "airline": airline_of(f),
                "stops": max(0, len(f.get("flights") or []) - 1),
                "price_level": pi.get("price_level"),
                "typical_range": pi.get("typical_price_range"),
                "google_url": (data.get("search_metadata") or {}).get("google_flights_url", ""),
                "booking": [],
            }
            hist["records"].append(rec)
            if pi.get("price_history"):   # Google이 알려주는 이 일정의 과거 가격 흐름
                hist.setdefault("google_history", {})[f"{s['id']}|{depart.isoformat()}"] = pi["price_history"]
            print(f"  + {s['name']} {depart}: {f['price']:,} ({rec['airline']})")
            if best_rec is None or rec["price"] < best_rec["price"]:
                best_rec, best_params, best_flight = rec, params, f
        if booking_today(settings, today) and best_rec:
            try:
                best_rec["booking"] = fetch_booking(best_params, best_flight, key)
                calls += 2 if best_flight.get("departure_token") else 1
                if best_rec["booking"]:
                    b = best_rec["booking"][0]
                    print(f"    최저가 사이트: {b['site']} {b['price']:,}")
            except Exception as e:  # noqa: BLE001
                print(f"  ! 사이트별 가격 조회 실패: {e}")
                calls += 1
    usage[month] = usage.get(month, 0) + calls
    print(f"API 호출 {calls}회 (이번 달 누적 {usage[month]}/{quota})")


# ---------------------------------------------------------------- 목표가 알림

def check_alerts(cfg, hist, today, app_url=""):
    """오늘 최저가가 목표가 이하로 내려간 세트를 찾아 alert.md 로 남긴다.
    같은 알림이 매일 반복되지 않도록, 목표가 위에서 아래로 내려온 날이나
    지난 알림보다 3% 이상 더 싸졌을 때만 알린다."""
    state = hist.setdefault("alerts", {})
    lines = []
    for s in cfg["sets"]:
        target = int(s.get("target_price") or 0)
        recs = [r for r in hist["records"] if r["set_id"] == s["id"] and r["collected"] == today.isoformat()]
        if not target or not recs:
            continue
        best = min(recs, key=lambda r: r["price"])
        prev = state.get(s["id"]) or {}
        if best["price"] > target:
            state[s["id"]] = {**prev, "below": False}
            continue
        if prev.get("below") and best["price"] > prev.get("price", 0) * 0.97:
            continue
        state[s["id"]] = {"below": True, "price": best["price"], "date": today.isoformat()}
        ret = f" ~ {best['return']}" if best.get("return") else " (편도)"
        lines.append(
            f"### ✈️ {s['name']} — {best['price']:,}원\n"
            f"- 목표가 {target:,}원보다 **{target - best['price']:,}원** 싸요\n"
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="샘플 데이터 생성")
    ap.add_argument("--dry-run", action="store_true", help="조회 계획만 출력")
    args = ap.parse_args()

    cfg = load_json(ROUTES, None)
    if not cfg:
        sys.exit("routes.json 이 없습니다.")
    hist = load_json(HISTORY, {"records": [], "usage": {}})
    ALERT.unlink(missing_ok=True)
    today = dt.date.today()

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
        # 샘플 기록과 오늘 이미 수집한 기록은 지우고 다시 수집 (중복 방지)
        hist["records"] = [r for r in hist["records"]
                           if not r.get("sample") and r["collected"] != today.isoformat()]
        collect_live(cfg, hist, today, key)
        check_alerts(cfg, hist, today, os.environ.get("APP_URL", ""))

    hist["sets"] = cfg["sets"]
    hist["settings"] = cfg["settings"]
    hist["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    save_history(hist)


if __name__ == "__main__":
    main()
