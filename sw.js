// Pizza Run – Service Worker: speichert das Spiel, damit es auch offline läuft.
// Die Cache-Version setzt build.sh bei jedem Build neu, damit Updates ankommen.
const CACHE = "pizzarun-20261128161451";
const FILES = [
  "./",
  "index.html",
  "assets/apple-touch-icon.png",
  "assets/icon-192.png",
  "assets/icon-512.png",
  "assets/sprites.png",
  "assets/style.css",
  "manifest.webmanifest",
  "pizza-run.js",
  "pizza-run_bg.wasm",
  "snippets/dioxus-cli-config-74c4aa43f52789a0/inline0.js",
  "snippets/dioxus-interpreter-js-20451f6aefec841d/inline0.js",
  "snippets/dioxus-interpreter-js-20451f6aefec841d/src/js/hydrate.js",
  "snippets/dioxus-interpreter-js-20451f6aefec841d/src/js/patch_console.js",
  "snippets/dioxus-interpreter-js-20451f6aefec841d/src/js/set_attribute.js",
  "snippets/dioxus-web-eae67878b22d6805/inline0.js",
  "snippets/dioxus-web-eae67878b22d6805/src/js/eval.js",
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
