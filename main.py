#!/usr/bin/env python3
"""One frame: the sky waits until the last pin, then lets go.

Pure-stdlib painterly rasteriser. Draws a single 1024x1024 PNG to
/output/entry.png: sun still shining on the left half of the yard, a
dark cloud parked exactly over the fresh laundry on the right, the
first fat drops already spotting the white shirt, and the owner --
last clothespin still in hand -- staring up in betrayal.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
rng = random.Random(20261221)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, color, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i], self.px[i + 1], self.px[i + 2] = color
            else:
                a = alpha
                b = 1.0 - a
                self.px[i] = clamp(self.px[i] * b + color[0] * a)
                self.px[i + 1] = clamp(self.px[i + 1] * b + color[1] * a)
                self.px[i + 2] = clamp(self.px[i + 2] * b + color[2] * a)

    def span(self, x0, x1, y, color, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        row = y * self.w * 3
        if alpha >= 1.0:
            seg = bytes(color) * (x1 - x0 + 1)
            self.px[row + x0 * 3: row + (x1 + 1) * 3] = seg
        else:
            b = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = row + x * 3
                self.px[i] = clamp(self.px[i] * b + color[0] * alpha)
                self.px[i + 1] = clamp(self.px[i + 1] * b + color[1] * alpha)
                self.px[i + 2] = clamp(self.px[i + 2] * b + color[2] * alpha)

    def vgradient(self, top, bottom, y0=0, y1=None):
        y1 = self.h if y1 is None else y1
        for y in range(y0, y1):
            t = (y - y0) / max(1, y1 - y0 - 1)
            c = tuple(clamp(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
            self.span(0, self.w - 1, y, c)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, shade=0.0):
        """Filled ellipse; shade>0 lightens toward the top-left."""
        y_lo = max(0, int(cy - ry))
        y_hi = min(self.h - 1, int(cy + ry))
        for y in range(y_lo, y_hi + 1):
            dy = (y - cy) / ry
            if abs(dy) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - dy * dy)
            if shade:
                light = 1.0 + shade * (-dy) * 0.6
                c = tuple(clamp(v * light) for v in color)
            else:
                c = color
            self.span(cx - half, cx + half, y, c, alpha)

    def polygon(self, pts, color, alpha=1.0, shade=0.0):
        """Scanline polygon fill; shade lightens toward the top."""
        ys = [p[1] for p in pts]
        y_lo = max(0, int(min(ys)))
        y_hi = min(self.h - 1, int(max(ys)))
        span_y = max(1.0, max(ys) - min(ys))
        n = len(pts)
        for y in range(y_lo, y_hi + 1):
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            if len(xs) < 2:
                continue
            xs.sort()
            if shade:
                t = (y - min(ys)) / span_y
                light = 1.0 + shade * (0.5 - t)
                c = tuple(clamp(v * light) for v in color)
            else:
                c = color
            for i in range(0, len(xs) - 1, 2):
                self.span(xs[i], xs[i + 1], y, c, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0)))
        r = width / 2.0
        for s in range(steps + 1):
            t = s / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, r, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                       width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        steps = 60
        prev = None
        for s in range(steps + 1):
            a = a0 + (a1 - a0) * s / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, color, alpha)
            prev = p

    def brush(self, x, y, length, angle, width, color, alpha):
        """One short painterly stroke with soft, tapering ends."""
        dx, dy = math.cos(angle), math.sin(angle)
        steps = max(2, int(length))
        for s in range(steps + 1):
            t = s / steps
            taper = math.sin(math.pi * t) ** 0.6
            r = max(0.6, width * 0.5 * taper)
            self.ellipse(x + dx * length * (t - 0.5),
                          y + dy * length * (t - 0.5), r, r * 0.8,
                          color, alpha * (0.35 + 0.65 * taper))

    def strokes(self, count, box, colors, angle, length=(26, 90),
                width=(5, 13), alpha=(0.05, 0.16), jitter=0.35):
        x0, y0, x1, y1 = box
        for _ in range(count):
            self.brush(rng.uniform(x0, x1), rng.uniform(y0, y1),
                       rng.uniform(*length), angle + rng.uniform(-jitter, jitter),
                       rng.uniform(*width), rng.choice(colors),
                       rng.uniform(*alpha))

    def soft_blur(self):
        """One separable box blur pass (radius 1) to melt hard edges."""
        w, h, src = self.w, self.h, self.px
        tmp = bytearray(len(src))
        for y in range(h):
            row = y * w * 3
            for x in range(w):
                i = row + x * 3
                xl = i - 3 if x > 0 else i
                xr = i + 3 if x < w - 1 else i
                for k in range(3):
                    tmp[i + k] = (src[xl + k] + 2 * src[i + k] + src[xr + k]) >> 2
        out = bytearray(len(src))
        stride = w * 3
        for y in range(h):
            row = y * stride
            up = row - stride if y > 0 else row
            dn = row + stride if y < h - 1 else row
            for i in range(stride):
                out[row + i] = (tmp[up + i] + 2 * tmp[row + i] + tmp[dn + i]) >> 2
        self.px = out

    def grain(self, amount=11):
        px = self.px
        for i in range(0, len(px), 3):
            n = rng.randint(-amount, amount)
            px[i] = clamp(px[i] + n)
            px[i + 1] = clamp(px[i + 1] + n)
            px[i + 2] = clamp(px[i + 2] + n)

    def vignette(self, strength=0.22):
        cx, cy = self.w / 2, self.h / 2
        maxd = math.hypot(cx, cy)
        for y in range(self.h):
            row = y * self.w * 3
            for x in range(self.w):
                d = math.hypot(x - cx, y - cy) / maxd
                f = 1.0 - strength * max(0.0, d - 0.45) ** 2 * 2.2
                i = row + x * 3
                self.px[i] = clamp(self.px[i] * f)
                self.px[i + 1] = clamp(self.px[i + 1] * f)
                self.px[i + 2] = clamp(self.px[i + 2] * f)

    def save_png(self, path):
        raw = bytearray()
        stride = self.w * 3
        prev = bytes(stride)
        for y in range(self.h):
            row = bytes(self.px[y * stride:(y + 1) * stride])
            # pick whichever of Sub / Up leaves the smaller residuals,
            # so the paint texture compresses as well as it can
            sub = bytearray(row[:3])
            sub.extend((row[i] - row[i - 3]) & 0xFF
                       for i in range(3, stride))
            up = bytes((row[i] - prev[i]) & 0xFF for i in range(stride))
            score = lambda b: sum(v if v < 128 else 256 - v for v in b)
            if score(sub) <= score(up):
                raw.append(1)
                raw.extend(sub)
            else:
                raw.append(2)
                raw.extend(up)
            prev = row

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        png += chunk(b"IEND", b"")
        with open(path, "wb") as fh:
            fh.write(png)
        return len(png)


# ---------------------------------------------------------------- scene

def sky(cv):
    cv.vgradient((86, 168, 224), (196, 232, 244), 0, 700)
    # warm wash on the sunny side
    for i in range(34):
        cv.ellipse(120 + i * 4, 120, 290 - i * 6, 230 - i * 5,
                   (255, 226, 150), alpha=0.04)
    # sun, top-left, still smugly shining
    for r, a in ((150, 0.10), (112, 0.15), (84, 0.22)):
        cv.ellipse(138, 128, r, r, (255, 214, 92), alpha=a)
    cv.ellipse(138, 128, 60, 60, (255, 206, 76))
    cv.ellipse(138, 128, 47, 47, (255, 230, 130))
    for k in range(12):
        a = k * math.pi / 6 + 0.2
        cv.line(138 + 74 * math.cos(a), 128 + 74 * math.sin(a),
                138 + 104 * math.cos(a), 128 + 104 * math.sin(a),
                9, (255, 216, 102), alpha=0.75)
    # little white clouds minding their own business on the left
    for cx, cy, s in ((330, 120, 1.0), (210, 268, 0.72), (430, 210, 0.6)):
        for dx, dy, r in ((-52, 8, 34), (0, -12, 46), (54, 6, 36), (6, 14, 40)):
            cv.ellipse(cx + dx * s, cy + dy * s, r * s, r * 0.62 * s,
                       (250, 252, 255), alpha=0.95)
        cv.ellipse(cx, cy + 20 * s, 78 * s, 20 * s, (214, 232, 246), alpha=0.8)


def storm_cloud(cv):
    """The one dark cloud, parked precisely over the laundry."""
    dark = (62, 72, 96)
    mid = (84, 96, 122)
    belly = (104, 116, 142)
    puffs = [
        (560, 96, 150, 92), (700, 70, 190, 108), (860, 82, 185, 104),
        (985, 110, 150, 96), (620, 168, 150, 84), (770, 158, 175, 92),
        (915, 168, 160, 88), (520, 150, 105, 70), (1010, 185, 110, 76),
    ]
    for cx, cy, rx, ry in puffs:
        cv.ellipse(cx, cy, rx, ry, dark)
    for cx, cy, rx, ry in puffs:
        cv.ellipse(cx - 14, cy - 20, rx * 0.78, ry * 0.72, mid, alpha=0.85)
    for cx, cy, rx, ry in puffs[4:]:
        cv.ellipse(cx, cy + ry * 0.42, rx * 0.82, ry * 0.5, belly, alpha=0.75)
    # scowling brow of cloud sagging lowest over the shirt
    cv.ellipse(585, 228, 150, 62, (54, 64, 88))
    cv.ellipse(585, 214, 128, 48, (74, 86, 112), alpha=0.9)
    cv.strokes(200, (430, 0, 1024, 270),
               [(48, 58, 80), (96, 108, 134), (70, 82, 108), (122, 134, 160)],
               angle=0.12, length=(40, 130), width=(8, 20), alpha=(0.05, 0.14))
    # grey gloom spilling down the right half
    for i in range(30):
        cv.ellipse(1024, 330, 560 - i * 14, 430 - i * 10,
                   (70, 84, 110), alpha=0.045)


def yard(cv):
    # hedge / fence line
    cv.polygon([(0, 640), (1024, 600), (1024, 760), (0, 790)], (88, 140, 84))
    for x in range(-20, 1060, 46):
        shade = rng.choice([(74, 128, 72), (98, 152, 90), (64, 116, 66)])
        cv.ellipse(x + rng.uniform(-8, 8), 648 + rng.uniform(-16, 10),
                   rng.uniform(30, 52), rng.uniform(24, 40), shade, alpha=0.9)
    # grass
    cv.polygon([(0, 740), (1024, 712), (1024, 1024), (0, 1024)], (96, 166, 80),
               shade=0.25)
    cv.strokes(340, (0, 720, 1024, 1024),
               [(74, 142, 62), (120, 188, 92), (88, 156, 70), (140, 200, 104)],
               angle=-1.25, length=(18, 52), width=(4, 9), alpha=(0.06, 0.15))
    # sunlit patch left, shadowed patch right -- the betrayal made visible
    cv.ellipse(240, 900, 330, 130, (196, 224, 120), alpha=0.35)
    cv.ellipse(820, 880, 360, 170, (52, 92, 66), alpha=0.38)
    # stepping stones
    for cx, cy, rx in ((300, 952, 74), (470, 986, 88), (150, 990, 66)):
        cv.ellipse(cx, cy, rx, rx * 0.34, (178, 172, 152))
        cv.ellipse(cx - 8, cy - 6, rx * 0.8, rx * 0.26, (198, 192, 172), alpha=0.8)


def clothespin(cv, x, y, color=(232, 176, 92)):
    cv.line(x, y - 16, x - 3, y + 22, 11, color)
    cv.line(x + 9, y - 16, x + 12, y + 22, 11, color)
    cv.ellipse(x + 4, y + 2, 6, 6, (150, 104, 52))


def laundry(cv):
    # poles
    cv.line(96, 452, 84, 800, 17, (122, 88, 58))
    cv.line(96, 452, 84, 800, 7, (152, 114, 76))
    cv.line(58, 470, 134, 466, 13, (122, 88, 58))
    # sagging line
    pts = []
    for i in range(41):
        t = i / 40
        x = 96 + (872 - 96) * t
        y = 452 + (352 - 452) * t + 34 * math.sin(math.pi * t)
        pts.append((x, y))
    cv.polyline(pts, 5, (58, 52, 48))

    def line_y(x):
        t = (x - 96) / (872 - 96)
        return 452 - 100 * t + 34 * math.sin(math.pi * t)

    # --- red dress, still dry on the sunny end
    x0, x1 = 128, 252
    y0, y1 = line_y(x0), line_y(x1)
    cv.polygon([(x0, y0), (x1, y1), (x1 + 34, y1 + 238), (x0 - 30, y0 + 246)],
               (214, 66, 62), shade=0.22)
    for fx in (0.25, 0.5, 0.75):
        cv.line(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fx + 14,
                x0 - 30 + (x1 + 64 - x0) * fx, y0 + 240, 13,
                (176, 44, 46), alpha=0.45)
    cv.ellipse(190, y0 + 96, 52, 16, (240, 110, 96), alpha=0.5)
    clothespin(cv, x0 + 8, y0)
    clothespin(cv, x1 - 14, y1)

    # --- teal trousers
    x0, x1 = 286, 396
    y0, y1 = line_y(x0), line_y(x1)
    cv.polygon([(x0, y0), (x1, y1), (x1 - 4, y1 + 216), (x0 + 62, y0 + 222),
                (x0 + 52, y0 + 96), (x0 + 34, y0 + 224), (x0 - 2, y0 + 218)],
               (36, 138, 150), shade=0.2)
    cv.line(x0 + 26, y0 + 30, x0 + 20, y0 + 210, 12, (24, 104, 116), alpha=0.5)
    cv.line(x1 - 30, y1 + 30, x1 - 26, y1 + 204, 12, (24, 104, 116), alpha=0.5)
    cv.polygon([(x0, y0), (x1, y1), (x1, y1 + 26), (x0, y0 + 26)],
               (28, 116, 128))
    clothespin(cv, x0 + 10, y0)
    clothespin(cv, x1 - 16, y1)

    # --- THE white shirt, huge, centre stage, already spotted
    x0, x1 = 428, 648
    y0, y1 = line_y(x0), line_y(x1)
    # sleeves first
    cv.polygon([(x0 + 6, y0 + 26), (x0 - 78, y0 + 96), (x0 - 44, y0 + 168),
                (x0 + 22, y0 + 128)], (238, 240, 244), shade=0.12)
    cv.polygon([(x1 - 6, y1 + 22), (x1 + 74, y1 + 78), (x1 + 42, y1 + 152),
                (x1 - 20, y1 + 116)], (238, 240, 244), shade=0.12)
    # body
    cv.polygon([(x0, y0), (x1, y1), (x1 - 6, y1 + 282), (x0 + 4, y0 + 292)],
               (248, 249, 251), shade=0.10)
    # fold shading
    for fx, a in ((0.16, 0.13), (0.38, 0.08), (0.62, 0.11), (0.84, 0.07)):
        cv.line(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fx + 20,
                x0 + (x1 - x0) * fx - 8, y0 + 282, 15,
                (196, 208, 226), alpha=a)
    cv.line(x0 + 10, y0 + 272, x1 - 14, y1 + 262, 10, (206, 216, 232), alpha=0.7)
    # collar
    cv.arc((x0 + x1) / 2, y0 - 2, 44, 30, 0.15 * math.pi, 0.85 * math.pi,
           13, (214, 222, 236))
    clothespin(cv, x0 + 12, y0)
    clothespin(cv, x1 - 18, y1)

    # wet spots: water wicking through cotton. Each blotch is one
    # wobbly-edged shape in nested translucent layers -- a faint wide
    # halo where the damp has crept, darker toward the soaked middle,
    # with a slightly darker rim where wet meets dry. The outline
    # bulges sideways along the weave and sags a little at the bottom;
    # there is deliberately no stem or streak hanging off it, because
    # a circle on a stick reads as a mushroom, not as wet cloth.
    spots = [(512, 516, 30), (588, 468, 21), (554, 608, 34), (474, 640, 19),
             (614, 558, 17)]
    for sx, sy, sr in spots:
        # one irregular radius profile, reused by every layer so the
        # blotch keeps a single coherent, ragged silhouette
        profile = []
        for k in range(22):
            a = k / 22 * 2 * math.pi
            wobble = (1.0 + 0.17 * math.sin(a * 3 + sx * 0.11)
                      + 0.10 * math.sin(a * 5 + sy * 0.07)
                      + rng.uniform(-0.06, 0.06))
            # damp creeps furthest sideways and sags below centre
            reach = wobble * (1.0 + 0.13 * abs(math.cos(a))
                              + 0.10 * max(0.0, math.sin(a)))
            profile.append((a, reach))
        layers = [(1.16, (168, 190, 218), 0.13),
                  (0.94, (152, 178, 210), 0.18),
                  (0.66, (138, 166, 202), 0.22),
                  (0.40, (126, 156, 196), 0.26)]
        for scale, colour, alpha in layers:
            pts = [(sx + sr * scale * reach * math.cos(a),
                    sy + sr * scale * reach * math.sin(a) * 0.84)
                   for a, reach in profile]
            cv.polygon(pts, colour, alpha=alpha)
        # darker wet rim tracing the ragged outer edge
        rim = [(sx + sr * 1.12 * reach * math.cos(a),
                sy + sr * 1.12 * reach * math.sin(a) * 0.84)
               for a, reach in profile]
        cv.polyline(rim + [rim[0]], 2.5, (116, 148, 190), alpha=0.20)
        # short wicking tendrils crawling sideways from the edge,
        # tapering into the dry cloth -- horizontal, never a drip stem
        for side in (-1, 1):
            for j in range(3):
                ty = sy + rng.uniform(-0.45, 0.55) * sr
                tx = sx + side * sr * rng.uniform(0.95, 1.2)
                cv.line(tx, ty, tx + side * sr * rng.uniform(0.35, 0.6),
                        ty + rng.uniform(2, 9), rng.uniform(3.5, 6),
                        (150, 176, 208), alpha=0.20)
        # satellite speckles where stray drops landed near the blotch
        for _ in range(7):
            a = rng.uniform(0, 6.28)
            d = sr * rng.uniform(1.3, 1.75)
            cv.ellipse(sx + d * math.cos(a), sy + d * math.sin(a) * 0.8,
                       rng.uniform(3, 7), rng.uniform(2.5, 5),
                       (146, 172, 206), alpha=0.38)
    # two beads gathering on the shirt hem, about to fall
    for bx, by in ((548, 690), (496, 694)):
        cv.ellipse(bx, by, 6, 9, (128, 164, 206), alpha=0.75)
        cv.ellipse(bx - 2, by - 3, 2, 3, (235, 246, 255), alpha=0.9)

    # --- small yellow towel near the owner's hand, last thing hung
    x0, x1 = 684, 772
    y0, y1 = line_y(x0), line_y(x1)
    cv.polygon([(x0, y0), (x1, y1), (x1 - 4, y1 + 150), (x0 + 2, y0 + 156)],
               (246, 196, 64), shade=0.18)
    cv.line(x0 + 8, y0 + 118, x1 - 10, y1 + 112, 12, (226, 140, 52), alpha=0.8)
    cv.line(x0 + 8, y0 + 134, x1 - 10, y1 + 128, 8, (226, 140, 52), alpha=0.6)
    clothespin(cv, x1 - 16, y1)
    # the towel's other pin is still in her raised hand (drawn with
    # the owner), held up at the towel's near corner


def owner(cv):
    skin = (244, 190, 146)
    skin_sh = (222, 158, 112)
    dress = (232, 128, 52)
    # soft shadow
    cv.ellipse(838, 982, 168, 40, (44, 84, 56), alpha=0.45)
    # legs + shoes peeking under the dress
    cv.line(792, 900, 786, 972, 34, skin_sh)
    cv.line(884, 900, 892, 972, 34, skin_sh)
    cv.ellipse(778, 982, 40, 17, (120, 64, 44))
    cv.ellipse(900, 982, 40, 17, (120, 64, 44))
    # dress: big warm triangle of a body, right side of frame
    cv.polygon([(762, 560), (916, 552), (972, 930), (706, 936)],
               dress, shade=0.2)
    for fx in (0.22, 0.48, 0.74):
        cv.line(762 + 154 * fx, 580, 706 + 266 * fx, 922, 22,
                (198, 100, 38), alpha=0.45)
    # apron
    cv.polygon([(788, 640), (892, 636), (918, 880), (762, 884)],
               (250, 246, 234), shade=0.12)
    cv.line(788, 640, 892, 636, 12, (226, 216, 192))
    cv.ellipse(840, 800, 44, 34, (238, 230, 210), alpha=0.9)  # pocket
    # left arm flung out in disbelief
    cv.line(778, 596, 668, 690, 46, dress)
    cv.line(668, 690, 606, 742, 36, skin)
    cv.ellipse(596, 750, 30, 26, skin)  # open hand
    for ang in (-0.9, -0.45, 0.0, 0.45):
        cv.line(596, 750, 596 + 44 * math.cos(ang + 2.6),
                750 + 44 * math.sin(ang + 2.6), 11, skin)
    # right arm reaching up to the line, elbow dropped low and out so
    # the forearm angles away from the face with clear sky between
    # wrist and cheek -- the hand and pin must silhouette on their own
    cv.line(896, 592, 728, 556, 48, dress)
    cv.line(728, 556, 672, 384, 37, skin)
    # neck + head, tilted up at the cloud
    cv.polygon([(806, 512), (868, 508), (862, 578), (812, 580)], skin_sh)
    hx, hy = 838, 428
    cv.ellipse(hx, hy, 96, 104, skin, shade=0.14)
    cv.ellipse(hx + 88, hy + 6, 20, 28, skin_sh)  # ear
    # hair: dark cap swept back, bun on top
    cv.ellipse(hx + 26, hy - 88, 46, 40, (66, 42, 34))
    cv.arc(hx + 6, hy - 6, 94, 100, -2.75, -0.25, 52, (74, 48, 38))
    cv.arc(hx + 6, hy - 6, 96, 102, -2.5, -0.55, 26, (96, 64, 48))
    cv.strokes(60, (hx - 80, hy - 130, hx + 110, hy - 30),
               [(52, 34, 28), (110, 76, 54)], angle=0.5,
               length=(20, 56), width=(4, 8), alpha=(0.15, 0.3))
    # face: eyes wide, pupils rolled up at the cloud
    for ex in (hx - 42, hx + 34):
        cv.ellipse(ex, hy - 18, 21, 25, (255, 255, 255))
        cv.ellipse(ex - 3, hy - 32, 10, 12, (38, 30, 28))   # pupil up
        cv.ellipse(ex - 6, hy - 37, 3.5, 4, (255, 255, 255))
        cv.arc(ex, hy - 20, 22, 26, math.pi * 1.08, math.pi * 1.92, 6,
               (70, 48, 40))
    # brows shot up, clear of the hairline
    cv.arc(hx - 42, hy - 44, 26, 15, math.pi * 1.08, math.pi * 1.92, 10, (66, 42, 34))
    cv.arc(hx + 34, hy - 46, 26, 15, math.pi * 1.08, math.pi * 1.92, 10, (66, 42, 34))
    # nose pointing skyward, one drop landing on its tip
    cv.line(hx - 6, hy + 2, hx - 16, hy + 30, 11, skin_sh)
    cv.ellipse(hx - 12, hy + 34, 13, 9, skin_sh)
    # mouth: open O of betrayal
    cv.ellipse(hx - 8, hy + 72, 25, 31, (122, 44, 40))
    cv.ellipse(hx - 8, hy + 86, 16, 13, (214, 110, 104))
    cv.arc(hx - 8, hy + 72, 26, 32, 0, 2 * math.pi, 7, (176, 96, 78))
    # cheeks
    cv.ellipse(hx - 62, hy + 40, 24, 15, (246, 150, 128), alpha=0.55)
    cv.ellipse(hx + 58, hy + 38, 22, 14, (246, 150, 128), alpha=0.5)
    # raised forearm redrawn over the dress edge, ending well clear of
    # the cheek: hand up at the towel's corner, red last pin held
    # against the dark cloud so both read at thumbnail size. A soft
    # shadow stroke on the forearm's underside keeps it off the towel.
    cv.line(724, 552, 676, 392, 37, skin)
    cv.line(732, 556, 686, 398, 13, skin_sh, alpha=0.45)
    cv.ellipse(672, 378, 30, 28, skin)
    for ang in (-2.25, -1.85, -1.45):
        cv.line(668, 370, 668 + 36 * math.cos(ang), 370 + 36 * math.sin(ang),
                11, skin)
    clothespin(cv, 652, 332, color=(240, 96, 80))
    # one fat drop landing square on her nose tip
    drop(cv, hx - 14, hy + 18, 13)


def basket(cv):
    """Empty laundry basket at her feet -- the job was just finished."""
    cv.ellipse(596, 958, 128, 30, (44, 84, 56), alpha=0.4)
    cv.polygon([(500, 856), (692, 856), (664, 962), (528, 962)],
               (196, 148, 92), shade=0.18)
    cv.ellipse(596, 856, 96, 26, (150, 106, 62))
    cv.ellipse(596, 852, 84, 20, (110, 76, 44))
    for i in range(7):
        x = 516 + i * 27
        cv.line(x, 862, x + (10 if i < 3 else -10), 956, 9,
                (160, 114, 66), alpha=0.8)
    for yy in (892, 922, 948):
        cv.line(512, yy, 680, yy, 8, (160, 114, 66), alpha=0.65)
    cv.arc(596, 850, 92, 62, math.pi * 1.06, math.pi * 1.94, 12, (170, 122, 72))


def drop(cv, x, y, s):
    """One fat first raindrop, teardrop with a highlight."""
    pts = []
    for i in range(25):
        a = i / 24 * 2 * math.pi
        r = s * (0.62 + 0.38 * math.sin(a))
        pts.append((x + r * math.cos(a) * 0.72, y - s * 1.5 + (y + s - (y - s * 1.5)) * (i / 24) * 0 + r * math.sin(a) + s * 0.4))
    # simpler teardrop: circle body + tapered tip
    cv.polygon([(x - s * 0.55, y + s * 0.25), (x, y - s * 1.7),
                (x + s * 0.55, y + s * 0.25)], (120, 176, 232), alpha=0.92)
    cv.ellipse(x, y + s * 0.3, s * 0.62, s * 0.72, (110, 168, 228), alpha=0.95)
    cv.ellipse(x - s * 0.22, y + s * 0.05, s * 0.18, s * 0.3,
               (232, 246, 255), alpha=0.95)


def splash(cv, x, y, s):
    cv.ellipse(x, y, s, s * 0.3, (150, 196, 240), alpha=0.85)
    cv.ellipse(x, y, s * 0.6, s * 0.18, (220, 240, 255), alpha=0.9)
    for ang in (-2.6, -2.0, -1.4, -0.8, -0.3):
        cv.ellipse(x + s * 1.05 * math.cos(ang), y + s * 0.55 * math.sin(ang),
                   5, 7, (140, 190, 238), alpha=0.95)


def rain(cv):
    """Sparse, fat, unmistakable first drops -- only over the laundry."""
    drops = [
        (486, 330, 17), (560, 286, 20), (628, 352, 15), (700, 300, 18),
        (768, 268, 15), (452, 420, 14), (660, 440, 16), (726, 452, 13),
        (828, 296, 16), (918, 330, 14), (540, 392, 13), (606, 250, 14),
        (716, 520, 13), (492, 700, 12), (640, 660, 13),
        (760, 610, 11), (420, 560, 11), (978, 408, 13), (580, 740, 11),
    ]
    for x, y, s in drops:
        # faint motion streak above each drop
        cv.line(x + 7, y - s * 3.4, x + 2, y - s * 1.9, 5,
                (168, 208, 244), alpha=0.55)
        drop(cv, x, y, s)
    # splashes where drops meet basket rim and grass
    splash(cv, 596, 838, 24)
    splash(cv, 700, 950, 30)
    splash(cv, 452, 972, 26)
    splash(cv, 880, 940, 28)


def main():
    cv = Canvas(W, H)
    sky(cv)
    storm_cloud(cv)
    yard(cv)
    laundry(cv)
    basket(cv)
    owner(cv)
    rain(cv)
    # painterly unification: whisper-light directional strokes, kept
    # inside their own zones so nothing looks wind-scratched
    cv.strokes(150, (0, 0, 470, 420),
               [(120, 196, 238), (170, 222, 248)],
               angle=0.22, length=(30, 80), width=(6, 12), alpha=(0.02, 0.05))
    cv.strokes(46, (706, 580, 768, 920),
               [(246, 160, 84), (214, 110, 46)],
               angle=1.35, length=(22, 58), width=(5, 10), alpha=(0.03, 0.07))
    cv.strokes(46, (912, 580, 1000, 920),
               [(246, 160, 84), (214, 110, 46)],
               angle=1.35, length=(22, 58), width=(5, 10), alpha=(0.03, 0.07))
    cv.soft_blur()
    cv.vignette(0.20)
    # grain, then melted by a second blur into paint mottle: textured
    # like gouache, but compressible enough to stay under the 1 MiB gate
    cv.grain(11)
    cv.soft_blur()
    cv.soft_blur()
    os.makedirs("/output", exist_ok=True)
    size = cv.save_png("/output/entry.png")
    print(f"wrote /output/entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
