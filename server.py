#!/usr/bin/env python3
"""로컬 웹 서버: 화면 제공 + 노선 세트 저장 + 수집 실행.

  python server.py          → http://localhost:8000
"""
import json
import re
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROUTES = ROOT / "routes.json"
IATA = re.compile(r"^[A-Z]{3}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate(cfg):
    sets = cfg.get("sets")
    if not isinstance(sets, list):
        raise ValueError("sets 가 없습니다")
    ids = set()
    for s in sets:
        for k in ("id", "name", "origin", "destination", "depart_from", "depart_to"):
            if not s.get(k):
                raise ValueError(f"{k} 값이 비어 있습니다")
        if not (IATA.match(s["origin"]) and IATA.match(s["destination"])):
            raise ValueError("공항 코드는 영문 대문자 3자리여야 합니다 (예: ICN)")
        if not (DATE.match(s["depart_from"]) and DATE.match(s["depart_to"])):
            raise ValueError("날짜 형식은 YYYY-MM-DD 입니다")
        if s["depart_from"] > s["depart_to"]:
            raise ValueError(f"{s['name']}: 시작일이 종료일보다 늦습니다")
        if s["id"] in ids:
            raise ValueError("세트 id 가 중복됩니다")
        ids.add(s["id"])
        s["trip_days"] = int(s.get("trip_days") or 0)
        s["adults"] = max(1, int(s.get("adults") or 1))
        s["travel_class"] = int(s.get("travel_class") or 1)
        if s["travel_class"] not in (1, 2, 3, 4):
            raise ValueError("좌석 등급이 올바르지 않습니다")
        s["target_price"] = max(0, int(s.get("target_price") or 0))
    return cfg


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/routes":
            return self.send_json(200, json.loads(ROUTES.read_text(encoding="utf-8")))
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self.send_json(400, {"error": "JSON 형식 오류"})

        if self.path == "/api/routes":
            try:
                cfg = validate(payload)
            except (ValueError, TypeError) as e:
                return self.send_json(400, {"error": str(e)})
            ROUTES.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return self.send_json(200, {"ok": True})

        if self.path == "/api/collect":
            args = [sys.executable, str(ROOT / "collector.py")]
            if payload.get("mode") == "sample":
                args.append("--sample")
            p = subprocess.run(args, capture_output=True, text=True, cwd=ROOT, timeout=600)
            return self.send_json(200 if p.returncode == 0 else 500,
                                  {"ok": p.returncode == 0, "log": p.stdout + p.stderr})

        self.send_json(404, {"error": "not found"})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
