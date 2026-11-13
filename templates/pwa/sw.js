{% load static %}// Streak Saver service worker. Caches only public static files and the offline
// page. Signed-in pages, POSTs and htmx requests are never handled or stored.
const CACHE_NAME = "streak-saver-v2";
const OFFLINE_URL = "/offline/";
const PRECACHE = [
  "/offline/",
  "{% static 'css/app.css' %}",
  "{% static 'js/htmx.min.js' %}",
  "{% static 'js/app.js' %}",
  "{% static 'fonts/figtree-latin-wght.woff2' %}",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(names.filter((n) => n !== CACHE_NAME).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || request.headers.get("HX-Request")) return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/static/")) {
    // Network first; the cached copy only when the network fails.
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
  } else if (request.mode === "navigate") {
    // Network only; the offline page only when the network fails.
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
  }
});
