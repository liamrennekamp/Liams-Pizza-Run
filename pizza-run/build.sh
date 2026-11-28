#!/bin/sh
# Baut Pizza Run ohne dioxus-cli: Sprites erzeugen → WASM bauen → dist/ füllen.
set -e
cd "$(dirname "$0")"
. "$HOME/.cargo/env"
python3 tools/gen_sprites.py
cargo build --target wasm32-unknown-unknown --release
wasm-bindgen --target web --no-typescript --out-dir dist target/wasm32-unknown-unknown/release/pizza-run.wasm
mkdir -p dist/assets
cp assets/sprites.svg assets/style.css dist/assets/
cat > dist/index.html <<'HTML'
<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Pizza Run – Lauf vor dem T-Rex!</title></head>
<body><div id="main"></div>
<script>
  // Spielfeld an die Fenstergröße anpassen (960x420 Basisauflösung)
  const fit = () => document.documentElement.style.setProperty("--fit",
    Math.min(1.6, (innerWidth - 32) / 980, (innerHeight - 40) / 560));
  addEventListener("resize", fit); fit();
</script>
<script type="module">import init from "./pizza-run.js"; init();</script>
</body></html>
HTML
echo "Fertig – dist/ ist aktuell."
