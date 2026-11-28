//! Canvas-Renderer: zeichnet die komplette Spielwelt in ein einziges <canvas>.
//!
//! Vorher bestand jedes Bild aus ~100 verschobenen HTML-Elementen mit teuren
//! CSS-Effekten (Blur, drop-shadow, mix-blend-mode) – auf Handys ruckelte und
//! flackerte das. Jetzt:
//! - ein Canvas in echter Bildschirmauflösung (Gerätepixel), Pixel-Art ohne Glättung,
//! - alle Positionen auf ganze Gerätepixel gerundet (kein Flimmern/Zittern),
//! - Verläufe, Lichtkegel, Schatten und Glühen werden einmal vorab gerendert
//!   und pro Bild nur noch kopiert,
//! - Takt über requestAnimationFrame (synchron zur Bildwiederholrate).

use std::f64::consts::PI;

use wasm_bindgen::{JsCast, JsValue};
use web_sys::{CanvasRenderingContext2d as Ctx, HtmlCanvasElement, HtmlImageElement};

use crate::*;

/// Wartet auf das nächste Bild des Bildschirms; liefert den Zeitstempel in ms.
pub async fn next_frame() -> f64 {
    let p = js_sys::Promise::new(&mut |res, _| {
        let _ = web_sys::window().unwrap().request_animation_frame(&res);
    });
    wasm_bindgen_futures::JsFuture::from(p)
        .await
        .ok()
        .and_then(|v| v.as_f64())
        .unwrap_or_else(js_sys::Date::now)
}

fn offscreen(w: f64, h: f64) -> (HtmlCanvasElement, Ctx) {
    let doc = web_sys::window().unwrap().document().unwrap();
    let c: HtmlCanvasElement = doc.create_element("canvas").unwrap().unchecked_into();
    c.set_width(w as u32);
    c.set_height(h as u32);
    let ctx: Ctx = c.get_context("2d").unwrap().unwrap().unchecked_into();
    (c, ctx)
}

/// Kreisförmiger Verlauf mit Farbstopps (Position, CSS-Farbe)
fn radial(ctx: &Ctx, x: f64, y: f64, r: f64, stops: &[(f32, &str)]) -> web_sys::CanvasGradient {
    let g = ctx.create_radial_gradient(x, y, 0.0, x, y, r).unwrap();
    for (p, c) in stops {
        let _ = g.add_color_stop(*p, c);
    }
    g
}

struct Layers {
    sky: HtmlCanvasElement,
    cone: HtmlCanvasElement,
    shadow: HtmlCanvasElement,
    dust: HtmlCanvasElement,
    glow: HtmlCanvasElement,
    vignette: HtmlCanvasElement,
    flash: HtmlCanvasElement,
}

const CONE_W: f64 = 160.0;

fn lamp_geometry() -> (f64, f64, f64) {
    // (top der Laterne, Glühbirne x-Versatz, Glühbirne y)
    let ground_top = GROUND_Y - 2.0 * PX;
    let top = stand_top(LAMP, ground_top + PX);
    (top, 11.0 * PX, top + 9.5 * PX)
}

impl Layers {
    fn new() -> Self {
        // --- Himmel (doppelte Auflösung, damit der Mond scharf bleibt) ---
        let (sky, c) = offscreen(W * 2.0, 420.0 * 2.0);
        c.scale(2.0, 2.0).unwrap();
        let g = c.create_linear_gradient(0.0, 0.0, 0.0, 420.0);
        for (p, col) in [
            (0.0, "#070d26"),
            (0.30, "#121a42"),
            (0.58, "#2a2a5c"),
            (0.76, "#5a3866"),
            (0.84, "#8a4a62"),
            (0.841, "#2b3242"),
            (1.0, "#2b3242"),
        ] {
            let _ = g.add_color_stop(p, col);
        }
        c.set_fill_style_canvas_gradient(&g);
        c.fill_rect(0.0, 0.0, W, 420.0);
        // rötliches Leuchten über dem Horizont (Ellipse)
        c.save();
        c.translate(480.0, 340.0).unwrap();
        c.scale(336.0 / 190.0, 1.0).unwrap();
        c.set_fill_style_canvas_gradient(&radial(&c, 0.0, 0.0, 190.0, &[(0.0, "rgba(255,140,120,.28)"), (0.7, "rgba(255,140,120,0)")]));
        c.fill_rect(-190.0, -190.0, 380.0, 190.0);
        c.restore();
        // Mond mit Schein und Kratern
        let (mx, my, mr) = (827.0, 57.0, 27.0);
        c.set_fill_style_canvas_gradient(&radial(&c, mx, my, 150.0, &[
            (0.0, "rgba(255,240,184,.35)"),
            (0.25, "rgba(255,236,176,.16)"),
            (0.55, "rgba(255,230,170,.06)"),
            (1.0, "rgba(255,230,170,0)"),
        ]));
        c.fill_rect(mx - 150.0, my - 150.0, 300.0, 300.0);
        c.set_fill_style_canvas_gradient(&radial(&c, mx - 6.0, my - 5.0, mr * 1.25, &[(0.0, "#fff8d6"), (0.7, "#f1df9c"), (1.0, "#d9c27a")]));
        c.begin_path();
        let _ = c.arc(mx, my, mr, 0.0, 2.0 * PI);
        c.fill();
        for (fx, fy, r, a) in [(0.34, 0.38, 5.5, 0.45), (0.64, 0.62, 7.5, 0.40), (0.60, 0.28, 3.5, 0.30)] {
            c.set_fill_style_str(&format!("rgba(190,170,110,{a})"));
            c.begin_path();
            let _ = c.arc(mx - mr + fx * 2.0 * mr, my - mr + fy * 2.0 * mr, r, 0.0, 2.0 * PI);
            c.fill();
        }

        // --- Lichtkegel der Laterne ---
        let (_, _, bulb_y) = lamp_geometry();
        let ch = GROUND_Y + 8.0 - bulb_y;
        let (cone, c) = offscreen(CONE_W, ch);
        let g = c.create_linear_gradient(0.0, 0.0, 0.0, ch);
        let _ = g.add_color_stop(0.0, "rgba(255,228,150,.30)");
        let _ = g.add_color_stop(0.7, "rgba(255,228,150,.10)");
        let _ = g.add_color_stop(1.0, "rgba(255,228,150,0)");
        c.set_fill_style_canvas_gradient(&g);
        c.begin_path();
        c.move_to(CONE_W * 0.44, 0.0);
        c.line_to(CONE_W * 0.56, 0.0);
        c.line_to(CONE_W, ch);
        c.line_to(0.0, ch);
        c.close_path();
        c.fill();

        // --- weicher Bodenschatten (wird gestreckt gezeichnet) ---
        let (shadow, c) = offscreen(64.0, 64.0);
        c.set_fill_style_canvas_gradient(&radial(&c, 32.0, 32.0, 45.0, &[
            (0.0, "rgba(5,8,20,.55)"),
            (0.5, "rgba(5,8,20,.25)"),
            (0.72, "rgba(5,8,20,0)"),
        ]));
        c.fill_rect(0.0, 0.0, 64.0, 64.0);

        // --- Staubwölkchen ---
        let (dust, c) = offscreen(64.0, 64.0);
        c.set_fill_style_canvas_gradient(&radial(&c, 32.0, 32.0, 45.0, &[(0.0, "rgba(220,210,240,.9)"), (0.7, "rgba(220,210,240,0)")]));
        c.fill_rect(0.0, 0.0, 64.0, 64.0);

        // --- goldenes Glühen hinter den Pizzen ---
        let (glow, c) = offscreen(96.0, 96.0);
        c.set_fill_style_canvas_gradient(&radial(&c, 48.0, 48.0, 48.0, &[
            (0.0, "rgba(255,205,90,.55)"),
            (0.45, "rgba(255,170,70,.22)"),
            (1.0, "rgba(255,150,60,0)"),
        ]));
        c.fill_rect(0.0, 0.0, 96.0, 96.0);

        // --- Vignette (dunkle Ränder) ---
        let (vignette, c) = offscreen(480.0, 210.0);
        c.scale(0.5, 0.5).unwrap();
        c.translate(480.0, 189.0).unwrap();
        c.scale(1.0, 357.0 / 720.0).unwrap();
        c.set_fill_style_canvas_gradient(&radial(&c, 0.0, 0.0, 720.0, &[(0.6, "rgba(4,6,16,0)"), (1.0, "rgba(4,6,16,.55)")]));
        c.fill_rect(-1000.0, -1000.0, 2000.0, 2000.0);

        // --- roter Blitz bei Treffern ---
        let (flash, c) = offscreen(480.0, 210.0);
        c.scale(0.5, 0.5).unwrap();
        c.translate(480.0, 210.0).unwrap();
        c.scale(1.0, 210.0 / 480.0).unwrap();
        c.set_fill_style_canvas_gradient(&radial(&c, 0.0, 0.0, 679.0, &[(0.3, "rgba(255,80,70,0)"), (1.0, "rgba(255,60,60,.8)")]));
        c.fill_rect(-1000.0, -1000.0, 2000.0, 2000.0);

        Layers { sky, cone, shadow, dust, glow, vignette, flash }
    }
}

pub struct Renderer {
    canvas: Option<HtmlCanvasElement>,
    ctx: Option<Ctx>,
    img: HtmlImageElement,
    layers: Option<Layers>,
    haze: Option<web_sys::CanvasGradient>,
    /// Gerätepixel pro Spielpixel
    k: f64,
    fit_check: u32,
}

impl Renderer {
    pub fn new() -> Self {
        let img = HtmlImageElement::new().unwrap();
        img.set_src(sheet_url());
        Renderer { canvas: None, ctx: None, img, layers: None, haze: None, k: 1.0, fit_check: 0 }
    }

    /// Canvas suchen und Auflösung an Fenstergröße × Pixeldichte anpassen.
    fn prepare(&mut self) -> bool {
        if self.canvas.is_none() {
            let win = web_sys::window().unwrap();
            let Some(el) = win.document().unwrap().get_element_by_id("world") else { return false };
            let canvas: HtmlCanvasElement = el.unchecked_into();
            let ctx: Ctx = canvas
                .get_context_with_context_options("2d", &js_sys::JSON::parse("{\"alpha\":false}").unwrap())
                .ok()
                .flatten()
                .unwrap()
                .unchecked_into();
            let g = ctx.create_linear_gradient(0.0, 180.0, 0.0, 340.0);
            let _ = g.add_color_stop(0.0, "rgba(140,90,170,0)");
            let _ = g.add_color_stop(0.7, "rgba(140,90,170,.22)");
            let _ = g.add_color_stop(1.0, "rgba(255,150,120,.12)");
            self.haze = Some(g);
            self.layers = Some(Layers::new());
            self.canvas = Some(canvas);
            self.ctx = Some(ctx);
            self.fit_check = 0;
        }
        // Größe nur alle ~0,5 s prüfen (spart Arbeit pro Bild)
        if self.fit_check == 0 {
            let win = web_sys::window().unwrap();
            let fit = js_sys::Reflect::get(&win, &JsValue::from_str("pizzaFit"))
                .ok()
                .and_then(|v| v.as_f64())
                .unwrap_or(1.0);
            let k = (fit * win.device_pixel_ratio()).clamp(0.5, 4.0);
            let (bw, bh) = ((W * k).round() as u32, (420.0 * k).round() as u32);
            let canvas = self.canvas.as_ref().unwrap();
            if canvas.width() != bw || canvas.height() != bh {
                canvas.set_width(bw);
                canvas.set_height(bh);
            }
            self.k = bw as f64 / W;
        }
        self.fit_check = (self.fit_check + 1) % 30;
        self.img.complete() && self.img.natural_width() > 0
    }

    /// Sprite an ganzen Gerätepixeln ausrichten (verhindert Flimmern und Nähte).
    fn snap(&self, v: f64) -> f64 {
        (v * self.k).round() / self.k
    }

    fn sprite(&self, ctx: &Ctx, s: Sprite, x: f64, y: f64) {
        let (x0, y0) = (self.snap(x), self.snap(y));
        let (x1, y1) = (self.snap(x + s.w()), self.snap(y + s.h()));
        let _ = ctx.draw_image_with_html_image_element_and_sw_and_sh_and_dx_and_dy_and_dw_and_dh(
            &self.img, s.x, s.y, s.w, s.h, x0, y0, x1 - x0, y1 - y0,
        );
    }

    /// Sprite gedreht um die Mitte seiner Unterkante (wie CSS transform-origin 50% 100%)
    fn sprite_rot(&self, ctx: &Ctx, s: Sprite, x: f64, y: f64, deg: f64, shift_x: f64) {
        ctx.save();
        let _ = ctx.translate(self.snap(x + s.w() / 2.0), self.snap(y + s.h()));
        let _ = ctx.rotate(deg * PI / 180.0);
        let _ = ctx.translate(shift_x, 0.0);
        let _ = ctx.draw_image_with_html_image_element_and_sw_and_sh_and_dx_and_dy_and_dw_and_dh(
            &self.img, s.x, s.y, s.w, s.h, -s.w() / 2.0, -s.h(), s.w(), s.h(),
        );
        ctx.restore();
    }

    fn soft(&self, ctx: &Ctx, img: &HtmlCanvasElement, x: f64, y: f64, w: f64, h: f64, alpha: f64) {
        if alpha <= 0.01 || w <= 0.0 {
            return;
        }
        ctx.set_global_alpha(alpha);
        let _ = ctx.draw_image_with_html_canvas_element_and_dw_and_dh(img, x, y, w, h);
        ctx.set_global_alpha(1.0);
    }

    pub fn draw(&mut self, g: &Game, now: f64) {
        if !self.prepare() {
            return;
        }
        let ctx = self.ctx.clone().unwrap();
        let l = self.layers.as_ref().unwrap();
        let k = self.k;
        let t = g.time;
        // Im Sieg-Abspann läuft der Kurier einfach weiter
        let running = g.phase == Phase::Running || g.phase == Phase::Won;

        // Wackeln bei Treffern
        let shake_x = (t * 90.0).sin() * g.shake * 18.0;
        let shake_y = (t * 77.0).cos() * g.shake * 12.0;
        let _ = ctx.set_transform(k, 0.0, 0.0, k, (shake_x * k).round(), (shake_y * k).round());
        ctx.set_image_smoothing_enabled(true);

        // --- Himmel, Sterne, Wolken ---
        let _ = ctx.draw_image_with_html_canvas_element_and_dw_and_dh(&l.sky, -24.0, -24.0, W + 48.0, 420.0 + 48.0);
        let secs = now / 1000.0;
        ctx.set_fill_style_str("#fff6d8");
        for i in 0..46 {
            let x = ((i * 137 + 31) % 960) as f64;
            let y = ((i * 53 + 11) % 175) as f64;
            let size = if i % 5 == 0 { 3.0 } else if i % 3 == 0 { 2.0 } else { 1.0 };
            let dur = 1.8 + (i % 7) as f64 * 0.4;
            let ph = (secs / dur + (i * 37 % 30) as f64 / 10.0 / dur) * 2.0 * PI;
            ctx.set_global_alpha(0.55 + 0.35 * ph.cos());
            ctx.fill_rect(x, y, size, size);
        }
        ctx.set_global_alpha(1.0);
        for i in 0..4 {
            let w = 150.0 + (i * 53 % 90) as f64;
            let h = w * 0.26;
            let x = (i as f64 * 340.0 - g.dist * 0.03 - t * 6.0).rem_euclid(1300.0) - 220.0;
            let y = 34.0 + (i * 37 % 70) as f64;
            for (dx, dy, grow, a) in [(0.0, 0.0, 0.0, 0.09), (30.0, -10.0, 4.0, 0.07), (-26.0, 4.0, -2.0, 0.06)] {
                ctx.set_fill_style_str(&format!("rgba(190,180,230,{a})"));
                ctx.begin_path();
                let _ = ctx.ellipse(x + w / 2.0 + dx, y + h / 2.0 + dy, w / 2.0 + grow, h / 2.0 + grow, 0.0, 0.0, 2.0 * PI);
                ctx.fill();
            }
        }

        // --- Parallax-Ebenen (Pixel-Art ohne Glättung) ---
        ctx.set_image_smoothing_enabled(false);
        let far_off = (g.dist * 0.06) % SKYLINE_FAR.w();
        let far_top = GROUND_Y - 22.0 - SKYLINE_FAR.h();
        ctx.set_global_alpha(0.95);
        for i in 0..2 {
            self.sprite(&ctx, SKYLINE_FAR, i as f64 * SKYLINE_FAR.w() - far_off, far_top);
        }
        ctx.set_global_alpha(1.0);
        if let Some(h) = &self.haze {
            ctx.set_fill_style_canvas_gradient(h);
            ctx.fill_rect(-24.0, 180.0, W + 48.0, 160.0);
        }
        let city_off = (g.dist * 0.22) % CITY.w();
        let city_top = GROUND_Y - 4.0 - CITY.h();
        for i in 0..2 {
            self.sprite(&ctx, CITY, i as f64 * CITY.w() - city_off, city_top);
        }
        let ground_off = g.dist % GROUND.w();
        let ground_top = GROUND_Y - 2.0 * PX;
        let mut gx = -ground_off - GROUND.w();
        while gx < W + 24.0 {
            self.sprite(&ctx, GROUND, gx, ground_top);
            gx += GROUND.w();
        }

        // --- Straßenlaternen mit Lichtkegel ---
        let (lamp_top, bulb_dx, bulb_y) = lamp_geometry();
        let lamp_off = g.dist % LAMP_SPACING;
        ctx.set_image_smoothing_enabled(true);
        let _ = ctx.set_global_composite_operation("screen");
        for i in 0..3 {
            let x = i as f64 * LAMP_SPACING - lamp_off + 120.0;
            let _ = ctx.draw_image_with_html_canvas_element(&l.cone, x + bulb_dx - CONE_W / 2.0, bulb_y);
        }
        let _ = ctx.set_global_composite_operation("source-over");
        ctx.set_image_smoothing_enabled(false);
        for i in 0..3 {
            let x = i as f64 * LAMP_SPACING - lamp_off + 120.0;
            self.sprite(&ctx, LAMP, x, lamp_top);
        }

        // --- Schatten ---
        ctx.set_image_smoothing_enabled(true);
        for o in &g.obstacles {
            let s = o.kind.sprite();
            let sc = (1.0 - (o.fly_y + o.alt) / 200.0).clamp(0.0, 1.0);
            let sw = s.w() * 1.15 * sc;
            self.soft(&ctx, &l.shadow, o.x + s.w() / 2.0 - sw / 2.0, GROUND_Y - 5.0, sw, 10.0, sc);
        }
        for p in &g.pizzas {
            let sc = (1.0 - p.y / 220.0).clamp(0.3, 1.0);
            let sw = PIZZA.w() * 0.8 * sc;
            self.soft(&ctx, &l.shadow, p.x + PIZZA.w() / 2.0 - sw / 2.0, GROUND_Y - 5.0, sw, 10.0, sc * 0.7);
        }
        let sh = (1.0 - g.height / 260.0).clamp(0.35, 1.0);
        let sh_w = 50.0 * sh;
        self.soft(&ctx, &l.shadow, PLAYER_X + 13.5 * PX - sh_w / 2.0, GROUND_Y - 5.0, sh_w, 10.0, sh);
        let rex_x = PLAYER_X + 40.0 - REX.w() - g.gap;
        self.soft(&ctx, &l.shadow, rex_x + 25.0 * PX - 60.0, GROUND_Y - 6.0, 120.0, 14.0, 1.0);

        // --- Pizzen mit goldenem Glühen ---
        for p in &g.pizzas {
            let bob = (t * 5.0 + p.id as f64).sin() * 4.0;
            let y = GROUND_Y - p.y - PIZZA.h() + bob;
            let gs = PIZZA.w() + 44.0;
            ctx.set_image_smoothing_enabled(true);
            self.soft(&ctx, &l.glow, p.x + PIZZA.w() / 2.0 - gs / 2.0, y + PIZZA.h() / 2.0 - gs / 2.0, gs, gs, 1.0);
            ctx.set_image_smoothing_enabled(false);
            self.sprite(&ctx, PIZZA, p.x, y);
        }

        // --- Hindernisse ---
        ctx.set_image_smoothing_enabled(false);
        for o in &g.obstacles {
            let s = if o.kind == Kind::Pigeon { PIGEON[((t * 9.0) as usize + o.id as usize) % 2] } else { o.kind.sprite() };
            let y = stand_top(s, GROUND_Y - o.alt) - o.fly_y;
            if o.hit {
                ctx.set_global_alpha(0.75);
                self.sprite_rot(&ctx, s, o.x, y, o.rot, 0.0);
                ctx.set_global_alpha(1.0);
            } else {
                self.sprite(&ctx, s, o.x, y);
            }
        }

        // --- Staub an den Füßen ---
        ctx.set_image_smoothing_enabled(true);
        if running && g.on_ground {
            for i in 0..5 {
                let ph = (t * 2.6 + i as f64 / 5.0).fract();
                let size = 4.0 + ph * 10.0;
                let x = PLAYER_X + 9.0 * PX - ph * 70.0 - size / 2.0;
                let y = GROUND_Y - 4.0 - ph * 14.0 - size / 2.0;
                self.soft(&ctx, &l.dust, x, y, size, size, (1.0 - ph) * 0.45);
            }
        }
        if g.phase != Phase::Start {
            for i in 0..4 {
                let ph = (t * 2.0 + i as f64 / 4.0).fract();
                let size = 8.0 + ph * 18.0;
                let x = rex_x + 18.0 * PX - ph * 90.0 - size / 2.0;
                let y = GROUND_Y - 6.0 - ph * 20.0 - size / 2.0;
                self.soft(&ctx, &l.dust, x, y, size, size, (1.0 - ph) * 0.35);
            }
        }

        // --- Spieler (4 Lauf-Frames) ---
        ctx.set_image_smoothing_enabled(false);
        let run_frame = ((g.dist / 34.0) as usize) % 4;
        let frame = if g.phase == Phase::Over || !g.on_ground {
            COURIER_JUMP
        } else if running {
            COURIER_RUN[run_frame]
        } else {
            COURIER_RUN[1]
        };
        let bob = if running && g.on_ground && run_frame % 2 == 1 { -PX } else { 0.0 };
        let py = stand_top(frame, GROUND_Y) - g.height + bob;
        let blink = g.stumble > 0.0 && ((now / 60.0) as i64) % 2 == 1;
        if blink {
            ctx.set_global_alpha(0.25);
        }
        match g.phase {
            Phase::Over => self.sprite_rot(&ctx, frame, PLAYER_X, py, -80.0, -20.0),
            _ if !g.on_ground => self.sprite_rot(&ctx, frame, PLAYER_X, py, (-g.vy / 90.0).clamp(-12.0, 12.0), 0.0),
            _ if running => self.sprite_rot(&ctx, frame, PLAYER_X, py, 3.0, 0.0),
            _ => self.sprite(&ctx, frame, PLAYER_X, py),
        }
        ctx.set_global_alpha(1.0);

        // --- Namensschild "GIGI" (am Start, verblasst nach den ersten Sekunden) ---
        let tag_alpha = match g.phase {
            Phase::Start => 1.0,
            Phase::Running => (1.0 - (g.run_time - 2.5)).clamp(0.0, 1.0),
            _ => 0.0,
        };
        if tag_alpha > 0.0 {
            let name = HERO.to_uppercase();
            let cx = PLAYER_X + 12.0 * PX; // über Gigis Kopf
            let bob = (now / 260.0).sin() * 2.0;
            let top = py - 34.0 + bob;
            ctx.set_global_alpha(tag_alpha);
            ctx.set_font("10px 'Press Start 2P', 'Courier New', monospace");
            ctx.set_text_baseline("middle");
            ctx.set_text_align("center");
            let tw = ctx.measure_text(&name).map(|m| m.width()).unwrap_or(40.0);
            let (bw, bh) = (tw + 14.0, 18.0);
            ctx.set_fill_style_str("rgba(8,12,30,.82)");
            ctx.fill_rect(self.snap(cx - bw / 2.0), self.snap(top), bw, bh);
            ctx.set_fill_style_str("#ffd56b");
            ctx.fill_rect(self.snap(cx - bw / 2.0), self.snap(top), bw, 2.0);
            // kleiner Pfeil nach unten
            ctx.set_fill_style_str("rgba(8,12,30,.82)");
            ctx.begin_path();
            ctx.move_to(cx - 5.0, top + bh);
            ctx.line_to(cx + 5.0, top + bh);
            ctx.line_to(cx, top + bh + 6.0);
            ctx.close_path();
            ctx.fill();
            ctx.set_fill_style_str("#ffd56b");
            let _ = ctx.fill_text(&name, cx, top + bh / 2.0 + 1.0);
            ctx.set_text_align("start");
            ctx.set_global_alpha(1.0);
        }

        // --- T-Rex (3 Frames) ---
        let rex_frame = [0, 2, 1, 2][((t * 10.0) as usize) % 4];
        let rex_spr = REX_RUN[rex_frame];
        let rex_bob = if rex_frame == 2 { -PX } else { 0.0 };
        self.sprite(&ctx, rex_spr, rex_x, stand_top(rex_spr, GROUND_Y) + rex_bob);

        // --- "AUTSCH!" ---
        if g.stumble > 0.0 && running {
            let x = PLAYER_X - 10.0;
            let y = GROUND_Y - COURIER.h() - g.height - 30.0;
            ctx.set_font("12px 'Press Start 2P', 'Courier New', monospace");
            ctx.set_text_baseline("top");
            ctx.set_fill_style_str("#d44835");
            let _ = ctx.fill_text("AUTSCH!", x + 2.0, y + 2.0);
            ctx.set_fill_style_str("#ffe8a1");
            let _ = ctx.fill_text("AUTSCH!", x, y);
        }

        // --- Konfetti im Sieg-Abspann ---
        if g.phase == Phase::Won {
            const COLS: [&str; 6] = ["#ffd56b", "#e95b57", "#75d08a", "#6bb8ff", "#ff8fd0", "#fff2c4"];
            let wt = g.won_timer;
            for i in 0..90u32 {
                let fi = i as f64;
                let speed = 70.0 + (i * 37 % 60) as f64;
                let start = (i * 13 % 30) as f64 / 10.0 * 0.4;
                if wt < start {
                    continue;
                }
                let y = -12.0 + ((wt - start) * speed + (i * 53 % 120) as f64) % 470.0 - 40.0;
                let x = ((i * 97 + 13) % 960) as f64 + (wt * (1.5 + fi % 3.0) + fi).sin() * 18.0;
                let flip = ((wt * (4.0 + fi % 5.0) + fi).sin()).abs();
                ctx.set_fill_style_str(COLS[(i % 6) as usize]);
                ctx.fill_rect(self.snap(x), self.snap(y), 7.0, (10.0 * flip).max(1.5));
            }
        }

        // --- Bildschirm-Effekte (wackeln nicht mit) ---
        let _ = ctx.set_transform(k, 0.0, 0.0, k, 0.0, 0.0);
        ctx.set_image_smoothing_enabled(true);
        self.soft(&ctx, &l.flash, 0.0, 0.0, W, 420.0, (g.shake * 1.1).min(0.35));
        let _ = ctx.draw_image_with_html_canvas_element_and_dw_and_dh(&l.vignette, 0.0, 0.0, W, 420.0);
    }
}
