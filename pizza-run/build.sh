#!/bin/sh
# Baut Pizza Run ohne dioxus-cli: Sprites erzeugen → WASM bauen → dist/ füllen.
# dist/ ist eine fertige Web-App (PWA) – einfach auf einen Webserver legen.
set -e
cd "$(dirname "$0")"
. "$HOME/.cargo/env"
python3 tools/gen_sprites.py
cargo build --target wasm32-unknown-unknown --release
rm -rf dist
wasm-bindgen --target web --no-typescript --out-dir dist target/wasm32-unknown-unknown/release/pizza-run.wasm
mkdir -p dist/assets
cp assets/sprites.png assets/style.css assets/icon-192.png assets/icon-512.png assets/apple-touch-icon.png dist/assets/
cp assets/manifest.webmanifest dist/
# Service Worker mit neuer Version, damit installierte Apps Updates bekommen
FILES=$(cd dist && find . -type f ! -name sw.js ! -name index.html | sed 's|^\./||' | sort | sed 's/.*/  "&",/')
python3 - "$FILES" <<'PY'
import sys, time
sw = open("assets/sw.js").read().replace("VERSION", time.strftime("%Y%m%d%H%M%S"))
sw = sw.replace("  /*FILES*/", sys.argv[1])
open("dist/sw.js", "w").write(sw)
PY
cat > dist/index.html <<'HTML'
<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Pizza Run – Lauf vor dem T-Rex davon!</title>
<meta name="description" content="Hilf Gigi, die Pizza zu liefern – und lass dich nicht vom T-Rex fressen!">
<meta name="theme-color" content="#0b1020">
<!-- Link-Vorschau (WhatsApp, iMessage, Discord …) -->
<meta property="og:type" content="website">
<meta property="og:title" content="Pizza Run – Lauf vor dem T-Rex davon!">
<meta property="og:description" content="Hilf Gigi, die Pizza zu liefern – und lass dich nicht vom T-Rex fressen!">
<meta property="og:url" content="https://liamrennekamp.github.io/Liams-Pizza-Run/">
<meta property="og:image" content="https://liamrennekamp.github.io/Liams-Pizza-Run/assets/icon-512.png">
<meta name="twitter:card" content="summary">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" href="assets/icon-192.png">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta name="apple-mobile-web-app-title" content="Pizza Run">
<style>html,body{margin:0;height:100%;background:#0b1020}</style>
</head>
<body><div id="main"></div>
<div class="rotate"><div class="phone"></div><div>BITTE DAS HANDY<br>QUER HALTEN</div></div>
<script>
  // Spielfeld an die Fenstergröße anpassen (960x420 Basisauflösung).
  // Kleine Bildschirme (Handy): Titel weg, Spielfeld füllt den Schirm.
  const fit = () => {
    const w = innerWidth, h = innerHeight, root = document.documentElement;
    const small = h < 640 || w < 760;
    root.classList.toggle("compact", small);
    root.classList.toggle("portrait", small && h > w && matchMedia("(pointer: coarse)").matches);
    window.pizzaFit = small
      ? Math.min(w / 960, h / 420)
      : Math.min(1.6, (w - 32) / 980, (h - 40) / 560);
    root.style.setProperty("--fit", window.pizzaFit);
  };
  addEventListener("resize", fit); addEventListener("orientationchange", fit); fit();
  // Offline-Unterstützung (nicht nötig in der Android-App, dort liegt alles schon im APK)
  if ("serviceWorker" in navigator && location.protocol === "https:" && !/PizzaRunApp/.test(navigator.userAgent))
    navigator.serviceWorker.register("sw.js").catch(() => {});
</script>
<script type="module">import init from "./pizza-run.js"; init();</script>
</body></html>
HTML
echo "Fertig – dist/ ist aktuell."
