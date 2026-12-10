import bisect
import hashlib
import math
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFont, ImageOps, ImageFilter

from . import assets, backdrop2d, board2d, collage, font_styles, hybrid2d, keypop, narasi_summary, scene2d, story2d, stickers as stickers_mod
from .anim import _make_gradient, QuoteCard
from .easing import bump, out_cubic, clamp
from .lipsync import lip_index, smooth_env
from .transitions import apply_transition as blend_frames, TRANSITIONS as TRANSITION_KINDS

PALETTE = {
    "hutan": ((130, 205, 150), (40, 110, 80)),
    "sungai": ((140, 200, 235), (40, 100, 160)),
    "malam": ((40, 40, 90), (10, 10, 40)),
    "desa": ((255, 214, 150), (200, 120, 80)),
    "kelas": ((250, 235, 200), (210, 170, 120)),
}
FONTS = [
    "assets/fonts/font.ttf",
    "/system/fonts/Roboto-Bold.ttf", "/system/fonts/Roboto-Regular.ttf",
    "/system/fonts/NotoSans-Bold.ttf", "/system/fonts/DroidSans-Bold.ttf",
    "/system/fonts/DroidSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
WHITE, GOLD, DIM, BLACK = (255, 255, 255), (255, 214, 64), (185, 185, 185), (0, 0, 0)
# Scene tidak lagi fade-dari-hitam sendiri: transisi antar scene ditangani main.py (crossfade
# yang menimpa frame, bukan menambah frame) supaya audio & video tetap sinkron.
FADE = 0.0

# Variasi kutipan: tiap kutipan ke-n dalam satu scene memakai warna berbeda (berputar).
QUOTE_COLORS = [(140, 215, 255), (255, 170, 205), (160, 245, 175), (255, 190, 120)]
# warna kata penegasan (**bold**): "gold" = semua emas (bawaan); "rainbow" = berputar per kata kunci, gaya Musafir Waktu
EMPHASIS_COLORS = ("gold", "rainbow")
RAINBOW_COLORS = [(255, 214, 64), (90, 222, 255), (255, 120, 190), (140, 240, 120), (255, 150, 70)]
# Gaya tampilan kutipan & penegasan (dipilih dari UI -> main.py --quote-style / --emphasis-style).
# "" = perilaku bawaan (kutipan berwarna, penegasan emas + tebal).
QUOTE_STYLES = ("", "left-border", "bg-shade", "italic-quote")
EMPHASIS_STYLES = ("", "bold", "underline", "bg-highlight")
# Tampilan teks narasi di layar (dipilih dari UI -> main.py --narasi-display). Suara TTS SELALU narasi penuh.
#   "" / "full"  = semua kata narasi tampil
#   "highlight"  = hanya kata di dalam "kutipan" dan **penegasan** yang tampil (kata biasa disembunyikan)
#   "summary"    = ringkasan: tiap kalimat hanya menampilkan kata kunci (angka, nama, penegasan, kata isi terpanjang)
#   "keypop"     = kata kunci BESAR di tengah layar, muncul (pop) tepat saat diucapkan lalu hilang (gaya kinetic typography)
NARASI_DISPLAYS = ("", "full", "highlight", "summary", "keypop")
# Kata kunci besar (keypop): maks kata per kemunculan, ukuran font (x lebar video), posisi vertikal tengah (x tinggi),
# lama animasi masuk / fade keluar, dan lama tahan setelah kata selesai diucapkan (detik).
KEYPOP_MAX_WORDS, KEYPOP_FS, KEYPOP_Y = 3, 0.15, 0.48
KEYPOP_IN, KEYPOP_OUT, KEYPOP_HOLD, KEYPOP_MIN = 0.20, 0.10, 0.35, 0.45
ITALIC_SHEAR = 0.22
TITLE_BAND = 0.17        # tinggi area judul scene (x tinggi video)
TITLE_BANNER = 0.15      # tinggi banner gelap di belakang judul
TITLE_SIZES = {"auto": None, "small": 0.060, "medium": 0.085, "large": 0.105, "xlarge": 0.125}   # ukuran font judul (x lebar video)
DEFAULT_TITLE_SIZE = "auto"      # auto = ukuran dari jumlah karakter judul
TITLE_MAX_H = 0.26       # tinggi blok teks judul maksimal (x tinggi video); font mengecil bila lebih
TITLE_POSITIONS = ("top", "center", "bottom")
# Ukuran font teks narasi (rasio lebar video) dan batas tinggi blok kalimat (rasio tinggi).
FS_MAX_RATIO, FS_MIN_RATIO = 0.065, 0.034
LINE_SPACING = 1.32
PAD_X_RATIO, PAD_Y_RATIO = 0.07, 0.05
TITLE_IN, TITLE_OUT = 0.6, 0.4          # detik: animasi masuk / keluar kartu judul
TITLE_DEFAULT_STYLE = "gold_luxury"
# Zoom LOKAL per kalimat: bagian gambar (area dari Gemini) dipotong, diperbesar di tempat, ditempel
# kembali; sisa gambar diam. Padding di sekeliling kotak, rentang skala, masuk/keluar, geser pelan.
LZOOM_PAD, LZOOM_MIN, LZOOM_MAX, LZOOM_TARGET = 0.25, 1.25, 1.6, 0.55
LZOOM_IN, LZOOM_OUT, LZOOM_DRIFT = 0.45, 0.40, 0.08
FZOOM_MAX = 1.16     # zoom penuh (seluruh frame) untuk makhluk hidup: skala maksimum
FZOOM_MAX_OBJ = 1.30  # zoom penuh untuk benda / pemandangan (bukan makhluk hidup)

# --- Efek modern (opsional, diaktifkan via scene config) ---
_VIGNETTE_CACHE = {}


def _vignette_mask(W, H, strength):
    key = (W, H, round(strength, 3))
    m = _VIGNETTE_CACHE.get(key)
    if m is None:
        cx, cy = W / 2, H / 2
        r = ((cx * cx + cy * cy) ** 0.5) * 0.55
        base = Image.new("L", (W, H), 0)
        ImageDraw.Draw(base).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        base = base.filter(ImageFilter.GaussianBlur(radius=max(W, H) * 0.12))
        # pusat tetap 255 (gambar asli); tepi turun sebanyak `strength`
        m = base.point(lambda p: int(255 - (255 - p) * strength))
        _VIGNETTE_CACHE[key] = m
    return m


def apply_vignette(img, strength=0.35):
    """Tambahkan vignette (sudut gelap) untuk look sinematik.
    strength: 0.0 (tanpa) sampai 1.0 (gelap kuat)."""
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0:
        return img
    W, H = img.size
    return Image.composite(img, Image.new("RGB", (W, H), BLACK), _vignette_mask(W, H, strength))


# --- Efek cinematic: Ken Burns, color grade, bloom, film grain, letterbox ---
_GRADE_CACHE = {}
_GRAIN_CACHE = {}


def _curve(v, lift=0.0, gain=1.0, gamma=1.0):
    x = lift + (1.0 - lift) * (v / 255.0)
    x = max(0.0, min(1.0, x * gain)) ** gamma
    return int(round(x * 255))


def _split_tone(v, sh, hi, contrast=0.0):
    """Warna bayangan (sh) dan highlight (hi) dipisah; contrast = kekuatan kurva S (0..1)."""
    x = v / 255.0
    x = x + (x * x * (3 - 2 * x) - x) * contrast
    sw, hw = (1 - x) ** 2, x ** 2
    return int(round(max(0.0, min(1.0, x + sh * sw + hi * hw)) * 255))


def _grade_spec(name):
    """(LUT RGB 768 nilai, saturasi). sepia / bw ditangani terpisah di apply_grade."""
    r = range(256)
    if name == "warm":
        return ([_curve(v, 0, 1.06, 0.96) for v in r] + [_curve(v, 0, 1.0, 1.0) for v in r]
                + [_curve(v, 0, 0.90, 1.04) for v in r], 1.08)
    if name == "cold":
        return ([_curve(v, 0, 0.92, 1.04) for v in r] + [_curve(v, 0, 0.98, 1.0) for v in r]
                + [_curve(v, 0, 1.08, 0.96) for v in r], 1.0)
    if name == "teal_orange":   # bayangan -> teal, highlight -> oranye, kontras S ringan
        return ([_split_tone(v, -0.07, 0.10, 0.30) for v in r]
                + [_split_tone(v, 0.02, 0.01, 0.30) for v in r]
                + [_split_tone(v, 0.11, -0.09, 0.30) for v in r], 1.15)
    if name == "vintage":       # hitam terangkat (faded), warna pudar kehangatan
        return ([_curve(v, 0.07, 1.00, 1.0) for v in r] + [_curve(v, 0.07, 0.95, 1.0) for v in r]
                + [_curve(v, 0.07, 0.88, 1.0) for v in r], 0.82)
    return None


_SIL_CACHE = {}
_SIL_DARK = (14, 10, 16)           # warna figur siluet (hitam pekat sedikit ungu)


_SIL_STATE = {}                   # ambang terakhir (dihaluskan antar frame supaya video tidak berkedip)


def _otsu(gray):
    """Ambang Otsu (0..255) dari histogram gambar kecil: memisah figur gelap dari latar terang."""
    hist = gray.resize((72, 128), Image.BILINEAR).histogram()
    total = float(sum(hist))
    sum_all = sum(i * h for i, h in enumerate(hist))
    best, thr, w0, s0 = -1.0, 110, 0.0, 0.0
    for i in range(256):
        w0 += hist[i]
        if w0 <= 0:
            continue
        w1 = total - w0
        if w1 <= 0:
            break
        s0 += i * hist[i]
        m0, m1 = s0 / w0, (sum_all - s0) / w1
        var = w0 * w1 * (m0 - m1) ** 2
        if var > best:
            best, thr = var, i
    return thr


def _sil_threshold(gray):
    """Ambang adaptif per gambar (Otsu, dibatasi 60..185). Antar frame dihaluskan; lompatan besar (ganti scene) langsung diikuti."""
    new = max(60, min(185, _otsu(gray)))
    prev = _SIL_STATE.get("thr")
    thr = new if prev is None or abs(new - prev) > 18 else prev + 0.15 * (new - prev)
    _SIL_STATE["thr"] = thr
    return thr


def _sil_lut(thr, half=14.0):
    """Kurva ambang halus: lebih gelap dari (thr - half) -> 0 = figur hitam, lebih terang dari (thr + half) -> 255 = layar bercahaya."""
    out = []
    for v in range(256):
        x = max(0.0, min(1.0, (v - (thr - half)) / (2 * half)))
        out.append(int(round(x * x * (3 - 2 * x) * 255)))
    return out


def _sil_glow(W, H):
    """Layar wayang: cahaya hangat terang di tengah-atas, memudar ke oranye tua di tepi (di-cache per ukuran)."""
    g = _SIL_CACHE.get((W, H))
    if g is None:
        rad = Image.radial_gradient("L").resize((W, H), Image.BILINEAR)     # 0 = tengah, 255 = tepi
        g = ImageOps.colorize(rad, black=(255, 220, 140), mid=(244, 152, 72), white=(138, 56, 38))
        _SIL_CACHE[(W, H)] = g
    return g


def _apply_silhouette(img):
    """Gaya siluet / shadow puppet: bagian gelap gambar jadi figur hitam rata, bagian terang jadi layar bercahaya hangat.
    Ambang menyesuaikan gambar (Otsu) dan dihaluskan antar frame agar video tidak berkedip."""
    W, H = img.size
    gray = ImageOps.grayscale(img).filter(ImageFilter.GaussianBlur(radius=max(0.8, W / 600.0)))   # buang detail halus
    mask = gray.point(_sil_lut(_sil_threshold(gray)))
    dark = Image.new("RGB", (W, H), _SIL_DARK)
    return Image.composite(_sil_glow(W, H), dark, mask)


def apply_grade(img, name, amount=0.8):
    """Color grading preset. amount 0..1 = campuran antara gambar asli dan hasil grade."""
    amount = max(0.0, min(1.0, float(amount)))
    if name in (None, "", "none") or amount <= 0:
        return img
    if name == "silhouette":
        g = _apply_silhouette(img if img.mode == "RGB" else img.convert("RGB"))
    elif name == "sepia":
        g = ImageOps.colorize(ImageOps.grayscale(img), black=(30, 18, 8), mid=(150, 105, 60), white=(255, 238, 205))
    elif name == "bw":
        g = ImageOps.grayscale(img)
        g = g.point([int(max(0, min(255, (v - 128) * 1.12 + 128))) for v in range(256)])
        g = g.convert("RGB")
    else:
        spec = _GRADE_CACHE.get(name)
        if spec is None:
            spec = _grade_spec(name)
            _GRADE_CACHE[name] = spec
        if spec is None:
            return img
        lut, sat = spec
        g = img.point(lut)
        if abs(sat - 1.0) > 1e-3:
            g = ImageEnhance.Color(g).enhance(sat)
    return g if amount >= 0.999 else Image.blend(img, g, amount)


def apply_bloom(img, strength=0.3):
    """Cahaya lembut di area terang (bright-pass diburamkan di resolusi kecil, lalu 'screen')."""
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0:
        return img
    W, H = img.size
    sw, sh = max(8, W // 4), max(8, H // 4)
    small = img.resize((sw, sh), Image.BILINEAR)
    bright = small.point(lambda v: min(255, max(0, v - 165) * 3))   # hanya area benar-benar terang
    bright = bright.filter(ImageFilter.GaussianBlur(radius=max(2, sw * 0.035)))
    k = strength * 0.9
    bright = bright.point(lambda v: int(v * k))
    return ImageChops.screen(img, bright.resize((W, H), Image.BILINEAR))


def apply_grain(img, amount, i=0):
    """Film grain: beberapa tile noise di-cache lalu diputar per frame (murah)."""
    amount = max(0.0, min(1.0, float(amount)))
    if amount <= 0:
        return img
    W, H = img.size
    tiles = _GRAIN_CACHE.get((W, H))
    if tiles is None:
        tiles = []
        for _ in range(8):
            ch = Image.effect_noise((W, H), 24)
            tiles.append(Image.merge("RGB", (ch, ch, ch)))
        _GRAIN_CACHE[(W, H)] = tiles
    noisy = ImageChops.add(img, tiles[i % len(tiles)], 1.0, -128)
    return Image.blend(img, noisy, amount)


def apply_letterbox(img, frac):
    """Bar hitam atas-bawah setinggi `frac` x tinggi video (masing-masing)."""
    W, H = img.size
    bh = int(H * max(0.0, min(0.3, float(frac))))
    if bh <= 0:
        return img
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, bh - 1], fill=BLACK)
    d.rectangle([0, H - bh, W, H], fill=BLACK)
    return img


def apply_kenburns(img, mode, amount, p):
    """Zoom / pan pelan pada background. p = progres scene 0..1."""
    if mode in (None, "", "none"):
        return img
    W, H = img.size
    amount = max(0.02, min(0.4, float(amount)))
    p = max(0.0, min(1.0, p))
    if mode == "zoom_in":
        z = 1.0 + amount * p
    elif mode == "zoom_out":
        z = 1.0 + amount * (1.0 - p)
    elif mode in ("pan_left", "pan_right"):
        z = 1.0 + amount
    else:
        return img
    span_x, span_y = W - W / z, H - H / z
    if mode == "pan_left":
        x0, y0 = span_x * (1.0 - p), span_y / 2
    elif mode == "pan_right":
        x0, y0 = span_x * p, span_y / 2
    else:
        x0, y0 = span_x / 2, span_y / 2
    return img.transform((W, H), Image.AFFINE, (1 / z, 0, x0, 0, 1 / z, y0), resample=Image.BILINEAR)


_FEATHER_BASE = None


def _feather_mask(w, h):
    """Mask 'L' dengan tepi memudar halus, supaya potongan yang diperbesar menyatu dengan gambar."""
    global _FEATHER_BASE
    if _FEATHER_BASE is None:
        m = Image.new("L", (96, 96), 0)
        ImageDraw.Draw(m).rounded_rectangle((8, 8, 87, 87), radius=12, fill=255)
        _FEATHER_BASE = m.filter(ImageFilter.GaussianBlur(3))
    return _FEATHER_BASE.resize((max(1, w), max(1, h)), Image.BILINEAR)


def apply_full_zoom(img, box, scale):
    """Zoom SELURUH frame ke arah `box` (piksel). Jendela potong digeser/diperkecil supaya objek di `box` tidak terpotong."""
    if scale <= 1.004:
        return img
    W, H = img.size
    bx0, by0, bx1, by1 = box
    bw, bh = max(1.0, bx1 - bx0), max(1.0, by1 - by0)
    s = min(scale, W / bw, H / bh)
    if s <= 1.004:
        return img
    cw, ch = W / s, H / s
    x0 = max(min((bx0 + bx1) / 2.0 - cw / 2.0, bx0), bx1 - cw)
    y0 = max(min((by0 + by1) / 2.0 - ch / 2.0, by0), by1 - ch)
    x0, y0 = max(0.0, min(W - cw, x0)), max(0.0, min(H - ch, y0))
    return img.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def apply_local_zoom(img, box, scale):
    """Potong area `box` (piksel x0,y0,x1,y1), perbesar `scale`x di tempat (titik tengah tetap), tempel
    kembali dengan tepi halus. Sisa gambar tidak berubah. `img` diubah langsung (harus salinan sendiri)."""
    if scale <= 1.004:
        return img
    W, H = img.size
    x0, y0, x1, y1 = max(0.0, box[0]), max(0.0, box[1]), min(float(W), box[2]), min(float(H), box[3])
    bw, bh = x1 - x0, y1 - y0
    if bw < 2 or bh < 2:
        return img
    dw, dh = max(2, int(round(bw * scale))), max(2, int(round(bh * scale)))
    patch = img.resize((dw, dh), Image.BICUBIC, box=(x0, y0, x1, y1))
    mask = _feather_mask(dw, dh)
    px, py = int(round((x0 + x1) / 2.0 - dw / 2.0)), int(round((y0 + y1) / 2.0 - dh / 2.0))
    cl, ct = max(0, -px), max(0, -py)                  # potong bagian yang keluar layar
    cr, cb = min(dw, W - px), min(dh, H - py)
    if cr <= cl or cb <= ct:
        return img
    if (cl, ct, cr, cb) != (0, 0, dw, dh):
        patch, mask = patch.crop((cl, ct, cr, cb)), mask.crop((cl, ct, cr, cb))
    img.paste(patch, (px + cl, py + ct), mask)
    return img


# ---- Efek area lain: goyang, riak air, cahaya berdenyut, uap, hujan, salju, kerlip (efek tambahan: lihat di bawah).
# Semua bekerja di satu area (kotak piksel) dan hanya menyentuh area itu. `k` = intensitas 0..1
# (masuk/keluar halus per kalimat), `t` = waktu absolut detik, `seed` = acak tetap per kalimat.

def _clip_box(box, W, H, margin=0):
    x0, y0, x1, y1 = box
    return (max(0, int(x0) - margin), max(0, int(y0) - margin),
            min(W, int(math.ceil(x1)) + margin), min(H, int(math.ceil(y1)) + margin))


def _strip_warp(img, box, off_fn, strip=3, margin=0):
    """Geser tiap strip horizontal area `box` sebesar off_fn(y relatif) piksel, tepi memudar ke gambar asli."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    if X1 - X0 < 4 or Y1 - Y0 < 4:
        return img
    ex0, ex1 = max(0, X0 - margin), min(W, X1 + margin)      # sisi kiri/kanan diperlebar agar sumber geseran ada
    src = img.crop((ex0, Y0, ex1, Y1))
    w, h = src.size
    data, y = [], 0
    while y < h:
        y1 = min(h, y + strip)
        o = off_fn((y + y1) / 2.0)
        data.append(((0, y, w, y1), (o, y, o, y1, w + o, y1, w + o, y)))
        y = y1
    warped = src.transform((w, h), Image.MESH, data, Image.BILINEAR)
    mask = Image.new("L", (w, h), 0)
    mask.paste(_feather_mask(X1 - X0, Y1 - Y0), (X0 - ex0, 0))
    img.paste(warped, (ex0, Y0), mask)
    return img


def apply_sway(img, box, k, t):
    """Goyang tertiup angin: pangkal (bawah kotak) diam, ujung (atas) paling jauh bergeser."""
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw < 8 or bh < 8:
        return img
    amp = k * max(2.0, min(0.10 * bw, 0.035 * img.size[0]))
    ph = 2 * math.pi * 0.75 * t

    def off(y):
        a = max(0.0, 1.0 - y / bh)
        return amp * (a ** 1.6) * math.sin(ph + a * 1.2)
    return _strip_warp(img, box, off, margin=int(math.ceil(amp)) + 2)


def apply_ripple(img, box, k, t):
    """Riak air: tiap baris bergeser menyamping mengikuti gelombang yang merambat."""
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw < 8 or bh < 8:
        return img
    amp = k * max(1.2, min(0.03 * bw, 0.012 * img.size[0]))
    lam = max(10.0, bh / 7.0)
    ph = 2 * math.pi * 0.9 * t

    def off(y):
        return amp * math.sin(2 * math.pi * y / lam + ph)
    return _strip_warp(img, box, off, strip=2, margin=int(math.ceil(amp)) + 2)


def apply_pulse(img, box, k, t):
    """Cahaya berdenyut: area menjadi lebih terang dengan glow lembut, naik turun tidak beraturan."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    w, h = X1 - X0, Y1 - Y0
    if w < 4 or h < 4:
        return img
    s = 0.5 + 0.5 * (0.7 * math.sin(2 * math.pi * 0.8 * t) + 0.3 * math.sin(2 * math.pi * 2.3 * t + 1.3))
    g = k * s
    patch = img.crop((X0, Y0, X1, Y1))
    lit = ImageEnhance.Brightness(patch).enhance(1.0 + 0.5 * g)
    bloom = patch.filter(ImageFilter.GaussianBlur(max(2.0, min(w, h) * 0.08))).point(lambda v: int(v * 0.45 * g))
    img.paste(ImageChops.screen(lit, bloom), (X0, Y0), _feather_mask(w, h))
    return img


def _blend_overlay(img, R, ov, screen=False):
    """Tempel overlay (RGBA biasa, atau RGB bila screen) ke area R pada img."""
    region = img.crop(R)
    if screen:
        img.paste(ImageChops.screen(region, ov), (R[0], R[1]))
    else:
        region = region.convert("RGBA")
        region.alpha_composite(ov)
        img.paste(region.convert("RGB"), (R[0], R[1]))


def draw_steam(img, obox, k, t, seed):
    """Uap/asap naik dari benda di `obox`: gumpalan putih lembut membesar dan memudar sambil meliuk."""
    W, H = img.size
    ox0, oy0, ox1, oy1 = obox
    bw, bh = ox1 - ox0, oy1 - oy0
    if bw < 8 or bh < 8:
        return img
    rise = 1.2 * bh + 0.4 * bw
    R = _clip_box((ox0 - 0.3 * bw, oy0 - rise, ox1 + 0.3 * bw, oy0 + 0.35 * bh), W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 4 or h < 4:
        return img
    ov = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    cx = (ox0 + ox1) / 2.0 - R[0]
    for i in range(11):
        per = 2.6 + 1.6 * rng.random()
        off = rng.random() * per
        dx, sz = (rng.random() - 0.5) * 0.45 * bw, (0.07 + 0.07 * rng.random()) * max(bw, 0.6 * bh)
        ph = ((t + off) / per) % 1.0
        y = oy0 + 0.30 * bh - ph * rise - R[1]
        x = cx + dx + math.sin(ph * 6.283 * 1.3 + i) * 0.10 * bw
        r = sz * (0.7 + 1.6 * ph)
        a = int(255 * 0.40 * k * (math.sin(math.pi * ph) ** 1.3))
        d.ellipse((x - r, y - r * 1.2, x + r, y + r * 1.2), fill=(255, 255, 255, a))
    ov = ov.filter(ImageFilter.GaussianBlur(max(2.0, 0.045 * max(bw, bh))))
    _blend_overlay(img, R, ov)
    return img


def draw_rain(img, obox, k, t, seed):
    """Hujan: garis tipis miring jatuh di dalam area."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    n, slant = max(12, min(160, int(w * h / 1100))), 0.18
    ln, lw = max(8.0, min(28.0, h * 0.07)), max(1, int(round(W / 360.0)))
    for _ in range(n):
        x0 = rng.random() * (w + slant * h) - slant * h
        per = 0.45 + 0.35 * rng.random()
        ph = ((t + rng.random() * per) / per) % 1.0
        y = -ln + ph * (h + ln)
        a = int(255 * 0.55 * k * (0.5 + 0.5 * rng.random()))
        d.line((x0 + slant * y, y, x0 + slant * (y + ln), y + ln), fill=(210, 225, 245, a), width=lw)
    _blend_overlay(img, R, ov)
    return img


def draw_snow(img, obox, k, t, seed):
    """Salju: butiran putih jatuh pelan sambil bergoyang ke samping."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    ov = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    n, r0 = max(10, min(110, int(w * h / 1800))), max(1.2, 0.0045 * W)
    for i in range(n):
        x0, per = rng.random() * w, 3.5 + 3.0 * rng.random()
        ph = ((t + rng.random() * per) / per) % 1.0
        r = r0 * (0.7 + 0.9 * rng.random())
        x = x0 + math.sin(ph * 6.283 * (1.0 + rng.random()) + i) * 0.025 * w
        y = ph * (h + 2 * r) - r
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(235 * k)))
    ov = ov.filter(ImageFilter.GaussianBlur(0.7))
    _blend_overlay(img, R, ov)
    return img


def draw_sparkle(img, obox, k, t, seed):
    """Kerlip cahaya (kunang-kunang, percikan): titik hangat yang berkedip dan melayang pelan."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    rng = random.Random(seed)
    n, r0 = max(6, min(40, int(w * h / 4500))), max(1.5, 0.006 * W)
    pts = []
    for _ in range(n):
        pts.append((rng.random() * w, rng.random() * h, 0.4 + 0.9 * rng.random(), rng.random() * 6.283,
                    0.5 + rng.random(), r0 * (0.8 + 0.8 * rng.random())))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cores = []
    for x0, y0, fr, phs, sp, r in pts:
        tw = (0.5 + 0.5 * math.sin(6.283 * fr * t + phs)) ** 2 * k
        x = x0 + math.sin(t * 0.5 * sp + phs) * 0.04 * w
        y = y0 + math.cos(t * 0.4 * sp + phs) * 0.04 * h
        gd.ellipse((x - r * 3, y - r * 3, x + r * 3, y + r * 3), fill=(int(95 * tw), int(80 * tw), int(40 * tw)))
        cores.append((x, y, r, tw))
    glow = glow.filter(ImageFilter.GaussianBlur(max(2.0, r0 * 1.6)))
    gd = ImageDraw.Draw(glow)
    for x, y, r, tw in cores:
        gd.ellipse((x - r, y - r, x + r, y + r), fill=(int(255 * tw), int(248 * tw), int(215 * tw)))
    _blend_overlay(img, R, glow, screen=True)
    return img


# ---- Efek area tambahan (variasi lengkap): api, asap, kabut, daun, kelopak, gelembung, kilat, bara, debu,
# konfeti, berkibar, getar, glitch, kilau, lampu berkedip, sorotan. Aturan sama dengan efek di atas:
# hanya menyentuh area, `k` = intensitas 0..1, `t` = detik absolut, `seed` = acak tetap per kalimat.

def _jit(n, s):
    """Acak deterministik -1..1 dari bilangan bulat n (tidak bergantung urutan pemanggilan)."""
    v = math.sin(n * 12.9898 + s * 78.233) * 43758.5453
    return (v - math.floor(v)) * 2.0 - 1.0


def _rot_pts(cx, cy, pts, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]


def _col_warp(img, box, off_fn, strip=3, margin=0):
    """Geser tiap strip vertikal area `box` sebesar off_fn(x relatif) piksel ke atas/bawah; tepi memudar ke gambar asli."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    if X1 - X0 < 4 or Y1 - Y0 < 4:
        return img
    ey0, ey1 = max(0, Y0 - margin), min(H, Y1 + margin)
    src = img.crop((X0, ey0, X1, ey1))
    w, h = src.size
    data, x = [], 0
    while x < w:
        x1 = min(w, x + strip)
        o = off_fn((x + x1) / 2.0)
        data.append(((x, 0, x1, h), (x, o, x, h + o, x1, h + o, x1, o)))
        x = x1
    warped = src.transform((w, h), Image.MESH, data, Image.BILINEAR)
    mask = Image.new("L", (w, h), 0)
    mask.paste(_feather_mask(X1 - X0, Y1 - Y0), (0, Y0 - ey0))
    img.paste(warped, (X0, ey0), mask)
    return img


def draw_fire(img, obox, k, t, seed):
    """Api berkobar: lidah api oranye-kuning yang meliuk dan berkedip + cahaya hangat di sekitarnya."""
    W, H = img.size
    ox0, oy0, ox1, oy1 = obox
    bw, bh = ox1 - ox0, oy1 - oy0
    if bw < 8 or bh < 8:
        return img
    R = _clip_box((ox0 - 0.25 * bw, oy0 - 0.45 * bh, ox1 + 0.25 * bw, oy1), W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 4 or h < 4:
        return img
    rng = random.Random(seed)
    fl = 0.78 + 0.22 * math.sin(2 * math.pi * 7.3 * t) * math.sin(2 * math.pi * 3.1 * t + 0.8)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy, rg = (ox0 + ox1) / 2.0 - R[0], oy0 + 0.40 * bh - R[1], 0.75 * max(bw, bh)
    gd.ellipse((cx - rg, cy - rg, cx + rg, cy + rg), fill=(int(120 * k * fl), int(55 * k * fl), int(12 * k * fl)))
    glow = glow.filter(ImageFilter.GaussianBlur(max(3.0, 0.22 * max(bw, bh))))
    fire = Image.new("RGB", (w, h), (0, 0, 0))
    fd = ImageDraw.Draw(fire)
    n = 3 + int(min(6.0, bw / bh * 3.0))
    span = bw * 0.8
    base = oy0 + 0.62 * bh - R[1]
    ka = k * (0.55 + 0.45 * fl)
    for i in range(n):
        wi = max(span / n * 1.6, 0.10 * bh)
        x = ox0 + bw * 0.1 + (i + 0.5) * span / n - R[0]
        ph, fr = rng.random() * 6.283, 2.0 + 2.0 * rng.random()
        hi = bh * (0.30 + 0.28 * rng.random()) * (0.7 + 0.3 * math.sin(2 * math.pi * fr * t + ph))
        sw = math.sin(2 * math.pi * (1.3 + rng.random()) * t + ph) * 0.12 * wi
        fd.polygon([(x - wi / 2, base), (x - wi * 0.32 + sw, base - hi * 0.55), (x + sw * 1.6, base - hi),
                    (x + wi * 0.32 + sw, base - hi * 0.55), (x + wi / 2, base)],
                   fill=(int(255 * ka), int(110 * ka), int(15 * ka)))
        fd.polygon([(x - wi * 0.22, base), (x + sw * 1.2, base - hi * 0.62), (x + wi * 0.22, base)],
                   fill=(int(255 * ka), int(215 * ka), int(90 * ka)))
    fire = fire.filter(ImageFilter.GaussianBlur(max(1.0, 0.012 * max(bw, bh))))
    fm = _feather_mask(w, h)
    comb = ImageChops.multiply(ImageChops.add(glow, fire), Image.merge("RGB", (fm, fm, fm)))
    _blend_overlay(img, R, comb, screen=True)
    return img


def _plume(img, obox, k, t, seed, color, n, rise_k, size_k, a_max, per0, per_var, drift):
    """Gumpalan lembut naik dari benda di `obox` (dasar untuk asap)."""
    W, H = img.size
    ox0, oy0, ox1, oy1 = obox
    bw, bh = ox1 - ox0, oy1 - oy0
    if bw < 8 or bh < 8:
        return img
    rise = rise_k * bh + 0.4 * bw
    R = _clip_box((ox0 - 0.4 * bw, oy0 - rise, ox1 + 0.4 * bw + drift * bw, oy0 + 0.35 * bh), W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 4 or h < 4:
        return img
    ov = Image.new("RGBA", (w, h), tuple(color) + (0,))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    cx = (ox0 + ox1) / 2.0 - R[0]
    for i in range(n):
        per = per0 + per_var * rng.random()
        off = rng.random() * per
        dx, sz = (rng.random() - 0.5) * 0.45 * bw, (0.07 + 0.07 * rng.random()) * max(bw, 0.6 * bh) * size_k
        ph = ((t + off) / per) % 1.0
        y = oy0 + 0.30 * bh - ph * rise - R[1]
        x = cx + dx + math.sin(ph * 6.283 * 1.1 + i) * 0.10 * bw + drift * bw * ph
        r = sz * (0.7 + 1.8 * ph)
        a = int(255 * a_max * k * (math.sin(math.pi * ph) ** 1.2))
        d.ellipse((x - r, y - r * 1.15, x + r, y + r * 1.15), fill=tuple(color) + (a,))
    ov = ov.filter(ImageFilter.GaussianBlur(max(2.0, 0.05 * max(bw, bh))))
    _blend_overlay(img, R, ov)
    return img


def draw_smoke(img, obox, k, t, seed):
    """Asap kelabu pekat naik pelan dan terbawa angin (beda dari uap yang putih dan tipis)."""
    return _plume(img, obox, k, t, seed, (78, 78, 86), 9, 1.7, 1.3, 0.50, 4.0, 2.2, 0.25)


def draw_fog(img, obox, k, t, seed):
    """Kabut / awan tipis: gumpalan lebar putih keabuan bergeser pelan melintasi area."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    ov = Image.new("RGBA", (w, h), (232, 238, 244, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    for _ in range(8):
        sp, off = 0.015 + 0.025 * rng.random(), rng.random()
        ph = (off + t * sp) % 1.0
        bwid, bht = w * (0.45 + 0.35 * rng.random()), h * (0.18 + 0.20 * rng.random())
        x, y = -bwid + ph * (w + 2 * bwid), rng.random() * h
        a = int(255 * 0.42 * k * (0.6 + 0.4 * rng.random()))
        d.ellipse((x - bwid / 2, y - bht / 2, x + bwid / 2, y + bht / 2), fill=(232, 238, 244, a))
    ov = ov.filter(ImageFilter.GaussianBlur(max(3.0, 0.07 * h + 0.03 * w)))
    ov.putalpha(ImageChops.multiply(ov.getchannel("A"), _feather_mask(w, h)))
    _blend_overlay(img, R, ov)
    return img


_LEAF_COLORS = ((178, 112, 40), (206, 146, 44), (126, 154, 52), (164, 74, 34), (222, 170, 60))
_PETAL_COLORS = ((255, 184, 204), (255, 210, 220), (250, 158, 188), (255, 232, 238))
_CONFETTI_COLORS = ((255, 82, 102), (255, 196, 44), (66, 170, 255), (88, 214, 141), (186, 104, 255), (255, 140, 66))


def _draw_falling(img, obox, k, t, seed, colors, petal):
    """Daun / kelopak jatuh sambil berputar dan terayun ke samping."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    n, r0 = max(8, min(46, int(w * h / 6500))), max(3.0, 0.011 * W)
    for i in range(n):
        x0, per = rng.random() * w, 4.5 + 3.5 * rng.random()
        ph = ((t + rng.random() * per) / per) % 1.0
        r = r0 * (0.75 + 0.70 * rng.random())
        spin = rng.random() * 6.283 + (1.5 + 2.0 * rng.random()) * 6.283 * ph * (1 if rng.random() > 0.5 else -1)
        x = x0 + math.sin(ph * 6.283 * (1.0 + rng.random()) + i) * 0.06 * w
        y = ph * (h + 4 * r) - 2 * r
        col = colors[rng.randrange(len(colors))]
        ys = 0.35 + 0.65 * abs(math.cos(ph * 6.283 * 2 + i))          # berputar 3D: tampak menipis
        ry = r * (0.60 if petal else 0.46) * ys
        pts = [(r * (0.85 if petal else 1.0) * math.cos(j * 6.283 / 12), ry * math.sin(j * 6.283 / 12)) for j in range(12)]
        d.polygon(_rot_pts(x, y, pts, spin), fill=col + (int(235 * k),))
    ov = ov.filter(ImageFilter.GaussianBlur(0.5))
    _blend_overlay(img, R, ov)
    return img


def draw_leaves(img, obox, k, t, seed):
    return _draw_falling(img, obox, k, t, seed, _LEAF_COLORS, False)


def draw_petals(img, obox, k, t, seed):
    return _draw_falling(img, obox, k, t, seed, _PETAL_COLORS, True)


def draw_bubbles(img, obox, k, t, seed):
    """Gelembung naik sambil meliuk, makin besar dan memudar di atas."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    ov = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    n, r0 = max(6, min(26, int(w * h / 9000))), max(3.0, 0.012 * W)
    for i in range(n):
        x0, per = rng.random() * w, 3.5 + 3.0 * rng.random()
        ph = ((t + rng.random() * per) / per) % 1.0
        r = r0 * (0.6 + 1.1 * rng.random()) * (0.85 + 0.4 * ph)
        x = x0 + math.sin(ph * 6.283 * (1.5 + rng.random()) + i) * 0.03 * w
        y = h + r - ph * (h + 2 * r)
        a = k * (math.sin(math.pi * ph) ** 0.5)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(40 * a)),
                  outline=(235, 248, 255, int(200 * a)), width=max(1, int(r * 0.12)))
        d.ellipse((x - r * 0.55, y - r * 0.6, x - r * 0.15, y - r * 0.2), fill=(255, 255, 255, int(210 * a)))
    _blend_overlay(img, R, ov)
    return img


def draw_lightning(img, obox, k, t, seed):
    """Kilat: layar area menyala putih kebiruan berkedip-kedip dan petir bergerigi menyambar, berulang tiap ~2,6 detik."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    per = 2.6
    cyc = int(t // per)
    rr = random.Random(f"{seed}-{cyc}")
    lt = (t - cyc * per) - (0.2 + 1.2 * rr.random())
    if lt < 0 or lt > 0.5:
        return img
    f = max(0.0, 1.0 - lt / 0.32) * (0.55 + 0.45 * (1.0 if math.sin(lt * 70) > -0.2 else 0.0))
    if f <= 0.02:
        return img
    sheet = int(150 * f * k)
    fm = _feather_mask(w, h)
    ov = ImageChops.multiply(Image.new("RGB", (w, h), (int(sheet * 0.9), int(sheet * 0.95), sheet)),
                             Image.merge("RGB", (fm, fm, fm)))
    if lt < 0.22:
        x, y, pts = w * (0.2 + 0.6 * rr.random()), 0.0, []
        pts.append((x, y))
        for _ in range(8):
            x += (rr.random() - 0.5) * 0.16 * w
            y += h / 8.0 * (0.8 + 0.4 * rr.random())
            pts.append((x, y))
        lw = max(1, int(round(W / 360.0)))
        bolt = Image.new("RGB", (w, h), (0, 0, 0))
        ImageDraw.Draw(bolt).line(pts, fill=(int(120 * f * k), int(140 * f * k), int(255 * f * k)), width=lw * 5)
        bolt = bolt.filter(ImageFilter.GaussianBlur(lw * 2.0))
        c = int(255 * f * k)
        ImageDraw.Draw(bolt).line(pts, fill=(c, c, c), width=lw)
        ov = ImageChops.add(ov, bolt)
    _blend_overlay(img, R, ov, screen=True)
    return img


def draw_embers(img, obox, k, t, seed):
    """Bara dan percikan api oranye beterbangan naik sambil meredup."""
    W, H = img.size
    ox0, oy0, ox1, oy1 = obox
    bw, bh = ox1 - ox0, oy1 - oy0
    if bw < 8 or bh < 8:
        return img
    R = _clip_box((ox0 - 0.15 * bw, oy0 - 0.9 * bh, ox1 + 0.15 * bw, oy0 + 0.7 * bh), W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 4 or h < 4:
        return img
    rng = random.Random(seed)
    n, r0 = max(10, min(34, int(bw * bh / 3500))), max(1.4, 0.0055 * W)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cores = []
    for i in range(n):
        per = 1.8 + 2.2 * rng.random()
        ph = ((t + rng.random() * per) / per) % 1.0
        x = ox0 + bw * (0.15 + 0.70 * rng.random()) - R[0] + math.sin(ph * 6.283 * (1.0 + rng.random()) + i) * 0.12 * bw
        y = oy0 + 0.65 * bh - ph * (1.5 * bh + 0.4 * bw) - R[1]
        a = (math.sin(math.pi * ph) ** 0.8) * k * (0.65 + 0.35 * math.sin(t * 14 + i))
        r = r0 * (0.7 + 0.8 * rng.random()) * (1.0 - 0.5 * ph)
        gd.ellipse((x - r * 3, y - r * 3, x + r * 3, y + r * 3), fill=(int(110 * a), int(48 * a), int(8 * a)))
        cores.append((x, y, r, a))
    glow = glow.filter(ImageFilter.GaussianBlur(max(2.0, r0 * 1.5)))
    gd = ImageDraw.Draw(glow)
    for x, y, r, a in cores:
        gd.ellipse((x - r, y - r, x + r, y + r), fill=(int(255 * a), int(175 * a), int(70 * a)))
    _blend_overlay(img, R, glow, screen=True)
    return img


def draw_dust(img, obox, k, t, seed):
    """Debu halus melayang pelan dan berkilau tertimpa cahaya."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    rng = random.Random(seed)
    n, r0 = max(10, min(70, int(w * h / 2600))), max(1.0, 0.0028 * W)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(n):
        x0, y0 = rng.random() * w, rng.random() * h
        vx, vy = (rng.random() - 0.5) * 0.03 * w, (rng.random() - 0.3) * 0.03 * h
        fr, phs, r = 0.3 + 0.8 * rng.random(), rng.random() * 6.283, r0 * (0.6 + 0.9 * rng.random())
        x = (x0 + t * vx + math.sin(t * 0.6 + phs) * 0.012 * w) % w
        y = (y0 + t * vy + math.cos(t * 0.5 + phs) * 0.012 * h) % h
        edge = max(0.0, min(1.0, x / (0.1 * w), (w - x) / (0.1 * w), y / (0.1 * h), (h - y) / (0.1 * h)))
        a = k * edge * (0.40 + 0.60 * (0.5 + 0.5 * math.sin(6.283 * fr * t + phs)) ** 2)
        gd.ellipse((x - r * 2, y - r * 2, x + r * 2, y + r * 2), fill=(int(60 * a), int(55 * a), int(40 * a)))
        gd.ellipse((x - r, y - r, x + r, y + r), fill=(int(255 * a), int(240 * a), int(205 * a)))
    glow = glow.filter(ImageFilter.GaussianBlur(max(0.8, r0 * 0.8)))
    _blend_overlay(img, R, glow, screen=True)
    return img


def draw_confetti(img, obox, k, t, seed):
    """Konfeti warna-warni berjatuhan sambil berputar."""
    W, H = img.size
    R = _clip_box(obox, W, H)
    w, h = R[2] - R[0], R[3] - R[1]
    if w < 8 or h < 8:
        return img
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    rng = random.Random(seed)
    n, r0 = max(14, min(90, int(w * h / 1800))), max(3.0, 0.0085 * W)
    for i in range(n):
        x0, per = rng.random() * w, 2.4 + 2.2 * rng.random()
        ph = ((t + rng.random() * per) / per) % 1.0
        col = _CONFETTI_COLORS[rng.randrange(len(_CONFETTI_COLORS))]
        spin = rng.random() * 6.283 + ph * 6.283 * (2 + 3 * rng.random())
        x = x0 + math.sin(ph * 6.283 * (1 + rng.random()) + i) * 0.05 * w
        y = ph * (h + 4 * r0) - 2 * r0
        rw = r0 * (0.9 + 0.6 * rng.random())
        rh = rw * 0.5 * abs(math.cos(spin * 1.3)) + rw * 0.12
        d.polygon(_rot_pts(x, y, [(-rw, -rh), (rw, -rh), (rw, rh), (-rw, rh)], spin), fill=col + (int(240 * k),))
    _blend_overlay(img, R, ov)
    return img


def apply_flutter(img, box, k, t):
    """Berkibar: kain/bendera bergelombang, sisi kiri (tiang) diam dan ujung kanan paling bergelombang."""
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw < 8 or bh < 8:
        return img
    amp = k * max(2.0, min(0.12 * bh, 0.03 * img.size[0]))
    ph = 2 * math.pi * 1.1 * t

    def off(x):
        a = max(0.0, min(1.0, x / bw))
        return amp * (a ** 1.2) * math.sin(2 * math.pi * 1.2 * a - ph) + 0.25 * amp * a * math.sin(2 * math.pi * 2.7 * a - 1.6 * ph)
    return _col_warp(img, box, off, strip=3, margin=int(math.ceil(amp * 1.3)) + 2)


def apply_shake(img, box, k, t):
    """Getar: area bergetar cepat ke segala arah (gempa, mesin, ledakan)."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    w, h = X1 - X0, Y1 - Y0
    if w < 8 or h < 8:
        return img
    amp = k * max(2.0, min(0.035 * max(w, h), 0.012 * W))
    n = int(t * 30)
    dx, dy = int(round(amp * _jit(n, 1))), int(round(amp * 0.7 * _jit(n, 2)))
    sx0, sy0 = min(max(0, X0 - dx), W - w), min(max(0, Y0 - dy), H - h)
    img.paste(img.crop((sx0, sy0, sx0 + w, sy0 + h)), (X0, Y0), _feather_mask(w, h))
    return img


def apply_glitch(img, box, k, t):
    """Glitch digital: warna merah-biru terpisah dan irisan horizontal bergeser, muncul dalam kedutan singkat."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    w, h = X1 - X0, Y1 - Y0
    if w < 8 or h < 8:
        return img
    n = int(t * 14)
    act = 1.0 if _jit(n, 5) > -0.35 else 0.25
    amp = max(2, int(0.022 * w * k * act))
    sh = max(1, int(amp * (0.5 + 0.5 * abs(_jit(n, 3)))))
    m = max(0, min(sh, X0, W - X1))          # sumber geseran diambil dari luar kotak (tanpa wrap di tepi)
    if m > 0:
        er, eg, eb = img.crop((X0 - m, Y0, X1 + m, Y1)).convert("RGB").split()
        out = Image.merge("RGB", (er.crop((m - m, 0, m - m + w, h)), eg.crop((m, 0, m + w, h)),
                                  eb.crop((m + m, 0, m + m + w, h))))
    else:
        out = img.crop((X0, Y0, X1, Y1)).convert("RGB")
    for j in range(3):
        if _jit(n, 10 + j) > (0.2 if act > 0.5 else 0.8):
            y0 = int((0.5 + 0.5 * _jit(n, 20 + j)) * max(1, h - 4))
            y1 = min(h, y0 + max(2, int(h * (0.04 + 0.08 * abs(_jit(n, 30 + j))))))
            strip = out.crop((0, y0, w, y1))
            out.paste(ImageChops.offset(strip, int(_jit(n, 40 + j) * amp * 3), 0), (0, y0))
    img.paste(out, (X0, Y0), _feather_mask(w, h))
    return img


def apply_shine(img, box, k, t):
    """Kilau: pita cahaya miring menyapu benda dari kiri ke kanan, lalu jeda sebentar."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    w, h = X1 - X0, Y1 - Y0
    if w < 8 or h < 8:
        return img
    per = 2.8
    ph = (t % per) / per
    if ph > 0.6:
        return img
    p = ph / 0.6
    bwid, slant = 0.28 * w, 0.5 * h
    x = -bwid - slant + _smooth(p) * (w + 2 * bwid + slant)
    band = Image.new("L", (w, h), 0)
    ImageDraw.Draw(band).polygon([(x, 0), (x + bwid, 0), (x + bwid - slant, h), (x - slant, h)], fill=255)
    band = band.filter(ImageFilter.GaussianBlur(max(2.0, bwid * 0.30)))
    amp = int(255 * 0.62 * k * math.sin(math.pi * p))
    add = band.point(lambda v: v * amp // 255)
    region = img.crop((X0, Y0, X1, Y1)).convert("RGB")
    img.paste(ImageChops.screen(region, Image.merge("RGB", (add, add, add))), (X0, Y0), _feather_mask(w, h))
    return img


def apply_blink(img, box, k, t):
    """Lampu berkedip tidak stabil: sebagian besar waktu menyala terang, sesekali redup atau mati sekejap."""
    W, H = img.size
    X0, Y0, X1, Y1 = _clip_box(box, W, H)
    w, h = X1 - X0, Y1 - Y0
    if w < 4 or h < 4:
        return img
    r = (_jit(int(t * 9), 7) + 1.0) / 2.0
    lv = (-0.55 if r < 0.22 else (-0.20 if r < 0.40 else 0.35)) * k
    patch = img.crop((X0, Y0, X1, Y1)).convert("RGB")
    out = ImageEnhance.Brightness(patch).enhance(max(0.2, 1.0 + lv))
    if lv > 0:
        bloom = patch.filter(ImageFilter.GaussianBlur(max(2.0, min(w, h) * 0.08))).point(lambda v: int(v * lv * 1.2))
        out = ImageChops.screen(out, bloom)
    img.paste(out, (X0, Y0), _feather_mask(w, h))
    return img


def apply_spotlight(img, obox, k):
    """Sorotan: sekitar objek menggelap halus sehingga objek menjadi pusat perhatian."""
    W, H = img.size
    ox0, oy0, ox1, oy1 = obox
    bw, bh = ox1 - ox0, oy1 - oy0
    if bw < 8 or bh < 8:
        return img
    sc = 8
    sw, sh = max(2, W // sc), max(2, H // sc)
    m = Image.new("L", (sw, sh), 0)
    cx, cy = (ox0 + ox1) / 2.0 / sc, (oy0 + oy1) / 2.0 / sc
    rx, ry = max(bw * 0.5 * 1.35, 0.14 * W) / sc, max(bh * 0.5 * 1.35, 0.10 * H) / sc
    ImageDraw.Draw(m).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(max(2.0, 0.10 * max(sw, sh)))).resize((W, H), Image.BILINEAR)
    dark = ImageEnhance.Brightness(img).enhance(1.0 - 0.58 * k)
    return Image.composite(img, dark, m)


def draw_glow_text(d, xy, text, font, fill, glow_color=(255, 255, 255),
                   glow_radius=3, glow_alpha=120, stroke_width=0, stroke_fill=None):
    """Gambar teks dengan efek glow (bayangan bersinar) di sekelilingnya.
    Menggambar teks beberapa kali dengan offset kecil untuk simulasi blur."""
    x, y = xy
    # Lapisan glow: gambar teks dengan warna glow di sekitar posisi utama
    for dx in range(-glow_radius, glow_radius + 1):
        for dy in range(-glow_radius, glow_radius + 1):
            if dx == 0 and dy == 0:
                continue
            d.text((x + dx, y + dy), text, font=font, fill=(*glow_color, glow_alpha),
                   stroke_width=stroke_width, stroke_fill=stroke_fill)
    # Teks utama di atasnya
    d.text((x, y), text, font=font, fill=fill,
           stroke_width=stroke_width, stroke_fill=stroke_fill)

# Efek transisi background yang tersedia: fade | slide_left | slide_right | zoom_in | wipe_left | none
TRANSITIONS = ("fade", "slide_left", "slide_right", "zoom_in", "wipe_left", "none")


_FONT_CACHE = {}
# Folder kode (induk storyvid/): font di assets/fonts dibagi semua projek.
CODE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_font(root, size, font_name=None):
    size = int(size)
    key = (root, size, font_name)
    f = _FONT_CACHE.get(key)
    if f is not None:
        return f
    paths = []
    if font_name:
        paths.append(os.path.join(root, "assets", "fonts", font_name))
        paths.append(os.path.join(CODE_ROOT, "assets", "fonts", font_name))
    paths += [p if os.path.isabs(p) else os.path.join(root, p) for p in FONTS]
    paths += [os.path.join(CODE_ROOT, p) for p in FONTS if not os.path.isabs(p)]
    for path in paths:
        try:
            f = ImageFont.truetype(path, size)
            break
        except OSError:
            continue
    if f is None:
        try:
            f = ImageFont.load_default(size)
        except TypeError:
            f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def make_background(root, name, W, H):
    if not name:
        name = "default"
    # Cari file di assets/bg dengan/tanpa ekstensi (png/jpg/jpeg/webp) sebelum fallback ke palette/gradient.
    p = assets.find_bg(root, name)
    if p:
        return ImageOps.fit(ImageOps.exif_transpose(Image.open(p)).convert("RGB"), (W, H))
    if name in PALETTE:
        top, bot = PALETTE[name]
    else:
        h = hashlib.md5(name.encode()).digest()
        top = tuple(120 + h[i] % 100 for i in range(3))
        bot = tuple(c // 2 for c in top)
    img = ImageOps.colorize(Image.linear_gradient("L").resize((W, H)), top, bot)
    ImageDraw.Draw(img).rectangle([0, int(H * 0.62), W, H], fill=tuple(int(c * 0.55) for c in bot))
    return img


def apply_transition(img, bg, t, dur, kind):
    """Terapkan efek transisi pada frame bg.

    img  : canvas saat ini (sudah ada karakter/teks di atasnya)
    bg   : background asli (tanpa karakter/teks)
    t    : waktu saat ini dalam detik (0 = awal scene)
    dur  : durasi transisi dalam detik
    kind : 'fade' | 'slide_left' | 'slide_right' | 'zoom_in' | 'wipe_left' | 'none'
    """
    if kind == "none" or dur <= 0:
        return img
    if t >= dur:
        return img
    p = max(0.0, t / dur)
    W, H = img.size

    if kind == "fade":
        # Mulai hitam, kemudian bg muncul perlahan
        black = Image.new("RGB", (W, H), BLACK)
        return Image.blend(black, img, p)

    if kind == "slide_left":
        # bg geser masuk dari kanan ke kiri
        offset = int(W * (1 - p))
        canvas = Image.new("RGB", (W, H), BLACK)
        canvas.paste(bg, (offset, 0))
        # Karakter/teks tetap di tempat (img sudah memiliki mereka)
        # Kita blend canvas bg dengan img berdasarkan p agar halus
        return Image.blend(canvas, img, p)

    if kind == "slide_right":
        # bg geser masuk dari kiri ke kanan
        offset = int(-W * (1 - p))
        canvas = Image.new("RGB", (W, H), BLACK)
        canvas.paste(bg, (offset, 0))
        return Image.blend(canvas, img, p)

    if kind == "zoom_in":
        # bg mulai diperbesar, kemudian normal
        scale = 1.0 + 0.4 * (1 - p)
        nw, nh = int(W * scale), int(H * scale)
        zoomed = bg.resize((nw, nh), Image.LANCZOS)
        ox = (nw - W) // 2
        oy = (nh - H) // 2
        canvas = Image.new("RGB", (W, H), BLACK)
        canvas.paste(zoomed, (-ox, -oy))
        return Image.blend(canvas, img, p)

    if kind == "wipe_left":
        # bg muncul dengan sapuan dari kiri ke kanan
        cut = int(W * p)
        canvas = Image.new("RGB", (W, H), BLACK)
        canvas.paste(bg.crop((0, 0, cut, H)), (0, 0))
        return Image.blend(canvas, img, p)

    return img


def layout_block(widths, space, maxw, align="left"):
    """Bungkus kata ke baris (lebar maks `maxw`). Return (placed, block_w, n_baris);
    placed = [(idx_kata, x_relatif, nomor_baris)], x relatif terhadap sisi kiri blok."""
    lines, curw = [[]], 0.0
    for i, ww in enumerate(widths):
        add = ww if not lines[-1] else ww + space
        if lines[-1] and curw + add > maxw:
            lines.append([])
            curw, add = 0.0, ww
        lines[-1].append((i, ww))
        curw += add
    line_w = [sum(ww for _, ww in ln) + space * (len(ln) - 1) for ln in lines]
    block_w = max(line_w) if line_w else 0.0
    placed = []
    for li, (ln, lw) in enumerate(zip(lines, line_w)):
        x = (block_w - lw) / 2 if align == "center" else (block_w - lw if align == "right" else 0.0)
        for i, ww in ln:
            placed.append((i, x, li))
            x += ww + space
    return placed, block_w, len(lines)


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ============================================================
# Animasi area (AI): kunci waktu + penggambar. Dipakai bersama oleh scene, kartu judul scene, dan intro.
# ============================================================
def _smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def make_area_key(area, W, H, mode, bg_kind, t0, t1, seed):
    """Kunci animasi satu jendela waktu [t0, t1) dari satu area AI (dict: box skala 0-1000, effect, label, living).

    box None pada hasil = tanpa animasi. mode: auto (efek pilihan AI) | zoom (semua zoom). bg_kind: image | frames |
    2d | ... (zoom penuh untuk makhluk hidup hanya pada gambar/frame; latar 2D tanpa efek untuk makhluk hidup)."""
    eff = str((area or {}).get("effect") or "zoom").strip().lower()
    if mode == "zoom" or eff not in assets.ANIM_EFFECTS:
        eff = "zoom"
    key = {"t0": t0, "t1": t1, "box": None, "obox": None, "scale": 1.0, "effect": eff, "seed": seed}
    blocked = area is not None and scene2d.zoom_blocked(area.get("label"), eff, bool(area.get("living")))
    if blocked and not (eff == "zoom" and bg_kind in ("image", "frames")):
        return key        # makhluk hidup: tanpa zoom-crop / efek yang menekuk tubuh
    try:
        x0, y0, x1, y1 = [float(v) for v in (area or {}).get("box")]
        x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
        bw, bh = (x1 - x0) / 1000.0, (y1 - y0) / 1000.0
        if bw > 0 and bh > 0:
            ob = (x0 / 1000.0 * W, y0 / 1000.0 * H, x1 / 1000.0 * W, y1 / 1000.0 * H)
            px, py = bw * W * LZOOM_PAD, bh * H * LZOOM_PAD      # sedikit sekitar objek ikut terambil
            key["obox"] = ob
            key["box"] = (max(0.0, ob[0] - px), max(0.0, ob[1] - py), min(float(W), ob[2] + px), min(float(H), ob[3] + py))
            key["scale"] = max(LZOOM_MIN, min(LZOOM_MAX, LZOOM_TARGET / max(bw, bh)))
            if key["effect"] == "zoom":
                # Zoom-crop (potong + tempel area) DIMATIKAN: semua zoom memakai zoom PENUH seluruh frame ke arah objek,
                # jendela potong dijaga agar objek tidak terpotong. Makhluk hidup dibatasi lebih kecil.
                key["effect"] = "fullzoom"
                key["scale"] = min(FZOOM_MAX if blocked else FZOOM_MAX_OBJ, key["scale"])
    except (TypeError, ValueError):
        pass    # box None / tidak valid -> tanpa animasi
    return key


def window_env(key, t):
    """(u, p): u = intensitas 0..1 (masuk halus, tahan, keluar halus), p = progres jendela 0..1."""
    t0, t1 = key["t0"], key["t1"]
    if t < t0 or t >= t1:
        return 0.0, 0.0
    seg = t1 - t0
    d_in, d_out = min(LZOOM_IN, 0.35 * seg), min(LZOOM_OUT, 0.30 * seg)
    if t < t0 + d_in:
        u = _smooth((t - t0) / d_in)
    elif t > t1 - d_out:
        u = _smooth((t1 - t) / d_out)
    else:
        u = 1.0
    return u, (t - t0) / seg


def render_area_key(img, key, t):
    """Terapkan efek satu kunci pada gambar di waktu t (gambar apa adanya bila di luar jendela / tanpa box)."""
    if key is None or key["box"] is None:
        return img
    u, p = window_env(key, t)
    if u <= 1e-3:
        return img
    eff, box, ob, seed = key["effect"], key["box"], key["obox"], key["seed"]
    if eff == "fullzoom":
        return apply_full_zoom(img, ob, 1.0 + (key["scale"] - 1.0) * u * (1.0 + LZOOM_DRIFT * p))
    if eff == "zoom":
        return apply_local_zoom(img, box, 1.0 + (key["scale"] - 1.0) * u * (1.0 + LZOOM_DRIFT * p))
    if eff == "sway":
        return apply_sway(img, box, u, t)
    if eff == "ripple":
        return apply_ripple(img, box, u, t)
    if eff == "pulse":
        return apply_pulse(img, box, u, t)
    if eff == "steam":
        return draw_steam(img, ob, u, t, seed)
    if eff == "rain":
        return draw_rain(img, ob, u, t, seed)
    if eff == "snow":
        return draw_snow(img, ob, u, t, seed)
    if eff == "sparkle":
        return draw_sparkle(img, ob, u, t, seed)
    if eff == "fire":
        return draw_fire(img, ob, u, t, seed)
    if eff == "smoke":
        return draw_smoke(img, ob, u, t, seed)
    if eff == "fog":
        return draw_fog(img, ob, u, t, seed)
    if eff == "leaves":
        return draw_leaves(img, ob, u, t, seed)
    if eff == "petals":
        return draw_petals(img, ob, u, t, seed)
    if eff == "bubbles":
        return draw_bubbles(img, ob, u, t, seed)
    if eff == "lightning":
        return draw_lightning(img, ob, u, t, seed)
    if eff == "embers":
        return draw_embers(img, ob, u, t, seed)
    if eff == "dust":
        return draw_dust(img, ob, u, t, seed)
    if eff == "confetti":
        return draw_confetti(img, ob, u, t, seed)
    if eff == "flutter":
        return apply_flutter(img, box, u, t)
    if eff == "shake":
        return apply_shake(img, box, u, t)
    if eff == "glitch":
        return apply_glitch(img, box, u, t)
    if eff == "shine":
        return apply_shine(img, box, u, t)
    if eff == "blink":
        return apply_blink(img, box, u, t)
    if eff == "spotlight":
        return apply_spotlight(img, ob, u)
    return img


def _cine_from(fx, bg_kind="image"):
    """Setelan cinematic (Ken Burns, grade, grain, letterbox, bloom) dari dict efek scene / intro."""
    fx = fx if isinstance(fx, dict) else {}
    kb = str(fx.get("kenburns") or "none")
    gr = str(fx.get("grade") or "none")
    cine = {
        "kenburns": kb if (kb in assets.CINEMATIC_KENBURNS and bg_kind != "video") else "none",
        "kb_amount": _num(fx.get("kb_amount"), 0.12) or 0.12,
        "grade": gr if gr in assets.CINEMATIC_GRADES else "none",
        "grade_amount": _num(fx.get("grade_amount"), 0.8),
        "grain": _num(fx.get("grain"), 0.0),
        "letterbox": _num(fx.get("letterbox"), 0.0),
        "bloom": _num(fx.get("bloom"), 0.0),
    }
    cine["on"] = (cine["kenburns"] != "none" or cine["grade"] != "none"
                  or cine["grain"] > 0 or cine["letterbox"] > 0 or cine["bloom"] > 0)
    return cine


class TitleFx:
    """Efek gambar kartu judul scene dan intro: animasi area AI + cinematic (Ken Burns, grade, bloom, grain,
    letterbox, vignette). Hanya GAMBAR yang dianimasikan (teks digambar sesudahnya, tetap tajam dan diam).

    effects   : dict efek (kunci sama dengan efek scene: kenburns, kb_amount, grade, ..., vignette)
    area      : dict area AI (box 0-1000, effect, label, living) atau None
    area_mode : auto | zoom | none
    t0, t1    : jendela animasi area (detik, relatif awal kartu); total = lama kartu (untuk progres Ken Burns)."""

    def __init__(self, W, H, effects=None, area=None, area_mode="auto", t0=0.0, t1=None, total=1.0, seed=7):
        self.W, self.H = W, H
        self.seed = int(seed)             # dipakai juga untuk memilih suara dari kolam (variasi antar kartu)
        self.total = max(1e-3, float(total))
        fx = effects if isinstance(effects, dict) else {}
        self.cine = _cine_from(fx)
        self.vignette = _num(fx.get("vignette"), 0.0)
        mode = str(area_mode or "auto").strip().lower()
        self.key = None
        if mode != "none" and isinstance(area, dict):
            t1 = self.total if t1 is None else t1
            k = make_area_key(area, W, H, mode, "image", float(t0), max(float(t0) + 0.5, float(t1)), seed)
            self.key = k if k["box"] is not None else None
        self.on = self.key is not None or self.cine["on"] or self.vignette > 0

    def apply(self, img, t, i=0):
        """Gambar dasar pada waktu t (detik dari awal kartu), i = nomor frame (untuk grain)."""
        if not self.on:
            return img
        img = render_area_key(img, self.key, t)
        c = self.cine
        if c["kenburns"] != "none":
            img = apply_kenburns(img, c["kenburns"], c["kb_amount"], t / self.total)
        if c["grade"] != "none":
            img = apply_grade(img, c["grade"], c["grade_amount"])
        img = apply_bloom(img, c["bloom"])
        img = apply_grain(img, c["grain"], i)
        img = apply_letterbox(img, c["letterbox"])
        if self.vignette > 0:
            img = apply_vignette(img, self.vignette)
        return img


class SceneRender:
    def __init__(self, root, W, H, fps, scene, words, env, nframes, highlight_style=None, narasi_font=None,
                 quote_style=None, emphasis_style=None, title_font=None, narasi_display=None, stickers=None,
                 emphasis_color=None):
        self.root = root
        self.W, self.H, self.fps, self.n = W, H, fps, nframes
        self.env = env
        self.narasi_font = narasi_font
        self.title_font = title_font
        self.title_font_name = title_font       # nama berkas asli (self.title_font nanti jadi objek font)
        # gaya per-scene (JSON cerita) menimpa gaya global dari CLI/UI; nilai tak dikenal diabaikan
        _qs = str(scene.get("quote_style") or quote_style or "").strip().lower()
        _es = str(scene.get("emphasis_style") or emphasis_style or "").strip().lower()
        self.quote_style = _qs if _qs in QUOTE_STYLES else ""
        self.emphasis_style = _es if _es in EMPHASIS_STYLES else ""
        _ec = str(scene.get("emphasis_color") or emphasis_color or "").strip().lower()
        self.emphasis_color = _ec if _ec in EMPHASIS_COLORS else "gold"
        # tampilan teks: per-scene (JSON cerita) menimpa global; hanya memengaruhi gambar, bukan audio/timing TTS
        _nd = str(scene.get("narasi_display") or narasi_display or "").strip().lower()
        self.highlight_only = _nd == "highlight"
        self.summary_only = _nd == "summary"
        self.keypop = _nd == "keypop"
        self.env_lip = smooth_env(env)  # envelope halus untuk memilih frame lipsync
        # Mode animasi bg: fps (berdasarkan waktu) | sentence (ganti frame tiap kalimat) | lipsync (suara)
        _mode = str(scene.get("bg_frame_mode") or "").strip().lower()
        if _mode not in ("fps", "sentence", "lipsync"):
            _mode = "lipsync" if scene.get("bg_lipsync") else "fps"  # field lama
        self.bg_mode = _mode
        self.bg_lipsync = _mode == "lipsync"
        self.scene = scene
        # percakapan: [(mulai, selesai, "A"|"B")] detik absolut scene (diisi main.py); dasar lipsync dua karakter
        self.speaker_spans = [(float(a), float(b), str(s)) for a, b, s in (scene.get("speaker_spans") or [])
                              if isinstance(scene.get("speaker_spans"), list)]
        self.words = self._prepare_words(words)
        self.highlight_style = highlight_style
        self.hl_style = font_styles.get_highlight_style(highlight_style)
        self.anim = scene.get("anim", "karaoke")  # karaoke | popin | typewriter
        self.bg = make_background(root, scene.get("bg", "default"), W, H)
        self.bg_raw = self.bg.copy()  # bg asli tanpa karakter/teks, untuk transisi
        bg_name = scene.get("bg", "default")
        self.bg_frames = assets.list_bg_frames(root, bg_name)
        self.bg_fps = _num(scene.get("bg_fps"), 24)     # kecepatan animasi kumpulan frame gambar (per scene)
        if not self.bg_frames:
            # Background video: diekstrak dan diputar pada FPS global (tab Cerita), bukan bg_fps scene
            self.bg_fps = float(fps)
            self.bg_frames = assets.list_bg_video_frames(root, bg_name, fps=self.bg_fps)
        # jenis sumber: 2d | image | frames | video | none. Video: semua efek animasi (area + Ken Burns) dimatikan.
        _is2d_src = str(scene.get("bg_source") or "").strip().lower() == "2d"
        self.bg_kind = "2d" if (_is2d_src and not scene.get("_backdrop")) else assets.bg_kind(root, bg_name)     # backdrop: jenis asli file (image | frames | video)
        # Kartu judul scene: HANYA gambar diam (video / frame animasi tidak didukung). Prioritas dasar kartu:
        # gambar judul pilihan (title_image) > latar 2D (digambar bertahap) > gambar background scene
        # (untuk background frame animasi / video dipakai frame pertamanya sebagai gambar diam).
        self.title_still = None
        if not (str(scene.get("bg_source") or "").strip().lower() == "2d" and isinstance(scene.get("scene2d"), dict)):
            if not assets.find_bg(root, bg_name):
                _first = (self.bg_frames or [None])[0]
                if _first:
                    try:
                        self.title_still = ImageOps.fit(ImageOps.exif_transpose(Image.open(_first)).convert("RGB"), (W, H))
                    except Exception:
                        self.title_still = None
        self.black = Image.new("RGB", (W, H), BLACK)
        self.transition = scene.get("transition", "none")
        self.transition_dur = _num(scene.get("transition_dur"), FADE)
        self.effects = scene.get("effects") if isinstance(scene.get("effects"), dict) else {}
        self.vignette = _num(self.effects.get("vignette"), 0.0)
        self.glow_text = bool(self.effects.get("glow", False))
        self.cine = _cine_from(self.effects, self.bg_kind)
        self.cine_on = self.cine["on"]
        self.margin = int(W * 0.08)
        self.pad_x = int(W * PAD_X_RATIO)   # zona aman: teks tidak pernah melewati ini
        self.pad_y = int(H * PAD_Y_RATIO)

        # Kalimat -> rentang kata (fungsi yang sama dipakai main.py untuk timing TTS)
        self.sentence_ranges = assets.sentence_ranges(scene.get("text", ""), len(self.words))
        self.uses_2d = str(scene.get("bg_source") or "").strip().lower() == "2d" and isinstance(scene.get("scene2d"), dict)
        self.text_areas = [a for a in (scene.get("text_areas") or []) if isinstance(a, dict)] \
            if isinstance(scene.get("text_areas"), list) else []

        # Tata letak SEKALI di sini (bukan tiap frame): font dikecilkan per kalimat sampai muat,
        # lalu blok digeser masuk ke zona aman layar.
        self._layouts, self._word_sent = [], [0] * len(self.words)
        for si, (s, e) in enumerate(self.sentence_ranges):
            self._layouts.append(self._fit_sentence(si, s, e))
            for k in range(s, e + 1):
                self._word_sent[k] = si
        self._starts = [w["start"] for w in self.words]
        # Mode keypop: frasa kata kunci besar + waktu tampilnya (dihitung sekali; cache render per frasa)
        self._kp_groups = self._build_keypop() if self.keypop else []
        self._kp_starts = [g[2] for g in self._kp_groups]
        self._kp_cache = {}
        self._kp_slot = {}
        self._kp_plan = keypop.heuristic_plan(self.keypop_phrases(), scene.get("keypop_style")) if self.keypop else []
        # Waktu mulai tiap kalimat (detik, absolut di scene): dasar pergantian frame per kalimat
        self.sent_starts = [self.words[a]["start"] for (a, _b) in self.sentence_ranges if a < len(self.words)]
        self.trans_dir = str(scene.get("transition_dir") or "left")
        _fk = str(scene.get("frame_transition") or "fade").strip().lower()
        self.frame_trans_kind = _fk if _fk in TRANSITION_KINDS else "fade"
        self.frame_trans_dur = max(0.05, _num(scene.get("frame_transition_duration"), 0.3))
        _tk = str(scene.get("title_transition") or "none").strip().lower()
        self.title_trans_kind = _tk if _tk in TRANSITION_KINDS else "none"
        self.title_trans_dur = max(0.0, _num(scene.get("title_transition_duration"), 0.5))
        self._title_last = None
        self.fs = self._layouts[0]["fs"] if self._layouts else int(W * FS_MAX_RATIO)

        self.title_style = font_styles.get_style(scene.get("title_style") or TITLE_DEFAULT_STYLE)
        self.title_effect = str(scene.get("title_effect") or assets.DEFAULT_TITLE_EFFECT)
        if self.title_effect not in assets.TITLE_EFFECTS:
            self.title_effect = assets.DEFAULT_TITLE_EFFECT
        _tp = str(scene.get("title_pos") or "top").strip().lower()
        self.title_pos = _tp if _tp in TITLE_POSITIONS else "top"
        _ts = str(scene.get("title_size") or DEFAULT_TITLE_SIZE).strip().lower()
        self.title_size_key = _ts if _ts in TITLE_SIZES else DEFAULT_TITLE_SIZE
        self.tb_h = int(self.H * TITLE_BANNER)       # tinggi banner (menyesuaikan jumlah baris + ukuran font)
        self.tband_h = int(self.H * TITLE_BAND)
        self._tl_cache = {}
        self.title_font = self._fit_title_font(root)
        self.title = str(scene.get("title") or "").strip()
        self.title_image = str(scene.get("title_image") or "").strip()
        # Pembuka bergaya quote: kartu quote besar menggantikan banner judul (teks quote: assets.scene_open_quote)
        self.open_mode = assets.open_mode(scene)
        self.open_quote = assets.scene_open_quote(scene) if self.open_mode == "quote" else ""
        _oa = str(scene.get("open_anim") or "").strip().lower()
        self.open_anim = _oa if _oa in ("typewriter", "word", "fade", "slide_up", "zoom", "blur_in") else "fade"
        self._quote_card = None
        self.chip_on = self.open_mode == "chip" and bool(str(scene.get("title") or "").strip())
        self._chip = None
        # Konsep masalah_solusi: label peran (MASALAH merah | SOLUSI hijau) di pojok kanan atas selama scene
        self.role = assets.scene_role(scene)
        self._role_layer = None
        self.title_duration = _num(scene.get("title_duration"), 3.0)
        self.title_img = None
        if self.title_image:
            p = assets.find_title(root, self.title_image)
            if p:
                try:
                    self.title_img = ImageOps.fit(ImageOps.exif_transpose(Image.open(p)).convert("RGB"), (W, H))
                except Exception:
                    self.title_img = None

        # Kartu judul: fase pertama scene (tanpa suara), lalu narasi + bg.
        # Aturan yang SAMA dengan main.py (assets.scene_title_dur) supaya audio & frame sejajar.
        self.title_pause_before, self.title_text_dur, self.title_pause_after = assets.scene_title_parts(scene)
        self.title_dur = assets.scene_title_dur(scene)  # total kartu = jeda + judul + jeda
        self.title_frames = int(round(self.title_dur * fps))
        self._card = None
        self.duration = nframes / fps
        # Latar 2D otomatis (bg_source=2d): digambar dari spesifikasi scene; elemen muncul per kalimat.
        self.scene2d = None
        self._bk = False              # backdrop: gambar/video aset sebagai latar di bawah papan (bg_mix=backdrop)
        _spec = scene.get("scene2d") if str(scene.get("bg_source") or "") == "2d" else None
        if isinstance(_spec, dict):
            if _spec.get("style") == "collage":
                # kolase objek (gaya Vox): layer PNG transparan muncul berurutan di atas kertas, sesuai kata pemicu
                self.scene2d = collage.CollageBoard(_spec, W, H, self.sent_starts or [self.title_dur], base_t=self.title_dur,
                                                    palette=str(scene.get("bg2d_board_theme") or "").strip().lower(),
                                                    fx={"enter": scene.get("bg2d_enter") or None,
                                                        "post": scene.get("bg2d_post") or None},
                                                    words=self.words, ranges=self.sentence_ranges)
            elif _spec.get("style") == "story":
                # cerita 2D siluet (horor): latar berlapis, tokoh siluet, properti, efek dipicu kalimat / kata
                self.scene2d = story2d.StoryBoard(_spec, W, H, self.sent_starts or [self.title_dur], base_t=self.title_dur,
                                                  fx={"post": scene.get("bg2d_post") or None},
                                                  words=self.words, ranges=self.sentence_ranges)
            elif scene.get("_backdrop"):
                # backdrop: gambar / frame / video aset di bawah papan presentasi transparan. Ken Burns, tahan-frame, dan
                # letterbox dikenakan pada lapisan dasar SAJA (teks papan tidak ikut bergeser atau terpotong); grade, bloom,
                # grain, vignette, dan efek film tetap pada hasil gabungan.
                self._bk = True
                self.vid_hold, self.mid_hold = None, None      # diisi di bawah; title_frame() di bawah sudah memanggil _backdrop_base
                self._bk_still = self.bg.copy()
                self._bk_cine = _cine_from(self.effects, "image")      # bukan "video": Ken Burns boleh juga di atas video
                self.scene2d = backdrop2d.BackdropBoard(_spec, W, H, self.sent_starts or [self.title_dur], base_t=self.title_dur,
                                                        palette=str(scene.get("bg2d_board_theme") or "").strip().lower(),
                                                        fx={"post": scene.get("bg2d_post") or None},
                                                        title_sentences=[self.title] if self.title else None,
                                                        dim=scene.get("bg2d_dim"),
                                                        base_fn=self._backdrop_base, base_post=self._backdrop_post,
                                                        board_fx={"text_anim": scene.get("bg2d_text_anim") or None,
                                                                  "counter": {"on": True, "off": False}.get(str(scene.get("bg2d_counter") or "").lower()),
                                                                  "slide": str(scene.get("bg2d_slide") or "").strip().lower() == "on",
                                                                  "frame": scene.get("bg2d_frame") or None,
                                                                  "steps": scene.get("bg2d_steps") or None,
                                                                  "enter": scene.get("bg2d_enter") or None})
            elif _spec.get("style") == "hybrid":
                # hybrid: adegan cerita (diredupkan) + papan presentasi transparan di atasnya
                self.scene2d = hybrid2d.HybridBoard(_spec, W, H, self.sent_starts or [self.title_dur], base_t=self.title_dur,
                                                    palette=str(scene.get("bg2d_board_theme") or "").strip().lower(),
                                                    fx={"post": scene.get("bg2d_post") or None},
                                                    words=self.words, ranges=self.sentence_ranges,
                                                    title_sentences=[self.title] if self.title else None,
                                                    board_fx={"text_anim": scene.get("bg2d_text_anim") or None,
                                                              "counter": {"on": True, "off": False}.get(str(scene.get("bg2d_counter") or "").lower()),
                                                              "slide": str(scene.get("bg2d_slide") or "").strip().lower() == "on",
                                                              "frame": scene.get("bg2d_frame") or None,
                                                              "steps": scene.get("bg2d_steps") or None,
                                                              "enter": scene.get("bg2d_enter") or None})
            else:
                # papan presentasi: kotak, tabel, panah, sorotan
                self.scene2d = board2d.Board2D(_spec, W, H, self.sent_starts or [self.title_dur], base_t=self.title_dur,
                                               palette=str(scene.get("bg2d_board_theme") or "").strip().lower(),
                                               fx={"text_anim": scene.get("bg2d_text_anim") or None,
                                                   "counter": {"on": True, "off": False}.get(str(scene.get("bg2d_counter") or "").lower()),
                                                   "slide": str(scene.get("bg2d_slide") or "").strip().lower() == "on",
                                                   "frame": scene.get("bg2d_frame") or None,
                                                   "steps": scene.get("bg2d_steps") or None,
                                                   "enter": scene.get("bg2d_enter") or None,
                                                   "post": scene.get("bg2d_post") or None},
                                               title_sentences=[self.title] if self.title else None)
            self.bg_frames = self.bg_frames if self._bk else []       # latar 2D: frame/video aset tidak dipakai (backdrop memakainya sebagai dasar)
            self.scene2d.fit_title_timeline(self.title_dur)   # jadwal menggambar objek di kartu judul
            self.bg = self.scene2d.title_frame()        # gambar jadi kartu judul (dasar setelah animasi selesai)
            self.bg_raw = self.bg.copy()
            if str(scene.get("area_effect") or "auto").strip().lower() != "none":
                # area + efek per kalimat langsung dari elemen yang digambar (tanpa AI membaca gambar)
                scene["anim_areas"] = self.scene2d.anim_areas(assets.split_into_sentences(str(scene.get("text", ""))))
            else:
                scene["anim_areas"] = []
        # Video latar lebih pendek dari narasi: putar sekali, lalu frame terakhir ditahan dan dihidupkan
        # (zoom pelan + animasi area dari AI pada frame terakhir). video_end="loop" = perilaku lama (diulang).
        self.vid_hold = None          # detik absolut saat video selesai (None = tidak ditahan)
        # Tahan frame pintar (video_end=smart): main.py memilih titik-titik tahan -> scene["video_hold"]["holds"]
        # [{h: detik narasi mulai tahan, dur, sentence}]. Video diputar, frame ditahan sepanjang dur, video lanjut.
        # self.mid_hold = [(awal_abs, akhir_abs, detik_video_yang_ditahan, dur), ...] (urut waktu), atau None.
        self.mid_hold = None
        _vh = scene.get("video_hold")
        if (self.bg_kind == "video" and self.bg_frames and self.bg_mode == "fps" and isinstance(_vh, dict)
                and isinstance(_vh.get("holds"), list) and assets.video_end_mode(scene) == "smart"):
            _clip = len(self.bg_frames) / max(self.bg_fps, 1e-3)
            _narr = (self.n - self.title_frames) / float(self.fps)
            try:
                _hs = sorted(({"h": float(x["h"]), "dur": float(x["dur"])} for x in _vh["holds"]),
                             key=lambda x: x["h"])
            except (TypeError, ValueError, KeyError):
                _hs = []
            _lst, _acc, _ok = [], 0.0, bool(_hs) and _narr > _clip + 0.2
            if _ok:
                _hs[-1]["dur"] = (_narr - _clip) - sum(x["dur"] for x in _hs[:-1])   # total ditahan = selisih durasi
            for _x in _hs if _ok else []:
                _v = _x["h"] - _acc                       # detik video yang tampil saat tahanan ini mulai
                if (_x["dur"] < 0.3 or not (0.2 <= _v <= _clip - 0.2)
                        or (_lst and _x["h"] < _lst[-1][1] - self.title_dur - 1e-6)):
                    _ok = False
                    break
                _lst.append((self.title_dur + _x["h"], self.title_dur + _x["h"] + _x["dur"], _v, _x["dur"]))
                _acc += _x["dur"]
            if _ok and _lst:
                self.mid_hold = _lst
        if (self.mid_hold is None and self.bg_kind == "video" and self.bg_frames and self.bg_mode == "fps"
                and assets.video_end_mode(scene) != "loop"):
            _clip = len(self.bg_frames) / max(self.bg_fps, 1e-3)
            _narr = (self.n - self.title_frames) / float(self.fps)
            if _narr > _clip + 0.2:
                self.vid_hold = self.title_dur + _clip
        self.zoom_keys = self._build_zoom_keys()
        self._zoom_ts = [k["t0"] for k in self.zoom_keys]
        # Stiker hidup (emoji, ikon vektor, maskot): rencana per scene dari main.py (scene["sticker_spec"]).
        self.stickers = None
        _sopts = stickers_mod.normalize_opts(stickers) if isinstance(stickers, dict) else None
        _sspec = scene.get("sticker_spec")
        if (_sopts and _sopts["mode"] != "off" and isinstance(_sspec, dict) and self.sent_starts
                and (_sspec.get("items") or _sopts["mascot"]["on"])):
            try:
                self.stickers = stickers_mod.StickerLayer(
                    _sspec, _sopts, W, H, self.sent_starts, words=self.words, ranges=self.sentence_ranges,
                    text_pos=scene.get("text_pos"), base_t=self.title_dur, end_t=self.n / float(fps))
            except Exception as e:      # stiker tidak boleh menggagalkan render
                print(f"[stiker] dinonaktifkan untuk scene ini: {type(e).__name__}: {e}", flush=True)
        # Efek gambar kartu judul: animasi area AI (area dibaca main.py dari gambar kartu; tidak untuk latar 2D yang
        # sudah digambar bertahap) + cinematic scene (Ken Burns, grade, bloom, grain, letterbox, vignette).
        _ta = scene.get("title_anim_area") if (self.scene2d is None and isinstance(scene.get("title_anim_area"), dict)) else None
        _fx_title = self.effects
        if self.scene2d is not None:
            # Papan 2D memakai area atas layar (mulai ~3,5% tinggi): letterbox dan Ken Burns memotong teks/judul di sana.
            # Grade, bloom, grain, vignette tetap berlaku.
            _fx_title = dict(self.effects, letterbox=0.0, kenburns="none")
            self.cine = _cine_from(_fx_title, self.bg_kind)
            self.cine_on = self.cine["on"]
        self.title_fx = TitleFx(W, H, effects=_fx_title, area=_ta,
                                area_mode=scene.get("area_effect") or "auto",
                                t0=min(0.2, self.title_dur * 0.2), t1=self.title_dur, total=self.title_dur,
                                seed=4000 + len(str(scene.get("title") or "")))

    # ------------------------------------------------------------ data kata
    @staticmethod
    def _prepare_words(words):
        out, prev, nb, prev_bold = [], 0.0, 0, False
        for w in words or []:
            w = dict(w)
            txt = str(w.get("text", "")).replace("**", "")
            w["text"] = txt
            w["bold"] = bool(w.get("bold", False))
            if w["bold"] and not prev_bold:
                nb += 1                         # frasa penegasan baru: kata berurutan satu frasa memakai warna yang sama
            w["bidx"] = max(0, nb - 1)
            prev_bold = w["bold"]
            w["quote"] = bool(w.get("quote", False))
            w["qidx"] = int(w.get("qidx", 0) or 0)
            w["start"] = max(prev, float(w.get("start", 0.0)))  # urutan waktu tak boleh mundur
            w["end"] = max(w["start"], float(w.get("end", w["start"])))
            prev = w["start"]
            out.append(w)
        return out

    # ------------------------------------------------------------ tata letak
    @staticmethod
    def _stroke(fs):
        return max(2, int(round(fs * 0.07)))

    def _is_shown(self, w):
        """Apakah kata ini digambar di layar (mode highlight: hanya kata kutipan atau penegasan)."""
        return (not self.highlight_only) or bool(w["bold"]) or bool(w["quote"])

    def _fit_sentence(self, si, s, e):
        """Cari ukuran font terbesar yang membuat kalimat muat, lalu tempatkan di anchor-nya.

        Anchor (x, y) dari text_areas = titik mulai kalimat (skala 0-1000); x dipakai sebagai
        sisi kiri / tengah / kanan sesuai align. Blok selalu digeser masuk ke zona aman."""
        W, H = self.W, self.H
        area = self.text_areas[si] if si < len(self.text_areas) else None
        align = "left"
        if area:
            al = str(area.get("align", "left")).lower()
            align = al if al in ("left", "center", "right") else "left"
            ax = _num(area.get("x"), 150) / 1000.0 * W
            ay = _num(area.get("y"), 700) / 1000.0 * H
            if self.uses_2d:                   # latar 2D: teks tidak boleh naik ke area objek
                ay = max(ay, H * 0.66)
            max_h = max(0.15 * H, min(0.30 * H, H - self.pad_y - ay))
        else:
            ax = {"left": self.margin, "center": W / 2, "right": W - self.margin}[align]
            ay = H * 0.66
            max_h = 0.28 * H
        if align == "left":
            avail = W - self.pad_x - ax
        elif align == "right":
            avail = ax - self.pad_x
        else:
            avail = 2 * min(ax - self.pad_x, W - self.pad_x - ax)
        wrap_w = max(0.75 * W, min(avail, W - 2 * self.pad_x))

        # indeks kata yang tampil: semua kata, atau hanya kata kutipan/penegasan (mode "highlight").
        # Kata tersembunyi tetap ada di self.words (waktu TTS tidak berubah), hanya tidak digambar/ditata.
        if self.keypop:                        # mode kata kunci besar: tidak ada blok kalimat biasa
            idxs = []
        elif self.summary_only:                # mode ringkasan: hanya kata kunci tiap kalimat
            idxs = [s + r for r in narasi_summary.pick_keywords(self.words[s:e + 1])]
        else:
            idxs = [k for k in range(s, e + 1) if self._is_shown(self.words[k])]
        ws = [self.words[k] for k in idxs]
        fs_max = int(W * FS_MAX_RATIO)
        fs_min = max(14, int(W * FS_MIN_RATIO))
        if not ws:   # kalimat tanpa kutipan/penegasan di mode highlight: tidak ada teks untuk kalimat ini
            font = load_font(self.root, fs_max, self.narasi_font)
            return {"s": s, "e": e, "font": font, "fs": fs_max, "sw": self._stroke(fs_max), "words": [],
                    "box": (0.0, 0.0, 0.0, 0.0)}
        best = None
        # batas bawah dilonggarkan (8px) bila kalimat/kata terlalu panjang untuk ukuran normal
        for fs in list(range(fs_max, fs_min - 1, -2)) + list(range(fs_min - 2, 7, -2)):
            font = load_font(self.root, fs, self.narasi_font)
            sw = self._stroke(fs)
            space = font.getlength(" ")
            widths = [font.getlength(w["text"]) + (2 if w["bold"] else 0) for w in ws]
            placed, bw, nl = layout_block(widths, space, wrap_w - 2 * sw, align)
            line_h = fs * LINE_SPACING
            best = (fs, font, placed, bw, nl * line_h, sw, line_h)
            if nl * line_h <= max_h and bw + 2 * sw <= W - 2 * self.pad_x:
                break
        fs, font, placed, bw, bh, sw, line_h = best
        bw_eff = bw + 2 * sw
        bx = ax if align == "left" else (ax - bw_eff if align == "right" else ax - bw_eff / 2)
        bx = max(self.pad_x, min(bx, W - self.pad_x - bw_eff))   # geser masuk ke zona aman
        by = max(self.pad_y, min(ay, H - self.pad_y - bh))
        words = [(idxs[i], bx + sw + x, by + li * line_h) for i, x, li in placed]
        return {"s": s, "e": e, "font": font, "fs": fs, "sw": sw, "words": words,
                "box": (bx, by, bw_eff, bh)}

    def _wrap_title(self, title, font, max_w):
        meas = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        lines, cur = [], ""
        for w in title.split():
            # kata tunggal lebih lebar dari max_w: pecah per huruf supaya tidak terpotong layar
            while meas.textlength(w, font=font) > max_w and len(w) > 1:
                k = len(w) - 1
                while k > 1 and meas.textlength(w[:k], font=font) > max_w:
                    k -= 1
                if cur:
                    lines.append(cur)
                    cur = ""
                lines.append(w[:k])
                w = w[k:]
            trial = (cur + " " + w).strip()
            if cur and meas.textlength(trial, font=font) > max_w:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        if cur:
            lines.append(cur)
        return lines

    def _fit_title_font(self, root):
        font = self._fit_title_font_raw(root)
        n = max(1, len(self.title_lines or [1]))
        size = getattr(font, "size", int(self.W * 0.06))
        self.tb_h = int(max(self.H * 0.09, n * size * 1.2 + self.H * 0.03))
        self.tband_h = self.tb_h + int(self.H * 0.02)
        return font

    def _fit_title_font_raw(self, root):
        """Font judul: mulai 6,6% lebar, di-wrap ke lebar 90%, dikecilkan sampai muat di banner."""
        title = str(self.scene.get("title") or "").strip().replace("**", "")
        if self.title_style.get("uppercase"):
            title = title.upper()
        self.title_text = title
        ratio = TITLE_SIZES[self.title_size_key]
        if ratio is None:      # otomatis: makin sedikit karakter makin besar (12,5% lebar -> 6% untuk judul panjang)
            ratio = max(0.060, min(0.125, 0.135 - 0.0013 * len(title)))
        size = int(self.W * ratio)
        font = load_font(root, size, self.title_font)
        self.title_lines = []
        if not title:
            return font
        meas = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        while True:
            self.title_lines = self._wrap_title(title, font, self.W * 0.9)
            widest = max((meas.textlength(ln, font=font) for ln in self.title_lines), default=0)
            if size <= 12 or (len(self.title_lines) * size * 1.2 <= self.H * TITLE_MAX_H
                              and widest <= self.W * 0.9):
                return font
            size -= 4
            font = load_font(root, size, self.title_font)

    # ------------------------------------------------------------ teks narasi
    def _word_color(self, w):
        if w["bold"]:
            if self.emphasis_color == "rainbow":
                return RAINBOW_COLORS[w.get("bidx", 0) % len(RAINBOW_COLORS)]
            return GOLD
        if w["quote"]:
            return QUOTE_COLORS[w["qidx"] % len(QUOTE_COLORS)]
        return WHITE

    # ------------------------------------------------------------ kata kunci besar (keypop)
    def _build_keypop(self):
        """Frasa kata kunci (1-3 kata berurutan) dari tiap kalimat -> [(idx_awal, idx_akhir, tampil_mulai, tampil_selesai)].
        Muncul tepat saat kata pertama diucapkan; hilang setelah kata terakhir selesai (+tahan singkat) atau saat frasa
        berikutnya muncul. Waktu diambil dari kata asli, jadi tetap sinkron dengan suara TTS."""
        groups = []
        for (s, e) in self.sentence_ranges:
            if s >= len(self.words):
                continue
            e = min(e, len(self.words) - 1)
            cur = []
            for k in (s + r for r in narasi_summary.pick_keywords(self.words[s:e + 1])):
                if cur and k == cur[-1] + 1 and len(cur) < KEYPOP_MAX_WORDS:
                    cur.append(k)
                    continue
                if cur:
                    groups.append((cur[0], cur[-1]))
                cur = [k]
            if cur:
                groups.append((cur[0], cur[-1]))
        out = []
        for i, (a, b) in enumerate(groups):
            t0 = self.words[a]["start"]
            t1 = max(self.words[b]["end"] + KEYPOP_HOLD, t0 + KEYPOP_MIN)
            if i + 1 < len(groups):
                t1 = min(t1, self.words[groups[i + 1][0]]["start"])    # frasa berikutnya menggantikan
            if t1 > t0:
                out.append((a, b, t0, t1))
        return out

    def keypop_phrases(self):
        """Daftar frasa kata kunci scene ini (untuk perencana gaya AI): teks asli + penanda jenis kata."""
        out = []
        for a, b, _t0, _t1 in self._kp_groups:
            ws = [self.words[k] for k in range(a, b + 1)]
            clean = [narasi_summary._clean(w["text"]) for w in ws]
            si = self._word_sent[a] if a < len(self._word_sent) else 0
            out.append({"text": " ".join(c for c in clean if c), "sent": si,
                        "neg": any(c.lower() in narasi_summary.NEG for c in clean),
                        "number": any(any(ch.isdigit() for ch in c) for c in clean),
                        "bold": any(w["bold"] for w in ws), "quote": any(w["quote"] for w in ws)})
        return out

    def set_keypop_plan(self, plan):
        """Gaya per frasa (urut sama dengan keypop_phrases); entri tak valid -> gaya polos."""
        self._kp_plan = [keypop.normalize_item(p) for p in (plan or [])]
        self._kp_cache = {}
        self._kp_slot = {}

    def _keypop_layer(self, gi):
        """Layer RGBA kata kunci besar untuk frasa ke-gi sesuai gayanya (di-cache; per frame hanya diskalakan)."""
        hit = self._kp_cache.get(gi)
        if hit is not None:
            return hit
        a, b, _t0, _t1 = self._kp_groups[gi]
        ws = [self.words[k] for k in range(a, b + 1)]
        text = " ".join(narasi_summary._clean(w["text"]) for w in ws).strip().upper()
        if not text:
            self._kp_cache[gi] = False
            return False
        item = self._kp_plan[gi] if gi < len(self._kp_plan) else keypop.normalize_item(None)
        W = self.W
        max_w = W * (0.86 if item["style"] in ("plain", "sticker", "neon") else 0.74)   # gaya berbingkai butuh ruang pad
        first = ws[0]
        accent = self._word_color(first) if (item["style"] == "plain" and (first["bold"] or first["quote"])) else None
        fs = int(min(W, self.H) * KEYPOP_FS)       # sisi terpendek: tidak kebesaran di video landscape
        while True:
            font = load_font(self.root, fs, self.narasi_font)
            lines = self._wrap_title(text, font, max_w)
            widest = max((font.getlength(ln) for ln in lines), default=0)
            whole = all(font.getlength(w) <= max_w for w in text.split())     # kata tidak boleh terpotong di tengah
            if fs <= 20 or (whole and len(lines) <= 2 and widest <= max_w):
                layer = keypop.render(lines, font, fs, item, accent=accent, seed=gi * 7919 + len(text))
                # ukur hasil jadi (bingkai, garis tepi, miring ikut dihitung); sisakan ruang untuk overshoot pop
                box = layer.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
                if fs <= 20 or not box or (box[2] - box[0] <= 0.88 * W and box[3] - box[1] <= 0.40 * self.H):
                    break
            fs -= 4
        self._kp_cache[gi] = (layer, int(fs * 0.7))
        return self._kp_cache[gi]

    def _keypop_center(self, gi, img, layer, inner, t0, t1):
        """Titik tengah frasa: area paling sepi (cache per frasa). Memeriksa frame sekarang dan, untuk papan 2D,
        frame beberapa saat lagi supaya objek yang baru muncul ikut dihitung."""
        hit = self._kp_slot.get(gi)
        if hit is not None:
            return hit
        probes = [img.convert("RGB")]
        if self.scene2d is not None:
            for tp in (t0 + 0.35 * (t1 - t0), t1 - 0.05):
                try:
                    probes.append(self.scene2d.frame(max(tp, t0)).convert("RGB"))
                except Exception:      # noqa: BLE001  probe gagal -> pakai frame sekarang saja
                    break
        hit = keypop.choose_slot(probes, self.W, self.H, layer.size, inner=inner)
        self._kp_slot[gi] = hit
        return hit

    def _keypop(self, img, t):
        """Gambar kata kunci besar yang sedang aktif: pop (skala + overshoot) saat diucapkan, fade keluar di akhir."""
        i = bisect.bisect_right(self._kp_starts, t) - 1
        if i < 0:
            return
        _a, _b, t0, t1 = self._kp_groups[i]
        if t >= t1:
            return
        got = self._keypop_layer(i)
        if not got:
            return
        layer, inner = got
        cxf, cyf = self._keypop_center(i, img, layer, inner, t0, t1)
        x = clamp((t - t0) / KEYPOP_IN) - 1.0
        back = 1.0 + 2.70158 * x ** 3 + 1.70158 * x ** 2           # easeOutBack: melewati 1.0 lalu mengendap
        scale = 0.55 + 0.45 * back
        alpha = min(1.0, (t - t0) / 0.08) * min(1.0, (t1 - t) / KEYPOP_OUT)
        lw, lh = layer.size
        nw, nh = max(1, int(lw * scale)), max(1, int(lh * scale))
        sc = layer.resize((nw, nh), Image.BILINEAR)
        if alpha < 1.0:
            sc.putalpha(sc.getchannel("A").point(lambda v: int(v * max(0.0, alpha))))
        px, py = int(cxf - nw / 2), int(cyf - nh / 2)
        cx0, cy0 = max(0, px), max(0, py)
        cx1, cy1 = min(self.W, px + nw), min(self.H, py + nh)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        region = img.crop((cx0, cy0, cx1, cy1)).convert("RGBA")
        _alpha_paste(region, sc, px - cx0, py - cy0)
        img.paste(region.convert("RGB"), (cx0, cy0))

    def _text(self, img, t):
        if not self._layouts or not self.words:
            return
        if self.keypop:
            self._keypop(img, t)
            return
        cur = bisect.bisect_right(self._starts, t) - 1   # kata yang sedang diucapkan (-1 = belum mulai)
        si = self._word_sent[cur] if cur >= 0 else 0
        lay = self._layouts[si]
        if not lay["words"]:
            return   # mode highlight: kalimat ini tidak punya kutipan/penegasan
        font, fs, sw = lay["font"], lay["fs"], lay["sw"]
        scale = fs / 72.0
        bx, by, bw, bh = lay["box"]
        pad = int(fs * 0.9) + 6
        x0, y0 = max(0, int(bx - pad)), max(0, int(by - pad))
        x1, y1 = min(self.W, int(bx + bw + pad)), min(self.H, int(by + bh + pad))
        layer = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        td = ImageDraw.Draw(layer)
        glow = Image.new("RGBA", layer.size, (0, 0, 0, 0)) if self.glow_text else None
        gd = ImageDraw.Draw(glow) if glow is not None else None
        incremental = self.anim in ("typewriter", "popin")
        qs, es = self.quote_style, self.emphasis_style
        space = font.getlength(" ")

        # Siapkan kata yang tampil + posisi vertikalnya (offset animasi karaoke/popin)
        items = []
        for idx, x, y in lay["words"]:
            if incremental and idx > cur:
                continue   # typewriter/popin: kata muncul satu per satu mengikuti suara
            w = self.words[idx]
            is_active = (idx == cur)
            off, alpha = 0.0, 255
            if is_active:
                dt = t - w["start"]
                if self.anim == "karaoke":
                    off = -bump(dt / 0.25) * 14 * scale
                elif self.anim == "popin":
                    k = out_cubic(dt / 0.18)
                    off, alpha = (1 - k) * 18 * scale, int(255 * k)
            items.append((idx, x - x0, y + off - y0, w, is_active, alpha, y))

        # --- Pass 1: dekorasi di belakang teks (border kutipan, latar bayang, garis bawah, sorotan) ---
        prev_quote_y = None   # y baris dari kata kutipan sebelumnya (untuk mendeteksi awal run kutipan per baris)
        prev_quote_idx = -2
        for idx, lx, ly, w, is_active, alpha, base_y in items:
            wl = font.getlength(w["text"])
            if w["quote"]:
                if qs == "bg-shade":
                    _rounded_rect(td, (int(lx - space * 0.5), int(ly - fs * 0.04),
                                       int(lx + wl + space * 0.5), int(ly + fs * 1.14)),
                                  int(fs * 0.18), (0, 0, 0, int(120 * alpha / 255)))
                elif qs == "left-border":
                    starts_run = not (prev_quote_idx == idx - 1 and prev_quote_y == base_y)
                    if starts_run:
                        qc = QUOTE_COLORS[w["qidx"] % len(QUOTE_COLORS)]
                        bw_ = max(3, int(fs * 0.10))
                        bx_ = int(lx - fs * 0.30)
                        td.rectangle([bx_, int(ly + fs * 0.02), bx_ + bw_, int(ly + fs * 1.10)],
                                     fill=(*qc, alpha))
                prev_quote_y, prev_quote_idx = base_y, idx
            if w["bold"]:
                ec = self._word_color(w)
                if es == "bg-highlight":
                    _rounded_rect(td, (int(lx - fs * 0.12), int(ly - fs * 0.02),
                                       int(lx + wl + fs * 0.12), int(ly + fs * 1.12)),
                                  int(fs * 0.16), (*ec, int(235 * alpha / 255)))
                elif es == "underline":
                    th_ = max(2, int(fs * 0.07))
                    uy = int(ly + fs * 1.04)
                    td.rectangle([int(lx), uy, int(lx + wl), uy + th_], fill=(*ec, alpha))

        # --- Pass 2: teks ---
        def _draw_word(cv, ctd, w, is_active, alpha, xy, color, dark_text):
            """Gambar satu kata (kata aktif memakai highlight karaoke) ke kanvas cv/ctd."""
            if is_active and self.anim != "popin":
                grad = None
                if w["quote"] and not w["bold"]:
                    qc = QUOTE_COLORS[w["qidx"] % len(QUOTE_COLORS)]
                    grad = (tuple(min(255, c + 70) for c in qc), qc)
                elif w["bold"] and self.emphasis_color == "rainbow":
                    ec = self._word_color(w)
                    grad = (tuple(min(255, c + 60) for c in ec), ec)
                _draw_highlight_word(cv, w["text"], font, xy, w["start"], t, w["end"],
                                     style=self.hl_style, gradient=grad, scale=scale)
                return True
            # penegasan non-bold (underline/bg-highlight): tidak ditebalkan, tetap emas / gelap
            faux_bold = w["bold"] and es in ("", "bold")
            ss = sw + (1 if faux_bold else 0)
            if dark_text:
                ctd.text(xy, w["text"], font=font, fill=(25, 25, 25, alpha))
            else:
                ctd.text(xy, w["text"], font=font, fill=(*color, alpha),
                         stroke_width=ss, stroke_fill=(0, 0, 0, alpha))
            if faux_bold:   # cetak tebal: gambar ulang bergeser agar huruf lebih tebal
                ctd.text((xy[0] + max(1, fs // 40), xy[1]), w["text"], font=font, fill=(*color, alpha))
            return False

        for idx, lx, ly, w, is_active, alpha, base_y in items:
            color = self._word_color(w)
            dark_text = bool(w["bold"] and es == "bg-highlight")
            xy = (lx, ly)
            if qs == "italic-quote" and w["quote"]:
                # kata miring: gambar di kanvas kecil seukuran kata lalu di-shear (cepat, tidak seluruh layar)
                M = int(fs * 1.5) + 8
                cwid = int(font.getlength(w["text"]) + 2 * M)
                chei = int(fs * 1.6 + 2 * M)
                cv = Image.new("RGBA", (cwid, chei), (0, 0, 0, 0))
                ctd = ImageDraw.Draw(cv)
                _draw_word(cv, ctd, w, is_active, alpha, (M + (lx - int(lx)), M + (ly - int(ly))), color, dark_text)
                ybase = M + fs * 1.0
                cv = cv.transform(cv.size, Image.AFFINE,
                                  (1, ITALIC_SHEAR, -ITALIC_SHEAR * ybase, 0, 1, 0),
                                  resample=Image.BICUBIC)
                _alpha_paste(layer, cv, int(lx) - M, int(ly) - M)
            else:
                _draw_word(layer, td, w, is_active, alpha, xy, color, dark_text)
            if gd is not None and not (is_active and self.anim != "popin"):
                gd.text(xy, w["text"], font=font, fill=(*color, int(150 * alpha / 255)))

        if glow is not None:
            glow = glow.filter(ImageFilter.GaussianBlur(max(2, 3 * scale)))
            layer = Image.alpha_composite(glow, layer)
        region = img.crop((x0, y0, x1, y1)).convert("RGBA")
        img.paste(Image.alpha_composite(region, layer).convert("RGB"), (x0, y0))

    def _title_oy(self):
        """Posisi y atas area judul sesuai title_pos: top (bawaan) | center | bottom."""
        band = self.tband_h
        if self.title_pos == "center":
            return max(0, (self.H - band) // 2)
        if self.title_pos == "bottom":
            return max(0, self.H - band - int(self.H * 0.05))
        return 0

    def _title_banner(self, img):
        """Banner judul (overlay gelap 22% atas + teks emas di tengah, di-wrap) di atas `img`."""
        if not str(self.scene.get("title") or "").strip():
            return img
        oy = self._title_oy()
        overlay = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rectangle([0, oy, self.W, oy + self.tb_h], fill=(0, 0, 0, 150))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        d = ImageDraw.Draw(img)
        size = getattr(self.title_font, "size", int(self.W * 0.10))
        y = oy + max(0, int((self.tb_h - len(self.title_lines or [1]) * size * 1.2) / 2))
        for line in (self.title_lines or [self.title]):
            tw = d.textlength(line, font=self.title_font)
            d.text(((self.W - tw) / 2, y), line, font=self.title_font,
                   fill=GOLD, stroke_width=4, stroke_fill=BLACK)
            y += int(size * 1.2)
        return img

    # ------------------------------------------------------------ efek judul
    def _title_layer(self, nchars=None):
        """(layer_teks, layer_glow) RGBA seukuran area judul (lebar penuh x 26% tinggi).

        Teks memakai style (gradient / kontur / bayangan / glow). nchars membatasi jumlah huruf
        yang digambar (efek typewriter); posisi tetap dihitung dari baris penuh agar tidak bergeser."""
        key = nchars
        hit = self._tl_cache.get(key)
        if hit:
            return hit
        W, Hh = self.W, self.tband_h
        st = self.title_style
        font = self.title_font
        size = getattr(font, "size", int(W * 0.10))
        lines = self.title_lines or [self.title_text]
        lh = int(size * 1.2)
        y0 = max(0, int((self.tb_h - len(lines) * lh) / 2))
        meas = ImageDraw.Draw(Image.new("L", (1, 1)))
        mask, omask = Image.new("L", (W, Hh), 0), Image.new("L", (W, Hh), 0)
        md, od = ImageDraw.Draw(mask), ImageDraw.Draw(omask)
        outline = st.get("outline")
        ow = max(2, int(outline[0] * W / 720)) if outline else max(2, int(size * 0.04))
        ocolor = tuple(outline[1]) if outline else (0, 0, 0)
        left, y = nchars, y0
        for full in lines:
            seg = full
            if left is not None:
                if left <= 0:
                    break
                seg = full[:left]
                left -= len(full) + 1
            x = (W - meas.textlength(full, font=font)) / 2
            md.text((x, y), seg, font=font, fill=255)
            od.text((x, y), seg, font=font, fill=255, stroke_width=ow, stroke_fill=255)
            y += lh
        block_h = max(1, len(lines) * lh)

        layer = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
        sh = st.get("shadow")
        if sh and sh[2] > 0:
            sm = omask.filter(ImageFilter.GaussianBlur(2)).point(lambda v: v * sh[2] // 255)
            shl = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
            shl.putalpha(sm)
            layer = ImageChops.offset(shl, sh[0], max(sh[1], 2))
        ol = Image.new("RGBA", (W, Hh), ocolor + (255,))
        ol.putalpha(omask)
        layer = Image.alpha_composite(layer, ol)
        grad = st.get("gradient")
        if grad:
            fill = Image.new("RGB", (W, Hh), tuple(grad[1]))
            fill.paste(_make_gradient((W, min(block_h, Hh - y0)), grad[0], grad[1]), (0, y0))
            fill = fill.convert("RGBA")
        else:
            fill = Image.new("RGBA", (W, Hh), tuple(st["fill"]) + (255,))
        fill.putalpha(mask)
        layer = Image.alpha_composite(layer, fill)

        glow = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
        g = st.get("glow") or (8, 110)
        gcol = tuple(grad[0]) if grad else tuple(st["fill"])
        glow = Image.new("RGBA", (W, Hh), gcol + (0,))
        glow.putalpha(omask.filter(ImageFilter.GaussianBlur(g[0])).point(lambda v: v * g[1] // 255))
        if len(self._tl_cache) > 40:
            self._tl_cache.clear()
        self._tl_cache[key] = (layer, glow, y0 + block_h / 2)
        return self._tl_cache[key]

    def _title_draw(self, img, t):
        """Gambar teks judul + banner pada `img` untuk waktu t (detik sejak awal kartu).
        Efek: none | fade | slide_up | zoom | blur_in | typewriter | glow_pulse.
        Semua efek memudar keluar di akhir kartu agar mulus ke narasi."""
        if self.open_quote:
            self._quote_open_draw(img, t)
            return
        if not self.title:
            return
        import math
        W, H = self.W, self.H
        Hh = self.tband_h
        oy = self._title_oy()
        D, eff = self.title_text_dur, self.title_effect
        ease = out_cubic(t / TITLE_IN)
        a = 1.0 if eff == "none" else min(ease, clamp((D - t) / TITLE_OUT))
        nchars = None
        if eff == "typewriter":
            n = len(self.title_text)
            span = max(0.3, min(1.6, D * 0.6))
            nchars = max(1, int(math.ceil(out_cubic(t / span) * n)))
            a = 1.0 if t < D - TITLE_OUT else clamp((D - t) / TITLE_OUT)
        text, glow, cy = self._title_layer(nchars)
        gmul = 1.0
        if eff == "glow_pulse":
            gmul = 0.55 + 0.45 * math.sin(t * 2 * math.pi * 1.2)
        elif eff == "none":
            gmul = 1.0

        dy, scale, blur = 0.0, 1.0, 0.0
        if eff == "slide_up":
            dy = (1 - ease) * H * 0.05
        elif eff == "zoom":
            scale = 1.0 + 0.35 * (1 - ease)
        elif eff == "blur_in":
            blur = (1 - ease) * 14

        glow_a = glow.getchannel("A").point(lambda v: int(v * gmul))
        glow = glow.copy()
        glow.putalpha(glow_a)
        comp = Image.alpha_composite(glow, text)
        if blur > 0.3:
            comp = comp.filter(ImageFilter.GaussianBlur(blur))
        if scale != 1.0 or dy:
            moved = Image.new("RGBA", comp.size, (0, 0, 0, 0))
            if scale != 1.0:
                comp = comp.resize((int(W * scale), int(Hh * scale)), Image.BILINEAR)
            _alpha_paste(moved, comp, int(W / 2 - comp.width / 2),
                         int(cy - cy * scale + dy))
            comp = moved
        if a < 1.0:
            comp.putalpha(comp.getchannel("A").point(lambda v: int(v * a)))
        banner = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
        ImageDraw.Draw(banner).rectangle([0, 0, W, self.tb_h], fill=(0, 0, 0, int(150 * a)))
        region = img.crop((0, oy, W, oy + Hh)).convert("RGBA")
        region = Image.alpha_composite(Image.alpha_composite(region, banner), comp)
        img.paste(region.convert("RGB"), (0, oy))

    def _quote_open_draw(self, img, t):
        """Pembuka quote: latar digelapkan halus, lalu kartu quote (panel shade + border kiri + huruf miring).
        Judul scene TIDAK ditampilkan di kartu ini (label dikosongkan). Memudar keluar di akhir kartu. Menggambar di `img`."""
        if self._quote_card is None:
            self._quote_card = QuoteCard(
                self.open_quote, self.W, self.H,
                style_id=self.scene.get("open_style") or None,
                quote=self.scene.get("open_quote_parts") or None,
                font_name=self.scene.get("open_font") or (self.title_font_name or None),
                label=None, backdrop=self.scene.get("open_bg") or None)
        D = max(0.001, self.title_text_dur)
        env = min(out_cubic(t / 0.4), clamp((D - t) / 0.35))
        base = Image.blend(img.convert("RGB"), Image.new("RGB", img.size, (0, 0, 0)), 0.38 * env)
        img.paste(self._quote_card.apply(base, t, D, self.open_anim, enter=self.scene.get("title_card_enter") or None))

    def _chip_draw(self, img, t):
        """Label judul kecil di pojok kiri atas (pill gelap + garis emas) selama beberapa detik pertama narasi.
        Menggambar langsung di `img`. Muncul 0,3 dtk setelah scene mulai, memudar keluar sebelum lama tampil habis."""
        IN, HOLD, OUT = 0.35, 3.2, 0.5
        t0 = self.title_dur + 0.3
        u = t - t0
        if u < 0 or u > HOLD + OUT:
            return
        if self._chip is None:
            W, H = self.W, self.H
            label = str(self.scene.get("title") or "").strip().replace("**", "")
            if self.title_style.get("uppercase", True):
                label = label.upper()
            size = max(14, int(W * 0.036))
            font = load_font(self.root, size, self.title_font_name)
            meas = ImageDraw.Draw(Image.new("L", (1, 1)))
            maxw = int(W * 0.78)
            while meas.textlength(label, font=font) > maxw and len(label) > 4:
                label = label[:-2].rstrip() + "\u2026"
            tw = int(meas.textlength(label, font=font))
            padx, pady, bar = int(size * 0.8), int(size * 0.5), max(4, int(size * 0.16))
            pw, ph = tw + 2 * padx + bar, size + 2 * pady
            x0, y0 = int(W * 0.05), int(H * 0.05)
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            d.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=int(ph * 0.3), fill=(0, 0, 0, 165))
            d.rectangle((x0, y0 + int(ph * 0.12), x0 + bar, y0 + ph - int(ph * 0.12)), fill=GOLD + (255,))
            d.text((x0 + bar + padx, y0 + pady - int(size * 0.08)), label, font=font, fill=WHITE + (255,),
                   stroke_width=max(1, size // 18), stroke_fill=BLACK + (200,))
            self._chip = layer
        a = min(1.0, u / IN) if u < HOLD else max(0.0, 1.0 - (u - HOLD) / OUT)
        a = out_cubic(a)
        layer = self._chip
        dx = int((1.0 - min(1.0, u / IN)) * -self.W * 0.04) if u < IN else 0
        if a < 1.0:
            r_, g_, b_, al = layer.split()
            layer = Image.merge("RGBA", (r_, g_, b_, al.point(lambda v: int(v * a))))
        if dx:
            layer = ImageChops.offset(layer, dx, 0)
        img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))

    def _role_draw(self, img, t):
        """Label peran scene (konsep masalah_solusi) di pojok kanan atas: pill gelap dengan titik warna
        (merah = MASALAH, hijau = SOLUSI). Muncul 0,3 dtk setelah narasi mulai (fade-in), tetap tampil sepanjang scene."""
        u = t - (self.title_dur + 0.3)
        if u < 0:
            return
        if self._role_layer is None:
            W, H = self.W, self.H
            label = assets.ROLE_LABELS.get(self.role, "")
            color = (226, 68, 68) if self.role == "masalah" else (52, 190, 108)
            size = max(14, int(W * 0.03))
            font = load_font(self.root, size, self.title_font_name)
            meas = ImageDraw.Draw(Image.new("L", (1, 1)))
            tw = int(meas.textlength(label, font=font))
            padx, pady, dot = int(size * 0.8), int(size * 0.45), int(size * 0.5)
            gap = int(size * 0.45)
            pw, ph = padx * 2 + dot + gap + tw, size + 2 * pady
            x0, y0 = W - int(W * 0.05) - pw, int(H * 0.05)
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            d.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=int(ph * 0.5), fill=(0, 0, 0, 175),
                                outline=color + (255,), width=max(2, size // 12))
            cy = y0 + ph // 2
            d.ellipse((x0 + padx, cy - dot // 2, x0 + padx + dot, cy + dot // 2), fill=color + (255,))
            d.text((x0 + padx + dot + gap, y0 + pady - int(size * 0.08)), label, font=font, fill=WHITE + (255,),
                   stroke_width=max(1, size // 18), stroke_fill=BLACK + (200,))
            self._role_layer = layer
        a = out_cubic(min(1.0, u / 0.4))
        layer = self._role_layer
        if a < 1.0:
            r_, g_, b_, al = layer.split()
            layer = Image.merge("RGBA", (r_, g_, b_, al.point(lambda v: int(v * a))))
        img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))

    def _title(self, img, t):

        """Judul scene selama title_duration detik pertama (kompatibilitas)."""
        if not self.title or t > self.title_duration:
            return img
        if self.title_img is not None:
            img = self.title_img.copy()
        self._title_draw(img, t)
        return img

    def title_card_frame(self):
        """Kartu judul statis (kondisi akhir efek) -- untuk pratinjau."""
        base = self._card_base().copy()
        if self.open_quote:       # kartu quote: tampilkan kondisi teks sudah lengkap
            self._title_draw(base, min(self.title_text_dur * 0.6, 2.0))
        else:
            self._title_draw(base, min(self.title_text_dur / 2, max(TITLE_IN, 0.01)) + 1e-3)
        return base

    # ------------------------------------------------------------ animasi area per kalimat
    def _build_zoom_keys(self):
        """Satu kunci per kalimat dari scene["anim_areas"]: jendela waktu, area (piksel), dan efek.

        Area dicocokkan ke kalimat lewat teksnya, kalau tidak lewat urutan. Jendela = dari awal kata
        pertama kalimat sampai awal kalimat berikutnya (waktu absolut, sama dengan kata di main.py),
        jadi area tampil bergantian. Kalimat tanpa box tidak dianimasikan. Mode scene `area_effect`:
        auto = efek pilihan AI, zoom = semua zoom, none = mati.

        Video: semua efek mati. Frame animasi: efek hanya aktif bila pergantian frame = berdasarkan kalimat
        (tiap kalimat punya frame sendiri, area dibaca dari frame itu); mode fps/lipsync tanpa animasi area."""
        mode = str(self.scene.get("area_effect") or "auto").strip().lower()
        if mode == "none" or (self.bg_kind == "video" and self.vid_hold is None and self.mid_hold is None):
            return []                       # video tanpa tahan-akhir: semua efek animasi mati
        if self.bg_kind == "frames" and self.bg_mode != "sentence":
            return []                       # frame animasi berdasarkan waktu / lipsync: gerak sudah dari frame
        raw = self.scene.get("anim_areas")
        areas = [a for a in raw if isinstance(a, dict)] if isinstance(raw, list) else []
        if not areas or not self.sentence_ranges or not self.words:
            return []
        sentences = assets.split_into_sentences(str(self.scene.get("text", "")))
        starts = [self.words[min(s, len(self.words) - 1)]["start"] for s, _e in self.sentence_ranges]
        keys = []
        for si in range(len(starts)):
            sent = sentences[si].strip() if si < len(sentences) else ""
            area = next((a for a in areas if sent and str(a.get("sentence", "")).strip() == sent), None)
            if area is None:
                area = areas[si] if si < len(areas) else None
            t1 = starts[si + 1] if si + 1 < len(starts) else max(self.duration, starts[si] + 1e-3)
            try:      # jeda opsional (detik setelah kalimat mulai), mis. menunggu elemen 2D selesai digambar
                delay = max(0.0, min(float((area or {}).get("delay") or 0.0), (t1 - starts[si]) - 0.5))
            except (TypeError, ValueError):
                delay = 0.0
            seed = 1000 + si * 7919 + len(str((self.scene or {}).get("text", "")))
            keys.append(make_area_key(area, self.W, self.H, mode, "image" if (self.vid_hold is not None or self.mid_hold is not None) else self.bg_kind,
                                      starts[si] + delay, t1, seed))
        if self.mid_hold is not None:       # tahan di tengah video: animasi area hanya selama frame ditahan
            for k in keys:
                best = max(self.mid_hold, key=lambda w: min(k["t1"], w[1]) - max(k["t0"], w[0]))
                k["t0"] = max(k["t0"], best[0])
                k["t1"] = min(k["t1"], best[1])
                if k["t1"] - k["t0"] < 0.9:
                    k["box"] = None
        if self.vid_hold is not None:       # video masih bergerak sendiri: animasi area hanya setelah video berhenti
            for k in keys:
                if k["t1"] - self.vid_hold < 0.9:
                    k["box"] = None          # sisa jendela terlalu pendek: animasi singkat terlihat seperti kedutan
                elif k["t0"] < self.vid_hold:
                    k["t0"] = self.vid_hold
        return keys

    @staticmethod
    def _smooth(u):
        return _smooth(u)

    def _window_env(self, key, t):
        """(u, p): u = intensitas 0..1 (masuk halus, tahan, keluar halus), p = progres kalimat 0..1."""
        return window_env(key, t)

    def _zoom_factor(self, key, t):
        """Skala (1.0 = normal) area kalimat pada waktu t."""
        u, p = window_env(key, t)
        return 1.0 + (key["scale"] - 1.0) * u * (1.0 + LZOOM_DRIFT * p)

    def _area_effects(self, img, t):
        """Animasikan area kalimat yang sedang dibacakan (hanya satu area aktif sekaligus)."""
        if not self.zoom_keys or t < self._zoom_ts[0]:
            return img
        key = self.zoom_keys[bisect.bisect_right(self._zoom_ts, t) - 1]
        return render_area_key(img, key, t)

    def _cinematic(self, img, i):
        """Grade -> bloom -> grain -> letterbox (dipanggil sebelum teks digambar)."""
        if not self.cine_on:
            return img
        c = self.cine
        img = apply_grade(img, c["grade"], c["grade_amount"])
        img = apply_bloom(img, c["bloom"])
        img = apply_grain(img, c["grain"], i)
        return apply_letterbox(img, c["letterbox"])

    def _kenburns(self, img, ts):
        if self.cine["kenburns"] == "none" or self.scene2d is not None:     # latar 2D: tanpa zoom Ken Burns
            return img
        dur = max(0.001, (self.n - self.title_frames) / float(self.fps))
        return apply_kenburns(img, self.cine["kenburns"], self.cine["kb_amount"], ts / dur)

    def _card_base(self):
        """Dasar kartu judul (gambar judul pilihan / gambar bg scene), di-cache. Efek + teks digambar per frame."""
        if self._card is None:
            if self.title_img is not None:
                img = self.title_img.copy()
            elif self.title_still is not None:
                img = self.title_still.copy()
            else:
                img = self.bg.copy()
            self._card = img
        return self._card

    def _title_phase_frame(self, i):
        """Fase 1: kartu judul (jeda sebelum, judul, jeda sesudah); audio di fase ini hening.

        Dasar kartu: gambar judul pilihan scene (title_image) > latar 2D (digambar bertahap) > gambar bg scene.
        Semuanya gambar DIAM; gerak berasal dari efek: animasi area AI + cinematic (Ken Burns, grade, dll.)."""
        t = i / self.fps
        if (self.scene2d is not None and self.title_img is None and self.scene2d.title_scene is not None
                and t < getattr(self.scene2d, "_title_end", 0.0)):
            # Latar 2D: objek judul digambar bertahap (garis tepi berjalan, warna menyusul); setelahnya pakai gambar jadi.
            img = self.scene2d.title_frame(t)
        else:
            img = self._card_base().copy()
        img = self.title_fx.apply(img, t, i)
        # Teks judul hanya tampil di antara dua jeda (saat jeda: background saja).
        tt = t - self.title_pause_before
        if 0 <= tt < self.title_text_dur:
            self._title_draw(img, tt)
        return img

    def _bg_frame_img(self, fi):
        return ImageOps.fit(ImageOps.exif_transpose(Image.open(self.bg_frames[fi])).convert("RGB"), (self.W, self.H))

    def _sentence_index(self, t):
        """Indeks kalimat yang sedang berjalan pada waktu t (sebelum kata pertama = kalimat 0)."""
        si = 0
        for k, st in enumerate(self.sent_starts):
            if t + 1e-6 >= st:
                si = k
            else:
                break
        return si

    def _lip_frame(self, t, lip, n):
        """Indeks frame lipsync. Scene biasa: 0 diam ... n-1 paling terbuka. Percakapan dengan >= 5 frame
        (m = (n-1)//2): 0 = keduanya diam, 1..m = A bicara (setengah..lebar), m+1..2m = B bicara."""
        if self.speaker_spans and n >= 5:
            m = (n - 1) // 2
            spk = next((s for a, b, s in self.speaker_spans if a <= t < b), None)
            k = lip_index(lip, m + 1)
            if spk not in ("A", "B") or k == 0:      # diam / pembicara tanpa karakter gambar
                return 0
            return k if spk == "A" else m + k
        return lip_index(lip, n)

    def _bg_image(self, t, ts, lip):
        """Background animasi pada waktu t menurut mode: fps | sentence | lipsync."""
        n = len(self.bg_frames)
        if self.bg_mode == "lipsync":
            return self._bg_frame_img(self._lip_frame(t, lip, n))  # frame bg mengikuti suara
        if self.bg_mode == "sentence":
            si = self._sentence_index(t)
            fi = min(si, n - 1)  # frame terakhir ditahan (tanpa loop) meski kalimat masih ada
            img = self._bg_frame_img(fi)
            if fi >= 1 and self.frame_trans_kind != "none":
                el = t - self.sent_starts[si]  # waktu sejak kalimat ini mulai (si == fi di sini)
                if 0 <= el < self.frame_trans_dur and si == fi:
                    p = min(1.0, (el + 0.5 / self.fps) / self.frame_trans_dur)
                    img = blend_frames(self._bg_frame_img(fi - 1), img, p, self.frame_trans_kind, self.trans_dir)
            return img
        fi = int(ts * self.bg_fps)
        if self.mid_hold is not None:
            _done = 0.0
            for _a0, _a1, _v, _d in self.mid_hold:
                if ts < _a0 - self.title_dur:
                    break
                if ts < _a1 - self.title_dur:
                    return self._bg_frame_img(max(0, min(int(_v * self.bg_fps), n - 1)))   # frame ditahan
                _done += _d
            return self._bg_frame_img(max(0, min(int((ts - _done) * self.bg_fps), n - 1)))  # video lanjut
        if self.vid_hold is not None:
            return self._bg_frame_img(max(0, min(fi, n - 1)))   # video selesai: frame terakhir ditahan (tanpa loop)
        return self._bg_frame_img(fi % n)

    def _hold_zoom(self, img, t, base=False):
        if self._bk and not base:
            return img        # backdrop: zoom tahan-frame hanya pada lapisan dasar (lihat _backdrop_base)
        """Zoom-in pelan pada frame terakhir yang ditahan, mulai dari skala 1.0 supaya menyambung mulus dari video."""
        if self.mid_hold is not None:
            w = next((w for w in self.mid_hold if w[0] < t < w[1]), None)
            if w is None:
                return img
            # naik lalu turun (sin) supaya skala kembali 1.0 saat video lanjut: tanpa lompatan gambar
            p = math.sin(math.pi * (t - w[0]) / max(w[1] - w[0], 1e-3))
            return apply_kenburns(img, "zoom_in", min(0.12, self.cine["kb_amount"]), p)
        if self.vid_hold is None or t <= self.vid_hold:
            return img
        p = (t - self.vid_hold) / max(self.duration - self.vid_hold, 1e-3)
        return apply_kenburns(img, "zoom_in", min(0.12, self.cine["kb_amount"]), p)

    def _backdrop_base(self, t):
        """Lapisan dasar backdrop pada waktu absolut t: gambar diam / kumpulan frame / video (aturan _bg_image), lalu Ken Burns
        dan zoom tahan-frame. Hanya lapisan ini yang bergerak; papan digambar di atasnya oleh BackdropBoard."""
        ts = t - self.title_dur
        if self.bg_frames and self.bg_kind != "image":      # gambar diam: pakai satu gambar di memori (tanpa buka berkas tiap frame)
            i = int(round(t * self.fps))
            lip = self.env_lip[i] if 0 <= i < len(self.env_lip) else 0.0
            img = self._bg_image(max(t, self.title_dur), max(ts, 0.0), lip)
        else:
            img = self._bk_still
        if ts <= 0:
            return img
        c = self._bk_cine
        if c["kenburns"] != "none":
            dur = max(0.001, (self.n - self.title_frames) / float(self.fps))
            img = apply_kenburns(img, c["kenburns"], c["kb_amount"], ts / dur)
        return self._hold_zoom(img, t, base=True)

    def _backdrop_post(self, img):
        """Letterbox pada lapisan dasar (setelah diredupkan): bar tetap hitam dan papan digambar di atasnya."""
        return apply_letterbox(img, self._bk_cine["letterbox"]) if self._bk_cine["letterbox"] > 0 else img

    def _content_frame(self, i):
        # Fase 2: narasi + bg. Waktu `t` absolut (kata di main.py sudah digeser title_dur,
        # envelope suara juga absolut); transisi dihitung dari awal narasi (ts).
        t = i / self.fps
        ts = t - self.title_dur
        lip = self.env_lip[i] if i < len(self.env_lip) else 0.0
        if self.scene2d is not None:
            img = self.scene2d.frame(t)
        elif self.bg_frames:
            img = self._bg_image(t, ts, lip)
        else:
            img = self.bg.copy()
        # Animasi area kalimat dulu (pada bg asli), baru Ken Burns: area ikut bergerak bersama gambar.
        img = self._area_effects(img, t)
        img = self._kenburns(img, ts)
        img = self._hold_zoom(img, t)
        img = apply_transition(img, self.bg_raw, ts, self.transition_dur, self.transition)
        img = self._cinematic(img, i)
        self._text(img, t)
        if self.chip_on:
            self._chip_draw(img, t)
        if self.role:
            self._role_draw(img, t)
        if self.stickers is not None:
            if img.mode != "RGB":
                img = img.convert("RGB")
            self.stickers.draw(img, t, lip)

        if self.vignette > 0:
            img = apply_vignette(img, self.vignette)
        return img

    def frame(self, i):
        if i < self.title_frames:
            return self._title_phase_frame(i)
        img = self._content_frame(i)
        # Transisi kartu judul -> konten scene (efek + audio dipilih per scene)
        k = i - self.title_frames
        tf = int(round(self.title_trans_dur * self.fps))
        if self.title_frames > 0 and self.title_trans_kind != "none" and k < tf:
            if self._title_last is None:
                self._title_last = self._title_phase_frame(self.title_frames - 1)
            p = (k + 1) / (tf + 1)
            img = blend_frames(self._title_last, img, p, self.title_trans_kind, self.trans_dir)
        return img

    def sfx_events(self):
        """Efek suara di dalam scene: [(detik_di_scene, nama_sfx)].

        - judul -> konten: di awal narasi (hanya jika scene punya judul dan transisinya aktif)
        - antar kalimat: tiap kali frame animasi berganti (hanya mode 'sentence'; tidak untuk lipsync)"""
        ev = []
        name = str(self.scene.get("title_transition_sfx") or "").strip()
        if name and self.title_frames > 0 and self.title_trans_kind != "none":
            ev.append((self.title_dur, name))
        name = str(self.scene.get("frame_sfx") or "").strip()
        if name and self.bg_mode == "sentence" and self.frame_trans_kind != "none" and self.bg_frames:
            for k in range(1, min(len(self.sent_starts), len(self.bg_frames))):
                ev.append((self.sent_starts[k], name))
        return ev

    def frames(self):
        for i in range(self.n):
            yield self.frame(i).tobytes()

# ============================================================
# Highlight narasi modern: latar gelap + teks gradient (style: font_styles.HIGHLIGHT_STYLES)
# ============================================================
HIGHLIGHT_STYLE = {
    "bg_color":       (10, 10, 10, 220),
    "text_gradient":  ((255, 235, 130), (240, 170, 20)),
    "glow_color":     (255, 200, 80),
    "glow_radius":    6,
    "glow_alpha":     110,
    "pad_x":          14,
    "pad_y":          7,
    "radius":         10,
    "fade_in":        0.15,
}
_GRAD_CACHE = {}


def _rounded_rect(draw, box, radius, fill):
    x0, y0, x1, y1 = box
    r = max(0, min(radius, (x1 - x0) // 2, (y1 - y0) // 2))
    if r <= 0:
        draw.rectangle(box, fill=fill)
        return
    draw.rectangle([x0 + r, y0, x1 - r, y1], fill=fill)
    draw.rectangle([x0, y0 + r, x1, y1 - r], fill=fill)
    draw.pieslice([x0, y0, x0 + 2 * r, y0 + 2 * r], 180, 270, fill=fill)
    draw.pieslice([x1 - 2 * r, y0, x1, y0 + 2 * r], 270, 360, fill=fill)
    draw.pieslice([x0, y1 - 2 * r, x0 + 2 * r, y1], 90, 180, fill=fill)
    draw.pieslice([x1 - 2 * r, y1 - 2 * r, x1, y1], 0, 90, fill=fill)


def _vgrad(w, h, top, bottom):
    key = (w, h, tuple(top), tuple(bottom))
    g = _GRAD_CACHE.get(key)
    if g is None:
        if len(_GRAD_CACHE) > 128:
            _GRAD_CACHE.clear()
        g = ImageOps.colorize(Image.linear_gradient("L").resize((max(1, w), max(1, h))),
                              tuple(top), tuple(bottom)).convert("RGBA")
        _GRAD_CACHE[key] = g
    return g


def _alpha_paste(dst, src, x, y):
    """alpha_composite yang aman bila `src` sebagian keluar dari `dst` (dest negatif)."""
    dw, dh = dst.size
    sw_, sh = src.size
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(sw_, dw - x), min(sh, dh - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    dst.alpha_composite(src.crop((sx0, sy0, sx1, sy1)), (x + sx0, y + sy0))


def _draw_highlight_word(layer, word, font, xy, t_start, t_now, t_end,
                         style=None, gradient=None, scale=1.0):
    """Kotak highlight + teks gradient + glow untuk kata aktif. Bekerja di kanvas KECIL
    seukuran kata (bukan seluruh layar), jadi cepat di Termux."""
    st = {**HIGHLIGHT_STYLE, **(style or {})}
    tw = font.getlength(word)
    asc, desc = font.getmetrics()
    th = max(1, asc + desc)
    x, y = xy
    px, py = int(st["pad_x"] * scale), int(st["pad_y"] * scale)
    rad = int(st["radius"] * scale)
    gr = max(0, int(st["glow_radius"] * scale))
    gm = gr * 3 + 2
    bw, bh = int(tw + 2 * px), int(th + 2 * py)
    cw, ch = bw + 2 * gm, bh + 2 * gm
    L, T = int(x - px) - gm, int(y - py) - gm

    fade = st["fade_in"]
    dt = t_now - t_start
    p = 1.0 if fade <= 0 or dt >= fade else 1 - (1 - max(0.0, dt / fade)) ** 3

    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    r_, g_, b_, a_ = st["bg_color"]
    _rounded_rect(ImageDraw.Draw(canvas), (gm, gm, gm + bw, gm + bh), rad, (r_, g_, b_, int(a_ * p)))

    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).text((gm + px + (x - int(x)), gm + py + (y - int(y))), word, font=font, fill=255)

    if gr > 0 and st["glow_alpha"] > 0:
        gm_mask = mask.filter(ImageFilter.GaussianBlur(gr)).point(
            lambda v: int(v * st["glow_alpha"] / 255 * p))
        glow = Image.new("RGBA", (cw, ch), tuple(st["glow_color"]) + (0,))
        glow.putalpha(gm_mask)
        canvas = Image.alpha_composite(canvas, glow)

    grad = gradient or st["text_gradient"]
    fill = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    fill.paste(_vgrad(cw, th, grad[0], grad[1]), (0, gm + py))
    fill.putalpha(mask.point(lambda v: int(v * p)) if p < 1.0 else mask)
    canvas = Image.alpha_composite(canvas, fill)
    _alpha_paste(layer, canvas, L, T)
    return layer
