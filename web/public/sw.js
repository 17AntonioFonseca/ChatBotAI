// Guarda só o "casco" da app (ecrã, scripts, ícones) para abrir logo, mesmo com a rede lenta ou o PC desligado.
// Nunca guarda respostas da API (dados privados).
const CACHE = "docuchat-shell-v4";
const BASE = ["/", "/icon.svg", "/manifest.webmanifest"];

// Descobre os ficheiros (com nome único) que o index.html usa e guarda-os também.
async function warm(cache, html) {
  const files = [...new Set(html.match(/\/assets\/[^"')\s]+/g) || [])];
  await Promise.all(files.map((f) => cache.match(f).then((hit) => hit || cache.add(f))));
}
async function refresh(cache, request) {
  const r = await fetch(request);
  if (r.ok) {
    await cache.put(request, r.clone());
    if (new URL(request.url).pathname === "/") await warm(cache, await r.clone().text());
  }
  return r;
}

self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(async (c) => { await c.addAll(BASE); await warm(c, await (await c.match("/")).text()); }));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api") || url.pathname.startsWith("/ics")) return;
  const isPage = e.request.mode === "navigate";
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(isPage ? "/" : e.request);
    if (url.pathname.startsWith("/assets/")) return hit || refresh(cache, e.request);  // nome único: nunca muda
    // Abre logo com a cópia guardada e atualiza por trás para a próxima vez.
    if (hit) { e.waitUntil(refresh(cache, isPage ? "/" : e.request).catch(() => {})); return hit; }
    return refresh(cache, isPage ? "/" : e.request);
  })());
});

// Lembretes push (o servidor envia título e texto; nada sensível além do que aparece no ecrã).
self.addEventListener("push", (e) => {
  let d = { title: "Personal Goat", body: "" };
  try { d = { ...d, ...e.data.json() }; } catch { /* sem corpo */ }
  e.waitUntil(self.registration.showNotification(d.title, { body: d.body, tag: d.tag, icon: "/icon.svg", badge: "/icon.svg", data: { url: d.url || "/" } }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((cs) => (cs.length ? cs[0].focus() : self.clients.openWindow(e.notification.data?.url || "/"))));
});
