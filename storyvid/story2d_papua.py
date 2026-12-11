"""Aset Cerita 2D untuk kisah hoaks / kerusuhan: tokoh, lokasi, properti, dan efek suasana. Semuanya digambar kode (PIL).

Dipakai oleh story2d.py (genre edukasi). Tokoh fiktif; adegan rusuh tanpa korban.
"""
import math
import random

from PIL import Image, ImageDraw

SETTINGS = ("kontrakan", "kota_rusuh", "pengungsian", "ruang_siber", "bukit_pagi")
INDOOR = ("kontrakan", "ruang_siber")
GROUND = {"kontrakan": 0.68, "kota_rusuh": 0.66, "pengungsian": 0.68, "ruang_siber": 0.68, "bukit_pagi": 0.68}
KINDS = ("mama", "eli", "pemuda", "penyidik")
BASE_KIND = {"mama": "woman", "eli": "child", "pemuda": "man", "penyidik": "man"}      # untuk mode siluet
OUTFIT = {"mama": (132, 44, 56), "eli": (222, 180, 62), "pemuda": (112, 116, 126), "penyidik": (32, 44, 76)}
SKIN = {"mama": (140, 92, 64), "eli": (148, 98, 68), "pemuda": (212, 160, 118), "penyidik": (198, 146, 106)}
PROPS = ("ponsel", "noken", "jerigen", "barikade")
PROP_XY = {"ponsel": (0.55, -0.12), "noken": (0.80, 0.05), "jerigen": (0.14, 0.05), "barikade": (0.50, 0.03)}   # (x, y relatif tanah)
FX = ("asap", "bara", "notif")


def backdrop(setting, far, near, W, Wp, H, g, rnd):
    """Gambar lokasi ke lapisan far / near. -> gambar langit / dinding (RGB selebar W)."""
    def vgrad(top, bot):
        m = Image.linear_gradient("L").resize((W, H), Image.BILINEAR)
        return Image.composite(Image.new("RGB", (W, H), bot), Image.new("RGB", (W, H), top), m)

    def box(layer, x0, y0, x1, y1, col):          # koordinat pecahan: x terhadap Wp, y terhadap H
        layer.rect(x0 * Wp, y0 * H, x1 * Wp, y1 * H, col if len(col) == 4 else col + (255,))

    def poly(layer, pts, col):
        layer.poly([(x * Wp, y * H) for x, y in pts], col if len(col) == 4 else col + (255,))

    gy = g / float(H)
    if setting == "kontrakan":
        sky = vgrad((14, 18, 36), (28, 36, 62))
        box(far, 0, 0, 1, gy, (28, 34, 58))
        box(far, 0, gy, 1, 1, (36, 30, 38))
        box(far, 0.62, 0.16, 0.90, 0.40, (12, 16, 32))                      # jendela malam
        for k in range(5):                                                  # tirai setengah tertutup
            box(far, 0.62 + k * 0.034, 0.16, 0.645 + k * 0.034, 0.40, (58, 44, 66) if k % 2 else (72, 54, 80))
        box(far, 0.60, 0.145, 0.92, 0.16, (90, 76, 70))
        box(far, 0.12, 0.24, 0.30, 0.34, (66, 74, 100))                     # poster
        box(far, 0.60, gy - 0.07, 0.96, gy - 0.055, (86, 60, 46))           # meja
        box(far, 0.63, gy - 0.055, 0.65, gy + 0.02, (62, 44, 34))
        box(far, 0.91, gy - 0.055, 0.93, gy + 0.02, (62, 44, 34))
        box(far, 0.70, gy - 0.095, 0.74, gy - 0.07, (180, 188, 200))        # gelas
        box(far, 0.02, gy + 0.03, 0.42, gy + 0.08, (88, 96, 128))           # kasur tipis
        box(far, 0.03, gy + 0.015, 0.13, gy + 0.04, (190, 192, 206))
    elif setting == "ruang_siber":
        sky = vgrad((58, 70, 88), (92, 104, 122))
        box(far, 0, 0, 1, gy, (74, 86, 106))
        box(far, 0, gy, 1, 1, (54, 58, 68))
        box(far, 0.30, 0.05, 0.70, 0.07, (240, 246, 255))                   # lampu TL
        poly(far, [(0.30, 0.07), (0.70, 0.07), (0.86, gy), (0.14, gy)], (230, 240, 255, 26))
        for i, x in enumerate((0.07, 0.39, 0.71)):                          # monitor: jaringan akun
            box(far, x, 0.20, x + 0.24, 0.34, (20, 24, 34))
            pts = [(x + 0.03 + rnd.random() * 0.18, 0.215 + rnd.random() * 0.11) for _ in range(6)]
            for p in pts[1:]:
                far.line([(pts[0][0] * Wp, pts[0][1] * H), (p[0] * Wp, p[1] * H)], (90, 190, 255, 255), 2)
            for j, p in enumerate(pts):
                far.dot(p[0] * Wp, p[1] * H, 0.009 * Wp, ((255, 90, 90) if j == 0 else (130, 220, 255)) + (255,))
        box(near, 0.10, 0.80, 0.90, 0.825, (150, 156, 168))                 # meja baja
        box(near, 0.14, 0.825, 0.17, 0.95, (104, 108, 120))
        box(near, 0.83, 0.825, 0.86, 0.95, (104, 108, 120))
        box(near, 0.62, 0.785, 0.76, 0.80, (232, 226, 200))                 # berkas
    elif setting == "kota_rusuh":
        sky = vgrad((66, 62, 72), (214, 116, 64))
        poly(far, [(0, gy - 0.13), (0.18, gy - 0.28), (0.38, gy - 0.15), (0.62, gy - 0.31), (0.86, gy - 0.17), (1, gy - 0.24),
                   (1, gy), (0, gy)], (52, 80, 66))
        x = 0.0
        while x < 1.0:                                                      # ruko tertutup / hangus
            w, h = rnd.uniform(0.17, 0.23), rnd.uniform(0.13, 0.20)
            burnt = rnd.random() < 0.5
            body = (50, 42, 42) if burnt else rnd.choice(((150, 120, 100), (112, 124, 132), (160, 140, 96)))
            box(far, x, gy - h, x + w - 0.008, gy, body)
            box(far, x - 0.004, gy - h - 0.014, x + w - 0.004, gy - h, (84, 52, 46))
            for k in range(2):                                              # jendela
                box(far, x + 0.025 + k * w * 0.45, gy - h + 0.022, x + 0.025 + k * w * 0.45 + w * 0.26, gy - h + 0.055,
                    (255, 140, 50) if burnt and k == 0 else (30, 30, 38))
            box(far, x + 0.02, gy - 0.07, x + w - 0.03, gy, (88, 90, 98))   # pintu gulung
            for k in range(5):
                box(far, x + 0.02, gy - 0.062 + k * 0.013, x + w - 0.03, gy - 0.058 + k * 0.013, (62, 64, 72))
            x += w
        box(far, 0, gy, 1, 1, (78, 70, 70))
        for _ in range(46):                                                 # puing
            cx, cy, r = rnd.random(), rnd.uniform(gy + 0.01, 0.97), rnd.uniform(0.006, 0.022)
            poly(far, [(cx - r, cy), (cx, cy - r * 0.6), (cx + r, cy + r * 0.2)], rnd.choice(((44, 40, 42), (120, 104, 96), (156, 82, 56))))
    elif setting == "pengungsian":
        sky = vgrad((52, 64, 96), (178, 132, 118))
        poly(far, [(0, gy - 0.20), (0.3, gy - 0.30), (0.55, gy - 0.18), (0.8, gy - 0.29), (1, gy - 0.20), (1, gy), (0, gy)], (50, 76, 74))
        box(far, 0, gy, 1, 1, (116, 90, 68))
        poly(far, [(0.02, 0.37), (0.50, 0.27), (0.98, 0.37), (0.94, 0.41), (0.50, 0.32), (0.06, 0.41)], (46, 112, 180))   # atap terpal
        poly(far, [(0.06, 0.41), (0.50, 0.32), (0.94, 0.41), (0.94, gy), (0.06, gy)], (30, 70, 118))
        for x in (0.07, 0.50, 0.93):                                        # tiang
            box(far, x - 0.006, 0.34, x + 0.006, gy + 0.01, (128, 100, 70))
        far.line([(0.50 * Wp, 0.32 * H), (0.50 * Wp, 0.40 * H)], (30, 30, 34, 255), 2)
        far.dot(0.50 * Wp, 0.41 * H, 0.060 * Wp, (255, 214, 130, 60))       # bohlam
        far.dot(0.50 * Wp, 0.41 * H, 0.018 * Wp, (255, 232, 160, 255))
        for x, col in ((0.12, (150, 70, 76)), (0.22, (86, 118, 92)), (0.78, (168, 132, 80))):      # buntalan pakaian
            far.ell(x * Wp, (gy - 0.045) * H, (x + 0.11) * Wp, (gy + 0.005) * H, col + (255,))
        for x in (0.05, 0.54):                                              # tikar anyam
            box(near, x, 0.74, x + 0.40, 0.80, (172, 138, 86))
            for k in range(7):
                box(near, x + 0.025 + k * 0.055, 0.74, x + 0.037 + k * 0.055, 0.80, (140, 106, 66))
    else:                                                                   # bukit_pagi
        sky = vgrad((110, 140, 186), (255, 200, 132))
        d = ImageDraw.Draw(sky)
        cx, cy, r = 0.68 * W, 0.36 * H, 0.09 * W
        for k, col in ((2.2, (255, 208, 146)), (1.5, (255, 222, 160)), (1.0, (255, 240, 196))):
            d.ellipse([cx - r * k, cy - r * k, cx + r * k, cy + r * k], fill=col)
        for top, col in ((gy - 0.24, (112, 136, 140)), (gy - 0.16, (76, 114, 104))):
            pts = [(0, gy)] + [(i / 6.0, top + rnd.uniform(-0.05, 0.04)) for i in range(7)] + [(1, gy)]
            poly(far, pts, col)
        box(far, 0, gy - 0.075, 1, gy - 0.055, (236, 230, 220, 120))        # kabut tipis
        for i in range(11):                                                 # atap kota di lembah, sebagian rusak
            x, h = 0.02 + i * 0.09, rnd.uniform(0.025, 0.05)
            hurt = i in (3, 7)
            box(far, x, gy - h, x + 0.06, gy, (66, 56, 56) if hurt else (214, 200, 176))
            poly(far, [(x - 0.008, gy - h), (x + 0.03, gy - h - 0.022), (x + 0.068, gy - h)], (52, 44, 46) if hurt else (168, 84, 66))
        poly(far, [(0, gy), (0.35, gy - 0.012), (0.7, gy + 0.015), (1, gy - 0.008), (1, 1), (0, 1)], (92, 128, 74))
        for _ in range(90):                                                 # rumput
            x, y = rnd.random(), rnd.uniform(gy + 0.025, 0.97)
            poly(far, [(x - 0.008, y), (x, y - 0.018), (x + 0.008, y)], rnd.choice(((74, 112, 62), (122, 154, 84))))
    return sky


def decorate_back(d, X, Y, kind, head, hr, hair, outfit):
    """Bagian di BELAKANG kepala: tudung jaket."""
    if kind == "pemuda":
        d.ellipse((X(head[0] - hr * 1.35), Y(head[1] + hr * 0.95), X(head[0] + hr * 0.9), Y(head[1] - hr * 1.35)),
                  fill=tuple(int(v * 0.8) for v in outfit))


def decorate_front(d, X, Y, kind, head, hr, ey, sh, hip, hair, unit, S):
    """Ciri tokoh di atas gambar dasar: rambut keriting, kacamata, kalung tanda pengenal."""
    def dot(x, y, r, col):
        d.ellipse((X(x - r), Y(y + r), X(x + r), Y(y - r)), fill=col)

    if kind in ("mama", "eli"):
        for i in range(10):
            a = math.radians(50 + i * 21)
            dot(head[0] + math.cos(a) * hr * 0.92, head[1] + math.sin(a) * hr * 0.96, hr * 0.27, hair)
    elif kind == "pemuda":
        lw = max(2, int(hr * unit * S * 0.07))
        for dx in (0.12, 0.62):
            x = head[0] + hr * dx
            d.rectangle((X(x - hr * 0.21), Y(ey + hr * 0.2), X(x + hr * 0.21), Y(ey - hr * 0.2)), outline=(30, 30, 40), width=lw)
        d.line((X(head[0] + hr * 0.33), Y(ey), X(head[0] + hr * 0.41), Y(ey)), fill=(30, 30, 40), width=lw)
    elif kind == "penyidik":
        mid = (sh[1] + hip[1]) / 2.0
        d.line((X(sh[0] - 0.04), Y(sh[1] - 0.01), X(sh[0] + 0.005), Y(mid)), fill=(196, 52, 52), width=max(2, int(0.009 * unit * S)))
        d.line((X(sh[0] + 0.05), Y(sh[1] - 0.01), X(sh[0] + 0.005), Y(mid)), fill=(196, 52, 52), width=max(2, int(0.009 * unit * S)))
        d.rectangle((X(sh[0] - 0.025), Y(mid), X(sh[0] + 0.035), Y(mid - 0.07)), fill=(236, 238, 244))


def prop_sprite(kind, W, sz, t):
    """-> sprite RGBA properti (dasar sprite = titik tumpu)."""
    S = 3
    w = int({"ponsel": 0.13, "noken": 0.15, "jerigen": 0.11, "barikade": 0.46}[kind] * W * sz)
    h = int(w * {"ponsel": 1.85, "noken": 1.25, "jerigen": 1.3, "barikade": 0.42}[kind])
    img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda x, y: (x * w * S, y * h * S)                    # noqa: E731
    R = lambda x0, y0, x1, y1: (*P(x0, y0), *P(x1, y1))        # noqa: E731
    lw = max(2, int(w * S * 0.035))
    if kind == "ponsel":
        d.rounded_rectangle(R(0.02, 0.01, 0.98, 0.99), radius=int(w * S * 0.14), fill=(18, 18, 24, 255))
        d.rectangle(R(0.09, 0.07, 0.91, 0.91), fill=(214, 232, 255, 255))
        for k, y in enumerate((0.14, 0.22, 0.48, 0.56, 0.64)):
            d.rectangle(R(0.17, y, 0.83 - 0.12 * (k % 2), y + 0.045), fill=(120, 134, 160, 255))
        d.rectangle(R(0.17, 0.30, 0.83, 0.44), fill=(222, 70, 66, 255))
        pulse = 0.02 * (0.5 + 0.5 * math.sin(t * 6.0))
        d.rounded_rectangle(R(0.24 - pulse, 0.76 - pulse, 0.76 + pulse, 0.86 + pulse), radius=lw * 2, fill=(214, 46, 52, 255))
        d.line([P(0.60, 0.01), P(0.78, 0.13), P(0.72, 0.20), P(0.97, 0.30)], fill=(255, 255, 255, 235), width=lw // 2 + 1)
    elif kind == "noken":
        d.arc(R(0.18, 0.03, 0.82, 0.78), 180, 360, fill=(156, 116, 74, 255), width=lw * 2)
        d.polygon([P(0.08, 0.40), P(0.92, 0.40), P(0.99, 0.80), P(0.78, 0.99), P(0.22, 0.99), P(0.01, 0.80)], fill=(196, 160, 108, 255))
        for y, col in ((0.52, (126, 74, 46)), (0.66, (170, 54, 48)), (0.80, (126, 74, 46))):
            d.line([P(0.07, y), P(0.93, y)], fill=col + (255,), width=lw * 2)
        for k in range(7):
            d.line([P(0.10 + k * 0.12, 0.42), P(0.22 + k * 0.10, 0.97)], fill=(150, 114, 72, 150), width=max(1, lw // 2))
    elif kind == "jerigen":
        d.rounded_rectangle(R(0.05, 0.20, 0.95, 0.99), radius=int(w * S * 0.12), fill=(232, 190, 52, 255))
        d.rectangle(R(0.62, 0.07, 0.82, 0.22), fill=(182, 60, 50, 255))
        d.rounded_rectangle(R(0.12, 0.08, 0.54, 0.30), radius=lw * 3, outline=(190, 150, 40, 255), width=lw * 2)
        d.line([P(0.20, 0.45), P(0.80, 0.85)], fill=(190, 150, 40, 255), width=lw)
        d.line([P(0.80, 0.45), P(0.20, 0.85)], fill=(190, 150, 40, 255), width=lw)
    else:                                                       # barikade: ban bekas + papan
        for x in (0.02, 0.37, 0.72):
            d.ellipse(R(x, 0.30, x + 0.26, 0.99), fill=(24, 22, 26, 255))
            d.ellipse(R(x + 0.075, 0.50, x + 0.185, 0.79), fill=(96, 90, 94, 255))
        d.polygon([P(0.01, 0.20), P(0.99, 0.44), P(0.98, 0.58), P(0.0, 0.34)], fill=(128, 88, 56, 255))
        d.polygon([P(0.05, 0.62), P(0.96, 0.04), P(0.99, 0.18), P(0.08, 0.76)], fill=(104, 70, 46, 255))
    return img.resize((w, h), Image.LANCZOS)


def draw_fx(img, kind, t, e):
    """Efek suasana di atas seluruh adegan. e = detik sejak efek dimulai."""
    W, H = img.size
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rnd = random.Random({"asap": 11, "bara": 23, "notif": 37}[kind])
    fade = max(0.0, min(1.0, e / 0.8))
    if kind == "asap":
        for _ in range(26):
            src = rnd.choice((0.16, 0.52, 0.86))
            q = (t * rnd.uniform(0.05, 0.09) + rnd.random()) % 1.0
            x = (src + 0.10 * q + 0.03 * math.sin(t + q * 7)) * W
            y = (0.56 - 0.52 * q) * H
            r = (0.025 + 0.11 * q) * W
            d.ellipse((x - r, y - r, x + r, y + r), fill=(32, 28, 32, int(120 * (1 - q) * fade)))
    elif kind == "bara":
        for _ in range(60):
            q = (t * rnd.uniform(0.07, 0.18) + rnd.random()) % 1.0
            x = (rnd.random() + 0.03 * math.sin(t * 2 + q * 12)) * W
            y = (0.92 - 0.78 * q) * H
            r = rnd.uniform(1.2, 3.2) * W / 540.0
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, rnd.randint(110, 190), 40, int(240 * (1 - q) * fade)))
    else:                                                       # notif: gelembung bagikan bermunculan, makin banyak
        for i in range(14):
            age = e - i * 0.32
            if age <= 0:
                break
            x = rnd.uniform(0.10, 0.90) * W
            y = rnd.uniform(0.16, 0.60) * H - min(age, 4.0) * 0.008 * H
            s = 0.075 * W * min(1.0, age / 0.2)
            d.rounded_rectangle((x - s, y - s * 0.55, x + s, y + s * 0.55), radius=int(s * 0.3), fill=(244, 247, 255, 215))
            d.ellipse((x - s * 0.8, y - s * 0.28, x - s * 0.24, y + s * 0.28), fill=(214, 60, 66, 235))
            d.rectangle((x - s * 0.08, y - s * 0.22, x + s * 0.72, y - s * 0.07), fill=(110, 122, 150, 235))
            d.rectangle((x - s * 0.08, y + s * 0.07, x + s * 0.46, y + s * 0.22), fill=(150, 160, 184, 235))
    img.paste(lay, (0, 0), lay)
