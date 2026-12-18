#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

Draws one caption-free 1024x1024 PNG: a frantic twin-bell alarm clock
screaming through a megaphone at an impossibly sleepy orange cat who
sleeps through everything in fluffy earmuffs.

Pure standard library only. Shapes are rasterised into an RGB buffer at
2x supersampling, box-downscaled, and encoded as PNG with zlib+struct.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
SIZE = 1024                 # final image is SIZE x SIZE
W = SIZE * SS
H = SIZE * SS

# Palette -----------------------------------------------------------------
INK = (43, 32, 48)          # warm near-black for outlines
WALL_TOP = (38, 48, 92)     # deep night blue
WALL_BOT = (74, 96, 150)
FLOOR = (122, 78, 48)
FLOOR_LINE = (96, 58, 34)
RUG = (150, 70, 92)
RUG_RING = (196, 116, 130)
MOON = (250, 222, 130)
STAR = (240, 238, 200)

CAT = (244, 140, 52)        # unmistakable orange
CAT_DARK = (205, 102, 30)   # stripes
CAT_CREAM = (255, 226, 182) # muzzle / belly / paw pads
PINK = (246, 150, 160)
BLUSH = (248, 160, 140)
MUFF = (178, 140, 220)      # lavender earmuffs
MUFF_DARK = (140, 102, 186)
PILLOW = (250, 240, 220)
PILLOW_SHADE = (232, 214, 182)
BLANKET = (46, 150, 150)    # teal blanket
BLANKET_DARK = (32, 118, 122)
BUBBLE = (196, 224, 248)

CLOCK_RED = (214, 58, 58)
CLOCK_RED_DARK = (168, 38, 44)
FACE = (255, 246, 226)
BELL = (246, 190, 70)
BELL_DARK = (214, 152, 40)
MEGA = (240, 240, 244)
MOUTH = (120, 40, 48)
TONGUE = (238, 120, 130)
SWEAT = (120, 200, 246)
SOUND = (250, 214, 90)

buf = bytearray(W * H * 3)


def _span(x0, x1, y, color):
    """Fill one horizontal run of pixels (device coords)."""
    if y < 0 or y >= H:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= W:
        x1 = W - 1
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    buf[i:i + n * 3] = bytes(color) * n


def rect(x, y, w, h, color):
    x0, y0 = int(x * SS), int(y * SS)
    x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
    for yy in range(y0, y1 + 1):
        _span(x0, x1, yy, color)


def ellipse(cx, cy, rx, ry, color):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry
        if -1.0 <= t <= 1.0:
            dx = rx * math.sqrt(1.0 - t * t)
            _span(int(cx - dx), int(cx + dx), yy, color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def outlined_ellipse(cx, cy, rx, ry, color, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, color)


def outlined_circle(cx, cy, r, color, ow=5):
    outlined_ellipse(cx, cy, r, r, color, ow)


def polygon(points, color):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yy < y2p) or (y2p <= yy < y1p):
                xs.append(x1 + (yy - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(int(xs[i]), int(xs[i + 1]), yy, color)


def thick_line(x1, y1, x2, y2, width, color):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist * SS / 2))
    r = width / 2.0
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)


def polyline(points, width, color):
    for i in range(len(points) - 1):
        thick_line(points[i][0], points[i][1],
                   points[i + 1][0], points[i + 1][1], width, color)


def arc(cx, cy, r, a0, a1, width, color, ry=None):
    """Arc from angle a0 to a1 degrees (0 = +x, positive = clockwise/down)."""
    if ry is None:
        ry = r
    sweep = abs(a1 - a0)
    steps = max(2, int(sweep * max(r, ry) * SS / 60))
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + r * math.cos(a), cy + ry * math.sin(a))
        if prev is not None:
            thick_line(prev[0], prev[1], p[0], p[1], width, color)
        prev = p


def rounded_rect(x, y, w, h, r, color):
    rect(x + r, y, w - 2 * r, h, color)
    rect(x, y + r, w, h - 2 * r, color)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, color)


def outlined_rounded_rect(x, y, w, h, r, color, ow=5):
    rounded_rect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, INK)
    rounded_rect(x, y, w, h, r, color)


def sparkle(cx, cy, r, color):
    """Four-point star."""
    wdt = r * 0.22
    polygon([(cx, cy - r), (cx + wdt, cy - wdt), (cx + r, cy),
             (cx + wdt, cy + wdt), (cx, cy + r), (cx - wdt, cy + wdt),
             (cx - r, cy), (cx - wdt, cy - wdt)], color)


def teardrop(cx, cy, r, angle_deg, color):
    """Sweat drop: round base with a point trailing at angle_deg."""
    a = math.radians(angle_deg)
    tip = (cx + r * 2.1 * math.cos(a), cy + r * 2.1 * math.sin(a))
    px, py = -math.sin(a), math.cos(a)
    polygon([tip, (cx + px * r * 0.85, cy + py * r * 0.85),
             (cx - px * r * 0.85, cy - py * r * 0.85)], color)
    circle(cx, cy, r, color)
    circle(cx - r * 0.3, cy - r * 0.3, r * 0.32, (235, 250, 255))


def crescent(cx, cy, r, color):
    pts = []
    for i in range(41):                     # outer edge
        a = math.radians(-115 + 230 * i / 40)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    for i in range(41):                     # inner bite, back up
        a = math.radians(115 - 230 * i / 40)
        pts.append((cx + r * 0.42 + r * 0.82 * math.cos(a),
                    cy + r * 0.94 * math.sin(a)))
    polygon(pts, color)


# Scene -------------------------------------------------------------------

def draw_room():
    for y in range(0, 832):                     # night-wall gradient
        t = y / 832.0
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        rect(0, y, SIZE, 1, col)
    rect(0, 832, SIZE, SIZE - 832, FLOOR)
    for x in range(40, SIZE, 170):              # floor plank seams
        thick_line(x, 840, x - 46, SIZE, 5, FLOOR_LINE)
    thick_line(0, 832, SIZE, 832, 7, INK)
    ellipse(520, 912, 478, 80, RUG)            # rug
    arc(520, 912, 438, 8, 172, 9, RUG_RING, ry=62)
    arc(520, 912, 478, 4, 176, 6, INK, ry=80)
    crescent(912, 112, 54, MOON)                # crescent moon, top right
    for sx, sy, sr in ((70, 80, 13), (185, 140, 10), (330, 70, 12),
                       (470, 120, 9), (585, 66, 11), (700, 150, 8),
                       (120, 235, 8), (430, 215, 8), (800, 60, 9)):
        sparkle(sx, sy, sr, STAR)


def draw_cat():
    # Pillow the cat is sunk into.
    outlined_rounded_rect(548, 282, 424, 372, 78, PILLOW, 6)
    rounded_rect(548, 560, 424, 94, 44, PILLOW_SHADE)
    # Ears (poke up above the earmuff band).
    for pts, inner in (
            ([(618, 348), (652, 214), (730, 302)],
             [(648, 322), (666, 252), (706, 302)]),
            ([(762, 302), (842, 214), (874, 348)],
             [(788, 302), (828, 252), (846, 322)])):
        polygon([(x, y) for x, y in pts], INK)
        polygon([(x + (746 - x) * 0.045, y + (455 - y) * 0.045)
                 for x, y in pts], CAT)
        polygon(inner, PINK)
    # Head.
    outlined_circle(746, 458, 168, CAT, 6)
    # Forehead stripes.
    for sx in (706, 746, 786):
        thick_line(sx, 302, sx, 344, 15, CAT_DARK)
    for sx, sy, ex, ey in ((596, 420, 634, 432), (596, 478, 634, 472),
                           (896, 420, 858, 432), (896, 478, 858, 472)):
        thick_line(sx, sy, ex, ey, 12, CAT_DARK)
    # Muzzle, nose, contented mouth.
    ellipse(746, 548, 84, 52, CAT_CREAM)
    polygon([(726, 516), (766, 516), (746, 540)], PINK)
    arc(724, 538, 23, 12, 158, 8, INK, ry=19)
    arc(768, 538, 23, 22, 168, 8, INK, ry=19)
    # Blissfully closed eyes: happy downward curves.
    arc(672, 452, 37, 14, 166, 11, INK, ry=31)
    arc(820, 452, 37, 14, 166, 11, INK, ry=31)
    ellipse(636, 540, 31, 17, BLUSH)
    ellipse(856, 540, 31, 17, BLUSH)
    # Whiskers.
    for x1, y1, x2, y2 in ((668, 528, 592, 512), (668, 548, 596, 552),
                           (824, 528, 900, 512), (824, 548, 896, 552)):
        thick_line(x1, y1, x2, y2, 6, (255, 244, 224))
    # Earmuff band over the head, then the fluffy muffs themselves.
    arc(746, 458, 164, 178, 362, 20, MUFF_DARK)
    arc(746, 458, 164, 178, 362, 11, MUFF)
    for mx in (584, 908):
        for k in range(10):                     # fluff bumps
            a = math.radians(k * 36)
            circle(mx + 50 * math.cos(a), 458 + 50 * math.sin(a), 24, MUFF)
        outlined_circle(mx, 458, 56, MUFF, 5)
        circle(mx, 458, 34, MUFF_DARK)
        circle(mx, 458, 20, MUFF)
    # Blanket pulled right up to the chin, scalloped top edge.
    outlined_rounded_rect(498, 602, 490, 262, 58, BLANKET, 6)
    for bx in range(540, 960, 60):
        circle(bx, 606, 30, BLANKET)
        arc(bx, 606, 30, 180, 360, 6, INK)
    rounded_rect(498, 624, 490, 34, 17, BLANKET_DARK)
    arc(640, 760, 90, 24, 130, 7, BLANKET_DARK, ry=64)
    arc(880, 730, 70, 30, 140, 7, BLANKET_DARK, ry=52)
    for sx, sy in ((580, 730), (690, 790), (800, 720), (905, 795),
                   (640, 700), (855, 685), (745, 825)):
        sparkle(sx, sy, 15, (120, 205, 200))
    # One paw draped limply over the blanket, pad showing.
    thick_line(884, 656, 806, 712, 80, INK)
    thick_line(884, 656, 806, 712, 66, CAT)
    circle(800, 716, 38, INK)
    circle(800, 716, 32, CAT)
    ellipse(796, 726, 17, 13, PINK)
    for tx, ty in ((772, 700), (794, 694), (818, 700)):
        circle(tx, ty, 8, PINK)
    # Striped tail wrapped along the front of the bed.
    tail = [(548 + 36 * i, 838 - 26 * math.sin(i * 0.62))
            for i in range(11)]
    polyline(tail, 58, INK)
    polyline(tail, 46, CAT)
    for i in (2, 4, 6, 8):
        x, y = tail[i]
        thick_line(x, y - 21, x + 6, y + 21, 13, CAT_DARK)
    circle(tail[-1][0], tail[-1][1], 23, CAT_CREAM)
    # Sleep bubbles drifting up, plus a tiny dream moon.
    for bx, by, br in ((648, 356, 15), (612, 302, 21), (568, 238, 29)):
        outlined_circle(bx, by, br, BUBBLE, 4)
        circle(bx - br * 0.35, by - br * 0.35, br * 0.3, (245, 252, 255))
    crescent(568, 238, 15, MOON)


def draw_clock():
    cx, cy = 238, 556
    ellipse(238, 878, 168, 22, (128, 60, 78))   # ground shadow on rug
    # Legs: one planted, one kicked up mid-jump.
    thick_line(182, 692, 158, 806, 30, INK)
    thick_line(182, 692, 158, 806, 19, CLOCK_RED_DARK)
    outlined_ellipse(146, 820, 46, 19, CLOCK_RED, 5)
    thick_line(306, 688, 372, 758, 30, INK)
    thick_line(306, 688, 372, 758, 19, CLOCK_RED_DARK)
    outlined_ellipse(398, 766, 46, 19, CLOCK_RED, 5)
    # Left arm flailing in the air, white glove clear of the bell.
    thick_line(112, 512, 44, 428, 34, INK)
    thick_line(112, 512, 44, 428, 22, CLOCK_RED_DARK)
    for fx, fy in ((14, 382), (38, 372), (62, 384)):
        thick_line(40, 420, fx, fy, 14, INK)
        thick_line(40, 420, fx, fy, 9, MEGA)
    outlined_circle(40, 424, 27, MEGA, 5)
    # Bell stems and the hammer between them.
    thick_line(150, 438, 128, 392, 16, INK)
    thick_line(330, 432, 356, 384, 16, INK)
    thick_line(238, 410, 238, 368, 13, INK)
    outlined_circle(238, 356, 19, CLOCK_RED, 5)
    # Twin bells, ringing hard.
    for bx, by in ((122, 372), (362, 358)):
        outlined_ellipse(bx, by, 70, 54, BELL, 6)
        arc(bx, by + 6, 70, 18, 162, 10, BELL_DARK, ry=54)
        circle(bx - 24, by - 22, 13, (255, 232, 160))
        arc(bx, by, 92, 196, 316, 9, SOUND, ry=76)
        arc(bx, by, 112, 208, 304, 8, SOUND, ry=94)
    # Body: red rim, cream dial, tick dots (no numerals).
    outlined_circle(cx, cy, 160, CLOCK_RED, 6)
    circle(cx, cy, 132, FACE)
    arc(cx, cy, 132, 0, 360, 5, CLOCK_RED_DARK)
    for k in range(12):
        a = math.radians(k * 30)
        circle(cx + 112 * math.cos(a), cy + 112 * math.sin(a), 7, INK)
    # Squeezed-shut straining eyes and angled brows.
    polyline([(158, 506), (196, 528), (158, 550)], 12, INK)
    polyline([(318, 506), (280, 528), (318, 550)], 12, INK)
    thick_line(150, 482, 204, 500, 11, INK)
    thick_line(326, 482, 272, 500, 11, INK)
    ellipse(146, 592, 26, 15, BLUSH)
    ellipse(330, 592, 26, 15, BLUSH)
    # Wide-open screaming mouth with teeth and tongue.
    outlined_ellipse(cx, 618, 54, 64, MOUTH, 6)
    polygon([(cx - 42, 578), (cx + 42, 578), (cx + 34, 606),
             (cx - 34, 606)], MEGA)
    ellipse(cx, 656, 34, 24, TONGUE)
    # Sweat flying off in every direction.
    teardrop(66, 486, 15, 180, SWEAT)
    teardrop(420, 452, 15, -24, SWEAT)
    teardrop(92, 648, 13, 152, SWEAT)
    teardrop(404, 640, 13, 18, SWEAT)
    teardrop(238, 300, 13, -90, SWEAT)
    # Shake lines around the body.
    for sx, sy, ex, ey in ((52, 560, 30, 596), (66, 640, 42, 668),
                           (428, 560, 450, 596)):
        thick_line(sx, sy, ex, ey, 9, SOUND)
    # Right arm thrusting the megaphone at the cat.
    thick_line(382, 592, 462, 540, 34, INK)
    thick_line(382, 592, 462, 540, 22, CLOCK_RED_DARK)
    outlined_circle(468, 536, 24, MEGA, 5)
    # Megaphone cone aimed straight at the earmuff.
    polygon([(462, 506), (552, 412), (552, 560), (462, 562)], INK)
    polygon([(468, 512), (546, 426), (546, 546), (468, 554)], MEGA)
    polygon([(500, 478), (546, 426), (546, 470), (500, 508)], CLOCK_RED)
    polygon([(500, 530), (546, 502), (546, 546), (500, 548)], CLOCK_RED)
    outlined_ellipse(552, 486, 27, 76, CLOCK_RED, 6)
    ellipse(552, 486, 16, 58, CLOCK_RED_DARK)
    # Sound waves blasting out -- and bouncing off the earmuff.
    for r in (44, 76, 108):
        arc(562, 486, r, -52, 52, 12, SOUND, ry=r * 1.12)
    sparkle(596, 404, 24, SOUND)
    sparkle(606, 562, 19, SOUND)


def render():
    draw_room()
    draw_cat()
    draw_clock()


# Output ------------------------------------------------------------------

def downscale():
    """Box-downscale the supersampled buffer to SIZE x SIZE."""
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        o = y * SIZE * 3
        for x in range(SIZE):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            for c in range(3):
                out[o + 3 * x + c] = (buf[i0 + c] + buf[i0 + 3 + c] +
                                      buf[i1 + c] + buf[i1 + 3 + c]) // 4
    return bytes(out)


def write_png(path, pixels):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)                           # filter: none
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    render()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downscale())
    print("wrote %s (%dx%d, %d bytes)" % (path, SIZE, SIZE, size))


if __name__ == "__main__":
    main()
