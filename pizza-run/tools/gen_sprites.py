#!/usr/bin/env python3
"""Erzeugt das Sprite-Sheet für Pizza Run.

Ausgabe:
  assets/sprites.svg  – Pixel-Art mit transparentem Hintergrund und Alphawerten
                        (Schatten, Lichtkanten, Leuchten, Fenster-Glow …)
  src/atlas.rs        – Positionen der Sprites im Sheet (für main.rs)

Aufruf:  python3 tools/gen_sprites.py
Eine Einheit im SVG = ein Pixel der Pixel-Art; das Spiel skaliert mit PX = 3.
"""
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTLINE = "#121829"
SHADOW = "#070b1c"
LIGHT = "#ffffff"


def inside(px, py, pts):
    """Punkt-in-Polygon (Ray Casting)."""
    hit = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            xi = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < xi:
                hit = not hit
    return hit


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.base = [[None] * w for _ in range(h)]
        self.fx = []  # halbtransparente Ebene: (x, y, farbe, alpha)

    # ---------- Grundformen (deckend) ----------
    def inb(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def filled(self, x, y):
        return self.inb(x, y) and self.base[y][x] is not None

    def set(self, x, y, col, a=1.0):
        x, y = int(x), int(y)
        if self.inb(x, y):
            self.base[y][x] = (col, a)

    def rect(self, x, y, w, h, col, a=1.0, only_filled=False):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                if only_filled and not self.filled(xx, yy):
                    continue
                self.set(xx, yy, col, a)

    def _area(self, test, col, a, only_filled):
        for y in range(self.h):
            for x in range(self.w):
                if test(x + 0.5, y + 0.5):
                    if only_filled and not self.filled(x, y):
                        continue
                    self.set(x, y, col, a)

    def ellipse(self, cx, cy, rx, ry, col, a=1.0, only_filled=False):
        self._area(lambda x, y: ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1, col, a, only_filled)

    def poly(self, pts, col, a=1.0, only_filled=False):
        self._area(lambda x, y: inside(x, y, pts), col, a, only_filled)

    def line(self, x0, y0, x1, y1, col, t=1):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        off = (t - 1) // 2
        for i in range(n + 1):
            f = i / n
            x = round(x0 + (x1 - x0) * f) - off
            y = round(y0 + (y1 - y0) * f) - off
            self.rect(x, y, t, t, col)

    # ---------- Alpha-Ebene ----------
    def shade(self, x, y, w, h, col, a):
        """Halbtransparente Farbe über bereits gefüllte Pixel legen."""
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                if self.filled(xx, yy):
                    self.fx.append((xx, yy, col, a))

    def shade_ellipse(self, cx, cy, rx, ry, col, a):
        for y in range(self.h):
            for x in range(self.w):
                if self.filled(x, y) and ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1:
                    self.fx.append((x, y, col, a))

    def glow(self, cx, cy, r, col, amax):
        """Weiches Leuchten – darf über die Form hinausragen."""
        for y in range(int(cy - r) - 1, int(cy + r) + 2):
            for x in range(int(cx - r) - 1, int(cx + r) + 2):
                if not self.inb(x, y):
                    continue
                d = ((x + .5 - cx) ** 2 + (y + .5 - cy) ** 2) ** .5
                if d < r:
                    a = round(amax * (1 - d / r) ** 1.6 * 20) / 20
                    if a >= 0.05:
                        self.fx.append((x, y, col, a))

    def rim(self, light=.24, dark=.30):
        """Mondlicht von oben, Schatten unten – automatisch an allen Kanten."""
        for y in range(self.h):
            for x in range(self.w):
                if not self.filled(x, y):
                    continue
                if not self.filled(x, y - 1):
                    self.fx.append((x, y, LIGHT, light))
                elif not self.filled(x, y - 2):
                    self.fx.append((x, y, LIGHT, light / 2))
                if not self.filled(x, y + 1):
                    self.fx.append((x, y, SHADOW, dark))
                elif not self.filled(x, y + 2):
                    self.fx.append((x, y, SHADOW, dark / 2))
                if not self.filled(x - 1, y):
                    self.fx.append((x, y, LIGHT, light / 2))

    def outline(self, col=OUTLINE, a=.92):
        edge = []
        for y in range(self.h):
            for x in range(self.w):
                if self.filled(x, y):
                    continue
                if any(self.filled(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    edge.append((x, y))
        for x, y in edge:
            self.set(x, y, col, a)

    # ---------- Export ----------
    def svg(self, ox, oy):
        out = []

        def emit(runs):
            for (y, x, w, col, a) in runs:
                op = f' fill-opacity="{a:.2f}"' if a < 1 else ""
                out.append(f'<rect x="{ox + x}" y="{oy + y}" width="{w}" height="1" fill="{col}"{op}/>')

        runs = []
        for y in range(self.h):
            x = 0
            while x < self.w:
                v = self.base[y][x]
                if v is None:
                    x += 1
                    continue
                s = x
                while x < self.w and self.base[y][x] == v:
                    x += 1
                runs.append((y, s, x - s, v[0], v[1]))
        emit(runs)

        runs = []
        for (col, a, y, x) in sorted((c, a, y, x) for (x, y, c, a) in self.fx):
            if runs and runs[-1][3] == col and runs[-1][4] == a and runs[-1][0] == y and runs[-1][1] + runs[-1][2] == x:
                r = runs[-1]
                runs[-1] = (r[0], r[1], r[2] + 1, r[3], r[4])
            else:
                runs.append((y, x, 1, col, a))
        emit(runs)
        return "\n".join(out)


# =====================================================================
# Pizzalieferant (blickt nach rechts)
# =====================================================================
SKIN, SKIN_D = "#f2b48a", "#d98f68"
HAIR = "#4b2a20"
CAP, CAP_D = "#e4473a", "#b5302a"
SHIRT, SHIRT_D = "#f6c445", "#d29b2a"
PANTS, PANTS_B = "#3b5a98", "#2a4171"
SHOE, SHOE_B, SOLE = "#262a3c", "#1b1e2c", "#e9e6dc"
BOX_T, BOX_S, LOGO = "#ecc07a", "#b9813f", "#d9463a"


def courier_leg(c, hip, knee, foot, pants, shoe):
    fx, fy = foot
    c.line(*hip, *knee, pants, 3)
    c.line(*knee, fx, fy - 2, pants, 3)
    c.rect(fx - 1, fy - 2, 3, 1, shoe)
    c.rect(fx - 1, fy - 1, 4, 1, shoe)
    c.rect(fx - 1, fy, 4, 1, SOLE)


LEGS = {
    "run0": (((11, 24), (9, 27), (7, 30)), ((14, 24), (16, 27), (18, 30))),
    "run1": (((12, 24), (14, 26), (12, 28)), ((13, 24), (13, 27), (13, 30))),
    "run2": (((12, 24), (15, 27), (17, 30)), ((13, 24), (10, 27), (8, 29))),
    "run3": (((12, 24), (12, 27), (12, 30)), ((13, 24), (16, 26), (15, 28))),
    "jump": (((11, 24), (9, 26), (10, 29)), ((14, 24), (17, 25), (17, 28))),
}


def courier(pose):
    c = Canvas(27, 32)
    back, front = LEGS[pose]
    courier_leg(c, *back, PANTS_B, SHOE_B)
    # hinterer Arm (verdeckt) + Hüfte
    c.line(10, 16, 16, 19, SHIRT_D, 2)
    c.rect(9, 22, 8, 1, "#3b2a26")
    c.rect(9, 23, 8, 2, PANTS)
    courier_leg(c, *front, PANTS, SHOE)
    # Oberkörper
    c.rect(9, 15, 8, 7, SHIRT)
    c.rect(10, 14, 6, 1, SHIRT)
    c.rect(11, 15, 4, 1, SHIRT_D)            # Kragen
    c.rect(11, 18, 2, 1, LOGO)               # kleines Pizza-Logo
    c.set(11, 19, LOGO)
    c.rect(11, 13, 4, 1, SKIN)               # Hals
    # Kopf
    c.rect(9, 6, 8, 7, SKIN)
    c.rect(10, 13, 6, 1, SKIN)
    c.rect(8, 6, 2, 5, HAIR)                 # Haare hinten
    c.set(9, 11, HAIR)
    c.rect(10, 8, 2, 2, SKIN_D)              # Ohr
    c.rect(14, 7, 3, 1, HAIR)                # Augenbraue
    c.rect(15, 8, 1, 2, "#1c1f30")           # Auge
    c.rect(17, 9, 1, 2, SKIN)                # Nase
    c.rect(15, 11, 2, 1, "#a8504a")          # Mund
    # Kappe
    c.rect(10, 1, 6, 1, CAP)
    c.rect(9, 2, 8, 4, CAP)
    c.rect(15, 5, 5, 1, CAP_D)               # Schirm
    c.set(12, 1, CAP_D)
    # Pizzakartons
    c.rect(16, 14, 9, 1, BOX_T)
    c.rect(16, 15, 9, 1, BOX_S)
    c.rect(16, 16, 9, 1, BOX_T)
    c.rect(16, 17, 9, 1, BOX_S)
    c.rect(19, 14, 3, 1, LOGO)
    c.set(20, 16, LOGO)
    # vorderer Arm
    c.line(12, 16, 15, 18, SHIRT, 2)
    c.rect(15, 18, 3, 1, SKIN)
    c.rect(22, 18, 2, 1, SKIN)               # zweite Hand unter dem Karton

    # Licht & Schatten (Alpha)
    c.rim()
    c.shade(9, 6, 8, 1, SHADOW, .30)         # Kappe wirft Schatten
    c.shade(14, 10, 2, 1, "#ff6f6f", .40)    # Wange
    c.shade(16, 2, 1, 4, SHADOW, .25)
    c.shade(10, 2, 2, 2, LIGHT, .30)         # Glanz auf der Kappe
    c.shade(9, 19, 8, 3, SHADOW, .18)
    c.shade(16, 15, 9, 1, SHADOW, .10)
    c.fx.append((15, 8, LIGHT, .55))         # Augenglanz
    c.outline()
    return c


# =====================================================================
# T-Rex (blickt nach rechts)
# =====================================================================
G, G_D, G_L = "#58a55c", "#3b7a4b", "#7fc777"
BELLY, SPIKE = "#cde396", "#e9674f"
MOUTH, TONGUE, TOOTH = "#5b1628", "#d6566b", "#f6f1df"

REX_LEGS = [
    (((21, 33), (17, 40), (14, 47)), ((29, 34), (33, 40), (35, 47))),
    (((21, 33), (24, 40), (27, 47)), ((29, 34), (25, 40), (21, 45))),
    (((21, 33), (19, 40), (19, 45)), ((29, 34), (30, 41), (29, 47))),
]


def rex_leg(c, hip, knee, foot, col):
    fx, fy = foot
    c.line(*hip, *knee, col, 4)
    c.line(*knee, fx, fy - 1, col, 3)
    c.rect(fx - 3, fy - 1, 6, 2, col)
    c.set(fx + 3, fy, TOOTH)
    c.set(fx + 1, fy, TOOTH)


def rex(frame):
    c = Canvas(64, 49)
    back, front = REX_LEGS[frame]
    # Rückenzacken (werden vom Körper teilweise überdeckt)
    for x, y in ((12, 18.5), (17, 16.5), (22, 15), (27, 14.5), (32, 13.5), (37, 10.5)):
        c.poly([(x - 2.5, y + 2), (x, y - 3), (x + 2.5, y + 2)], SPIKE)
    # hinteres Bein
    c.ellipse(22, 31, 5, 5, G_D)
    rex_leg(c, *back, G_D)
    # Schwanz, Körper, Hals, Kopf
    c.poly([(1, 21), (10, 17), (22, 15), (24, 25), (18, 28), (8, 25)], G)
    c.ellipse(27, 25, 13, 10.5, G)
    c.poly([(32, 12), (43, 9), (46, 20), (37, 31), (30, 28)], G)
    c.poly([(38, 8), (42, 3), (56, 3), (60, 6), (61, 11), (58, 13), (42, 14), (38, 13)], G)
    c.poly([(43, 13), (60, 12), (58, 18), (44, 17)], MOUTH)
    c.poly([(42, 17), (58, 18), (59, 20), (56, 22), (45, 22), (41, 20)], G)
    c.rect(46, 16, 7, 1, TONGUE)
    for x in (46, 49, 52, 55):
        c.set(x, 13, TOOTH)
        c.set(x, 14, TOOTH)
    for x in (48, 51, 54):
        c.set(x, 17, TOOTH)
    # Bauch
    c.ellipse(31, 30, 9, 6, BELLY, only_filled=True)
    c.poly([(37, 22), (44, 18), (41, 27)], BELLY, only_filled=True)
    c.poly([(44, 21), (56, 21), (54, 22), (46, 22)], BELLY, only_filled=True)
    # Auge, Braue, Nasenloch
    c.rect(48, 5, 3, 3, "#ffe066")
    c.rect(49, 6, 2, 2, "#141414")
    c.rect(47, 4, 5, 1, G_D)
    c.set(58, 5, G_D)
    # Ärmchen
    c.line(38, 25, 42, 28, G, 2)
    c.set(44, 28, TOOTH)
    c.set(44, 27, TOOTH)
    # vorderes Bein
    c.ellipse(28, 31, 6, 6, G)
    rex_leg(c, *front, G)

    # Licht & Schatten (Alpha)
    c.rim()
    for (x, y, w) in ((18, 20, 3), (24, 18, 2), (22, 23, 2), (30, 19, 3), (14, 21, 2), (35, 16, 2), (27, 22, 1), (41, 7, 2)):
        c.shade(x, y, w, 1, G_D, .55)
    c.shade_ellipse(28, 31, 6, 6, SHADOW, .12)
    c.shade(40, 4, 14, 1, G_L, .5)               # Glanz auf dem Kopf
    c.shade(43, 13, 17, 1, SHADOW, .35)          # Schatten im Maul
    c.fx.append((48, 5, LIGHT, .6))              # Augenglanz
    c.glow(49.5, 6.5, 3.5, "#ffe066", .25)       # leuchtendes Auge
    c.outline()
    return c


# =====================================================================
# Hindernisse & Pickups
# =====================================================================
def crate():
    c = Canvas(22, 20)
    wood, dark, darker, light = "#bf7d44", "#93582f", "#7a4626", "#d89a5c"
    c.rect(1, 1, 20, 18, wood)
    for y in (6, 7, 12, 13):
        c.rect(3, y, 16, 1, dark if y in (7, 13) else wood)
    c.line(3, 15, 18, 3, light, 2)
    c.rect(1, 1, 20, 2, darker)
    c.rect(1, 17, 20, 2, darker)
    c.rect(1, 1, 2, 18, darker)
    c.rect(19, 1, 2, 18, darker)
    for x, y in ((2, 2), (19, 2), (2, 17), (19, 17)):
        c.set(x, y, "#e7d3a8")
    rnd = random.Random(3)
    for _ in range(14):
        c.shade(rnd.randint(4, 17), rnd.randint(4, 15), rnd.randint(1, 3), 1, darker, .35)
    c.rim()
    c.shade(3, 3, 16, 14, SHADOW, .08)
    c.outline()
    return c


def barrier():
    c = Canvas(30, 20)
    for y in range(4, 10):
        for x in range(1, 29):
            c.set(x, y, "#e5483c" if ((x - y) // 3) % 2 == 0 else "#f4efe4")
    c.rect(5, 10, 2, 7, "#8a94a8")
    c.rect(23, 10, 2, 7, "#8a94a8")
    c.rect(3, 17, 6, 2, "#3a4256")
    c.rect(21, 17, 6, 2, "#3a4256")
    c.rect(14, 3, 2, 1, "#3a4256")
    c.rect(13, 1, 4, 2, "#ffb43a")
    c.rim()
    c.shade(5, 10, 1, 7, LIGHT, .3)
    c.shade(1, 9, 28, 1, SHADOW, .2)
    c.fx.append((13, 1, LIGHT, .7))
    c.glow(15, 2, 7, "#ffcf5a", .5)
    c.outline()
    return c


def hydrant():
    c = Canvas(16, 21)
    red, dark = "#d8443f", "#a92f2f"
    c.rect(7, 1, 2, 1, red)
    c.ellipse(8, 5, 4.5, 3.5, red)
    c.rect(3, 7, 10, 2, dark)
    c.rect(4, 9, 8, 9, red)
    c.rect(1, 11, 3, 3, red)
    c.rect(12, 11, 3, 3, red)
    c.set(1, 12, "#f0c060")
    c.set(14, 12, "#f0c060")
    c.ellipse(8, 13, 1.6, 1.6, dark)
    c.rect(3, 18, 10, 2, dark)
    c.rim()
    c.shade(5, 3, 1, 15, LIGHT, .35)
    c.shade(10, 9, 2, 9, SHADOW, .25)
    c.outline()
    return c


def cone():
    c = Canvas(20, 20)
    c.poly([(8, 1), (12, 1), (16.5, 17), (3.5, 17)], "#f2792b")
    c.rect(0, 6, 20, 2, "#f6f2e6", only_filled=True)
    c.rect(0, 11, 20, 2, "#f6f2e6", only_filled=True)
    c.rect(1, 17, 18, 2, "#c4531c")
    c.rim()
    c.shade(13, 1, 4, 16, SHADOW, .22)
    c.shade(7, 2, 2, 15, LIGHT, .28)
    c.outline()
    return c


def pizza():
    c = Canvas(20, 20)
    crust, cheese, pep = "#d9984c", "#f8cf57", "#c8423a"
    c.poly([(2.5, 5), (17.5, 5), (10, 18.5)], cheese)
    c.rect(3, 1, 14, 1, crust)
    c.rect(2, 2, 16, 3, crust)
    for (x, y) in ((7, 8.5), (12.5, 9), (10, 13)):
        c.ellipse(x, y, 1.8, 1.8, pep)
    c.rect(6, 5, 2, 2, cheese)
    c.rect(13, 5, 1, 2, cheese)
    c.rim(light=.35)
    c.shade(2, 2, 16, 1, LIGHT, .25)
    for x in (4, 8, 12, 15):
        c.fx.append((x, 3, "#8a5a2a", .45))
    for (x, y) in ((6, 8), (12, 8), (9, 12)):
        c.fx.append((x, y, LIGHT, .45))
    c.shade(3, 5, 14, 1, "#e0702e", .45)
    c.outline()
    return c


def lamp():
    c = Canvas(15, 59)
    pole, dark = "#3d4a66", "#2a3349"
    c.rect(6, 8, 2, 46, pole)
    c.rect(5, 52, 4, 2, pole)
    c.rect(4, 54, 6, 4, dark)
    c.rect(6, 5, 6, 2, pole)
    c.rect(8, 7, 6, 2, dark)
    c.rect(9, 9, 4, 1, "#fff3b8")
    c.rim()
    c.shade(6, 8, 1, 46, LIGHT, .2)
    c.outline()
    c.glow(11, 9.5, 5, "#ffe9a0", .55)
    return c


# =====================================================================
# Hintergrund-Ebenen (kachelbar, ohne Outline)
# =====================================================================
FONT = {
    "P": ["111", "101", "111", "100", "100"],
    "I": ["111", "010", "010", "010", "111"],
    "Z": ["111", "001", "010", "100", "111"],
    "A": ["010", "101", "111", "101", "101"],
}


def skyline_far():
    W, H = 320, 56
    c = Canvas(W, H)
    rnd = random.Random(11)
    for tone, hmin, hmax in (("#17213b", 30, 54), ("#1f2b4a", 18, 40)):
        x = rnd.randint(0, 6)
        while x < W - 8:
            w = min(rnd.randint(12, 30), W - x)
            h = rnd.randint(hmin, hmax)
            c.rect(x, H - h, w, h, tone)
            if rnd.random() < .3:
                c.rect(x + w // 2, H - h - 5, 1, 5, tone)
            for wy in range(H - h + 3, H - 2, 4):
                for wx in range(x + 2, x + w - 2, 3):
                    if rnd.random() < .12:
                        c.fx.append((wx, wy, "#9fb4e6", .35))
            x += w + rnd.randint(0, 4)
    for x in range(W):
        for y in range(H):
            if c.filled(x, y) and not c.filled(x, y - 1):
                c.fx.append((x, y, "#8f9ad8", .25))
    return c


def city():
    W, H = 320, 76
    c = Canvas(W, H)
    rnd = random.Random(5)
    palette = ["#3a4f6e", "#4a5d7a", "#5c4a66", "#6e4f4a", "#3f5a5c", "#52506e"]
    x = 2
    first = True
    while x < W - 20:
        w = rnd.randint(26, 46)
        if W - x - w < 24:
            w = W - x - 3
        pizzeria = first and x > 100
        h = 58 if pizzeria else rnd.randint(26, 60)
        top = H - h
        col = "#7a3f3a" if pizzeria else rnd.choice(palette)
        c.rect(x, top, w, h, col)
        c.rect(x - 1, top, w + 2, 2, "#2a3550")
        c.shade(x - 1, top, w + 2, 1, LIGHT, .25)
        c.shade(x + w - 3, top + 2, 3, h - 2, SHADOW, .22)
        c.shade(x, top + 2, 1, h - 2, LIGHT, .10)
        # Fenster
        for wy in range(top + 5, H - 16, 7):
            for wx in range(x + 3, x + w - 5, 6):
                if rnd.random() < .45:
                    warm = rnd.choice(["#ffd37a", "#ffe3a0", "#ffc070"])
                    c.rect(wx, wy, 3, 4, warm)
                    c.glow(wx + 1.5, wy + 2, 4.5, "#ffcf70", .22)
                    c.fx.append((wx, wy + 3, "#c78a3a", .5))
                else:
                    c.rect(wx, wy, 3, 4, "#1c2840")
                    c.fx.append((wx, wy, "#7d9cc8", .4))
        # Erdgeschoss
        if pizzeria:
            c.rect(x + 3, H - 13, w - 6, 13, "#ffcf86")
            c.shade(x + 3, H - 13, w - 6, 13, "#ff9a3c", .35)
            for sx in range(x + 2, x + w - 2):
                c.rect(sx, H - 16, 1, 3, "#e5483c" if (sx // 3) % 2 == 0 else "#f4efe4")
            c.shade(x + 2, H - 14, w - 4, 1, SHADOW, .3)
            sx = x + w // 2 - 10
            sy = top + 8
            c.rect(sx - 2, sy - 2, 23, 9, "#2a1830")
            for i, ch in enumerate("PIZZA"):
                for ry, row in enumerate(FONT[ch]):
                    for rx, bit in enumerate(row):
                        if bit == "1":
                            c.set(sx + i * 4 + rx, sy + ry, "#ff7aa8")
            c.glow(sx + 9.5, sy + 2.5, 15, "#ff5d8f", .32)
            c.glow(x + w / 2, H - 6, 16, "#ffb35a", .25)
        elif rnd.random() < .6:
            dw = 5
            dx = x + rnd.randint(3, max(3, w - dw - 3))
            c.rect(dx, H - 9, dw, 9, "#2a2030")
            c.rect(dx + 1, H - 8, dw - 2, 3, "#ffd896")
            c.glow(dx + dw / 2, H - 7, 6, "#ffcf70", .25)
        # Dach-Details
        r = rnd.random()
        if r < .3 and w > 30:
            tx = x + rnd.randint(4, w - 14)
            c.rect(tx + 1, top - 3, 1, 3, "#2a3550")
            c.rect(tx + 7, top - 3, 1, 3, "#2a3550")
            c.rect(tx, top - 10, 9, 7, "#6a4a3a")
            c.rect(tx - 1, top - 11, 11, 1, "#4a3428")
            c.shade(tx, top - 10, 9, 1, LIGHT, .2)
        elif r < .55:
            ax = x + rnd.randint(3, w - 4)
            c.rect(ax, top - 9, 1, 9, "#2a3550")
            c.set(ax, top - 10, "#ff4d4d")
            c.glow(ax + .5, top - 9.5, 4, "#ff4d4d", .45)
        elif r < .8:
            ux = x + rnd.randint(2, w - 8)
            c.rect(ux, top - 3, 6, 3, "#5b6880")
            c.shade(ux, top - 3, 6, 1, LIGHT, .25)
        first = first and not pizzeria
        x += w + rnd.randint(3, 7)
    return c


def ground():
    W, H = 32, 28
    c = Canvas(W, H)
    rnd = random.Random(9)
    c.rect(0, 0, W, 1, "#a0a9bb")
    c.rect(0, 1, W, 9, "#6f788c")
    c.rect(0, 1, 1, 9, "#59617a")
    c.rect(16, 1, 1, 9, "#59617a")
    c.rect(0, 10, W, 2, "#a9b1c1")
    c.rect(0, 12, W, 2, "#5a6274")
    c.rect(0, 14, W, 14, "#2b3242")
    c.rect(6, 20, 12, 2, "#e6c35c")
    c.shade(0, 1, W, 1, LIGHT, .18)
    c.shade(1, 2, 15, 1, LIGHT, .08)
    c.shade(17, 2, 15, 1, LIGHT, .08)
    c.shade(0, 9, W, 1, SHADOW, .2)
    c.shade(0, 10, W, 1, LIGHT, .3)
    c.shade(0, 14, W, 2, SHADOW, .45)
    c.shade(0, 23, W, 5, SHADOW, .22)
    c.shade(6, 20, 12, 1, LIGHT, .3)
    for _ in range(40):
        x, y = rnd.randrange(W), rnd.randint(2, 27)
        if y in (10, 11, 12, 13):
            continue
        c.fx.append((x, y, LIGHT if rnd.random() < .5 else SHADOW, .12))
    return c


# =====================================================================
# Sheet zusammensetzen
# =====================================================================
def main():
    sprites = [
        ("COURIER_RUN_0", courier("run0")),
        ("COURIER_RUN_1", courier("run1")),
        ("COURIER_RUN_2", courier("run2")),
        ("COURIER_RUN_3", courier("run3")),
        ("COURIER_JUMP", courier("jump")),
        ("REX_RUN_0", rex(0)),
        ("REX_RUN_1", rex(1)),
        ("REX_RUN_2", rex(2)),
        ("CRATE", crate()),
        ("BARRIER", barrier()),
        ("HYDRANT", hydrant()),
        ("CONE", cone()),
        ("PIZZA", pizza()),
        ("LAMP", lamp()),
        ("SKYLINE_FAR", skyline_far()),
        ("CITY", city()),
        ("GROUND", ground()),
    ]
    sheet_w, pad = 330, 2
    x = y = shelf = 0
    placed = []
    for name, c in sprites:
        if x + c.w > sheet_w:
            x, y, shelf = 0, y + shelf + pad, 0
        placed.append((name, c, x, y))
        x += c.w + pad
        shelf = max(shelf, c.h)
    sheet_h = y + shelf

    body = "\n".join(c.svg(px, py) for (_, c, px, py) in placed)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{sheet_w}" height="{sheet_h}" '
           f'viewBox="0 0 {sheet_w} {sheet_h}" shape-rendering="crispEdges">\n'
           f'<!-- Pizza Run Sprite-Sheet – erzeugt von tools/gen_sprites.py; Hintergrund transparent -->\n'
           f'{body}\n</svg>\n')
    with open(os.path.join(ROOT, "assets", "sprites.svg"), "w") as f:
        f.write(svg)

    rs = ["// Automatisch erzeugt von tools/gen_sprites.py – nicht von Hand bearbeiten.",
          "// Werte in Sheet-Pixeln: (x, y, Breite, Höhe).", "",
          f"pub const SHEET_W: f64 = {sheet_w}.0;",
          f"pub const SHEET_H: f64 = {sheet_h}.0;", ""]
    for (name, c, px, py) in placed:
        rs.append(f"pub const {name}: (f64, f64, f64, f64) = ({px}.0, {py}.0, {c.w}.0, {c.h}.0);")
    with open(os.path.join(ROOT, "src", "atlas.rs"), "w") as f:
        f.write("\n".join(rs) + "\n")
    print(f"sprites.svg {sheet_w}x{sheet_h}, {len(svg) // 1024} KB, {len(placed)} Sprites")


if __name__ == "__main__":
    main()
