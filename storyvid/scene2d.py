"""Latar 2D prosedural: spesifikasi scene (dari AI atau kata kunci) -> gambar flat-style + animasi menggambar.

Alur:
  1. Spesifikasi scene = {"palette": "...", "elements": [{"type", "sentence", "pos", "size", "color"}]}
     dibuat AI dari isi cerita (story_gen.scene2d_spec_for_scene) atau dari kata kunci (heuristic_spec).
  2. layout() menata elemen (langit / jauh / tanah / air / tengah / meja / benda) tanpa tumpang tindih.
  3. Scene2D.frame(t) menggambar frame: tiap elemen muncul pada kalimat yang menyebutnya. Elemen
     "digambar": garis tepinya berjalan dari titik awal sampai akhir, lalu warnanya memudar masuk.
  4. Scene2D.anim_areas() memberi area + efek per kalimat (cangkir -> uap, air -> riak, pohon -> goyang,
     lampu -> denyut, ...) untuk efek area di renderer, tanpa AI membaca gambar lagi.

Semua elemen digambar dengan Pillow saja (tanpa file gambar). Modul ini tidak bergantung pada modul lain
di paket (hanya Pillow), supaya bisa diuji sendiri.
"""
import math
import random
import re

from PIL import Image, ImageDraw, ImageOps

SS = 2                      # supersampling: gambar 2x lalu perkecil agar tepi halus
DRAW_DUR = 0.9              # detik: animasi menggambar satu elemen
STAGE_RATIO = 0.64           # bagian atas layar untuk objek 2D; sisanya zona teks narasi
GROUND_DUR = 1.2            # detik: garis tanah berjalan dari kiri ke kanan
STROKE_PHASE = 0.60         # bagian awal animasi: garis tepi berjalan
FILL_START = 0.40           # warna mulai memudar masuk saat garis tepi sudah 40% jalan
MAX_ELEMENTS = 14


# ---------------------------------------------------------------- warna
def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c, f):
    """f < 1 = lebih gelap, f > 1 = lebih terang (menuju putih)."""
    if f <= 1.0:
        return tuple(int(v * f) for v in c)
    return mix(c, (255, 255, 255), min(1.0, f - 1.0))


PALETTES = {
    "day":         {"sky": ((104, 178, 240), (206, 232, 250)), "ground": (98, 170, 104), "setting": "outdoor"},
    "sunset":      {"sky": ((70, 56, 132), (252, 160, 96)), "ground": (64, 74, 88), "setting": "outdoor",
                    "tint": ((255, 150, 90), 0.16), "dark": 0.90},
    "night":       {"sky": ((8, 12, 38), (38, 50, 96)), "ground": (26, 48, 50), "setting": "outdoor",
                    "tint": ((40, 62, 150), 0.38), "dark": 0.62, "night": True},
    "dawn":        {"sky": ((122, 142, 212), (255, 214, 190)), "ground": (86, 142, 112), "setting": "outdoor",
                    "tint": ((255, 190, 170), 0.10), "dark": 0.97},
    "overcast":    {"sky": ((122, 132, 144), (192, 198, 206)), "ground": (96, 122, 102), "setting": "outdoor",
                    "tint": ((130, 140, 150), 0.25), "dark": 0.92},
    "snow":        {"sky": ((178, 198, 224), (232, 240, 250)), "ground": (238, 244, 250), "setting": "outdoor",
                    "tint": ((200, 215, 240), 0.12)},
    "indoor_warm": {"sky": ((236, 208, 168), (226, 192, 152)), "ground": (146, 98, 68), "setting": "indoor",
                    "tint": ((255, 200, 140), 0.08)},
    "indoor_cool": {"sky": ((178, 196, 216), (162, 182, 206)), "ground": (108, 118, 130), "setting": "indoor",
                    "tint": ((150, 180, 220), 0.08)},
}
DEFAULT_PALETTE = "day"

COLOR_NAMES = {
    "merah": (214, 64, 64), "red": (214, 64, 64), "biru": (66, 118, 214), "blue": (66, 118, 214),
    "hijau": (70, 168, 90), "green": (70, 168, 90), "kuning": (246, 208, 70), "yellow": (246, 208, 70),
    "putih": (246, 246, 250), "white": (246, 246, 250), "hitam": (44, 46, 56), "black": (44, 46, 56),
    "coklat": (140, 94, 62), "cokelat": (140, 94, 62), "brown": (140, 94, 62),
    "ungu": (136, 90, 190), "purple": (136, 90, 190), "oranye": (240, 140, 50), "jingga": (240, 140, 50),
    "orange": (240, 140, 50), "pink": (240, 130, 170), "merah muda": (240, 130, 170),
    "abu": (140, 146, 156), "abu-abu": (140, 146, 156), "gray": (140, 146, 156), "grey": (140, 146, 156),
    "emas": (230, 180, 60), "gold": (230, 180, 60), "perak": (196, 202, 212), "silver": (196, 202, 212),
}


def parse_color(v):
    """Nama warna (Indonesia/Inggris) atau '#rrggbb' -> (r, g, b); selain itu None."""
    if isinstance(v, (list, tuple)) and len(v) == 3:
        try:
            return tuple(max(0, min(255, int(x))) for x in v)
        except (TypeError, ValueError):
            return None
    s = str(v or "").strip().lower()
    if not s:
        return None
    m = re.fullmatch(r"#?([0-9a-f]{6})", s)
    if m:
        h = m.group(1)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return COLOR_NAMES.get(s)


def _tint(c, pal):
    t = pal.get("tint")
    if t:
        c = mix(c, t[0], t[1])
    f = pal.get("dark", 1.0)
    return tuple(int(v * f) for v in c) if f != 1.0 else tuple(c)


# ---------------------------------------------------------------- bentuk dasar (koordinat lokal: lebar = 1)
def ell(cx, cy, rx, ry, n=64):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def S(pts, fill, outline=None, emit=False, path=None):
    """Bentuk terisi. outline = warna garis tepi saat digambar (hilang setelah warna masuk).
    path = lintasan garis tepi khusus (default: keliling bentuk). emit = sumber cahaya (tidak ikut digelapkan)."""
    return {"pts": pts, "fill": fill, "outline": outline, "path": path, "line": None, "lw": 0.0, "emit": emit}


def L(pts, color, lw, emit=False):
    """Garis permanen (batang, tiang, tali) dengan tebal lw (satuan lebar elemen)."""
    return {"pts": pts, "fill": None, "outline": None, "path": None, "line": color, "lw": lw, "emit": emit}


def _star(cx, cy, r, n=4):
    pts = []
    for i in range(n * 2):
        a = -math.pi / 2 + math.pi * i / n
        rr = r if i % 2 == 0 else r * 0.38
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


# ---------------------------------------------------------------- pustaka elemen
# Tiap builder(c, ctx) -> daftar bentuk. c = warna utama; ctx = {"night": bool, "sky": (r,g,b)}.
def _sun(c, ctx):
    out = []
    for i in range(12):
        a = 2 * math.pi * i / 12
        out.append(L([(0.5 + 0.35 * math.cos(a), 0.5 + 0.35 * math.sin(a)),
                      (0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a))], shade(c, 0.92), 0.035, emit=True))
    out.append(S(ell(0.5, 0.5, 0.27, 0.27), c, shade(c, 0.7), emit=True))
    return out


def _arc(cx, cy, r, a0, a1, via, n=28):
    """Titik busur lingkaran dari sudut a0 ke a1 yang melewati sudut `via`."""
    two = 2 * math.pi
    d = (a1 - a0) % two
    if ((via - a0) % two) > d:          # via tidak ada di busur pendek -> ambil arah sebaliknya
        d -= two
    return [(cx + r * math.cos(a0 + d * i / n), cy + r * math.sin(a0 + d * i / n)) for i in range(n + 1)]


def _moon(c, ctx):
    """Bulan sabit = lingkaran luar dikurangi lingkaran dalam (poligon asli, tanpa penutup warna langit)."""
    c1, R, c2, r = (0.5, 0.5), 0.40, (0.67, 0.44), 0.32
    dx, dy = c2[0] - c1[0], c2[1] - c1[1]
    dist = math.hypot(dx, dy)
    a = (R * R - r * r + dist * dist) / (2 * dist)
    h = math.sqrt(max(0.0, R * R - a * a))
    mx, my = c1[0] + a * dx / dist, c1[1] + a * dy / dist
    p1, p2 = (mx - h * dy / dist, my + h * dx / dist), (mx + h * dy / dist, my - h * dx / dist)
    ang = lambda cc, pt: math.atan2(pt[1] - cc[1], pt[0] - cc[0])
    away = math.atan2(c1[1] - c2[1], c1[0] - c2[0])         # arah menjauhi lingkaran dalam
    outer = _arc(c1[0], c1[1], R, ang(c1, p1), ang(c1, p2), away)
    inner = _arc(c2[0], c2[1], r, ang(c2, p2), ang(c2, p1), away)
    return [S(outer + inner, c, shade(c, 0.7), emit=True)]


def _cloud(c, ctx):
    o = shade(c, 0.85)
    return [S(ell(0.30, 0.68, 0.22, 0.20), c, o), S(ell(0.52, 0.52, 0.27, 0.30), c, o),
            S(ell(0.74, 0.68, 0.22, 0.20), c, o), S(rect(0.28, 0.64, 0.76, 0.88), c, None)]


def _stars(c, ctx):
    rng = random.Random(7)
    return [S(_star(rng.uniform(0.04, 0.96), rng.uniform(0.08, 0.92), rng.uniform(0.018, 0.04)), c, None, emit=True)
            for _ in range(14)]


def _bird(c, ctx):
    return [L([(0.50, 0.62), (0.40, 0.40), (0.22, 0.30), (0.02, 0.42)], c, 0.05),
            L([(0.50, 0.62), (0.60, 0.40), (0.78, 0.30), (0.98, 0.42)], c, 0.05)]


def _mountain(c, ctx):
    A = 0.62
    return [S([(0, A), (0.42, 0.0), (0.58, 0.06), (1, A)], c, shade(c, 0.6)),
            S([(0.42, 0.0), (0.58, 0.06), (1, A), (0.64, A)], shade(c, 0.82), None),
            S([(0.42, 0.0), (0.58, 0.06), (0.645, 0.205), (0.57, 0.165), (0.50, 0.235), (0.43, 0.165), (0.355, 0.21)],
              (244, 248, 252), None)]


def _hill(c, ctx):
    A = 0.30
    top = [(i / 24.0, A * (1 - 0.88 * math.sin(math.pi * i / 24.0) ** 0.9)) for i in range(25)]
    hi = [(0.15 + 0.7 * i / 16.0, A * (1 - 0.70 * math.sin(math.pi * (0.1 + 0.8 * i / 16.0)) ** 0.9) + 0.02) for i in range(17)]
    return [S(top + [(1, A), (0, A)], c, shade(c, 0.6), path=top),
            S(hi + [(0.85, A), (0.15, A)], shade(c, 1.10), None)]


def _skyline(c, ctx):
    rng = random.Random(11)
    out, x, A = [], 0.0, 0.46
    widths = [0.10, 0.13, 0.09, 0.15, 0.11, 0.12, 0.10, 0.10, 0.10]
    for i, w in enumerate(widths):
        h = rng.uniform(0.24, 0.44)
        col = shade(c, rng.uniform(0.85, 1.12))
        out.append(S(rect(x, A - h, x + w - 0.008, A), col, shade(c, 0.55)))
        for r in range(int(h / 0.08)):
            for k in range(2):
                lit = ctx["night"] and rng.random() < 0.6
                out.append(S(rect(x + 0.02 + k * w * 0.45, A - h + 0.03 + r * 0.08, x + 0.02 + k * w * 0.45 + 0.02,
                                  A - h + 0.03 + r * 0.08 + 0.035),
                             (255, 226, 130) if lit else shade(col, 0.82), None, emit=lit))
        x += w
    return out


def _tree(c, ctx):
    return [S(rect(0.44, 0.70, 0.56, 1.30), (112, 78, 52), shade((112, 78, 52), 0.6)),
            S(ell(0.28, 0.55, 0.27, 0.22), shade(c, 0.9), shade(c, 0.55)),
            S(ell(0.72, 0.55, 0.27, 0.22), shade(c, 0.9), shade(c, 0.55)),
            S(ell(0.50, 0.38, 0.46, 0.38), c, shade(c, 0.55)),
            S(ell(0.42, 0.28, 0.18, 0.14), shade(c, 1.12), None)]


def _pine(c, ctx):
    o = shade(c, 0.55)
    return [S(rect(0.46, 1.35, 0.54, 1.60), (104, 72, 48), None),
            S([(0.5, 0.62), (1.0, 1.40), (0.0, 1.40)], shade(c, 0.85), o),
            S([(0.5, 0.30), (0.92, 0.95), (0.08, 0.95)], c, o),
            S([(0.5, 0.0), (0.85, 0.55), (0.15, 0.55)], shade(c, 1.10), o)]


def _house(c, ctx):
    roof, win = (178, 74, 62), ((255, 226, 140) if ctx["night"] else (150, 200, 240))
    out = [S(rect(0.70, 0.08, 0.80, 0.28), shade(roof, 0.8), None),
           S(rect(0.08, 0.38, 0.92, 0.86), c, shade(c, 0.6)),
           S([(0.0, 0.40), (0.5, 0.0), (1.0, 0.40)], roof, shade(roof, 0.6)),
           S(rect(0.44, 0.56, 0.60, 0.86), (122, 78, 52), None)]
    for x0 in (0.17, 0.67):
        out += [S(rect(x0, 0.50, x0 + 0.16, 0.64), win, shade(c, 0.5), emit=ctx["night"]),
                L([(x0 + 0.08, 0.50), (x0 + 0.08, 0.64)], shade(c, 0.5), 0.012),
                L([(x0, 0.57), (x0 + 0.16, 0.57)], shade(c, 0.5), 0.012)]
    return out


def _building(c, ctx):
    rng = random.Random(5)
    out = [S(rect(0.12, 0.0, 0.88, 2.0), c, shade(c, 0.55)),
           S(rect(0.12, 0.0, 0.88, 0.05), shade(c, 0.78), None)]
    for r in range(9):
        for k in range(3):
            lit = ctx["night"] and rng.random() < 0.55
            x0, y0 = 0.22 + k * 0.23, 0.12 + r * 0.19
            out.append(S(rect(x0, y0, x0 + 0.14, y0 + 0.12), (255, 226, 130) if lit else (176, 208, 236), None, emit=lit))
    out.append(S(rect(0.42, 1.80, 0.58, 2.0), shade(c, 0.6), None))
    return out


def _lamp(c, ctx):
    return [S(rect(0.38, 2.50, 0.62, 2.60), c, None),
            S(rect(0.46, 0.38, 0.54, 2.52), c, shade(c, 0.5)),
            S([(0.28, 0.24), (0.5, 0.05), (0.72, 0.24)], c, shade(c, 0.5)),
            S([(0.30, 0.24), (0.70, 0.24), (0.62, 0.38), (0.38, 0.38)], shade(c, 1.15), None),
            S(ell(0.5, 0.40, 0.10, 0.07), (255, 236, 150), None, emit=True)]


def _flower(c, ctx):
    out = []
    for x, top in ((0.25, 0.42), (0.52, 0.18), (0.78, 0.50)):
        out.append(L([(x, 0.90), (x, top + 0.05)], (60, 140, 70), 0.035))
        out.append(S(ell(x + 0.06, 0.70, 0.07, 0.035), (70, 160, 80), None))
        for k in range(5):
            a = 2 * math.pi * k / 5 - math.pi / 2
            out.append(S(ell(x + 0.075 * math.cos(a), top + 0.075 * math.sin(a), 0.065, 0.065, 16), c, shade(c, 0.6)))
        out.append(S(ell(x, top, 0.045, 0.045, 16), (250, 210, 60), None))
    return out


def _car(c, ctx):
    return [S([(0.02, 0.42), (0.03, 0.28), (0.24, 0.22), (0.36, 0.04), (0.68, 0.04), (0.80, 0.22), (0.96, 0.27),
               (0.98, 0.42)], c, shade(c, 0.55)),
            S([(0.30, 0.21), (0.38, 0.08), (0.50, 0.08), (0.50, 0.21)], (176, 214, 240), None),
            S([(0.54, 0.08), (0.66, 0.08), (0.75, 0.21), (0.54, 0.21)], (176, 214, 240), None),
            S(ell(0.22, 0.40, 0.09, 0.09, 24), (40, 40, 48), None), S(ell(0.22, 0.40, 0.04, 0.04, 16), (190, 196, 204), None),
            S(ell(0.76, 0.40, 0.09, 0.09, 24), (40, 40, 48), None), S(ell(0.76, 0.40, 0.04, 0.04, 16), (190, 196, 204), None)]


def _boat(c, ctx):
    return [L([(0.5, 0.05), (0.5, 0.60)], (96, 66, 44), 0.03),
            S([(0.52, 0.08), (0.52, 0.55), (0.90, 0.55)], (248, 248, 252), shade((248, 248, 252), 0.6)),
            S([(0.48, 0.14), (0.48, 0.55), (0.18, 0.55)], (236, 236, 244), shade((236, 236, 244), 0.6)),
            S([(0.05, 0.60), (0.95, 0.60), (0.80, 0.90), (0.20, 0.90)], c, shade(c, 0.55))]


def _campfire(c, ctx):
    return [S([(0.05, 0.82), (0.10, 0.72), (0.95, 0.88), (0.90, 0.95)], (110, 74, 48), None),
            S([(0.95, 0.82), (0.90, 0.72), (0.05, 0.88), (0.10, 0.95)], (126, 84, 54), None),
            S([(0.50, 0.0), (0.68, 0.22), (0.80, 0.45), (0.76, 0.72), (0.50, 0.84), (0.24, 0.72), (0.20, 0.45),
               (0.32, 0.22)], c, shade(c, 0.6), emit=True),
            S([(0.50, 0.30), (0.62, 0.48), (0.64, 0.70), (0.50, 0.78), (0.36, 0.70), (0.38, 0.48)], (255, 218, 80),
              None, emit=True)]


def _water(c, ctx):
    A = 0.30
    out = [S(ell(0.5, A / 2, 0.5, A / 2, 56), c, shade(c, 0.6))]
    for y, x0, x1 in ((0.10, 0.20, 0.45), (0.17, 0.50, 0.80), (0.22, 0.28, 0.56)):
        pts = [(x0 + (x1 - x0) * i / 10.0, y + 0.012 * math.sin(i * 1.3)) for i in range(11)]
        out.append(L(pts, shade(c, 1.35), 0.012, emit=ctx["night"]))
    return out


def _desk(c, ctx):
    return [S(rect(0.0, 0.0, 1.0, 0.07), shade(c, 1.15), shade(c, 0.5)),
            S(rect(0.02, 0.07, 0.98, 0.26), shade(c, 0.85), shade(c, 0.5)),
            S(rect(0.06, 0.07, 0.12, 0.26), shade(c, 0.7), None), S(rect(0.88, 0.07, 0.94, 0.26), shade(c, 0.7), None)]


def _laptop(c, ctx):
    out = [S(rect(0.12, 0.0, 0.88, 0.50), (50, 54, 66), shade((50, 54, 66), 1.6)),
           S(rect(0.15, 0.04, 0.85, 0.46), (110, 190, 250), None, emit=True)]
    for i, w in enumerate((0.42, 0.30, 0.50, 0.24, 0.36)):
        out.append(S(rect(0.20, 0.08 + i * 0.075, 0.20 + w, 0.108 + i * 0.075), (214, 238, 255), None, emit=True))
    out.append(S([(0.02, 0.52), (0.98, 0.52), (0.90, 0.63), (0.10, 0.63)], c, shade(c, 0.6)))
    return out


def _cup(c, ctx):
    return [S(ell(0.5, 0.90, 0.48, 0.07), shade(c, 0.88), shade(c, 0.5)),
            L([(0.84, 0.40), (0.98, 0.42), (0.98, 0.62), (0.80, 0.66)], shade(c, 0.8), 0.07),
            S([(0.14, 0.30), (0.86, 0.30), (0.76, 0.86), (0.24, 0.86)], c, shade(c, 0.5)),
            S(ell(0.5, 0.30, 0.36, 0.07), (96, 58, 34), None)]


def _book(c, ctx):
    return [S(rect(0.0, 0.0, 1.0, 0.30), c, shade(c, 0.55)),
            S(rect(0.04, 0.26, 0.98, 0.34), (248, 246, 238), shade((248, 246, 238), 0.6)),
            L([(0.14, 0.10), (0.62, 0.10)], shade(c, 1.45), 0.025), L([(0.14, 0.19), (0.46, 0.19)], shade(c, 1.45), 0.025)]


def _glasses(c, ctx):
    """Kacamata: dua lensa + jembatan + tangkai."""
    lens = (206, 232, 246)
    return [S(ell(0.26, 0.50, 0.24, 0.34, 40), lens, c), S(ell(0.74, 0.50, 0.24, 0.34, 40), lens, c),
            L([(0.50, 0.44), (0.50, 0.56)], c, 0.06),
            L([(0.02, 0.40), (0.02, 0.62)], c, 0.05), L([(0.98, 0.40), (0.98, 0.62)], c, 0.05),
            S(ell(0.20, 0.40, 0.07, 0.10, 20), (255, 255, 255), None)]


def _shop(c, ctx):
    """Toko: bangunan + kanopi bergaris + pintu kaca + papan nama."""
    awn = shade(c, 0.75)
    out = [S(rect(0.06, 0.30, 0.94, 1.00), shade(c, 1.25), shade(c, 0.6)),
           S(rect(0.10, 0.34, 0.90, 0.52), (150, 200, 240), shade(c, 0.6)),
           S(rect(0.30, 0.62, 0.70, 1.00), (176, 214, 240), shade(c, 0.6)),
           S(rect(0.06, 0.20, 0.94, 0.32), shade(c, 0.55), shade(c, 0.4))]
    for i in range(6):
        x0 = 0.06 + i * 0.147
        out.append(S([(x0, 0.32), (x0 + 0.147, 0.32), (x0 + 0.147, 0.44), (x0, 0.44)],
                     c if i % 2 == 0 else (246, 246, 250), shade(c, 0.5)))
    out.append(S([(0.02, 0.44), (0.98, 0.44), (0.98, 0.50), (0.02, 0.50)], awn, shade(c, 0.5)))
    return out


def _window(c, ctx):
    """Etalase/vitrin kaca dengan barang di dalamnya."""
    out = [S(rect(0.04, 0.04, 0.96, 0.96), (196, 226, 244), shade(c, 0.55)),
           S(rect(0.10, 0.10, 0.90, 0.90), (222, 240, 250), None),
           S(rect(0.10, 0.62, 0.90, 0.66), shade(c, 0.8), None)]
    for i, x in enumerate((0.22, 0.46, 0.70)):
        out.append(S(ell(x, 0.50, 0.09, 0.10, 24), shade(c, 0.9 + 0.1 * i), shade(c, 0.6)))
    out.append(L([(0.16, 0.14), (0.34, 0.34)], (255, 255, 255), 0.03))
    return out


def _money(c, ctx):
    """Uang/koin: tumpukan koin + lembar uang."""
    out = [S(rect(0.06, 0.30, 0.94, 0.72), shade(c, 1.15), shade(c, 0.6)),
           S(rect(0.14, 0.38, 0.86, 0.64), shade(c, 0.85), None)]
    for i in range(3):
        y = 0.78 - i * 0.10
        out.append(S(ell(0.50, y, 0.30, 0.09, 32), c, shade(c, 0.55)))
    return out


def _box(c, ctx):
    """Kardus/paket belanja online."""
    return [S(rect(0.10, 0.30, 0.90, 1.00), c, shade(c, 0.55)),
            S(rect(0.10, 0.30, 0.90, 0.42), shade(c, 1.15), shade(c, 0.55)),
            S(rect(0.44, 0.30, 0.56, 1.00), shade(c, 0.85), None),
            L([(0.10, 0.42), (0.90, 0.42)], shade(c, 0.5), 0.02)]


def _phone(c, ctx):
    """Ponsel/layar belanja online."""
    return [S(rect(0.22, 0.02, 0.78, 0.98), (48, 52, 64), shade((48, 52, 64), 1.5)),
            S(rect(0.27, 0.08, 0.73, 0.90), (150, 200, 240), None, emit=True),
            S(rect(0.32, 0.16, 0.68, 0.24), (255, 255, 255), None, emit=True),
            S(rect(0.32, 0.30, 0.58, 0.36), (255, 255, 255), None, emit=True),
            S(rect(0.32, 0.42, 0.64, 0.48), (255, 255, 255), None, emit=True),
            S(rect(0.32, 0.56, 0.68, 0.66), c, None)]


def _gear(c, ctx):
    """Roda gigi = keahlian/keterampilan."""
    out = []
    for i in range(8):
        a = 2 * math.pi * i / 8
        out.append(S([(0.5 + 0.30 * math.cos(a - 0.22), 0.5 + 0.30 * math.sin(a - 0.22)),
                      (0.5 + 0.48 * math.cos(a - 0.10), 0.5 + 0.48 * math.sin(a - 0.10)),
                      (0.5 + 0.48 * math.cos(a + 0.10), 0.5 + 0.48 * math.sin(a + 0.10)),
                      (0.5 + 0.30 * math.cos(a + 0.22), 0.5 + 0.30 * math.sin(a + 0.22))], c, shade(c, 0.6)))
    out.append(S(ell(0.5, 0.5, 0.30, 0.30, 40), c, shade(c, 0.6)))
    out.append(S(ell(0.5, 0.5, 0.12, 0.12, 24), shade(c, 0.55), None))
    return out


def _heart(c, ctx):
    """Hati = layanan/kepercayaan/peduli."""
    pts = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((0.5 + x / 38.0, 0.46 - y / 38.0))
    return [S(pts, c, shade(c, 0.6))]


PERSON_VARIANTS = ("man", "woman", "child", "soldier", "farmer", "merchant", "worker", "elder")
SKIN_TONES = {"light": (244, 208, 176), "tan": (226, 176, 130), "brown": (176, 122, 84), "dark": (118, 80, 56)}
# warna baju bawaan per varian (dipakai bila AI tidak memberi `color`)
_VARIANT_COLOR = {"soldier": (88, 102, 64), "farmer": (168, 128, 78), "merchant": (206, 92, 72), "worker": (70, 96, 150),
                  "elder": (124, 110, 150), "woman": (214, 96, 130), "child": (240, 170, 60)}


def _dome(cx, cy, rx, ry, n=14):
    """Setengah elips bagian atas (topi/helm): dari kiri-bawah naik ke atas lalu turun ke kanan-bawah."""
    return [(cx + rx * math.cos(math.pi + math.pi * i / n), cy + ry * math.sin(math.pi + math.pi * i / n)) for i in range(n + 1)]


def _person(c, ctx):
    """Tokoh manusia. ctx: variant (man|woman|child|soldier|farmer|merchant|worker|elder), skin, hair (warna)."""
    v = ctx.get("variant") if ctx.get("variant") in PERSON_VARIANTS else "man"
    skin = tuple(ctx.get("skin") or SKIN_TONES["light"])
    hair = tuple(ctx.get("hair") or ((232, 232, 238) if v == "elder" else (62, 42, 32)))
    pants, shoes = (52, 62, 92), (40, 40, 48)
    if v == "soldier":
        pants, shoes = (72, 84, 54), (30, 30, 34)
    elif v == "farmer":
        pants = (96, 78, 52)
    elif v == "merchant":
        pants = (60, 56, 64)
    elif v == "worker":
        pants = (46, 60, 100)
    elif v == "elder":
        pants = (84, 80, 92)
    elif v == "woman":
        pants = skin                                   # kaki tampak di bawah rok
    out = []
    if v == "woman":                                   # rambut panjang di belakang bahu
        out.append(S(ell(0.5, 0.30, 0.25, 0.30), hair, None))
    else:
        out.append(S(ell(0.5, 0.14, 0.20, 0.17), hair, None))
    out += [S(rect(0.45, 0.36, 0.55, 0.46), skin, None),
            S(rect(0.30, 1.30, 0.48, 2.22), pants, shade(pants, 0.5)), S(rect(0.52, 1.30, 0.70, 2.22), pants, shade(pants, 0.5)),
            S(rect(0.26, 2.18, 0.48, 2.30), shoes, None), S(rect(0.52, 2.18, 0.74, 2.30), shoes, None)]
    if v == "woman":
        out.append(S([(0.26, 1.24), (0.74, 1.24), (0.86, 1.92), (0.14, 1.92)], shade(c, 0.88), shade(c, 0.5)))
    out += [S([(0.28, 0.42), (0.72, 0.42), (0.76, 1.32), (0.24, 1.32)], c, shade(c, 0.55)),
            S([(0.20, 0.46), (0.30, 0.44), (0.30, 1.20), (0.18, 1.18)], shade(c, 0.85), shade(c, 0.5)),
            S([(0.80, 0.46), (0.70, 0.44), (0.70, 1.20), (0.82, 1.18)], shade(c, 0.85), shade(c, 0.5)),
            S(ell(0.24, 1.24, 0.06, 0.06, 16), skin, None), S(ell(0.76, 1.24, 0.06, 0.06, 16), skin, None),
            S(ell(0.5, 0.23, 0.17, 0.19), skin, shade(skin, 0.6)),
            S(ell(0.43, 0.22, 0.012, 0.018, 10), (50, 40, 40), None), S(ell(0.57, 0.22, 0.012, 0.018, 10), (50, 40, 40), None)]
    if v == "soldier":
        helm = (82, 96, 62)
        out += [S(_dome(0.5, 0.17, 0.25, 0.17), helm, shade(helm, 0.5)), S(rect(0.23, 0.15, 0.77, 0.19), shade(helm, 0.8), None),
                S(rect(0.25, 1.20, 0.75, 1.28), (60, 44, 30), None), S(rect(0.55, 0.62, 0.66, 0.74), shade(c, 0.8), shade(c, 0.5)),
                L([(0.30, 0.46), (0.70, 1.26)], (60, 44, 30), 0.03),
                L([(0.90, 1.30), (0.95, 0.28)], (46, 42, 40), 0.035)]            # senapan
    elif v == "farmer":
        straw = (226, 196, 110)
        out += [S(ell(0.5, 0.09, 0.34, 0.045), straw, shade(straw, 0.6)),
                S([(0.27, 0.09), (0.5, -0.03), (0.73, 0.09)], shade(straw, 1.08), shade(straw, 0.6)),   # caping
                L([(0.90, 0.40), (0.92, 2.24)], (120, 86, 52), 0.03)]            # tongkat/cangkul
    elif v == "merchant":
        out += [S([(0.33, 0.52), (0.67, 0.52), (0.70, 1.32), (0.30, 1.32)], (246, 246, 250), (190, 190, 200)),   # celemek
                S([(0.30, 0.12), (0.34, 0.02), (0.66, 0.02), (0.70, 0.12)], (206, 74, 64), shade((206, 74, 64), 0.5))]
    elif v == "worker":
        hat = (246, 200, 50)
        out += [S([(0.30, 0.44), (0.70, 0.44), (0.74, 1.30), (0.26, 1.30)], (240, 132, 40), shade((240, 132, 40), 0.55)),   # rompi
                S(rect(0.30, 0.86, 0.70, 0.92), (236, 236, 224), None),
                S(_dome(0.5, 0.15, 0.24, 0.17), hat, shade(hat, 0.5)), S(rect(0.22, 0.13, 0.78, 0.17), shade(hat, 0.85), None)]
    elif v == "elder":
        out += [S([(0.36, 0.30), (0.64, 0.30), (0.5, 0.50)], (236, 236, 240), shade((236, 236, 240), 0.6)),     # jenggot
                L([(0.89, 1.20), (0.89, 2.26)], (110, 78, 48), 0.03), L([(0.89, 1.20), (0.95, 1.14)], (110, 78, 48), 0.03)]   # tongkat
    return out


# layer: sky | far | water | mid | desk | prop; w = lebar normal (rasio lebar layar); A = tinggi/lebar;
# anchor: titik tambat; effect = efek area bawaan saat kalimat membahas elemen ini (None = tanpa efek).
ELEMENTS = {
    "sun":      dict(layer="sky", w=0.20, A=1.00, anchor="center", effect="pulse", main=(255, 208, 82), build=_sun),
    "moon":     dict(layer="sky", w=0.16, A=1.00, anchor="center", effect="pulse", main=(238, 238, 214), build=_moon),
    "cloud":    dict(layer="sky", w=0.34, A=0.55, anchor="center", effect=None, main=(252, 252, 255), build=_cloud),
    "stars":    dict(layer="sky", w=0.90, A=0.32, anchor="center", effect="sparkle", main=(255, 244, 200), build=_stars),
    "bird":     dict(layer="sky", w=0.14, A=0.45, anchor="center", effect=None, main=(60, 60, 80), build=_bird),
    "mountain": dict(layer="far", w=0.75, A=0.62, anchor="bottom", effect="zoom", main=(112, 126, 158), build=_mountain),
    "hill":     dict(layer="far", w=0.95, A=0.30, anchor="bottom", effect=None, main=(84, 152, 92), build=_hill),
    "skyline":  dict(layer="far", w=0.95, A=0.46, anchor="bottom", effect="zoom", main=(76, 88, 120), build=_skyline),
    "water":    dict(layer="water", w=0.92, A=0.30, anchor="top", effect="ripple", main=(66, 142, 206), build=_water),
    "tree":     dict(layer="mid", w=0.26, A=1.30, anchor="bottom", effect="sway", main=(70, 160, 86), build=_tree),
    "pine":     dict(layer="mid", w=0.20, A=1.60, anchor="bottom", effect="sway", main=(38, 112, 78), build=_pine),
    "house":    dict(layer="mid", w=0.34, A=0.86, anchor="bottom", effect="zoom", main=(238, 212, 170), build=_house),
    "building": dict(layer="mid", w=0.24, A=2.00, anchor="bottom", effect="zoom", main=(120, 138, 170), build=_building),
    "lamp":     dict(layer="mid", w=0.10, A=2.60, anchor="bottom", effect="pulse", main=(60, 64, 78), build=_lamp,
                     fx=(0.0, 0.0, 1.0, 0.18)),
    "flower":   dict(layer="mid", w=0.22, A=0.90, anchor="bottom", effect="sway", main=(236, 90, 130), build=_flower),
    "car":      dict(layer="mid", w=0.34, A=0.50, anchor="bottom", effect="zoom", main=(206, 64, 64), build=_car),
    "boat":     dict(layer="mid", w=0.28, A=0.90, anchor="bottom", effect="sway", main=(150, 98, 60), build=_boat),
    "campfire": dict(layer="mid", w=0.18, A=0.95, anchor="bottom", effect="fire", main=(255, 150, 40), build=_campfire),
    "person":   dict(layer="mid", w=0.24, A=2.30, anchor="bottom", effect=None, main=(70, 110, 200), build=_person),
    "desk":     dict(layer="desk", w=0.96, A=0.26, anchor="bottom", effect=None, main=(150, 100, 66), build=_desk),
    "laptop":   dict(layer="prop", w=0.34, A=0.65, anchor="bottom", effect="zoom", main=(196, 200, 210), build=_laptop),
    "cup":      dict(layer="prop", w=0.14, A=0.95, anchor="bottom", effect="steam", main=(250, 250, 250), build=_cup),
    "book":     dict(layer="prop", w=0.22, A=0.34, anchor="bottom", effect="zoom", main=(60, 110, 190), build=_book),
    "glasses":  dict(layer="prop", w=0.30, A=0.42, anchor="bottom", effect="zoom", main=(58, 62, 74), build=_glasses),
    "shop":     dict(layer="mid", w=0.46, A=0.90, anchor="bottom", effect="zoom", main=(226, 176, 120), build=_shop),
    "window":   dict(layer="prop", w=0.30, A=0.80, anchor="bottom", effect="zoom", main=(120, 170, 210), build=_window),
    "money":    dict(layer="prop", w=0.26, A=0.60, anchor="bottom", effect="pulse", main=(232, 190, 70), build=_money),
    "box":      dict(layer="prop", w=0.26, A=0.70, anchor="bottom", effect="zoom", main=(196, 150, 100), build=_box),
    "phone":    dict(layer="prop", w=0.20, A=1.70, anchor="bottom", effect="pulse", main=(70, 130, 210), build=_phone),
    "gear":     dict(layer="prop", w=0.22, A=1.00, anchor="bottom", effect="pulse", main=(150, 158, 172), build=_gear),
    "heart":    dict(layer="prop", w=0.20, A=0.90, anchor="bottom", effect="pulse", main=(226, 84, 110), build=_heart),
    # aset dinamis: bentuk digambar sendiri oleh AI (field `shapes`), bukan dari pustaka di atas
    "custom":   dict(layer="mid", w=0.26, A=1.00, anchor="bottom", effect="zoom", main=(150, 160, 180), build=None),
}
ELEMENT_HELP = {   # deskripsi singkat untuk prompt AI
    "sun": "matahari", "moon": "bulan sabit", "cloud": "awan", "stars": "taburan bintang", "bird": "burung terbang",
    "mountain": "gunung bersalju", "hill": "bukit hijau", "skyline": "deretan gedung jauh (kota)",
    "water": "laut/danau/sungai/kolam", "tree": "pohon rindang", "pine": "pohon pinus/cemara", "house": "rumah",
    "building": "gedung tinggi", "lamp": "lampu jalan", "flower": "bunga", "car": "mobil", "boat": "perahu layar",
    "campfire": "api unggun", "person": "orang/tokoh (pilih `variant` sesuai peran: man, woman, child, soldier, farmer, merchant, worker, elder)", "desk": "meja", "laptop": "laptop",
    "cup": "cangkir kopi/teh", "book": "buku",
    "glasses": "kacamata (lensa, optik, mata, penglihatan)", "shop": "toko/ruko/kios/warung (bangunan usaha)",
    "window": "etalase/vitrin kaca pajangan toko", "money": "uang/koin/harga/penghasilan",
    "box": "kardus/paket belanja online", "phone": "ponsel/HP/toko online/aplikasi",
    "gear": "roda gigi (keahlian, keterampilan, kerja teknis)", "heart": "hati (layanan, kepercayaan, peduli)",
    "custom": "objek buatan sendiri lewat field `shapes` (dipakai bila objek cerita tidak ada di daftar ini)",
}
SYNONYMS = {
    "coffee": "cup", "mug": "cup", "tea": "cup", "computer": "laptop", "pc": "laptop", "notebook": "laptop",
    "city": "skyline", "cityscape": "skyline", "tower": "building", "skyscraper": "building", "forest": "tree",
    "palm": "tree", "cabin": "house", "home": "house", "village": "house", "sea": "water", "ocean": "water",
    "lake": "water", "river": "water", "pond": "water", "ship": "boat", "fire": "campfire", "bonfire": "campfire",
    "streetlamp": "lamp", "light": "lamp", "star": "stars", "man": "person", "woman": "person", "boy": "person",
    "girl": "person", "people": "person", "human": "person", "table": "desk", "bush": "flower", "garden": "flower",
    "hills": "hill", "mountains": "mountain", "clouds": "cloud", "birds": "bird", "sunrise": "sun", "sunset": "sun",
    "eyeglasses": "glasses", "spectacles": "glasses", "goggles": "glasses", "lens": "glasses", "optic": "glasses",
    "store": "shop", "shopfront": "shop", "market": "shop", "kiosk": "shop", "stall": "shop", "retail": "shop",
    "showcase": "window", "display": "window", "vitrine": "window", "glass": "window",
    "coin": "money", "coins": "money", "cash": "money", "price": "money", "payment": "money",
    "package": "box", "parcel": "box", "carton": "box", "delivery": "box",
    "smartphone": "phone", "mobile": "phone", "cellphone": "phone", "app": "phone", "ecommerce": "phone",
    "skill": "gear", "skills": "gear", "expertise": "gear", "craft": "gear", "tool": "gear",
    "love": "heart", "care": "heart", "trust": "heart", "service": "heart",
}


# ---------------------------------------------------------------- spesifikasi (AI atau kata kunci)
def _coord(v, lo, hi):
    """Koordinat 0..1 dari AI (boleh 0-1000 atau persen); None bila tidak ada/tidak masuk akal."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f > 1.5:                      # AI kadang memberi skala 0-1000 atau persen
        f = f / 1000.0 if f > 100 else f / 100.0
    return max(lo, min(hi, f))


def _scale(v):
    """Pengali ukuran elemen dari AI (0.3..2.0); None = ukuran normal."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return max(0.3, min(2.0, f))


MAX_CUSTOM_SHAPES = 24       # batas bentuk per elemen buatan AI
MAX_CUSTOM_PTS = 512         # batas teknis titik per bentuk (termasuk hasil haluskan; AI diminta <= 40 titik)


def _smooth(pts, closed=True, n=6):
    """Haluskan poligon (Chaikin) -> kurva lembut tanpa sudut tajam."""
    for _ in range(n):
        if len(pts) < 3:
            break
        seq = list(pts) + ([pts[0]] if closed else [])
        out = []
        for a, b in zip(seq, seq[1:]):
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


def _shape_unit(raw):
    """Satuan koordinat satu elemen buatan AI: 1 (0..1), 100 (persen), atau 1000 (0..1000).

    Ditentukan dari nilai terbesar SEMUA titik, bukan per angka. Jika per angka, titik (500, 20) pada skala
    0..1000 terbaca x=0.5 tetapi y=0.2 (dibagi 100), sehingga bentuk rusak."""
    m = 0.0
    for sh in raw[:MAX_CUSTOM_SHAPES]:
        if not isinstance(sh, dict):
            continue
        pts = sh.get("pts")
        for q in (pts if isinstance(pts, list) else [])[:MAX_CUSTOM_PTS]:
            if isinstance(q, (list, tuple)) and len(q) >= 2:
                for v in q[:2]:
                    try:
                        f = abs(float(v))
                    except (TypeError, ValueError):
                        continue
                    if math.isfinite(f):
                        m = max(m, f)
    return 1000.0 if m > 100 else (100.0 if m > 1.5 else 1.0)


def _custom_shapes(raw):
    """Bentuk buatan AI -> daftar bentuk scene2d (koordinat lokal 0..1). None bila tidak valid.

    Tiap bentuk: {"pts": [[x, y], ...], "fill": "#rrggbb"|null, "outline": "#rrggbb"|null,
                  "line": "#rrggbb"|null, "lw": 0.02, "curve": false}
    """
    if not isinstance(raw, list):
        return None, None
    out = []
    unit = _shape_unit(raw)
    for sh in raw[:MAX_CUSTOM_SHAPES]:
        if not isinstance(sh, dict):
            continue
        pts = []
        raw_pts = sh.get("pts")
        for q in (raw_pts if isinstance(raw_pts, list) else [])[:MAX_CUSTOM_PTS]:
            if isinstance(q, (list, tuple)) and len(q) >= 2:
                try:
                    x, y = float(q[0]) / unit, float(q[1]) / unit
                except (TypeError, ValueError):
                    continue
                if math.isfinite(x) and math.isfinite(y):
                    pts.append((max(-0.5, min(1.5, x)), max(-0.5, min(1.5, y))))
        if len(pts) < 2:
            continue
        fill, outline, line = parse_color(sh.get("fill")), parse_color(sh.get("outline")), parse_color(sh.get("line"))
        if fill is None and line is None:
            continue
        if sh.get("curve") and len(pts) >= 3:
            # iterasi Chaikin dibatasi agar hasil <= MAX_CUSTOM_PTS; kalau tidak, normalisasi ulang (cache,
            # Scene2D) memotong titiknya dan bentuk halus berubah jadi sabit
            n_it = max(1, min(6, int(math.log2(MAX_CUSTOM_PTS / (2.0 * len(pts)))) + 1))
            pts = _smooth(pts, closed=fill is not None, n=n_it)
        try:
            lw = max(0.004, min(0.12, float(sh.get("lw") or 0.02)))
        except (TypeError, ValueError):
            lw = 0.02
        if line is not None:
            out.append(L(pts, line, lw))
        else:
            out.append(S(pts, fill, outline))
    return _fit_shapes(out) if out else (None, None)


ASPECT_MIN, ASPECT_MAX = 0.35, 2.4


def _fit_shapes(shapes):
    """Skala + geser bentuk buatan AI agar mengisi kotak elemen dan menapak di dasar -> (bentuk, rasio tinggi/lebar kotak).

    Kotak elemen mengikuti rasio bentuk (figur berdiri = kotak tinggi), jadi tokoh buatan AI tidak lagi menciut
    di kotak persegi. Rumusnya idempoten: dipaskan ulang (cache, normalisasi berulang) hasilnya tidak bergeser."""
    xs, ys = [], []
    for sh in shapes:
        for q in sh["pts"]:
            xs.append(q[0])
            ys.append(q[1])
    if not xs:
        return shapes, 1.0
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bw, bh = max(1e-6, x1 - x0), max(1e-6, y1 - y0)
    rc = max(ASPECT_MIN, min(ASPECT_MAX, bh / bw))
    aspect = rc * 0.96 + 0.04                    # kotak = bentuk + margin 0.02 atas/bawah
    sc = min(0.96 / bw, 0.96 * rc / bh)
    if sc < 0.02:
        return shapes, 1.0
    cx = (x0 + x1) / 2.0
    dx, dy = 0.5 - cx * sc, (aspect - 0.02) - y1 * sc   # tengah horizontal, dasar menapak
    out = []
    for sh in shapes:
        n = dict(sh)
        n["pts"] = [(q[0] * sc + dx, q[1] * sc + dy) for q in sh["pts"]]
        if sh.get("path") is not None:
            n["path"] = [(q[0] * sc + dx, q[1] * sc + dy) for q in sh["path"]]
        n["lw"] = max(0.004, min(0.12, float(sh.get("lw") or 0.0) * sc)) if sh.get("lw") else sh.get("lw", 0.0)
        out.append(n)
    return out, aspect


def _skin(v):
    """Warna kulit: nama (light|tan|brown|dark) atau warna hex/list -> (r, g, b); selain itu None."""
    if isinstance(v, str) and v.strip().lower() in SKIN_TONES:
        return SKIN_TONES[v.strip().lower()]
    return parse_color(v)



# ---------------------------------------------------------------- Makhluk hidup & bentuk cadangan
# Makhluk hidup (orang, hewan, tumbuhan) TIDAK boleh kena efek zoom-crop: bagian gambar yang dipotong lalu
# diperbesar membuat tubuhnya terpotong aneh. Hewan/orang juga tidak diberi goyang/riak (menekuk tubuh).
_BEING_WORDS = [
    "orang", "manusia", "tokoh", "pria", "wanita", "lelaki", "perempuan", "anak", "bocah", "bayi", "kakek", "nenek",
    "ibu", "ayah", "bapak", "gadis", "pemuda", "pemudi", "prajurit", "tentara", "petani", "nelayan", "pedagang",
    "penjual", "pekerja", "ninja", "astronaut", "raja", "ratu", "putri", "pangeran", "penyihir", "dokter", "guru",
    "murid", "siswa", "pelanggan", "pembeli", "karyawan", "person", "people", "man", "woman", "boy", "girl", "child",
    "kid", "king", "queen", "wizard", "knight", "pirate", "bajak laut", "pahlawan", "detektif", "koki", "pilot",
    "hewan", "binatang", "satwa", "kucing", "anjing", "kelinci", "kuda", "sapi", "kerbau", "kambing", "domba",
    "babi", "ayam", "bebek", "angsa", "burung", "elang", "camar", "merpati", "gagak", "kupu", "kupu-kupu", "lebah",
    "semut", "laba-laba", "ikan", "hiu", "paus", "lumba", "penyu", "kura", "kodok", "katak", "ular", "buaya",
    "kadal", "tikus", "kera", "monyet", "gorila", "harimau", "singa", "macan", "serigala", "rubah", "beruang",
    "gajah", "jerapah", "zebra", "badak", "rusa", "panda", "koala", "kanguru", "unta", "pinguin", "bebek",
    "naga", "dinosaurus", "udang", "kepiting", "cumi", "gurita", "cat", "dog", "rabbit", "horse", "cow", "goat",
    "sheep", "pig", "chicken", "duck", "bird", "eagle", "fish", "shark", "whale", "turtle", "frog", "snake",
    "crocodile", "mouse", "monkey", "tiger", "lion", "wolf", "fox", "bear", "elephant", "giraffe", "deer",
    "dragon", "animal", "bug", "insect", "butterfly", "bee", "ant", "spider",
]
_PLANT_WORDS = [
    "pohon", "tanaman", "bunga", "mawar", "rumput", "daun", "semak", "pinus", "cemara", "kaktus", "padi",
    "tree", "plant", "flower", "grass", "bush", "cactus", "palm",
]
_ANIMAL_WORDS = _BEING_WORDS[_BEING_WORDS.index("hewan"):]


def living_kind(text):
    """'being' (orang/hewan), 'plant' (tumbuhan), atau None bila teks bukan makhluk hidup."""
    t = str(text or "").lower().strip()
    if not t:
        return None
    if any(_has_word(t, w) for w in _BEING_WORDS):
        return "being"
    if any(_has_word(t, w) for w in _PLANT_WORDS):
        return "plant"
    return None


def is_animal(text):
    t = str(text or "").lower().strip()
    return bool(t) and any(_has_word(t, w) for w in _ANIMAL_WORDS)


def zoom_blocked(label, effect, living=False):
    """True bila efek area `effect` tidak boleh dipakai pada objek `label` (makhluk hidup).

    zoom (potong + perbesar) dilarang untuk semua makhluk hidup; goyang/riak/denyut/kerlip/berkibar/getar/glitch/kilau/
    berkedip/api/bara/kilat juga dilarang untuk orang dan hewan (tubuh ikut melengkung atau tertimpa efek). Tumbuhan boleh goyang."""
    kind = living_kind(label) or ("being" if living else None)
    if kind is None:
        return False
    if effect == "zoom":
        return True
    return kind == "being" and effect in ("sway", "ripple", "pulse", "sparkle", "flutter", "shake", "glitch",
                                          "blink", "shine", "fire", "embers", "lightning")


def _oval(cx, cy, rx, ry, n=22):
    return [[cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)] for i in range(n)]


def _hx(c):
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, v))) for v in c)


_QUAD = {   # preset hewan berkaki empat: warna badan, perut, telinga, ekor, leher, tanduk
    "cat":    dict(body=(214, 160, 96), belly=(240, 214, 176), ear="point", tail="up", neck=0.0, horn=False, long=0.0),
    "dog":    dict(body=(176, 126, 80), belly=(226, 196, 160), ear="floppy", tail="up", neck=0.0, horn=False, long=0.05),
    "cow":    dict(body=(236, 236, 232), belly=(250, 244, 236), ear="side", tail="down", neck=0.02, horn=True, long=0.12),
    "horse":  dict(body=(150, 98, 60), belly=(176, 124, 84), ear="point", tail="down", neck=0.16, horn=False, long=0.10),
    "goat":   dict(body=(232, 226, 214), belly=(246, 240, 230), ear="side", tail="up", neck=0.04, horn=True, long=0.02),
    "sheep":  dict(body=(246, 244, 238), belly=(236, 232, 224), ear="side", tail="down", neck=0.0, horn=False, long=0.04),
    "pig":    dict(body=(244, 178, 180), belly=(250, 200, 200), ear="point", tail="up", neck=0.0, horn=False, long=0.04),
    "rabbit": dict(body=(232, 226, 220), belly=(250, 246, 240), ear="long", tail="up", neck=0.0, horn=False, long=0.0),
    "lion":   dict(body=(220, 168, 80), belly=(236, 200, 130), ear="point", tail="down", neck=0.0, horn=False, long=0.08),
    "tiger":  dict(body=(236, 150, 60), belly=(250, 226, 190), ear="point", tail="down", neck=0.0, horn=False, long=0.08),
    "deer":   dict(body=(176, 124, 78), belly=(226, 196, 160), ear="side", tail="up", neck=0.14, horn=True, long=0.04),
}
_QUAD_WORDS = [
    ("cat", ["kucing", "cat", "meong"]), ("dog", ["anjing", "dog", "puppy", "serigala", "rubah", "wolf", "fox"]),
    ("cow", ["sapi", "kerbau", "cow"]), ("horse", ["kuda", "horse", "zebra", "unta", "jerapah", "giraffe"]),
    ("goat", ["kambing", "goat"]), ("sheep", ["domba", "sheep", "biri"]), ("pig", ["babi", "pig"]),
    ("rabbit", ["kelinci", "rabbit", "tikus", "mouse"]), ("lion", ["singa", "lion", "beruang", "bear", "gajah", "elephant"]),
    ("tiger", ["harimau", "macan", "tiger"]), ("deer", ["rusa", "deer"]),
]


def _fig_quadruped(k):
    P = _QUAD[k]
    body, belly = _hx(P["body"]), _hx(P["belly"])
    dark = _hx(shade(P["body"], 0.80))
    nk = P["neck"]
    bx1 = 0.74 + P["long"]
    hx, hy = bx1 + 0.08 + nk * 0.4, 0.30 - nk
    sh = []
    tail_pts = [[0.10, 0.40], [0.03, 0.30], [0.05, 0.14]] if P["tail"] == "up" else [[0.10, 0.42], [0.04, 0.58], [0.06, 0.78]]
    sh.append({"pts": tail_pts, "line": dark, "lw": 0.045})
    for x0 in (0.16, 0.28, bx1 - 0.22, bx1 - 0.10):                      # empat kaki
        sh.append({"pts": [[x0, 0.60], [x0 + 0.10, 0.60], [x0 + 0.09, 0.97], [x0 - 0.01, 0.97]], "fill": dark})
    sh.append({"pts": [[0.10, 0.42], [0.40, 0.33], [bx1 - 0.02, 0.38], [bx1 + 0.04, 0.54], [bx1 - 0.08, 0.70],
                       [0.30, 0.72], [0.10, 0.62]], "fill": body, "outline": dark, "curve": True})
    sh.append({"pts": [[0.22, 0.60], [0.50, 0.66], [bx1 - 0.12, 0.62], [bx1 - 0.14, 0.71], [0.30, 0.73]],
               "fill": belly, "curve": True})
    if nk > 0:                                                              # leher panjang (kuda, rusa)
        sh.append({"pts": [[bx1 - 0.10, 0.40], [bx1 + 0.04, 0.36], [hx + 0.02, hy + 0.05], [hx - 0.08, hy + 0.13]],
                    "fill": body, "curve": True})
    sh.append({"pts": _oval(hx, hy + 0.04, 0.115 + nk * 0.2, 0.10), "fill": body, "outline": dark, "curve": True})
    sh.append({"pts": _oval(hx + 0.09, hy + 0.08, 0.06, 0.045), "fill": belly, "curve": True})   # moncong
    sh.append({"pts": _oval(hx + 0.13, hy + 0.065, 0.014, 0.012, 8), "fill": "#2a2a2a"})          # hidung
    sh.append({"pts": _oval(hx + 0.02, hy + 0.0, 0.015, 0.018, 8), "fill": "#1c1c24"})            # mata
    e = P["ear"]
    if e == "point":
        sh.append({"pts": [[hx - 0.09, hy - 0.04], [hx - 0.07, hy - 0.20], [hx + 0.02, hy - 0.07]], "fill": body, "outline": dark})
        sh.append({"pts": [[hx + 0.01, hy - 0.07], [hx + 0.06, hy - 0.19], [hx + 0.10, hy - 0.04]], "fill": body, "outline": dark})
    elif e == "floppy":
        sh.append({"pts": [[hx - 0.10, hy - 0.04], [hx - 0.04, hy - 0.06], [hx - 0.02, hy + 0.12], [hx - 0.12, hy + 0.10]], "fill": dark, "curve": True})
    elif e == "side":
        sh.append({"pts": [[hx - 0.10, hy - 0.01], [hx - 0.20, hy - 0.04], [hx - 0.09, hy + 0.05]], "fill": body, "outline": dark})
    elif e == "long":
        sh.append({"pts": [[hx - 0.06, hy - 0.06], [hx - 0.09, hy - 0.30], [hx - 0.01, hy - 0.08]], "fill": body, "outline": dark, "curve": True})
        sh.append({"pts": [[hx + 0.01, hy - 0.08], [hx + 0.03, hy - 0.31], [hx + 0.08, hy - 0.05]], "fill": body, "outline": dark, "curve": True})
    if P["horn"]:
        sh.append({"pts": [[hx - 0.04, hy - 0.08], [hx - 0.08, hy - 0.20], [hx - 0.01, hy - 0.09]], "fill": "#f1ead6", "outline": "#b8ad8c"})
        sh.append({"pts": [[hx + 0.03, hy - 0.09], [hx + 0.08, hy - 0.21], [hx + 0.08, hy - 0.07]], "fill": "#f1ead6", "outline": "#b8ad8c"})
    return sh


def _fig_fish():
    return [
        {"pts": [[0.0, 0.18], [0.26, 0.50], [0.0, 0.82]], "fill": "#e8803a", "outline": "#b85a22"},
        {"pts": _oval(0.56, 0.50, 0.38, 0.28), "fill": "#f2a24a", "outline": "#b85a22", "curve": True},
        {"pts": [[0.46, 0.24], [0.62, 0.02], [0.72, 0.28]], "fill": "#e8803a", "outline": "#b85a22"},
        {"pts": [[0.50, 0.74], [0.60, 0.92], [0.68, 0.72]], "fill": "#e8803a", "outline": "#b85a22"},
        {"pts": [[0.58, 0.30], [0.60, 0.70]], "line": "#c8682c", "lw": 0.02},
        {"pts": _oval(0.80, 0.44, 0.045, 0.05, 10), "fill": "#ffffff"},
        {"pts": _oval(0.815, 0.44, 0.022, 0.026, 8), "fill": "#1c1c24"},
        {"pts": [[0.88, 0.60], [0.93, 0.62]], "line": "#b85a22", "lw": 0.02},
    ]


def fallback_figure(name):
    """Bentuk cadangan bawaan (tanpa AI) untuk hewan umum -> daftar bentuk mentah (pts 0..1), atau None."""
    t = str(name or "").lower()
    if any(_has_word(t, w) for w in ("ikan", "fish", "hiu", "paus", "lumba", "shark", "whale")):
        return _fig_fish()
    for k, words in _QUAD_WORDS:
        if any(_has_word(t, w) for w in words):
            return _fig_quadruped(k)
    return None


def normalize_spec(spec, nsent):
    """Rapikan spesifikasi dari AI: palet dikenal, jenis dikenal (sinonim dipetakan), kalimat dijepit, maks 14."""
    if not isinstance(spec, dict):
        return {"palette": DEFAULT_PALETTE, "elements": []}
    pal = str(spec.get("palette") or "").strip().lower().replace(" ", "_")
    pal = pal if pal in PALETTES else DEFAULT_PALETTE
    out, seen = [], {}
    for el in spec.get("elements") or []:
        if not isinstance(el, dict):
            continue
        t = str(el.get("type") or "").strip().lower().replace(" ", "")
        t = SYNONYMS.get(t, t)
        shapes, aspect = _custom_shapes(el.get("shapes")) if (t not in ELEMENTS or t == "custom") else (None, None)
        if t not in ELEMENTS:
            if shapes is None:               # jenis tak dikenal & tanpa bentuk buatan AI -> buang
                continue
            t = "custom"
        elif t == "custom" and shapes is None:   # custom tanpa bentuk valid: tidak ada yang bisa digambar -> buang
            continue
        raw_name = str(el.get("name") or el.get("label") or (el.get("type") if t == "custom" else "") or "").strip()[:40]
        living = bool(el.get("living")) or t in ("person", "bird") or living_kind(raw_name) == "being"
        if t == "custom" and living and shapes is not None and len(shapes) < 4:
            continue                         # figur hidup hanya 1-3 bentuk = kotak/lingkaran polos, tidak mewakili objeknya
        seen[t] = seen.get(t, 0) + 1
        if seen[t] > (6 if t == "custom" else 3):   # maks 3 elemen sejenis (custom: objek berbeda, maks 6)
            continue
        try:
            sent = int(el.get("sentence", 0))
        except (TypeError, ValueError):
            sent = 0
        pos = el.get("pos")
        if isinstance(pos, str):
            pos = pos.strip().lower()
            pos = pos if pos in ("left", "center", "right") else None
        elif isinstance(pos, (int, float)):
            pos = max(0.08, min(0.92, float(pos)))
        else:
            pos = None
        size = str(el.get("size") or "").strip().lower()
        col = parse_color(el.get("color"))
        variant = str(el.get("variant") or "").strip().lower() if t == "person" else ""
        skin, hair = (_skin(el.get("skin")), parse_color(el.get("hair"))) if t == "person" else (None, None)
        out.append({"type": t, "variant": variant if variant in PERSON_VARIANTS else None,
                    "skin": list(skin) if skin else None, "hair": list(hair) if hair else None, "sentence": max(0, min(max(0, nsent - 1), sent)), "pos": pos,
                    "size": size if size in ("small", "medium", "large") else "medium",
                    "color": list(col) if col else None,
                    "x": _coord(el.get("x"), 0.05, 0.95), "y": _coord(el.get("y"), 0.04, 0.98),
                    "scale": _scale(el.get("scale")), "shapes": shapes,
                    "aspect": round(aspect, 4) if aspect else None,
                    "name": raw_name or None, "living": living})
        if len(out) >= MAX_ELEMENTS:
            break
    return {"palette": pal, "elements": out}


_VARIANT_WORDS = [   # (varian tokoh, kata kunci); urutan = prioritas (nenek -> elder sebelum woman)
    ("soldier", ["prajurit", "tentara", "serdadu", "pasukan", "pejuang", "laskar", "jenderal", "penjaga", "soldier", "army"]),
    ("farmer", ["petani", "nelayan", "penggembala", "farmer", "fisherman"]),
    ("merchant", ["penjual", "pedagang", "pemilik toko", "pemilik", "pelayan", "merchant", "seller"]),
    ("worker", ["pekerja", "buruh", "tukang", "kuli", "montir", "teknisi", "worker"]),
    ("elder", ["kakek", "nenek", "lansia", "tetua", "sesepuh", "elder"]),
    ("child", ["anak", "bocah", "murid", "siswa", "kanak", "child", "kid"]),
    ("woman", ["wanita", "perempuan", "gadis", "pemudi", "ibu", "putri", "ratu", "woman", "girl"]),
    ("man", ["pria", "lelaki", "pemuda", "ayah", "pengembara", "man", "boy"]),
]
_PERSON_GENERIC = ["orang", "seorang", "manusia", "person", "pelanggan", "pembeli", "karyawan"]


def _person_variants(text, words):
    """Varian tokoh yang disebut di teks: daftar varian; [None] = orang umum; [] = tidak ada tokoh."""
    found = [v for v, ws in _VARIANT_WORDS if any(_has_word(text, w) for w in ws)]
    if found:
        return found
    return [None] if any(_has_word(text, w) for w in words) else []


_KEYWORDS = [   # (jenis, kata kunci); dicocokkan di awal kata (mobilnya, pohon-pohon, dst. ikut cocok)
    ("sun", ["matahari", "mentari", "sun", "terik"]), ("moon", ["bulan", "purnama", "moon"]),
    ("stars", ["bintang", "star"]), ("cloud", ["awan", "cloud", "mendung"]), ("bird", ["burung", "bird", "elang", "camar"]),
    ("mountain", ["gunung", "mountain", "pegunungan", "puncak"]), ("hill", ["bukit", "hill", "lembah", "padang"]),
    ("skyline", ["kota", "city", "skyline", "metropolitan"]),
    ("tree", ["pohon", "tree", "hutan", "kebun"]), ("pine", ["pinus", "cemara", "pine", "hutan"]),
    ("house", ["rumah", "house", "gubuk", "pondok", "desa", "cottage", "villa"]),
    ("building", ["gedung", "building", "pencakar", "menara", "apartemen", "tower"]),
    ("lamp", ["lampu", "lamp", "lentera"]), ("flower", ["bunga", "flower", "taman", "mawar"]),
    ("car", ["mobil", "car", "taksi", "kendaraan"]), ("boat", ["perahu", "kapal", "boat", "sampan", "ship"]),
    ("campfire", ["api unggun", "campfire", "bonfire", "perkemahan"]),
    ("water", ["laut", "sea", "danau", "lake", "sungai", "river", "kolam", "pantai", "ombak", "samudra"]),
    ("desk", ["meja", "desk", "table"]), ("laptop", ["laptop", "komputer", "computer", "notebook", "coding", "programmer"]),
    ("cup", ["kopi", "coffee", "teh", "tea", "cangkir", "cup", "secangkir"]), ("book", ["buku", "book", "novel", "membaca"]),
    ("glasses", ["kacamata", "kaca mata", "lensa", "optik", "mata minus", "rabun", "penglihatan", "glasses", "spectacles"]),
    ("shop", ["toko", "ruko", "kios", "warung", "usaha", "dagang", "pedagang", "store", "shop", "retail"]),
    ("window", ["etalase", "vitrin", "pajangan", "showcase", "display"]),
    ("money", ["uang", "harga", "omzet", "penghasilan", "pendapatan", "bayar", "koin", "money", "price"]),
    ("box", ["paket", "kardus", "kiriman", "belanja online", "package", "parcel"]),
    ("phone", ["ponsel", "hp", "smartphone", "aplikasi", "online", "e-commerce", "marketplace", "phone"]),
    ("gear", ["keahlian", "keterampilan", "skill", "ahli", "teknis", "spesialis", "expertise"]),
    ("heart", ["layanan", "pelayanan", "kepercayaan", "dipercaya", "peduli", "setia", "service", "trust"]),
    ("person", _PERSON_GENERIC + [w for _v, ws in _VARIANT_WORDS for w in ws]),
]
_KEYWORDS_DICT = {typ: words for typ, words in _KEYWORDS}
_PALETTE_WORDS = [
    ("night", ["malam", "gelap", "night", "tengah malam", "dini hari"]), ("sunset", ["senja", "sore", "sunset", "petang"]),
    ("dawn", ["fajar", "subuh", "pagi", "dawn", "sunrise", "matahari terbit"]),
    ("overcast", ["hujan", "mendung", "badai", "rain", "storm", "kelabu", "petir"]),
    ("snow", ["salju", "snow", "winter", "musim dingin"]),
    ("indoor_warm", ["kantor", "ruangan", "kamar", "kafe", "cafe", "office", "room", "dapur", "perpustakaan",
                     "toko", "ruko", "kios", "warung", "etalase", "pelanggan", "pembeli"]),
]


_SUFFIX = r"(?:nya|s|es|an|-\w+)?\b"


def _has_word(text, word):
    """Kata utuh (boleh diikuti imbuhan umum: -nya, -an, reduplikasi, jamak). 'sunyi' tidak cocok dengan 'sun'."""
    return re.search(r"\b" + re.escape(word) + _SUFFIX, text) is not None



def element_covers(el, name):
    """True bila elemen spesifikasi `el` sudah menggambarkan objek bernama `name` (pustaka lewat kata kunci, custom lewat nama)."""
    n = str(name or "").lower().strip()
    if not n:
        return True
    if el.get("type") == "custom":
        en = str(el.get("name") or "").lower().strip()
        if not en:
            return False
        return en in n or n in en or any(_has_word(n, w) for w in en.split() if len(w) >= 3)
    t = el.get("type")
    if n == t or SYNONYMS.get(n) == t:
        return True
    return any(_has_word(n, w) for w in _KEYWORDS_DICT.get(t, []))


def object_in_library(name):
    """True bila nama objek punya padanan di pustaka elemen (kata kunci / sinonim)."""
    n = str(name or "").lower().strip()
    if n in ELEMENTS or n in SYNONYMS:
        return True
    return any(any(_has_word(n, w) for w in ws) for _t, ws in _KEYWORDS)


def animal_figures(text):
    """Hewan (kucing, ikan, sapi, ...) yang disebut di `text` dan punya bentuk bawaan -> [(nama, bentuk mentah)]."""
    t = str(text or "").lower()
    out = []
    for words in ([w for w in ("ikan", "fish", "hiu", "paus", "lumba", "shark", "whale")],) + tuple(w for _k, w in _QUAD_WORDS):
        hit = next((w for w in words if _has_word(t, w)), None)
        if hit:
            out.append((hit, fallback_figure(hit)))
    return [(n, f) for n, f in out if f]


def heuristic_spec(sentences, title=None):
    """Spesifikasi dari kata kunci (tanpa AI): dipakai bila AI gagal atau tanpa API key.

    title: teks judul scene. Elemen yang disebut judul ditaruh di kalimat 0 (tampil di kartu judul)."""
    text = " ".join(sentences).lower()
    palette = DEFAULT_PALETTE
    for name, words in _PALETTE_WORDS:
        if any(_has_word(text, w) for w in words):
            palette = name
            break
    elements, seen, people = [], set(), set()

    def add_people(txt, si, words, front=False):
        """Tokoh dari teks: satu elemen per varian (maks 3). Orang umum hanya bila belum ada tokoh lain."""
        for var in _person_variants(txt, words):
            if var in people or len(people) >= 3 or (var is None and people):
                continue
            people.add(var)
            seen.add("person")
            el = {"type": "person", "sentence": si}
            if var:
                el["variant"] = var
            elements.insert(0, el) if front else elements.append(el)

    for si, sent in enumerate(sentences):
        s = sent.lower()
        for typ, words in _KEYWORDS:
            if typ == "person":
                add_people(s, si, words)
                continue
            if typ in seen:
                continue
            if any(_has_word(s, w) for w in words):
                if typ == "pine" and "tree" in seen:
                    continue
                seen.add(typ)
                elements.append({"type": typ, "sentence": si})
    if title:                                           # elemen dari judul scene -> kalimat 0
        t = str(title).lower()
        for typ, words in _KEYWORDS:
            if typ == "person":
                if not people:
                    add_people(t, 0, words, front=True)
                continue
            if typ in seen:
                continue
            if any(_has_word(t, w) for w in words):
                seen.add(typ)
                elements.insert(0, {"type": typ, "sentence": 0})
    for si, sent in enumerate(sentences):               # hewan yang disebut narasi: bentuk bawaan (tanpa AI)
        for nm, fig in animal_figures(sent.lower())[:2]:
            if len([e for e in elements if e.get("type") == "custom"]) >= 3 or any(e.get("name") == nm for e in elements):
                continue
            elements.append({"type": "custom", "name": nm, "living": True, "sentence": si, "shapes": fig})
    if not elements:                                    # tanpa kata kunci: pemandangan umum
        elements = [{"type": "cloud", "sentence": 0}, {"type": "hill", "sentence": 0}, {"type": "tree", "sentence": 0}]
    if palette == "night" and "stars" not in seen and not any(e["type"] == "moon" for e in elements):
        elements.insert(0, {"type": "moon", "sentence": 0})
    return normalize_spec({"palette": palette, "elements": elements}, len(sentences))


def palette_from_text(text):
    """Nama palet dari kata kunci waktu/cuaca/suasana di teks (malam, pagi, hujan, kantor, ...); None bila tak ada."""
    t = str(text or "").lower()
    for name, words in _PALETTE_WORDS:
        if any(_has_word(t, w) for w in words):
            return name
    return None


def has_theme_keywords(text):
    """True bila teks menyebut sedikitnya satu benda/tokoh/suasana yang dikenal (dasar latar tema otomatis)."""
    t = str(text or "").lower()
    if not t.strip():
        return False
    for typ, words in _KEYWORDS:
        if typ == "person":
            if _person_variants(t, words):
                return True
        elif any(_has_word(t, w) for w in words):
            return True
    return palette_from_text(t) is not None


def theme_spec(text, default_palette=None, force_palette=None):
    """Spesifikasi latar 2D statis dari kata kunci tema sebuah teks (judul scene / teks intro).

    Palet: force_palette (pilihan eksplisit pengguna) > kata kunci di teks > default_palette (palet scene)
    > palet bawaan. Tanpa kata kunci benda sama sekali -> pemandangan umum (awan, bukit, pohon)."""
    text = str(text or "").strip()
    spec = heuristic_spec([text or " "], title=text or None)
    pal = next((c for c in (force_palette, palette_from_text(text), default_palette)
                if c and c in PALETTES), spec["palette"])
    elements = [dict(e, sentence=0) for e in spec["elements"]]
    if pal == "night" and not any(e["type"] in ("moon", "stars") for e in elements):
        elements.insert(0, {"type": "moon", "sentence": 0})
    if PALETTES[pal]["setting"] == "indoor":      # suasana dalam ruangan: buang benda khas luar ruangan
        elements = [e for e in elements if ELEMENTS[e["type"]]["layer"] not in ("sky", "far", "water")] or elements
    return normalize_spec({"palette": pal, "elements": elements}, 1)


def _static_spec(spec, default_palette=None, force_palette=None):
    """Spesifikasi dari AI (1 kalimat) -> spesifikasi statis kartu: semua elemen pada kalimat 0, palet disesuaikan."""
    spec = normalize_spec(spec, 1)
    pal = next((c for c in (force_palette, spec.get("palette"), default_palette) if c and c in PALETTES), DEFAULT_PALETTE)
    return normalize_spec({"palette": pal, "elements": [dict(e, sentence=0) for e in spec["elements"]]}, 1)


def theme_image(text, W, H, default_palette=None, force_palette=None, spec=None):
    """Gambar RGB latar 2D (sudah jadi, tanpa animasi menggambar).

    `spec` = spesifikasi dari AI (termasuk bentuk `custom` berkoordinat); bila kosong atau tak punya elemen,
    dipakai kata kunci tema `text` (cadangan; tanpa kata kunci -> pemandangan umum, tidak pernah kosong)."""
    if isinstance(spec, dict) and spec.get("elements"):
        try:
            return Scene2D(_static_spec(spec, default_palette, force_palette), W, H, [0.0], base_t=0.0).frame(60.0).convert("RGB")
        except Exception as exc:
            print(f"[scene2d] spesifikasi AI untuk latar tema gagal: {exc}", flush=True)
    sc = Scene2D(theme_spec(text, default_palette, force_palette), W, H, [0.0], base_t=0.0)
    return sc.frame(60.0).convert("RGB")


# ---------------------------------------------------------------- menggambar bentuk -> sprite
def partial_path(pts, p, closed=False):
    """Titik jalur sampai fraksi panjang p (0..1). Mengembalikan (titik, panjang_total)."""
    pts = list(pts) + ([pts[0]] if closed and pts else [])
    seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    total = sum(seg)
    target, out = total * p, [pts[0]] if pts else []
    for (a, b), L_ in zip(zip(pts, pts[1:]), seg):
        if target >= L_ - 1e-9:
            out.append(b)
            target -= L_
        else:
            f = target / L_ if L_ else 0.0
            out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            break
    return out, total


def _path_len(pts, closed):
    pts = list(pts) + ([pts[0]] if closed and pts else [])
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _color(shape, key, pal):
    c = shape[key]
    return tuple(c) if shape["emit"] else _tint(c, pal)


def render_shapes(shapes, w, h, pal, p=None, pad=0):
    """Gambar daftar bentuk menjadi sprite RGBA ukuran (w + 2 pad, h + 2 pad).

    p=None   : tampilan akhir (hanya isi warna + garis permanen).
    0 < p < 1: animasi menggambar. Garis tepi berjalan berurutan (bentuk demi bentuk), lalu warna memudar
               masuk dan garis tepi pudar. Garis permanen tetap tergambar penuh sebagai bagian elemen."""
    U = w * SS                                  # satuan lokal -> piksel (supersampled)
    W2, H2 = (w + 2 * pad) * SS, (h + 2 * pad) * SS
    off = pad * SS

    def px(pt):
        return (off + pt[0] * U, off + pt[1] * U)

    def lw_px(lw):
        return max(2.0, lw * U)

    if p is None or p >= 1.0:
        img = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for sh in shapes:
            if sh["fill"] is not None:
                d.polygon([px(q) for q in sh["pts"]], fill=_color(sh, "fill", pal) + (255,))
            if sh["line"] is not None:
                pts = [px(q) for q in sh["pts"]]
                d.line(pts, fill=_color(sh, "line", pal) + (255,), width=int(lw_px(sh["lw"])), joint="curve")
                r = lw_px(sh["lw"]) / 2.0
                for q in (pts[0], pts[-1]):
                    d.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=_color(sh, "line", pal) + (255,))
        return _down(img, w + 2 * pad, h + 2 * pad)

    p_stroke = min(1.0, p / STROKE_PHASE)
    p_fill = max(0.0, min(1.0, (p - FILL_START) / (1.0 - FILL_START)))
    # garis tepi tidak boleh hilang sebelum warna penuh -> tidak ada kedipan kosong di tengah animasi
    p_out = max(1.0 - p_fill, 1.0 - p_stroke)
    fills = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    outl = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    lines = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    fd, od, ld = ImageDraw.Draw(fills), ImageDraw.Draw(outl), ImageDraw.Draw(lines)
    # panjang total semua lintasan yang digambar (garis tepi bentuk berwarna + garis permanen)
    jobs = []
    for sh in shapes:
        if sh["fill"] is not None:
            fd.polygon([px(q) for q in sh["pts"]], fill=_color(sh, "fill", pal) + (255,))
        if sh["line"] is not None:
            jobs.append((sh, sh["pts"], False, "line"))
        elif sh["fill"] is not None and sh["outline"] is not None:
            path = sh["path"] if sh["path"] is not None else sh["pts"]
            jobs.append((sh, path, sh["path"] is None, "outline"))
    total = sum(_path_len(j[1], j[2]) for j in jobs) or 1.0
    drawn, tip = p_stroke * total, None
    for sh, path, closed, kind in jobs:
        L_ = _path_len(path, closed)
        if drawn <= 0:
            break
        frac = min(1.0, drawn / L_) if L_ > 0 else 1.0
        drawn -= L_
        pts_, _ = partial_path(path, frac, closed)
        pts_ = [px(q) for q in pts_]
        if len(pts_) < 2:
            continue
        if kind == "line":
            col, wd = _color(sh, "line", pal) + (255,), int(lw_px(sh["lw"]))
            ld.line(pts_, fill=col, width=wd, joint="curve")
            r = wd / 2.0
            for q in (pts_[0], pts_[-1]):
                ld.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=col)
        else:
            oc = _tint(sh["outline"], pal) if not sh["emit"] else tuple(sh["outline"])
            wd = int(max(2.0, 0.012 * U * 1.6))
            od.line(pts_, fill=oc + (255,), width=wd, joint="curve")
            r = wd / 2.0
            for q in (pts_[0], pts_[-1]):
                od.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=oc + (255,))
        if frac < 1.0:
            tip = pts_[-1]
    fills.putalpha(fills.getchannel("A").point(lambda v: int(v * p_fill)))
    outl.putalpha(outl.getchannel("A").point(lambda v: int(v * p_out)))
    out = Image.alpha_composite(fills, outl)
    out = Image.alpha_composite(out, lines)
    if tip is not None and p_stroke < 1.0:                       # "pena": titik kecil di ujung garis yang sedang jalan
        od2 = ImageDraw.Draw(out)
        r = max(3.0, 0.014 * U)
        od2.ellipse((tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r), fill=(255, 255, 255, 235))
    return _down(out, w + 2 * pad, h + 2 * pad)


def _down(img, w, h):
    """Perkecil RGBA tanpa tepi gelap (resize di ruang premultiplied)."""
    return img.convert("RGBa").resize((w, h), Image.LANCZOS).convert("RGBA")


# ---------------------------------------------------------------- tata letak
_SLOTS = (0.5, 0.25, 0.75, 0.12, 0.88, 0.38, 0.62)
_POS = {"left": 0.22, "center": 0.5, "right": 0.78}
_SIZE = {"small": 0.72, "medium": 1.0, "large": 1.40}


def _overlap(x0, x1, others):
    return sum(max(0.0, min(x1, b) - max(x0, a)) for a, b in others)


def layout(spec, W, H):
    """Tata elemen -> daftar item (sprite belum dibuat). Koordinat piksel; z = urutan gambar.

    Semua objek ditata di "panggung" atas setinggi STAGE_RATIO * H supaya tidak tertutup teks narasi
    (yang mulai sekitar 0.66 * H). Hanya tanah/lantai yang memanjang sampai dasar layar."""
    pal = PALETTES[spec["palette"]]
    indoor = pal["setting"] == "indoor"
    H_full = H
    H = int(round(H * STAGE_RATIO))              # tinggi panggung: seluruh posisi vertikal relatif ke sini
    fs = min(1.0, (H / float(W)) * 1.2)          # layar landscape: elemen diperkecil (ikut skala panggung)
    horizon = 0.66 if indoor else 0.60
    ctx = {"night": bool(pal.get("night")), "sky": mix(*pal["sky"], 0.4)}
    items = []

    def add(typ, x_c, y_anchor, w_px, z, sentence, color=None, auto=False, anchor=None, order=0, shapes=None, opts=None):
        d = ELEMENTS[typ]
        w_px = max(8, int(round(w_px)))
        asp = (opts or {}).get("aspect") if typ == "custom" else None
        h_px = max(8, int(round(w_px * (asp or d["A"]))))
        maxh = 0.55 * H if d["layer"] != "far" else 0.40 * H
        if h_px > maxh:
            w_px, h_px = max(8, int(w_px * maxh / h_px)), int(maxh)
        anc = anchor or d["anchor"]
        x0 = int(round(x_c * W - w_px / 2.0))
        y0 = int(round(y_anchor - (h_px if anc == "bottom" else h_px / 2.0 if anc == "center" else 0)))
        opts = opts or {}
        var = opts.get("variant") if typ == "person" else None
        bctx = dict(ctx, variant=var, skin=opts.get("skin"), hair=opts.get("hair")) if typ == "person" else ctx
        main = tuple(color) if color else _VARIANT_COLOR.get(var, d["main"])
        item = {"type": typ, "x": x0, "y": y0, "w": w_px, "h": h_px, "z": z, "sentence": sentence, "auto": auto,
                "shapes": shapes if shapes else d["build"](main, bctx), "t0": 0.0, "dur": DRAW_DUR,
                "effect": d["effect"], "_final": None, "order": order, "fx": d.get("fx"), "at_desk": False}
        item["name"] = opts.get("name") or typ
        item["living"] = bool(typ in ("person", "bird") or opts.get("living"))
        if item["living"] or zoom_blocked(item["name"], item["effect"]):
            item["effect"] = None             # makhluk hidup: tanpa zoom-crop (tubuh terpotong aneh)
        items.append(item)
        return item

    # tanah / lantai: selalu ada, "digambar" paling awal (garis berjalan dari kiri ke kanan)
    amp = 0.0 if indoor else 0.012 * H
    top_y = horizon * H - amp
    ph = int(H_full - top_y)
    gw = W
    top_line = [(i / 40.0, (amp + amp * math.sin(2 * math.pi * (i / 40.0) * 0.9 + 0.6)) / gw) for i in range(41)]
    gshape = [S(top_line + [(1.0, ph / gw), (0.0, ph / gw)], pal["ground"], shade(pal["ground"], 0.55), path=top_line)]
    items.append({"type": "ground", "x": 0, "y": int(top_y), "w": gw, "h": ph, "z": 30, "sentence": -1, "auto": True,
                  "shapes": gshape, "t0": 0.0, "dur": GROUND_DUR, "effect": None, "_final": None, "order": -2, "fx": None, "at_desk": False})

    els = list(spec["elements"])
    by_layer = {}
    for k, el in enumerate(els):
        by_layer.setdefault(ELEMENTS[el["type"]]["layer"], []).append((k, el))

    def size_mult(el):
        kid = 0.72 if el["type"] == "person" and el.get("variant") == "child" else 1.0
        return _SIZE.get(el.get("size"), 1.0) * (el.get("scale") or 1.0) * kid

    def has_xy(el):
        return el.get("x") is not None and el.get("y") is not None

    def clamp_x(c, width_f):
        half = min(0.5, width_f / 2.0)
        return max(half + 0.01, min(1.0 - half - 0.01, c))

    def pick_x(el, taken, width_f):
        pos = el.get("pos")
        if isinstance(pos, str):
            return clamp_x(_POS[pos], width_f)
        if isinstance(pos, float):
            return clamp_x(pos, width_f)
        best, best_o = _SLOTS[0], None
        for c in _SLOTS:
            o = _overlap(c - width_f / 2, c + width_f / 2, taken)
            if best_o is None or o < best_o - 1e-9:
                best, best_o = c, o
        return clamp_x(best, width_f)

    # langit
    taken = []
    for i, (k, el) in enumerate(by_layer.get("sky", [])):
        d = ELEMENTS[el["type"]]
        wf = d["w"] * size_mult(el) * fs
        if has_xy(el):                       # koordinat dari AI
            x_c, y_c = clamp_x(el["x"], wf), el["y"]
        elif el["type"] == "stars":
            x_c, y_c = 0.5, 0.17
        elif el["type"] in ("sun", "moon"):
            x_c, y_c = pick_x(el, taken, wf) if el.get("pos") else (0.72 if el["type"] == "sun" else 0.28), 0.20
        else:
            x_c, y_c = pick_x(el, taken, wf), (0.12 + 0.09 * (i % 3)) if el["type"] == "cloud" else 0.27
        taken.append((x_c - wf / 2, x_c + wf / 2))
        add(el["type"], x_c, y_c * H, wf * W, 10 + i * 0.01, el["sentence"], el["color"], order=k, shapes=el.get("shapes"))
    # jauh (gunung, bukit, kota): pangkal sedikit di bawah horizon agar tertutup tanah
    taken = []
    for i, (k, el) in enumerate(by_layer.get("far", [])):
        d = ELEMENTS[el["type"]]
        wf = d["w"] * size_mult(el) * fs
        if has_xy(el):
            x_c, y_c = clamp_x(el["x"], wf * 0.6), el["y"]
        else:
            x_c, y_c = pick_x(el, taken, wf * 0.6), horizon + 0.02
        taken.append((x_c - wf * 0.3, x_c + wf * 0.3))
        add(el["type"], x_c, y_c * H, wf * W, 20 + i * 0.01, el["sentence"], el["color"], order=k, shapes=el.get("shapes"))
    # air
    water = None
    for i, (k, el) in enumerate(by_layer.get("water", [])[:1]):
        wf = ELEMENTS["water"]["w"] * min(1.0, size_mult(el)) * 1.0
        if has_xy(el):
            wx, wy = clamp_x(el["x"], wf), el["y"]
        else:
            wx, wy = (pick_x(el, [], wf) if el.get("pos") else 0.5), horizon + 0.035
        water = add("water", wx, wy * H, wf * W, 35, el["sentence"], el["color"], order=k)
    # meja + benda (otomatis menambah meja bila ada benda)
    props = by_layer.get("prop", [])
    desk_el = (by_layer.get("desk") or [(None, None)])[0][1]
    desk = None
    if props or desk_el:
        base_y = 0.93 if indoor else 0.90
        dsent = desk_el["sentence"] if desk_el else min(e["sentence"] for _, e in props)
        desk = add("desk", 0.5, base_y * H, ELEMENTS["desk"]["w"] * W * min(1.0, fs * 1.4),
                   70, dsent, desk_el["color"] if desk_el else None, auto=desk_el is None, order=-1)
        taken = []
        for i, (k, el) in enumerate(props):
            d = ELEMENTS[el["type"]]
            wf = d["w"] * size_mult(el) * fs
            slots = (0.5, 0.72, 0.28, 0.62, 0.38)
            if has_xy(el):                       # koordinat dari AI: x relatif, y menempel di meja
                x_c = clamp_x(el["x"], wf)
            else:
                x_c = _POS[el["pos"]] if isinstance(el.get("pos"), str) else min(
                    slots, key=lambda c: _overlap(c - wf / 2, c + wf / 2, taken))
            taken.append((x_c - wf / 2, x_c + wf / 2))
            add(el["type"], x_c, desk["y"] + 0.02 * H, wf * W, 80 + i * 0.01, el["sentence"], el["color"], order=k,
                shapes=el.get("shapes"))["at_desk"] = True
    # benda tengah (pohon, rumah, orang, ...): deret baris dengan perspektif sederhana
    rows = [horizon + 0.13, horizon + 0.20, horizon + 0.27] if not indoor else [0.80, 0.86, 0.92]
    if water is not None:      # tepi danau di depan: elemen berdiri di bawah pita air
        wb = (water["y"] + water["h"]) / float(H)
        rows = [min(0.97, wb + 0.06), min(0.97, wb + 0.11), min(0.98, wb + 0.16)]
    taken = [(it["x"] / W, (it["x"] + it["w"]) / W) for it in items if it["z"] >= 40 and it["z"] < 70]
    for i, (k, el) in enumerate(by_layer.get("mid", [])):
        d = ELEMENTS[el["type"]]
        row = i % 3
        wf = d["w"] * size_mult(el) * fs * (1.0 + 0.12 * row)
        if has_xy(el):                           # koordinat dari AI: pakai apa adanya
            x_c = clamp_x(el["x"], wf)
            taken.append((x_c - wf / 2, x_c + wf / 2))
            itm = add(el["type"], x_c, el["y"] * H, wf * W, 40 + el["y"] * 30, el["sentence"], el["color"], order=k,
                      shapes=el.get("shapes"), opts=el)
            itm["at_desk"] = False
            continue
        x_c = pick_x(el, taken, wf)
        taken.append((x_c - wf / 2, x_c + wf / 2))
        by = rows[row] * H
        z = 40 + rows[row]
        if el["type"] == "boat" and water is not None:
            by, z = water["y"] + 0.62 * water["h"], 40 + rows[0]
        if el["type"] == "person" and desk is not None:        # berdiri di belakang meja
            h_p = wf * W * d["A"]
            by, z = desk["y"] + 0.30 * min(h_p, 0.55 * H), 65
        itm = add(el["type"], x_c, by, wf * W, z, el["sentence"], el["color"], order=k, shapes=el.get("shapes"), opts=el)
        itm["at_desk"] = el["type"] == "person" and desk is not None

    pad = lambda it: int(math.ceil(0.04 * it["w"])) + 2
    for it in items:
        it["pad"] = pad(it)
    items.sort(key=lambda it: it["z"])
    return items, pal


class Scene2D:
    """Latar 2D untuk satu scene. frame(t) -> gambar RGB baru; t = waktu absolut (detik) seperti kata di renderer."""

    def __init__(self, spec, W, H, sent_starts=None, base_t=0.0, palette=None, title_sentences=None, title_spec=None):
        self.W, self.H = int(W), int(H)
        nsent = max(1, len(sent_starts or []))
        spec = normalize_spec(spec, nsent)
        if palette and palette in PALETTES:
            spec = dict(spec, palette=palette)
        self.spec = spec
        self.items, self.pal = layout(spec, self.W, self.H)
        self.sent_starts = list(sent_starts or [base_t])
        self.base_t = float(base_t)
        self.base = self._make_base()
        self._schedule()
        # Kartu judul: elemen yang disebut di judul scene tampil penuh sejak awal (tanpa animasi menggambar).
        self.title_items = self._title_items(title_sentences)
        # Latar tema otomatis untuk kartu judul: dari kata kunci judul (benda, tokoh, waktu/cuaca). Hanya dipakai
        # bila judul memuat kata kunci; palet judul > palet scene, kecuali pengguna memilih palet eksplisit.
        self.title_scene = None
        title_text = " ".join(str(x) for x in (title_sentences or [])).strip()
        if title_text:
            # Urutan: gambar AI untuk judul (bentuk berkoordinat) > kata kunci judul > pemandangan umum.
            # Sebelumnya judul tanpa kata kunci jatuh ke gradasi polos tanpa satu objek pun.
            try:
                if isinstance(title_spec, dict) and title_spec.get("elements"):
                    self.title_scene = Scene2D(_static_spec(title_spec, self.spec["palette"], palette),
                                               self.W, self.H, [0.0], base_t=0.0)
            except Exception as exc:
                print(f"[scene2d] spesifikasi AI untuk judul gagal: {exc}", flush=True)
            if self.title_scene is None:
                try:
                    self.title_scene = Scene2D(theme_spec(title_text, default_palette=self.spec["palette"],
                                                          force_palette=palette), self.W, self.H, [0.0], base_t=0.0)
                except Exception as exc:     # latar tema gagal -> kartu judul tetap memakai cara lama
                    print(f"[scene2d] latar judul otomatis gagal: {exc}", flush=True)

    def _title_items(self, sentences):
        """Item yang tampil di kartu judul: elemen yang disebut pada teks judul scene."""
        if not sentences:
            return []
        text = " ".join(str(s) for s in sentences).lower()
        out = []
        for it in self.items:
            if it["type"] == "ground" or it["auto"]:
                continue
            words = _KEYWORDS_DICT.get(it["type"]) or []
            if any(_has_word(text, w) for w in words):
                out.append(it)
        return out

    def fit_title_timeline(self, total):
        """Atur jadwal menggambar kartu judul agar seluruh elemen selesai digambar di ~85% durasi kartu `total` detik
        (jadwal dipadatkan proporsional; tidak pernah diperlambat). Urutan menggambar tetap."""
        sc = self.title_scene
        if sc is None or not sc.items or total <= 0:
            return
        end = max(it["t0"] + it["dur"] for it in sc.items)
        f = min(1.0, max(0.2, 0.85 * float(total)) / end) if end > 0 else 1.0
        for it in sc.items:
            it["t0"] *= f
            it["dur"] = max(0.05, it["dur"] * f)
        self._title_end = end * f

    def title_frame(self, t=None):
        """Kartu judul. t=None -> gambar jadi (tanpa animasi). t=detik sejak kartu mulai -> elemen digambar bertahap
        (garis tepi berjalan lalu warna masuk) sesuai jadwal `fit_title_timeline`.

        Latar tema dari AI/kata kunci judul bila ada; kalau tidak, latar dasar + elemen scene yang disebut judul."""
        if self.title_scene is not None:
            if t is None or t >= getattr(self, "_title_end", 60.0):
                return self.title_scene.frame(60.0)
            return self.title_scene.frame(max(0.0, float(t)))
        img = self.base.copy()
        for it in self.title_items:
            spr = self._final(it)
            img.paste(spr, (it["x"] - it["pad"], it["y"] - it["pad"]), spr)
        return img


    # ---- latar dasar: langit (atau dinding) bergradasi
    def _make_base(self):
        top, bot = (_tint(c, self.pal) for c in self.pal["sky"])
        return ImageOps.colorize(Image.linear_gradient("L").resize((self.W, self.H)), top, bot)

    # ---- jadwal: tanah di awal; elemen muncul pada kalimat yang menyebutnya
    def _schedule(self):
        per_sent = {}
        for it in sorted(self.items, key=lambda o: o["order"]):
            if it["type"] == "ground":
                it["t0"] = self.base_t
                continue
            if it["auto"]:
                continue
            k = max(0, min(len(self.sent_starts) - 1, it["sentence"]))
            n = per_sent.get(k, 0)
            per_sent[k] = n + 1
            it["t0"] = self.sent_starts[k] + 0.10 + 0.35 * n
            it["dur"] = DRAW_DUR * (0.75 if it["w"] < 0.12 * self.W else 1.0)
        for it in self.items:        # meja digambar sebelum benda/tokoh pertama yang berada di atasnya
            if it["type"] == "desk":
                firsts = [o["t0"] for o in self.items if o["at_desk"]]
                if firsts and (it["auto"] or min(firsts) - 0.45 < it["t0"]):
                    it["t0"] = max(self.base_t, min(firsts) - 0.45 if it["auto"] else min(it["t0"], min(firsts) - 0.45))
                    it["dur"] = 0.5

    def _final(self, it):
        if it["_final"] is None:
            it["_final"] = render_shapes(it["shapes"], it["w"], it["h"], self.pal, None, it["pad"])
        return it["_final"]

    def frame(self, t):
        img = self.base.copy()
        for it in self.items:
            if t < it["t0"]:
                continue
            p = (t - it["t0"]) / it["dur"]
            spr = self._final(it) if p >= 1.0 else render_shapes(it["shapes"], it["w"], it["h"], self.pal, max(p, 1e-3), it["pad"])
            img.paste(spr, (it["x"] - it["pad"], it["y"] - it["pad"]), spr)
        return img

    # ---- area animasi per kalimat (untuk efek area di renderer)
    def anim_areas(self, sentences):
        """Satu entri per kalimat: elemen pertama yang punya efek -> {"sentence","label","box","effect","delay"}.

        box skala 0-1000 ([x0, y0, x1, y1]); delay = detik setelah kalimat mulai agar efek baru aktif
        saat elemen selesai digambar."""
        areas = []
        for si, sent in enumerate(sentences):
            cand = [it for it in self.items if it["type"] != "ground" and not it["auto"] and it["sentence"] == si
                    and it["effect"] and not zoom_blocked(it.get("name") or it["type"], it["effect"], it.get("living", False))]
            cand.sort(key=lambda it: it["t0"])
            if not cand:
                areas.append({"sentence": sent, "label": "", "box": None, "effect": "zoom", "delay": 0.0})
                continue
            it = cand[0]
            fx = it.get("fx") or (0.0, 0.0, 1.0, 1.0)            # bagian elemen yang dianimasikan (mis. kepala lampu)
            bx0, by0 = it["x"] + fx[0] * it["w"], it["y"] + fx[1] * it["h"]
            bx1, by1 = it["x"] + fx[2] * it["w"], it["y"] + fx[3] * it["h"]
            b = [max(0, round(bx0 / self.W * 1000)), max(0, round(by0 / self.H * 1000)),
                 min(1000, round(bx1 / self.W * 1000)), min(1000, round(by1 / self.H * 1000))]
            start = self.sent_starts[min(si, len(self.sent_starts) - 1)]
            areas.append({"sentence": sent, "label": it.get("name") or it["type"], "box": b, "effect": it["effect"],
                          "living": bool(it.get("living")),
                          "delay": round(max(0.0, it["t0"] + it["dur"] - start) + 0.05, 2)})
        return areas
