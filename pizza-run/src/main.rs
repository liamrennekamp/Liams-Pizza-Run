//! Pizza Run – ein Jump & Run im Pixellook, geschrieben mit Dioxus.
//! Du bist Pizzalieferant und rennst vor einem T-Rex davon.
//! Jede Hürde, die du triffst, bremst dich – und der T-Rex holt auf.

use dioxus::prelude::*;

mod atlas;

// Alle Grafiken stammen aus dem Asset-Sheet; einzelne Sprites werden per
// CSS-Ausschnitt (background-position) aus dem Sheet herausgeschnitten.
const SHEET: &str = "assets/sprites.png";
const STYLE: &str = "assets/style.css";

// ---------- Spielkonstanten ----------
const W: f64 = 960.0; // Breite des Spielfelds
const GROUND_Y: f64 = 340.0; // y-Position des Bodens
const PLAYER_X: f64 = 300.0; // feste x-Position des Lieferanten
const GRAVITY: f64 = 2600.0;
const JUMP_V: f64 = 980.0;
const SHORT_HOP_V: f64 = 430.0; // kurzes Antippen = kleiner Sprung
const GAP_START: f64 = 170.0; // Startabstand zum T-Rex
const GAP_MAX: f64 = 230.0;
const GAP_RECOVER: f64 = 5.0; // Pixel pro Sekunde, die man zurückgewinnt (sinkt pro Level)
const HIT_PENALTY: f64 = 80.0; // so viel holt der T-Rex pro Treffer auf
const PIZZA_BONUS: f64 = 14.0;
const SPEED_START: f64 = 420.0;
const SPEED_GAIN: f64 = 11.0; // Beschleunigung pro Sekunde
const SPEED_MAX: f64 = 920.0;
const LEVEL_TIME: f64 = 18.0; // alle 18 s ein Level höher
const MAX_LEVEL: u32 = 9;

// ---------- Sprites aus dem Asset-Sheet ----------
#[derive(Clone, Copy)]
struct Sprite {
    x: f64,
    y: f64,
    w: f64,
    h: f64,
    s: f64,
}

impl Sprite {
    const fn new(x: f64, y: f64, w: f64, h: f64, s: f64) -> Self {
        Sprite { x, y, w, h, s }
    }
    fn w(&self) -> f64 {
        self.w * self.s
    }
    fn h(&self) -> f64 {
        self.h * self.s
    }
    /// CSS für ein absolut positioniertes Element, das genau diesen Ausschnitt zeigt.
    fn style(&self, left: f64, top: f64, extra: &str) -> String {
        format!(
            "left:{:.1}px;top:{:.1}px;width:{:.1}px;height:{:.1}px;\
             background-size:{:.1}px {:.1}px;background-position:{:.1}px {:.1}px;{}",
            left,
            top,
            self.w(),
            self.h(),
            atlas::SHEET_W * self.s,
            atlas::SHEET_H * self.s,
            -self.x * self.s,
            -self.y * self.s,
            extra
        )
    }
}

/// Pixel-Art-Skalierung: 1 Sheet-Pixel = 3 Bildschirm-Pixel
const PX: f64 = 3.0;
const fn spr(r: (f64, f64, f64, f64)) -> Sprite {
    Sprite::new(r.0, r.1, r.2, r.3, PX)
}

const COURIER_RUN: [Sprite; 4] = [
    spr(atlas::COURIER_RUN_0),
    spr(atlas::COURIER_RUN_1),
    spr(atlas::COURIER_RUN_2),
    spr(atlas::COURIER_RUN_3),
];
const COURIER_JUMP: Sprite = spr(atlas::COURIER_JUMP);
const COURIER: Sprite = COURIER_RUN[0];
const REX_RUN: [Sprite; 3] = [spr(atlas::REX_RUN_0), spr(atlas::REX_RUN_1), spr(atlas::REX_RUN_2)];
const REX: Sprite = REX_RUN[0];
const CRATE: Sprite = spr(atlas::CRATE);
const BARRIER: Sprite = spr(atlas::BARRIER);
const HYDRANT: Sprite = spr(atlas::HYDRANT);
const CONE: Sprite = spr(atlas::CONE);
const PIZZA: Sprite = spr(atlas::PIZZA);
const PIGEON: [Sprite; 2] = [spr(atlas::PIGEON_0), spr(atlas::PIGEON_1)];
const LAMP: Sprite = spr(atlas::LAMP);
const SKYLINE_FAR: Sprite = spr(atlas::SKYLINE_FAR);
const CITY: Sprite = spr(atlas::CITY);
const GROUND: Sprite = spr(atlas::GROUND);
const LAMP_SPACING: f64 = 520.0;

/// top-Position, damit ein Sprite mit seiner untersten Farbzeile auf `ground` steht
/// (die letzte Zeile jedes Sprites ist die Outline).
fn stand_top(s: Sprite, ground: f64) -> f64 {
    ground - s.h() + PX
}

// ---------- Sound ----------
/// Ereignisse, die einen 8-Bit-Sound auslösen (abgespielt von assets/audio.js)
#[derive(Clone, Copy, PartialEq, Debug)]
enum Sfx {
    Start,
    Jump,
    Land,
    Pizza,
    Hit,
    Warn,
    LevelUp,
    GameOver,
}

/// Führt ein Stück JavaScript aus (nur im Browser) und liefert ggf. einen bool zurück.
fn audio_js(code: &str) -> Option<bool> {
    #[cfg(target_arch = "wasm32")]
    {
        js_sys::eval(code).ok().and_then(|v| v.as_bool())
    }
    #[cfg(not(target_arch = "wasm32"))]
    {
        let _ = code;
        None
    }
}

/// Volle URL des Sprite-Sheets (relativ zur Seite), damit das Spiel auch in
/// Unterordnern läuft, z. B. auf GitHub Pages unter /Liams-Pizza-Run/.
fn sheet_url() -> &'static str {
    static URL: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    URL.get_or_init(|| {
        #[cfg(target_arch = "wasm32")]
        {
            js_sys::eval(&format!("new URL('{SHEET}', document.baseURI).href"))
                .ok()
                .and_then(|v| v.as_string())
                .unwrap_or_else(|| SHEET.to_string())
        }
        #[cfg(not(target_arch = "wasm32"))]
        {
            SHEET.to_string()
        }
    })
}

/// Rekord dauerhaft im Browser bzw. in der App speichern (localStorage).
fn load_best() -> u32 {
    #[cfg(target_arch = "wasm32")]
    {
        js_sys::eval("(() => { try { return +localStorage.getItem('pizzarun-best') || 0 } catch (e) { return 0 } })()")
            .ok()
            .and_then(|v| v.as_f64())
            .map(|v| v.max(0.0) as u32)
            .unwrap_or(0)
    }
    #[cfg(not(target_arch = "wasm32"))]
    {
        0
    }
}

fn save_best(best: u32) {
    #[cfg(target_arch = "wasm32")]
    {
        let _ = js_sys::eval(&format!("try {{ localStorage.setItem('pizzarun-best', '{best}') }} catch (e) {{}}"));
    }
    #[cfg(not(target_arch = "wasm32"))]
    {
        let _ = best;
    }
}

fn play_sound(e: Sfx, level: u32) {
    let name = match e {
        Sfx::Start => "start",
        Sfx::Jump => "jump",
        Sfx::Land => "land",
        Sfx::Pizza => "pizza",
        Sfx::Hit => "hit",
        Sfx::Warn => "warn",
        Sfx::LevelUp => "levelup",
        Sfx::GameOver => "gameover",
    };
    audio_js(&format!("window.pizzaAudio && pizzaAudio.play('{name}')"));
    match e {
        Sfx::Start => {
            audio_js("window.pizzaAudio && (pizzaAudio.tempo(1), pizzaAudio.music(true))");
        }
        // Musik wird mit jedem Level etwas schneller
        Sfx::LevelUp => {
            audio_js(&format!("window.pizzaAudio && pizzaAudio.tempo({:.2})", 1.0 + 0.06 * (level as f64 - 1.0)));
        }
        Sfx::GameOver => {
            audio_js("window.pizzaAudio && pizzaAudio.music(false)");
        }
        _ => {}
    }
}

// ---------- Spielzustand ----------
#[derive(Clone, Copy, PartialEq)]
enum Phase {
    Start,
    Running,
    Over,
}

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Crate,
    Barrier,
    Hydrant,
    Cone,
    Pigeon,
}

impl Kind {
    fn sprite(self) -> Sprite {
        match self {
            Kind::Crate => CRATE,
            Kind::Barrier => BARRIER,
            Kind::Hydrant => HYDRANT,
            Kind::Cone => CONE,
            Kind::Pigeon => PIGEON[0],
        }
    }
    /// zufälliges Boden-Hindernis
    fn random() -> Kind {
        let r = rand();
        if r < 0.3 {
            Kind::Crate
        } else if r < 0.55 {
            Kind::Barrier
        } else if r < 0.75 {
            Kind::Hydrant
        } else {
            Kind::Cone
        }
    }
}

#[derive(Clone)]
struct Obstacle {
    id: u64,
    kind: Kind,
    x: f64,
    alt: f64, // Flughöhe (0 = am Boden)
    hit: bool,
    fly_y: f64,
    fly_vy: f64,
    rot: f64,
}

#[derive(Clone)]
struct Pizza {
    id: u64,
    x: f64,
    y: f64, // Höhe über dem Boden
}

#[derive(Clone)]
struct Game {
    phase: Phase,
    time: f64,
    run_time: f64,
    speed: f64,
    dist: f64,
    height: f64, // Höhe des Spielers über dem Boden
    vy: f64,
    on_ground: bool,
    gap: f64, // Abstand T-Rex -> Spieler
    stumble: f64,
    shake: f64,
    obstacles: Vec<Obstacle>,
    pizzas: Vec<Pizza>,
    next_id: u64,
    spawn_in: f64,
    pizza_count: u32,
    hits: u32,
    best: u32,
    over_timer: f64,
    level: u32,
    level_flash: f64,
    warned: bool,
    events: Vec<Sfx>,
}

#[cfg(target_arch = "wasm32")]
fn rand() -> f64 {
    js_sys::Math::random()
}

/// Für Tests auf dem Rechner (ohne Browser): einfacher Pseudo-Zufall
#[cfg(not(target_arch = "wasm32"))]
fn rand() -> f64 {
    use std::cell::Cell;
    thread_local!(static SEED: Cell<u64> = const { Cell::new(0x2545_F491_4F6C_DD1D) });
    SEED.with(|s| {
        let mut x = s.get();
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        s.set(x);
        (x >> 11) as f64 / (1u64 << 53) as f64
    })
}

impl Game {
    fn new(best: u32) -> Self {
        Game {
            phase: Phase::Start,
            time: 0.0,
            run_time: 0.0,
            speed: SPEED_START,
            dist: 0.0,
            height: 0.0,
            vy: 0.0,
            on_ground: true,
            gap: GAP_START,
            stumble: 0.0,
            shake: 0.0,
            obstacles: Vec::new(),
            pizzas: Vec::new(),
            next_id: 0,
            spawn_in: 500.0,
            pizza_count: 0,
            hits: 0,
            best,
            over_timer: 0.0,
            level: 1,
            level_flash: 0.0,
            warned: false,
            events: Vec::new(),
        }
    }

    fn score(&self) -> u32 {
        (self.dist / 30.0) as u32 + self.pizza_count * 25
    }

    /// Springen / Starten / Neustarten
    fn press(&mut self) {
        match self.phase {
            Phase::Start => {
                self.phase = Phase::Running;
                self.events.push(Sfx::Start);
            }
            Phase::Running => {
                if self.on_ground {
                    self.vy = JUMP_V;
                    self.on_ground = false;
                    self.events.push(Sfx::Jump);
                }
            }
            Phase::Over => {
                if self.over_timer > 0.7 {
                    *self = Game::new(self.best);
                    self.phase = Phase::Running;
                    self.events.push(Sfx::Start);
                }
            }
        }
    }

    /// Taste losgelassen: Sprung abkürzen (variable Sprunghöhe)
    fn release(&mut self) {
        if self.vy > SHORT_HOP_V {
            self.vy = SHORT_HOP_V;
        }
    }

    fn id(&mut self) -> u64 {
        self.next_id += 1;
        self.next_id
    }

    fn push_obstacle(&mut self, kind: Kind, x: f64, alt: f64) {
        let id = self.id();
        self.obstacles.push(Obstacle { id, kind, x, alt, hit: false, fly_y: 0.0, fly_vy: 0.0, rot: 0.0 });
    }

    fn update(&mut self, dt: f64) {
        self.time += dt;
        self.shake = (self.shake - dt).max(0.0);

        match self.phase {
            Phase::Start => return,
            Phase::Over => {
                self.over_timer += dt;
                // Der T-Rex schnappt zu
                self.gap = (self.gap - 260.0 * dt).max(-70.0);
                return;
            }
            Phase::Running => {}
        }

        self.run_time += dt;
        self.speed = (SPEED_START + self.run_time * SPEED_GAIN).min(SPEED_MAX);
        let eff = if self.stumble > 0.0 { self.speed * 0.5 } else { self.speed };
        self.level_flash = (self.level_flash - dt).max(0.0);
        let level = (1 + (self.run_time / LEVEL_TIME) as u32).min(MAX_LEVEL);
        if level > self.level {
            self.level = level;
            self.level_flash = 1.6;
            self.events.push(Sfx::LevelUp);
        }
        self.stumble = (self.stumble - dt).max(0.0);

        self.dist += eff * dt;

        // Sprungphysik
        if !self.on_ground {
            self.vy -= GRAVITY * dt;
            self.height += self.vy * dt;
            if self.height <= 0.0 {
                self.height = 0.0;
                self.vy = 0.0;
                self.on_ground = true;
                self.events.push(Sfx::Land);
            }
        }

        // Hitbox des Spielers
        let px1 = PLAYER_X + 9.0 * PX;
        let px2 = PLAYER_X + 22.0 * PX;
        let pbottom = GROUND_Y - self.height;
        let ptop = pbottom - COURIER.h() + 3.0 * PX;

        // Hindernisse bewegen + Kollision
        let mut got_hit = false;
        for o in self.obstacles.iter_mut() {
            o.x -= eff * dt;
            if o.kind == Kind::Pigeon && !o.hit {
                o.x -= 70.0 * dt; // Tauben fliegen dir entgegen
            }
            let s = o.kind.sprite();
            if o.hit {
                // weggeschleudertes Hindernis
                o.fly_vy -= GRAVITY * dt;
                o.fly_y += o.fly_vy * dt;
                o.x += eff * 0.7 * dt;
                o.rot += 540.0 * dt;
            } else {
                let inset = if o.kind == Kind::Pigeon { 3.0 * PX } else { 2.0 * PX };
                let ox1 = o.x + inset;
                let ox2 = o.x + s.w() - inset;
                let obottom = GROUND_Y - o.alt;
                let otop = obottom - s.h() + 3.0 * PX;
                if px2 > ox1 && px1 < ox2 && pbottom > otop && ptop < obottom {
                    o.hit = true;
                    o.fly_vy = 650.0;
                    got_hit = true;
                }
            }
        }
        if got_hit {
            self.events.push(Sfx::Hit);
            self.hits += 1;
            self.gap -= HIT_PENALTY;
            self.stumble = 0.8;
            self.shake = 0.3;
        }
        self.obstacles.retain(|o| o.x > -200.0 && o.fly_y > -400.0);

        // Pizzen einsammeln
        let mut collected = 0;
        self.pizzas.retain_mut(|p| {
            p.x -= eff * dt;
            let top = GROUND_Y - p.y - PIZZA.h();
            let bottom = GROUND_Y - p.y;
            let hit = px2 > p.x && px1 < p.x + PIZZA.w() && pbottom > top && ptop < bottom;
            if hit {
                collected += 1;
            }
            !hit && p.x > -100.0
        });
        if collected > 0 {
            self.events.push(Sfx::Pizza);
            self.pizza_count += collected;
            self.gap = (self.gap + PIZZA_BONUS * collected as f64).min(GAP_MAX);
        }

        // Neue Hindernisse / Pizzen erzeugen
        self.spawn_in -= eff * dt;
        if self.spawn_in <= 0.0 {
            let lvl = self.level as f64;
            let x0 = W + 40.0;
            let kind = if self.level >= 2 && rand() < 0.22 { Kind::Pigeon } else { Kind::random() };
            let alt = if kind == Kind::Pigeon { 100.0 + rand() * 18.0 } else { 0.0 };
            self.push_obstacle(kind, x0, alt);
            // Ab Level 2: Doppel-Hindernisse, die einen vollen Sprung brauchen
            let mut extra = 0.0;
            if kind != Kind::Pigeon && self.level >= 2 && rand() < (0.08 + 0.04 * lvl).min(0.35) {
                let x2 = x0 + kind.sprite().w() + 34.0 + rand() * 30.0;
                self.push_obstacle(Kind::random(), x2, 0.0);
                extra = x2 - x0;
            }
            // Abstand schrumpft mit dem Level, bleibt aber immer schaffbar
            let tight = (1.0 - 0.05 * (lvl - 1.0)).max(0.65);
            let gap = (self.speed * (0.75 + rand() * 0.8) * tight + 110.0).max(self.speed * 0.95 + 80.0);
            self.spawn_in = extra + gap;
            if rand() < 0.5 {
                let id = self.id();
                let y = if rand() < 0.5 { 30.0 } else { 130.0 + rand() * 40.0 };
                self.pizzas.push(Pizza { id, x: x0 + self.spawn_in * 0.5, y });
            }
        }

        // Der T-Rex: holt bei Treffern auf, fällt sonst langsam zurück
        if self.stumble <= 0.0 {
            let recover = GAP_RECOVER * (1.0 - 0.08 * (self.level as f64 - 1.0)).max(0.3);
            self.gap = (self.gap + recover * dt).min(GAP_MAX);
        }
        let danger = self.gap / GAP_MAX < 0.35;
        if danger && !self.warned {
            self.events.push(Sfx::Warn);
        }
        self.warned = danger;
        if self.gap <= 0.0 {
            self.events.push(Sfx::GameOver);
            self.phase = Phase::Over;
            self.over_timer = 0.0;
            self.shake = 0.5;
            self.best = self.best.max(self.score());
        }
    }
}

fn main() {
    // 8-Bit-Audio-Engine (JavaScript) einbetten – funktioniert mit dx und mit build.sh
    #[cfg(target_arch = "wasm32")]
    let _ = js_sys::eval(include_str!("../assets/audio.js"));
    dioxus::launch(App);
}

#[component]
fn App() -> Element {
    let mut game = use_signal(|| Game::new(load_best()));
    let mut muted = use_signal(|| audio_js("window.pizzaAudio ? pizzaAudio.isMuted() : false").unwrap_or(false));
    let mut toggle_mute = move || {
        if let Some(m) = audio_js("window.pizzaAudio && pizzaAudio.toggleMute()") {
            muted.set(m);
        }
    };

    // Game-Loop (~60 FPS)
    use_future(move || async move {
        let mut last = js_sys::Date::now();
        loop {
            gloo_timers::future::TimeoutFuture::new(16).await;
            let now = js_sys::Date::now();
            let dt = ((now - last) / 1000.0).clamp(0.0, 0.05);
            last = now;
            let (events, level, best) = {
                let mut g = game.write();
                g.update(dt);
                (std::mem::take(&mut g.events), g.level, g.best)
            };
            for e in events {
                if e == Sfx::GameOver {
                    save_best(best);
                }
                play_sound(e, level);
            }
        }
    });

    let g = game.read();
    let t = g.time;
    let running = g.phase == Phase::Running;

    // --- Himmel: funkelnde Sterne + langsam ziehende Wolken ---
    let stars: Vec<String> = (0..46)
        .map(|i| {
            let x = (i * 137 + 31) % 960;
            let y = (i * 53 + 11) % 175;
            let size = if i % 5 == 0 { 3 } else if i % 3 == 0 { 2 } else { 1 };
            let delay = (i * 37 % 30) as f64 / 10.0;
            let dur = 1.8 + (i % 7) as f64 * 0.4;
            format!(
                "left:{x}px;top:{y}px;width:{size}px;height:{size}px;\
                 animation-duration:{dur:.1}s;animation-delay:-{delay:.1}s;"
            )
        })
        .collect();
    let clouds: Vec<String> = (0..4)
        .map(|i| {
            let x = (i as f64 * 340.0 - g.dist * 0.03 - t * 6.0).rem_euclid(1300.0) - 220.0;
            let y = 34.0 + (i * 37 % 70) as f64;
            let w = 150.0 + (i * 53 % 90) as f64;
            format!("left:{x:.1}px;top:{y:.0}px;width:{w:.0}px;height:{:.0}px;", w * 0.26)
        })
        .collect();

    // --- Parallax-Ebenen ---
    let far_off = (g.dist * 0.06) % SKYLINE_FAR.w();
    let far_top = GROUND_Y - 22.0 - SKYLINE_FAR.h();
    let fars: Vec<String> = (0..2)
        .map(|i| SKYLINE_FAR.style(i as f64 * SKYLINE_FAR.w() - far_off, far_top, ""))
        .collect();
    let city_off = (g.dist * 0.22) % CITY.w();
    let city_top = GROUND_Y - 4.0 - CITY.h();
    let cities: Vec<String> = (0..2)
        .map(|i| CITY.style(i as f64 * CITY.w() - city_off, city_top, ""))
        .collect();
    let ground_off = g.dist % GROUND.w();
    let ground_top = GROUND_Y - 2.0 * PX;
    let grounds: Vec<String> = (0..11)
        .map(|i| GROUND.style(i as f64 * GROUND.w() - ground_off, ground_top, ""))
        .collect();

    // --- Straßenlaternen mit Lichtkegel ---
    let lamp_off = g.dist % LAMP_SPACING;
    let lamps: Vec<(String, String)> = (0..3)
        .map(|i| {
            let x = i as f64 * LAMP_SPACING - lamp_off + 120.0;
            let top = stand_top(LAMP, ground_top + PX);
            let bulb_x = x + 11.0 * PX;
            let bulb_y = top + 9.5 * PX;
            let cone = format!(
                "left:{:.1}px;top:{:.1}px;height:{:.1}px;",
                bulb_x - 80.0,
                bulb_y,
                GROUND_Y + 8.0 - bulb_y
            );
            (LAMP.style(x, top, ""), cone)
        })
        .collect();

    // --- Pizzen (mit Schatten) ---
    let pizzas: Vec<(u64, String, String)> = g
        .pizzas
        .iter()
        .map(|p| {
            let bob = (t * 5.0 + p.id as f64).sin() * 4.0;
            let sc = (1.0 - p.y / 220.0).clamp(0.3, 1.0);
            let sw = PIZZA.w() * 0.8 * sc;
            let shadow = format!(
                "left:{:.1}px;top:{:.1}px;width:{sw:.1}px;opacity:{:.2};",
                p.x + PIZZA.w() / 2.0 - sw / 2.0,
                GROUND_Y - 5.0,
                sc * 0.7
            );
            (p.id, PIZZA.style(p.x, GROUND_Y - p.y - PIZZA.h() + bob, ""), shadow)
        })
        .collect();

    // --- Hindernisse (mit Schatten) ---
    let obstacles: Vec<(u64, String, String)> = g
        .obstacles
        .iter()
        .map(|o| {
            let s = o.kind.sprite();
            let extra = if o.hit {
                format!("transform:rotate({:.0}deg);opacity:0.75;", o.rot)
            } else {
                String::new()
            };
            let s = if o.kind == Kind::Pigeon { PIGEON[((t * 9.0) as usize + o.id as usize) % 2] } else { s };
            let sc = (1.0 - (o.fly_y + o.alt) / 200.0).clamp(0.0, 1.0);
            let sw = s.w() * 1.15 * sc;
            let shadow = format!(
                "left:{:.1}px;top:{:.1}px;width:{sw:.1}px;opacity:{sc:.2};",
                o.x + s.w() / 2.0 - sw / 2.0,
                GROUND_Y - 5.0
            );
            (o.id, s.style(o.x, stand_top(s, GROUND_Y - o.alt) - o.fly_y, &extra), shadow)
        })
        .collect();

    // --- Spieler: Lauf-Animation mit 4 Frames ---
    let run_frame = ((g.dist / 34.0) as usize) % 4;
    let frame = if g.phase == Phase::Over || !g.on_ground {
        COURIER_JUMP
    } else if running {
        COURIER_RUN[run_frame]
    } else {
        COURIER_RUN[1]
    };
    let bob = if running && g.on_ground && run_frame % 2 == 1 { -PX } else { 0.0 };
    let tilt = match g.phase {
        Phase::Over => "transform:rotate(-80deg) translateX(-20px);".to_string(),
        _ if !g.on_ground => format!("transform:rotate({:.0}deg);", (-g.vy / 90.0).clamp(-12.0, 12.0)),
        _ if running => "transform:rotate(3deg);".to_string(),
        _ => String::new(),
    };
    let player_style = frame.style(PLAYER_X, stand_top(frame, GROUND_Y) - g.height + bob, &tilt);
    let player_class = if g.stumble > 0.0 { "spr blink" } else { "spr" };
    let sh = (1.0 - g.height / 260.0).clamp(0.35, 1.0);
    let sh_w = 50.0 * sh;
    let player_shadow = format!(
        "left:{:.1}px;top:{:.1}px;width:{sh_w:.1}px;opacity:{sh:.2};",
        PLAYER_X + 13.5 * PX - sh_w / 2.0,
        GROUND_Y - 5.0
    );

    // --- T-Rex: 3 Frames im Wechsel ---
    let rex_frame = [0, 2, 1, 2][((t * 10.0) as usize) % 4];
    let rex_spr = REX_RUN[rex_frame];
    let rex_x = PLAYER_X + 40.0 - REX.w() - g.gap;
    let rex_bob = if rex_frame == 2 { -PX } else { 0.0 };
    let rex_style = rex_spr.style(rex_x, stand_top(rex_spr, GROUND_Y) + rex_bob, "");
    let rex_shadow = format!(
        "left:{:.1}px;top:{:.1}px;width:120px;",
        rex_x + 25.0 * PX - 60.0,
        GROUND_Y - 6.0
    );

    // --- Staubwolken an den Füßen ---
    let mut dust: Vec<String> = Vec::new();
    if running && g.on_ground {
        for i in 0..5 {
            let ph = (t * 2.6 + i as f64 / 5.0).fract();
            let size = 4.0 + ph * 10.0;
            let x = PLAYER_X + 9.0 * PX - ph * 70.0 - size / 2.0;
            let y = GROUND_Y - 4.0 - ph * 14.0 - size / 2.0;
            dust.push(format!(
                "left:{x:.1}px;top:{y:.1}px;width:{size:.1}px;height:{size:.1}px;opacity:{:.2};",
                (1.0 - ph) * 0.45
            ));
        }
    }
    if g.phase != Phase::Start {
        for i in 0..4 {
            let ph = (t * 2.0 + i as f64 / 4.0).fract();
            let size = 8.0 + ph * 18.0;
            let x = rex_x + 18.0 * PX - ph * 90.0 - size / 2.0;
            let y = GROUND_Y - 6.0 - ph * 20.0 - size / 2.0;
            dust.push(format!(
                "left:{x:.1}px;top:{y:.1}px;width:{size:.1}px;height:{size:.1}px;opacity:{:.2};",
                (1.0 - ph) * 0.35
            ));
        }
    }

    // --- HUD ---
    let score = g.score();
    let best = g.best.max(if g.phase == Phase::Over { score } else { 0 });
    let pizza_count = g.pizza_count;
    let pizza_icon = Sprite::new(atlas::PIZZA.0, atlas::PIZZA.1, atlas::PIZZA.2, atlas::PIZZA.3, 1.0)
        .style(0.0, 0.0, "position:relative;display:inline-block;vertical-align:middle;");
    let danger = (g.gap / GAP_MAX).clamp(0.0, 1.0) * 100.0;
    let danger_color = if danger < 35.0 { "#e95b57" } else if danger < 65.0 { "#f0be50" } else { "#75d08a" };
    let bar_style = format!("width:{danger:.0}%;background-color:{danger_color};");
    let shake_x = (t * 90.0).sin() * g.shake * 18.0;
    let shake_y = (t * 77.0).cos() * g.shake * 12.0;
    let world_style = format!("transform:translate({shake_x:.1}px,{shake_y:.1}px);");
    let flash_style = format!("opacity:{:.2};", (g.shake * 1.1).min(0.35));
    let ouch_style = format!(
        "left:{:.0}px;top:{:.0}px;",
        PLAYER_X - 10.0,
        GROUND_Y - COURIER.h() - g.height - 30.0
    );
    let show_ouch = g.stumble > 0.0 && running;
    let close_call = running && danger < 35.0;
    let level = g.level;
    let show_level = running && g.level_flash > 0.0;
    let phase = g.phase;
    let hits = g.hits;
    let sheet_var = format!("--sheet:url('{}');", sheet_url());
    drop(g);

    rsx! {
        document::Stylesheet { href: STYLE }
        document::Link { rel: "preconnect", href: "https://fonts.googleapis.com" }
        document::Link { rel: "stylesheet", href: "https://fonts.googleapis.com/css2?family=Press+Start+2P&display=swap" }
        div { class: "wrap", style: "{sheet_var}",
            h1 { class: "title", "PIZZA RUN" }
            div {
                class: "game",
                tabindex: "0",
                onmounted: move |e: MountedEvent| async move {
                    let _ = e.set_focus(true).await;
                },
                onkeydown: move |e: KeyboardEvent| {
                    let code = e.code().to_string();
                    audio_js("window.pizzaAudio && pizzaAudio.unlock()");
                    if code == "KeyM" && !e.is_auto_repeating() {
                        toggle_mute();
                    }
                    if code == "Space" || code == "ArrowUp" || code == "KeyW" || code == "Enter" {
                        e.prevent_default();
                        if !e.is_auto_repeating() {
                            game.write().press();
                        }
                    }
                },
                onkeyup: move |e: KeyboardEvent| {
                    let code = e.code().to_string();
                    if code == "Space" || code == "ArrowUp" || code == "KeyW" {
                        game.write().release();
                    }
                },
                // Pointer-Events decken Maus und Touch ab (Handy: tippen = springen)
                onpointerdown: move |e: PointerEvent| {
                    e.prevent_default();
                    audio_js("window.pizzaAudio && pizzaAudio.unlock()");
                    game.write().press();
                },
                onpointerup: move |_| game.write().release(),
                onpointercancel: move |_| game.write().release(),
                oncontextmenu: move |e: MouseEvent| e.prevent_default(),

                div { class: "world", style: "{world_style}",
                    div { class: "horizon" }
                    div { class: "moon" }
                    for s in stars.iter() {
                        div { class: "star", style: "{s}" }
                    }
                    for c in clouds.iter() {
                        div { class: "cloud", style: "{c}" }
                    }
                    for f in fars.iter() {
                        div { class: "spr far", style: "{f}" }
                    }
                    div { class: "haze" }
                    for c in cities.iter() {
                        div { class: "spr", style: "{c}" }
                    }
                    for gr in grounds.iter() {
                        div { class: "spr", style: "{gr}" }
                    }
                    for (l, cone) in lamps.iter() {
                        div { class: "lampcone", style: "{cone}" }
                        div { class: "spr", style: "{l}" }
                    }
                    for (id, _, sh) in obstacles.iter() {
                        div { key: "os{id}", class: "shadow", style: "{sh}" }
                    }
                    for (id, _, sh) in pizzas.iter() {
                        div { key: "ps{id}", class: "shadow", style: "{sh}" }
                    }
                    div { class: "shadow", style: "{player_shadow}" }
                    div { class: "shadow big", style: "{rex_shadow}" }
                    for (id, s, _) in pizzas.iter() {
                        div { key: "p{id}", class: "spr pizza", style: "{s}" }
                    }
                    for (id, s, _) in obstacles.iter() {
                        div { key: "o{id}", class: "spr", style: "{s}" }
                    }
                    for d in dust.iter() {
                        div { class: "dust", style: "{d}" }
                    }
                    div { class: "{player_class}", style: "{player_style}" }
                    div { class: "spr", style: "{rex_style}" }
                    if show_ouch {
                        div { class: "ouch", style: "{ouch_style}", "AUTSCH!" }
                    }
                }
                div { class: "flash", style: "{flash_style}" }
                div { class: "vignette" }

                // HUD
                div { class: "hud",
                    div { class: "chip", "PUNKTE " span { class: "num", "{score}" } }
                    div { class: "chip",
                        div { class: "spr icon", style: "{pizza_icon}" }
                        span { class: "num", "x{pizza_count}" }
                    }
                    div { class: "chip", "REKORD " span { class: "num", "{best}" } }
                    div { class: "chip", "LEVEL " span { class: "num", "{level}" } }
                    div {
                        class: if muted() { "chip sound off" } else { "chip sound" },
                        title: "Ton an/aus (Taste M)",
                        onpointerdown: move |e: PointerEvent| {
                            e.stop_propagation();
                            toggle_mute();
                        },
                        if muted() { "TON AUS" } else { "TON AN" }
                    }
                }
                div { class: "danger chip",
                    span { "T-REX" }
                    div { class: "bar", div { class: "fill", style: "{bar_style}" } }
                }
                if show_level {
                    div { class: "levelup", "LEVEL {level}!" }
                }
                if close_call {
                    div { class: "warn", "!! DER T-REX IST DIR DICHT AUF DEN FERSEN !!" }
                }

                // Overlays
                if phase == Phase::Start {
                    div { class: "overlay",
                        div { class: "panel",
                            h2 { "PIZZA RUN" }
                            p { "Liefere die Pizza – und lass dich nicht fressen!" }
                            p { class: "small", "LEERTASTE / ↑ / KLICK / TIPPEN = SPRINGEN" }
                            p { class: "small", "Kurz tippen = kleiner Sprung, halten = großer Sprung" }
                            p { class: "small", "Jede Hürde, die du triffst, lässt den T-Rex aufholen." }
                            p { class: "small", "Vorsicht vor Tauben – unter ihnen bleibst du besser am Boden!" }
                            p { class: "blinktext", "TIPPEN ODER LEERTASTE ZUM STARTEN" }
                        }
                    }
                }
                if phase == Phase::Over {
                    div { class: "overlay",
                        div { class: "panel",
                            h2 { class: "red", "GEFRESSEN!" }
                            p { "Punkte: {score}   Pizzen: {pizza_count}   Treffer: {hits}" }
                            p { "Level: {level}   Rekord: {best}" }
                            p { class: "blinktext", "TIPPEN FÜR NEUEN VERSUCH" }
                        }
                    }
                }
            }
            p { class: "hint", "Steuerung: Leertaste, Pfeil hoch, W, Mausklick oder Tippen · M = Ton an/aus" }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Ein einfacher Bot spielt 3 Minuten: springt vor Boden-Hindernissen,
    /// bleibt unter Tauben am Boden. Prüft Level, Tempo und Fairness.
    #[test]
    fn bot_playthrough() {
        let mut g = Game::new(0);
        g.press();
        let dt = 1.0 / 60.0;
        let mut pigeons = 0;
        let mut doubles = 0;
        let mut seen = std::collections::HashSet::new();
        let mut max_level = 1;
        while g.run_time < 180.0 && g.phase == Phase::Running {
            let front = PLAYER_X + 22.0 * PX;
            let trigger = g.speed * 0.13 + 12.0;
            let pigeon_near = g.obstacles.iter().any(|o| {
                o.kind == Kind::Pigeon && !o.hit && o.x - front < g.speed * 0.45 && o.x + o.kind.sprite().w() > PLAYER_X
            });
            let ground_near = g.obstacles.iter().any(|o| {
                o.kind != Kind::Pigeon && !o.hit && o.x - front > -4.0 && o.x - front < trigger
            });
            if g.on_ground && ground_near && !pigeon_near {
                g.press();
            }
            for o in &g.obstacles {
                if seen.insert(o.id) {
                    if o.kind == Kind::Pigeon {
                        pigeons += 1;
                    }
                    if g.obstacles.iter().any(|p| p.id != o.id && (p.x - o.x).abs() < 160.0 && p.kind != Kind::Pigeon && o.kind != Kind::Pigeon) {
                        doubles += 1;
                    }
                }
            }
            g.update(dt);
            max_level = max_level.max(g.level);
        }
        println!(
            "Zeit {:.0}s, Level {}, Tempo {:.0}, Hindernisse {}, Tauben {}, Doppel {}, Treffer {}, Punkte {}",
            g.run_time, max_level, g.speed, seen.len(), pigeons, doubles, g.hits, g.score()
        );
        assert!(max_level >= 5, "Level steigt nicht");
        assert!(pigeons > 0, "keine Tauben");
        assert!(doubles > 0, "keine Doppel-Hindernisse");
        assert!(g.run_time > 60.0, "selbst ein guter Bot stirbt zu früh – unfair");
    }
}
