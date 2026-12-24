// =============================================================================
// TechToYou POS Service Worker
// Enables pos.html to load & reload offline with cached shell & public product
// images while keeping private API calls and private media uncached.
// =============================================================================
'use strict';

const SHELL_CACHE = 'techtoyou-pos-shell-v1';
const ASSET_CACHE = 'techtoyou-pos-assets-v1';

const SHELL_URLS = [
  '/pos.html',
  '/pos.css',
  '/pos.js',
  '/offline-queue.js'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE)
      .then((cache) => cache.addAll(SHELL_URLS))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((k) => k !== SHELL_CACHE && k !== ASSET_CACHE)
          .map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

function isPrivateResponse(response) {
  if (!response || !response.ok) return true;
  const cc = String(response.headers.get('Cache-Control') || '').toLowerCase();
  return cc.includes('private') || cc.includes('no-store');
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (!req || req.method !== 'GET') return;

  const url = new URL(req.url);

  // Opportunistic cache for Google Fonts / Material Icons so offline UI stays crisp
  if (url.origin === 'https://fonts.googleapis.com' || url.origin === 'https://fonts.gstatic.com') {
    event.respondWith(
      caches.open(ASSET_CACHE).then((cache) =>
        cache.match(req).then((cached) => {
          const netFetch = fetch(req).then((res) => {
            if (res && (res.ok || res.type === 'opaque')) {
              cache.put(req, res.clone()).catch(() => {});
            }
            return res;
          }).catch(() => cached);
          return cached || netFetch;
        })
      )
    );
    return;
  }

  if (url.origin !== self.location.origin) return;

  // Never intercept/cache private/auth/dynamic APIs (except public product images at /api/media/hash/*)
  if (url.pathname.startsWith('/api/')) {
    if (url.pathname.startsWith('/api/media/hash/')) {
      event.respondWith(
        caches.open(ASSET_CACHE).then((cache) =>
          fetch(req).then((res) => {
            // Only cache public product images (never private order/warranty photos!)
            if (res && res.ok && !isPrivateResponse(res)) {
              cache.put(req, res.clone()).catch(() => {});
            }
            return res;
          }).catch(() => cache.match(req))
        )
      );
    }
    return;
  }

  // Static product images & assets: cache-first with background refresh
  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(
      caches.open(ASSET_CACHE).then((cache) =>
        cache.match(req).then((cached) => {
          const netFetch = fetch(req).then((res) => {
            if (res && res.ok) {
              cache.put(req, res.clone()).catch(() => {});
            }
            return res;
          }).catch(() => cached);
          return cached || netFetch;
        })
      )
    );
    return;
  }

  // POS App Shell (pos.html, pos.css, pos.js, offline-queue.js): Network-first with Cache fallback
  const isPosNav = req.mode === 'navigate' && (url.pathname === '/pos.html' || url.pathname === '/pos.html/');
  const isPosShellAsset = SHELL_URLS.includes(url.pathname);
  if (isPosNav || isPosShellAsset) {
    event.respondWith(
      caches.open(SHELL_CACHE).then((cache) =>
        fetch(req)
          .then((res) => {
            if (res && res.ok) {
              cache.put(isPosNav ? '/pos.html' : url.pathname, res.clone()).catch(() => {});
            }
            return res;
          })
          .catch(() => cache.match(isPosNav ? '/pos.html' : url.pathname))
      )
    );
  }
});
