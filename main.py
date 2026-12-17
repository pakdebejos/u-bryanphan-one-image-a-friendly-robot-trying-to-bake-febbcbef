#!/usr/bin/env python3
"""A Friendly Robot Trying to Bake Bread — entry program.

Draws one original square picture of a tiny earnest kitchen robot, dusted
head to toe in flour, proudly presenting a hilariously lopsided sourdough
loaf, with a small signed-distance rasteriser in pure Python (standard
library only, no dependencies), and writes it to /output/entry.png
(or $MAKEFUN_OUTPUT_DIR/entry.png).
Deterministic: two runs produce byte-identical PNG files.
"""
import math, os, struct, zlib

W = H = 1024
SCENE = "a"

# ---------- tiny PNG writer ----------
def png_write(path, w, h, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(blob)

# ---------- canvas with smooth shapes ----------
class Canvas:
    def __init__(self, w, h, top, bottom):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)
        for y in range(h):
            t = y / (h - 1)
            r = int(top[0] + (bottom[0] - top[0]) * t)
            g = int(top[1] + (bottom[1] - top[1]) * t)
            b = int(top[2] + (bottom[2] - top[2]) * t)
            row = y * w * 3
            for x in range(w):
                i = row + x * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = r, g, b

    def blend(self, x, y, color, a):
        if 0 <= x < self.w and 0 <= y < self.h and a > 0.0:
            i = (y * self.w + x) * 3
            ia = 1.0 - a
            self.px[i] = int(self.px[i] * ia + color[0] * a)
            self.px[i + 1] = int(self.px[i + 1] * ia + color[1] * a)
            self.px[i + 2] = int(self.px[i + 2] * ia + color[2] * a)

    def _fill(self, bbox, dist, color):
        x0, y0, x1, y1 = bbox
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                d = dist(x, y)
                a = 0.5 - d
                if a > 0.0:
                    self.blend(x, y, color, min(1.0, a))

    def circle(self, cx, cy, r, color):
        self._fill((int(cx - r - 2), int(cy - r - 2), int(cx + r + 3), int(cy + r + 3)),
                   lambda x, y: math.hypot(x - cx, y - cy) - r, color)

    def ellipse(self, cx, cy, rx, ry, color):
        m = max(rx, ry)
        self._fill((int(cx - rx - 2), int(cy - ry - 2), int(cx + rx + 3), int(cy + ry + 3)),
                   lambda x, y: (math.hypot((x - cx) / rx, (y - cy) / ry) - 1.0) * m, color)

    def triangle(self, p1, p2, p3, color):
        def sd(x, y):
            def seg(px, py, ax, ay, bx, by):
                vx, vy = px - ax, py - ay
                wx, wy = bx - ax, by - ay
                t = max(0.0, min(1.0, (vx * wx + vy * wy) / (wx * wx + wy * wy)))
                return math.hypot(vx - wx * t, vy - wy * t)
            d = min(seg(x, y, *p1, *p2), seg(x, y, *p2, *p3), seg(x, y, *p3, *p1))
            s = ((p2[0] - p1[0]) * (y - p1[1]) - (p2[1] - p1[1]) * (x - p1[0]))
            s2 = ((p3[0] - p2[0]) * (y - p2[1]) - (p3[1] - p2[1]) * (x - p2[0]))
            s3 = ((p1[0] - p3[0]) * (y - p3[1]) - (p1[1] - p3[1]) * (x - p3[0]))
            inside = (s >= 0 and s2 >= 0 and s3 >= 0) or (s <= 0 and s2 <= 0 and s3 <= 0)
            return -d if inside else d
        xs = [p1[0], p2[0], p3[0]]; ys = [p1[1], p2[1], p3[1]]
        self._fill((int(min(xs) - 2), int(min(ys) - 2), int(max(xs) + 3), int(max(ys) + 3)), sd, color)

    def rrect(self, x0, y0, x1, y1, r, color):
        def sd(x, y):
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
            qx, qy = abs(x - cx) - (hx - r), abs(y - cy) - (hy - r)
            return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
        self._fill((x0 - 2, y0 - 2, x1 + 3, y1 + 3), sd, color)

    def line(self, x1, y1, x2, y2, wdt, color):
        def sd(x, y):
            vx, vy = x - x1, y - y1
            wx, wy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, (vx * wx + vy * wy) / (wx * wx + wy * wy)))
            return math.hypot(vx - wx * t, vy - wy * t) - wdt / 2
        self._fill((int(min(x1, x2) - wdt), int(min(y1, y2) - wdt),
                    int(max(x1, x2) + wdt + 1), int(max(y1, y2) + wdt + 1)), sd, color)

    def arc(self, cx, cy, r, a0, a1, wdt, color):
        # thick arc: distance to circle, clipped to angle range (radians, y down)
        def sd(x, y):
            ang = math.atan2(y - cy, x - cx)
            if ang < 0:
                ang += 2 * math.pi
            if not (a0 <= ang <= a1):
                return 999.0
            return abs(math.hypot(x - cx, y - cy) - r) - wdt / 2
        self._fill((int(cx - r - wdt), int(cy - r - wdt), int(cx + r + wdt + 1), int(cy + r + wdt + 1)), sd, color)

# ---------- palette: warm Pixar-ish kitchen ----------
WALL_T = (255, 196, 140); WALL_B = (255, 232, 196)
TILE = (250, 214, 170); TILE_L = (255, 238, 210)
WOOD = (166, 104, 58); WOOD_D = (126, 74, 40); WOOD_L = (196, 134, 80)
CREAM = (255, 248, 232); FLOUR = (255, 252, 244); FLOUR_SH = (240, 228, 204)
MINT = (126, 214, 196); MINT_D = (74, 168, 156); MINT_L = (188, 240, 226)
STEEL = (196, 214, 220); STEEL_D = (128, 152, 164)
SCREEN = (30, 52, 66); EYE = (150, 240, 255); BLUSH = (255, 150, 160)
CORAL = (244, 110, 92); CORAL_D = (208, 78, 66)
CRUST = (214, 140, 64); CRUST_D = (170, 100, 40); CRUST_L = (240, 182, 104)
SCORE = (252, 226, 178)
YELLOW = (255, 205, 84); SKY = (168, 226, 250); LEAF = (96, 184, 110)
DARK = (52, 44, 48)

# ---------- kitchen set dressing ----------
def window(c, x, y, s):
    # sunny window with coral curtains, top-left corner at (x, y)
    c.rrect(int(x - 14 * s), int(y - 14 * s), int(x + 314 * s), int(y + 374 * s), int(26 * s), WOOD)
    c.rrect(int(x), int(y), int(x + 300 * s), int(y + 360 * s), int(18 * s), SKY)
    c.circle(x + 222 * s, y + 84 * s, 46 * s, YELLOW)
    c.circle(x + 222 * s, y + 84 * s, 36 * s, (255, 226, 140))
    for cx, cy, r in ((84, 96, 40), (130, 82, 50), (66, 250, 34), (116, 240, 42)):
        c.ellipse(x + cx * s, y + cy * s, r * 1.5 * s, r * 0.62 * s, (255, 255, 255))
    # rolling green hills outside
    c.ellipse(x + 100 * s, y + 302 * s, 92 * s, 62 * s, LEAF)
    c.ellipse(x + 214 * s, y + 310 * s, 82 * s, 64 * s, (74, 160, 92))
    c.rrect(int(x - 16 * s), int(y + 358 * s), int(x + 316 * s), int(y + 388 * s), int(10 * s), WOOD)
    # window cross bars
    c.line(x + 150 * s, y, x + 150 * s, y + 360 * s, 13 * s, WOOD)
    c.line(x, y + 180 * s, x + 300 * s, y + 180 * s, 13 * s, WOOD)
    # curtains tied back on both sides
    for side in (0, 1):
        bx = x + (6 if side == 0 else 294) * s
        sgn = 1 if side == 0 else -1
        c.triangle((bx, y - 6 * s), (bx + sgn * 84 * s, y - 6 * s), (bx + sgn * 22 * s, y + 236 * s), CORAL)
        c.triangle((bx + sgn * 22 * s, y + 236 * s), (bx + sgn * 58 * s, y + 352 * s), (bx, y + 352 * s), CORAL_D)
        c.circle(bx + sgn * 26 * s, y + 240 * s, 13 * s, YELLOW)
    # little potted herb on the sill
    c.triangle((x + 196 * s, y + 360 * s), (x + 258 * s, y + 360 * s), (x + 246 * s, y + 412 * s), CORAL)
    c.triangle((x + 196 * s, y + 360 * s), (x + 208 * s, y + 412 * s), (x + 246 * s, y + 412 * s), CORAL_D)
    for dx, dy in ((-16, -34), (8, -48), (30, -30), (-2, -22)):
        c.ellipse(x + (227 + dx) * s, y + (360 + dy) * s, 15 * s, 26 * s, LEAF)

def shelf(c, x, y, s):
    # wall shelf with jam jars and a tiny plant, plank top at y
    for i, (col, hgt) in enumerate(((CORAL, 74), (YELLOW, 92), (MINT, 66))):
        jx = x + (34 + i * 84) * s
        c.rrect(int(jx - 30 * s), int(y - hgt * s), int(jx + 30 * s), int(y), int(12 * s), col)
        c.rrect(int(jx - 33 * s), int(y - (hgt + 16) * s), int(jx + 33 * s), int(y - hgt * s), int(8 * s), WOOD_D)
        c.ellipse(jx - 12 * s, y - hgt * 0.62 * s, 8 * s, 18 * s, (255, 255, 255))
    # stacked bowls at the right end
    c.ellipse(x + 292 * s, y - 16 * s, 52 * s, 20 * s, STEEL)
    c.ellipse(x + 292 * s, y - 40 * s, 44 * s, 17 * s, CORAL)
    c.rrect(int(x - 12 * s), int(y), int(x + 356 * s), int(y + 24 * s), int(10 * s), WOOD)
    c.triangle((x + 26 * s, y + 24 * s), (x + 62 * s, y + 24 * s), (x + 26 * s, y + 72 * s), WOOD_D)
    c.triangle((x + 318 * s, y + 24 * s), (x + 282 * s, y + 24 * s), (x + 318 * s, y + 72 * s), WOOD_D)

def oven(c, x, y, s, open_door=False):
    # friendly rounded oven, top-left at (x, y); warm glow inside
    c.rrect(int(x), int(y), int(x + 300 * s), int(y + 392 * s), int(34 * s), MINT_D)
    c.rrect(int(x + 14 * s), int(y + 14 * s), int(x + 286 * s), int(y + 378 * s), int(28 * s), MINT)
    # hob rings on top
    for dx in (76, 224):
        c.ellipse(x + dx * s, y + 40 * s, 52 * s, 15 * s, DARK)
        c.ellipse(x + dx * s, y + 40 * s, 30 * s, 9 * s, STEEL_D)
    # knobs row
    for i in range(4):
        kx = x + (52 + i * 66) * s
        c.circle(kx, y + 96 * s, 17 * s, CREAM)
        c.line(kx, y + 96 * s, kx + 10 * s, y + 84 * s, 6 * s, CORAL_D)
    # glowing window with a second, even wonkier loaf inside
    c.rrect(int(x + 38 * s), int(y + 140 * s), int(x + 262 * s), int(y + 320 * s), int(24 * s), DARK)
    c.rrect(int(x + 52 * s), int(y + 154 * s), int(x + 248 * s), int(y + 306 * s), int(18 * s), (255, 160, 70))
    c.ellipse(x + 150 * s, y + 300 * s, 96 * s, 20 * s, STEEL_D)
    c.ellipse(x + 118 * s, y + 262 * s, 66 * s, 46 * s, CRUST)
    c.ellipse(x + 186 * s, y + 282 * s, 42 * s, 28 * s, CRUST_L)
    c.arc(x + 112 * s, y + 252 * s, 30 * s, 3.6, 5.6, 8 * s, SCORE)
    if open_door:
        # door swung down, heat waves escaping
        c.rrect(int(x + 30 * s), int(y + 330 * s), int(x + 270 * s), int(y + 392 * s), int(16 * s), STEEL_D)
        for dx in (90, 150, 210):
            c.circle(x + dx * s, y + 128 * s, 13 * s, (255, 214, 150))
    else:
        c.line(x + 60 * s, y + 352 * s, x + 240 * s, y + 352 * s, 16 * s, STEEL_D)

def counter(c, y):
    # wooden worktop band across the bottom of the frame
    c.rrect(-10, y, 1034, 1034, 6, WOOD_L)
    c.rrect(-10, y, 1034, y + 34, 6, WOOD)
    for x in range(40, 1024, 128):
        c.line(x, y + 44, x - 26, 1024, 7, WOOD)
    c.rrect(-10, y + 34, 1034, y + 48, 4, WOOD_D)

def flour_sack(c, x, y, s, tipped=False):
    # paper flour sack with a wheat stalk printed on it, base at y
    if tipped:
        c.ellipse(x, y - 44 * s, 118 * s, 58 * s, (238, 216, 176))
        c.ellipse(x + 108 * s, y - 30 * s, 52 * s, 34 * s, FLOUR)
        c.ellipse(x + 168 * s, y - 10 * s, 84 * s, 20 * s, FLOUR)
        c.ellipse(x - 96 * s, y - 58 * s, 40 * s, 30 * s, (224, 196, 150))
        return
    c.rrect(int(x - 72 * s), int(y - 168 * s), int(x + 72 * s), int(y), int(22 * s), (238, 216, 176))
    c.rrect(int(x - 72 * s), int(y - 168 * s), int(x + 72 * s), int(y - 128 * s), int(18 * s), (224, 196, 150))
    c.ellipse(x, y - 166 * s, 58 * s, 17 * s, FLOUR)
    c.ellipse(x - 18 * s, y - 178 * s, 30 * s, 15 * s, FLOUR)
    # wheat emblem: stalk plus grains
    c.line(x, y - 34 * s, x, y - 108 * s, 7 * s, CRUST_D)
    for i in range(4):
        gy = y - (52 + i * 17) * s
        c.ellipse(x - 17 * s, gy, 15 * s, 9 * s, CRUST)
        c.ellipse(x + 17 * s, gy, 15 * s, 9 * s, CRUST)
    c.ellipse(x, y - 118 * s, 10 * s, 17 * s, CRUST)

def props(c, y):
    # rolling pin, eggs and a mixing bowl along the counter at height y
    c.line(64, y + 30, 286, y + 44, 38, WOOD_L)
    c.line(34, y + 27, 70, y + 30, 16, WOOD_D)
    c.line(280, y + 44, 318, y + 47, 16, WOOD_D)
    c.ellipse(178, y + 24, 62, 11, FLOUR)
    # bowl of eggs, right side
    c.ellipse(884, y - 6, 96, 46, CORAL)
    c.ellipse(884, y - 34, 96, 26, CORAL_D)
    for dx, dy in ((-44, -58), (2, -70), (48, -56)):
        c.ellipse(884 + dx, y + dy, 27, 34, (255, 240, 214))
        c.ellipse(876 + dx, y + dy - 12, 8, 12, (255, 255, 255))
    # cracked egg with a yolk escaping, for comic timing
    c.ellipse(742, y + 26, 40, 13, (255, 240, 214))
    c.circle(742, y + 20, 17, YELLOW)
    c.triangle((700, y + 6), (730, y + 30), (688, y + 34), (255, 240, 214))

# ---------- the star: tiny robot + lopsided loaf ----------
def loaf(c, cx, cy, s, lean=1):
    # hilariously lopsided sourdough: one huge proud bulge, one shy slope,
    # sitting with its base at cy, leaning toward `lean`
    c.ellipse(cx + lean * 118 * s, cy - 62 * s, 104 * s, 66 * s, CRUST)      # shy side
    c.ellipse(cx - lean * 66 * s, cy - 128 * s, 158 * s, 128 * s, CRUST)     # proud bulge
    c.ellipse(cx - lean * 96 * s, cy - 178 * s, 104 * s, 76 * s, CRUST_L)    # golden crown
    c.ellipse(cx + lean * 128 * s, cy - 88 * s, 70 * s, 42 * s, CRUST_L)
    c.ellipse(cx - lean * 158 * s, cy - 66 * s, 52 * s, 40 * s, CRUST_D)     # toasted cheek
    # flour dusting settled on top, kept subtle so it reads as dust
    for dx, dy, rx in ((-118, -216, 40), (-46, -238, 34), (22, -204, 28), (100, -120, 26)):
        c.ellipse(cx + lean * dx * s, cy + dy * s, rx * s, rx * 0.3 * s, (246, 216, 168))
    # scored slashes opening like a grin, drawn over the dusting
    c.arc(cx - lean * 84 * s, cy - 138 * s, 66 * s, 3.8, 5.7, 16 * s, SCORE)
    c.arc(cx - lean * 26 * s, cy - 96 * s, 52 * s, 3.95, 5.65, 13 * s, SCORE)
    c.arc(cx + lean * 116 * s, cy - 70 * s, 36 * s, 3.95, 5.65, 11 * s, SCORE)
    # soft steam puffs escaping at the sides, clear of his face
    for dx, dy, r in ((-242, -168, 17), (-262, -208, 22), (-248, -250, 16),
                      (242, -162, 16), (264, -200, 20), (252, -240, 15)):
        c.circle(cx + lean * dx * s, cy + dy * s, r * s, (255, 242, 222))

def robot(c, cx, base, s, tray_y=None, lean=1):
    """Tiny earnest robot centred at cx, feet at base, holding a tray of loaf.
    Returns the tray centre so callers can add flour puffs around it."""
    if tray_y is None:
        tray_y = base - 292 * s
    # soft shadow under his little feet
    c.ellipse(cx, base + 16 * s, 196 * s, 30 * s, (226, 176, 128))
    # stubby legs and big friendly boots, one toe turned out proudly
    for sgn in (-1, 1):
        c.line(cx + sgn * 62 * s, base - 96 * s, cx + sgn * 74 * s, base - 26 * s, 42 * s, STEEL_D)
        c.ellipse(cx + sgn * 88 * s, base - 14 * s, 66 * s, 28 * s, CORAL)
        c.ellipse(cx + sgn * 88 * s, base - 30 * s, 58 * s, 20 * s, CORAL_D)
        c.ellipse(cx + sgn * 64 * s, base - 26 * s, 20 * s, 10 * s, FLOUR)  # flour on boots
    # round mint body with a cream belly panel
    c.ellipse(cx, base - 268 * s, 168 * s, 186 * s, MINT)
    c.ellipse(cx + 86 * s, base - 196 * s, 92 * s, 120 * s, MINT_D)
    c.ellipse(cx - 8 * s, base - 246 * s, 112 * s, 132 * s, CREAM)
    # coral apron over the belly, pocket with a wooden spoon
    c.rrect(int(cx - 104 * s), int(base - 330 * s), int(cx + 92 * s), int(base - 128 * s), int(40 * s), CORAL)
    c.rrect(int(cx - 104 * s), int(base - 330 * s), int(cx + 92 * s), int(base - 292 * s), int(30 * s), CORAL_D)
    c.line(cx - 96 * s, base - 322 * s, cx - 58 * s, base - 418 * s, 17 * s, CORAL_D)
    c.line(cx + 84 * s, base - 322 * s, cx + 52 * s, base - 418 * s, 17 * s, CORAL_D)
    c.rrect(int(cx - 40 * s), int(base - 212 * s), int(cx + 52 * s), int(base - 142 * s), int(18 * s), CREAM)
    c.line(cx + 34 * s, base - 200 * s, cx + 78 * s, base - 262 * s, 15 * s, WOOD)
    c.ellipse(cx + 84 * s, base - 276 * s, 19 * s, 26 * s, WOOD_L)
    # flour handprint slapped on the apron
    c.ellipse(cx - 76 * s, base - 172 * s, 23 * s, 27 * s, FLOUR)
    for dx in (-24, -8, 8, 24):
        c.ellipse(cx + (-76 + dx) * s, base - 208 * s, 8 * s, 15 * s, FLOUR)
    # neck ring, then the big head
    c.rrect(int(cx - 52 * s), int(base - 500 * s), int(cx + 52 * s), int(base - 452 * s), int(16 * s), STEEL_D)
    hx, hy = cx - 6 * s, base - 622 * s
    # ear dials, one with a flour thumbprint
    for sgn in (-1, 1):
        c.circle(hx + sgn * 168 * s, hy + 18 * s, 42 * s, CORAL)
        c.circle(hx + sgn * 168 * s, hy + 18 * s, 24 * s, YELLOW)
    c.ellipse(hx - 176 * s, hy + 2 * s, 18 * s, 24 * s, FLOUR)
    # head shell: cream dome with mint shading
    c.rrect(int(hx - 168 * s), int(hy - 138 * s), int(hx + 168 * s), int(hy + 142 * s), int(96 * s), CREAM)
    c.ellipse(hx + 104 * s, hy + 76 * s, 76 * s, 78 * s, (242, 226, 198))
    # face screen
    c.rrect(int(hx - 132 * s), int(hy - 104 * s), int(hx + 132 * s), int(hy + 108 * s), int(72 * s), SCREEN)
    c.ellipse(hx - 74 * s, hy - 66 * s, 52 * s, 26 * s, (64, 96, 112))  # screen sheen
    # huge proud eyes glancing up at the loaf
    for sgn in (-1, 1):
        ex = hx + sgn * 62 * s
        c.ellipse(ex, hy - 18 * s, 34 * s, 46 * s, EYE)
        c.ellipse(ex + lean * 9 * s, hy - 36 * s, 17 * s, 24 * s, (255, 255, 255))
        c.circle(ex + lean * 14 * s, hy - 44 * s, 7 * s, SCREEN)
    # raised delighted brows
    c.arc(hx - 62 * s, hy - 62 * s, 44 * s, 3.65, 5.75, 11 * s, EYE)
    c.arc(hx + 62 * s, hy - 62 * s, 44 * s, 3.65, 5.75, 11 * s, EYE)
    # open beaming mouth with a little tongue
    c.ellipse(hx, hy + 58 * s, 44 * s, 34 * s, (255, 244, 226))
    c.ellipse(hx, hy + 70 * s, 30 * s, 20 * s, BLUSH)
    c.rrect(int(hx - 44 * s), int(hy + 22 * s), int(hx + 44 * s), int(hy + 52 * s), int(10 * s), SCREEN)
    # rosy cheeks, one dusted with flour
    c.ellipse(hx - 104 * s, hy + 44 * s, 26 * s, 17 * s, BLUSH)
    c.ellipse(hx + 104 * s, hy + 44 * s, 26 * s, 17 * s, BLUSH)
    c.ellipse(hx + 112 * s, hy + 30 * s, 20 * s, 14 * s, FLOUR)
    # crooked chef hat, sliding toward the proud side, dusted in flour
    tx, ty = hx - lean * 34 * s, hy - 138 * s
    c.ellipse(tx - 78 * s, ty - 52 * s, 76 * s, 62 * s, FLOUR)
    c.ellipse(tx + 66 * s, ty - 66 * s, 82 * s, 70 * s, FLOUR)
    c.ellipse(tx - 4 * s, ty - 104 * s, 92 * s, 78 * s, FLOUR)
    c.ellipse(tx + 44 * s, ty - 128 * s, 52 * s, 40 * s, (255, 255, 255))
    c.ellipse(tx + 92 * s, ty - 30 * s, 48 * s, 38 * s, FLOUR_SH)
    c.rrect(int(tx - 118 * s), int(ty - 34 * s), int(tx + 118 * s), int(ty + 26 * s), int(24 * s), CREAM)
    c.rrect(int(tx - 118 * s), int(ty + 2 * s), int(tx + 118 * s), int(ty + 26 * s), int(12 * s), FLOUR_SH)
    # antenna poking out beside the hat, heart light glowing
    c.line(hx + lean * 128 * s, hy - 118 * s, hx + lean * 176 * s, hy - 196 * s, 13 * s, STEEL_D)
    c.circle(hx + lean * 182 * s, hy - 208 * s, 24 * s, CORAL)
    c.circle(hx + lean * 174 * s, hy - 216 * s, 8 * s, (255, 255, 255))
    # arms reaching forward to hold the tray, elbows out with effort
    for sgn in (-1, 1):
        sx, sy = cx + sgn * 150 * s, base - 396 * s
        ex, ey = cx + sgn * 262 * s, tray_y + 104 * s
        wx, wy = cx + sgn * 208 * s, tray_y + 22 * s
        c.line(sx, sy, ex, ey, 46 * s, MINT_D)
        c.line(ex, ey, wx, wy, 40 * s, MINT)
        c.circle(sx, sy, 40 * s, MINT_D)
        c.circle(ex, ey, 25 * s, MINT_D)
        # (oven-mitt hands are drawn over the tray rim below)
    # the tray itself, slightly tilted by the loaf's proud side
    c.ellipse(cx, tray_y + 16 * s, 252 * s, 40 * s, STEEL_D)
    c.ellipse(cx, tray_y + 4 * s, 252 * s, 40 * s, STEEL)
    c.ellipse(cx, tray_y, 224 * s, 32 * s, (222, 234, 238))
    # flour drifts spilled across the tray
    c.ellipse(cx - 168 * s, tray_y + 2 * s, 58 * s, 13 * s, FLOUR)
    c.ellipse(cx + 178 * s, tray_y + 6 * s, 46 * s, 11 * s, FLOUR)
    loaf(c, cx, tray_y - 6 * s, s * 0.88, lean)
    # oven-mitt hands gripping the front rim of the tray, floury fingertips
    for sgn in (-1, 1):
        wx, wy = cx + sgn * 208 * s, tray_y + 22 * s
        c.ellipse(wx, wy + 10 * s, 46 * s, 36 * s, CORAL)
        c.ellipse(wx - sgn * 34 * s, wy - 12 * s, 21 * s, 17 * s, CORAL_D)
        c.ellipse(wx, wy - 14 * s, 27 * s, 12 * s, FLOUR)
        c.arc(wx, wy + 6 * s, 30 * s, 0.5, 2.6, 7 * s, CORAL_D)
    return cx, tray_y

def flour_puffs(c, cx, cy, s):
    # little flour clouds still floating from the last enthusiastic knead
    for dx, dy, r in ((-300, -190, 34), (-356, -96, 24), (312, -150, 28),
                      (366, -52, 20), (-268, 66, 20), (286, 84, 17)):
        c.circle(cx + dx * s, cy + dy * s, r * s, FLOUR)
        c.circle(cx + (dx + r) * s, cy + (dy + 8) * s, r * 0.66 * s, FLOUR)
        c.circle(cx + (dx - r) * s, cy + (dy + 10) * s, r * 0.6 * s, FLOUR_SH)
    # stray flour sparkles in the air
    for dx, dy in ((-210, -300), (196, -330), (-392, -230), (398, -262), (0, -392)):
        c.circle(cx + dx * s, cy + dy * s, 8 * s, (255, 255, 255))

def kitchen(c, oven_open=False):
    # tiled backsplash band behind the counter
    c.rrect(-10, 560, 1034, 820, 4, TILE)
    for x in range(0, 1025, 128):
        c.line(x, 560, x, 820, 6, TILE_L)
    c.line(-10, 646, 1034, 646, 6, TILE_L)
    c.line(-10, 734, 1034, 734, 6, TILE_L)
    # hanging utensils on the right wall
    c.line(700, 84, 972, 84, 12, WOOD_D)
    for ux, kind in ((742, "spoon"), (830, "whisk"), (918, "ladle")):
        c.line(ux, 84, ux, 128, 9, STEEL_D)
        if kind == "whisk":
            for dx in (-26, 0, 26):
                c.arc(ux + dx // 2, 162, 30, 0.4, 2.75, 8, STEEL)
            c.line(ux, 128, ux, 146, 13, WOOD)
        else:
            c.line(ux, 128, ux, 182, 13, WOOD)
            c.ellipse(ux, 208, 27, 32, STEEL)
            c.ellipse(ux - 9, 198, 10, 15, (255, 255, 255))

# ---------- three scene variants ----------
def scene_a():
    # hero shot: robot centre-frame presenting the loaf, full kitchen story
    c = Canvas(W, H, WALL_T, WALL_B)
    kitchen(c)
    window(c, 56, 64, 0.92)
    shelf(c, 620, 300, 0.94)
    oven(c, 742, 452, 0.86)
    counter(c, 842)
    flour_sack(c, 128, 972, 0.96)
    props(c, 958)
    tx, ty = robot(c, 470, 952, 0.86)
    flour_puffs(c, tx, ty, 0.86)
    # flour footprints trailing from the sack to his boots
    for i, (fx, fy) in enumerate(((238, 986), (300, 962), (356, 988))):
        c.ellipse(fx, fy, 26, 12, FLOUR)
    return c

def scene_b():
    # close-up: bigger face and loaf, kitchen reduced to warm hints
    c = Canvas(W, H, WALL_T, WALL_B)
    kitchen(c)
    window(c, 36, 44, 0.78)
    shelf(c, 668, 262, 0.82)
    counter(c, 884)
    flour_sack(c, 104, 1006, 0.82)
    props(c, 992)
    tx, ty = robot(c, 512, 1006, 1.06, tray_y=672)
    flour_puffs(c, tx, ty, 1.0)
    return c

def scene_c():
    # wide gag: tiny robot on a stool, oven door open, flour sack tipped over
    c = Canvas(W, H, WALL_T, WALL_B)
    kitchen(c)
    window(c, 56, 64, 0.92)
    shelf(c, 620, 300, 0.94)
    oven(c, 724, 440, 0.9, open_door=True)
    counter(c, 842)
    flour_sack(c, 196, 972, 1.0, tipped=True)
    props(c, 958)
    # wooden stool he stands on to reach the counter
    c.rrect(322, 856, 560, 888, 14, WOOD)
    for lx in (352, 530):
        c.line(lx, 888, lx - 18, 1006, 24, WOOD_D)
        c.line(lx, 888, lx + 18, 1006, 24, WOOD_D)
    tx, ty = robot(c, 442, 858, 0.78)
    c.rrect(322, 858, 560, 890, 14, WOOD)  # stool seat front, over his shadow
    flour_puffs(c, tx, ty, 0.92)
    return c

def main():
    c = {"a": scene_a, "b": scene_b, "c": scene_c}[SCENE]()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    png_write(os.path.join(out_dir, "entry.png"), W, H, c.px)

if __name__ == "__main__":
    main()
