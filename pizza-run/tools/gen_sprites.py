#!/usr/bin/env python3
"""Erzeugt das Sprite-Sheet für Pizza Run.

Ausgabe:
  assets/sprites.png  – Pixel-Art (RGBA) mit transparentem Hintergrund und Alphawerten
                        (Schatten, Lichtkanten, Leuchten, Fenster-Glow …)
  src/atlas.rs        – Positionen der Sprites im Sheet (für main.rs)

Aufruf:  python3 tools/gen_sprites.py
Ein PNG-Pixel = ein Pixel der Pixel-Art; das Spiel skaliert mit PX = 3.
"""
import os
import random
import struct
import zlib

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
    def blit(self, img, iw, ox, oy):
        """Deckende Pixel setzen, dann die Alpha-Ebene darüberblenden (Porter-Duff "over")."""
        def over(i, col, a):
            r, g, b = int(col[1:3], 16), int(col[3:5], 16), int(col[5:7], 16)
            dr, dg, db, da = img[i:i + 4]
            da /= 255
            oa = a + da * (1 - a)
            if oa <= 0:
                return
            img[i] = round((r * a + dr * da * (1 - a)) / oa)
            img[i + 1] = round((g * a + dg * da * (1 - a)) / oa)
            img[i + 2] = round((b * a + db * da * (1 - a)) / oa)
            img[i + 3] = round(oa * 255)

        for y in range(self.h):
            for x in range(self.w):
                v = self.base[y][x]
                if v is not None:
                    over(((oy + y) * iw + ox + x) * 4, v[0], v[1])
        for (x, y, col, a) in self.fx:
            over(((oy + y) * iw + ox + x) * 4, col, a)


def write_png(path, w, h, img):
    raw = b"".join(b"\x00" + bytes(img[y * w * 4:(y + 1) * w * 4]) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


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


def pigeon(frame):
    """Taube, fliegt nach links (dem Spieler entgegen)."""
    c = Canvas(22, 15)
    c.poly([(16, 7), (21, 6), (21, 10), (16, 10)], "#5f647c")
    c.ellipse(11, 9, 6.5, 3.5, "#8a8fa8")
    if frame == 0:
        c.poly([(8, 7.5), (16, 7.5), (14, 0.5)], "#b4b9ce")
        c.rect(13, 1, 2, 2, "#5f647c")
        c.set(10, 13, "#e8a33a")
        c.set(12, 13, "#e8a33a")
    else:
        c.poly([(8, 9), (16, 9), (12, 14.5)], "#b4b9ce")
        c.rect(11, 12, 2, 2, "#5f647c")
    c.ellipse(5, 6, 2.6, 2.6, "#7a7f9a")
    c.rect(1, 6, 2, 1, "#e8a33a")
    c.set(4, 5, "#141414")
    c.rim()
    c.shade_ellipse(6.5, 8.5, 2.5, 1.8, "#5fbf8a", .4)
    c.shade_ellipse(7.5, 9.5, 2.0, 1.5, "#b06ad2", .35)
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
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "E": ["111", "100", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "H": ["101", "101", "111", "101", "101"],
    "I": ["111", "010", "010", "010", "111"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["10001", "11011", "10101", "10001", "10001"],
    "N": ["1001", "1101", "1011", "1001", "1001"],
    "O": ["010", "101", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    "W": ["10001", "10001", "10101", "11011", "10001"],
    "Z": ["111", "001", "010", "100", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "2": ["110", "001", "010", "100", "111"],
    "4": ["101", "101", "111", "001", "001"],
    "6": ["011", "100", "110", "101", "010"],
    "/": ["001", "001", "010", "100", "100"],
    "'": ["1", "1", "0", "0", "0"],
    " ": ["00", "00", "00", "00", "00"],
}


def text_w(s, scale=1):
    return sum((len(FONT[ch][0]) + 1) * scale for ch in s) - scale


def text(c, x, y, s, col, scale=1):
    """Pixel-Schrift (3x5) zeichnen; gibt die Breite zurück."""
    cx = x
    for ch in s:
        g = FONT[ch]
        for ry, row in enumerate(g):
            for rx, bit in enumerate(row):
                if bit == "1":
                    c.rect(cx + rx * scale, y + ry * scale, scale, scale, col)
        cx += (len(g[0]) + 1) * scale
    return cx - x - scale


def glow_rect(c, x, y, w, h, col, amax, r):
    """Leuchten um ein Rechteck herum (z. B. Neon-Schriftzug)."""
    for yy in range(y - r, y + h + r):
        for xx in range(x - r, x + w + r):
            if not c.inb(xx, yy):
                continue
            dx = max(x - xx, 0, xx - (x + w - 1))
            dy = max(y - yy, 0, yy - (y + h - 1))
            d = (dx * dx + dy * dy) ** .5
            if d < r:
                a = round(amax * (1 - d / r) ** 1.5 * 20) / 20
                if a >= .05:
                    c.fx.append((xx, yy, col, a))


def skyline_far():
    W, H = 320, 56
    c = Canvas(W, H)
    rnd = random.Random(11)
    for tone, hmin, hmax in (("#17213b", 30, 54), ("#1f2b4a", 18, 40)):
        x = rnd.randint(0, 6)
        while x < W - 8:
            w = min(rnd.randint(12, 30), W - x)
            h = rnd.randint(hmin, hmax)
            kind = rnd.random()
            c.rect(x, H - h, w, h, tone)
            if kind < .15:      # Spitzdach
                c.poly([(x, H - h), (x + w / 2, H - h - 8), (x + w, H - h)], tone)
            elif kind < .28:    # Kuppel
                c.ellipse(x + w / 2, H - h, w / 3, 5, tone)
            elif kind < .4:     # Antenne
                c.rect(x + w // 2, H - h - 6, 1, 6, tone)
            for wy in range(H - h + 3, H - 2, 4):
                for wx in range(x + 2, x + w - 2, 3):
                    if rnd.random() < .12:
                        c.fx.append((wx, wy, "#9fb4e6", .35))
            x += w + rnd.randint(0, 4)
    # Baukran
    cx = 210
    c.rect(cx, 6, 2, 50, "#1f2b4a")
    c.rect(cx - 14, 6, 40, 2, "#1f2b4a")
    c.line(cx + 1, 2, cx + 24, 7, "#1f2b4a")
    c.line(cx + 1, 2, cx - 13, 7, "#1f2b4a")
    c.rect(cx + 20, 8, 1, 10, "#1f2b4a")
    c.glow(cx + 1, 3, 3, "#ff4d4d", .5)
    for x in range(W):
        for y in range(H):
            if c.filled(x, y) and not c.filled(x, y - 1):
                c.fx.append((x, y, "#8f9ad8", .25))
    return c


# ---------- Stadt: handgebaute Häuserzeile mit Geschäften ----------
WARM = ["#ffd37a", "#ffe3a0", "#ffc070"]


def building(c, x, w, h, col, ledge="#2a3550"):
    H = c.h
    top = H - h
    c.rect(x, top, w, h, col)
    c.rect(x - 1, top, w + 2, 2, ledge)
    c.shade(x - 1, top, w + 2, 1, LIGHT, .25)
    c.shade(x + w - 3, top + 2, 3, h - 2, SHADOW, .22)
    c.shade(x, top + 2, 1, h - 2, LIGHT, .10)
    return top


def windows(c, rnd, x0, y0, x1, y1, ww=3, wh=4, sx=6, sy=7, lit=.45, cool=False):
    for wy in range(y0, y1 - wh + 1, sy):
        for wx in range(x0, x1 - ww + 1, sx):
            if rnd.random() < lit:
                col = rnd.choice(["#d8ecff", "#bfe0ff"]) if cool else rnd.choice(WARM)
                c.rect(wx, wy, ww, wh, col)
                c.glow(wx + ww / 2, wy + wh / 2, 4.5, "#cfe6ff" if cool else "#ffcf70", .2)
                c.fx.append((wx, wy + wh - 1, "#000000", .15))
            else:
                c.rect(wx, wy, ww, wh, "#1c2840")
                c.fx.append((wx, wy, "#7d9cc8", .4))


def awning(c, x, y, w, cols):
    for sx in range(x, x + w):
        col = cols[(sx - x) // 3 % len(cols)]
        c.rect(sx, y, 1, 3, col)
        if (sx - x) % 3 != 2:
            c.set(sx, y + 3, col)
    c.shade(x, y, w, 1, LIGHT, .25)
    c.shade(x, y + 2, w, 2, SHADOW, .2)


def shopfront(c, x, y, w, h, light, glow_col):
    c.rect(x, y, w, h, light)
    c.shade(x, y, w, 2, SHADOW, .2)
    c.glow(x + w / 2, y + h, w * .7, glow_col, .22)


def shelves(c, rnd, x, y, w, rows):
    for r in range(rows):
        c.rect(x, y + r * 4 + 3, w, 1, "#8a8f9e")
        for sx in range(x, x + w, 2):
            if rnd.random() < .7:
                c.set(sx, y + r * 4 + 2, rnd.choice(["#e5483c", "#3b8fd9", "#f2c14e", "#5fbf6a", "#d96ad2"]))


def door(c, x, y, w=5, h=9, col="#2a2030", lit=True):
    c.rect(x, y, w, h, col)
    if lit:
        c.rect(x + 1, y + 1, w - 2, 3, "#ffd896")
        c.glow(x + w / 2, y + 2, 5, "#ffcf70", .25)


def city():
    W, H = 480, 80
    c = Canvas(W, H)
    rnd = random.Random(5)

    # 1) Backsteinhaus mit Feuertreppe
    x, w = 2, 44
    top = building(c, x, w, 58, "#7a4a3e")
    for y in range(top + 2, H, 2):
        off = (y // 2) % 2 * 2
        for bx in range(x + off, x + w, 4):
            c.fx.append((bx, y, SHADOW, .14))
    windows(c, rnd, x + 3, top + 5, x + 22, H - 12)
    windows(c, rnd, x + 26, top + 5, x + 40, H - 12)
    for py in range(top + 10, H - 12, 9):
        c.rect(x + 24, py, 17, 1, "#20232d")
        for rx in range(x + 24, x + 41, 2):
            c.set(rx, py - 2, "#20232d")
        c.rect(x + 24, py - 3, 17, 1, "#20232d")
        c.line(x + 26, py, x + 38, py + 8, "#20232d")
    door(c, x + 8, H - 9)
    c.rect(x + 6, H - 1, 9, 1, "#8a8f9e")

    # 2) LUIGI'S PIZZA
    x, w = 50, 64
    top = building(c, x, w, 50, "#d8c39a", ledge="#8a6a48")
    for wx in range(x + 6, x + w - 8, 12):
        c.rect(wx, top + 6, 5, 7, "#ffd37a")
        c.glow(wx + 2.5, top + 9, 5, "#ffcf70", .2)
        c.rect(wx - 2, top + 6, 2, 7, "#2f6b3e")
        c.rect(wx + 5, top + 6, 2, 7, "#2f6b3e")
        for fx in range(wx - 1, wx + 6):
            c.set(fx, top + 13, "#6b4a2a")
            if fx % 2:
                c.set(fx, top + 12, "#e5483c")
    c.rect(x, H - 32, w, 10, "#1f4a2e")
    c.shade(x, H - 32, w, 1, LIGHT, .25)
    tw = text_w("LUIGI'S PIZZA")
    tx = x + (w - tw) // 2
    text(c, tx, H - 30, "LUIGI'S PIZZA", "#ffe9a8")
    glow_rect(c, tx, H - 30, tw, 5, "#ffd56b", .3, 5)
    awning(c, x + 1, H - 22, w - 2, ["#2f9e52", "#f4efe4", "#e5483c"])
    c.rect(x + 2, H - 18, w - 4, 18, "#3a2418")
    shopfront(c, x + 4, H - 16, 30, 13, "#ffcf86", "#ff9a3c")
    c.ellipse(x + 26, H - 6, 6, 5, "#5a3a2a", only_filled=True)   # Pizzaofen
    c.ellipse(x + 26, H - 5, 3.5, 2.5, "#ff7a2a", only_filled=True)
    c.glow(x + 26, H - 5, 8, "#ff8a3a", .45)
    for (sx, sy) in ((x + 9, H - 10), (x + 15, H - 11)):           # Gäste-Silhouetten
        c.ellipse(sx, sy - 3, 1.6, 1.6, "#5a3a2a", only_filled=True)
        c.rect(sx - 2, sy - 1, 4, 4, "#5a3a2a", only_filled=True)
    c.rect(x + 4, H - 4, 30, 1, "#2a1810")
    door(c, x + 40, H - 14, 7, 14, "#5a3424")
    shopfront(c, x + 50, H - 16, 10, 13, "#ffcf86", "#ff9a3c")

    # 3) Büroturm aus Glas
    x, w = 118, 40
    top = building(c, x, w, 70, "#2f4f73", ledge="#1d2e48")
    windows(c, rnd, x + 2, top + 4, x + w - 2, H - 12, ww=2, wh=3, sx=4, sy=5, lit=.35, cool=True)
    for y in range(top + 2, H - 10):                                  # Spiegelung im Glas
        for xx in range(x, x + w):
            if (xx - x + (y - top) * .8) % 14 < 2:
                c.fx.append((xx, y, LIGHT, .07))
    c.rect(x + w // 2, top - 8, 1, 8, "#1d2e48")
    c.glow(x + w / 2 + .5, top - 8.5, 4, "#ff4d4d", .5)
    c.set(x + w // 2, top - 9, "#ff4d4d")
    shopfront(c, x + 3, H - 10, w - 6, 10, "#d8ecff", "#9fd0ff")
    for mx in range(x + 3, x + w - 3, 6):
        c.rect(mx, H - 10, 1, 10, "#1d2e48")

    # 4) kleiner Park mit Bäumen und Bank
    x = 162
    for (tx, th, r) in ((x + 6, 20, 7), (x + 19, 26, 8)):
        c.rect(tx, H - th + r, 2, th - r, "#4a3428")
        c.ellipse(tx + 1, H - th + 2, r, r * .85, "#2f6b3e")
        c.ellipse(tx - 1, H - th + 5, r * .7, r * .6, "#3f8a4e")
        c.shade_ellipse(tx + 3, H - th - 1, r * .6, r * .5, LIGHT, .15)
        c.shade_ellipse(tx + 1, H - th + 6, r, r * .4, SHADOW, .25)
    c.rect(x + 9, H - 4, 8, 1, "#8a5a3a")
    c.rect(x + 9, H - 6, 8, 1, "#8a5a3a")
    c.rect(x + 10, H - 3, 1, 3, "#3a2c2c")
    c.rect(x + 15, H - 3, 1, 3, "#3a2c2c")
    for fx in range(x, x + 30, 2):
        c.rect(fx, H - 3, 1, 3, "#2a3550")

    # 5) 6/11 – Späti/Minimarkt
    x, w = 196, 60
    top = building(c, x, w, 36, "#e9e4d8", ledge="#9aa2b2")
    c.rect(x, top + 2, w, 2, "#2bb3a3")
    c.rect(x, top + 4, w, 2, "#f2c14e")
    c.rect(x, top + 6, w, 2, "#e5483c")
    pw = text_w("6/11", 2) + 6
    px0 = x + w - pw - 4
    c.rect(px0, top + 10, pw, 14, "#ffffff")
    c.shade(px0, top + 10, pw, 1, SHADOW, .15)
    text(c, px0 + 3, top + 12, "6/11", "#e5483c", 2)
    c.rect(px0 + 3, top + 23, pw - 6, 1, "#2bb3a3")
    glow_rect(c, px0, top + 10, pw, 14, "#e8f6ff", .25, 4)
    text(c, x + 4, top + 14, "24H", "#2bb3a3")
    shopfront(c, x + 3, H - 9, w - 6, 9, "#e8f6ff", "#bfe6ff")
    shelves(c, rnd, x + 4, H - 9, w - 8, 2)
    for mx in range(x + 3, x + w - 3, 9):
        c.rect(mx, H - 9, 1, 9, "#9aa2b2")
    c.rect(x + 3, H - 10, w - 6, 1, "#9aa2b2")
    c.rect(x + 4, top - 3, 6, 3, "#9aa2b2")
    c.rect(x + w - 12, top - 3, 8, 3, "#9aa2b2")

    # 6) buntes Reihenhaus mit Spitzdach
    x, w = 260, 38
    top = building(c, x, w, 48, "#4f7f8a", ledge="#2a4a52")
    c.poly([(x - 2, top + 1), (x + w / 2, top - 10), (x + w + 2, top + 1)], "#3a2c3a")
    c.shade(x, top - 2, w // 2, 2, LIGHT, .15)
    c.rect(x + w // 2 - 2, top - 6, 4, 4, "#ffd37a")
    c.glow(x + w / 2, top - 4, 4, "#ffcf70", .25)
    windows(c, rnd, x + 4, top + 5, x + w - 3, H - 14, ww=4, wh=5, sx=9, sy=9, lit=.55)
    c.rect(x + 2, H - 22, w - 4, 1, "#20232d")
    for rx in range(x + 2, x + w - 2, 2):
        c.rect(rx, H - 25, 1, 3, "#20232d")
    for px in range(x + 4, x + w - 4, 5):
        c.set(px, H - 23, "#5fbf6a")
        c.set(px + 1, H - 24, "#e56ab2")
    door(c, x + w // 2 - 3, H - 10, 6, 10, "#7a3a3a")
    c.rect(x + w // 2 - 5, H - 1, 10, 1, "#8a8f9e")

    # 7) BIG NUT MART – Supermarkt mit Riesen-Nuss auf dem Dach
    x, w = 302, 74
    top = building(c, x, w, 34, "#6e4a36", ledge="#3e2a1e")
    c.rect(x, top + 3, w, 9, "#e88a2e")
    c.shade(x, top + 3, w, 1, LIGHT, .3)
    c.shade(x, top + 11, w, 1, SHADOW, .3)
    tw = text_w("BIG NUT MART")
    tx = x + (w - tw) // 2
    text(c, tx, top + 5, "BIG NUT MART", "#fff2c4")
    glow_rect(c, tx, top + 5, tw, 5, "#ffd9a0", .25, 4)
    nx = x + w // 2
    c.rect(nx - 6, top - 6, 1, 6, "#3e2a1e")
    c.rect(nx + 6, top - 6, 1, 6, "#3e2a1e")
    c.ellipse(nx + .5, top - 13, 7, 8, "#c47f3a")                    # Nuss
    c.shade_ellipse(nx - 2, top - 15, 3, 4, LIGHT, .25)
    c.shade_ellipse(nx + 3, top - 10, 4, 4, SHADOW, .2)
    c.ellipse(nx + .5, top - 20, 8, 4, "#6b4a2a")                    # Hütchen
    for hx in range(nx - 6, nx + 8, 2):
        c.fx.append((hx, top - 21, SHADOW, .3))
    c.rect(nx, top - 26, 1, 3, "#4a3428")
    c.glow(nx + .5, top - 13, 13, "#ffb35a", .18)
    shopfront(c, x + 3, H - 18, w - 6, 18, "#fff1d6", "#ffd9a0")
    shelves(c, rnd, x + 5, H - 17, w - 10, 3)
    for mx in range(x + 3, x + w - 3, 10):
        c.rect(mx, H - 18, 1, 18, "#3e2a1e")
    for cx in (x + 8, x + 13, x + w - 14):                           # Einkaufswagen
        c.rect(cx, H - 4, 4, 2, "#b8c0cc")
        c.rect(cx, H - 5, 5, 1, "#b8c0cc")
        c.set(cx, H - 1, "#3a4256")
        c.set(cx + 3, H - 1, "#3a4256")

    # 8) Lagerhalle mit Werbetafel
    x, w = 380, 50
    top = building(c, x, w, 38, "#56607a", ledge="#3a4256")
    for vx in range(x + 1, x + w, 2):
        c.shade(vx, top + 2, 1, 36, SHADOW, .12)
    c.rect(x + 8, H - 14, 22, 14, "#7a8496")
    for gy in range(H - 14, H, 2):
        c.shade(x + 8, gy, 22, 1, SHADOW, .25)
    c.rect(x + 7, H - 15, 24, 1, "#f2c14e")
    door(c, x + 36, H - 9)
    bx, by = x + 3, top - 22
    c.rect(bx + 8, by + 16, 2, 6, "#2a3349")
    c.rect(bx + 34, by + 16, 2, 6, "#2a3349")
    c.rect(bx, by, 44, 16, "#f4efe4")
    c.rect(bx + 1, by + 1, 42, 14, "#2a2a5c")
    text(c, bx + 4, by + 3, "EAT", "#ffd56b")
    text(c, bx + 4, by + 9, "PIZZA", "#ff7aa8")
    c.poly([(bx + 28, by + 3), (bx + 40, by + 3), (bx + 34, by + 14)], "#f8cf57")
    c.rect(bx + 28, by + 2, 12, 2, "#d9984c")
    c.set(bx + 32, by + 6, "#c8423a")
    c.set(bx + 35, by + 8, "#c8423a")
    c.rect(bx + 4, by + 16, 3, 1, "#3a4256")
    c.rect(bx + 37, by + 16, 3, 1, "#3a4256")
    glow_rect(c, bx, by, 44, 16, "#fff2c4", .2, 5)

    # 9) Hochhaus mit Wasserturm und Waschsalon
    x, w = 434, 42
    top = building(c, x, w, 64, "#5c4a66", ledge="#3a2c44")
    windows(c, rnd, x + 3, top + 5, x + w - 3, H - 14)
    c.rect(x + 8, top - 3, 1, 3, "#2a3550")
    c.rect(x + 16, top - 3, 1, 3, "#2a3550")
    c.rect(x + 7, top - 11, 11, 8, "#6a4a3a")
    c.rect(x + 6, top - 12, 13, 1, "#4a3428")
    c.shade(x + 7, top - 11, 11, 1, LIGHT, .2)
    shopfront(c, x + 3, H - 12, w - 6, 12, "#bfe6ff", "#7fd0ff")
    for i in range(4):
        c.ellipse(x + 8 + i * 8, H - 5, 2.5, 2.5, "#e8f0f8", only_filled=True)
        c.ellipse(x + 8 + i * 8, H - 5, 1.3, 1.3, "#5a8ab8", only_filled=True)
    c.rect(x + 3, H - 17, w - 6, 5, "#20232d")
    text(c, x + (w - text_w("WASH")) // 2, H - 17, "WASH", "#7fd0ff")
    glow_rect(c, x + 3, H - 17, w - 6, 5, "#7fd0ff", .3, 4)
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
# App-Icon (Web-App / Android): Kurier mit Pizza vor Nachthimmel
# =====================================================================
def make_icons(courier_c, pizza_c):
    n = 48
    img = bytearray(n * n * 4)
    top, bot = (0x1d, 0x27, 0x55), (0x0b, 0x10, 0x20)
    for y in range(n):
        t = y / (n - 1)
        col = [round(top[i] + (bot[i] - top[i]) * t) for i in range(3)]
        for x in range(n):
            i = (y * n + x) * 4
            img[i:i + 4] = bytes(col + [255])
            if (x - 37) ** 2 + (y - 10) ** 2 <= 20:  # Mond
                img[i:i + 4] = bytes([0xff, 0xf2, 0xc4, 255])
            if y >= 41:  # Gehweg
                img[i:i + 4] = bytes([0x3a, 0x40, 0x58, 255] if y == 41 else [0x22, 0x27, 0x38, 255])
    courier_c.blit(img, n, 8, 10)
    pizza_c.blit(img, n, 30, 24)
    for size, name in [(192, "icon-192.png"), (512, "icon-512.png"), (180, "apple-touch-icon.png")]:
        big = bytearray(size * size * 4)
        for y in range(size):
            sy = y * n // size
            for x in range(size):
                j = (sy * n + x * n // size) * 4
                big[(y * size + x) * 4:(y * size + x) * 4 + 4] = img[j:j + 4]
        write_png(os.path.join(ROOT, "assets", name), size, size, big)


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
        ("PIGEON_0", pigeon(0)),
        ("PIGEON_1", pigeon(1)),
        ("LAMP", lamp()),
        ("SKYLINE_FAR", skyline_far()),
        ("CITY", city()),
        ("GROUND", ground()),
    ]
    sheet_w, pad = 490, 2
    x = y = shelf = 0
    placed = []
    for name, c in sprites:
        if x + c.w > sheet_w:
            x, y, shelf = 0, y + shelf + pad, 0
        placed.append((name, c, x, y))
        x += c.w + pad
        shelf = max(shelf, c.h)
    sheet_h = y + shelf

    img = bytearray(sheet_w * sheet_h * 4)
    for (_, c, px, py) in placed:
        c.blit(img, sheet_w, px, py)
    out = os.path.join(ROOT, "assets", "sprites.png")
    write_png(out, sheet_w, sheet_h, img)

    rs = ["// Automatisch erzeugt von tools/gen_sprites.py – nicht von Hand bearbeiten.",
          "// Werte in Sheet-Pixeln: (x, y, Breite, Höhe).", "",
          f"pub const SHEET_W: f64 = {sheet_w}.0;",
          f"pub const SHEET_H: f64 = {sheet_h}.0;", ""]
    for (name, c, px, py) in placed:
        rs.append(f"pub const {name}: (f64, f64, f64, f64) = ({px}.0, {py}.0, {c.w}.0, {c.h}.0);")
    with open(os.path.join(ROOT, "src", "atlas.rs"), "w") as f:
        f.write("\n".join(rs) + "\n")
    make_icons(courier("run1"), pizza())
    print(f"sprites.png {sheet_w}x{sheet_h}, {os.path.getsize(out) // 1024} KB, {len(placed)} Sprites")


if __name__ == "__main__":
    main()
