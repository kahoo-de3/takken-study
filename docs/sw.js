/* 宅建 2027 学習ノート：オフライン用のサービスワーカー
   - アプリ本体（HTML/CSS/JS/アイコン）を端末に保存し、電波がなくても開けるようにする
   - 本体は「保存版をすぐ表示しつつ、裏で最新版を取り直す」（次回起動で更新が反映される）
   - 問題データ（data/ と GitHub API）はここでは扱わない（app.js が Cache Storage 'takken-data' に保存する） */
const SHELL = 'takken-shell-v1';
const CORE = ['./', 'index.html', 'manifest.webmanifest', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(SHELL).then(c => Promise.all(CORE.map(u => c.add(u).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('takken-shell-') && k !== SHELL).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;             // GitHub API などは素通し
  if (url.pathname.includes('/data/') || url.pathname.includes('/__data/')) return;  // 問題データは app.js に任せる
  e.respondWith(caches.open(SHELL).then(async c => {
    const isPage = req.mode === 'navigate';
    const cached = await c.match(isPage ? 'index.html' : req);
    const fresh = fetch(req).then(r => { if (r.ok) c.put(isPage ? 'index.html' : req, r.clone()); return r; }).catch(() => null);
    return cached || (await fresh) || new Response('オフラインです', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
  }));
});
