// © 2026 Bui Cong Nguyen · solluxlabs.com — Starline Songs: offline page shell.
// Caches the page, the player and index.json so the player opens without a connection. Network first (an update shows
// at the next open), the cache only when the network fails or is slow. The songs themselves are never cached here:
// requests for songs/ go straight to the network (the browser's own cache and range requests stay as they are).
// tools/check.py checks that every file in SHELL exists.
const CACHE = 'starline-shell-v1';
const SHELL = [
  './',
  'index.json',
  'player/app.js',
  'player/style.css',
  'manifest.webmanifest',
  'player/icons/icon-192.png',
  'player/icons/icon-512.png',
  'player/icons/maskable-512.png',
  'player/icons/apple-touch-icon.png',
  'player/icons/favicon-32.png',
  'player/art/all-512.jpg',
  'player/art/en-512.jpg',
  'player/art/vi-512.jpg',
  'player/art/ko-512.jpg',
  'player/art/inst-512.jpg',
];
const NETWORK_WAIT_MS = 4000;

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL.map(p => new Request(p, { cache: 'reload' })))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith('starline-shell-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

const scope = new URL(self.registration.scope);
const shellUrls = new Set(SHELL.map(p => new URL(p, scope).href));

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== scope.origin) return;
  const isPage = req.mode === 'navigate' && url.href.startsWith(scope.href);
  const key = isPage ? new URL('./', scope).href : url.origin + url.pathname;
  if (!isPage && !shellUrls.has(key)) return; // songs/ and everything else: the network, untouched
  e.respondWith(networkFirst(req, key));
});

async function networkFirst(req, key) {
  const cache = await caches.open(CACHE);
  const net = fetch(req).then(res => {
    if (res && res.ok && res.type === 'basic') cache.put(key, res.clone()).catch(() => {});
    return res;
  });
  net.catch(() => {}); // handled below; keeps a late network failure quiet
  const slow = new Promise(resolve => setTimeout(resolve, NETWORK_WAIT_MS));
  try {
    const res = await Promise.race([net, slow.then(() => cache.match(key)).then(hit => hit || net)]);
    if (res) return res;
  } catch { /* offline: fall through to the cache */ }
  const hit = await cache.match(key);
  if (hit) return hit;
  return net; // nothing cached either: let the network error show
}
