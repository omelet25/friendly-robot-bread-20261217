"""A small flour-dusted kitchen robot proudly lifting a lopsided sourdough.

Single-file, standard-library-only program. Draws the scene with flat
vector-style shapes on a 2048x2048 canvas, downscales it to 1024x1024
by 2x2 area averaging for smooth edges, and writes a PNG to
/output/entry.png. Fully deterministic: no clock, environment, network,
or unseeded randomness is used.
"""

import math
import struct
import zlib

SS = 2                 # supersampling factor
SIZE = 1024            # final image size
W = SIZE * SS
H = SIZE * SS

# Palette -----------------------------------------------------------------
INK = (74, 44, 32)          # warm dark brown outlines
WALL_TOP = (252, 234, 194)
WALL_BOT = (246, 210, 160)
ARCH = (255, 243, 208)      # pale oven-glow arch behind the subject
ARCH_EDGE = (238, 196, 138)
COUNTER_TOP = (214, 150, 92)
COUNTER_FRONT = (178, 112, 66)
COUNTER_LINE = (150, 88, 50)
TEAL = (36, 164, 168)       # robot body
TEAL_DARK = (22, 116, 128)
TEAL_LIGHT = (116, 208, 202)
FACE = (255, 247, 222)
CHEEK = (250, 160, 140)
SCARF = (222, 68, 58)
APRON = (255, 242, 206)
APRON_SHADE = (242, 220, 176)
SHOE = (238, 122, 48)
CRUST = (198, 118, 50)      # sourdough
CRUST_DARK = (154, 78, 34)
CRUST_LIGHT = (234, 168, 88)
SCORE = (252, 224, 168)     # pale scored cuts
FLOUR = (255, 253, 246)
FLOUR_SHADE = (233, 222, 200)
EYE = (46, 34, 30)

canvas = bytearray(W * H * 3)


def _span(y, x0, x1, color):
    if y < 0 or y >= H:
        return
    if x0 < 0:
        x0 = 0
    if x1 > W:
        x1 = W
    if x1 <= x0:
        return
    i = (y * W + x0) * 3
    canvas[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)


def rect(x0, y0, x1, y1, color):
    for y in range(int(y0 * SS), int(y1 * SS)):
        _span(y, int(x0 * SS), int(x1 * SS), color)


def ellipse(cx, cy, rx, ry, color):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry) + 1
    for y in range(y0, y1):
        t = (y + 0.5 - cy) / ry
        if -1.0 < t < 1.0:
            dx = rx * math.sqrt(1.0 - t * t)
            _span(y, int(cx - dx), int(cx + dx), color)


def polygon(points, color):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys)) + 1
    n = len(pts)
    for y in range(y0, y1):
        yc = y + 0.5
        nodes = []
        for i in range(n):
            x_a, y_a = pts[i]
            x_b, y_b = pts[(i + 1) % n]
            if (y_a <= yc < y_b) or (y_b <= yc < y_a):
                nodes.append(x_a + (yc - y_a) * (x_b - x_a) / (y_b - y_a))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(y, int(nodes[i]), int(nodes[i + 1]), color)


def chaikin(points, rounds=3):
    """Corner-cut a closed polygon into a smooth blob outline."""
    pts = [(float(x), float(y)) for x, y in points]
    for _ in range(rounds):
        out = []
        for i in range(len(pts)):
            x_a, y_a = pts[i]
            x_b, y_b = pts[(i + 1) % len(pts)]
            out.append((0.75 * x_a + 0.25 * x_b, 0.75 * y_a + 0.25 * y_b))
            out.append((0.25 * x_a + 0.75 * x_b, 0.25 * y_a + 0.75 * y_b))
        pts = out
    return pts


def blob(points, color, rounds=3):
    polygon(chaikin(points, rounds), color)


def rot_ellipse(cx, cy, rx, ry, deg, color):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(48):
        t = 2.0 * math.pi * i / 48
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
    polygon(pts, color)


def rounded_rect(x0, y0, x1, y1, r, color):
    rect(x0 + r, y0, x1 - r, y1, color)
    rect(x0, y0 + r, x1, y1 - r, color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        ellipse(cx, cy, r, r, color)


def stamp_path(points, r, color):
    """Thick smooth stroke: stamp circles along a polyline."""
    for i in range(len(points) - 1):
        x_a, y_a = points[i]
        x_b, y_b = points[i + 1]
        steps = max(2, int(math.hypot(x_b - x_a, y_b - y_a) / 4))
        for s in range(steps + 1):
            t = s / steps
            ellipse(x_a + (x_b - x_a) * t, y_a + (y_b - y_a) * t, r, r, color)


def bezier(p0, p1, p2, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return pts


def outlined_blob(points, fill, grow=7):
    """Blob with a dark outline: draw a grown copy first.

    Growing is approximated by pushing each control point away from the
    centroid, which is plenty for these soft shapes.
    """
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    outer = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        outer.append((x + dx / d * grow, y + dy / d * grow))
    blob(outer, INK)
    blob(points, fill)


def splat(cx, cy, r, color=FLOUR, seed=0):
    """Flat smeared flour patch: wide, thin, irregular edges.

    Kept much wider than tall so it reads as dusted flour smeared on a
    surface, never as a puffy cloud or popcorn.
    """
    ellipse(cx, cy, r, r * 0.52, color)
    for i in range(9):
        a = seed + i * 2.399963  # golden angle, deterministic
        d = r * (0.6 + 0.16 * ((i * 37 + seed * 11) % 4))
        ellipse(cx + d * math.cos(a), cy + d * 0.42 * math.sin(a),
                r * 0.34, r * 0.2, color)
    # A few stray grains trailing off one side.
    for i in range(4):
        ellipse(cx + r * (0.9 + 0.28 * i), cy + r * 0.3 * ((i % 2) * 2 - 1),
                r * 0.13, r * 0.1, color)


# Scene -------------------------------------------------------------------

def draw_background():
    # Warm wall, gentle vertical gradient.
    for y in range(H):
        t = y / H
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        _span(y, 0, W, col)
    # Faint wall tiles, very low contrast.
    for gx in range(128, SIZE, 128):
        rect(gx, 0, gx + 3, 905, (242, 214, 170))
    for gy in range(128, 905, 128):
        rect(0, gy, SIZE, gy + 3, (242, 214, 170))
    # Pale arched oven glow framing the subject.
    rounded_rect(168, 64, 856, 920, 300, ARCH_EDGE)
    rounded_rect(182, 78, 842, 920, 290, ARCH)
    # Counter the robot stands on.
    rect(0, 902, SIZE, 928, COUNTER_TOP)
    rect(0, 928, SIZE, SIZE, COUNTER_FRONT)
    rect(0, 902, SIZE, 908, COUNTER_LINE)
    for gx in (170, 420, 670, 900):
        rect(gx, 940, gx + 5, SIZE, COUNTER_LINE)
    # Soft contact shadow under the robot.
    ellipse(512, 952, 300, 34, (196, 128, 78))


def draw_loaf():
    # Deliberately lopsided: a tall dome on the left slides down to a
    # low, drooping lobe on the right that sags below the base line.
    loaf = [
        (272, 468), (232, 386), (240, 272), (305, 166), (400, 100),
        (480, 160), (574, 226), (684, 262), (778, 332), (800, 436),
        (748, 532), (676, 522), (618, 464), (528, 506), (438, 480),
        (352, 494),
    ]
    outlined_blob(loaf, CRUST, grow=8)
    # Baked shading: darker droop on the right, warm light on the dome.
    blob([(640, 262), (716, 306), (768, 380), (766, 462), (722, 512),
          (676, 486), (646, 420), (630, 330)], CRUST_DARK)
    blob([(288, 318), (322, 202), (396, 134), (462, 176), (416, 252),
          (352, 336), (304, 368)], (222, 150, 74))
    # Thin darker baked line following the underside curve.
    stamp_path(bezier((320, 470), (470, 492), (600, 458)), 6, CRUST_DARK)
    # A crease where the drooping lobe folds over.
    stamp_path(bezier((632, 312), (686, 404), (652, 492)), 7, CRUST_DARK)
    stamp_path(bezier((700, 470), (724, 500), (706, 524)), 6, CRUST_DARK)
    # Pale scored cuts (the sourdough tell) marching down the slope.
    for cx, cy, deg in ((332, 198, -42), (428, 210, -34),
                        (524, 266, -26), (628, 320, -18)):
        rot_ellipse(cx, cy, 58, 15, deg, SCORE)
        rot_ellipse(cx, cy - 5, 50, 8, deg, (255, 240, 200))
    # Flour dusting left on the crust.
    splat(330, 262, 30, FLOUR, seed=3)
    splat(452, 142, 22, FLOUR, seed=5)
    splat(712, 386, 20, FLOUR, seed=8)


def draw_arms():
    # Arms reach up and out, elbows bent, hands under the loaf.
    left = bezier((408, 724), (292, 632), (330, 492))
    right = bezier((616, 724), (742, 636), (698, 518))
    for arm in (left, right):
        stamp_path(arm, 34, INK)
        stamp_path(arm, 26, TEAL)
    # Elbow joints.
    for cx, cy in ((306, 618), (724, 616)):
        ellipse(cx, cy, 30, 30, INK)
        ellipse(cx, cy, 22, 22, TEAL_DARK)
        ellipse(cx, cy, 9, 9, TEAL_LIGHT)
    # Mitten hands gripping the underside, dusted with flour.
    for cx, cy in ((332, 474), (700, 518)):
        ellipse(cx, cy, 44, 34, INK)
        ellipse(cx, cy, 36, 27, TEAL_LIGHT)
        splat(cx - 6, cy - 8, 20, FLOUR, seed=int(cx) % 7)


def draw_robot():
    # Legs braced wide, one foot flat, the other up on tiptoe.
    stamp_path([(452, 856), (404, 912)], 30, INK)
    stamp_path([(452, 856), (404, 912)], 22, TEAL_DARK)
    stamp_path([(576, 856), (632, 900)], 30, INK)
    stamp_path([(576, 856), (632, 900)], 22, TEAL_DARK)
    # Shoes.
    rot_ellipse(388, 938, 62, 26, -4, INK)
    rot_ellipse(388, 934, 56, 21, -4, SHOE)
    rot_ellipse(656, 940, 58, 24, 18, INK)
    rot_ellipse(656, 936, 52, 19, 18, SHOE)
    splat(372, 922, 16, FLOUR, seed=4)

    # Body: small rounded trapezoid, much narrower than the loaf.
    body = [(392, 712), (632, 712), (656, 872), (368, 872)]
    outlined_blob(body, TEAL, grow=7)
    # Apron: a defined trapezoid panel with shoulder straps.
    blob([(424, 736), (600, 736), (624, 866), (400, 866)], INK, rounds=1)
    blob([(432, 742), (592, 742), (614, 860), (410, 860)], APRON, rounds=1)
    blob([(432, 742), (472, 742), (454, 860), (410, 860)], APRON_SHADE,
         rounds=1)
    stamp_path([(452, 742), (446, 716)], 9, APRON)
    stamp_path([(572, 742), (578, 716)], 9, APRON)
    # Apron pocket with a stitched edge.
    rounded_rect(470, 800, 556, 852, 12, APRON_SHADE)
    rounded_rect(478, 808, 548, 844, 9, APRON)
    # Flour handprint on the apron.
    splat(452, 792, 24, FLOUR, seed=6)
    ellipse(452, 792, 13, 15, FLOUR)
    for dx, dy in ((-16, -20), (-6, -26), (5, -26), (15, -19)):
        ellipse(452 + dx, 792 + dy, 6, 10, FLOUR)
    # Red neckerchief, tip hanging over the apron bib.
    polygon([(436, 716), (588, 716), (512, 802)], INK)
    polygon([(446, 718), (578, 718), (512, 788)], SCARF)
    ellipse(512, 740, 18, 16, INK)
    ellipse(512, 738, 13, 11, (240, 96, 80))

    # Ear dials.
    for cx in (352, 672):
        ellipse(cx, 636, 34, 40, INK)
        ellipse(cx, 636, 26, 32, TEAL_DARK)
        ellipse(cx, 636, 12, 14, SHOE)
    # Head.
    rounded_rect(362, 528, 662, 736, 74, INK)
    rounded_rect(372, 538, 652, 726, 66, TEAL)
    # Head seam and bolts: unmistakably a robot.
    stamp_path(bezier((392, 586), (512, 560), (632, 586)), 4, TEAL_DARK)
    for cx, cy in ((402, 700), (622, 700)):
        ellipse(cx, cy, 8, 8, TEAL_DARK)
    # Antenna bent sideways under the loaf, bulb glowing.
    stamp_path([(448, 534), (404, 488)], 9, INK)
    stamp_path([(448, 534), (404, 488)], 5, TEAL_DARK)
    ellipse(398, 480, 19, 19, INK)
    ellipse(398, 480, 13, 13, (255, 196, 64))
    ellipse(393, 474, 5, 5, (255, 236, 170))

    # Face screen.
    rounded_rect(402, 574, 622, 706, 52, INK)
    rounded_rect(410, 582, 614, 698, 46, FACE)
    # Determined, proud eyebrows: inner ends lowered, a shallow V.
    stamp_path([(446, 610), (488, 618)], 8, INK)
    stamp_path([(578, 610), (536, 618)], 8, INK)
    # Big eyes looking up at the loaf.
    for cx in (468, 556):
        ellipse(cx, 640, 27, 31, (255, 255, 255))
        ellipse(cx, 628, 15, 18, EYE)
        ellipse(cx - 5, 620, 6, 7, (255, 255, 255))
    # Small confident grin, chin-up pride.
    stamp_path(bezier((484, 676), (512, 694), (542, 674)), 7, INK)
    # Rosy cheeks.
    ellipse(440, 672, 20, 13, CHEEK)
    ellipse(586, 672, 20, 13, CHEEK)
    # Flour on the robot: cap of flour on the head, smear on one cheek,
    # dusting on the shoulder. Teal body keeps the white readable.
    splat(560, 548, 34, FLOUR, seed=2)
    splat(448, 556, 24, FLOUR, seed=9)
    splat(596, 686, 18, FLOUR, seed=1)
    splat(398, 728, 20, FLOUR, seed=7)


def draw_flour_air():
    # A little flour still drifting around the loaf and hands.
    dots = [
        (206, 330, 9), (252, 196, 7), (848, 300, 10), (818, 470, 8),
        (286, 540, 8), (756, 560, 9), (180, 500, 7), (866, 150, 7),
        (640, 92, 8), (356, 84, 7), (700, 610, 7), (322, 664, 7),
    ]
    for cx, cy, r in dots:
        ellipse(cx, cy + 3, r, r * 0.85, FLOUR_SHADE)
        ellipse(cx, cy, r, r * 0.85, FLOUR)
    # Flour spilled flat on the counter.
    splat(232, 924, 34, FLOUR, seed=3)
    splat(812, 928, 28, FLOUR, seed=5)
    splat(512, 958, 42, FLOUR, seed=2)


def downscale():
    """2x2 area average from the supersampled canvas to 1024x1024."""
    out = bytearray(SIZE * SIZE * 3)
    src = canvas
    row = W * 3
    for y in range(SIZE):
        top = (2 * y) * row
        bot = top + row
        dst = y * SIZE * 3
        for x in range(SIZE):
            i = top + 6 * x
            j = bot + 6 * x
            o = dst + 3 * x
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3] + 2) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1]
                          + src[j + 4] + 2) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2]
                          + src[j + 5] + 2) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    draw_background()
    draw_arms()       # arms behind the loaf, hands redrawn over its base
    draw_loaf()
    draw_robot()
    # Hands again over the loaf's underside so the grip reads clearly,
    # fingertips curling up the front face of the crust.
    for cx, cy in ((332, 474), (700, 518)):
        ellipse(cx, cy, 44, 34, INK)
        ellipse(cx, cy, 36, 27, TEAL_LIGHT)
        for dx in (-24, 0, 24):
            ellipse(cx + dx, cy - 30, 13, 20, INK)
            ellipse(cx + dx, cy - 32, 9, 16, TEAL_LIGHT)
        splat(cx - 6, cy - 4, 20, FLOUR, seed=int(cx) % 7)
    draw_flour_air()
    write_png("/output/entry.png", downscale())


if __name__ == "__main__":
    main()
