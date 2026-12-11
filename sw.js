// 앱 설치용 서비스 워커: 화면 파일은 저장해 두고, 가격 데이터는 항상 새로 받아온다.
const CACHE = "flight-tracker-v4";
const SHELL = ["./", "index.html", "manifest.json", "vendor/chart.umd.js", "vendor/icons.js", "vendor/airports.js",
  "vendor/fonts/fonts.css", "icons/icon-192.png", "icons/icon-512.png", "icons/favicon-32.png"];
const FRESH = ["data/history.js", "routes.json"];

self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.includes("/api/")) return;
  const fresh = FRESH.some(f => url.pathname.endsWith(f)) || e.request.mode === "navigate";
  if (fresh) {   // 네트워크 먼저, 안 되면 저장본
    e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); return r; })
      .catch(() => caches.match(e.request).then(r => r || caches.match("index.html"))));
  } else {       // 저장본 먼저, 뒤에서 새로 받아 둠
    e.respondWith(caches.match(e.request).then(hit => {
      const net = fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); } return r; });
      return hit || net;
    }));
  }
});
