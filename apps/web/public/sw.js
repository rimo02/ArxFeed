self.addEventListener("install", (e) =>
  e.waitUntil(caches.open("pf-silver-v1").then((c) => c.add("/mark.svg"))),
);
self.addEventListener("fetch", (e) => {
  if (new URL(e.request.url).pathname === "/mark.svg")
    e.respondWith(
      caches
        .open("pf-silver-v1")
        .then((c) => c.match(e.request))
        .then((r) => r || fetch(e.request)),
    );
});
