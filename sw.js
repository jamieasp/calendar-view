const CACHE_NAME = 'calendar-view-v10-clawjcal';
const ASSETS = [
  './',
  './index.html',
  './desktop.html',
  './manifest.webmanifest',
  './health-data.json',
  './coach-cap.js',
  './coach-plan.json',
  './icon-192.png',
  './icon-512.png',
  './maskable-512.png',
  './apple-touch-icon.png',
  './clawjcal-icon.png',
  './favicon.svg'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET' || request.headers.has('range')) return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (/\/media\/.*\.mp3$/i.test(url.pathname)) return;

  event.respondWith(
    fetch(request)
      .then(response => {
        if (response && response.status === 200 && response.type === 'basic') {
          const copy = response.clone();
          let cacheKey = request;
          if (url.searchParams.has('refresh')) {
            const clean = new URL(url.href);
            clean.searchParams.delete('refresh');
            cacheKey = clean.href;
          }
          caches.open(CACHE_NAME).then(cache => cache.put(cacheKey, copy)).catch(() => {});
        }
        return response;
      })
      .catch(() => caches.match(request, { ignoreSearch: true }))
  );
});
