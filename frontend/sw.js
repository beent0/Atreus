// How long the server has before the cached shell is shown
const NETWORK_WAIT_MS = 3000;
const CACHE_NAME = 'atreus-cache-v132';
const ASSETS = [
  './',
  './index.html',
  './styles.css?v=81',
  './focus.js?v=6',
  './offline.js?v=9',
  './on-device.js?v=4',
  './auth.js?v=23',
  './app.js?v=113',
  './dates.js?v=1',
  './share.js?v=1',
  './unsent.js?v=3',
  './server-sync.js?v=1',
  './quick-add.js?v=3',
  './navigation.js?v=4',
  './task-lists.js?v=5',
  './calendar.js?v=2',
  './filters.js?v=2',
  './search.js?v=1',
  './activity.js?v=3',
  './matrix.js?v=2',
  './changes.js?v=3',
  './forms.js?v=6',
  './settings.js?v=3',
  './shortcuts.js?v=1',
  './assistant.js?v=3',
  './task-menu.js?v=3',
  './reminders.js?v=3',
  './focus-timer.js?v=3',
  './datefields.js?v=4',
  './js/year-layout.js?v=1',
  './year.js?v=12',
  './plan-year.js?v=6',
  './logbook.js?v=6',
  './motion.js?v=5',
  './review.js?v=4',
  './workload.js?v=4',
  './battery.js?v=4',
  './versions.js?v=2',
  './older-lines.js?v=1',
  './calendar-feed.js?v=1',
  './manifest.json',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './fonts/marcellus-400-latin.woff2',
  './fonts/marcellus-400-latin-ext.woff2',
  './fonts/figtree-latin.woff2',
  './fonts/figtree-latin-ext.woff2',
  './fonts/noto-sans-runic.woff2',
  './fonts/fontawesome/css/all.min.css',
  './fonts/fontawesome/webfonts/fa-solid-900.woff2',
  './fonts/fontawesome/webfonts/fa-regular-400.woff2',
  './fonts/fontawesome/webfonts/fa-brands-400.woff2'
];

// Install Event - cache core static shell
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      console.log('[Service Worker] Pre-caching static app shell');
      return cache.addAll(ASSETS);
    }).then(() => self.skipWaiting())
  );
});

// Activate Event - clean old caches
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME) {
            console.log('[Service Worker] Removing old cache:', key);
            return caches.delete(key);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

// Fetch Event - Network-First for App Shell so code changes apply immediately
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // Another host's answers are not part of the app.
  if (url.origin !== self.location.origin) return;

  // Bypass cache for API calls and WebSockets
  if (url.pathname.startsWith('/api') || url.pathname.startsWith('/ws') || event.request.url.includes('/api/')) {
    event.respondWith(fetch(event.request));
    return;
  }

  // The feed's address is a secret, and its answer is not part of the app.
  if (url.pathname.startsWith('/calendar/')) return;

  // What another app shared (manifest.json) is for the page alone: the server and the
  // cache are asked for the page without it
  const shared = event.request.mode === 'navigate'
    && ['title', 'text', 'url'].some((name) => url.searchParams.has(name));
  const request = shared ? new Request('./') : event.request;

  // Network-First for static assets so user gets latest updates immediately
  const network = fetch(request).then(async (networkResponse) => {
    // A proxy in front of a stopped server answers for it, with an error page
    if (networkResponse.status >= 500) {
      const cached = await caches.match(request);
      if (cached) return cached;
    }
    if (networkResponse && networkResponse.status === 200) {
      const responseClone = networkResponse.clone();
      caches.open(CACHE_NAME).then((cache) => {
        cache.put(request, responseClone);
      });
    }
    return shared ? new Response(networkResponse.body, networkResponse) : networkResponse;
  });
  // A server that does not answer must not leave the page blank: after a while the cached
  // copy is used, if there is one
  const late = new Promise((resolve) => setTimeout(resolve, NETWORK_WAIT_MS))
    .then(() => caches.match(request));

  event.respondWith(
    Promise.race([network, late.then((cached) => cached || network)])
      // Fallback to cache when offline
      .catch(() => caches.match(request))
  );
  // A late answer still refreshes the cache
  event.waitUntil(network.catch(() => {}));
});
