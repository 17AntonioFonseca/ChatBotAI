// Guarda só o "casco" da app (ecrã, scripts, ícones) para abrir logo, mesmo com a rede lenta ou o PC desligado.
// Nunca guarda respostas da API (dados privados).
const CACHE = "docuchat-shell-v5";
const BASE = ["/", "/icon.svg", "/icon-192.png", "/apple-touch-icon.png", "/badge-96.png", "/manifest.webmanifest"];

// Os ficheiros (com nome único) que o index.html usa.
const assetsOf = (html) => [...new Set(html.match(/\/assets\/[^"')\s]+/g) || [])];
const warm = (cache, html) => Promise.all(assetsOf(html).map((f) => cache.match(f).then((hit) => hit || cache.add(f))));

async function refresh(cache, request) {
  const r = await fetch(request);
  if (r.ok) await cache.put(request, r.clone());
  return r;
}

// Traz a página inicial. Só a troca depois de ter os scripts novos guardados: offline abre sempre uma versão completa.
async function refreshPage(cache) {
  const r = await fetch("/", { cache: "no-cache" });
  if (!r.ok) return r;
  const html = await r.clone().text();
  const old = await cache.match("/").then((hit) => hit && hit.text());
  await warm(cache, html);
  await cache.put("/", r.clone());
  if (old && old !== html) {
    const keep = new Set([...assetsOf(html), ...assetsOf(old)]);  // a versão anterior ainda pode estar aberta
    for (const req of await cache.keys()) {
      const path = new URL(req.url).pathname;
      if (path.startsWith("/assets/") && !keep.has(path)) await cache.delete(req);
    }
    for (const c of await self.clients.matchAll({ type: "window", includeUncontrolled: true })) c.postMessage({ type: "update" });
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
    const fresh = isPage ? refreshPage(cache) : refresh(cache, e.request);
    if (!hit) return fresh;
    e.waitUntil(fresh.catch(() => {}));
    return hit;
  })());
});

self.addEventListener("message", (e) => {
  if (e.data?.type === "check") e.waitUntil(caches.open(CACHE).then(refreshPage).catch(() => {}));
});

// Lembretes push (o servidor envia título e texto; nada sensível além do que aparece no ecrã).
self.addEventListener("push", (e) => {
  let d = { title: "Personal Goat", body: "" };
  try { d = { ...d, ...e.data.json() }; } catch { /* sem corpo */ }
  e.waitUntil(self.registration.showNotification(d.title, { body: d.body, tag: d.tag, icon: "/icon-192.png", badge: "/badge-96.png", data: { url: d.url || "/" } }));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((cs) => (cs.length ? cs[0].focus() : self.clients.openWindow(e.notification.data?.url || "/"))));
});
