#!/usr/bin/env python3
"""NOT ME. -- a proud golden retriever amid exploded sofa cushion fluff.

Pure-stdlib editorial cartoon. Renders at 2x with a small scanline
rasterizer, box-downsamples to 1024x1024 and writes a PNG to
/output/entry.png (falling back to ./entry.png if /output is not
writable, or to a path given as argv[1] for local testing).
"""

import math
import os
import struct
import sys
import zlib

SS = 2                 # supersampling factor
SIZE = 1024            # final image is SIZE x SIZE
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
WALL_TOP = (23, 92, 94)        # deep teal
WALL_BOT = (35, 122, 118)
FLOOR_TOP = (146, 96, 58)      # warm wood
FLOOR_BOT = (110, 68, 40)
RUG = (24, 74, 82)
RUG_RING = (214, 164, 92)
SOFA = (130, 38, 60)           # burgundy
SOFA_LIGHT = (160, 58, 84)
SOFA_DARK = (104, 29, 49)
SOFA_LINE = (74, 18, 36)
LINING = (243, 226, 196)       # torn cushion lining
FLUFF = (255, 251, 242)
FLUFF_SHADE = (233, 227, 215)
FLUFF_SHADOW = (205, 198, 188)
GOLD = (232, 163, 61)          # retriever coat
GOLD_DARK = (201, 123, 38)
GOLD_DEEP = (172, 98, 28)
CREAM = (250, 232, 200)
INK = (58, 36, 22)             # warm dark-brown outline
NOSE = (46, 32, 28)
WHITE = (255, 255, 255)
BLUSH = (244, 160, 140)
BUBBLE_INK = (30, 52, 66)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(H)]

    def span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        row[x0 * 3:(x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def span_alpha(self, y, x0, x1, color, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        row = self.rows[y]
        ia = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = x * 3
            row[i] = int(row[i] * ia + color[0] * alpha)
            row[i + 1] = int(row[i + 1] * ia + color[1] * alpha)
            row[i + 2] = int(row[i + 2] * ia + color[2] * alpha)

    # -- shapes, all coordinates in final-image (1024) space -------------
    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self.span(y, int(x0 * SS), int(x1 * SS), color)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        y0 = int((cy - ry) * SS)
        y1 = int((cy + ry) * SS)
        for y in range(y0, y1 + 1):
            fy = (y / SS - cy) / ry
            if abs(fy) > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - fy * fy)
            if alpha >= 1.0:
                self.span(y, int((cx - dx) * SS), int((cx + dx) * SS), color)
            else:
                self.span_alpha(y, int((cx - dx) * SS),
                                int((cx + dx) * SS), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        y0 = int(min(ys) * SS)
        y1 = int(max(ys) * SS)
        n = len(pts)
        for y in range(y0, y1 + 1):
            fy = y / SS
            nodes = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if (y_a <= fy < y_b) or (y_b <= fy < y_a):
                    t = (fy - y_a) / (y_b - y_a)
                    nodes.append(x_a + t * (x_b - x_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                if alpha >= 1.0:
                    self.span(y, int(nodes[i] * SS),
                              int(nodes[i + 1] * SS), color)
                else:
                    self.span_alpha(y, int(nodes[i] * SS),
                                    int(nodes[i + 1] * SS), color, alpha)

    def line(self, p1, p2, width, color):
        dx = p2[0] - p1[0]
        dy = p2[1] - p1[1]
        length = math.hypot(dx, dy) or 1.0
        nx = -dy / length * width / 2.0
        ny = dx / length * width / 2.0
        self.polygon([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
                      (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)],
                     color)
        self.circle(p1[0], p1[1], width / 2.0, color)
        self.circle(p2[0], p2[1], width / 2.0, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], width, color)

    def arc(self, cx, cy, r, a0, a1, width, color, ry=None):
        steps = max(8, int(abs(a1 - a0) * r / 6))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + r * math.cos(a),
                        cy + (ry if ry else r) * math.sin(a)))
        self.polyline(pts, width, color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)

    def ellipse_pts(self, cx, cy, rx, ry, rot=0.0, steps=56):
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(steps):
            a = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        return pts

    def rot_ellipse(self, cx, cy, rx, ry, rot, color,
                    outline=None, outline_w=5):
        if outline is not None:
            self.polygon(self.ellipse_pts(cx, cy, rx + outline_w,
                                          ry + outline_w, rot), outline)
        self.polygon(self.ellipse_pts(cx, cy, rx, ry, rot), color)

    def outlined_ellipse(self, cx, cy, rx, ry, color, outline, w=5):
        self.ellipse(cx, cy, rx + w, ry + w, outline)
        self.ellipse(cx, cy, rx, ry, color)

    def outlined_polygon(self, pts, color, outline, w=6):
        self.polygon(pts, color)
        closed = list(pts) + [pts[0]]
        self.polyline(closed, w, outline)


# ------------------------------------------------------------ fluff puffs
class Rng:
    """Tiny deterministic LCG so the picture is identical every run."""

    def __init__(self, seed):
        self.state = seed

    def next(self):
        self.state = (self.state * 1103515245 + 12345) % (1 << 31)
        return self.state / (1 << 31)

    def between(self, lo, hi):
        return lo + (hi - lo) * self.next()


def puff(cv, cx, cy, r, shade=FLUFF_SHADE, body=FLUFF):
    """One soft stuffing puff: shaded base, bright top, small highlight."""
    cv.circle(cx, cy + r * 0.16, r, shade)
    cv.circle(cx - r * 0.10, cy - r * 0.10, r * 0.88, body)
    cv.circle(cx - r * 0.30, cy - r * 0.36, r * 0.27, mix(body, WHITE, 0.55))


def cloud(cv, cx, cy, scale, rng, puffs=9):
    for _ in range(puffs):
        ang = rng.between(0, 2 * math.pi)
        dist = rng.between(0, 0.62) * scale
        puff(cv, cx + dist * math.cos(ang) * 1.5,
             cy + dist * math.sin(ang) * 0.62,
             rng.between(0.30, 0.52) * scale)
    puff(cv, cx, cy - scale * 0.10, scale * 0.55)


def drift(cv, cx, cy, rx, ry, count, r_lo, r_hi, rng):
    """A heaped drift of fluff inside an ellipse region, back row first."""
    spots = []
    for _ in range(count):
        ang = rng.between(0, 2 * math.pi)
        dist = math.sqrt(rng.next())
        spots.append((cx + dist * rx * math.cos(ang),
                      cy + dist * ry * math.sin(ang),
                      rng.between(r_lo, r_hi)))
    spots.sort(key=lambda s: s[1])
    for x, y, r in spots:
        puff(cv, x, y, r)


# ------------------------------------------------------------- lettering
# Hand-drawn stroke letters on a 4 x 6 grid (y grows downward).
LETTERS = {
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": None,  # drawn as an ellipse stroke
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "M": [[(0, 6), (0, 0), (2, 3.2), (4, 0), (4, 6)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3.2, 3)]],
    " ": [],
    ".": "dot",
}


def draw_text(cv, text, cx, cy, height, color, weight=11):
    unit = height / 6.0
    widths = []
    for ch in text:
        widths.append(1.6 * unit if ch == "." else 5.0 * unit)
    total = sum(widths) - 1.0 * unit
    x = cx - total / 2.0
    top = cy - height / 2.0
    for ch, w in zip(text, widths):
        glyph = LETTERS[ch]
        if glyph == "dot":
            cv.circle(x + 0.6 * unit, top + 5.5 * unit, weight * 0.62, color)
        elif glyph is None:  # O
            cv.arc(x + 2.0 * unit, top + 3.0 * unit, 1.95 * unit,
                   0, 2 * math.pi, weight, color, ry=2.95 * unit)
        else:
            for stroke in glyph:
                pts = [(x + px * unit, top + py * unit) for px, py in stroke]
                cv.polyline(pts, weight, color)
        x += w


def sparkle(cv, cx, cy, r, color):
    cv.polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], color)


# ------------------------------------------------------------------ scene
def draw(cv):
    rng = Rng(48346)

    # ---- room: teal wall, warm floor ----------------------------------
    for y in range(0, 706, 4):
        cv.rect(0, y, SIZE, y + 4, mix(WALL_TOP, WALL_BOT, y / 706))
    for y in range(706, SIZE, 4):
        cv.rect(0, y, SIZE, y + 4,
                mix(FLOOR_TOP, FLOOR_BOT, (y - 706) / (SIZE - 706)))
    cv.rect(0, 688, SIZE, 708, (240, 228, 204))          # baseboard
    cv.rect(0, 688, SIZE, 694, (206, 190, 160))
    for i, y in enumerate((770, 845, 930)):              # floor boards
        cv.rect(0, y, SIZE, y + 4, (92, 56, 34))
    for x in (140, 380, 640, 880):
        cv.line((x, 712), (x - 60, SIZE), 4, (100, 62, 38))
    # pool of light behind the star of the show
    cv.ellipse(512, 430, 430, 380, (255, 240, 200), alpha=0.16)
    cv.ellipse(512, 430, 300, 270, (255, 244, 210), alpha=0.14)

    # rug
    cv.ellipse(512, 938, 445, 92, RUG)
    cv.ellipse(512, 938, 445, 92, RUG_RING, alpha=0.0)
    cv.arc(512, 938, 420, 0.08 * math.pi, 0.92 * math.pi, 7, RUG_RING,
           ry=80)

    # ---- crooked picture frame, knocked askew by the blast ------------
    fcx, fcy, rot = 198, 196, math.radians(-9)
    frame = []
    for px, py in ((-118, -88), (118, -88), (118, 88), (-118, 88)):
        frame.append((fcx + px * math.cos(rot) - py * math.sin(rot),
                      fcy + px * math.sin(rot) + py * math.cos(rot)))
    cv.polygon([(x + 8, y + 12) for x, y in frame], (16, 66, 68))
    cv.outlined_polygon(frame, (122, 78, 44), (80, 48, 26), 5)
    inner = []
    for px, py in ((-96, -66), (96, -66), (96, 66), (-96, 66)):
        inner.append((fcx + px * math.cos(rot) - py * math.sin(rot),
                      fcy + px * math.sin(rot) + py * math.cos(rot)))
    cv.polygon(inner, (250, 238, 210))
    # tiny landscape inside: sun + hills, all tilted with the frame
    def in_frame(px, py):
        return (fcx + px * math.cos(rot) - py * math.sin(rot),
                fcy + px * math.sin(rot) + py * math.cos(rot))
    sx, sy = in_frame(52, -34)
    cv.circle(sx, sy, 20, (246, 184, 70))
    hill = [in_frame(-96, 66), in_frame(-96, 18), in_frame(-30, -8),
            in_frame(28, 26), in_frame(70, 2), in_frame(96, 30),
            in_frame(96, 66)]
    cv.polygon(hill, (96, 160, 110))
    cv.line(in_frame(-96, -66), (fcx - 4, fcy - 128), 4, (60, 44, 30))
    cv.line(in_frame(96, -66), (fcx - 4, fcy - 128), 4, (60, 44, 30))
    cv.circle(fcx - 4, fcy - 128, 6, (60, 44, 30))

    # ---- sofa ----------------------------------------------------------
    cv.ellipse(512, 902, 470, 52, (60, 36, 22), alpha=0.35)   # shadow
    # backrest
    cv.rounded_rect(104, 392, 920, 678, 64, SOFA_DARK)
    cv.rounded_rect(122, 406, 902, 664, 54, SOFA)
    # back cushions (left one still respectable, right one slumped)
    cv.rounded_rect(150, 428, 452, 640, 42, SOFA_LIGHT)
    cv.rounded_rect(572, 442, 878, 648, 42, mix(SOFA, SOFA_LIGHT, 0.45))
    for bx in (226, 376):
        cv.circle(bx, 534, 10, SOFA_LINE)
    cv.circle(725, 545, 10, SOFA_LINE)
    # seat base + front panel
    cv.rounded_rect(140, 688, 884, 852, 34, SOFA)
    cv.rect(140, 688, 884, 716, SOFA_DARK)
    cv.line((168, 806), (856, 806), 5, SOFA_LINE)
    # legs
    cv.rect(178, 846, 214, 898, (74, 46, 28))
    cv.rect(810, 846, 846, 898, (74, 46, 28))
    # arms
    cv.rounded_rect(62, 496, 222, 838, 58, SOFA_DARK)
    cv.rounded_rect(802, 496, 962, 838, 58, SOFA_DARK)
    cv.ellipse(142, 512, 76, 34, SOFA_LIGHT)
    cv.ellipse(882, 512, 76, 34, SOFA_LIGHT)
    cv.line((104, 560), (104, 790), 5, SOFA_LINE)
    cv.line((920, 560), (920, 790), 5, SOFA_LINE)

    # ---- the one innocent, untouched cushion (left) -------------------
    def rot_rect(cx, cy, hw, hh, r, rot):
        pts = []
        for ccx, ccy, a0 in ((hw - r, hh - r, 0), (-(hw - r), hh - r, 90),
                             (-(hw - r), -(hh - r), 180),
                             (hw - r, -(hh - r), 270)):
            for i in range(7):
                a = math.radians(a0 + i * 15)
                px, py = ccx + r * math.cos(a), ccy + r * math.sin(a)
                pts.append((cx + px * math.cos(rot) - py * math.sin(rot),
                            cy + px * math.sin(rot) + py * math.cos(rot)))
        return pts
    prot = math.radians(-7)
    cv.polygon(rot_rect(300, 560, 104, 92, 30, prot), (18, 74, 80))
    cv.polygon(rot_rect(300, 560, 97, 85, 26, prot), (42, 148, 146))
    cv.polygon(rot_rect(300, 560, 78, 66, 20, prot), (58, 168, 162))
    cv.polyline(rot_rect(300, 560, 78, 66, 20, prot)
                + [rot_rect(300, 560, 78, 66, 20, prot)[0]], 6,
                (214, 164, 92))
    cv.circle(300, 560, 10, (18, 74, 80))
    sparkle(cv, 222, 448, 21, (255, 240, 180))
    sparkle(cv, 392, 470, 15, (255, 240, 180))

    # ---- the destroyed cushion: two torn halves flanking the dog ------
    left_half = [(410, 566), (496, 552), (468, 594), (502, 618),
                 (462, 648), (498, 676), (446, 700), (410, 690)]
    right_half = [(818, 560), (718, 550), (752, 592), (714, 618),
                  (756, 646), (720, 678), (774, 702), (818, 688)]
    cv.outlined_polygon(left_half, SOFA_LIGHT, SOFA_LINE, 6)
    cv.outlined_polygon(right_half, SOFA_LIGHT, SOFA_LINE, 6)
    # cream lining showing along the rips
    cv.polyline([(496, 552), (468, 594), (502, 618), (462, 648),
                 (498, 676)], 10, LINING)
    cv.polyline([(718, 550), (752, 592), (714, 618), (756, 646),
                 (720, 678)], 10, LINING)
    # a torn strip of cover dangling off the seat front, zipper showing
    flap = [(688, 742), (770, 730), (782, 812), (736, 852), (700, 806)]
    cv.outlined_polygon(flap, (190, 88, 110), SOFA_LINE, 6)
    cv.polyline([(700, 806), (736, 852), (782, 812)], 6, (240, 230, 210))

    cloud(cv, 738, 626, 58, rng, puffs=8)
    cloud(cv, 452, 632, 54, rng, puffs=8)
    # stuffing bursting up behind / around where he sits
    cloud(cv, 512, 612, 120, rng, puffs=12)
    cloud(cv, 408, 648, 78, rng, puffs=9)
    cloud(cv, 622, 640, 84, rng, puffs=9)
    drift(cv, 512, 690, 300, 46, 46, 20, 44, rng)

    # ---- tail, thumping happily (he cannot help himself) --------------
    pass  # tail drawn later, sweeping over the foreground fluff

    # ---- the dog: sitting like a statue of innocence ------------------
    # haunches spread wide, planted in the wreckage
    cv.rot_ellipse(398, 764, 104, 92, math.radians(24), GOLD,
                   outline=INK, outline_w=5)
    cv.rot_ellipse(626, 764, 104, 92, math.radians(-24), GOLD,
                   outline=INK, outline_w=5)
    # hind paws peeking out sideways
    cv.outlined_ellipse(322, 838, 52, 27, GOLD, INK, 5)
    cv.outlined_ellipse(702, 838, 52, 27, GOLD, INK, 5)
    for tx in (300, 326):
        cv.line((tx, 822), (tx, 846), 5, GOLD_DEEP)
    for tx in (682, 708):
        cv.line((tx, 822), (tx, 846), 5, GOLD_DEEP)
    # torso, chest puffed out with pride
    torso = [(388, 792), (398, 606), (444, 498), (512, 468),
             (580, 498), (626, 606), (636, 792)]
    cv.outlined_polygon(torso, GOLD, INK, 6)
    # cream chest bib with scalloped feathering
    cv.ellipse(512, 636, 60, 152, CREAM)
    for i, ang in enumerate(range(-70, 71, 20)):
        a = math.radians(ang + 90)
        cv.circle(512 + 54 * math.cos(a), 636 + 144 * math.sin(a), 19,
                  CREAM)
    cv.ellipse(512, 600, 42, 118, mix(CREAM, WHITE, 0.35))

    # ---- head: chin high, gaze sliding away from the evidence ---------
    # floppy ears first
    cv.rot_ellipse(378, 392, 58, 132, math.radians(14), GOLD_DARK,
                   outline=INK, outline_w=5)
    cv.rot_ellipse(646, 392, 58, 132, math.radians(-14), GOLD_DARK,
                   outline=INK, outline_w=5)
    cv.rot_ellipse(386, 400, 34, 100, math.radians(14), GOLD_DEEP)
    cv.rot_ellipse(638, 400, 34, 100, math.radians(-14), GOLD_DEEP)
    # skull
    cv.outlined_ellipse(512, 348, 152, 140, GOLD, INK, 6)
    cv.ellipse(512, 300, 118, 86, mix(GOLD, CREAM, 0.30))
    # cheek feathering
    for cx, cy in ((386, 452), (418, 488), (606, 488), (638, 452)):
        cv.circle(cx, cy, 34, GOLD)
    cv.ellipse(512, 478, 92, 44, CREAM)          # throat ruff
    # muzzle
    cv.outlined_ellipse(512, 424, 86, 62, CREAM, INK, 5)
    cv.ellipse(512, 406, 58, 36, mix(CREAM, WHITE, 0.4))
    # nose, with one tell-tale speck of fluff stuck to it
    cv.outlined_ellipse(512, 392, 36, 26, NOSE, INK, 4)
    cv.ellipse(500, 383, 13, 8, (140, 118, 108))
    puff(cv, 540, 378, 13)
    # smug, flat, butter-wouldn't-melt mouth with a tiny smirk
    cv.line((512, 416), (512, 440), 6, INK)
    cv.polyline([(462, 446), (512, 440), (556, 434)], 7, INK)
    cv.arc(556, 430, 12, -0.4, 1.5, 6, INK)
    # a strand of stuffing dangling from his mouth corner.
    # He has decided it is not there.
    strand = [(464, 448), (454, 468), (452, 490), (458, 512),
              (448, 534), (440, 548)]
    cv.polyline(strand, 19, FLUFF_SHADE)
    cv.polyline(strand, 13, FLUFF)
    puff(cv, 438, 558, 19)
    # eyes: wide, innocent, and looking pointedly elsewhere
    for ex in (452, 572):
        cv.outlined_ellipse(ex, 336, 29, 34, WHITE, INK, 5)
        cv.circle(ex - 13, 326, 13, NOSE)        # pupils slid far left
        cv.circle(ex - 17, 321, 4.5, WHITE)
    # raised brows of pure innocence
    cv.arc(452, 292, 34, math.pi * 1.12, math.pi * 1.88, 9, GOLD_DEEP,
           ry=22)
    cv.arc(572, 292, 34, math.pi * 1.12, math.pi * 1.88, 9, GOLD_DEEP,
           ry=22)
    # blush
    cv.ellipse(402, 416, 30, 17, BLUSH, alpha=0.55)
    cv.ellipse(622, 416, 30, 17, BLUSH, alpha=0.55)
    # forehead wrinkles of a dog concentrating on looking normal
    cv.arc(512, 272, 52, math.pi * 1.18, math.pi * 1.82, 6, GOLD_DARK,
           ry=26)
    # the fluff toupee: a whole cloud landed on his head. He wears it
    # like a crown, because of course he does.
    cloud(cv, 512, 216, 74, rng, puffs=10)
    puff(cv, 448, 238, 26)
    puff(cv, 578, 234, 24)

    # ---- foreground fluff: drifts burying seat, paws and floor --------
    drift(cv, 512, 742, 360, 40, 40, 18, 40, rng)     # over seat front
    drift(cv, 330, 806, 190, 52, 34, 18, 42, rng)     # spilling left
    drift(cv, 700, 812, 200, 54, 34, 18, 42, rng)     # spilling right
    drift(cv, 512, 896, 380, 66, 52, 20, 48, rng)     # floor drift
    drift(cv, 180, 924, 150, 44, 26, 16, 40, rng)
    drift(cv, 856, 928, 150, 44, 26, 16, 40, rng)
    # tail sweeping happily over the fluff: a smooth tapering plume
    def bezier(p0, p1, p2, steps=26):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0]
                        + t * t * p2[0],
                        (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1]
                        + t * t * p2[1]))
        return pts
    tail = bezier((622, 806), (790, 896), (898, 776))
    for i in range(len(tail) - 1):
        wdt = 60 - 26 * i / (len(tail) - 1)
        cv.line(tail[i], tail[i + 1], wdt + 11, INK)
    for i in range(len(tail) - 1):
        wdt = 60 - 26 * i / (len(tail) - 1)
        col = CREAM if i > len(tail) * 0.78 else GOLD
        cv.line(tail[i], tail[i + 1], wdt, col)
    for r in (52, 80, 108):
        cv.arc(898, 776, r, -1.95, -1.05, 8, (255, 240, 200))
    # front legs: capsule columns from the shoulders, paws together
    for lx in (444, 580):
        cv.line((lx, 644), (lx, 818), 66, INK)
        cv.line((lx, 644), (lx, 818), 55, GOLD)
        cv.circle(lx, 640, 30, GOLD)   # shoulder blends into the torso
        shade_x = lx + 18 if lx < 512 else lx - 18
        cv.line((shade_x, 690), (shade_x, 792), 13, GOLD_DARK)
    cv.outlined_ellipse(444, 842, 52, 30, GOLD, INK, 5)
    cv.outlined_ellipse(580, 842, 52, 30, GOLD, INK, 5)
    for tx in (424, 444, 464, 560, 580, 600):
        cv.line((tx, 824), (tx, 850), 5, GOLD_DEEP)
    # a cushion spring that popped clean out, resting in the drift
    spring = [(196, 884), (232, 862), (200, 842), (238, 820),
              (208, 800)]
    cv.polyline(spring, 9, (120, 134, 148))
    cv.ellipse(214, 892, 34, 10, (96, 110, 126))
    puff(cv, 206, 792, 17)
    # his prim paws, half-buried but still perfectly together
    puff(cv, 440, 862, 26)
    puff(cv, 512, 872, 30)
    puff(cv, 588, 862, 26)
    # paw prints pressed into the floor drift, leading straight to him
    for px, py, s in ((268, 946, 1.0), (338, 918, 0.92), (404, 944, 0.85),
                      (462, 912, 0.78)):
        cv.ellipse(px, py, 17 * s, 13 * s, FLUFF_SHADOW)
        for dx, dy in ((-16, -14), (0, -19), (16, -14)):
            cv.circle(px + dx * s, py + dy * s, 6.5 * s, FLUFF_SHADOW)
    # fluff still floating in the air from the explosion
    for fx, fy, fr in ((150, 420, 24), (238, 330, 17), (330, 250, 21),
                       (700, 262, 18), (792, 356, 26), (886, 452, 20),
                       (120, 560, 18), (910, 600, 22), (640, 168, 15),
                       (392, 150, 16)):
        puff(cv, fx, fy, fr)
    # stray bits stuck to the sofa arms and his shoulder
    puff(cv, 142, 500, 22)
    puff(cv, 884, 496, 20)
    puff(cv, 606, 548, 19)
    puff(cv, 420, 566, 17)

    # ---- speech bubble: the official statement ------------------------
    cv.polygon([(668, 196), (614, 300), (724, 214)], WHITE)
    cv.polyline([(668, 196), (614, 300)], 7, BUBBLE_INK)
    cv.polyline([(614, 300), (724, 214)], 7, BUBBLE_INK)
    cv.outlined_ellipse(796, 126, 178, 86, WHITE, BUBBLE_INK, 7)
    draw_text(cv, "NOT ME.", 796, 126, 54, BUBBLE_INK, weight=11)


# ------------------------------------------------------------ png output
def downsample(cv):
    """Box-downsample 2x to SIZE x SIZE, with a gentle vignette."""
    out = []
    half = SIZE / 2.0
    for y in range(SIZE):
        r0 = cv.rows[y * SS]
        r1 = cv.rows[y * SS + 1]
        row = bytearray(SIZE * 3)
        dy = (y - half) / half
        for x in range(SIZE):
            dx = (x - half) / half
            vig = 1.0 - 0.16 * max(0.0, dx * dx + dy * dy - 0.55)
            i = x * 6
            o = x * 3
            row[o] = int((r0[i] + r0[i + 3] + r1[i] + r1[i + 3]) * 0.25
                         * vig)
            row[o + 1] = int((r0[i + 1] + r0[i + 4] + r1[i + 1]
                              + r1[i + 4]) * 0.25 * vig)
            row[o + 2] = int((r0[i + 2] + r0[i + 5] + r1[i + 2]
                              + r1[i + 5]) * 0.25 * vig)
        out.append(bytes(row))
    return out


def write_png(path, rows):
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2,
                                         0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas()
    draw(cv)
    rows = downsample(cv)
    if len(sys.argv) > 1:
        target = sys.argv[1]
    elif os.environ.get("ENTRY_OUT"):
        target = os.environ["ENTRY_OUT"]
    else:
        target = "/output/entry.png"
    try:
        parent = os.path.dirname(os.path.abspath(target))
        os.makedirs(parent, exist_ok=True)
        size = write_png(target, rows)
    except OSError:
        target = os.path.join(os.getcwd(), "entry.png")
        size = write_png(target, rows)
    print("wrote %s (%dx%d, %d bytes)" % (target, SIZE, SIZE, size))


if __name__ == "__main__":
    main()
