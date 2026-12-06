"""Animasi menulis (typewriter modern) tanpa OpenCV.

Mendukung style font terpusat (lihat storyvid/font_styles.py):
gradient, outline, glow, shadow, letter spacing, uppercase.

Gaya quote intro (bisa dikombinasikan): bg-shade (panel bayangan), left-border (garis kiri),
italic-quote (huruf miring). Ukuran font: otomatis sesuai jumlah karakter, atau manual.
"""
import math
import os
import random
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from . import fx_cv

from .easing import out_cubic
from .font_styles import get_style, resolve_font_file, DEFAULT_STYLE

ANIM_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ANIM_DIR)

TYPE_FADE_IN       = 0.20
TYPE_CURSOR_BLINK  = 0.55
TYPE_CURSOR_WIDTH  = 4
TYPE_CURSOR_MARGIN = 6
TYPE_LINE_HEIGHT   = 1.4
TYPE_MARGIN_RATIO  = 0.84
TYPE_BG_FALLBACK   = (12, 14, 20)
TYPE_CURSOR_COLOR  = (255, 255, 255)

QUOTE_PARTS        = ("bg-shade", "left-border", "italic-quote")
# Latar bentuk di belakang teks (menggantikan panel bayangan + border kiri). "" = tanpa latar bentuk.
# Statis (digambar sekali): bubble, splash, torn, sticky, brush, comic, glass.
# Bergerak (beberapa frame digambar di awal, lalu dipilih per waktu): fire (berkedip, berulang), blood (tetesan memanjang).
BACKDROPS          = ("bubble", "splash", "torn", "sticky", "brush", "comic", "glass", "fire", "blood")
BACKDROP_LABEL     = {"bubble": "Bubble chat", "splash": "Percikan air", "torn": "Kertas sobek",
                      "sticky": "Sticky note", "brush": "Sapuan kuas", "comic": "Ledakan komik",
                      "glass": "Kaca buram", "fire": "Api", "blood": "Darah"}
FIRE_FRAMES, FIRE_FPS   = 12, 12      # api: 12 frame berulang tiap 1 detik
BLOOD_FRAMES, BLOOD_GROW = 16, 2.4    # darah: 16 tahap panjang tetesan, tumbuh dalam 2,4 detik lalu diam
# Latar terang butuh teks gelap; latar biru/merah/gelap butuh teks terang. Brush memakai warna style apa adanya.
_BACKDROP_TEXT     = {
    "bubble": dict(fill=(28, 30, 40), gradient=None, outline=None, glow=None, shadow=(0, 0, 0)),
    "torn":   dict(fill=(32, 28, 24), gradient=None, outline=None, glow=None, shadow=(0, 0, 0)),
    "sticky": dict(fill=(60, 44, 8), gradient=None, outline=None, glow=None, shadow=(0, 0, 0)),
    "splash": dict(fill=(255, 255, 255), gradient=None, outline=(2, (8, 52, 110)), glow=None, shadow=(0, 2, 120)),
    "comic":  dict(fill=(28, 20, 14), gradient=None, outline=None, glow=None, shadow=(0, 0, 0)),
    "glass":  dict(fill=(255, 255, 255), gradient=None, outline=None, glow=None, shadow=(0, 2, 150)),
    "fire":   dict(fill=(255, 246, 225), gradient=None, outline=(2, (70, 12, 0)), glow=None, shadow=(0, 2, 170)),
    "blood":  dict(fill=(255, 238, 232), gradient=None, outline=(2, (40, 0, 0)), glow=None, shadow=(0, 2, 170)),
}

QUOTE_SHADE_ALPHA  = 140     # 0-255: gelap panel bayangan
ITALIC_SHEAR       = 0.22    # kemiringan huruf (sama dengan italic-quote narasi di renderer)
TYPE_PANEL_IN      = 0.40    # detik: panel bayangan memudar masuk
TYPE_BAR_GROW      = 0.55    # detik: border kiri memanjang dari atas ke bawah
INTRO_ANIMS        = ("typewriter", "word", "fade", "slide_up", "zoom", "blur_in")
DEFAULT_INTRO_ANIM = "typewriter"
INTRO_ANIM_LABEL   = {"typewriter": "Typewriter (ketik huruf)", "word": "Kata demi kata", "fade": "Fade (memudar)",
                      "slide_up": "Slide naik", "zoom": "Zoom masuk", "blur_in": "Blur ke fokus"}
AUTO_MAX_H_RATIO   = 0.46    # ukuran otomatis: tinggi blok teks maksimal (rasio tinggi layar)


def _get_video_size(path):
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0",
           "-show_entries", "stream=width,height", "-of", "csv=p=0", path]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    w, h = map(int, result.stdout.strip().split(","))
    return w, h


def _text_width(font, text):
    try:
        return font.getlength(text)
    except AttributeError:
        return font.getsize(text)[0]


def _wrap_text(text, font, max_width, letter_spacing=0):
    lines = []

    def _w(t):  # lebar teks termasuk jarak antar huruf (sama dengan saat digambar)
        return _text_width(font, t) + letter_spacing * len(t)

    for hard_line in text.split("\n"):
        words = hard_line.split(" ")
        if not words or words == [""]:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            if _w(cur + " " + w) <= max_width:
                cur = cur + " " + w
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def parse_quote(q):
    """Bagian quote yang aktif. None/'' = semua; 'none' atau list kosong = teks polos;
    'a,b' atau list = hanya bagian yang dikenal (urutan tetap)."""
    if q is None:
        return QUOTE_PARTS
    if isinstance(q, str):
        if not q.strip():
            return QUOTE_PARTS
        items = [x.strip().lower() for x in q.split(",")]
    else:
        items = [str(x).strip().lower() for x in q]
    return tuple(p for p in QUOTE_PARTS if p in items)


def parse_backdrop(b):
    """Nama latar bentuk yang valid (BACKDROPS), atau '' bila kosong/tak dikenal. Boleh berawalan 'bg-'."""
    b = str(b or "").strip().lower()
    if b.startswith("bg-"):
        b = b[3:]
    return b if b in BACKDROPS else ""


def _backdrop_style(style, backdrop):
    """Style teks yang disesuaikan dengan latar bentuk agar tetap terbaca (latar terang -> teks gelap)."""
    ov = _BACKDROP_TEXT.get(backdrop)
    return dict(style, **ov) if ov else style


def _load_font(font_path, size):
    if font_path:
        try:
            return ImageFont.truetype(font_path, size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _panel_pads(fs, panel):
    """(kiri, kanan, vertikal) padding panel quote dalam px; kiri sudah termasuk border + jarak."""
    return (fs * 1.05, fs * 0.70, fs * 0.45) if panel else (0.0, 0.0, 0.0)


def _text_max_width(w, fs, panel):
    pl, pr, _ = _panel_pads(fs, panel)
    return w * (0.90 if panel else TYPE_MARGIN_RATIO) - pl - pr


def _fits(text, font, w, h, letter_spacing=0, panel=False, max_h_ratio=0.80):
    """True bila semua baris muat lebar layar dan tinggi blok (termasuk panel) <= max_h_ratio tinggi."""
    fs = getattr(font, "size", 20)
    max_w = _text_max_width(w, fs, panel)
    lines = _wrap_text(text, font, int(max_w), letter_spacing)
    line_h = fs * TYPE_LINE_HEIGHT
    widest = max((_text_width(font, ln) + letter_spacing * len(ln) for ln in lines), default=0)
    pv = _panel_pads(fs, panel)[2]
    return widest <= max_w and len(lines) * line_h + 2 * pv <= h * max_h_ratio


def _build_layout(text, font, w, h, letter_spacing=0, panel=False, align_left=False):
    """Posisi tiap karakter + baris + kotak panel quote (dihitung SEKALI per render).

    Tanpa panel: tiap baris rata tengah (perilaku lama). Dengan panel: blok (border + teks) berada
    di tengah layar; teks rata kiri bila ada border kiri, selain itu rata tengah di dalam panel."""
    fs = getattr(font, "size", 20)
    line_h = fs * TYPE_LINE_HEIGHT
    lines = _wrap_text(text, font, int(_text_max_width(w, fs, panel)), letter_spacing)
    pl, pr, pv = _panel_pads(fs, panel)
    measured = []
    for line in lines:
        widths = [_text_width(font, ch) + letter_spacing for ch in line]
        measured.append((widths, sum(widths) - (letter_spacing if line else 0)))
    block_w = max((lw for _, lw in measured), default=0)
    y = (h - len(lines) * line_h) / 2
    px0 = (w - (pl + block_w + pr)) / 2
    tx0 = px0 + pl
    chars, rows = [], []
    for line, (widths, line_w) in zip(lines, measured):
        if panel:
            x = tx0 if align_left else tx0 + (block_w - line_w) / 2
        else:
            x = (w - line_w) / 2
        j0 = len(chars)
        for ch, cw in zip(line, widths):
            chars.append((ch, x, y))
            x += cw
        rows.append({"y": y, "j0": j0, "j1": len(chars)})
        y += line_h
    rect = None
    if panel and rows:
        rect = (px0, rows[0]["y"] + fs * 0.10 - pv, px0 + pl + block_w + pr, rows[-1]["y"] + fs * 1.10 + pv)
    return {"chars": chars, "rows": rows, "rect": rect, "fs": fs}


def _make_gradient(size, top_color, bottom_color):
    """Buat gradient vertikal RGB seukuran size."""
    w, h = size
    grad = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_color[0] + (bottom_color[0] - top_color[0]) * t)
        g = int(top_color[1] + (bottom_color[1] - top_color[1]) * t)
        b = int(top_color[2] + (bottom_color[2] - top_color[2]) * t)
        grad.putpixel((0, y), (r, g, b))
    return grad.resize((w, h))


def _quote_accent(style):
    """Warna border kiri: ujung gelap gradient style, atau warna isi."""
    g = style.get("gradient")
    return tuple(g[1]) if g else tuple(style.get("fill") or (255, 255, 255))


def _make_quote_panel(rect, fs, shade, bar, accent, backdrop=None):
    """Gambar panel quote SEKALI (RGBA): bayangan sudut membulat (sisi kiri rata bila ada border) + border kiri.
    Bila `backdrop` diisi (lihat BACKDROPS), panel diganti latar bentuk tersebut."""
    if backdrop:
        return _make_backdrop(backdrop, rect, fs, accent)
    x0, y0, x1, y1 = (int(round(v)) for v in rect)
    pw, ph = max(4, x1 - x0), max(4, y1 - y0)
    bar_w = max(3, int(round(fs * 0.11)))
    shade_img = None
    if shade:
        ss = 2                                       # supersampling agar tepi halus
        big = Image.new("RGBA", (pw * ss, ph * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(big)
        fill = (0, 0, 0, QUOTE_SHADE_ALPHA)
        r = int(fs * 0.28 * ss)
        d.rounded_rectangle((0, 0, pw * ss - 1, ph * ss - 1), radius=r, fill=fill)
        if bar:                                      # sisi kiri rata supaya menempel di border
            d.rectangle((0, 0, max(r, bar_w * ss), ph * ss - 1), fill=fill)
        shade_img = big.resize((pw, ph), Image.LANCZOS)
    bar_img = Image.new("RGBA", (bar_w, ph), tuple(accent) + (255,)) if bar else None
    return {"shade": shade_img, "bar": bar_img, "x": x0, "y": y0}


def _drop_shadow(img, dx, dy, blur, alpha):
    """Bayangan jatuh lembut di bawah `img` (RGBA); ukuran gambar tetap."""
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(img.getchannel("A").point(lambda v: int(v * alpha / 255.0)))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    moved = Image.new("RGBA", img.size, (0, 0, 0, 0))
    moved.paste(sh, (int(dx), int(dy)))
    return Image.alpha_composite(moved, img)


def _make_backdrop(kind, rect, fs, accent):
    """Latar bentuk di belakang teks (digambar SEKALI, RGBA, supersampling 2x): bubble | splash | torn | sticky | brush.
    Gambar lebih besar dari `rect` (ada margin untuk ekor/percikan/bayangan). Bentuk acak memakai seed tetap dari ukuran
    kotak, jadi hasilnya sama di setiap frame. Kembalian sama dengan _make_quote_panel (shade = gambar latar, bar = None)."""
    x0, y0, x1, y1 = (int(round(v)) for v in rect)
    pw, ph = max(4, x1 - x0), max(4, y1 - y0)
    if kind in ("comic", "glass", "fire", "blood"):        # latar tambahan: lihat _make_backdrop_ext
        return _make_backdrop_ext(kind, x0, y0, pw, ph, fs)
    m = max(8, int(fs * 0.9))
    ss = 2
    W, H = pw + 2 * m, ph + 2 * m
    rng = random.Random(pw * 7919 + ph * 104729)
    big = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    L, T, R, B = m * ss, m * ss, (m + pw) * ss, (m + ph) * ss
    u = fs * ss                                           # satuan ukuran = tinggi huruf
    if kind == "bubble":
        paper = (255, 255, 255, 242)
        d.rounded_rectangle((L, T, R, B), radius=int(u * 0.7), fill=paper,
                            outline=(0, 0, 0, 60), width=max(2, int(u * 0.04)))
        tx = L + int((R - L) * 0.16)                      # ekor gelembung di kiri bawah
        d.polygon([(tx, B - 3), (tx + int(u * 0.95), B - 3), (tx + int(u * 0.12), B + int(u * 0.75))], fill=paper)
        big = _drop_shadow(big, 0, 4 * ss, 5 * ss, 90)
    elif kind == "splash":
        col = (34, 138, 236, 228)
        d.rounded_rectangle((L, T, R, B), radius=int(u * 0.9), fill=col)
        for _ in range(max(14, int((pw + ph) / (fs * 0.35)))):          # tonjolan cipratan di tepi
            side = rng.choice("tbtblr")
            out = rng.uniform(-0.12, 0.3) * u               # jarak keluar dari tepi (negatif = sedikit ke dalam)
            if side == "t":
                cx, cy = rng.uniform(L, R), T - out
            elif side == "b":
                cx, cy = rng.uniform(L, R), B + out
            elif side == "l":
                cx, cy = L - out, rng.uniform(T, B)
            else:
                cx, cy = R + out, rng.uniform(T, B)
            r = rng.uniform(0.16, 0.45) * u
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        for _ in range(9):                                 # tetes kecil terlempar keluar
            ang = rng.uniform(0, 2 * math.pi)
            cx = (L + R) / 2 + math.cos(ang) * ((R - L) / 2 + rng.uniform(0.25, 0.7) * u)
            cy = (T + B) / 2 + math.sin(ang) * ((B - T) / 2 + rng.uniform(0.25, 0.7) * u)
            r = rng.uniform(0.07, 0.17) * u
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        d.ellipse((L + u * 0.3, T + u * 0.08, L + u * 1.7, T + u * 0.34), fill=(170, 220, 255, 110))   # kilau
    elif kind == "torn":
        paper = (251, 247, 236, 255)
        step = max(6, int(u * 0.22))
        top, bot = [], []
        x = L
        while x < R:
            top.append((x, T + rng.randint(-int(u * 0.12), int(u * 0.12))))
            x += step + rng.randint(0, step // 2)
        top.append((R, T + rng.randint(-int(u * 0.12), int(u * 0.12))))
        x = R
        while x > L:
            bot.append((x, B + rng.randint(-int(u * 0.12), int(u * 0.12))))
            x -= step + rng.randint(0, step // 2)
        bot.append((L, B + rng.randint(-int(u * 0.12), int(u * 0.12))))
        d.polygon(top + bot, fill=paper)
        big = _drop_shadow(big, 2 * ss, 5 * ss, 5 * ss, 120)
    elif kind == "sticky":
        d.rectangle((L, T, R, B), fill=(255, 233, 110, 255))
        d.rectangle((L, B - int(u * 0.16), R, B), fill=(240, 212, 80, 255))
        cx = (L + R) // 2
        d.rectangle((cx - int(u * 0.95), T - int(u * 0.42), cx + int(u * 0.95), T + int(u * 0.22)), fill=(235, 235, 235, 170))
        big = big.rotate(-2.2, resample=Image.BICUBIC)
        big = _drop_shadow(big, 3 * ss, 5 * ss, 5 * ss, 120)
    else:                                                  # brush: sapuan kuas gelap + goresan tipis beraksen
        dark = (12, 12, 14, 238)
        n = max(10, int((R - L) / (u * 0.25)))
        top, bot = [], []
        for i in range(n + 1):
            x = L - u * 0.5 + (R - L + u) * i / n
            taper = min(1.0, min(i, n - i) / (n * 0.12 + 1))
            top.append((x, T + (1 - taper) * (B - T) * 0.35 + rng.uniform(-0.12, 0.12) * u))
            bot.append((x, B - (1 - taper) * (B - T) * 0.35 + rng.uniform(-0.12, 0.12) * u))
        d.polygon(top + bot[::-1], fill=dark)
        ay = B + int(u * 0.14)
        d.polygon([(L + u * 0.6, ay), (R - u * 0.2, ay + u * 0.10), (R - u * 0.2, ay + u * 0.30), (L + u * 0.6, ay + u * 0.22)],
                  fill=tuple(accent) + (235,))
    img = big.resize((W, H), Image.LANCZOS)
    return {"shade": img, "bar": None, "x": x0 - m, "y": y0 - m}


def _flame(d, cx, base_y, width, height, lean, cols):
    """Satu lidah api: tiga lapis poligon runcing (luar merah, tengah jingga, inti kuning) dengan pangkal di base_y."""
    for sw, sh, col in ((1.0, 1.0, cols[0]), (0.66, 0.74, cols[1]), (0.34, 0.5, cols[2])):
        wk, hk = width * sw, height * sh
        n = 9
        left, right = [], []
        for j in range(n + 1):
            s = j / n
            half = wk / 2 * (1 - s) ** 0.9 * (1 + 0.25 * math.sin(s * math.pi))     # perut membulat lalu runcing
            sway = lean * s * s
            y = base_y - hk * s
            left.append((cx - half + sway, y))
            right.append((cx + half + sway, y))
        d.polygon(left + right[::-1], fill=col)


def _fire_frames(pw, ph, fs, rng):
    """Api: FIRE_FRAMES frame RGBA yang diputar berulang (panel gelap + lidah api di bawah dan di kedua sisi).
    Ujung lidah bawah dibatasi sampai tepi bawah padding panel, jadi tidak menutup teks. -> (frames, margin_kiri, margin_atas)"""
    ss = 2
    u = fs * ss
    ml = mr = int(fs * 0.6)
    mt, mb = int(fs * 0.3), int(fs * 1.25)
    W, H = pw + ml + mr, ph + mt + mb
    L, T, R, B = ml * ss, mt * ss, (ml + pw) * ss, (mt + ph) * ss
    body = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    ImageDraw.Draw(body).rounded_rectangle((L, T, R, B), radius=int(u * 0.5), fill=(22, 8, 6, 190),
                                           outline=(255, 120, 30, 210), width=max(2, int(u * 0.06)))
    tongues = []                                                   # (cx, y_pangkal, lebar, tinggi, miring, fase)
    ns = max(2, int((B - T) / (u * 1.1)))
    for side in (-1, 1):                                           # sisi kiri dan kanan, pangkal di tepi panel
        for _ in range(ns):
            by = rng.uniform(T + u * 1.0, B + u * 0.3)
            tongues.append((L - u * 0.05 if side < 0 else R + u * 0.05, by, rng.uniform(0.5, 0.8) * u,
                            rng.uniform(0.7, 1.0) * u, side * rng.uniform(0.15, 0.4) * u, rng.uniform(0, 6.283)))
    nb = max(5, int(pw / (fs * 0.55)))
    for i in range(nb):                                            # deretan lidah api bawah (di depan)
        tongues.append((L + (R - L) * (i + 0.5) / nb + rng.uniform(-0.15, 0.15) * u, B + u * 0.85,
                        rng.uniform(0.75, 1.15) * (R - L) / nb * 1.3, rng.uniform(0.9, 1.25) * u,
                        rng.uniform(-0.25, 0.25) * u, rng.uniform(0, 6.283)))
    cols = ((232, 40, 12, 235), (255, 140, 18, 240), (255, 224, 96, 245))
    frames = []
    for f in range(FIRE_FRAMES):
        fr = body.copy()
        fd = ImageDraw.Draw(fr)
        ang = 2 * math.pi * f / FIRE_FRAMES
        for cx, by, w, hh, lean, ph0 in tongues:
            k = 0.78 + 0.22 * math.sin(ang + ph0) + 0.06 * math.sin(2 * ang + 3 * ph0)
            _flame(fd, cx, by, w, hh * min(1.0, k), lean * (1 + 0.5 * math.sin(ang + ph0 * 1.7)), cols)
        frames.append(fr.resize((W, H), Image.LANCZOS))
    return frames, ml, mt


def _blood_frames(pw, ph, fs, rng):
    """Darah: BLOOD_FRAMES tahap; bercak merah tua dengan tetesan yang memanjang turun dari tepi atas
    (sebagian melewati tepi bawah). Tahap terakhir = tetesan penuh. -> (frames, margin_kiri, margin_atas)"""
    ss = 2
    u = fs * ss
    ml = mr = int(fs * 0.5)
    mt, mb = int(fs * 0.55), int(fs * 1.9)
    W, H = pw + ml + mr, ph + mt + mb
    L, T, R, B = ml * ss, mt * ss, (ml + pw) * ss, (mt + ph) * ss
    body_col, drip_col, gloss = (132, 10, 16, 242), (88, 2, 8, 250), (214, 56, 56, 120)
    body = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    bd = ImageDraw.Draw(body)
    bd.rounded_rectangle((L, T, R, B), radius=int(u * 0.35), fill=body_col)
    for _ in range(max(16, int((pw + ph) / (fs * 0.4)))):          # tonjolan tak rata di tepi bercak
        side = rng.choice("tblrtb")
        out = rng.uniform(-0.1, 0.25) * u
        if side == "t":
            cx, cy = rng.uniform(L, R), T - out
        elif side == "b":
            cx, cy = rng.uniform(L, R), B + out
        elif side == "l":
            cx, cy = L - out, rng.uniform(T, B)
        else:
            cx, cy = R + out, rng.uniform(T, B)
        r = rng.uniform(0.12, 0.38) * u
        bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=body_col)
    for _ in range(10):                                             # bintik cipratan di luar
        ang = rng.uniform(0, 2 * math.pi)
        cx = (L + R) / 2 + math.cos(ang) * ((R - L) / 2 + rng.uniform(0.15, 0.5) * u)
        cy = (T + B) / 2 + math.sin(ang) * ((B - T) / 2 + rng.uniform(0.15, 0.5) * u)
        r = rng.uniform(0.05, 0.14) * u
        bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=body_col)
    nd = max(4, int(pw / (fs * 0.9)))
    drips = []                                                      # (cx, lebar, panjang_maks, tunda 0..0.45)
    for i in range(nd):
        cx = L + (R - L) * (i + 0.5) / nd + rng.uniform(-0.3, 0.3) * u
        maxlen = max(0.5 * u, min((B - T) + rng.uniform(-0.1, 1.2) * u, (B - T) + 1.45 * u))
        drips.append((cx, rng.uniform(0.2, 0.42) * u, maxlen, rng.uniform(0.0, 0.45)))
    frames = []
    for f in range(BLOOD_FRAMES):
        p = f / max(1, BLOOD_FRAMES - 1)
        fr = body.copy()
        fd = ImageDraw.Draw(fr)
        for cx, w, maxlen, delay in drips:
            q = max(0.0, min(1.0, (p - delay) / (1.0 - 0.45)))
            ln = maxlen * (1 - (1 - q) ** 2.2)
            if ln < 2:
                continue
            y0, y1 = T - 0.15 * u, T + ln
            fd.ellipse((cx - w * 1.1, T - w * 0.6, cx + w * 1.1, T + w * 1.2), fill=drip_col)   # pangkal melebar
            fd.rectangle((cx - w / 2, y0, cx + w / 2, max(y0 + 1, y1 - w * 0.4)), fill=drip_col)
            fd.ellipse((cx - w * 0.65, y1 - w * 1.1, cx + w * 0.65, y1 + w * 0.5), fill=drip_col)  # ujung menggembung
            if ln > 0.8 * u:
                fd.rectangle((cx - w * 0.22, y0 + 0.3 * u, cx - w * 0.22 + max(2, w * 0.14), y1 - w), fill=gloss)
        frames.append(fr.resize((W, H), Image.LANCZOS))
    return frames, ml, mt


def _make_backdrop_ext(kind, x0, y0, pw, ph, fs):
    """Latar tambahan: comic (ledakan komik) | glass (kaca buram) | fire (api, bergerak) | blood (darah, bergerak).
    Kembalian sama dengan _make_backdrop; latar bergerak membawa 'frames' (+ 'loop'/'fps' atau 'grow'), kaca membawa 'glass'."""
    rng = random.Random(pw * 7919 + ph * 104729)
    if kind == "fire":
        frames, ox, oy = _fire_frames(pw, ph, fs, rng)
        return {"shade": frames[0], "bar": None, "x": x0 - ox, "y": y0 - oy, "frames": frames, "loop": True, "fps": FIRE_FPS}
    if kind == "blood":
        frames, ox, oy = _blood_frames(pw, ph, fs, rng)
        return {"shade": frames[0], "bar": None, "x": x0 - ox, "y": y0 - oy, "frames": frames, "loop": False,
                "grow": BLOOD_GROW}
    ss = 2
    if kind == "glass":
        m = max(6, int(fs * 0.35))
        W, H = pw + 2 * m, ph + 2 * m
        u = fs * ss
        box = (m * ss, m * ss, (m + pw) * ss, (m + ph) * ss)
        rad = int(u * 0.55)
        mask = Image.new("L", (W * ss, H * ss), 0)
        ImageDraw.Draw(mask).rounded_rectangle(box, radius=rad, fill=255)
        edge = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
        ed = ImageDraw.Draw(edge)
        ed.rounded_rectangle(box, radius=rad, fill=(10, 12, 20, 70), outline=(255, 255, 255, 175), width=max(2, int(u * 0.05)))
        ed.rounded_rectangle((box[0] + u * 0.08, box[1] + u * 0.08, box[2] - u * 0.08, box[1] + (box[3] - box[1]) * 0.45),
                             radius=int(rad * 0.8), fill=(255, 255, 255, 30))        # kilau separuh atas
        return {"shade": edge.resize((W, H), Image.LANCZOS), "bar": None, "x": x0 - m, "y": y0 - m,
                "glass": {"mask": mask.resize((W, H), Image.LANCZOS), "blur": max(2.0, fs * 0.32)}}
    # comic: bintang bergerigi (ledakan POW), tiga lapis: bayangan hitam, tepi merah, isi kuning
    rxo, ryo = pw / 2 * 1.12 + fs * 0.55, ph / 2 * 1.3 + fs * 0.65
    mx, my = int(rxo * 1.12 - pw / 2 + fs * 0.3), int(ryo * 1.12 - ph / 2 + fs * 0.3)
    W, H = pw + 2 * mx, ph + 2 * my
    cx, cy = W * ss / 2, H * ss / 2
    n = max(14, min(34, int((pw + ph) / (fs * 0.5))))
    ks = []
    for i in range(2 * n):
        ks.append((2 * math.pi * i / (2 * n) + rng.uniform(-0.04, 0.04),
                   rng.uniform(0.96, 1.12) if i % 2 == 0 else rng.uniform(0.74, 0.82)))
    big = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    u = fs * ss
    for scale, dx, dy, col in ((1.0, 0.08 * u, 0.1 * u, (20, 20, 20, 255)), (1.0, 0, 0, (222, 34, 46, 255)),
                               (0.9, 0, 0, (255, 224, 60, 255))):
        d.polygon([(cx + dx + rxo * ss * scale * k * math.cos(a), cy + dy + ryo * ss * scale * k * math.sin(a))
                   for a, k in ks], fill=col)
    big = _drop_shadow(big, 3 * ss, 5 * ss, 5 * ss, 110)
    return {"shade": big.resize((W, H), Image.LANCZOS), "bar": None, "x": x0 - mx, "y": y0 - my}


def _apply_glass(src, dst, panel, g, a):
    """Kaca buram: area di belakang panel diburamkan (diperkecil 4x agar cepat) lalu ditempel dengan mask membulat."""
    x, y = panel["x"], panel["y"]
    mask = g["mask"]
    w, h = mask.size
    bx0, by0, bx1, by1 = max(0, x), max(0, y), min(src.width, x + w), min(src.height, y + h)
    if bx1 <= bx0 or by1 <= by0:
        return
    region = src.crop((bx0, by0, bx1, by1)).convert("RGB")
    rw, rh = region.size
    small = region.resize((max(1, rw // 4), max(1, rh // 4)), Image.BILINEAR).filter(
        ImageFilter.GaussianBlur(max(1.0, g["blur"] / 4)))
    blurred = small.resize((rw, rh), Image.BILINEAR).convert("RGBA")
    m = mask.crop((bx0 - x, by0 - y, bx1 - x, by1 - y))
    blurred.putalpha(m if a >= 0.999 else m.point(lambda v: int(v * a)))
    _composite_at(dst, blurred, bx0, by0)


def _scale_alpha(img, a):
    r, g, b, al = img.split()
    return Image.merge("RGBA", (r, g, b, al.point(lambda v: int(v * a))))


def intro_cue_times(anim, text, typing_duration):
    """Waktu (detik sejak mulai animasi) bunyi pendamping animasi intro selain typewriter:
    kata demi kata = satu 'pop' per kata; lainnya = satu bunyi di awal."""
    if anim == "word":
        n = max(1, len(str(text).split()))
        return [min(typing_duration, i / float(n) * typing_duration / 0.92) for i in range(n)]
    return [0.0]


def _word_units(chars):
    """[(awal, akhir_eksklusif)] indeks karakter tiap kata (dari posisi karakter layout)."""
    units, start = [], None
    for j, (ch, _x, _y) in enumerate(chars):
        if ch.strip():
            if start is None:
                start = j
        elif start is not None:
            units.append((start, j))
            start = None
    if start is not None:
        units.append((start, len(chars)))
    return units


def _transform_layer(layer, anim, e, w, h):
    """Animasi non-berurutan pada layer teks penuh: e 0..1 (sudah di-ease)."""
    if e >= 0.999:
        return layer
    out = layer
    if anim == "blur_in":
        out = out.filter(ImageFilter.GaussianBlur(max(0.1, (1.0 - e) * 22 * w / 720.0)))
    elif anim == "zoom":
        sc = 1.0 + 0.5 * (1.0 - e)
        big = layer.resize((int(w * sc), int(h * sc)), Image.BILINEAR)
        ox, oy = (big.width - w) // 2, (big.height - h) // 2
        out = big.crop((ox, oy, ox + w, oy + h))
    elif anim == "slide_up":
        out = ImageChops.offset(layer, 0, int((1.0 - e) * 0.07 * h))
    return _scale_alpha(out, max(0.0, min(1.0, e)))


def _composite_at(base_rgba, img, x, y):
    """alpha_composite yang aman bila img melewati tepi base."""
    W, H = base_rgba.size
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(img.width, W - x), min(img.height, H - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    base_rgba.alpha_composite(img.crop((sx0, sy0, sx1, sy1)), (x + sx0, y + sy0))


ENTER_T = 0.65       # detik: lama efek kartu masuk (pop / flip / fold / blur)


def enter_card(layer, mode, u):
    """Efek KARTU MASUK pada layer RGBA transparan seukuran layar (panel + teks sekaligus), progres u 0-1.
    mode: pop | flip | fold | blur (sama dengan kartu papan 2D); kosong / none / u >= 1 = tanpa perubahan."""
    mode = str(mode or "").strip().lower()
    if mode in ("", "none") or u >= 1.0:
        return layer
    empty = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    if u <= 0.0:
        return empty
    bb = layer.getbbox()
    if not bb:
        return layer
    spr = layer.crop(bb)
    if mode == "pop":
        x = u - 1.0
        e = 1.0 + 2.70158 * x ** 3 + 1.70158 * x * x           # ease-out-back: membesar sedikit lewat lalu menetap
        sc = max(0.05, 0.78 + 0.22 * e)
        nw, nh = max(1, int(spr.width * sc)), max(1, int(spr.height * sc))
        spr = _scale_alpha(spr.resize((nw, nh), Image.BILINEAR), min(1.0, u * 2.6))
        px, py = bb[0] + (bb[2] - bb[0] - nw) // 2, bb[1] + (bb[3] - bb[1] - nh) // 2
    else:
        try:
            res = fx_cv.enter_sprite(spr, mode, u)
        except Exception:      # noqa: BLE001  efek gagal -> kartu tampil biasa
            return layer
        if res is None:
            return empty
        spr, dx, dy = res
        px, py = bb[0] + dx, bb[1] + dy
    _composite_at(empty, spr, int(px), int(py))
    return empty


def _apply_quote_panel(base_rgba, panel, t, bg=None):
    """Panel memudar masuk dan border kiri memanjang ke bawah (t = detik sejak teks mulai).
    Latar bergerak (api/darah) memilih frame menurut t; kaca buram memburamkan `bg` (default: base_rgba sendiri,
    dipakai bila panel digambar di layer transparan yang latarnya terpisah)."""
    fade = out_cubic(min(1.0, t / TYPE_PANEL_IN))
    glass = panel.get("glass")
    if glass is not None:
        _apply_glass(base_rgba if bg is None else bg, base_rgba, panel, glass, fade)
    frames = panel.get("frames")
    if frames:
        if panel.get("loop"):
            idx = int(max(0.0, t) * panel["fps"]) % len(frames)
        else:
            idx = min(len(frames) - 1, int(max(0.0, t) / panel["grow"] * (len(frames) - 1)))
        fr = frames[idx]
        _composite_at(base_rgba, fr if fade >= 0.999 else _scale_alpha(fr, fade), panel["x"], panel["y"])
        return
    if panel["shade"] is not None:
        a = out_cubic(min(1.0, t / TYPE_PANEL_IN))
        sh = panel["shade"] if a >= 0.999 else _scale_alpha(panel["shade"], a)
        _composite_at(base_rgba, sh, panel["x"], panel["y"])
    if panel["bar"] is not None:
        g = out_cubic(min(1.0, t / TYPE_BAR_GROW))
        bar = panel["bar"]
        hh = max(1, int(round(bar.height * g)))
        _composite_at(base_rgba, bar.crop((0, 0, bar.width, hh)) if hh < bar.height else bar,
                      panel["x"], panel["y"])


def _shear_rows(mask, rows, fs, upto=None, k=ITALIC_SHEAR):
    """Miringkan huruf PER BARIS (mask 'L', in-place): garis dasar tiap baris diam, bagian atas bergeser
    ke kanan. Hanya baris yang sudah mulai diketik (j0 <= upto) yang diproses."""
    W, H = mask.size
    for row in rows:
        if upto is not None and row["j0"] > upto:
            break
        y0, y1 = max(0, int(row["y"] - 0.15 * fs)), min(H, int(row["y"] + 1.25 * fs) + 1)
        if y1 <= y0:
            continue
        pivot = row["y"] + 0.85 * fs - y0
        band = mask.crop((0, y0, W, y1)).transform(
            (W, y1 - y0), Image.AFFINE, (1, k, -k * pivot, 0, 1, 0), resample=Image.BICUBIC)
        mask.paste(band, (0, y0))


def _composite_glow(base_rgba, text_rgba, radius, alpha):
    if radius <= 0 or alpha <= 0:
        return Image.alpha_composite(base_rgba, text_rgba)
    glow = text_rgba.filter(ImageFilter.GaussianBlur(radius))
    r, g, b, a = glow.split()
    a = a.point(lambda v: int(v * alpha / 255))
    glow = Image.merge("RGBA", (r, g, b, a))
    base_rgba = Image.alpha_composite(base_rgba, glow)
    return Image.alpha_composite(base_rgba, text_rgba)


def _render_text_layer(text, style, w, h, font, typed_count, fade_frac, shadow_override=None,
                       layout=None, italic=False):
    """Render layer RGBA berisi teks yang sudah diketik (dengan gradient/outline).
    typed_count: jumlah karakter yang tampil penuh.
    fade_frac:   0..1 untuk karakter ke-(typed_count+1) yang sedang fade-in.
    """
    text_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if typed_count <= 0 and fade_frac <= 0:
        return text_layer, None

    letter_spacing = style.get("letter_spacing", 0)
    char_positions = layout["chars"]
    n = len(char_positions)
    if n == 0:
        return text_layer, None

    # Mask: alpha putih untuk tiap karakter yang sudah tampil
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)

    last_xy = None
    for j, (ch, cx, cy) in enumerate(char_positions):
        if j < typed_count:
            a = 255
        elif j == typed_count and fade_frac > 0:
            a = int(255 * out_cubic(fade_frac))
        else:
            break
        if ch.strip():
            md.text((cx, cy), ch, font=font, fill=a)
        last_xy = (cx + _text_width(font, ch) + letter_spacing, cy)
    if italic:
        _shear_rows(mask, layout["rows"], layout["fs"], upto=typed_count)

    # Outline (jika ada): gambar stroke ke mask terpisah, komposit sebelum fill
    outline = style.get("outline")
    if outline:
        ow, ocolor = outline
        ow = max(1, int(ow * w / 720))
        outline_mask = Image.new("L", (w, h), 0)
        od = ImageDraw.Draw(outline_mask)
        for j, (ch, cx, cy) in enumerate(char_positions):
            if j < typed_count:
                a = 255
            elif j == typed_count and fade_frac > 0:
                a = int(255 * out_cubic(fade_frac))
            else:
                break
            if ch.strip():
                od.text((cx, cy), ch, font=font, fill=a,
                        stroke_width=ow, stroke_fill=a)
        if italic:
            _shear_rows(outline_mask, layout["rows"], layout["fs"], upto=typed_count)
        outline_layer = Image.new("RGBA", (w, h), ocolor + (255,))
        outline_layer.putalpha(outline_mask)
        text_layer = Image.alpha_composite(text_layer, outline_layer)

    # Fill: gradient atau solid
    grad = style.get("gradient")
    if grad:
        fill_img = _make_gradient((w, h), grad[0], grad[1]).convert("RGBA")
        fill_img.putalpha(mask)
        text_layer = Image.alpha_composite(text_layer, fill_img)
    else:
        fill_layer = Image.new("RGBA", (w, h), tuple(style["fill"]) + (255,))
        fill_layer.putalpha(mask)
        text_layer = Image.alpha_composite(text_layer, fill_layer)

    # Shadow: pakai mask yang sama, geser, blur tipis
    sh = shadow_override if shadow_override is not None else style.get("shadow")
    if sh:
        sx, sy, salpha = sh
        if salpha > 0:
            sh_mask = mask.filter(ImageFilter.GaussianBlur(1.5))
            sh_layer = Image.new("RGBA", (w, h), (0, 0, 0, salpha))
            sh_layer.putalpha(sh_mask.point(lambda v: int(v * salpha / 255)))
            sh_layer = ImageChops.offset(sh_layer, sx, sy)
            text_layer = Image.alpha_composite(sh_layer, text_layer)

    return text_layer, last_xy


def render_handwriting(text, out_path, w, h, fps, duration=5.0,
                       bg_image=None,
                       font_name=None, font_size=None,
                       bg_color=TYPE_BG_FALLBACK, color=None,
                       hold=0.0, cursor=True, glow=None, shadow=None,
                       style_id=None, quote=None, font_size_pct=None,
                       lead_frames=0, tail_frames=0, typing_frames_n=None, bg_fx=None, anim=None, backdrop=None, enter=None):
    """Render typewriter modern dengan style font.

    - style_id: id dari storyvid.font_styles.FONT_STYLES (default 'elegant_white')
    - quote:    gaya quote intro, lihat parse_quote(): None = semua (bg-shade, left-border, italic-quote),
                'none' = teks polos, atau kombinasi 'bg-shade,left-border'
    - font_size / font_size_pct: ukuran manual (px absolut / persen lebar video). Keduanya None =
                OTOMATIS: ukuran terbesar yang masih muat, jadi makin banyak karakter makin kecil
                (batas atas mengikuti style). Ukuran manual tetap dikecilkan bila keluar layar.
    - bg_image: GAMBAR DIAM latar (video / frame animasi tidak didukung)
    - lead_frames / tail_frames: frame latar saja SEBELUM mengetik dan frame latar + teks lengkap SESUDAH mengetik;
                ikut ditulis ke video (total = lead + mengetik + tail), jadi efek latar berjalan terus tanpa putus
    - typing_frames_n: jumlah frame fase mengetik (default int(duration * fps))
    - bg_fx:    fungsi (gambar RGB, detik_dari_awal, nomor_frame) -> gambar RGB; efek latar per frame
                (animasi area AI + cinematic). Hanya latar yang dianimasikan, teks tetap tajam.
    - anim:     gaya animasi teks (INTRO_ANIMS): typewriter (bawaan) | word | fade | slide_up | zoom | blur_in
    - glow:     override (radius, alpha) — None = pakai style
    - shadow:   override (dx, dy, alpha) — None = pakai style
    - cursor:   bool
    - font_name: override nama file font (style menang jika font_file diset)
    """
    anim = anim if anim in INTRO_ANIMS else DEFAULT_INTRO_ANIM
    if anim != "typewriter":
        cursor = False            # kursor hanya untuk typewriter
    style = get_style(style_id or DEFAULT_STYLE)
    backdrop = parse_backdrop(backdrop)
    style = _backdrop_style(style, backdrop)
    parts = parse_quote(quote)
    shade, bar, italic = "bg-shade" in parts, "left-border" in parts, "italic-quote" in parts
    if backdrop:
        shade = bar = False                  # latar bentuk menggantikan panel bayangan + border kiri
    panel_on = shade or bar or bool(backdrop)

    # --- Uppercase ---
    if style.get("uppercase"):
        text = text.upper()

    # --- Font ---
    font_path = resolve_font_file(style.get("font_file"), font_name, ROOT)
    ls = style.get("letter_spacing", 0)
    if font_size is None and font_size_pct:
        font_size = max(12, int(w * float(font_size_pct) / 100.0))
    if font_size is None:
        # OTOMATIS: pencarian biner ukuran terbesar yang muat (lebar layar, tinggi blok <= AUTO_MAX_H_RATIO)
        lo, hi = max(12, int(w * 0.032)), max(14, int(w * style.get("font_size", 0.078) * 1.2))
        best = lo
        while lo <= hi:
            mid = (lo + hi) // 2
            if _fits(text, _load_font(font_path, mid), w, h, ls, panel_on, AUTO_MAX_H_RATIO):
                best, lo = mid, mid + 1
            else:
                hi = mid - 1
        font_size = best
    font = _load_font(font_path, font_size)

    # --- Pengaman: kecilkan sampai semua baris muat di layar (tidak keluar layar) ---
    while font_size > 12 and not _fits(text, font, w, h, ls, panel_on, 0.80):
        font_size = max(12, font_size - 2)
        font = _load_font(font_path, font_size)

    # --- Background gambar diam (atau warna polos) ---
    bg_img = None
    if bg_image and os.path.exists(bg_image):
        try:
            bg_img = ImageOps.exif_transpose(Image.open(bg_image)).convert("RGB")
            bg_img = ImageOps.fit(bg_img, (w, h))
        except Exception:
            bg_img = None
    if bg_img is None:
        bg_img = Image.new("RGB", (w, h), bg_color)

    # --- Timeline ---
    lead_frames, tail_frames = max(0, int(lead_frames)), max(0, int(tail_frames))
    typing_total = max(1, int(typing_frames_n) if typing_frames_n else int(duration * fps))
    hold_frames = max(0, int(max(0.0, hold) * fps))
    typing_frames = max(1, typing_total - hold_frames)
    total_frames = lead_frames + typing_total + tail_frames

    # Posisi karakter + panel quote: dihitung sekali per render, bukan tiap frame
    layout = _build_layout(text, font, w, h, ls, panel_on, align_left=bar)
    n_chars = len(layout["chars"]) or 1
    panel = (_make_quote_panel(layout["rect"], layout["fs"], shade, bar, _quote_accent(style), backdrop or None)
             if panel_on and layout["rect"] else None)

    units = _word_units(layout["chars"]) if anim == "word" else None
    fade_frames = max(1, int(TYPE_FADE_IN * fps))
    blink_frames = max(1, int(TYPE_CURSOR_BLINK * fps))
    cursor_w = max(2, int(TYPE_CURSOR_WIDTH * w / 720))
    cursor_h = int(getattr(font, "size", 20) * 1.05)

    # --- Glow override ---
    glow_cfg = glow if glow is not None else style.get("glow")

    # --- Buka ffmpeg ---
    tmp_no_audio = out_path + ".noaudio.mp4"
    if os.path.exists(tmp_no_audio):
        os.remove(tmp_no_audio)

    proc = None
    rc = -1
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
           "-r", str(fps), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-pix_fmt", "yuv420p", tmp_no_audio]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    full_cache = []

    try:
        for gi in range(total_frames):
            i = max(0, gi - lead_frames)          # nomor frame sejak mengetik mulai (lead: 0)
            if gi < lead_frames:
                t = 0.0
            elif i < typing_frames:
                t = i / max(1, typing_frames - 1)
            else:
                t = 1.0
            if anim == "typewriter":
                typed_f = out_cubic(t) * n_chars
                k = int(typed_f)
                frac = typed_f - k
                if k >= n_chars and frac <= 0 and full_cache:      # teks sudah lengkap (fase tail): pakai ulang
                    text_layer, last_xy = full_cache[0].copy(), full_cache[1]
                else:
                    text_layer, last_xy = _render_text_layer(
                        text, style, w, h, font, k, frac,
                        shadow_override=shadow, layout=layout, italic=italic,
                    )
                    if k >= n_chars and frac <= 0:
                        full_cache[:] = [text_layer.copy(), last_xy]
            else:
                last_xy = None
                if anim == "word" and units and t < 1.0 and gi >= lead_frames:
                    nu = len(units)
                    u = min(float(nu), t / 0.92 * nu)
                    ui = int(u)
                    fr = u - ui
                    prev_k = units[ui - 1][1] if ui > 0 else 0
                    cur_k = units[ui][1] if ui < nu else prev_k
                    text_layer, _x = _render_text_layer(text, style, w, h, font, prev_k, 0.0,
                                                        shadow_override=shadow, layout=layout, italic=italic)
                    if cur_k > prev_k:
                        cur_layer, _x = _render_text_layer(text, style, w, h, font, cur_k, 0.0,
                                                           shadow_override=shadow, layout=layout, italic=italic)
                        text_layer = Image.alpha_composite(text_layer, _scale_alpha(cur_layer, out_cubic(min(1.0, fr * 1.6))))
                else:
                    if not full_cache:
                        lyr, lxy = _render_text_layer(text, style, w, h, font, n_chars, 0.0,
                                                      shadow_override=shadow, layout=layout, italic=italic)
                        full_cache[:] = [lyr, lxy]
                    if anim == "word":
                        e = 0.0 if gi < lead_frames else 1.0
                    else:
                        e = 0.0 if gi < lead_frames else out_cubic(min(1.0, t / 0.65))
                    text_layer = (full_cache[0].copy() if (anim == "word" and e >= 1.0) else
                                  _transform_layer(full_cache[0], anim, e, w, h))
                    if anim == "word" and e < 1.0:
                        text_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))

            # --- Latar gambar diam + efek per frame (animasi area AI + cinematic) ---
            bg_cur = bg_img
            if bg_fx is not None:
                bg_cur = bg_fx(bg_img.copy(), gi / fps, gi)

            # --- Cursor berkedip (selalu aktif) ---

            # --- Cursor berkedip (tanpa clamp, selalu berosilasi) ---
            if cursor and last_xy is not None:
                # Fase blink: 0..pi tiap siklus. cos: 1 -> -1 -> 1
                phase = (i / max(1, blink_frames)) * math.pi
                osc = 0.5 + 0.5 * math.cos(phase)
                # Alpha 90..255 — TIDAK pernah hilang total, TIDAK di-clamp saat mengetik
                cursor_alpha = int(90 + 165 * osc)
                # Tambahan: kalau ada fase hold minimal, cursor sedikit lebih tegas
                if i >= typing_frames and i < typing_frames + hold_frames:
                    cursor_alpha = max(cursor_alpha, 160)
                cx0 = last_xy[0] + TYPE_CURSOR_MARGIN
                cy0 = last_xy[1]
                cd = ImageDraw.Draw(text_layer)
                if italic:   # kursor ikut miring (pangkal di garis dasar, sama dengan huruf)
                    fs_ = layout["fs"]
                    st_, sb_ = ITALIC_SHEAR * 0.85 * fs_, ITALIC_SHEAR * (0.85 * fs_ - cursor_h)
                    cd.polygon([(cx0 + st_, cy0), (cx0 + st_ + cursor_w, cy0),
                                (cx0 + sb_ + cursor_w, cy0 + cursor_h), (cx0 + sb_, cy0 + cursor_h)],
                               fill=(*TYPE_CURSOR_COLOR, cursor_alpha))
                else:
                    cd.rectangle(
                        [cx0, cy0, cx0 + cursor_w, cy0 + cursor_h],
                        fill=(*TYPE_CURSOR_COLOR, cursor_alpha),
                    )


            # --- Komposit: bg -> panel quote -> text (glow) ---
            base_rgba = bg_cur.convert("RGBA")
            _eu = (i / fps) / ENTER_T if gi >= lead_frames else 0.0
            if enter and str(enter) != "none" and _eu < 1.0:   # efek kartu masuk: panel + teks dibungkus satu layer
                over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                if panel is not None and gi >= lead_frames:
                    _apply_quote_panel(over, panel, i / fps, bg=base_rgba)
                if glow_cfg:
                    over = _composite_glow(over, text_layer, glow_cfg[0], glow_cfg[1])
                else:
                    over = Image.alpha_composite(over, text_layer)
                frame = Image.alpha_composite(base_rgba, enter_card(over, enter, _eu))
            else:
                if panel is not None and gi >= lead_frames:       # panel quote baru muncul saat mengetik mulai
                    _apply_quote_panel(base_rgba, panel, i / fps)
                if glow_cfg:
                    frame = _composite_glow(base_rgba, text_layer, glow_cfg[0], glow_cfg[1])
                else:
                    frame = Image.alpha_composite(base_rgba, text_layer)

            proc.stdin.write(frame.convert("RGB").tobytes())

    except BrokenPipeError as e:
        if proc is not None:
            proc.wait()
        raise RuntimeError("ffmpeg berhenti tiba-tiba saat render teks") from e
    finally:
        if proc is not None:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            rc = proc.wait()
    if rc != 0:
        if os.path.exists(tmp_no_audio):
            os.remove(tmp_no_audio)
        raise RuntimeError("ffmpeg gagal render animasi teks")

    if os.path.exists(out_path):
        os.remove(out_path)
    os.rename(tmp_no_audio, out_path)
    if os.path.exists(tmp_no_audio):
        os.remove(tmp_no_audio)


def iter_video_frames(path, w=None, h=None):
    if w is None or h is None:
        w, h = _get_video_size(path)
    frame_size = w * h * 3
    cmd = ["ffmpeg", "-v", "error", "-i", path]
    if w and h:
        cmd += ["-vf", f"scale={w}:{h}"]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            data = proc.stdout.read(frame_size)
            if not data or len(data) < frame_size:
                break
            yield data
    finally:
        proc.stdout.close()
        proc.wait()


# ============================================================
# Kartu quote (dipakai hook pembuka video dan pembuka scene bergaya quote)
# ============================================================
QCARD_IN  = 0.65     # detik: animasi masuk teks non-berurutan
QCARD_OUT = 0.35     # detik: memudar keluar di akhir kartu


class QuoteCard:
    """Teks quote besar (panel BG shade + border kiri + huruf miring, sama dengan quote intro) yang digambar
    di atas gambar apa pun. Tata letak dihitung SEKALI; `apply(img, t, dur)` menggambar kartu pada waktu t
    (detik sejak kartu mulai) dan memudar keluar di akhir `dur`.

    - style_id / quote / font_name / font_size_pct: sama dengan render_handwriting
    - label: teks kecil di atas panel (mis. judul scene); kosong = tanpa label
    - max_h_ratio: batas tinggi blok teks (rasio tinggi layar)"""

    def __init__(self, text, w, h, style_id=None, quote=None, font_name=None, font_size_pct=None,
                 label=None, max_h_ratio=AUTO_MAX_H_RATIO, backdrop=None):
        self.w, self.h = int(w), int(h)
        backdrop = parse_backdrop(backdrop)
        self.style = _backdrop_style(get_style(style_id or DEFAULT_STYLE), backdrop)
        parts = parse_quote(quote)
        self.shade, self.bar, self.italic = "bg-shade" in parts, "left-border" in parts, "italic-quote" in parts
        if backdrop:
            self.shade = self.bar = False            # latar bentuk menggantikan panel bayangan + border kiri
        panel_on = self.shade or self.bar or bool(backdrop)
        text = str(text or "").strip()
        if self.style.get("uppercase"):
            text = text.upper()
        self.text = text
        font_path = resolve_font_file(self.style.get("font_file"), font_name, ROOT)
        self.ls = self.style.get("letter_spacing", 0)
        if font_size_pct:
            fs0 = max(12, int(self.w * float(font_size_pct) / 100.0))
        else:
            lo, hi = max(12, int(self.w * 0.032)), max(14, int(self.w * self.style.get("font_size", 0.078) * 1.2))
            fs0 = lo
            while lo <= hi:
                mid = (lo + hi) // 2
                if _fits(text, _load_font(font_path, mid), self.w, self.h, self.ls, panel_on, max_h_ratio):
                    fs0, lo = mid, mid + 1
                else:
                    hi = mid - 1
        font = _load_font(font_path, fs0)
        while fs0 > 12 and not _fits(text, font, self.w, self.h, self.ls, panel_on, 0.80):
            fs0 = max(12, fs0 - 2)
            font = _load_font(font_path, fs0)
        self.font = font
        self.layout = _build_layout(text, font, self.w, self.h, self.ls, panel_on, align_left=self.bar)
        self.n_chars = len(self.layout["chars"]) or 1
        self.panel = (_make_quote_panel(self.layout["rect"], self.layout["fs"], self.shade, self.bar,
                                        _quote_accent(self.style), backdrop or None)
                      if panel_on and self.layout["rect"] else None)
        self.units = _word_units(self.layout["chars"])
        self._cache = {}
        self.label_layer = self._make_label(label, font_path) if label else None

    def _make_label(self, label, font_path):
        """Label kecil rata dengan teks quote, tepat di atas panel (atau di atas baris pertama)."""
        label = str(label).strip().upper()
        if not label:
            return None
        fs = max(12, int(self.layout["fs"] * 0.42))
        font = _load_font(font_path, fs)
        rect = self.layout["rect"]
        first_y = self.layout["rows"][0]["y"] if self.layout["rows"] else self.h * 0.4
        if rect:
            x = rect[0] + (self.layout["fs"] * 1.05 if self.bar else self.layout["fs"] * 0.5)
            y = rect[1] - fs * 1.9
        else:
            x = (self.w - _text_width(font, label)) / 2
            y = first_y - fs * 2.0
        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        col = _quote_accent(self.style)
        d.text((max(4, x), max(4, y)), label, font=font, fill=tuple(col) + (255,),
               stroke_width=max(1, fs // 14), stroke_fill=(0, 0, 0, 200))
        return layer

    def _layer(self, k, frac=0.0):
        key = (k, int(frac * 10))
        hit = self._cache.get(key)
        if hit is None:
            hit, _xy = _render_text_layer(self.text, self.style, self.w, self.h, self.font, k, frac,
                                          layout=self.layout, italic=self.italic)
            if len(self._cache) > 400:
                self._cache.clear()
            self._cache[key] = hit
        return hit

    def apply(self, img, t, dur, anim=None, glow=None, reveal=None, enter=None):
        """Gambar kartu pada `img` (RGB) untuk waktu t; kembalikan gambar RGB baru.
        reveal: lama (detik) teks muncul untuk typewriter / kata demi kata (default: otomatis dari dur)."""
        anim = anim if anim in INTRO_ANIMS else "fade"
        w, h = self.w, self.h
        out_a = max(0.0, min(1.0, (dur - t) / QCARD_OUT)) if dur > 0 else 1.0
        n = self.n_chars
        if anim == "typewriter":
            span = max(0.3, reveal if reveal else min(2.4, dur * 0.55))
            f = out_cubic(t / span) * n
            k = int(f)
            layer = self._layer(min(n, k), (f - k) if k < n else 0.0)
        elif anim == "word" and self.units:
            span = max(0.3, reveal if reveal else min(2.4, dur * 0.60))
            nu = len(self.units)
            u = min(float(nu), (t / span) * nu)
            ui = int(u)
            fr = u - ui
            prev_k = self.units[ui - 1][1] if ui > 0 else 0
            cur_k = self.units[ui][1] if ui < nu else prev_k
            layer = self._layer(prev_k)
            if cur_k > prev_k:
                layer = Image.alpha_composite(layer, _scale_alpha(self._layer(cur_k), out_cubic(min(1.0, fr * 1.6))))
        else:
            e = out_cubic(min(1.0, t / QCARD_IN))
            layer = _transform_layer(self._layer(n), anim, e, w, h)
        base = img.convert("RGBA")
        over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if self.panel is not None:
            _apply_quote_panel(over, self.panel, t, bg=base)
        if self.label_layer is not None:
            over = Image.alpha_composite(over, _scale_alpha(self.label_layer, out_cubic(min(1.0, t / 0.4))))
        g = glow if glow is not None else self.style.get("glow")
        if g:
            over = _composite_glow(over, layer, g[0], g[1])
        else:
            over = Image.alpha_composite(over, layer)
        if enter:
            over = enter_card(over, enter, t / ENTER_T)
        if out_a < 1.0:
            over = _scale_alpha(over, out_a)
        return Image.alpha_composite(base, over).convert("RGB")


class RecapCard:
    """Kartu ringkasan akhir video: panel gelap, judul kecil beraksen, lalu poin bernomor yang muncul satu per satu.
    Tata letak dihitung SEKALI; `apply(img, t, dur, times)` menggambar kartu pada waktu t (detik sejak kartu mulai).
    times = detik muncul tiap poin (urut); memudar keluar di akhir `dur`."""

    def __init__(self, title, points, w, h, style_id=None, font_name=None):
        self.w, self.h = int(w), int(h)
        self.style = get_style(style_id or DEFAULT_STYLE)
        self.points = [str(p) for p in points]
        self.title = str(title or "").strip().upper()
        font_path = resolve_font_file(self.style.get("font_file"), font_name, ROOT)
        self.accent = tuple(_quote_accent(self.style))
        pw = int(self.w * 0.88)
        self.px0 = (self.w - pw) // 2
        fs = max(16, int(self.w * 0.062))
        while True:
            font = _load_font(font_path, fs)
            circ = int(fs * 1.25)
            gap = int(fs * 0.45)
            tw = pw - 2 * int(fs * 0.9) - circ - gap
            rows = [_wrap_text(p, font, tw, 0) for p in self.points]
            row_h = [max(circ, int(len(r_) * fs * 1.22)) for r_ in rows]
            title_h = int(fs * 1.5) if self.title else 0
            total = title_h + sum(row_h) + int(fs * 0.55) * max(0, len(rows) - 1) + 2 * int(fs * 0.9)
            if total <= self.h * 0.78 or fs <= 16:
                break
            fs -= 2
        self.font, self.fs, self.circ, self.gap = font, fs, circ, gap
        self.pad = int(fs * 0.9)
        self.panel_h = total
        self.py0 = (self.h - total) // 2
        self.pw = pw
        self.panel = self._make_panel()
        self.title_layer = self._make_title(font_path)
        y = self.py0 + self.pad + title_h
        self.rows = []
        for i, (lines, rh) in enumerate(zip(rows, row_h)):
            self.rows.append(self._make_row(i + 1, lines, y, rh))
            y += rh + int(fs * 0.55)

    def _make_panel(self):
        lay = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        ImageDraw.Draw(lay).rounded_rectangle(
            (self.px0, self.py0, self.px0 + self.pw, self.py0 + self.panel_h),
            radius=int(self.fs * 0.5), fill=(8, 10, 16, 205))
        return lay

    def _make_title(self, font_path):
        if not self.title:
            return None
        lay = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        f = _load_font(font_path, max(12, int(self.fs * 0.62)))
        ImageDraw.Draw(lay).text((self.px0 + self.pad, self.py0 + self.pad), self.title, font=f,
                                 fill=self.accent + (255,))
        return lay

    def _make_row(self, num, lines, y, rh):
        lay = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        cx = self.px0 + self.pad
        d.ellipse((cx, y, cx + self.circ, y + self.circ), fill=self.accent + (255,))
        nf = _load_font(getattr(self.font, "path", None), max(12, int(self.fs * 0.78)))
        s = str(num)
        sw = _text_width(nf, s)
        d.text((cx + (self.circ - sw) / 2, y + self.circ * 0.1), s, font=nf, fill=(10, 10, 14, 255))
        tx = cx + self.circ + self.gap
        ty = y + max(0, (rh - len(lines) * self.fs * 1.22) / 2)
        for ln in lines:
            d.text((tx, ty), ln, font=self.font, fill=(255, 255, 255, 255),
                   stroke_width=max(1, self.fs // 22), stroke_fill=(0, 0, 0, 160))
            ty += self.fs * 1.22
        return lay

    def apply(self, img, t, dur, times, enter=None):
        out_a = max(0.0, min(1.0, (dur - t) / QCARD_OUT)) if dur > 0 else 1.0
        over = _scale_alpha(self.panel, out_cubic(min(1.0, t / 0.4)))
        if self.title_layer is not None:
            over = Image.alpha_composite(over, _scale_alpha(self.title_layer, out_cubic(min(1.0, t / 0.4))))
        for i, row in enumerate(self.rows):
            ti = times[i] if i < len(times) else 0.0
            e = out_cubic((t - ti) / 0.45)
            if e <= 0:
                continue
            r_ = ImageChops.offset(row, 0, int((1.0 - e) * self.fs * 0.5)) if e < 1.0 else row
            over = Image.alpha_composite(over, _scale_alpha(r_, e) if e < 1.0 else r_)
        if enter:
            over = enter_card(over, enter, t / ENTER_T)
        if out_a < 1.0:
            over = _scale_alpha(over, out_a)
        return Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
