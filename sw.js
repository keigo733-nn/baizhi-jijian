/* 白紙技檢 service worker：讓網站沒網路也打得開
   - 網頁（index.html）和題庫目錄（data/index.json）：先連網拿最新的，連不上（或 4 秒沒回應）就用上次存的
   - 題庫、指紋、圖片：網址帶著版本（?v=…），內容不會變，存過就直接用；換版後的舊檔由網頁清掉
   - 其他（職類網頁 j/、同步、回報、統計）都不經過這裡
   快取名稱要跟 index.html 的 CACHE 一樣 */
const CACHE = 'bzjj-v1', SHELL = ['./', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'data/index.json'];
self.addEventListener('install', e => e.waitUntil((async () => {
  const c = await caches.open(CACHE);
  await Promise.all(SHELL.map(async u => { try { const r = await fetch(u, { cache: 'reload' }); if (r.ok) await c.put(new URL(u, self.registration.scope).href, r); } catch (err) {} }));
  self.skipWaiting();
})()));
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
async function fresh(req, key) {                       // 先連網，連不上用存的
  const c = await caches.open(CACHE), hit = await c.match(key), net = fetch(req).then(r => { if (r.ok) c.put(key, r.clone()); return r; });
  if (!hit) return net;
  return Promise.race([net.catch(() => hit), new Promise(ok => setTimeout(() => ok(hit), 4000))]).then(r => r.clone());
}
async function kept(req) {                             // 存過就用存的
  const c = await caches.open(CACHE), hit = await c.match(req); if (hit) return hit;
  const r = await fetch(req); if (r.ok) c.put(req, r.clone()); return r;
}
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const url = new URL(req.url), scope = new URL(self.registration.scope);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const rel = url.pathname.slice(scope.pathname.length);
  if (rel === '' || rel === 'index.html') e.respondWith(fresh(req, scope.href));
  else if (rel === 'data/index.json') e.respondWith(fresh(req, scope.href + rel));
  else if (/^data\/(b|img)\//.test(rel) && url.searchParams.get('v') || /^(manifest\.webmanifest|icon-\d+\.png)$/.test(rel)) e.respondWith(kept(req));
});
