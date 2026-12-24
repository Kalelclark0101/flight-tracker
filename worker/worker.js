// 항공권 가격 추적 — Cloudflare Worker
// - 사람마다(기기 코드마다) 자기 세트·목표가·알림 받을 기기를 저장한다.
// - 매일 수집하는 GitHub Actions에 모든 사람의 세트를 알려주고(같은 세트는 하나로),
//   수집이 끝나면 받은 가격을 저장해 두고, 매일 아침 8시(한국 시간)에 세트별 시세 요약과
//   목표가 도달 소식을 휴대폰 알림 하나로 보낸다. (수집이 8시보다 늦으면 끝나는 즉시 보냄)
// GitHub Actions만 /internal/* 을 쓸 수 있다 (GitHub이 서명한 OIDC 토큰으로 확인).

const MAX_SETS = 5, MAX_DEVICES = 5, MAX_INBOX = 20, ACTIVE_DAYS = 30;
const ID_RE = /^[a-f0-9]{32}$/;

export default {
  async fetch(req, env) {
    const cors = corsHeaders(req, env);
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    try {
      const res = await route(req, env);
      for (const [k, v] of Object.entries(cors)) res.headers.set(k, v);
      return res;
    } catch (e) {
      const status = e.status || 500;
      return json({ error: status === 500 ? "서버에 문제가 생겼어요. 잠시 뒤 다시 해 주세요." : e.message }, status, cors);
    }
  },
  // 매일 23:00 UTC = 한국 시간 아침 8시
  async scheduled(event, env, ctx) { ctx.waitUntil(sendDailyIfReady(env)); },
};

async function route(req, env) {
  const url = new URL(req.url), p = url.pathname.split("/").filter(Boolean), m = req.method;

  if (p[0] === "profile" && p[1]) {
    const id = p[1];
    if (!ID_RE.test(id)) throw err(400, "기기 코드가 올바르지 않아요.");
    if (p.length === 2 && m === "GET") {
      const prof = await getProfile(env, id);
      if (!prof) return json({ error: "not found" }, 404);
      if (prof.seen !== today()) { prof.seen = today(); await putProfile(env, id, prof); }   // 마지막으로 앱을 연 날 (하루 한 번만 기록)
      return json(publicProfile(prof));
    }
    if (p.length === 2 && m === "PUT") {
      const body = await req.json();
      const prof = (await getProfile(env, id)) || { created: today(), subs: [], alerts: {} };
      prof.sets = cleanSets(body.sets);
      prof.updated = new Date().toISOString();
      prof.seen = today();
      await putProfile(env, id, prof);
      return json(publicProfile(prof));
    }
    if (p[2] === "push" && m === "PUT") {
      const { subscription } = await req.json();
      if (!subscription || !/^https:\/\//.test(subscription.endpoint || "")) throw err(400, "알림 정보가 올바르지 않아요.");
      const prof = (await getProfile(env, id)) || { created: today(), sets: [], subs: [], alerts: {} };
      prof.subs = [subscription.endpoint, ...(prof.subs || []).filter(e => e !== subscription.endpoint)].slice(0, MAX_DEVICES);
      await putProfile(env, id, prof);
      await env.KV.put("ep:" + await sha(subscription.endpoint), id);
      return json({ ok: true, devices: prof.subs.length });
    }
    if (p[2] === "push" && m === "DELETE") {
      const { endpoint } = await req.json();
      const prof = await getProfile(env, id);
      if (prof) { prof.subs = (prof.subs || []).filter(e => e !== endpoint); await putProfile(env, id, prof); }
      if (endpoint) await env.KV.delete("ep:" + await sha(endpoint));
      return json({ ok: true });
    }
    if (p[2] === "diag" && m === "POST") {   // 알림 켜기가 안 될 때 원인을 찾으려고 기기 상태를 잠깐 남긴다 (7일 뒤 삭제)
      const text = (await req.text()).slice(0, 2000);
      const box = JSON.parse((await env.KV.get("diag:" + id)) || "[]");
      box.unshift({ at: new Date().toISOString(), text });
      await env.KV.put("diag:" + id, JSON.stringify(box.slice(0, 10)), { expirationTtl: 7 * 86400 });
      return json({ ok: true });
    }
    if (p[2] === "daily" && m === "PUT") {   // 매일 아침 요약 알림 켜기/끄기 (목표가 알림은 그대로)
      const { on } = await req.json();
      const prof = await getProfile(env, id);
      if (!prof) throw err(404, "기기 정보를 찾지 못했어요.");
      prof.daily = !!on;
      await putProfile(env, id, prof);
      return json(publicProfile(prof));
    }
    if (p[2] === "test" && m === "POST") {
      const prof = await getProfile(env, id);
      if (!prof || !(prof.subs || []).length) throw err(400, "먼저 '알림 받기'를 켜 주세요.");
      const sent = await notify(env, id, prof, { title: "✈️ 알림이 잘 와요", body: "매일 아침 8시에 오늘 시세를, 목표가 아래로 내려가면 그 소식도 이렇게 알려드릴게요.", url: "./#home" });
      await putProfile(env, id, prof);
      return json({ ok: sent > 0, sent });
    }
  }

  // 서비스 워커가 알림을 받으면 내용을 가지러 온다 (알림 자체에는 내용을 싣지 않음)
  if (p[0] === "inbox" && m === "GET") {
    const ep = url.searchParams.get("endpoint") || "";
    const id = ep && await env.KV.get("ep:" + await sha(ep));
    if (!id) return json({ messages: [] });
    const box = JSON.parse((await env.KV.get("inbox:" + id)) || "[]");
    const fresh = box.filter(x => !x.read && Date.now() - x.at < 3 * 864e5);
    if (fresh.length) await env.KV.put("inbox:" + id, JSON.stringify(box.map(x => ({ ...x, read: true }))));
    return json({ messages: fresh });
  }

  if (p[0] === "internal") {
    await verifyGitHub(req, env);
    if (p[1] === "sets" && m === "GET") {
      // 30일 넘게 앱을 열지 않은 기기의 세트는 빼서 조회 횟수를 아낀다 (다시 열면 다음 수집부터 포함)
      const all = {}, cutoff = new Date(Date.now() - ACTIVE_DAYS * 864e5).toISOString().slice(0, 10);
      let active = 0, idle = 0;
      for (const [, prof] of await allProfiles(env)) {
        if ((prof.seen || prof.updated || prof.created || "").slice(0, 10) < cutoff) { idle++; continue; }
        active++;
        for (const s of prof.sets || []) { const k = `${setKey(s)}|${goDate(s)}`; all[k] = { key: setKey(s), ...pick(s), users: (all[k]?.users || 0) + 1 }; }
      }
      return json({ sets: Object.values(all), devices: active, idle });
    }
    if (p[1] === "notify" && m === "POST") {
      // 수집 결과를 저장만 하고, 아침 8시가 지났으면 바로 보낸다
      const { date, prices } = await req.json();
      const prevDaily = JSON.parse((await env.KV.get("daily")) || "null");
      const sent = prevDaily && prevDaily.date === date && prevDaily.sent;
      await env.KV.put("daily", JSON.stringify({ date, prices, sent: !!sent }));
      if (sent) return json({ ok: true, waiting: false, users: 0, sent: 0, note: "오늘 요약은 이미 보냈어요" });
      if (kstHour() >= 8 && date === kstToday()) return json({ ok: true, ...(await sendDailyIfReady(env)) });
      return json({ ok: true, waiting: true, users: 0, sent: 0 });
    }
  }
  return json({ error: "not found" }, 404);
}

// ---------------------------------------------------------------- 매일 아침 요약 알림
const kstNow = () => new Date(Date.now() + 9 * 3600e3);
const kstToday = () => kstNow().toISOString().slice(0, 10);
const kstHour = () => kstNow().getUTCHours();
const man = n => (Math.round(n / 1000) / 10).toLocaleString("ko-KR") + "만원";
function diffTxt(cur, prev) {
  if (!prev) return "";
  const d = cur - prev;
  return d ? ` ${d > 0 ? "▲" : "▼"}${Math.abs(d).toLocaleString("ko-KR")}원` : " 그대로";
}
const dateCaption = d => d ? `${+d.slice(5, 7)}/${+d.slice(8, 10)}` : "";
function fareCaption(hit) {
  const trip = hit.depart ? ` (${dateCaption(hit.depart)} 출발${hit.return ? `~${dateCaption(hit.return)} 귀국` : ""})` : "";
  // 구버전 수집기가 보낸 날짜 미확인 prev는 사용하지 않는다.
  const delta = hit.prev_collected && hit.prev ? `${diffTxt(hit.price, hit.prev)} (${dateCaption(hit.prev_collected)} 조회 대비)` : "";
  const source = hit.price_kind === "booking" ? ` · ${hit.site || "예약 사이트"}` : hit.price_kind === "google" ? " · Google 검색가" : "";
  return `${man(hit.price)}${source}${trip}${delta}`;
}
async function sendDailyIfReady(env) {
  const daily = JSON.parse((await env.KV.get("daily")) || "null");
  if (!daily || daily.sent || daily.date !== kstToday()) return { users: 0, sent: 0, waiting: !daily || daily.date !== kstToday() };
  daily.sent = true;   // 두 번 보내지 않도록 먼저 표시
  await env.KV.put("daily", JSON.stringify(daily));
  const { date, prices } = daily;
  let sent = 0, users = 0;
  for (const [id, prof] of await allProfiles(env)) {
    if (!(prof.subs || []).length) continue;
    const before = JSON.stringify(prof.alerts || {});
    prof.alerts ||= {};
    const sum = [], hits = [];
    for (const s of prof.sets || []) {
      const k = setKey(s), go = goDate(s), hit = prices[`${k}|${go}`] || prices[k];
      if (!hit || hit.depart !== go) continue;
      sum.push(`${s.name} ${fareCaption(hit)}`);
      const target = +s.target_price || 0, st = prof.alerts[k] || {};
      if (!target) continue;
      if (hit.price > target) { prof.alerts[k] = { ...st, below: false }; continue; }
      if (st.below && hit.price > (st.price || 0) * 0.97) continue;   // 이미 알렸고 더 싸지지 않았으면 다시 강조하지 않음
      prof.alerts[k] = { below: true, price: hit.price, date };
      hits.push(`🎯 ${s.name} 목표가(${man(target)}) 도달! ${fareCaption(hit)}`);
    }
    const wantDaily = prof.daily !== false;
    if (!hits.length && !(wantDaily && sum.length)) {
      if (JSON.stringify(prof.alerts) !== before) await putProfile(env, id, prof);
      continue;
    }
    users++;
    const lines = wantDaily ? [...hits, ...sum] : hits;
    sent += await notify(env, id, prof, {
      title: hits.length ? `🔔 목표가 도달${hits.length > 1 ? ` ${hits.length}건` : ""}${wantDaily ? " · 오늘 시세" : ""}` : "✈️ 오늘 아침 항공권 시세",
      body: lines.join("\n"), url: hits.length ? "./#home" : "./#trend" });
    await putProfile(env, id, prof);
  }
  return { users, sent };
}

// ---------------------------------------------------------------- 저장
async function getProfile(env, id) { const v = await env.KV.get("p:" + id); return v && JSON.parse(v); }
async function putProfile(env, id, prof) { await env.KV.put("p:" + id, JSON.stringify(prof)); }
async function allProfiles(env) {
  const out = []; let cursor;
  do {
    const r = await env.KV.list({ prefix: "p:", cursor });
    for (const k of r.keys) { const v = await env.KV.get(k.name); if (v) out.push([k.name.slice(2), JSON.parse(v)]); }
    cursor = r.list_complete ? null : r.cursor;
  } while (cursor);
  return out;
}
const publicProfile = prof => ({ sets: prof.sets || [], devices: (prof.subs || []).length, updated: prof.updated, daily: prof.daily !== false });
const FIELDS = ["origin", "destination", "depart_from", "depart_to", "trip_days", "travel_class", "adults"];
// 출발 시간대 [시작시, 끝시] — 없으면 하루 종일
const win = w => Array.isArray(w) && Number.isInteger(+w[0]) && Number.isInteger(+w[1]) && +w[0] >= 0 && +w[0] < +w[1] && +w[1] <= 24
  && !(+w[0] === 0 && +w[1] === 24) ? [+w[0], +w[1]] : null;
const timeSuffix = s => { const o = win(s.out_time), r = +s.trip_days ? win(s.ret_time) : null;
  return (o ? `-o${o[0]}.${o[1]}` : "") + (r ? `-r${r[0]}.${r[1]}` : ""); };
const goDate = s => s.go && s.go >= s.depart_from && s.go <= (s.depart_to || s.depart_from) ? s.go : s.depart_from;
const pick = s => ({ ...Object.fromEntries(FIELDS.map(f => [f, s[f]])), go: goDate(s), out_time: win(s.out_time), ret_time: +s.trip_days ? win(s.ret_time) : null });
// 같은 노선·날짜·좌석·인원이면 같은 세트 (수집은 한 번만)
const setKey = s => FIELDS.map(f => s[f]).join("-") + timeSuffix(s);
function cleanSets(sets) {
  if (!Array.isArray(sets)) throw err(400, "세트 정보가 올바르지 않아요.");
  if (sets.length > MAX_SETS) throw err(400, `세트는 한 사람당 ${MAX_SETS}개까지 만들 수 있어요.`);
  return sets.map(s => {
    const c = {
      name: String(s.name || "").slice(0, 30),
      origin: String(s.origin || "").toUpperCase(), destination: String(s.destination || "").toUpperCase(),
      depart_from: String(s.depart_from || ""), depart_to: String(s.depart_to || s.depart_from || ""),
      trip_days: Math.max(0, Math.min(60, parseInt(s.trip_days) || 0)),
      travel_class: [1, 2, 3, 4].includes(+s.travel_class) ? +s.travel_class : 1,
      adults: Math.max(1, Math.min(9, parseInt(s.adults) || 1)),
      target_price: Math.max(0, parseInt(s.target_price) || 0),
    };
    c.out_time = win(s.out_time);
    c.ret_time = c.trip_days ? win(s.ret_time) : null;
    // 입력한 '가는 날'은 그대로 둔다 (비교 기간 안이어야 함)
    c.go = /^\d{4}-\d{2}-\d{2}$/.test(s.go || "") && s.go >= c.depart_from && s.go <= c.depart_to ? s.go : c.depart_from;
    if (!c.name || !/^[A-Z]{3}$/.test(c.origin) || !/^[A-Z]{3}$/.test(c.destination) || c.origin === c.destination)
      throw err(400, "세트 이름과 출발·도착 도시를 확인해 주세요.");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(c.depart_from) || !/^\d{4}-\d{2}-\d{2}$/.test(c.depart_to) || c.depart_to < c.depart_from)
      throw err(400, "가는 날을 확인해 주세요.");
    return c;
  });
}

// ---------------------------------------------------------------- 휴대폰 알림 (Web Push, 내용 없이 깨우기만)
async function notify(env, id, prof, msg) {
  const box = JSON.parse((await env.KV.get("inbox:" + id)) || "[]");
  box.unshift({ ...msg, at: Date.now(), read: false });
  await env.KV.put("inbox:" + id, JSON.stringify(box.slice(0, MAX_INBOX)));
  let sent = 0;
  const keep = [];
  for (const ep of prof.subs || []) {
    const r = await sendPush(env, ep);
    if (r.status === 404 || r.status === 410) { await env.KV.delete("ep:" + await sha(ep)); continue; }   // 알림을 끈 기기
    keep.push(ep);
    if (r.ok) sent++;
  }
  prof.subs = keep;
  return sent;
}
async function sendPush(env, endpoint) {
  const aud = new URL(endpoint).origin;
  const jwt = await vapidJWT(env, aud);
  return fetch(endpoint, { method: "POST", headers: {
    TTL: "86400", Urgency: "high", "Content-Length": "0",
    Authorization: `vapid t=${jwt}, k=${env.VAPID_PUBLIC}` } });
}
let vapidKey;
async function vapidJWT(env, aud) {
  vapidKey ||= await crypto.subtle.importKey("jwk", JSON.parse(env.VAPID_PRIVATE_JWK), { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const enc = o => b64u(new TextEncoder().encode(JSON.stringify(o)));
  const data = enc({ typ: "JWT", alg: "ES256" }) + "." + enc({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: env.CONTACT });
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, vapidKey, new TextEncoder().encode(data));
  return data + "." + b64u(new Uint8Array(sig));
}

// ---------------------------------------------------------------- GitHub Actions 확인 (OIDC)
let jwks, jwksAt = 0;
async function verifyGitHub(req, env) {
  const tok = (req.headers.get("Authorization") || "").replace(/^Bearer /, "");
  const [h, pl, sg] = tok.split(".");
  if (!sg) throw err(401, "unauthorized");
  const head = JSON.parse(new TextDecoder().decode(unb64u(h))), body = JSON.parse(new TextDecoder().decode(unb64u(pl)));
  if (!jwks || Date.now() - jwksAt > 3600e3) {
    jwks = (await (await fetch("https://token.actions.githubusercontent.com/.well-known/jwks")).json()).keys; jwksAt = Date.now();
  }
  const jwk = jwks.find(k => k.kid === head.kid);
  if (!jwk || head.alg !== "RS256") throw err(401, "unauthorized");
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, unb64u(sg), new TextEncoder().encode(h + "." + pl));
  const now = Date.now() / 1000;
  if (!ok || body.iss !== "https://token.actions.githubusercontent.com" || body.aud !== "flight-tracker"
      || body.repository !== env.REPO || body.exp < now) throw err(401, "unauthorized");
}

// ---------------------------------------------------------------- 도우미
function corsHeaders(req, env) {
  const o = req.headers.get("Origin") || "";
  const ok = env.ALLOWED_ORIGINS.split(",").includes(o) || /^http:\/\/localhost:\d+$/.test(o);
  return { "Access-Control-Allow-Origin": ok ? o : env.ALLOWED_ORIGINS.split(",")[0],
    "Access-Control-Allow-Methods": "GET,PUT,POST,DELETE,OPTIONS", "Access-Control-Allow-Headers": "Content-Type", Vary: "Origin" };
}
const json = (o, status = 200, headers = {}) => new Response(JSON.stringify(o), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...headers } });
const err = (status, message) => Object.assign(new Error(message), { status });
const today = () => new Date().toISOString().slice(0, 10);
const won = n => Number(n).toLocaleString("ko-KR") + "원";
const b64u = bytes => btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const unb64u = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), c => c.charCodeAt(0));
async function sha(s) { return b64u(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))); }
