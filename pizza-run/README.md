# Pizza Run (Dioxus)

Jump & Run im Pixellook: Du bist Pizzalieferant und rennst vor einem T-Rex weg.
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

Schwierigkeit: alle 18 s steigt das Level (max. 9) – schneller, dichtere Hindernisse,
Doppel-Hürden und Tauben auf Kopfhöhe (darunter am Boden bleiben!). `cargo test` lässt
einen Bot 3 Minuten spielen und prüft, dass alles schaffbar bleibt.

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

Alle Sprites stammen aus `assets/sprites.png` (Pixel-Art, RGBA mit transparentem Hintergrund
und Alphawerten für Lichtkanten, Schatten, Fenster- und Neon-Leuchten). Das Sheet und
`src/atlas.rs` werden von `tools/gen_sprites.py` erzeugt – Grafiken dort ändern, dann
`./build.sh` ausführen. `assets/pixel-pizza-assets.svg` ist die ursprüngliche Vorlage.
