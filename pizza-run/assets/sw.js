// Pizza Run – Service Worker: speichert das Spiel, damit es auch offline läuft.
// Die Cache-Version setzt build.sh bei jedem Build neu, damit Updates ankommen.
const CACHE = "pizzarun-VERSION";
const FILES = [
  "./",
  "index.html",
  /*FILES*/
];
// cache: "reload" = am Browser-Cache vorbei frisch laden, sonst landen alte Dateien im neuen Cache
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES.map((f) => new Request(f, { cache: "reload" })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  e.respondWith(
    caches.match(e.request, { ignoreSearch: true }).then((hit) =>
      hit || fetch(e.request).then((res) => {
        // Schriftart von Google Fonts für offline mitspeichern
        if ((res.ok || res.type === "opaque") && e.request.url.includes("fonts.g")) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy));
        }
        return res;
      })
    )
  );
});
