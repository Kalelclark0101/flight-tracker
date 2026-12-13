// 앱 설치용 서비스 워커: 화면 파일은 저장해 두고, 가격 데이터는 항상 새로 받아온다.
const CACHE = "flight-tracker-v23";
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
  if (url.pathname.endsWith(".mp4")) return;   // 오프닝 영상은 브라우저가 나눠 받으므로(Range) 저장하지 않고 그대로 받는다
  const fresh = FRESH.some(f => url.pathname.endsWith(f)) || e.request.mode === "navigate";
  if (fresh) {   // 네트워크 먼저, 안 되면 저장본
    e.respondWith(fetch(e.request.url, { cache: "no-cache", credentials: "same-origin" }).then(r => { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); return r; })
      .catch(() => caches.match(e.request).then(r => r || caches.match("index.html"))));
  } else {       // 저장본 먼저, 뒤에서 새로 받아 둠
    e.respondWith(caches.match(e.request).then(hit => {
      const net = fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(e.request, c)); } return r; });
      return hit || net;
    }));
  }
});

// ---------- 휴대폰 알림: 서버가 깨우면 받은편지함에서 내용을 가져와 보여 준다
const WORKER = "https://flight-tracker.kalel-flights.workers.dev";
self.addEventListener("push", e => {
  e.waitUntil((async () => {
    let msgs = [];
    try {
      const sub = await self.registration.pushManager.getSubscription();
      const r = await fetch(`${WORKER}/inbox?endpoint=${encodeURIComponent(sub ? sub.endpoint : "")}`, { cache: "no-store" });
      msgs = (await r.json()).messages || [];
    } catch (err) { /* 내용을 못 가져와도 알림은 띄운다 */ }
    if (!msgs.length) msgs = [{ title: "✈️ 항공권 가격 소식", body: "앱을 열어 오늘 가격을 확인해 보세요.", url: "./#home" }];
    await Promise.all(msgs.slice(0, 3).map((m, i) => self.registration.showNotification(m.title, {
      body: m.body, icon: "icons/icon-192.png", badge: "icons/favicon-32.png",
      tag: "ft-" + (m.at || Date.now()) + "-" + i, data: { url: m.url || "./#home" },
    })));
  })());
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const url = new URL(e.notification.data?.url || "./", self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
    const win = list.find(c => c.url.startsWith(self.registration.scope));
    if (win) return win.focus().then(w => w && w.navigate ? w.navigate(url) : w);
    return self.clients.openWindow(url);
  }));
});
