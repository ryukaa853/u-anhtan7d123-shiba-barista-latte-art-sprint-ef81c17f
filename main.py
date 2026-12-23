#!/usr/bin/env python3
"""Miso the Shiba barista, mid-pour.

One original picture drawn entirely by this program: a focused Shiba Inu
barista in a teal apron carefully pouring a heart-and-rosetta latte art
into a ceramic cup.  Python standard library only (no network, no clock,
no randomness, no external assets): a tiny supersampling raster canvas
with hand-authored shapes and a pure-Python PNG encoder, so the grader's
two runs write byte-identical output.

Run:  MAKEFUN_OUTPUT_DIR=out python3 main.py   -> writes out/entry.png
Default output directory is /output.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor, box-downscaled at the end
CW, CH = W * SS, H * SS

# ---------------------------------------------------------------- palette --
INK    = (74, 44, 32)       # warm dark-brown outline
CREAM  = (255, 244, 224)
PAPER  = (255, 238, 214)
PEACH  = (248, 205, 160)
FUR    = (232, 145, 74)     # shiba orange
FUR_D  = (205, 112, 48)
FUR_L  = (246, 178, 105)
MUZZLE = (255, 240, 218)
PINK   = (244, 150, 150)
BLUSH  = (246, 160, 140)
TEAL   = (32, 122, 120)
TEAL_D = (22, 92, 94)
TEAL_L = (74, 168, 160)
RED    = (196, 62, 58)
GOLD   = (240, 183, 84)
WOOD   = (146, 92, 58)
WOOD_D = (112, 66, 40)
WOOD_L = (178, 122, 78)
COFFEE = (122, 72, 40)
COFFEE_L = (158, 102, 58)
MILK   = (255, 248, 232)
STEEL  = (196, 206, 214)
STEEL_D = (140, 154, 166)
STEEL_L = (232, 240, 246)
WHITE  = (255, 255, 255)
GREEN  = (88, 156, 92)
GREEN_D = (58, 118, 70)


# ----------------------------------------------------------------- canvas --
class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def span(self, y, x0, x1, color, alpha=255):
        """Fill one horizontal span in supersampled coordinates."""
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        row = y * CW * 3
        r, g, b = color
        if alpha >= 255:
            seg = bytes((r, g, b)) * (x1 - x0 + 1)
            self.px[row + x0 * 3: row + (x1 + 1) * 3] = seg
        else:
            ia = 255 - alpha
            for x in range(x0, x1 + 1):
                i = row + x * 3
                self.px[i]     = (r * alpha + self.px[i]     * ia) // 255
                self.px[i + 1] = (g * alpha + self.px[i + 1] * ia) // 255
                self.px[i + 2] = (b * alpha + self.px[i + 2] * ia) // 255

    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS) - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color, alpha)

    def line(self, p1, p2, width, color, alpha=255):
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(1, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255, close=False):
        seq = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a, b, width, color, alpha)

    def bezier(self, p0, p1, p2, p3=None, n=40):
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            if p3 is None:
                x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
                y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
            else:
                x = (u**3 * p0[0] + 3 * u * u * t * p1[0]
                     + 3 * u * t * t * p2[0] + t**3 * p3[0])
                y = (u**3 * p0[1] + 3 * u * u * t * p1[1]
                     + 3 * u * t * t * p2[1] + t**3 * p3[1])
            pts.append((x, y))
        return pts

    def curve(self, p0, p1, p2, p3, width, color, alpha=255):
        self.polyline(self.bezier(p0, p1, p2, p3), width, color, alpha)

    def shape(self, pts, color, outline=INK, ow=6, alpha=255):
        self.polygon(pts, color, alpha)
        if outline:
            self.polyline(pts, ow, outline, close=True)

    def blob(self, cx, cy, rx, ry, color, outline=INK, ow=6, alpha=255,
             wobble=0.0, phase=0.0):
        pts = []
        for i in range(64):
            a = 2 * math.pi * i / 64
            k = 1 + wobble * math.sin(3 * a + phase)
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        self.shape(pts, color, outline, ow, alpha)
        return pts

    def heart(self, cx, cy, s, color, outline=None, ow=4, alpha=255, tilt=0.0):
        pts = []
        for i in range(72):
            t = 2 * math.pi * i / 72
            x = 16 * math.sin(t) ** 3
            y = (13 * math.cos(t) - 5 * math.cos(2 * t)
                 - 2 * math.cos(3 * t) - math.cos(4 * t))
            xr = x * math.cos(tilt) + y * math.sin(tilt)
            yr = -x * math.sin(tilt) + y * math.cos(tilt)
            pts.append((cx + xr * s / 16, cy - yr * s / 16))
        self.shape(pts, color, outline, ow, alpha)

    def downscale(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * CW + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += self.px[i]; g += self.px[i + 1]; b += self.px[i + 2]
                o = (y * W + x) * 3
                n = SS * SS
                out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n
        return bytes(out)


# ------------------------------------------------------------------- text --
FONT = {
    'A': (".#.", "#.#", "###", "#.#", "#.#"), 'B': ("##.", "#.#", "##.", "#.#", "##."),
    'C': (".##", "#..", "#..", "#..", ".##"), 'E': ("###", "#..", "##.", "#..", "###"),
    'F': ("###", "#..", "##.", "#..", "#.."), 'H': ("#.#", "#.#", "###", "#.#", "#.#"),
    'I': ("###", ".#.", ".#.", ".#.", "###"), 'L': ("#..", "#..", "#..", "#..", "###"),
    'M': ("#...#", "##.##", "#.#.#", "#...#", "#...#"), 'N': ("#..#", "##.#", "#.##", "#..#", "#..#"),
    'O': (".#.", "#.#", "#.#", "#.#", ".#."), 'S': (".##", "#..", ".#.", "..#", "##."),
    'T': ("###", ".#.", ".#.", ".#.", ".#."), 'U': ("#.#", "#.#", "#.#", "#.#", "###"),
    'K': ("#.#", "#.#", "##.", "#.#", "#.#"), ' ': ("...", "...", "...", "...", "..."),
    '!': (".#.", ".#.", ".#.", "...", ".#."), "'": (".#.", ".#.", "...", "...", "..."),
}


def draw_text(c, text, cx, y, scale, color):
    width = sum((len(FONT[ch][0]) + 1) * scale for ch in text) - scale
    x = cx - width / 2
    for ch in text:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, cell in enumerate(line):
                if cell == '#':
                    c.rect(x + col * scale, y + row * scale, scale, scale, color)
        x += (len(glyph[0]) + 1) * scale


# ------------------------------------------------------------------- scene --
def bean(c, cx, cy, s, angle):
    pts = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        x, y = s * math.cos(a), s * 0.72 * math.sin(a)
        pts.append((cx + x * math.cos(angle) - y * math.sin(angle),
                    cy + x * math.sin(angle) + y * math.cos(angle)))
    c.shape(pts, COFFEE, INK, 3)
    c.curve((cx - s * 0.8 * math.cos(angle), cy - s * 0.8 * math.sin(angle)),
            (cx, cy - s * 0.35), (cx, cy + s * 0.35),
            (cx + s * 0.8 * math.cos(angle), cy + s * 0.8 * math.sin(angle)),
            3, COFFEE_L)


def paw(c, cx, cy, s, color=FUR, outline=INK):
    c.blob(cx, cy, s, s * 0.82, color, outline, 5)
    for dx in (-0.55, 0.0, 0.55):
        c.line((cx + dx * s, cy - s * 0.55), (cx + dx * s, cy - s * 0.1),
               3.5, INK)


def draw():
    c = Canvas()

    # wall: warm vertical gradient with soft panel stripes
    for y in range(H):
        t = y / H
        col = tuple(int(PAPER[i] + (PEACH[i] - PAPER[i]) * t) for i in range(3))
        c.rect(0, y, W, 1, col)
    for x in range(40, W, 128):
        c.rect(x, 0, 3, 790, PEACH, 90)
    # big arched window glow behind the barista
    arch = (c.bezier((150, 790), (150, 210), (300, 90), (512, 90), 30)
            + c.bezier((512, 90), (724, 90), (874, 210), (874, 790), 30))
    c.polygon(arch, (255, 226, 178), 200)
    c.polyline(arch, 7, (214, 158, 104))
    c.line((512, 92), (512, 790), 5, (214, 158, 104), 160)
    c.line((152, 430), (872, 430), 5, (214, 158, 104), 120)
    # sun disc + distant rooftops in the window
    c.circle(716, 226, 58, GOLD, 190)
    c.circle(716, 226, 44, (252, 204, 110), 220)
    for x, y, w, h in ((196, 352, 92, 78), (300, 378, 70, 52), (636, 366, 84, 64)):
        c.rect(x, y, w, h, (232, 170, 128), 150)
        c.polygon([(x - 8, y), (x + w / 2, y - 34), (x + w + 8, y)],
                  (206, 132, 96), 160)

    # hanging lamps
    for lx in (128, 896):
        c.line((lx, 0), (lx, 92), 5, INK)
        c.circle(lx, 150, 74, GOLD, 60)
        c.polygon([(lx - 52, 140), (lx + 52, 140), (lx + 26, 92), (lx - 26, 92)],
                  TEAL_D)
        c.polyline([(lx - 52, 140), (lx + 52, 140), (lx + 26, 92), (lx - 26, 92)],
                   5, INK, close=True)
        c.circle(lx, 152, 17, (255, 226, 150))
        c.circle(lx, 152, 17, (255, 226, 150))
    # bunting across the top
    bunt = c.bezier((30, 30), (330, 120), (694, 120), (994, 30), 60)
    c.polyline(bunt, 4, INK)
    flag_cols = [RED, GOLD, TEAL_L, PINK, TEAL]
    for i in range(9):
        p = bunt[4 + i * 6]
        q = bunt[7 + i * 6]
        c.shape([p, q, ((p[0] + q[0]) / 2, max(p[1], q[1]) + 44)],
                flag_cols[i % len(flag_cols)], INK, 4)

    # cafe sign, top-left
    c.shape([(56, 196), (300, 196), (300, 292), (56, 292)], TEAL_D, INK, 6)
    c.shape([(68, 208), (288, 208), (288, 280), (68, 280)], TEAL, None)
    draw_text(c, "SHIBA", 178, 222, 7, CREAM)
    draw_text(c, "CAFE", 178, 262, 5, GOLD)
    c.heart(92, 240, 15, PINK)
    c.heart(264, 240, 15, PINK)
    # menu board, top-right
    c.shape([(742, 196), (968, 196), (968, 356), (742, 356)], (62, 48, 44), INK, 6)
    draw_text(c, "MENU", 855, 214, 6, GOLD)
    draw_text(c, "LATTE", 855, 256, 5, CREAM)
    c.heart(855, 316, 20, MILK)
    for yy in (292, 338):
        c.line((782, yy), (828, yy), 4, CREAM, 150)
        c.line((882, yy), (928, yy), 4, CREAM, 150)
    # shelf with cups, left
    c.rect(52, 452, 196, 14, WOOD_D)
    c.rect(52, 452, 196, 5, WOOD_L)
    for i, col in enumerate((RED, TEAL_L, GOLD)):
        x = 76 + i * 62
        c.shape([(x, 414), (x + 42, 414), (x + 37, 452), (x + 5, 452)], col, INK, 4)
        c.curve((x + 42, 422), (x + 58, 424), (x + 58, 442), (x + 38, 444),
                5, col)
    # plant, right shelf
    c.rect(800, 452, 168, 14, WOOD_D)
    c.shape([(848, 400), (920, 400), (908, 452), (860, 452)], RED, INK, 5)
    for dx, dy, ang in ((-34, -52, -0.7), (0, -72, 0.0), (34, -52, 0.7),
                        (-18, -34, -0.35), (18, -34, 0.35)):
        leaf = []
        for i in range(25):
            t = i / 24
            wdt = 15 * math.sin(math.pi * t)
            bx, by = 884 + dx * t, 402 + dy * t
            leaf.append((bx - wdt * math.cos(ang), by - wdt * math.sin(ang)))
        for i in range(24, -1, -1):
            t = i / 24
            wdt = 15 * math.sin(math.pi * t)
            bx, by = 884 + dx * t, 402 + dy * t
            leaf.append((bx + wdt * math.cos(ang), by + wdt * math.sin(ang)))
        c.shape(leaf, GREEN, GREEN_D, 3)

    # ---------------------------------------------------------- the shiba --
    # curled tail peeking out on the left
    tail = []
    for i in range(49):
        a = math.pi * 0.9 + i / 48 * math.pi * 1.85
        r = 86 - i / 48 * 40
        tail.append((196 + r * math.cos(a), 640 + r * 0.9 * math.sin(a)))
    c.polyline(tail, 56, INK)
    c.polyline(tail, 44, FUR)
    c.polyline(tail[26:], 40, MUZZLE)
    c.polyline(tail, 10, FUR_L, 120)

    # torso: shirt then apron
    torso = (c.bezier((252, 830), (258, 640), (318, 540), (430, 532), 24)
             + c.bezier((430, 532), (548, 540), (612, 648), (620, 830), 24))
    c.shape(torso, (250, 246, 238), INK, 7)
    # shirt stripes
    for yy in (600, 648, 696, 744):
        c.line((272, yy), (600, yy - 14), 12, (236, 220, 196), 160)
    apron = (c.bezier((308, 830), (316, 660), (352, 586), (436, 580), 24)
             + c.bezier((436, 580), (524, 586), (562, 668), (568, 830), 24))
    c.shape(apron, TEAL, INK, 7)
    c.polyline(c.bezier((330, 830), (338, 676), (368, 610), (436, 604), 24),
               10, TEAL_L, 130)
    # apron neck strap + waist ties
    c.curve((372, 592), (392, 540), (482, 540), (502, 592), 15, TEAL_D)
    c.curve((372, 592), (392, 540), (482, 540), (502, 592), 6, TEAL_L)
    c.line((312, 742), (564, 742), 9, TEAL_D)
    c.heart(300, 742, 17, RED, INK, 4, tilt=0.5)
    c.heart(576, 742, 17, RED, INK, 4, tilt=-0.5)
    # apron pocket with paw logo + pencils
    c.shape([(382, 756), (492, 756), (484, 826), (390, 826)], TEAL_D, INK, 5)
    c.line((382, 756), (492, 756), 6, GOLD)
    c.ellipse(437, 798, 17, 14, CREAM)
    for dx, dy in ((-24, -16), (-8, -23), (8, -23), (24, -16)):
        c.ellipse(437 + dx, 798 + dy, 7, 9, CREAM)
    c.line((468, 756), (480, 716), 9, GOLD)
    c.line((486, 756), (502, 722), 9, RED)
    # name tag
    c.shape([(330, 624), (404, 618), (406, 652), (332, 658)], GOLD, INK, 4)
    draw_text(c, "MISO", 368, 626, 4, INK)
    # bow tie at the neck
    c.shape([(436, 566), (382, 540), (382, 592)], RED, INK, 5)
    c.shape([(436, 566), (490, 540), (490, 592)], RED, INK, 5)
    c.circle(436, 566, 15, (168, 44, 42), 255)
    c.polyline([(436, 566)], 1, INK)
    c.blob(436, 566, 15, 15, (168, 44, 42), INK, 4)

    # left arm resting toward the counter
    arm_l = (c.bezier((300, 620), (232, 668), (216, 740), (252, 796), 20)
             + c.bezier((252, 796), (292, 812), (330, 780), (338, 724), 20)
             + c.bezier((338, 724), (344, 668), (330, 628), (300, 620), 12))
    c.shape(arm_l, FUR, INK, 7)
    c.polyline(c.bezier((300, 620), (246, 664), (232, 728), (258, 786), 20),
               12, FUR_L, 140)

    # ears (behind head)
    ear_l = (c.bezier((300, 300), (268, 170), (292, 96), (330, 92), 18)
             + c.bezier((330, 92), (384, 120), (404, 210), (398, 292), 18))
    c.shape(ear_l, FUR, INK, 7)
    ear_li = (c.bezier((318, 272), (300, 190), (314, 140), (334, 138), 14)
              + c.bezier((334, 138), (366, 164), (378, 222), (374, 268), 14))
    c.shape(ear_li, PINK, None)
    ear_r = (c.bezier((472, 292), (470, 206), (496, 118), (544, 92), 18)
             + c.bezier((544, 92), (584, 98), (600, 184), (570, 302), 18))
    c.shape(ear_r, FUR, INK, 7)
    ear_ri = (c.bezier((498, 268), (498, 204), (516, 142), (538, 138), 14)
              + c.bezier((538, 138), (562, 146), (568, 216), (548, 274), 14))
    c.shape(ear_ri, PINK, None)
    # ear tips darker
    c.polygon(c.bezier((292, 170), (300, 104), (316, 92), (330, 92), 10)
              + c.bezier((330, 92), (356, 106), (374, 140), (386, 186), 10)
              + c.bezier((386, 186), (340, 150), (310, 156), (292, 170), 10),
              FUR_D, 150)

    # head: wide-cheeked blob
    head = []
    for i in range(96):
        a = 2 * math.pi * i / 96
        rx = 196 * (1 + 0.06 * math.cos(2 * a))
        ry = 176 * (1 - 0.04 * math.cos(2 * a))
        head.append((436 + rx * math.cos(a), 382 + ry * math.sin(a)))
    c.shape(head, FUR, INK, 8)
    # fur shading: warm shadow on the left, light on top-right
    c.ellipse(300, 420, 74, 128, FUR_D, 90)
    c.ellipse(540, 272, 96, 62, FUR_L, 110)
    # cream blaze up the forehead
    blaze = (c.bezier((436, 214), (404, 300), (398, 380), (410, 452), 20)
             + c.bezier((410, 452), (428, 470), (444, 470), (462, 452), 10)
             + c.bezier((462, 452), (474, 380), (468, 300), (436, 214), 20))
    c.polygon(blaze, MUZZLE, 235)
    # barista headband / visor band across the forehead
    band = (c.bezier((258, 300), (330, 218), (542, 218), (614, 300), 28)
            + c.bezier((614, 300), (540, 252), (332, 252), (258, 300), 28))
    c.shape(band, TEAL, INK, 6)
    c.polyline(c.bezier((282, 282), (350, 226), (522, 226), (590, 282), 24),
               9, TEAL_L, 160)
    c.heart(436, 252, 19, GOLD, INK, 4)
    # headband knot tails on the right
    c.shape([(606, 292), (668, 268), (652, 330), (612, 330)], TEAL_D, INK, 5)
    c.shape([(612, 322), (664, 330), (628, 376), (604, 352)], TEAL, INK, 5)

    # muzzle
    c.blob(436, 478, 128, 88, MUZZLE, None, 0)
    c.ellipse(436, 452, 104, 62, MUZZLE)
    # nose
    nose = (c.bezier((404, 438), (404, 414), (468, 414), (468, 438), 16)
            + c.bezier((468, 438), (462, 468), (410, 468), (404, 438), 16))
    c.shape(nose, (52, 34, 30), INK, 5)
    c.ellipse(424, 430, 13, 7, WHITE, 200)
    # mouth: small determined 'w' with tongue tip poking out (concentration!)
    c.curve((436, 466), (436, 488), (420, 500), (402, 494), 6, INK)
    c.curve((436, 466), (436, 488), (452, 500), (470, 494), 6, INK)
    tongue = (c.bezier((462, 492), (492, 486), (506, 502), (498, 524), 14)
              + c.bezier((498, 524), (488, 540), (466, 536), (460, 518), 12)
              + c.bezier((460, 518), (456, 500), (456, 494), (462, 492), 8))
    c.shape(tongue, PINK, INK, 5)
    c.curve((482, 498), (484, 512), (482, 524), (478, 532), 4,
            (214, 104, 110))
    # whisker dots
    for dx, dy in ((-78, -6), (-62, 8), (-88, 10), (78, -6), (62, 8), (88, 10)):
        c.circle(436 + dx, 478 + dy, 3.2, (190, 140, 105))
    # blush
    c.ellipse(300, 474, 34, 20, BLUSH, 170)
    c.ellipse(572, 474, 34, 20, BLUSH, 170)
    for sx in (-1, 1):
        for k in range(3):
            c.line((436 + sx * 128 + k * 12 - 12, 466 + k * 4),
                   (436 + sx * 128 + k * 12 - 2, 478 + k * 4), 4,
                   (232, 120, 105), 200)
    # eyes: big, glossy, glancing down-right at the cup; focused brows
    for ex in (348, 524):
        c.ellipse(ex, 392, 34, 42, WHITE)
        c.blob(ex, 392, 34, 42, WHITE, INK, 6)
        c.ellipse(ex + 11, 408, 21, 26, (58, 36, 28))
        c.ellipse(ex + 11, 408, 12, 15, (30, 18, 16))
        c.circle(ex + 17, 392, 8, WHITE)
        c.circle(ex + 2, 416, 4.5, WHITE, 220)
        # upper lash line
        c.curve((ex - 34, 384), (ex - 16, 350), (ex + 20, 348), (ex + 36, 380),
                9, INK)
    # cream brow spots (classic shiba 'eyebrows')
    c.ellipse(348, 322, 30, 15, MUZZLE, 235)
    c.ellipse(524, 322, 30, 15, MUZZLE, 235)
    # determined brows angled toward the pour
    c.curve((310, 330), (338, 314), (368, 316), (388, 330), 10, INK)
    c.curve((486, 330), (506, 314), (536, 314), (562, 330), 10, INK)
    # forehead fur strokes
    for dx in (-52, 0, 52):
        c.curve((436 + dx, 286), (436 + dx - 6, 300), (436 + dx + 6, 308),
                (436 + dx, 320), 4, FUR_D, 130)

    # right arm reaching out with the pitcher
    arm_r = (c.bezier((566, 612), (648, 576), (706, 566), (742, 590), 20)
             + c.bezier((742, 590), (756, 624), (724, 656), (664, 664), 16)
             + c.bezier((664, 664), (606, 668), (566, 648), (566, 612), 14))
    c.shape(arm_r, FUR, INK, 7)
    c.polyline(c.bezier((580, 606), (652, 576), (706, 572), (734, 592), 18),
               11, FUR_L, 140)
    # rolled shirt sleeve cuff
    cuff = (c.bezier((560, 596), (596, 580), (620, 592), (624, 624), 14)
            + c.bezier((624, 624), (626, 656), (600, 676), (568, 670), 14)
            + c.bezier((568, 670), (548, 634), (546, 610), (560, 596), 12))
    c.shape(cuff, (250, 246, 238), INK, 6)
    c.curve((566, 612), (590, 602), (608, 610), (614, 632), 6, RED)

    # --------------------------------------------------------------- counter --
    c.rect(0, 806, W, 218, WOOD)
    c.rect(0, 806, W, 26, WOOD_L)
    c.line((0, 806), (W, 806), 7, INK)
    c.line((0, 832), (W, 832), 5, WOOD_D)
    for x in range(64, W, 128):
        c.line((x, 850), (x, 1010), 5, WOOD_D, 150)
    for yy in (880, 940, 992):
        c.line((0, yy), (W, yy), 4, WOOD_D, 90)
    # counter-top sheen
    c.ellipse(512, 818, 470, 12, WHITE, 60)

    # croissant on a plate, left of the cup
    c.ellipse(196, 856, 118, 30, (90, 54, 34), 90)          # shadow
    c.ellipse(196, 846, 118, 32, WHITE)
    c.blob(196, 846, 118, 32, WHITE, INK, 5)
    c.ellipse(196, 842, 88, 22, (238, 228, 210))
    cro = (c.bezier((118, 838), (132, 786), (196, 766), (244, 788), 20)
           + c.bezier((244, 788), (282, 806), (282, 838), (252, 850), 14)
           + c.bezier((252, 850), (196, 864), (138, 858), (118, 838), 14))
    c.shape(cro, (222, 158, 84), INK, 6)
    for dx in (-52, -18, 18, 52):
        c.curve((196 + dx, 782 + abs(dx) * 0.28), (196 + dx - 8, 806),
                (196 + dx + 8, 826), (196 + dx, 846), 6, (184, 116, 56))
    c.ellipse(196, 792, 40, 14, (246, 196, 122), 170)

    # scattered coffee beans on the counter
    for bx, by, ang in ((372, 862, 0.4), (420, 884, -0.5), (500, 856, 0.9),
                        (548, 892, 0.2), (330, 902, -0.9), (612, 916, 0.6),
                        (452, 926, -0.3)):
        bean(c, bx, by, 17, ang)
    # small milk carton / jar behind beans
    c.shape([(96, 700), (168, 700), (168, 806), (96, 806)], CREAM, INK, 6)
    c.shape([(96, 700), (132, 664), (168, 700)], TEAL, INK, 6)
    c.heart(132, 748, 22, RED)
    draw_text(c, "MILK", 132, 780, 4, TEAL_D)

    # left paw on the counter
    c.ellipse(300, 838, 66, 20, (90, 54, 34), 80)
    paw(c, 300, 812, 52)

    # ------------------------------------------------------------ the cup --
    cup_cx, cup_top = 764, 724
    # saucer + shadow
    c.ellipse(cup_cx, 912, 196, 38, (90, 54, 34), 100)
    c.blob(cup_cx, 896, 196, 40, WHITE, INK, 6)
    c.ellipse(cup_cx, 890, 140, 27, (238, 228, 210))
    # handle (behind body, right side)
    handle = c.bezier((918, 756), (992, 748), (1002, 836), (922, 852), 28)
    c.polyline(handle, 34, INK)
    c.polyline(handle, 22, TEAL)
    c.polyline(handle, 8, TEAL_L, 160)
    # cup body
    body = (c.bezier((612, cup_top), (620, 820), (668, 886), (764, 890), 24)
            + c.bezier((764, 890), (860, 886), (908, 820), (916, cup_top), 24))
    c.shape(body + [(916, cup_top), (612, cup_top)], TEAL, INK, 7)
    c.polyline(c.bezier((640, 748), (650, 822), (686, 868), (736, 878), 20),
               16, TEAL_L, 130)
    # cream band + paw print on the cup
    band2 = (c.bezier((618, 800), (700, 824), (828, 824), (910, 800), 20)
             + c.bezier((910, 800), (906, 834), (884, 862), (848, 878), 14)
             + c.bezier((848, 878), (700, 892), (640, 862), (622, 830), 14)
             + c.bezier((622, 830), (618, 814), (618, 806), (618, 800), 8))
    c.polygon(band2, CREAM, 245)
    c.ellipse(764, 846, 20, 16, TEAL_D)
    for dx, dy in ((-28, -18), (-10, -26), (10, -26), (28, -18)):
        c.ellipse(764 + dx, 846 + dy, 8, 10, TEAL_D)
    # rim + latte surface
    c.blob(cup_cx, cup_top, 152, 52, WHITE, INK, 7)
    c.blob(cup_cx, cup_top, 136, 43, COFFEE, None, 0)
    c.ellipse(cup_cx, cup_top - 4, 122, 36, COFFEE_L, 150)
    c.ellipse(cup_cx - 40, cup_top - 12, 62, 18, (190, 132, 84), 130)
    # latte art: rosetta leaves fanning under a big cream heart
    for k in range(-3, 4):
        lx = cup_cx + k * 26
        ly = cup_top + 30 - abs(k) * 3
        leaf = []
        for i in range(21):
            t = i / 20
            wdt = 9 * math.sin(math.pi * t)
            leaf.append((lx - wdt + k * 7 * t, ly - 24 * t))
        for i in range(20, -1, -1):
            t = i / 20
            wdt = 9 * math.sin(math.pi * t)
            leaf.append((lx + wdt + k * 7 * t, ly - 24 * t))
        c.polygon(leaf, MILK, 225)
    c.heart(cup_cx, cup_top - 6, 36, MILK, COFFEE, 3)
    c.heart(cup_cx, cup_top - 6, 21, (250, 238, 214))
    # tiny hearts + dots in the crema
    for dx, dy, s in ((-92, 6, 11), (92, 6, 11), (-64, -20, 8), (64, -20, 8)):
        c.heart(cup_cx + dx, cup_top + dy, s, MILK, alpha=220)
    for dx, dy in ((-112, -8), (112, -8), (-40, 28), (40, 28)):
        c.circle(cup_cx + dx, cup_top + dy, 4.5, MILK, 220)

    # ------------------------------------------------------------- pitcher --
    # tilted steel milk pitcher held above the cup, spout at lower-left
    pit = [(700, 540), (806, 512), (838, 612), (792, 668), (706, 650),
           (676, 584)]
    c.shape(pit, STEEL, INK, 7)
    # spout lip
    c.shape([(700, 540), (664, 566), (690, 592), (712, 566)], STEEL_L, INK, 6)
    # milk surface inside the tilted rim
    c.blob(754, 528, 54, 17, MILK, INK, 5)
    c.ellipse(754, 526, 42, 12, WHITE)
    # steel shading + highlight
    c.polygon([(806, 512), (838, 612), (792, 668), (768, 640), (790, 540)],
              STEEL_D, 170)
    c.polyline([(716, 556), (706, 630)], 13, STEEL_L, 190)
    c.polyline([(688, 600), (700, 642)], 7, WHITE, 170)
    # pitcher handle (right side)
    ph = c.bezier((822, 540), (884, 548), (882, 622), (826, 632), 24)
    c.polyline(ph, 26, INK)
    c.polyline(ph, 15, STEEL_D)
    # pouring stream: a fine, steady ribbon of milk into the heart
    for wdt, col, al in ((13, (214, 196, 170), 120), (8, MILK, 255),
                         (3.5, WHITE, 255)):
        c.curve((682, 578), (700, 634), (736, 676), (758, 706), wdt, col, al)
    c.ellipse(760, 710, 17, 7, MILK, 230)
    c.circle(742, 700, 4, MILK)
    c.circle(778, 698, 3.5, MILK)
    # paw gripping the pitcher handle side
    paw(c, 726, 618, 40)

    # steam curls rising from the cup, ending in little hearts
    for sx, phase in ((664, 0.0), (864, 2.4)):
        pts = []
        for i in range(41):
            t = i / 40
            pts.append((sx + 18 * math.sin(t * 5.2 + phase), 676 - 96 * t))
        c.polyline(pts, 9, WHITE, 165)
        c.polyline(pts, 4, WHITE, 200)
    c.heart(660, 562, 13, PINK, alpha=225)
    c.heart(868, 562, 13, PINK, alpha=225)

    # sparkles of pride around the pour
    for sx, sy, s in ((612, 520, 16), (916, 664, 14), (640, 656, 11),
                      (908, 470, 12), (196, 560, 13)):
        c.polygon([(sx, sy - s), (sx + s * 0.28, sy - s * 0.28),
                   (sx + s, sy), (sx + s * 0.28, sy + s * 0.28),
                   (sx, sy + s), (sx - s * 0.28, sy + s * 0.28),
                   (sx - s, sy), (sx - s * 0.28, sy - s * 0.28)], GOLD, 235)

    # soft vignette
    for i in range(26):
        inset = i * 3
        alpha = 46 - i * 2
        if alpha <= 0:
            break
        c.rect(inset, inset, W - 2 * inset, 3, (120, 70, 40), alpha)
        c.rect(inset, H - inset - 3, W - 2 * inset, 3, (120, 70, 40), alpha)
        c.rect(inset, inset, 3, H - 2 * inset, (120, 70, 40), alpha)
        c.rect(W - inset - 3, inset, 3, H - 2 * inset, (120, 70, 40), alpha)
    return c


# --------------------------------------------------------------------- png --
def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    rgb = draw().downscale()
    write_png(os.path.join(out_dir, "entry.png"), rgb)


if __name__ == "__main__":
    main()
