# Pizza Run (Dioxus)

Jump & Run im Pixellook: Du bist Gigi, der Pizzalieferant, und rennst vor einem T-Rex weg.
Triffst du eine Hürde, stolperst du und der T-Rex holt auf. Pizzen bringen Punkte
und etwas Vorsprung zurück.

## Starten

```bash
# einmalig: Rust + WASM-Target + Dioxus-CLI
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
rustup target add wasm32-unknown-unknown
cargo install dioxus-cli --version "^0.7"   # dauert ein paar Minuten

# im Projektordner
dx serve --platform web --open
```

Steuerung: Leertaste / Pfeil hoch / W / Mausklick (kurz = kleiner Sprung, halten = großer Sprung).
Taste **M** (oder "TON AN/AUS" oben im Spiel) schaltet den Ton stumm.

Schwierigkeit: alle 18 s steigt das Level – wer Level 10 übersteht (3 Minuten), gewinnt
(„GESCHAFFT!“-Bildschirm mit Konfetti, Fanfare und 500 Liefer-Bonus). Pro Level wird es schneller, mit dichteren Hindernissen,
Doppel-Hürden und Tauben auf Kopfhöhe (darunter am Boden bleiben!). `cargo test` lässt
einen Bot alle 10 Level spielen und prüft, dass das Ziel schaffbar bleibt.

## Audio

8-Bit-Sound wird komplett live erzeugt (`assets/audio.js`, Web Audio API): Pulswellen,
Dreieck-Bass und Rausch-Drums wie bei alten Konsolen. Chiptune-Musik in A-Moll, die mit
jedem Level schneller wird, plus Effekte für Sprung, Landung, Pizza, Treffer, Warnung,
Level-Up und Game Over. Das Skript wird per `include_str!` in die WASM-Datei eingebettet.

### Ohne dioxus-cli bauen

```bash
./build.sh                      # Sprites erzeugen, WASM bauen, dist/ füllen
python3 -m http.server 8080 --directory dist
```

## Grafik

Die Spielwelt wird mit einem eigenen Canvas-Renderer gezeichnet (`src/render.rs`): ein
`<canvas>` in echter Bildschirmauflösung, Takt über `requestAnimationFrame`, Sprites auf ganze
Gerätepixel ausgerichtet (kein Flimmern), Lichteffekte einmal vorab gerendert. Nur Punkte,
Balken und Menüs sind HTML – und werden nur bei Änderungen aktualisiert.

Alle Sprites stammen aus `assets/sprites.png` (Pixel-Art, RGBA mit transparentem Hintergrund
und Alphawerten für Lichtkanten, Schatten, Fenster- und Neon-Leuchten). Das Sheet und
`src/atlas.rs` werden von `tools/gen_sprites.py` erzeugt – Grafiken dort ändern, dann
`./build.sh` ausführen. `assets/pixel-pizza-assets.svg` ist die ursprüngliche Vorlage.

## Handy: Android-App und Web-App (iPhone)

Das Spiel läuft auf dem Handy im Querformat; Tippen = springen (kurz tippen = kleiner,
halten = großer Sprung). Der Rekord wird gespeichert.

### Android-APK

```bash
./android/build-apk.sh          # → PizzaRun.apk (signiert, ca. 400 KB)
```

Braucht JDK 17 (`~/.jdks`) und das Android SDK (`~/Library/Android/sdk`, Pakete
`build-tools;34.0.0` und `platforms;android-34`) – kein Gradle, kein Android Studio.
Die App ist ein Vollbild-WebView (`android/src/de/pizzarun/MainActivity.java`), das `dist/`
aus dem APK lädt; läuft offline. Signierschlüssel: `~/.android/pizzarun-release.jks`
(+ `.pass`) – **gut aufheben**, Updates gehen nur mit demselben Schlüssel.

Neueste APK zum Herunterladen: **https://github.com/liamrennekamp/Liams-Pizza-Run/releases/latest**
(neue Version: `./android/build-apk.sh`, dann `gh release create v1.0.X PizzaRun.apk`).
Oder die APK direkt weitergeben (z. B. per WhatsApp/Telegram/Drive). Beim Öffnen fragt Android einmal,
ob die App „aus unbekannten Quellen“ installiert werden darf.

### Web-App für iPhone (und Android)

`dist/` ist eine installierbare Web-App (Manifest, Icons, Service Worker für offline).
Live unter **https://liamrennekamp.github.io/Liams-Pizza-Run/** – Freunde öffnen den Link
in Safari → Teilen → „Zum Home-Bildschirm“. Updates veröffentlichen:

```bash
./deploy-pages.sh               # baut dist/ und schiebt es auf den Branch gh-pages
```
