"""Latar 2D gaya PAPAN PRESENTASI: judul, kotak teks, daftar, tabel, panah alur, dan sorotan (highlight).

Dipakai bila scene memakai bg_source=2d dengan bg2d_style=board. Antarmukanya meniru scene2d.Scene2D
(frame, title_frame, fit_title_timeline, anim_areas, title_scene, spec), jadi renderer hanya perlu memilih kelasnya.

Spesifikasi (dari AI atau JSON):
  {"style": "board", "theme": "chalk|paper|slide|dark",
   "elements": [
     {"type": "title",     "text": "...", "sentence": 0},
     {"type": "box",       "id": "a", "text": "Input", "sentence": 1, "color": "blue", "x": 0.5, "y": 0.3, "w": 0.4, "h": 0.14},
     {"type": "text",      "text": "...", "sentence": 1},
     {"type": "list",      "items": ["...", "..."], "sentence": 2},
     {"type": "table",     "cols": ["A", "B"], "rows": [["1", "2"]], "sentence": 3},
     {"type": "arrow",     "from": "a", "to": "b", "label": "kirim", "sentence": 4},
     {"type": "highlight", "target": "b", "shape": "circle|underline|rect|mark", "sentence": 5}],
   "slide": nomor layar (opsional per elemen; layar baru menghapus papan sebelumnya)}

Koordinat x, y (pusat), w, h dinyatakan 0-1 terhadap area papan (bagian atas layar; zona narasi di bawah dibiarkan kosong).
Elemen tanpa x/y ditumpuk otomatis dari atas ke bawah. Semua digambar dengan Pillow; tiap elemen "ditulis" bertahap
saat kalimat yang menyebutnya dibacakan.
"""
import hashlib
import heapq
import math
import os
import random
import re
import zlib
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import board_charts, board_fx, board_icons, fx_cv, vec
from .scene2d import partial_path, _down

SS = 2                          # supersampling
ENTER_TYPES = ("box", "photo", "table", "list", "chart", "diagram")     # kartu yang boleh masuk dengan flip / fold / blur
STAGE_RATIO = 0.64              # bagian atas layar untuk papan (sisanya zona teks narasi)
STAGE_RATIO_OVERLAY = 0.42      # mode overlay (hybrid): papan hanya di atas kepala tokoh cerita
MAX_ELEMENTS = 24
MAX_CARDS = 4                     # kartu foto maksimal per layar papan (gabung 2D)
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "assets", "fonts")

KINDS = ("title", "text", "box", "list", "table", "arrow", "highlight", "chart", "diagram", "photo", "frame", "step")
# wadah (frame): HP / tablet / jendela / kartu polos; elemen box/text dengan field "in" = id wadah muncul bergantian di dalamnya
FRAME_KINDS = ("phone", "tablet", "window", "card")
FRAME_ALIAS = {"hp": "phone", "ponsel": "phone", "smartphone": "phone", "device": "phone", "perangkat": "phone", "wadah": "phone",
               "jendela": "window", "browser": "window", "web": "window", "kartu": "card", "panel": "card"}
FRAME_W = {"phone": 0.58, "tablet": 0.80, "window": 0.90, "card": 0.74}          # lebar bawaan (x lebar area papan)
FRAME_H = {"phone": 0.80, "tablet": 0.62, "window": 0.62, "card": 0.50}          # tinggi bawaan (x tinggi area papan)
FRAME_ASPECT = {"phone": 0.66, "tablet": 0.84, "window": 1.55, "card": 1.25}     # lebar maksimum = tinggi x rasio ini
FRAME_MAX_KIDS = 6
FRAME_SYN = {"phone": "frame", "tablet": "frame", "window": "frame", "device": "frame", "wadah": "frame", "perangkat": "frame",
             "jendela": "frame", "browser": "frame", "hp": "frame", "ponsel": "frame", "smartphone": "frame",
             "langkah": "step", "badge": "step", "nomor": "step"}
SYNONYMS = {"judul": "title", "heading": "title", "teks": "text", "textbox": "text", "label": "text", "kotak": "box",
            "rect": "box", "node": "box", "daftar": "list", "bullets": "list", "tabel": "table", "panah": "arrow",
            "connector": "arrow", "sorot": "highlight", "sorotan": "highlight", "mark": "highlight", "foto": "photo", "gambar": "photo", "image": "photo", "picture": "photo"}   # + alias grafik/diagram: board_charts.type_alias
SHAPES = ("circle", "underline", "rect", "mark")
SYNONYMS.update(FRAME_SYN)
CAMERA_MODES = {"off": 1.0, "soft": 1.16, "normal": 1.32, "strong": 1.5}   # mode kamera virtual -> zoom maksimum
CAM_LIMIT = 0.665                # bagian bawah konten papan tidak boleh melewati 66,5% tinggi layar (zona narasi di bawahnya)
CAM_MOVE = 0.9                   # detik: durasi gerak kamera ke elemen berikutnya
SLIDE_DUR = 0.55                 # mode slide: detik geser antar layar
STRIP_H = 0.05                   # mode slide: tinggi (fraksi tinggi video) strip langkah di bawah papan
SLIDE_BODY = ("title", "text", "box", "list", "table", "chart", "diagram", "photo")
SLIDE_BIG = ("text", "box", "list", "table", "chart", "diagram")     # satu-satunya isi layar -> dibuat besar

COLORS = {"blue": (66, 133, 244), "red": (234, 67, 53), "green": (52, 168, 83), "yellow": (251, 188, 5),
          "purple": (156, 99, 219), "orange": (245, 124, 0), "teal": (0, 172, 193), "pink": (236, 64, 122),
          "gray": (120, 130, 145)}

THEMES = {
    "chalk": dict(label="Papan tulis", light=False, bg=(33, 62, 52), bg2=(24, 48, 40), frame=(124, 86, 52), ink=(244, 244, 236),
                  accent=(255, 214, 102), title_font="ComicRelief-Bold.ttf", body_font="ComicRelief-Bold.ttf", grid=None),
    "paper": dict(label="Kertas kotak-kotak", light=True, bg=(252, 250, 242), bg2=(244, 241, 228), frame=None, ink=(36, 42, 64),
                  accent=(224, 86, 60), title_font="Poppins-Bold.ttf", body_font="Poppins-Medium.ttf", grid=(214, 226, 240)),
    "slide": dict(label="Slide bersih", light=True, bg=(247, 249, 253), bg2=(226, 234, 248), frame=None, ink=(30, 41, 59),
                  accent=(59, 130, 246), title_font="Poppins-Bold.ttf", body_font="Poppins-Medium.ttf", grid=None),
    "dark": dict(label="Gelap", light=False, bg=(24, 31, 46), bg2=(12, 17, 28), frame=None, ink=(229, 231, 235),
                 accent=(56, 189, 248), title_font="FiraSans-Bold.ttf", body_font="FiraSans-Medium.ttf", grid=None),
}
THEMES.update({
    # papan putih + spidol; bingkai aluminium
    "whiteboard": dict(label="Papan putih (spidol)", light=True, bg=(251, 252, 253), bg2=(236, 241, 246), frame=(168, 176, 188),
                       frame_kind="metal", ink=(24, 32, 58), accent=(214, 40, 40), title_font="ComicRelief-Bold.ttf",
                       body_font="ComicRelief-Bold.ttf", grid=None),
    # cetak biru: latar biru tua, garis kotak putih, huruf teknis
    "blueprint": dict(label="Cetak biru (blueprint)", light=False, bg=(24, 66, 128), bg2=(13, 43, 96), frame=None,
                      ink=(230, 241, 255), accent=(143, 222, 255), title_font="FiraSans-Bold.ttf",
                      body_font="FiraSans-Medium.ttf", grid=(52, 98, 166), grid_kind="blue"),
    # mading / papan gabus dengan kertas tempel
    "sticky": dict(label="Mading (kertas tempel)", light=True, bg=(201, 158, 110), bg2=(178, 134, 90), frame=(112, 78, 48),
                   ink=(46, 34, 26), accent=(206, 62, 54), title_font="ComicRelief-Bold.ttf",
                   body_font="ComicRelief-Bold.ttf", grid=None),
    # panel komik: kuning, titik halftone, bingkai hitam tebal
    "comic": dict(label="Komik (panel)", light=True, bg=(255, 246, 204), bg2=(255, 226, 150), frame=(20, 20, 30),
                  frame_kind="panel", ink=(22, 22, 34), accent=(228, 38, 62), title_font="ComicRelief-Bold.ttf",
                  body_font="ComicRelief-Bold.ttf", grid=None),
    # buku catatan bergaris dengan spiral dan tinta biru
    "notebook": dict(label="Buku catatan (bergaris)", light=True, bg=(255, 253, 245), bg2=(247, 243, 228), frame=None,
                     ink=(28, 48, 112), accent=(200, 58, 58), title_font="ComicRelief-Bold.ttf",
                     body_font="ComicRelief-Bold.ttf", grid=(176, 200, 232), grid_kind="lined"),
})
DEFAULT_THEME = "chalk"
THEMES["modern"] = dict(          # datar modern: krem lembut, kartu garis tepi tebal gelap, judul berbentuk pil, badge langkah
    label="Modern (datar)", light=True, flat=True, bg=(252, 246, 232), bg2=(244, 229, 202), frame=None,
    ink=(30, 52, 44), accent=(240, 140, 56), outline=(36, 48, 66), pill=(255, 208, 70), badge=(24, 66, 52),
    title_font="Poppins-Bold.ttf", body_font="Poppins-Bold.ttf", grid=None)
THEMES["soft"] = dict(            # modern halus: latar putih kebiruan, kartu putih garis tipis + bayangan lembut, warna bersih
    label="Modern halus (lembut)", light=True, flat=True, soft=True, bg=(248, 250, 253), bg2=(236, 242, 251), frame=None,
    ink=(30, 41, 59), accent=(99, 102, 241), outline=(203, 213, 227), pill=(224, 231, 255), badge=(79, 70, 229),
    title_font="Poppins-Bold.ttf", body_font="Poppins-Medium.ttf", grid=None)
FLAT_SOFT = {"orange": (251, 146, 60), "yellow": (251, 191, 36), "green": (16, 185, 129), "blue": (59, 130, 246),
             "red": (244, 90, 100), "purple": (139, 108, 246), "teal": (20, 184, 166), "pink": (244, 114, 182), "gray": (148, 163, 184)}
SOFT_CYCLE = ("blue", "teal", "purple", "orange", "green", "pink")
# warna kartu tema datar (lebih pekat dari COLORS); urutan bawaan bila elemen tidak menentukan warna
FLAT = {"orange": (242, 140, 58), "yellow": (253, 205, 60), "green": (62, 150, 100), "blue": (72, 132, 224),
        "red": (232, 84, 70), "purple": (150, 104, 214), "teal": (36, 168, 172), "pink": (236, 92, 140), "gray": (130, 140, 155)}
FLAT_CYCLE = ("orange", "yellow", "green", "blue", "teal", "purple")


# ---------------------------------------------------------------- util
def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


@lru_cache(maxsize=96)
def _font(name, size):
    for cand in (name, "Poppins-Medium.ttf", "DejaVuSans-Bold.ttf"):
        p = os.path.join(FONT_DIR, cand)
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _wrap(text, font, max_w):
    lines, cur = [], ""
    for w in str(text).split():
        t = (cur + " " + w).strip()
        if cur and font.getlength(t) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def _fit(text, fname, max_w, max_h, hi, lo):
    """Cari ukuran font terbesar (px 1x, dari hi turun ke lo) agar teks muat kotak. Hasil dalam satuan supersampled."""
    size = max(lo, int(hi))
    while True:
        f = _font(fname, int(size * SS))
        lines = _wrap(text, f, max_w * SS)
        lh = int(size * SS * 1.22)
        fits = bool(lines) and len(lines) * lh <= max_h * SS and max(f.getlength(x) for x in lines) <= max_w * SS * 1.01
        if fits or size <= lo:
            return f, lines or [""], lh
        size -= 1


# batas atas ukuran font (x lebar layar) per jenis elemen; makin sedikit elemen di layar makin besar (lihat _boost)
BASE_CAP = {"photo": 0.040, "box": 0.058, "text": 0.050, "title": 0.080, "list": 0.052, "table": 0.045, "chart": 0.040, "diagram": 0.050,
            "frame": 0.040, "step": 0.050}


def _flat_color(it, th=None):
    """Warna kartu tema datar: warna elemen bila dipilih, selain itu bergilir menurut urutan elemen."""
    soft = bool(th and th.get("soft"))
    pal, cyc = (FLAT_SOFT, SOFT_CYCLE) if soft else (FLAT, FLAT_CYCLE)
    name = it.get("color")
    if name not in pal:
        name = cyc[int(it.get("idx", 0)) % len(cyc)]
    return pal[name]


def _flat_ink(col):
    """Warna teks di atas kartu berwarna: gelap untuk warna terang (kuning), putih untuk warna pekat."""
    return (36, 40, 52) if 0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2] > 175 else (255, 255, 255)


def _frame_inner(kind, rect, W, titled=False):
    """Persegi layar (area isi) di dalam wadah: bezel HP/tablet, bilah judul jendela, atau bantalan kartu. Koordinat px mutlak."""
    x0, y0, x1, y1 = rect
    if kind == "phone":
        b = 0.024 * W
        return (x0 + b, y0 + b * 1.15, x1 - b, y1 - b * 1.15)
    if kind == "tablet":
        b = 0.030 * W
        return (x0 + b, y0 + b, x1 - b, y1 - b)
    if kind == "window":
        bar = 0.062 * W
        b = 0.010 * W
        return (x0 + b, y0 + bar, x1 - b, y1 - b)
    b = 0.014 * W + (0.040 * W if titled else 0.0)
    return (x0 + 0.014 * W, y0 + b, x1 - 0.014 * W, y1 - 0.014 * W)


def _boost(n):
    """Pengali ukuran bila elemen sedikit: layar tidak terkesan kosong."""
    return {0: 1.0, 1: 1.3, 2: 1.18, 3: 1.08, 4: 1.0}.get(n, 1.0)


@lru_cache(maxsize=16)
def _photo_size(path):
    """(lebar, tinggi) gambar setelah diputar sesuai EXIF; None bila tidak terbaca."""
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            return im.size
    except Exception:       # noqa: BLE001
        return None


@lru_cache(maxsize=16)
def _photo_pix(path, iw, ih):
    """Gambar foto dipas ke iw x ih (potong tengah bila rasio berbeda). Hasil dibagi pakai; jangan diubah."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return ImageOps.fit(im, (int(iw), int(ih)), Image.LANCZOS)


def _hi(it, W):
    """Batas atas font elemen (px 1x): hasil tata letak (it['fs']) atau bawaan jenisnya."""
    return it.get("fs") or BASE_CAP.get(it["type"], 0.05) * W


def _rrect_pts(x0, y0, x1, y1, r, n=6):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90.0 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _alpha(layer, a):
    if a >= 1.0:
        return layer
    layer = layer.copy()
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * max(0.0, a))))
    return layer


def _edge_point(rect, toward, gap):
    """Titik di tepi rect pada garis dari pusatnya ke titik `toward` (diberi jarak gap keluar)."""
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = toward[0] - cx, toward[1] - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return cx, cy
    hw, hh = (x1 - x0) / 2.0 + gap, (y1 - y0) / 2.0 + gap
    s = min(hw / abs(dx) if dx else 1e9, hh / abs(dy) if dy else 1e9)
    return cx + dx * s, cy + dy * s


# ---------------------------------------------------------------- spesifikasi
def _txt(v, n):
    return " ".join(str(v or "").split())[:n]


def _num(v):
    try:
        return _clamp(float(v), 0.0, 1.0)
    except (TypeError, ValueError):
        return None


def _icon_col(raw, texts, auto):
    """Ikon per baris (daftar / kolom pertama tabel). Daftar `icons` dari spec dipakai bila ada; selain itu dicari dari teks,
    dan hanya dipakai bila >= 2 baris cocok supaya tampilan konsisten. None bila tidak ada ikon."""
    given = [x for x in raw] if isinstance(raw, (list, tuple)) else []
    out = []
    for i, tx in enumerate(texts):
        g = given[i] if i < len(given) else None
        out.append((board_icons.resolve(g, tx, auto=False), g is not None))
    if any(k for k, ex in out if ex):
        return [k for k, _ex in out]
    auto_keys = [board_icons.resolve(None, tx, auto=auto) for tx in texts]
    return auto_keys if sum(1 for k in auto_keys if k) >= 2 else None


def normalize_board_spec(spec, nsent):
    """Rapikan spesifikasi papan dari AI: jenis dikenal, teks dipotong, kalimat dijepit, id unik, maks 24 elemen."""
    if not isinstance(spec, dict):
        return {"style": "board", "theme": DEFAULT_THEME, "elements": []}
    theme = str(spec.get("theme") or "").strip().lower()
    theme = theme if theme in THEMES else DEFAULT_THEME
    out, ids = [], set()
    icons_ok = spec.get("icons") not in (False, 0, "off", "false", "none")     # ikon otomatis dari kata kunci
    for el in spec.get("elements") or []:
        if not isinstance(el, dict):
            continue
        if icons_ok is False:
            el = dict(el, _icons=False)
        t = str(el.get("type") or "").strip().lower()
        t = SYNONYMS.get(t, t)
        t_raw = str(el.get("type") or "").strip().lower()
        kind0 = None
        if t not in KINDS or t in ("chart", "diagram"):
            alias = board_charts.type_alias(t)
            if alias:
                t, kind0 = alias
        if t not in KINDS:
            continue
        try:
            sent = int(el.get("sentence", 0))
        except (TypeError, ValueError):
            sent = 0
        try:
            slide = max(0, int(el.get("slide", spec.get("slide", 0)) or 0))
        except (TypeError, ValueError):
            slide = 0
        e = {"type": t, "sentence": max(0, min(max(0, nsent - 1), sent)), "slide": slide,
             "id": _txt(el.get("id"), 20) or None, "color": str(el.get("color") or "").strip().lower() or None,
             "x": _num(el.get("x")), "y": _num(el.get("y")), "w": _num(el.get("w")), "h": _num(el.get("h"))}
        if e["color"] not in COLORS:
            e["color"] = None
        _en = fx_cv.norm_enter(el.get("enter", el.get("masuk")))      # cara kartu masuk khusus elemen ini
        if _en:
            e["enter"] = _en
        _an = el.get("anim", el.get("text_anim"))
        if _an is not None or el.get("counter") is not None:      # pengaturan efek khusus elemen ini
            e["fx"] = {"anim": board_fx.norm_anim(_an, None) if _an is not None else None,
                       "counter": board_fx.norm_bool(el.get("counter"), True) if el.get("counter") is not None else None}
        if t in ("title", "text", "box"):
            e["text"] = _txt(el.get("text"), {"title": 80, "text": 140, "box": 64}[t])
            if not e["text"]:
                continue
            if t in ("box", "text"):
                e["in"] = _txt(el.get("in") or el.get("dalam") or el.get("parent"), 20) or None      # id wadah (frame) tempat elemen ini muncul
            if t == "box":
                e["icon"] = board_icons.keep(el.get("icon"), board_icons.resolve(el.get("icon"), e["text"], auto=icons_ok))
        elif t == "frame":
            k_ = str(el.get("kind") or t_raw or "").strip().lower()
            k_ = FRAME_ALIAS.get(k_, k_)
            e["kind"] = k_ if k_ in FRAME_KINDS else "phone"
            e["text"] = _txt(el.get("text") or el.get("title"), 40)         # judul bilah jendela / kartu (opsional)
            e["id"] = e["id"] or ("layar" if not any(x["type"] == "frame" for x in out) else "layar%d" % (1 + sum(1 for x in out if x["type"] == "frame")))
        elif t == "step":
            e["text"] = _txt(el.get("text") or el.get("number") or el.get("nomor"), 4)      # nomor langkah; kosong = urutan otomatis
            e["target"] = _txt(el.get("target") or el.get("untuk") or el.get("to"), 40) or None      # id/teks elemen yang diberi badge; kosong = elemen pada kalimat yang sama
        elif t == "photo":
            e["text"] = _txt(el.get("text") or el.get("caption"), 40)       # keterangan opsional di bawah foto
            e["src"] = str(el.get("src") or "")
            e["id"] = e["id"] or "foto"
            if not e["src"] or not os.path.isfile(e["src"]) or _photo_size(e["src"]) is None:
                continue
        elif t == "list":
            items = [_txt(x, 70) for x in (el.get("items") or []) if _txt(x, 70)][:6]
            if not items:
                continue
            e["items"] = items
            e["icons"] = _icon_col(el.get("icons"), items, icons_ok)
        elif t == "table":
            cols = [_txt(x, 22) for x in (el.get("cols") or el.get("columns") or [])][:5]
            rows = []
            for r in (el.get("rows") or [])[:7]:
                if isinstance(r, (list, tuple)):
                    rows.append([_txt(x, 22) for x in r][:5])
            if not rows and not cols:
                continue
            e["cols"], e["rows"] = cols, rows
            e["icons"] = _icon_col(el.get("icons"), [r[0] if r else "" for r in rows], icons_ok)
        elif t == "arrow":
            e["from"], e["to"] = _txt(el.get("from"), 40) or None, _txt(el.get("to"), 40) or None
            e["label"] = _txt(el.get("label"), 24)
            pts = [_num(el.get(k)) for k in ("x1", "y1", "x2", "y2")]
            e["pts"] = pts if all(v is not None for v in pts) else None
            if not (e["from"] and e["to"]) and not e["pts"]:
                continue
        elif t in ("chart", "diagram"):
            if not board_charts.normalize(el, e, t, kind0):
                continue
        elif t == "highlight":
            e["target"] = _txt(el.get("target"), 40)
            shape = str(el.get("shape") or "").strip().lower()
            e["shape"] = shape if shape in SHAPES else None
            if not e["target"]:
                continue
            if e["target"].strip().lower().startswith("foto") and e["shape"] in (None, "circle"):
                e["shape"] = "rect"          # kartu foto besar: bingkai persegi lebih rapi daripada elips
        if e["id"]:
            if e["id"] in ids:
                e["id"] = None
            else:
                ids.add(e["id"])
        out.append(e)
        if len(out) >= MAX_ELEMENTS:
            break
    # wadah (frame): anak (field "in") harus menunjuk wadah yang ada; wadah muncul bersama anak pertamanya dan digambar lebih dulu
    fids = {x["id"]: x for x in out if x["type"] == "frame" and x.get("id")}
    for x in out:
        if x.get("in") and x["in"] not in fids:
            x["in"] = None
    for fr in fids.values():
        kids = [i for i, x in enumerate(out) if x.get("in") == fr["id"]]
        for i in kids[FRAME_MAX_KIDS:]:               # wadah memuat maks FRAME_MAX_KIDS elemen; sisanya jadi elemen biasa
            out[i]["in"] = None
        kids = kids[:FRAME_MAX_KIDS]
        if not kids:
            continue
        fr["sentence"] = min([fr["sentence"]] + [out[i]["sentence"] for i in kids])
        pos = out.index(fr)
        if kids[0] < pos:
            out.insert(kids[0], out.pop(pos))
    cam = str(spec.get("camera") or "").strip().lower()
    cam = cam if cam in CAMERA_MODES else "normal"
    return {"style": "board", "theme": theme, "icons": bool(icons_ok), "camera": cam, "elements": out,
            "text_anim": board_fx.norm_anim(spec.get("text_anim", spec.get("anim"))),
            "counter": board_fx.norm_bool(spec.get("counter"), True),
            "cursor": board_fx.norm_bool(spec.get("cursor"), True),
            "pop": board_fx.norm_bool(spec.get("pop"), True),
            "enter": fx_cv.norm_enter(spec.get("enter", spec.get("masuk"))) or "",
            "post": fx_cv.norm_post(spec.get("post", spec.get("efek_gambar", spec.get("look"))))}


BODY_KINDS = ("box", "text", "list", "table", "chart", "diagram", "photo", "frame")      # elemen yang boleh diberi badge langkah


def _auto_steps(els):
    """Badge langkah otomatis: satu per layar (bila >= 2 layar), selain itu satu per kalimat yang punya elemen isi. [] bila < 2."""
    body = [e for e in els if e["type"] in BODY_KINDS and not e.get("in")]
    slides = sorted({e.get("slide", 0) for e in body})
    keys = slides if len(slides) >= 2 else sorted({e["sentence"] for e in body})
    if len(keys) < 2:
        return []
    out = []
    for k in keys:
        grp = [e for e in body if (e.get("slide", 0) if len(slides) >= 2 else e["sentence"]) == k]
        first = min(grp, key=lambda e: (e["sentence"], e.get("idx", 0)))
        out.append({"type": "step", "sentence": first["sentence"], "slide": first.get("slide", 0), "id": None, "color": None,
                    "x": None, "y": None, "w": None, "h": None, "text": "", "target": first.get("id")})
    return out


def apply_wadah_options(spec, frame_opt="", steps_opt=""):
    """Setelan proyek untuk elemen opsional. frame_opt: '' (ikut AI) | 'off' (buang semua wadah) | phone|tablet|window|card
    (paksa bentuk semua wadah). steps_opt: '' (ikut AI) | 'off' (buang badge) | 'on' (badge nomor otomatis bila AI tidak membuatnya)."""
    frame_opt = FRAME_ALIAS.get(str(frame_opt or "").strip().lower(), str(frame_opt or "").strip().lower())
    steps_opt = str(steps_opt or "").strip().lower()
    if frame_opt not in ("off",) + FRAME_KINDS and steps_opt not in ("on", "off"):
        return spec
    els = [dict(e) for e in spec.get("elements") or []]
    if frame_opt == "off":
        fids = {e.get("id") for e in els if e["type"] == "frame"}
        els = [e for e in els if e["type"] != "frame"]
        for e in els:
            if e.get("in") in fids:
                e["in"] = None
    elif frame_opt in FRAME_KINDS:
        for e in els:
            if e["type"] == "frame":
                e["kind"] = frame_opt
    if steps_opt == "off":
        els = [e for e in els if e["type"] != "step"]
    elif steps_opt == "on" and not any(e["type"] == "step" for e in els):
        els = els + _auto_steps([dict(e, idx=i) for i, e in enumerate(els)])
    return dict(spec, elements=els)


def slideify_spec(spec):
    """Mode slide: satu layar (slide) per kalimat yang punya elemen; layar tampil bergantian dengan efek geser.

    - Elemen satu kalimat = satu slide. Bila isinya SATU elemen isi (teks, kotak, daftar, tabel, grafik, diagram),
      elemen itu dibuat besar memenuhi papan (judul tetap di atas).
    - Panah antara dua elemen di slide BERBEDA tidak digambar sebagai garis; ia menjadi efek panah saat geser dari
      slide pertama ke slide berikutnya (hanya untuk slide yang berurutan). Panah dalam satu slide tetap digambar biasa.
    Hasil: (spesifikasi baru, daftar panah transisi [{a, b, label, color}])."""
    els = [dict(e) for e in spec.get("elements") or []]
    fr_ids = {e["id"] for e in els if e["type"] == "frame" and e.get("id")}

    def is_kid(e):
        return bool(e.get("in")) and e["in"] in fr_ids and e["type"] in ("box", "text")
    body = [e for e in els if (e["type"] in SLIDE_BODY or e["type"] == "frame") and not is_kid(e)]
    sents = sorted({e["sentence"] for e in body})
    if not sents:
        return dict(spec, elements=els), []
    sl_of = {s_: i for i, s_ in enumerate(sents)}

    def slide_at(sentence):
        prev = [s_ for s_ in sents if s_ <= sentence]
        return sl_of[prev[-1]] if prev else 0

    for e in els:
        e["slide"] = sl_of[e["sentence"]] if (e["type"] in SLIDE_BODY or e["type"] == "frame") and not is_kid(e) else slide_at(e["sentence"])
    fr_by = {e["id"]: e for e in els if e["type"] == "frame" and e.get("id")}
    for e in els:
        if is_kid(e):
            e["slide"] = fr_by[e["in"]]["slide"]          # isi wadah ikut layar wadahnya (muncul bergantian di dalamnya)
    body = body + [e for e in els if is_kid(e)]

    def look(ref):
        r = str(ref or "").strip().lower()
        if not r:
            return None
        for e in body:
            if e.get("id") and e["id"].lower() == r:
                return e
        txt = [e for e in body if e["type"] in ("box", "text", "title")]
        for e in txt:
            if e.get("text", "").lower() == r:
                return e
        for e in txt:
            if r in e.get("text", "").lower():
                return e
        return None

    arrows_out, out = [], []
    for e in els:
        if e["type"] == "arrow" and not e.get("pts"):
            a, b = look(e.get("from")), look(e.get("to"))
            if not a or not b or a is b:
                continue
            if a["slide"] != b["slide"]:
                if b["slide"] == a["slide"] + 1:
                    arrows_out.append({"a": a["slide"], "b": b["slide"], "label": e.get("label") or "", "color": e.get("color")})
                continue                       # panah antar layar jadi efek geser, bukan elemen
            e["slide"] = a["slide"]
        out.append(e)
    by = {}
    for e in out:
        if e["type"] in SLIDE_BODY or e["type"] == "frame":
            by.setdefault(e["slide"], []).append(e)
    for grp in by.values():
        content = [e for e in grp if e["type"] != "title"]
        titles = [e for e in grp if e["type"] == "title"]
        if len(content) != 1 or content[0]["type"] not in SLIDE_BIG or any(e["type"] == "photo" for e in grp):
            continue
        e = content[0]
        y0 = 0.18 if titles else 0.03
        e["x"], e["w"] = 0.5, 0.94
        e["y"], e["h"] = (y0 + 0.97) / 2.0, 0.97 - y0
        e["_big"] = True
    return dict(spec, elements=out), arrows_out


def heuristic_board_spec(sentences, title=None):
    """Cadangan tanpa AI: judul + alur kotak dari tiap kalimat (kata-kata awal) dihubungkan panah."""
    els, prev = [], None
    if title:
        els.append({"type": "title", "text": str(title)[:80], "sentence": 0})
    for i, s in enumerate([x for x in sentences if str(x).strip()][:5]):
        words = str(s).replace(",", " ").split()
        els.append({"type": "box", "id": f"k{i}", "text": " ".join(words[:5]), "sentence": i,
                    "color": ("blue", "green", "orange", "purple", "teal")[i % 5]})
        if prev:
            els.append({"type": "arrow", "from": prev, "to": f"k{i}", "sentence": i})
        prev = f"k{i}"
    return {"style": "board", "theme": DEFAULT_THEME, "elements": els}


# ---------------------------------------------------------------- geometri & perutean panah
def _inflate(r, m):
    return (r[0] - m, r[1] - m, r[2] + m, r[3] + m)


def _rect_overlap(a, b):
    """(ox, oy) = tumpang-tindih dua persegi pada tiap sumbu (negatif bila ada celah)."""
    return min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])


def _seg_hits_rect(p, q, r):
    """True bila segmen p-q memotong BAGIAN DALAM persegi r (menyentuh tepi tidak dihitung). Liang-Barsky."""
    x0, y0, x1, y1 = r
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if abs(pp) < 1e-9:
            if qq <= 0:
                return False
            continue
        t = qq / pp
        if pp < 0:
            if t > t1:
                return False
            t0 = max(t0, t)
        else:
            if t < t0:
                return False
            t1 = min(t1, t)
    return t1 - t0 > 1e-6


def _path_hits(path, rects):
    return any(_seg_hits_rect(a, b, r) for a, b in zip(path, path[1:]) for r in rects)


def _ink_rect(it, th, W):
    """Kotak TEPAT yang ditempati isi elemen (teks/daftar lebih sempit dari kotak tata letaknya). Dipakai untuk tabrakan."""
    x0, y0, x1, y1 = it["rect"]
    w, h = x1 - x0, y1 - y0
    t = it["type"]
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    pad = 0.008 * W
    if t in ("title", "text"):
        if t == "title":
            font, lines, lh = _fit(it["text"], th["title_font"], w * 0.96, h * 0.82, _hi(it, W), 12)
        else:
            font, lines, lh = _fit(it["text"], th["body_font"], w * 0.96, h * 0.9, _hi(it, W), 9)
        tw = max(font.getlength(x) for x in lines) / SS
        bh = len(lines) * lh / SS
        extra = (0.03 * h + 0.006 * W) if t == "title" else 0.0       # garis bawah judul
        return (int(cx - tw / 2 - pad), int(cy - bh / 2 - pad), int(cx + tw / 2 + pad), int(cy + bh / 2 + extra + pad))
    if t == "list":
        n = len(it["items"])
        font, _l, _lh = _fit(max(it["items"], key=len), th["body_font"], w * 0.9 - 0.05 * W, h / (n * 1.2), _hi(it, W), 9)
        mw = 0.0
        for text in it["items"]:
            for ln in (_wrap(text, font, (w * 0.9 - 0.05 * W) * SS) or [text])[:2]:
                mw = max(mw, font.getlength(ln) / SS)
        return (x0, y0, int(min(x1, x0 + 0.05 * W + mw + pad)), y1)
    return (x0, y0, x1, y1)


def _shift(it, dx, dy, bounds):
    """Geser elemen (rect + ink) dalam batas papan; kembalikan pergeseran yang benar-benar terjadi."""
    sx0, sy0, sx1, sy1 = bounds
    r = it["rect"]
    lo_x, hi_x, lo_y, hi_y = sx0 - r[0], sx1 - r[2], sy0 - r[1], sy1 - r[3]
    dx = int(round(max(lo_x, min(hi_x, dx)))) if lo_x <= hi_x else 0
    dy = int(round(max(lo_y, min(hi_y, dy)))) if lo_y <= hi_y else 0
    for k in ("rect", "ink"):
        q = it[k]
        it[k] = (q[0] + dx, q[1] + dy, q[2] + dx, q[3] + dy)
    return dx, dy


def _separate(items, th, W, bounds, links, arrow_slides):
    """Pisahkan elemen yang bertumpuk (atau terlalu rapat untuk dilewati panah). Bila tetap gagal: susun ulang vertikal."""
    sx0, sy0, sx1, sy1 = bounds
    by = {}
    for it in items:
        if it["rect"] is not None and it["type"] not in ("arrow", "highlight", "step") and not it.get("_in"):
            by.setdefault(it["slide"], []).append(it)
    for slide, grp in by.items():
        if len(grp) < 2:
            continue

        def need(a, b):
            return int((0.10 if frozenset((a["idx"], b["idx"])) in links else 0.022) * W)

        for _ in range(150):
            moved = False
            for i in range(len(grp)):
                for j in range(i + 1, len(grp)):
                    a, b = grp[i], grp[j]
                    g = need(a, b)
                    ox, oy = _rect_overlap(a["ink"], b["ink"])
                    ox, oy = ox + g, oy + g
                    if ox <= 0 or oy <= 0:
                        continue
                    ca = ((a["ink"][0] + a["ink"][2]) / 2.0, (a["ink"][1] + a["ink"][3]) / 2.0)
                    cb = ((b["ink"][0] + b["ink"][2]) / 2.0, (b["ink"][1] + b["ink"][3]) / 2.0)
                    if oy <= ox:   # dorong vertikal
                        s = 1 if cb[1] >= ca[1] else -1
                        da, db = _shift(a, 0, -s * oy / 2.0, bounds)[1], _shift(b, 0, s * oy / 2.0, bounds)[1]
                        left = oy - (abs(da) + abs(db))
                        if left > 1:
                            _shift(b, 0, s * left, bounds) if abs(db) <= abs(da) else _shift(a, 0, -s * left, bounds)
                    else:          # dorong horizontal
                        s = 1 if cb[0] >= ca[0] else -1
                        da, db = _shift(a, -s * ox / 2.0, 0, bounds)[0], _shift(b, s * ox / 2.0, 0, bounds)[0]
                        left = ox - (abs(da) + abs(db))
                        if left > 1:
                            _shift(b, s * left, 0, bounds) if abs(db) <= abs(da) else _shift(a, -s * left, 0, bounds)
                    moved = True
            if not moved:
                break
        bad = any(_rect_overlap(grp[i]["ink"], grp[j]["ink"])[0] > 0 and _rect_overlap(grp[i]["ink"], grp[j]["ink"])[1] > 0
                  for i in range(len(grp)) for j in range(i + 1, len(grp)))
        if not bad:
            continue
        # cadangan: tumpuk ulang vertikal sesuai urutan atas-bawah, tinggi diperkecil bila perlu
        order = sorted(grp, key=lambda o: (o["ink"][1] + o["ink"][3]) / 2.0)
        gap = int((0.10 if slide in arrow_slides else 0.022) * W)
        hs = [o["rect"][3] - o["rect"][1] for o in order]
        room = (sy1 - sy0) - gap * (len(order) - 1)
        f = max(0.4, min(1.0, room / float(sum(hs)))) if sum(hs) > 0 else 1.0
        total = sum(hs) * f + gap * (len(order) - 1)
        y = sy0 + max(0.0, ((sy1 - sy0) - total) / 2.0)
        for o, h in zip(order, hs):
            nh = int(h * f)
            r = o["rect"]
            o["rect"] = (r[0], int(y), r[2], int(y) + nh)
            o["ink"] = _ink_rect(o, th, W)
            y += nh + gap


def _round_poly(path, r, n=7):
    """Bulatkan sudut polilinier (kurva Bezier kuadrat) supaya panah siku tampak halus."""
    if len(path) < 3 or r <= 1:
        return list(path)
    out = [path[0]]
    for k in range(1, len(path) - 1):
        p0, p1, p2 = path[k - 1], path[k], path[k + 1]
        d1, d2 = math.dist(p0, p1), math.dist(p1, p2)
        rr = min(r, d1 / 2.0, d2 / 2.0)
        if rr < 1:
            out.append(p1)
            continue
        a = (p1[0] + (p0[0] - p1[0]) * rr / d1, p1[1] + (p0[1] - p1[1]) * rr / d1)
        b = (p1[0] + (p2[0] - p1[0]) * rr / d2, p1[1] + (p2[1] - p1[1]) * rr / d2)
        for i in range(n + 1):
            t = i / float(n)
            out.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * p1[0] + t * t * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * p1[1] + t * t * b[1]))
    out.append(path[-1])
    return out


def _simplify(path):
    out = [path[0]]
    for k in range(1, len(path) - 1):
        a, b, c = out[-1], path[k], path[k + 1]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-6:
            out.append(b)
    out.append(path[-1])
    return out


def _trim_end(pts, d):
    """Potong ujung polilinier sepanjang d (agar garis berhenti di pangkal kepala panah)."""
    pts = list(pts)
    while len(pts) >= 2 and d > 0:
        L = math.dist(pts[-2], pts[-1])
        if L > d + 1e-6:
            f = (L - d) / L
            pts[-1] = (pts[-2][0] + (pts[-1][0] - pts[-2][0]) * f, pts[-2][1] + (pts[-1][1] - pts[-2][1]) * f)
            break
        d -= L
        pts.pop()
        if len(pts) < 2:
            break
    return pts


def _route_orth(sr, dr, blocks, gap, W, bounds, used=()):
    """Jalur siku-siku terpendek dari tepi sr ke tepi dr yang tidak memotong `blocks` (grid + Dijkstra, penalti belokan)."""
    sx0, sy0, sx1, sy1 = bounds

    def anchors(r):
        cx, cy = (r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0
        return [((int(cx), int(r[1] - gap)), (0, -1)), ((int(cx), int(r[3] + gap)), (0, 1)),
                ((int(r[0] - gap), int(cy)), (-1, 0)), ((int(r[2] + gap), int(cy)), (1, 0))]

    sa, da = anchors(sr), anchors(dr)
    xs, ys = {int(0.035 * W), int(0.965 * W), sx0, sx1}, {sy0, sy1}
    for (p, _d) in sa + da:
        xs.add(p[0])
        ys.add(p[1])
    for b in blocks:
        xs.update((int(b[0]), int(b[2])))
        ys.update((int(b[1]), int(b[3])))
    xs, ys = sorted(xs), sorted(ys)
    for arr in (xs, ys):                       # saluran di tengah celah antar garis
        mids = [(a + b) // 2 for a, b in zip(arr, arr[1:]) if b - a > 0.03 * W]
        arr.extend(mids)
        arr.sort()
    xi, yi = {v: i for i, v in enumerate(xs)}, {v: i for i, v in enumerate(ys)}

    def valid(i, j):
        x, y = xs[i], ys[j]
        return not any(b[0] < x < b[2] and b[1] < y < b[3] for b in blocks)

    free_cache = {}

    def free(i, j, d):
        k = (i, j, d)
        if k not in free_cache:
            ni, nj = i + d[0], j + d[1]
            if not (0 <= ni < len(xs) and 0 <= nj < len(ys)) or not valid(ni, nj):
                free_cache[k] = False
            else:
                p, q = (xs[i], ys[j]), (xs[ni], ys[nj])
                free_cache[k] = not any(_seg_hits_rect(p, q, b) for b in blocks)
        return free_cache[k]

    pen_cache = {}

    def reuse_pen(i, j, nd):
        """Penalti memakai ulang saluran panah lain (garis berimpit) dan menyeberangi panah lain."""
        k = (i, j, nd)
        if k in pen_cache:
            return pen_cache[k]
        p, q = (xs[i], ys[j]), (xs[i + nd[0]], ys[j + nd[1]])
        tot = 0.0
        for path in used:
            for a, c in zip(path, path[1:]):
                if p[0] == q[0] and a[0] == c[0] and abs(p[0] - a[0]) < 3:
                    ov = min(max(p[1], q[1]), max(a[1], c[1])) - max(min(p[1], q[1]), min(a[1], c[1]))
                    if ov > 0:
                        tot += ov * 3.0
                elif p[1] == q[1] and a[1] == c[1] and abs(p[1] - a[1]) < 3:
                    ov = min(max(p[0], q[0]), max(a[0], c[0])) - max(min(p[0], q[0]), min(a[0], c[0]))
                    if ov > 0:
                        tot += ov * 3.0
                elif p[0] == q[0] and a[1] == c[1]:
                    if min(a[0], c[0]) < p[0] < max(a[0], c[0]) and min(p[1], q[1]) < a[1] < max(p[1], q[1]):
                        tot += 0.05 * W
                elif p[1] == q[1] and a[0] == c[0]:
                    if min(p[0], q[0]) < a[0] < max(p[0], q[0]) and min(a[1], c[1]) < p[1] < max(a[1], c[1]):
                        tot += 0.05 * W
        pen_cache[k] = tot
        return tot

    ends = set()
    for (p, od) in da:
        ends.add((xi[p[0]], yi[p[1]], (-od[0], -od[1])))
    turn = 0.07 * W
    pq, dist, prev, forced = [], {}, {}, {}
    for (p, od) in sa:
        i, j = xi[p[0]], yi[p[1]]
        if not valid(i, j):
            continue
        st = (i, j, od)
        dist[st] = 0.0
        forced[st] = od
        heapq.heappush(pq, (0.0, i, j, od))
    found = None
    while pq:
        c, i, j, d = heapq.heappop(pq)
        st = (i, j, d)
        if c > dist.get(st, 1e18) + 1e-9:
            continue
        if st in ends:
            found = st
            break
        for nd in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if st in forced and nd != forced[st]:
                continue
            if nd == (-d[0], -d[1]) or not free(i, j, nd):
                continue
            ni, nj = i + nd[0], j + nd[1]
            nc = c + abs(xs[ni] - xs[i]) + abs(ys[nj] - ys[j]) + (turn if nd != d else 0.0) + (reuse_pen(i, j, nd) if used else 0.0)
            ns = (ni, nj, nd)
            if nc < dist.get(ns, 1e18) - 1e-9:
                dist[ns] = nc
                prev[ns] = st
                heapq.heappush(pq, (nc, ni, nj, nd))
    if not found:
        return None
    pts, st = [], found
    while st is not None:
        pts.append((float(xs[st[0]]), float(ys[st[1]])))
        st = prev.get(st)
    pts.reverse()
    return _simplify(pts)


def _label_spot(path, tw, lh, obstacles, placed, canvas, W):
    """Posisi label panah: di atas garis bila segmennya cukup panjang, bila pendek digeser ke SAMPING garis
    (agar tidak menutup panah). Tidak boleh menimpa kotak/teks lain maupun label lain."""
    segs = sorted(((math.dist(a, b), a, b) for a, b in zip(path, path[1:])), key=lambda s: -s[0])
    cands = []
    for L_, a, b in segs:
        horiz = abs(b[0] - a[0]) >= abs(b[1] - a[1])
        need = tw * 1.15 if horiz else lh * 2.2
        centers = [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for f in (0.5, 0.35, 0.65)]
        c = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        if horiz:
            sides = [(c[0], c[1] - (lh / 2.0 + 0.022 * W)), (c[0], c[1] + lh / 2.0 + 0.022 * W)]
        else:
            sides = [(c[0] + tw / 2.0 + 0.03 * W, c[1]), (c[0] - (tw / 2.0 + 0.03 * W), c[1])]
        cands += sides + centers
    best, best_cost = None, 1e18
    for c in cands:
        r = (c[0] - tw / 2.0, c[1] - lh / 2.0, c[0] + tw / 2.0, c[1] + lh / 2.0)
        cost = 0.0
        for o in list(obstacles) + list(placed):
            ox, oy = _rect_overlap(r, o)
            if ox > 0 and oy > 0:
                cost += ox * oy
        if _path_hits(path, [_inflate(r, 0.006 * W)]):      # label tidak boleh menimpa garis panah
            cost += 1e5
        if r[0] < canvas[0] or r[2] > canvas[2] or r[1] < canvas[1] or r[3] > canvas[3]:
            cost += 1e6
        if cost < best_cost:
            best, best_cost = (c, r), cost
        if cost == 0:
            break
    return best


# ---------------------------------------------------------------- tata letak
def _default_h(e):
    if e["type"] == "frame":
        return FRAME_H[e.get("kind") or "phone"]
    return _default_h0(e)


def _default_h0(e):
    t = e["type"]
    if t == "title":
        return 0.13
    if t == "box":
        return 0.15
    if t == "text":
        return 0.11
    if t == "list":
        return min(0.7, 0.075 * len(e["items"]) + 0.04)
    if t == "table":
        return min(0.8, 0.085 * (len(e["rows"]) + (1 if e["cols"] else 0)) + 0.02)
    if t in ("chart", "diagram"):
        return board_charts.default_size(e)[1]
    if t == "photo":
        return 0.3
    return 0.1


def _default_w(e, mult=1.0):
    if e["type"] == "frame":
        return FRAME_W[e.get("kind") or "phone"]
    return _default_w0(e, mult)


def _default_w0(e, mult=1.0):
    base = {"title": 0.92, "text": 0.9, "box": 0.62, "list": 0.88, "table": 0.92, "chart": 0.92, "diagram": 0.92}.get(e["type"], 0.5)
    return min(0.92, base * mult) if e["type"] == "box" else base


def _vrows(k, ya, yb, g, max_ch):
    """k baris vertikal di [ya, yb]: tinggi sel (maks max_ch) dan pusat tiap baris; sisa ruang dibagi ke celah."""
    room = yb - ya
    ch = max(0.05 * room, min((room - g * (k - 1)) / k, max_ch))
    gap = g
    if k > 1:
        gap = g + min(g * 0.8, max(0.0, (room - k * ch - g * (k - 1)) / (k - 1)))
    total = k * ch + gap * (k - 1)
    y0 = ya + max(0.0, (room - total) / 2.0)
    return [y0 + i * (ch + gap) + ch / 2.0 for i in range(k)], ch


def _cells(pat, n, SW, SH, g, ya, yb, flip):
    """Sel (cx, cy, cw, ch) dalam px relatif area papan untuk n simpul menurut pola. Urutan = urutan alur,
    jadi pola menentukan ARAH panah: bawah, kanan/kiri, diagonal, atau naik (cincin)."""
    mx = SW / 2.0
    if pat == "single":
        return [(mx, (ya + yb) / 2.0, 0.92 * SW, min(yb - ya, 0.40 * SH))]
    if pat == "col":
        ys, ch = _vrows(n, ya, yb, g, 0.30 * SH)
        return [(mx, y, 0.90 * SW, ch) for y in ys]
    if pat == "row":
        cw = (0.96 * SW - g * (n - 1)) / n
        ch = min(yb - ya, 0.34 * SH)
        xs = [0.02 * SW + cw / 2.0 + i * (cw + g) for i in range(n)]
        xs = xs[::-1] if flip else xs
        return [(x, (ya + yb) / 2.0, cw, ch) for x in xs]
    if pat in ("zig", "diag"):
        ys, ch = _vrows(n, ya, yb, g, 0.24 * SH)
        cw = 0.56 * SW
        xa, xb = 0.02 * SW + cw / 2.0, SW - 0.02 * SW - cw / 2.0
        if pat == "zig":
            xs = [xa if i % 2 == 0 else xb for i in range(n)]
        else:
            xs = [xa + (xb - xa) * i / float(max(1, n - 1)) for i in range(n)]
        xs = [xa + xb - x for x in xs] if flip else xs
        return [(x, y, cw, ch) for x, y in zip(xs, ys)]
    if pat == "snake":
        rows = (n + 1) // 2
        ys, ch = _vrows(rows, ya, yb, g, 0.28 * SH)
        cw = (0.96 * SW - g) / 2.0
        xs2 = [0.02 * SW + cw / 2.0, SW - 0.02 * SW - cw / 2.0]
        out = []
        for i in range(n):
            r, k = divmod(i, 2)
            col = k if r % 2 == 0 else 1 - k
            col = 1 - col if flip else col
            out.append((xs2[col], ys[r], cw, ch))
        return out
    if pat in ("tri", "tri2"):
        ch = max(0.05 * (yb - ya), min(0.24 * SH, ((yb - ya) - g) / 2.0))
        cwb = (0.96 * SW - g) / 2.0
        xl, xr = 0.02 * SW + cwb / 2.0, SW - 0.02 * SW - cwb / 2.0
        top_y, bot_y = ya + ch / 2.0, yb - ch / 2.0
        if pat == "tri":      # atas tengah -> kanan bawah -> kiri bawah
            out = [(mx, top_y, 0.52 * SW, ch), (xr, bot_y, cwb, ch), (xl, bot_y, cwb, ch)]
        else:                 # kiri atas -> kanan atas -> bawah tengah
            out = [(xl, top_y, cwb, ch), (xr, top_y, cwb, ch), (mx, bot_y, 0.52 * SW, ch)]
        if flip:
            out = [(SW - c[0], c[1], c[2], c[3]) for c in out]
        return out
    if pat == "ring":         # 4 simpul: atas, kanan, bawah, kiri (searah jarum jam; flip = berlawanan)
        ch = max(0.05 * (yb - ya), min(0.20 * SH, ((yb - ya) - 2 * g) / 3.0))
        cwm = 0.40 * SW
        out = [(mx, ya + ch / 2.0, 0.46 * SW, ch), (SW - 0.02 * SW - cwm / 2.0, (ya + yb) / 2.0, cwm, ch),
               (mx, yb - ch / 2.0, 0.46 * SW, ch), (0.02 * SW + cwm / 2.0, (ya + yb) / 2.0, cwm, ch)]
        return [out[0], out[3], out[2], out[1]] if flip else out
    return _cells("col", n, SW, SH, g, ya, yb, flip)


def _pick_pattern(n, flow, closed, short, seed, last):
    if n <= 1:
        return "single", False
    if closed and n == 3:
        c = ["tri", "tri2"]
    elif closed and n == 4:
        c = ["ring"]
    elif n == 2:
        c = ["col", "diag", "row", "diag"] if short else ["col", "diag"]
    elif n == 3:
        c = ["col", "zig", "tri", "diag", "tri2"] + (["row"] if short else [])
    elif n == 4:
        c = ["snake", "zig", "diag", "snake"]
    elif n in (5, 6):
        c = ["snake", "zig"] if n == 5 else ["snake"]
    else:
        c = ["snake"]
    if not flow:
        c = [x for x in c if x not in ("ring", "diag")] or ["col"]
    if len(c) > 1 and last in c:
        c = [x for x in c if x != last]
    return c[seed % len(c)], bool((seed >> 4) & 1)


def _match(ref, nodes):
    ref = str(ref or "").strip().lower()
    if not ref:
        return None
    for n_ in nodes:
        if n_["id"] and n_["id"].lower() == ref:
            return n_
    for n_ in nodes:
        if n_.get("text", "").lower() == ref:
            return n_
    for n_ in nodes:
        if ref in n_.get("text", "").lower():
            return n_
    return None


def _hug(it, th, W, cw, ch, cap):
    """Ukuran kotak/teks mengikuti isinya di dalam sel (cw x ch): font terbesar yang muat (maks cap), kotak
    dikecilkan seperlunya (tapi tidak kosong melompong). Mengisi it['fs'] supaya render memakai font yang sama."""
    if it["type"] == "box":
        f, lines, lh = _fit(it["text"], th["body_font"], cw * 0.86, ch * 0.78, cap, 9)
        tw, tx_h = max(f.getlength(x) for x in lines) / SS, len(lines) * lh / SS
        w = _clamp(tw / 0.86 + 0.03 * W, 0.55 * cw, cw)
        h = _clamp(tx_h / 0.78 + 0.02 * W, 0.50 * ch, ch)
    else:
        f, lines, lh = _fit(it["text"], th["body_font"], cw * 0.96, ch * 0.9, cap, 9)
        tw, tx_h = max(f.getlength(x) for x in lines) / SS, len(lines) * lh / SS
        w = _clamp(tw / 0.96 + 0.02 * W, 0.5 * cw, cw)
        h = _clamp(tx_h / 0.9 + 0.012 * W, 0.45 * ch, ch)
    it["fs"] = getattr(f, "size", cap * SS) / float(SS)
    return w, h


OVERLAY_MAX_BLOCKS = 2        # mode hybrid: maks blok per layar (judul tidak dihitung); chart/diagram sendirian
OVERLAY_MIN_FONT = 0.035      # x lebar layar: font minimum teks chart/diagram di mode hybrid


def _paginate_overlay(spec):
    """Pecah layar yang padat menjadi beberapa layar berurutan menurut kalimat (area papan hybrid sempit)."""
    els = [dict(e) for e in spec["elements"]]
    follow = ("arrow", "highlight", "step", "photo")
    order = sorted(range(len(els)), key=lambda i: (els[i]["slide"], els[i]["sentence"], i))
    page, count, big, prev, placed = 0, 0, False, None, []
    for i in order:
        e = els[i]
        if e["type"] in follow or (e.get("in") and e["type"] in ("box", "text")):
            continue
        wide = e["type"] in ("chart", "diagram", "table", "frame")
        block = e["type"] != "title"
        if prev is not None and (e["slide"] != prev or (block and count and (big or wide or count >= OVERLAY_MAX_BLOCKS))):
            page, count, big = page + 1, 0, False
        prev = e["slide"]
        count += int(block)
        big = big or wide
        placed.append((e["sentence"], page, e.get("id")))
        e["slide"] = page
    by_id = {pid: pg for _, pg, pid in placed if pid}
    for e in els:
        if e.get("in") in by_id and e["type"] in ("box", "text"):
            e["slide"] = by_id[e["in"]]
        elif e["type"] in follow:
            e["slide"] = max([pg for sn, pg, _ in placed if sn <= e["sentence"]] or [0])
    return dict(spec, elements=els)


def layout_board(spec, W, H):
    """Spesifikasi -> daftar item (kotak piksel). Item tanpa x/y ditumpuk vertikal per layar (slide).

    Setelah posisi jadi: (1) elemen yang bertumpuk dipisahkan, (2) panah dirutekan MENGHINDARI kotak/teks lain
    (lurus bila bebas, siku-siku bila terhalang), (3) label panah diletakkan di tempat kosong."""
    th = THEMES.get(spec.get("theme"), THEMES[DEFAULT_THEME])
    sx0, sx1 = int(0.05 * W), int(0.95 * W)
    sy0, sy1 = int(0.035 * H), int(float(spec.get("_stage_ratio") or STAGE_RATIO) * H) - int(0.01 * H) - (int(STRIP_H * H) if spec.get("_strip") else 0)
    SW, SH = sx1 - sx0, sy1 - sy0
    bounds = (sx0, sy0, sx1, sy1)
    items = []
    for k, e in enumerate(spec["elements"]):
        it = dict(e, idx=k, rect=None, t0=0.0, dur=1.0, _final=None,
                  _user_size=e.get("w") is not None or e.get("h") is not None)
        items.append(it)
    frames_by_id = {i["id"]: i for i in items if i["type"] == "frame" and i.get("id")}
    for it in items:       # anak wadah (frame): elemen box/text pada layar yang sama; ditata di dalam wadah, bukan di tumpukan bebas
        pid = it.get("in")
        it["_in"] = frames_by_id.get(pid) if (pid and it["type"] in ("box", "text")) else None
        if it["_in"] is not None and it["_in"]["slide"] != it["slide"]:
            it["_in"] = None
    # tata letak otomatis untuk elemen berwujud tanpa posisi (per layar). Judul tanpa posisi: di atas bila ada elemen
    # lain di layar itu, di tengah bila sendirian. Kotak/teks alur: pola bervariasi (kolom, baris, zigzag, ular,
    # segitiga, cincin, diagonal) -> arah panah beragam; ukuran sel/font membesar bila elemen sedikit.
    crowd, last_pat = {}, None
    stage_y0 = {}            # layar (slide) -> y atas panggung elemen lain (di bawah kartu foto bila ada)
    for slide in sorted({it["slide"] for it in items}):
        phs = [i for i in items if i["slide"] == slide and i["type"] == "photo"]
        if not phs:
            continue
        for extra in phs[MAX_CARDS:]:                       # lebih dari 4 kartu per layar: sisanya diabaikan
            extra["rect"] = None
            extra["type"] = "skip"
        phs = phs[:MAX_CARDS]
        n_ph = len(phs)
        n_other = len([i for i in items if i["slide"] == slide and i["type"] not in ("arrow", "highlight", "photo", "title", "skip", "step")])
        mat = 0.0          # kartu tanpa bingkai: foto memenuhi seluruh kartu
        if n_ph == 1:
            ph = phs[0]
            frac = 0.34 if n_other <= 2 else (0.29 if n_other <= 3 else (0.24 if n_other <= 5 else 0.19))
            cols, rows, gx, gy, band = 1, 1, 0.0, 0.0, frac * H
        elif n_ph == 2:
            cols, rows, gx, gy, band = 2, 1, 0.10 * W, 0.0, 0.30 * H
        elif n_ph == 3:
            cols, rows, gx, gy, band = 3, 1, 0.07 * W, 0.0, 0.24 * H
        else:
            cols, rows, gx, gy, band = 2, 2, 0.10 * W, 0.045 * H, 0.46 * H
        cw = ((0.90 * W if n_ph > 1 else 0.90 * W) - gx * (cols - 1)) / cols
        ch = (band - gy * (rows - 1)) / rows
        bottoms = []
        for k, ph in enumerate(phs):
            r_, c_ = divmod(k, cols)
            cap_h = 0.045 * H if (ph.get("text") and n_ph == 1) else mat
            pw0, ph0 = _photo_size(ph["src"]) or (1, 1)
            asp = pw0 / float(ph0)
            in_w = min(cw - 2 * mat, (ch - mat - cap_h) * asp)
            in_w = max(in_w, 0.12 * W)
            in_h = in_w / asp
            card_w, card_h = in_w + 2 * mat, in_h + mat + cap_h
            n_in_row = min(cols, n_ph - r_ * cols)
            row_w = n_in_row * cw + (n_in_row - 1) * gx
            x_cell = (W - row_w) / 2.0 + c_ * (cw + gx)
            x0 = int(x_cell + (cw - card_w) / 2.0)
            y0 = int(sy0 + r_ * (ch + gy))
            ph["rect"] = (x0, y0, int(x0 + card_w), int(y0 + card_h))
            ph["_inner"] = (int(mat), int(mat), int(card_w - mat), int(card_h - cap_h))
            ph["fs"] = BASE_CAP["photo"] * W
            ph["ink"] = ph["rect"]
            ph["badge"] = k + 1 if n_ph > 1 else 0
            bottoms.append(ph["rect"][3])
        stage_y0[slide] = min(sy1 - 0.2 * H, max(bottoms) + 0.025 * H)
    items = [i for i in items if i["type"] != "skip"]
    for slide in sorted({it["slide"] for it in items}):
        SH_s = sy1 - stage_y0.get(slide, sy0)
        body = [it for it in items if it["slide"] == slide and it["type"] not in ("arrow", "highlight", "photo", "skip", "step") and not it.get("_in")]
        crowd[slide] = len([i for i in body if i["type"] != "title"])
        free = [it for it in body if it["x"] is None or it["y"] is None]
        if not free:
            continue
        top = 0.0
        for it in [i for i in free if i["type"] == "title"]:
            if len(body) > 1:
                h = it["h"] or _default_h(it)
                it["x"], it["y"], it["h"] = 0.5 if it["x"] is None else it["x"], h / 2.0 + 0.01, h
                top = max(top, h + 0.04)
                free.remove(it)
        if not free:
            continue
        arrows = [i for i in items if i["type"] == "arrow" and not i["pts"] and i["slide"] == slide]
        nodes = [i for i in free if i["type"] in ("box", "text")]
        links = []
        for ar in arrows:
            sa, da = _match(ar["from"], nodes), _match(ar["to"], nodes)
            if sa and da and sa is not da:
                links.append((sa, da))
        flow = bool(links)
        boost = _boost(crowd[slide])
        if nodes and len(nodes) == len(free) and len(nodes) <= 8:
            n = len(nodes)
            closed = n >= 3 and any(l[0] is nodes[-1] and l[1] is nodes[0] for l in links)
            short = all(len(i["text"].split()) <= 3 for i in nodes)
            seed = zlib.crc32(("%d|%d|%s" % (slide, n, nodes[0]["text"])).encode("utf-8")) & 0xFFFF
            pat, flip = _pick_pattern(n, flow, closed, short, seed, last_pat)
            last_pat = pat
            g = (0.105 if flow else 0.035) * W * (1.2 if th.get("soft") else 1.0)
            ya, yb = (top + 0.0) * SH_s, (1.0 - 0.02) * SH_s
            for it, (cx, cy, cw, ch) in zip(nodes, _cells(pat, n, SW, SH_s, g, ya, yb, flip)):
                it["x"], it["y"] = cx / SW, cy / SH_s
                if not it["_user_size"]:
                    it["w"], it["h"] = cw / SW, ch / SH_s
            continue
        gap = (0.10 if arrows else 0.03) * (1.2 if th.get("soft") else 1.0)   # ruang untuk panah
        hs = [it["h"] or _default_h(it) for it in free]
        room = 1.0 - top - 0.02
        total = sum(hs) + gap * (len(free) - 1)
        if total >= room:
            f = room / total if total > 0 else 1.0
            fs_ = [f] * len(free)
            gap_ = gap * f
        else:       # sedikit elemen: besarkan tinggi (maks 1.8x kotak/teks, 1.5x daftar/tabel) agar layar terisi
            f = min(1.8, (room - gap * (len(free) - 1)) / sum(hs))
            fs_ = [min(f, 1.5) if it["type"] in ("list", "table") else (min(f, 1.35) if it["type"] in ("chart", "diagram") else f) for it in free]
            used = sum(h_ * k_ for h_, k_ in zip(hs, fs_))
            gap_ = gap + (min(gap, max(0.0, (room - used - gap * (len(free) - 1)) / max(1, len(free) - 1)))
                          if len(free) > 1 else 0.0)
        total2 = sum(h_ * k_ for h_, k_ in zip(hs, fs_)) + gap_ * (len(free) - 1)
        y = top + max(0.0, (room - total2) / 2.0)
        for it, h, k in zip(free, hs, fs_):
            it["x"], it["y"], it["h"] = 0.5 if it["x"] is None else it["x"], y + h * k / 2.0, h * k
            y += h * k + gap_
    for it in items:
        if it["type"] in ("arrow", "highlight", "photo", "skip", "step") or it.get("_in"):
            continue
        sy0_s = stage_y0.get(it["slide"], sy0)
        SH_i = sy1 - sy0_s
        n_sl = crowd.get(it["slide"], 0)
        boost = (1.3 if n_sl == 0 else 1.0) if it["type"] == "title" else _boost(n_sl)
        cap = BASE_CAP[it["type"]] * W * boost * (1.45 if it.get("_big") else 1.0)
        mult = min(1.35, boost)
        w = (it["w"] or _default_w(it, mult)) * SW
        h = (it["h"] or min(0.30, _default_h(it) * mult if it["type"] in ("box", "text") else _default_h(it))) * SH_i
        if it["type"] == "frame":
            w = min(w, h * FRAME_ASPECT[it.get("kind") or "phone"])        # HP/tablet tidak boleh melebar melebihi proporsinya
        cx = sx0 + (0.5 if it["x"] is None else it["x"]) * SW
        cy = sy0_s + (0.5 if it["y"] is None else it["y"]) * SH_i
        it["fs"] = cap
        if it["type"] in ("box", "text") and not it["_user_size"]:
            w, h = _hug(it, th, W, w, h, cap)
        x0 = int(_clamp(cx - w / 2.0, sx0, sx1 - w))
        y0 = int(_clamp(cy - h / 2.0, sy0_s, sy1 - h))
        it["rect"] = (x0, y0, int(x0 + w), int(y0 + h))
        it["ink"] = _ink_rect(it, th, W)

    # isi wadah (frame): elemen box/text dengan field "in" ditata di layar wadah; anak-anaknya muncul bergantian di tempat yang sama
    for fr in [i for i in items if i["type"] == "frame" and i.get("rect")]:
        kids = sorted([i for i in items if i.get("_in") is fr], key=lambda o: (o["sentence"], o["idx"]))
        if not kids:
            continue
        ix0, iy0, ix1, iy1 = _frame_inner(fr.get("kind") or "phone", fr["rect"], W, titled=bool(fr.get("text")))
        m = 0.03 * W
        cw_, ch_ = max(0.1 * W, ix1 - ix0 - 2 * m), max(0.06 * W, iy1 - iy0 - 2 * m)
        cell_h = min(ch_, 0.40 * ch_ + 0.05 * W)
        for kd in kids:
            cap_k = BASE_CAP[kd["type"]] * W * 0.92
            kw, kh = _hug(kd, th, W, cw_, cell_h, cap_k)
            kcx, kcy = (ix0 + ix1) / 2.0, (iy0 + iy1) / 2.0
            kd["rect"] = (int(kcx - kw / 2.0), int(kcy - kh / 2.0), int(kcx + kw / 2.0), int(kcy + kh / 2.0))
            kd["ink"] = _ink_rect(kd, th, W)
            kd["_f0"] = tuple(fr["rect"])

    def find(ref, slide):
        ref = str(ref or "").strip().lower()
        if not ref:
            return None
        allp = [i for i in items if i["rect"] is not None]
        for pool in ([i for i in allp if i["slide"] == slide], allp):      # utamakan layar yang sama
            for i in pool:
                if i["id"] and i["id"].lower() == ref:
                    return i
            for i in pool:
                if i["type"] in ("box", "text", "title") and i.get("text", "").lower() == ref:
                    return i
            for i in pool:
                if i["type"] in ("box", "text", "title") and ref in i.get("text", "").lower():
                    return i
        return None

    def find_part(ref, slide):
        """Cari teks di dalam tabel (sel) atau daftar (butir): kembalikan (elemen, (jenis, baris))."""
        ref = str(ref or "").strip().lower()
        if not ref:
            return None, None
        allp = [i for i in items if i["rect"] is not None]
        for pool in ([i for i in allp if i["slide"] == slide], allp):
            for i in pool:
                if i["type"] == "table":
                    grid = ([i["cols"]] if i["cols"] else []) + list(i["rows"])
                    for r, row in enumerate(grid):
                        if any(c and (ref == c.lower() or ref in c.lower()) for c in row):
                            return i, ("table", r, len(grid))
                elif i["type"] == "list":
                    for r, text in enumerate(i["items"]):
                        if ref == text.lower() or ref in text.lower():
                            return i, ("list", r, len(i["items"]))
                elif i["type"] in ("chart", "diagram"):
                    labs = [str(x or "").lower() for x in board_charts.part_labels(i)]
                    for r, text in enumerate(labs):
                        if text and (ref == text or ref in text):
                            return i, ("part", r, len(labs))
        return None, None

    # 1) tentukan ujung panah/sorotan (satu layar, muncul sesudah elemen yang dituju)
    links, arrow_slides = set(), set()
    for it in items:
        if it["type"] == "arrow" and not it["pts"]:
            s, d = find(it["from"], it["slide"]), find(it["to"], it["slide"])
            if not s or not d or s is d or s["slide"] != d["slide"]:
                it["_skip"] = True
                continue
            it["_s"], it["_d"] = s, d
            it["slide"] = s["slide"]
            it["sentence"] = max(it["sentence"], s["sentence"], d["sentence"])
            links.add(frozenset((s["idx"], d["idx"])))
            arrow_slides.add(s["slide"])
        elif it["type"] == "arrow":
            arrow_slides.add(it["slide"])
        elif it["type"] == "highlight":
            tg = find(it["target"], it["slide"])
            it["_row"] = None
            if not tg:
                tg, it["_row"] = find_part(it["target"], it["slide"])      # isi sel tabel / butir daftar
            if not tg:
                it["_skip"] = True
                continue
            it["_t"] = tg
            it["sentence"] = max(it["sentence"], tg["sentence"])

    # 2) pisahkan elemen yang bertumpuk
    _separate(items, th, W, bounds, links, arrow_slides)

    # isi wadah ikut bergeser bila wadahnya digeser pemisahan
    for kd in items:
        fr_ = kd.get("_in")
        if fr_ is not None and kd.get("rect") is not None and kd.get("_f0") is not None and fr_.get("rect"):
            dx_, dy_ = fr_["rect"][0] - kd["_f0"][0], fr_["rect"][1] - kd["_f0"][1]
            if dx_ or dy_:
                for k_ in ("rect", "ink"):
                    q_ = kd[k_]
                    kd[k_] = (q_[0] + dx_, q_[1] + dy_, q_[2] + dx_, q_[3] + dy_)
                kd["_f0"] = tuple(fr_["rect"])

    # badge langkah: lingkaran bernomor menempel di sudut kiri atas elemen tujuannya (sisi kiri papan); nomor urut lintas layar
    steps = sorted([i for i in items if i["type"] == "step"], key=lambda o: (o["slide"], o["sentence"], o["idx"]))
    for n_, st in enumerate(steps):
        r_ = int(0.036 * W)
        pool = [i for i in items if i["slide"] == st["slide"] and i.get("rect") is not None and i["type"] in BODY_KINDS and not i.get("_in")]
        ref = str(st.get("target") or "").strip().lower()
        tg = None
        if ref:
            tg = next((i for i in pool if i.get("id") and i["id"].lower() == ref), None) \
                or next((i for i in pool if ref in str(i.get("text") or "").lower()), None)
        if tg is None:
            same = [i for i in pool if i["sentence"] == st["sentence"]]
            earlier = [i for i in pool if i["sentence"] <= st["sentence"]]
            tg = same[0] if same else (earlier[-1] if earlier else (pool[0] if pool else None))
        if tg is not None:
            st["sentence"] = max(st["sentence"], tg["sentence"])            # badge tidak muncul sebelum elemen tujuannya
            cx_, cy_ = tg["rect"][0] + 0.1 * r_, tg["rect"][1] + 0.1 * r_
        else:
            cx_, cy_ = sx0 + r_, sy0 + r_
        cx_, cy_ = max(cx_, r_ + 0.012 * W), max(cy_, r_ + 0.012 * W)
        st["_num"] = _txt(st.get("text"), 4) or str(n_ + 1)
        st["rect"] = (int(cx_ - r_), int(cy_ - r_), int(cx_ + r_), int(cy_ + r_))
        st["ink"] = st["rect"]
        st["_tg"] = tg

    # 3) rutekan panah, letakkan label, bentuk sorotan
    keep, labels, raw_by_slide = [], {}, {}
    canvas = (0, 0, W, H)
    for it in items:
        if it.get("_skip"):
            continue
        if it["type"] == "arrow":
            if it["pts"]:
                a = (sx0 + it["pts"][0] * SW, sy0 + it["pts"][1] * SH)
                b = (sx0 + it["pts"][2] * SW, sy0 + it["pts"][3] * SH)
                path = [a, b]
                others = []
            else:
                s, d = it["_s"], it["_d"]
                gap = 0.014 * W
                others = [o for o in items if o["rect"] is not None and o["slide"] == it["slide"]
                          and o["type"] not in ("arrow", "highlight")]
                sr, dr = s["ink"], d["ink"]
                sc, dc = ((sr[0] + sr[2]) / 2.0, (sr[1] + sr[3]) / 2.0), ((dr[0] + dr[2]) / 2.0, (dr[1] + dr[3]) / 2.0)
                a, b = _edge_point(sr, dc, gap), _edge_point(dr, sc, gap)
                mid = [_inflate(o["ink"], 0.010 * W) for o in others if o is not s and o is not d]
                path = [a, b]
                used_paths = raw_by_slide.setdefault(it["slide"], [])
                if _path_hits(path, mid) or math.dist(a, b) < 0.02 * W:
                    best = None
                    for m in (0.018, 0.010, 0.004):
                        blocks = [_inflate(o["ink"], m * W) for o in others if o is not s and o is not d]
                        blocks += [_inflate(s["ink"], gap * 0.5), _inflate(d["ink"], gap * 0.5)]
                        best = _route_orth(sr, dr, blocks, gap, W, bounds, used_paths)
                        if best:
                            break
                    if best:
                        path = best
            raw_by_slide.setdefault(it["slide"], []).append(path)
            it["path"] = _round_poly(path, 0.03 * W) if len(path) > 2 else path
            it["tip_dir"] = (path[-1][0] - path[-2][0], path[-1][1] - path[-2][1])
            xs_ = [p[0] for p in it["path"]]
            ys_ = [p[1] for p in it["path"]]
            box = [min(xs_), min(ys_), max(xs_), max(ys_)]
            if it.get("label"):
                fnt = _font(th["body_font"], int(0.036 * W * SS))
                tw = fnt.getlength(it["label"]) / SS + 2 * 0.012 * W
                lh = 0.036 * W * 1.25 + 2 * 0.012 * W
                obst = [o["ink"] for o in others] if others else []
                spot = _label_spot(path, tw, lh, obst, list(labels.values()), canvas, W)
                if spot:
                    it["label_xy"] = spot[0]
                    labels[it["idx"]] = spot[1]
                    box = [min(box[0], spot[1][0]), min(box[1], spot[1][1]), max(box[2], spot[1][2]), max(box[3], spot[1][3])]
            pad = 0.03 * W
            it["rect"] = (int(box[0] - pad), int(box[1] - pad), int(box[2] + pad), int(box[3] + pad))
        elif it["type"] == "highlight":
            tg = it["_t"]
            m = 0.045 * W
            row = it.get("_row")
            if row and row[0] == "part":      # satu batang / irisan / kotak di dalam grafik atau diagram
                rr = board_charts.slot_rect(tg, th, W, row[1])
                b0 = tg["rect"]
                r = (b0[0] + rr[0], b0[1] + rr[1], b0[0] + rr[2], b0[1] + rr[3]) if rr else b0
                it["shape"] = it["shape"] or "rect"
            elif row:      # satu baris tabel / satu butir daftar
                base = tg["ink"] if row[0] == "list" else tg["rect"]
                rh = (base[3] - base[1]) / float(row[2])
                r = (base[0], int(base[1] + row[1] * rh), base[2], int(base[1] + (row[1] + 1) * rh))
                it["shape"] = it["shape"] or ("mark" if row[0] == "table" else "underline")
            else:
                r = tg["ink"] if tg["type"] in ("text", "title", "list") else tg["rect"]
                it["shape"] = it["shape"] or ("underline" if tg["type"] in ("text", "title", "list") else "rect")
            it["trect"] = r
            it["rect"] = (int(r[0] - m), int(r[1] - m), int(r[2] + m), int(r[3] + m))
            it["slide"] = tg["slide"]
        keep.append(it)
    return keep, bounds


# ---------------------------------------------------------------- gambar elemen
def _item_color(it, th, key="color", default="blue"):
    c = COLORS.get(it.get(key) or default, COLORS[default])
    return _mix(c, (255, 255, 255), 0.18) if not th["light"] else _mix(c, (0, 0, 0), 0.08)


def _fill_color(c, th):
    return _mix(th["bg"], c, 0.30) if not th["light"] else _mix((255, 255, 255), c, 0.16)


def _layers(w, h):
    return [Image.new("RGBA", (w, h), (0, 0, 0, 0)) for _ in range(3)]


def _lw(W):
    return max(2, int(round(0.0055 * W))) * SS


def _stroke(layer, draw, seg, col, width, tip=False):
    """Garis tebal berujung bulat (pycairo); tip=True menambah titik 'pena' menyala di ujung saat digambar. Cadangan: Pillow."""
    if vec.OK:
        try:
            vec.stroke(layer, seg, tuple(col) + (255,), width)
            if tip:
                vec.glow_dot(layer, seg[-1], tuple(col), width * 2.4)
            return
        except Exception:       # noqa: BLE001  cairo gagal -> jalur Pillow di bawah
            pass
    draw.line(seg, fill=tuple(col) + (255,), width=width, joint="curve")


def _rrect_fill(layer, draw, box, radius, col):
    """Isi kotak membulat; pycairo memberi gradien halus. Cadangan: Pillow (warna rata)."""
    if vec.OK:
        try:
            vec.rrect(layer, box, radius, tuple(col) + (255,), shade=0.07)
            return
        except Exception:       # noqa: BLE001
            pass
    draw.rounded_rectangle(box, radius=radius, fill=tuple(col) + (255,))


def _poly(layer, draw, pts, col, soften=0.0):
    """Segi banyak terisi dengan sudut sedikit membulat (pycairo); cadangan: Pillow."""
    if vec.OK:
        try:
            vec.polygon(layer, pts, tuple(col) + (255,), soften)
            return
        except Exception:       # noqa: BLE001
            pass
    draw.polygon(pts, fill=tuple(col) + (255,))


def _typed(d, lines, font, lh, xs, y0, fill, prog, fx=None, accent=None):
    if fx is not None:        # efek teks: typewriter + kursor, counter angka, kata demi kata, fade, dll (board_fx)
        board_fx.draw_text(d, lines, font, lh, xs, y0, fill, prog, fx, accent=accent)
        return
    total = sum(len(x) for x in lines)
    n = int(round(_clamp(prog) * total))
    y = y0
    for ln, x in zip(lines, xs):
        if n <= 0:
            break
        d.text((x, y), ln[:n], font=font, fill=fill + (255,))
        n -= len(ln)
        y += lh


def _outline_col(th):
    """Warna garis tepi gelap tema datar (cadangan: warna tinta)."""
    return tuple(th.get("outline") or th["ink"])


def _flat_lw(W, th=None):
    """Tebal garis tepi tema datar (satuan supersampled): tebal, khas gaya kartu datar; tema halus: garis tipis."""
    if th and th.get("soft"):
        return max(2, int(round(0.0035 * W))) * SS
    return max(3, int(round(0.0075 * W))) * SS


def _flat_card(dfl, dln, w, h, o, p, th, W, fill=(255, 252, 244)):
    """Kartu datar (isi krem putih, garis tepi tebal gelap, sudut membulat) di belakang isi elemen. Garis tepi digambar bertahap
    menurut progres p. Mengembalikan (w, h, o) area isi yang diinset, supaya isi tidak menempel ke garis tepi."""
    soft = bool(th.get("soft"))
    r = min((0.05 if soft else 0.035) * W, h * (0.16 if soft else 0.12), w * (0.16 if soft else 0.12))
    ins = (0.03 if soft else 0.022) * W
    dfl.rounded_rectangle((o, o, o + w * SS, o + h * SS), radius=r * SS, fill=tuple(fill) + (255,))
    pts = [(o + a * SS, o + b * SS) for a, b in _rrect_pts(0, 0, w, h, r)]
    seg, _tot = partial_path(pts, _clamp(p / 0.45), closed=True)
    if len(seg) >= 2:
        dln.line(seg, fill=_outline_col(th) + (255,), width=_flat_lw(W, th), joint="curve")
    return w - 2 * ins, h - 2 * ins, o + ins * SS


def render_item(it, p, th, W):
    """Sprite RGBA satu elemen pada progres animasi p (0-1; >= 1 = jadi). Ukuran = kotak elemen + pad."""
    pad = it["pad"]
    x0, y0, x1, y1 = it["rect"]
    w, h = x1 - x0, y1 - y0
    ow, oh = w, h                                                  # ukuran asli sprite (w, h bisa diinset oleh kartu datar)
    fl, ln, tx = _layers((w + 2 * pad) * SS, (h + 2 * pad) * SS)   # fill, line, text
    dfl, dln, dtx = ImageDraw.Draw(fl), ImageDraw.Draw(ln), ImageDraw.Draw(tx)
    o = pad * SS
    t = it["type"]
    ink = th["ink"]
    lw = _lw(W)
    af = 1.0

    def T(v):
        return o + v * SS

    if t == "box":
        flat = bool(th.get("flat"))
        col = _flat_color(it, th) if flat else _item_color(it, th)
        ink = _flat_ink(col) if flat else ink
        r = min(h * 0.22, w * 0.12) if not flat else min(h * 0.26, w * 0.14)
        pts = [(T(a), T(b)) for a, b in _rrect_pts(0, 0, w, h, r)]
        ps, pf, pt = _clamp(p / 0.5), _clamp((p - 0.3) / 0.4), _clamp((p - 0.5) / 0.5)
        if flat:                                                  # kartu datar: warna pekat rata + garis tepi tebal gelap
            dfl.rounded_rectangle((T(0), T(0), T(w), T(h)), radius=r * SS, fill=tuple(col) + (255,))
        else:
            _rrect_fill(fl, dfl, (T(0), T(0), T(w), T(h)), r * SS, _fill_color(col, th))
        seg, _tot = partial_path(pts, ps, closed=True)
        if len(seg) >= 2:
            if flat:
                dln.line(seg, fill=_outline_col(th) + (255,), width=_flat_lw(W, th), joint="curve")
            else:
                _stroke(ln, dln, seg, col, lw, tip=0.0 < ps < 1.0)
        tcx, tcy, tw_, th_ = w / 2.0, h / 2.0, w * 0.86, h * 0.78
        ico = it.get("icon")
        if board_icons.usable(ico):
            if h > w * 0.95:                                  # kotak tinggi: ikon di atas, teks di bawah
                isz = min(h * 0.46, w * 0.62)
                board_icons.paste(fl, ico, T(w / 2.0), T(h * 0.07 + isz / 2.0), int(isz * SS))
                tcy, th_ = h * 0.07 + isz + (h * 0.93 - isz - h * 0.07) / 2.0, (h * 0.86 - isz - h * 0.07)
            else:                                             # ikon di kiri, teks di sisanya
                isz = min(h * 0.68, w * 0.30)
                board_icons.paste(fl, ico, T(w * 0.05 + isz / 2.0), T(h / 2.0), int(isz * SS))
                x_a = w * 0.05 + isz + w * 0.03
                tcx, tw_ = (x_a + w * 0.96) / 2.0, (w * 0.96 - x_a) * 0.96
        fl = _alpha(fl, pf)
        font, lines, lh = _fit(it["text"], th["body_font"], tw_, th_, _hi(it, W), 9)
        y = T(tcy) - len(lines) * lh / 2.0
        xs = [T(tcx) - font.getlength(x) / 2.0 for x in lines]
        _typed(dtx, lines, font, lh, xs, y, ink, pt, it.get("fx_eff"), th["accent"])
    elif t == "photo":
        ix0, iy0, ix1, iy1 = it["_inner"]
        try:                                                                                        # tanpa bingkai / bayangan: foto penuh di kartu
            pix = _photo_pix(it["src"], (ix1 - ix0) * SS, (iy1 - iy0) * SS)
            fl.paste(pix, (int(T(ix0)), int(T(iy0))))
        except Exception:       # noqa: BLE001  foto tak terbaca -> kartu kosong
            pass
        if th.get("flat"):          # tema datar: garis tepi tebal gelap mengelilingi kartu foto
            dln.rounded_rectangle((T(0), T(0), T(w), T(h)), radius=int(0.02 * W * SS), outline=_outline_col(th) + (255,), width=_flat_lw(W, th))
        pf = _clamp(p / 0.4)
        if it.get("badge"):          # nomor urut kartu (alur 1 -> 2 -> 3)
            br = max(11, int(0.032 * W))
            bcx, bcy = ix0 + br * 1.15, iy0 + br * 1.15      # badge di dalam foto
            dfl.ellipse((T(bcx - br), T(bcy - br), T(bcx + br), T(bcy + br)), fill=tuple(th["accent"]) + (255,))
            bf = _font(th["title_font"], int(br * 1.25 * SS))
            lab = str(it["badge"])
            dtx.text((T(bcx) - bf.getlength(lab) / 2.0, T(bcy) - br * 0.78 * SS), lab, font=bf, fill=(255, 255, 255, 255))
        if it.get("text"):
            capw, caph = w * 0.9, (h - iy1) * 0.82
            font, lines, lh = _fit(it["text"], th["body_font"], capw, caph, _hi(it, W), 9)
            yy = T(iy1 + (h - iy1) / 2.0) - len(lines) * lh / 2.0
            xs = [T(w / 2.0) - font.getlength(x) / 2.0 for x in lines]
            _typed(dtx, lines, font, lh, xs, yy, ink, _clamp((p - 0.4) / 0.6), it.get("fx_eff"), th["accent"])
        fl = _alpha(fl, pf)
        ln = _alpha(ln, pf)
    elif t == "title" and th.get("flat"):              # tema datar: judul berbentuk pil berwarna, garis tepi tebal gelap
        font, lines, lh = _fit(it["text"], th["title_font"], w * 0.84, h * 0.70, _hi(it, W), 12)
        tw_t = max(font.getlength(x) for x in lines) / SS
        pw, ph_ = min(w, tw_t + 0.08 * W), min(h, len(lines) * lh / SS + 0.03 * W)
        px0, py0 = (w - pw) / 2.0, (h - ph_) / 2.0
        col = FLAT.get(it.get("color")) or tuple(th["pill"])
        pts = [(T(a), T(b)) for a, b in _rrect_pts(px0, py0, px0 + pw, py0 + ph_, ph_ / 2.0)]
        ps, pf, pt = _clamp(p / 0.5), _clamp((p - 0.25) / 0.35), _clamp((p - 0.5) / 0.5)
        dfl.rounded_rectangle((T(px0), T(py0), T(px0 + pw), T(py0 + ph_)), radius=ph_ / 2.0 * SS, fill=tuple(col) + (255,))
        fl = _alpha(fl, pf)
        seg, _tot = partial_path(pts, ps, closed=True)
        if len(seg) >= 2:
            dln.line(seg, fill=_outline_col(th) + (255,), width=_flat_lw(W, th), joint="curve")
        y = T(h / 2.0) - len(lines) * lh / 2.0
        xs = [T(w / 2.0) - font.getlength(x) / 2.0 for x in lines]
        _typed(dtx, lines, font, lh, xs, y, _flat_ink(col), pt, it.get("fx_eff"), th["accent"])
    elif t == "title":
        font, lines, lh = _fit(it["text"], th["title_font"], w * 0.96, h * 0.82, _hi(it, W), 12)
        y = T(h / 2.0) - len(lines) * lh / 2.0 - 0.01 * h * SS
        xs = [T(w / 2.0) - font.getlength(x) / 2.0 for x in lines]
        _typed(dtx, lines, font, lh, xs, y, ink, _clamp(p / 0.7), it.get("fx_eff"), th["accent"])
        pu = _clamp((p - 0.6) / 0.4)
        if pu > 0:
            yl = min(T(h), y + len(lines) * lh + 0.03 * h * SS)
            half = min(max(font.getlength(x) for x in lines), w * 0.9 * SS) / 2.0
            seg, _tot = partial_path([(T(w / 2.0) - half, yl), (T(w / 2.0) + half, yl)], pu)
            if len(seg) >= 2:
                dln.line(seg, fill=th["accent"] + (255,), width=lw, joint="curve")
    elif t == "text":
        font, lines, lh = _fit(it["text"], th["body_font"], w * 0.96, h * 0.9, _hi(it, W), 9)
        y = T(h / 2.0) - len(lines) * lh / 2.0
        xs = [T(w / 2.0) - font.getlength(x) / 2.0 for x in lines]
        _typed(dtx, lines, font, lh, xs, y, ink, _clamp(p / 0.9), it.get("fx_eff"), th["accent"])
    elif t == "list":
        if th.get("flat"):
            w, h, o = _flat_card(dfl, dln, w, h, o, p, th, W)
        n = len(it["items"])
        icons = it.get("icons")
        isz = min(h / n * 0.82, 0.075 * W) if icons else 0.0
        tx0 = (0.02 * W + isz + 0.018 * W) if icons else 0.05 * W
        font, _l, lh = _fit(max(it["items"], key=len), th["body_font"], w * 0.9 - tx0, h / (n * 1.2), _hi(it, W), 9)
        row_h = h * SS / n
        bullet = th["accent"]
        for i, text in enumerate(it["items"]):
            pi = _clamp(p * n - i)
            if pi <= 0:
                break
            lines = _wrap(text, font, (w * 0.9 - tx0) * SS) or [text]
            lines = lines[:2]
            ty = o + i * row_h + row_h / 2.0 - len(lines) * lh / 2.0
            r = 0.008 * W * SS
            if icons and board_icons.usable(icons[i]):
                board_icons.paste(fl, icons[i], T(0.02 * W + isz / 2.0), o + i * row_h + row_h / 2.0, int(isz * SS), _clamp(pi * 3))
            else:
                dfl.ellipse((T(0.01 * W) - r, o + i * row_h + row_h / 2.0 - r, T(0.01 * W) + r, o + i * row_h + row_h / 2.0 + r),
                            fill=bullet + (int(255 * _clamp(pi * 3)),))
            _typed(dtx, lines, font, lh, [T(tx0)] * len(lines), ty, ink, pi, it.get("fx_eff"), th["accent"])
    elif t == "table":
        cols, rows = it["cols"], it["rows"]
        ncol = max(len(cols), max((len(r) for r in rows), default=0)) or 1
        grid = ([cols + [""] * (ncol - len(cols))] if cols else []) + [r + [""] * (ncol - len(r)) for r in rows]
        nr = len(grid)
        rh = h / nr
        t_icons = it.get("icons")
        t_isz = min(rh * 0.74, 0.07 * W) if t_icons else 0.0
        size = int(min(_hi(it, W), rh * 0.62))
        while True:
            font = _font(th["body_font"], max(8, size) * SS)
            need = [max(font.getlength("OK" if board_charts.parse_mark(grid[r][c])[0] is not None and not board_charts.parse_mark(grid[r][c])[1]
                                       else grid[r][c]) / SS for r in range(nr)) + 0.04 * W for c in range(ncol)]
            if t_icons:
                need[0] += t_isz + 0.012 * W
            if sum(need) <= w or size <= 9:
                break
            size -= 1
        extra = max(0.0, w - sum(need))
        cw = [n_ + extra * n_ / sum(need) for n_ in need]
        if sum(cw) > w:
            cw = [c * w / sum(cw) for c in cw]
        xe = [0.0]
        for c in cw:
            xe.append(xe[-1] + c)
        col = _item_color(it, th, default="blue") if not th.get("flat") else tuple(th["pill"])
        ps, pf = _clamp(p / 0.35), _clamp((p - 0.25) / 0.3)
        if th.get("flat"):                       # kartu datar: isi putih krem, kepala kuning, garis tepi tebal gelap
            dfl.rectangle((T(0), T(0), T(w), T(h)), fill=(255, 252, 244, 255))
        if cols:
            dfl.rectangle((T(0), T(0), T(w), T(rh)), fill=(col if th.get("flat") else _fill_color(col, th)) + (255,))
            fl = _alpha(fl, pf)
        line_c = th["ink"] if th["light"] else _mix(th["ink"], th["bg"], 0.35)
        blw = lw
        if th.get("flat"):
            line_c, blw = _outline_col(th), _flat_lw(W, th)
        border = [(T(0), T(0)), (T(w), T(0)), (T(w), T(h)), (T(0), T(h))]
        seg, _tot = partial_path(border, ps, closed=True)
        if len(seg) >= 2:
            dln.line(seg, fill=line_c + (255,), width=blw, joint="curve")
        fin = _clamp((ps - 0.5) * 2.0)
        if fin > 0:
            for r in range(1, nr):
                dln.line([(T(0), T(r * rh)), (T(w * fin), T(r * rh))], fill=line_c + (200,), width=max(1, lw // 2))
            for c in range(1, ncol):
                dln.line([(T(xe[c]), T(0)), (T(xe[c]), T(h * fin))], fill=line_c + (200,), width=max(1, lw // 2))
        lh = int(size * SS * 1.2)
        for r in range(nr):
            start = 0.35 + 0.65 * r / nr
            _fxe = it.get("fx_eff")
            a = _clamp((p - start) / (0.30 if _fxe and _fxe.get("counter") and any(board_fx.has_countable(x) for x in grid[r]) else 0.12))
            if a <= 0:
                continue
            for c in range(ncol):
                s = grid[r][c]
                cx = T((xe[c] + xe[c + 1]) / 2.0)
                if c == 0 and t_icons:
                    ri = r - (1 if cols else 0)
                    ik = t_icons[ri] if 0 <= ri < len(t_icons) else None
                    x_a = xe[0] + 0.012 * W
                    if board_icons.usable(ik):
                        board_icons.paste(fl, ik, T(x_a + t_isz / 2.0), T(r * rh + rh / 2.0), int(t_isz * SS), a)
                    cx = T((x_a + t_isz + xe[1]) / 2.0)
                _fa = (_fxe or {}).get("anim", "fade")
                _mk, _mt = board_charts.parse_mark(s)
                if _mk is not None and not _mt:                                   # sel berisi hanya centang / silang: digambar vektor
                    _rr = min(rh * 0.30, 0.032 * W)
                    _cy = T(r * rh + rh / 2.0)
                    _col = (board_charts.MARK_OK if _mk else board_charts.MARK_NO)
                    _ea = _clamp(a * 2.5)
                    dln.ellipse((cx - T(_rr), _cy - T(_rr), cx + T(_rr), _cy + T(_rr)), fill=_col + (int(240 * _ea),))      # di layer garis (dfl bisa basi setelah _alpha)
                    _mlw = max(2, int(T(_rr) * 0.30))
                    if _mk:
                        dln.line([(cx - T(_rr) * 0.46, _cy + T(_rr) * 0.02), (cx - T(_rr) * 0.12, _cy + T(_rr) * 0.36),
                                  (cx + T(_rr) * 0.52, _cy - T(_rr) * 0.34)], fill=(255, 255, 255, int(255 * _ea)), width=_mlw, joint="curve")
                    else:
                        dln.line([(cx - T(_rr) * 0.34, _cy - T(_rr) * 0.34), (cx + T(_rr) * 0.34, _cy + T(_rr) * 0.34)],
                                 fill=(255, 255, 255, int(255 * _ea)), width=_mlw)
                        dln.line([(cx - T(_rr) * 0.34, _cy + T(_rr) * 0.34), (cx + T(_rr) * 0.34, _cy - T(_rr) * 0.34)],
                                 fill=(255, 255, 255, int(255 * _ea)), width=_mlw)
                    continue
                if _fxe and _fxe.get("counter") and board_fx.has_countable(s):     # angka di sel tabel berhitung naik
                    shown, _sx = board_fx.count_string(s, a), cx - font.getlength(s) / 2.0
                    dtx.text((_sx + font.getlength(s) - font.getlength(shown), T(r * rh + rh / 2.0) - lh / 2.0), shown, font=font,
                             fill=th["ink"] + (int(255 * _clamp(a * 3)),))
                elif _fa == "type":                                              # sel diketik huruf demi huruf
                    k = int(round(a * len(s)))
                    dtx.text((cx - font.getlength(s) / 2.0, T(r * rh + rh / 2.0) - lh / 2.0), s[:k], font=font, fill=th["ink"] + (255,))
                elif _fa == "none":
                    dtx.text((cx - font.getlength(s) / 2.0, T(r * rh + rh / 2.0) - lh / 2.0), s, font=font, fill=th["ink"] + (255,))
                else:
                    dtx.text((cx - font.getlength(s) / 2.0, T(r * rh + rh / 2.0) - lh / 2.0), s, font=font,
                             fill=th["ink"] + (int(255 * a),))
    elif t in ("chart", "diagram"):
        if th.get("flat"):
            w, h, o = _flat_card(dfl, dln, w, h, o, p, th, W)
        fl, ln, tx = board_charts.draw(it, p, th, W, w, h, o, (fl, ln, tx))
    elif t == "frame":
        kind = it.get("kind") or "phone"
        flat = bool(th.get("flat"))
        dark_chrome = (24, 26, 34) if not flat else _outline_col(th)
        screen = (255, 252, 244) if th["light"] else _mix(th["bg"], (255, 255, 255), 0.10)
        ps, pf = _clamp(p / 0.55), _clamp((p - 0.2) / 0.4)
        lwf = _flat_lw(W, th) if flat else lw
        if kind in ("phone", "tablet"):
            rad = (0.11 if kind == "phone" else 0.05) * min(w, h)
            outer = _rrect_pts(0, 0, w, h, rad)
            dfl.rounded_rectangle((T(0), T(0), T(w), T(h)), radius=rad * SS, fill=tuple(dark_chrome) + (255,))
            ix0, iy0, ix1, iy1 = _frame_inner(kind, (0, 0, w, h), W)
            dfl.rounded_rectangle((T(ix0), T(iy0), T(ix1), T(iy1)), radius=rad * 0.55 * SS, fill=tuple(screen) + (255,))
            if kind == "phone":
                nw = (ix1 - ix0) * 0.28
                dfl.rounded_rectangle((T(w / 2 - nw / 2), T(iy0 + 0.006 * W), T(w / 2 + nw / 2), T(iy0 + 0.020 * W)), radius=0.007 * W * SS, fill=tuple(dark_chrome) + (255,))
                dfl.rounded_rectangle((T(w / 2 - nw / 2), T(iy1 - 0.016 * W), T(w / 2 + nw / 2), T(iy1 - 0.010 * W)), radius=0.003 * W * SS, fill=tuple(_mix(dark_chrome, (120, 120, 130), 0.5)) + (255,))
            else:
                cr = 0.006 * W
                dfl.ellipse((T(w / 2 - cr), T((iy0) / 2 - cr), T(w / 2 + cr), T((iy0) / 2 + cr)), fill=(90, 94, 106, 255))
        else:
            rad = 0.03 * W
            outer = _rrect_pts(0, 0, w, h, rad)
            dfl.rounded_rectangle((T(0), T(0), T(w), T(h)), radius=rad * SS, fill=tuple(screen) + (255,))
            titled = kind == "window" or bool(it.get("text"))
            bar_h = 0.062 * W if kind == "window" else 0.040 * W
            if titled:
                bar_col = tuple(th["pill"]) if flat else _mix(th["bg"], th["ink"], 0.12 if th["light"] else 0.22)
                dfl.rounded_rectangle((T(0), T(0), T(w), T(bar_h + rad)), radius=rad * SS, fill=bar_col + (255,))
                dfl.rectangle((T(0), T(bar_h), T(w), T(bar_h + rad)), fill=tuple(screen) + (255,))
                if kind == "window":
                    for k_, c_ in enumerate(((236, 96, 88), (246, 190, 60), (96, 196, 84))):
                        dr = 0.0095 * W
                        dfl.ellipse((T(0.026 * W + k_ * 0.030 * W - dr), T(bar_h / 2 - dr), T(0.026 * W + k_ * 0.030 * W + dr), T(bar_h / 2 + dr)), fill=c_ + (255,))
                if it.get("text"):
                    tfont = _font(th["body_font"], int(min(bar_h * 0.5, 0.034 * W) * SS))
                    ttx = it["text"]
                    dtx.text((T(w / 2) - tfont.getlength(ttx) / 2.0, T(bar_h / 2) - tfont.size * 0.62), ttx, font=tfont,
                             fill=(_flat_ink(bar_col) if flat else th["ink"]) + (255,))
        seg, _tot = partial_path([(T(a), T(b)) for a, b in outer], ps, closed=True)
        if len(seg) >= 2:
            dln.line(seg, fill=(_outline_col(th) if flat else tuple(_mix(dark_chrome, (255, 255, 255), 0.15))) + (255,), width=lwf, joint="curve")
        fl = _alpha(fl, pf)
    elif t == "step":
        flat = bool(th.get("flat"))
        r_ = w / 2.0
        col = tuple(th["badge"]) if flat and th.get("badge") else tuple(th["accent"])
        pf, pt = _clamp(p / 0.4), _clamp((p - 0.3) / 0.5)
        dfl.ellipse((T(0), T(0), T(w), T(h)), fill=col + (255,))
        dln.ellipse((T(0), T(0), T(w), T(h)), outline=(_outline_col(th) if flat else tuple(th["ink"])) + (255,),
                    width=_flat_lw(W, th) if flat else lw)
        lab = str(it.get("_num") or "1")
        sf = _font(th["title_font"], int(r_ * (1.15 if len(lab) < 2 else 0.95) * SS))
        dtx.text((T(r_) - sf.getlength(lab) / 2.0, T(r_) - sf.size * 0.62), lab, font=sf, fill=(255, 255, 255, int(255 * pt)))
        fl = _alpha(fl, pf)
    elif t == "arrow":
        pts = [(px - x0, py - y0) for px, py in it["path"]]
        col = _item_color(it, th, default="orange") if it.get("color") else th["accent"]
        hs0 = 0.038 * W
        tdx, tdy = it["tip_dir"]
        ang = math.atan2(tdy, tdx)
        line_pts = _trim_end(pts, hs0 * 0.7)
        pl = _clamp(p / 0.8)
        seg, _tot = partial_path([(T(a_), T(b_)) for a_, b_ in line_pts], pl)
        if len(seg) >= 2:
            _stroke(ln, dln, seg, col, lw + SS, tip=0.0 < pl < 1.0)
            dln.ellipse((seg[0][0] - (lw + SS) / 2.0, seg[0][1] - (lw + SS) / 2.0,
                         seg[0][0] + (lw + SS) / 2.0, seg[0][1] + (lw + SS) / 2.0), fill=col + (255,))
        if p >= 0.75:
            hs = hs0 * SS * _clamp((p - 0.75) / 0.12)
            tip = (T(pts[-1][0]), T(pts[-1][1]))
            hp = [tip, (tip[0] - hs * math.cos(ang - 0.45), tip[1] - hs * math.sin(ang - 0.45)),
                  (tip[0] - hs * math.cos(ang + 0.45), tip[1] - hs * math.sin(ang + 0.45))]
            _poly(ln, dln, hp, col, soften=SS * 1.5)
        if it.get("label") and p > 0.6 and it.get("label_xy"):
            font = _font(th["body_font"], int(0.036 * W * SS))
            mx, my = T(it["label_xy"][0] - x0), T(it["label_xy"][1] - y0)
            tw = font.getlength(it["label"])
            ph = 0.012 * W * SS
            fh = 0.036 * W * SS
            dtx.rounded_rectangle((mx - tw / 2 - ph, my - fh / 2 - ph * 0.8, mx + tw / 2 + ph, my + fh / 2 + ph * 0.8),
                                  radius=ph, fill=th["bg"] + (245,), outline=col + (255,), width=max(1, SS))
            dtx.text((mx - tw / 2, my - fh / 2 - fh * 0.12), it["label"], font=font, fill=col + (255,))
    elif t == "highlight":
        tr = it["trect"]
        lx0, ly0, lx1, ly1 = tr[0] - x0, tr[1] - y0, tr[2] - x0, tr[3] - y0
        col = th["accent"]
        m = 0.012 * W
        shape = it["shape"]
        if shape == "circle":
            cx, cy = (lx0 + lx1) / 2.0, (ly0 + ly1) / 2.0
            rx, ry = (lx1 - lx0) / 2.0 * 1.12 + m, (ly1 - ly0) / 2.0 * 1.25 + m
            pts = [(T(cx + rx * math.cos(math.radians(-150 + 395 * i / 60.0))),
                    T(cy + ry * math.sin(math.radians(-150 + 395 * i / 60.0)))) for i in range(61)]
            seg, _tot = partial_path(pts, _clamp(p))
        elif shape == "underline":
            pts = [(T(lx0), T(ly1 + m * 0.6)), (T(lx1), T(ly1 + m * 0.6))]
            seg, _tot = partial_path(pts, _clamp(p))
        elif shape == "rect":
            pts = [(T(a_), T(b_)) for a_, b_ in _rrect_pts(lx0 - m, ly0 - m, lx1 + m, ly1 + m, m * 1.2)]
            seg, _tot = partial_path(pts, _clamp(p), closed=True)
        else:   # mark: penanda tebal transparan menyapu dari kiri ke kanan
            seg = []
            dfl.rectangle((T(lx0 - m * 0.5), T(ly0), T(lx0 - m * 0.5 + (lx1 - lx0 + m) * _clamp(p)), T(ly1)), fill=col + (95,))
        if len(seg) >= 2:
            _stroke(ln, dln, seg, col, lw + SS, tip=shape != "mark" and 0.0 < p < 1.0)
    out = Image.alpha_composite(Image.alpha_composite(fl, ln), tx)
    if th.get("soft") and t not in ("highlight", "arrow"):     # tema halus: bayangan lembut di bawah kartu
        sh = ImageChops.multiply(fl.split()[3], Image.new("L", fl.size, 255)).filter(ImageFilter.GaussianBlur(0.010 * W * SS))
        sh = ImageChops.offset(sh, 0, int(0.006 * W * SS)).point(lambda v: int(v * 0.17))
        shadow = Image.new("RGBA", fl.size, tuple(ink) + (0,))
        shadow.putalpha(sh)
        out = Image.alpha_composite(shadow, out)
    return _down(out, ow + 2 * pad, oh + 2 * pad)


# ---------------------------------------------------------------- latar papan (hanya Pillow, tanpa numpy)
def _soft_mask(W, H, fn, blur, scale=4):
    """Topeng lembut: digambar di resolusi 1/scale lalu diburamkan dan dibesarkan (cepat di perangkat lemah)."""
    sw, sh = max(8, W // scale), max(8, H // scale)
    m = Image.new("L", (sw, sh), 0)
    fn(ImageDraw.Draw(m), sw / float(W))
    m = m.filter(ImageFilter.GaussianBlur(max(0.8, blur * sw / float(W))))
    return m.resize((W, H), Image.BILINEAR)


def _tint(img, color, mask, a=1.0):
    if a < 1.0:
        mask = mask.point(lambda v: int(v * a))
    img.paste(color, (0, 0, img.size[0], img.size[1]), mask)


def _glow(img, cx, cy, r, color, a):
    """Sorot cahaya radial lembut berpusat (cx, cy) berjari-jari r."""
    d = max(4, int(2 * r))
    g = Image.radial_gradient("L").resize((d, d), Image.BILINEAR)       # 0 di pusat, 179 di tengah sisi (= jari-jari r)
    g = g.point(lambda v: int(a * 255 * max(0.0, 1.0 - v / 179.0) ** 1.7))
    x, y = int(cx - r), int(cy - r)
    img.paste(color, (x, y, x + d, y + d), g)


def _vignette(img, strength, color=(0, 0, 0)):
    W, H = img.size
    g = Image.radial_gradient("L").resize((W, H), Image.BILINEAR)
    g = g.point(lambda v: int(strength * 255 * max(0.0, (v - 100) / 154.0) ** 1.5))
    img.paste(color, (0, 0, W, H), g)


def _grain(img, amount):
    W, H = img.size
    n = Image.effect_noise((W, H), 48).convert("RGB")
    return Image.blend(img, ImageChops.add(img, n, 1.0, -128), amount)


def _spots(rng, W, H, n, avoid, mind):
    """Titik tebar acak (px) yang menjauhi elips terlarang `avoid` = [(cx, cy, rx, ry)] (fraksi W/H) dan saling berjarak."""
    out = []
    for _ in range(600):
        if len(out) >= n:
            break
        x, y = rng.uniform(0.03, 0.97) * W, rng.uniform(0.03, 0.97) * H
        if any(((x / W - cx) / rx) ** 2 + ((y / H - cy) / ry) ** 2 < 1.0 for cx, cy, rx, ry in avoid):
            continue
        if any(math.dist((x, y), o) < mind * W for o in out):
            continue
        out.append((x, y))
    return out


# ---- coretan (digambar pada kanvas 2x)
def _wob(pts, rng, amp):
    return [(x + rng.uniform(-amp, amp), y + rng.uniform(-amp, amp)) for x, y in pts]


def _ln(d, pts, col, lw, rng, amp):
    d.line(_wob(pts, rng, amp), fill=col, width=lw, joint="curve")


def _dd_star(d, cx, cy, r, col, lw, rng, amp):
    pts = []
    for i in range(10):
        a = math.radians(-90 + 36 * i)
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    _ln(d, pts + [pts[0]], col, lw, rng, amp)


def _dd_sparkle(d, cx, cy, r, col, lw, rng, amp):
    pts = []
    for i in range(8):
        a = math.radians(-90 + 45 * i)
        rr = r if i % 2 == 0 else r * 0.22
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    _ln(d, pts + [pts[0]], col, lw, rng, amp * 0.5)


def _dd_squiggle(d, cx, cy, r, col, lw, rng, amp):
    pts = [(cx - r + 2 * r * i / 24.0, cy + 0.28 * r * math.sin(i * math.pi / 2.6)) for i in range(25)]
    _ln(d, pts, col, lw, rng, amp * 0.4)


def _dd_plus(d, cx, cy, r, col, lw, rng, amp):
    _ln(d, [(cx - r * 0.6, cy), (cx + r * 0.6, cy)], col, lw, rng, amp)
    _ln(d, [(cx, cy - r * 0.6), (cx, cy + r * 0.6)], col, lw, rng, amp)


def _dd_circle(d, cx, cy, r, col, lw, rng, amp):
    a0 = rng.uniform(0, 360)
    d.arc((cx - r, cy - r, cx + r, cy + r), a0, a0 + 320, fill=col, width=lw)


def _dd_triangle(d, cx, cy, r, col, lw, rng, amp):
    pts = [(cx, cy - r), (cx + r * 0.9, cy + r * 0.7), (cx - r * 0.9, cy + r * 0.7)]
    _ln(d, pts + [pts[0]], col, lw, rng, amp)


def _dd_spiral(d, cx, cy, r, col, lw, rng, amp):
    pts = [(cx + r * (i / 60.0) * math.cos(i * 0.32), cy + r * (i / 60.0) * math.sin(i * 0.32)) for i in range(60)]
    _ln(d, pts, col, lw, rng, amp * 0.3)


def _dd_arrow(d, cx, cy, r, col, lw, rng, amp):
    p0, p1, p2 = (cx - r, cy + r * 0.4), (cx, cy - r * 0.9), (cx + r, cy + r * 0.1)
    pts = [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
            (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in [i / 16.0 for i in range(17)]]
    _ln(d, pts, col, lw, rng, amp * 0.4)
    ang = math.atan2(p2[1] - pts[-2][1], p2[0] - pts[-2][0])
    for s in (-0.5, 0.5):
        _ln(d, [p2, (p2[0] - r * 0.4 * math.cos(ang + s), p2[1] - r * 0.4 * math.sin(ang + s))], col, lw, rng, amp * 0.3)


def _dd_ring(d, cx, cy, r, col, lw, rng, amp):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=lw)


def _dd_diamond(d, cx, cy, r, col, lw, rng, amp):
    d.line([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy), (cx, cy - r)], fill=col, width=lw, joint="curve")


def _dd_dots(d, cx, cy, r, col, lw, rng, amp):
    for i in range(3):
        for j in range(3):
            x, y = cx + (i - 1) * r * 0.6, cy + (j - 1) * r * 0.6
            d.ellipse((x - lw, y - lw, x + lw, y + lw), fill=col)


def _dd_dash(d, cx, cy, r, col, lw, rng, amp):
    for i in range(5):
        x = cx - r + i * r * 0.5
        d.line([(x, cy), (x + r * 0.28, cy)], fill=col, width=lw)


SKETCH_DOODLES = (_dd_star, _dd_sparkle, _dd_squiggle, _dd_plus, _dd_circle, _dd_triangle, _dd_spiral, _dd_arrow)
GEO_DOODLES = (_dd_ring, _dd_plus, _dd_diamond, _dd_dots, _dd_dash, _dd_sparkle, _dd_circle)


# ---- ilustrasi utama kartu judul: diagram alur mini (kotak, panah, grafik batang, bola lampu)
def _hero_flow(d, W, H, th, rng, sketch, name, nxt=None):
    u = min(W, 0.5625 * H)
    cx, cy = W / 2.0, 0.48 * H
    amp = 0.0034 * W * 2 if sketch else 0.0
    lw = max(3, int(0.0075 * W * 2))
    dark = not th["light"]

    def P(fx, fy):
        return (2 * (cx + fx * u), 2 * (cy + fy * u))

    def tone(k):
        c = COLORS[k]
        return _mix(c, (255, 255, 255), 0.18) if dark else _mix(c, (0, 0, 0), 0.06)

    ink = th["ink"]

    def box(fx, fy, k, w=0.40, h=0.17):
        c = tone(k)
        x0, y0 = P(fx - w / 2, fy - h / 2)
        x1, y1 = P(fx + w / 2, fy + h / 2)
        rr = (y1 - y0) * 0.24
        pts = _rrect_pts(x0, y0, x1, y1, rr)
        d.polygon(pts, fill=_mix(th["bg"], c, 0.28 if dark else 0.14) + (150,))
        _ln(d, pts + [pts[0]], c + (235,), lw, rng, amp)
        # ikon bulat + dua baris "teks"
        ix, iy = x0 + (y1 - y0) * 0.5, (y0 + y1) / 2.0
        ir = (y1 - y0) * 0.22
        d.ellipse((ix - ir, iy - ir, ix + ir, iy + ir), fill=c + (235,))
        tx0 = ix + ir * 2.0
        for j, fr in enumerate((0.82, 0.55)):
            yy = iy + (j - 0.5) * (y1 - y0) * 0.30
            d.rounded_rectangle((tx0, yy - lw * 0.7, tx0 + (x1 - tx0 - (y1 - y0) * 0.35) * fr, yy + lw * 0.7),
                                radius=lw, fill=ink + (130,))

    def arrow(pts_f, k):
        c = tone(k)
        pts = [P(*p) for p in pts_f]
        pts = _round_poly(pts, 0.035 * u * 2)
        body = _trim_end(pts, 0.03 * u * 2)
        _ln(d, body, c + (245,), lw + 2, rng, amp * 0.5)
        (ax, ay), (bx, by) = pts[-2], pts[-1]
        ang = math.atan2(by - ay, bx - ax)
        hs = 0.045 * u * 2
        d.polygon([(bx, by), (bx - hs * math.cos(ang - 0.45), by - hs * math.sin(ang - 0.45)),
                   (bx - hs * math.cos(ang + 0.45), by - hs * math.sin(ang + 0.45))], fill=c + (245,))

    # susunan zig-zag
    if nxt:
        d = nxt()
    box(-0.20, -0.30, "blue")
    if nxt:
        d = nxt()
    box(0.20, -0.02, "orange")
    if nxt:
        d = nxt()
    box(-0.20, 0.26, "green")
    if nxt:
        d = nxt()
    arrow([(-0.20, -0.205), (-0.20, -0.02), (-0.025, -0.02)], "blue")
    if nxt:
        d = nxt()
    arrow([(0.20, 0.085), (0.20, 0.26), (0.025, 0.26)], "orange")
    # grafik batang (kanan atas)
    if nxt:
        d = nxt()
    base_y = -0.205
    d.line([P(0.08, base_y), P(0.40, base_y)], fill=ink + (170,), width=lw)
    for i, (hgt, k) in enumerate(((0.10, "teal"), (0.17, "pink"), (0.13, "yellow"), (0.21, "purple"))):
        bx0, by0 = P(0.10 + i * 0.075, base_y - hgt)
        bx1, by1 = P(0.10 + i * 0.075 + 0.05, base_y - 0.012)
        c = tone(k)
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=lw, fill=c + (215,))
    # bola lampu (kanan bawah)
    if nxt:
        d = nxt()
    bxc, byc = P(0.31, 0.29)
    br = 0.066 * u * 2
    c = tone("yellow")
    d.ellipse((bxc - br, byc - br, bxc + br, byc + br), fill=c + (70,))
    d.arc((bxc - br, byc - br, bxc + br, byc + br), 140, 400, fill=c + (255,), width=lw)
    for j in range(3):
        yy = byc + br * (1.15 + 0.22 * j)
        d.line([(bxc - br * (0.5 - 0.1 * j), yy), (bxc + br * (0.5 - 0.1 * j), yy)], fill=ink + (170,), width=lw)
    for a in (-90, -45, -135, 0, 180):
        ra = math.radians(a)
        d.line([(bxc + br * 1.35 * math.cos(ra), byc + br * 1.35 * math.sin(ra)),
                (bxc + br * 1.8 * math.cos(ra), byc + br * 1.8 * math.sin(ra))], fill=c + (255,), width=lw)


# ---- ilustrasi kartu judul / intro yang menyesuaikan tema teks (kata kunci -> jenis ilustrasi)
HERO_KINDS = ("flow", "growth", "idea", "target", "process", "steps", "compare", "chat")
_HERO_WORDS = {
    "growth": ["uang", "bisnis", "untung", "laba", "omzet", "modal", "investasi", "keuangan", "jual", "penjualan", "pasar",
               "tumbuh", "naik", "harga", "ekonomi", "income", "profit", "money", "sales", "growth", "revenue", "market"],
    "idea": ["ide", "kreatif", "inovasi", "belajar", "tips", "rahasia", "pintar", "wawasan", "ilmu", "idea", "learn", "insight",
             "creative"],
    "target": ["tujuan", "target", "goal", "fokus", "strategi", "sasaran", "impian", "karier", "sukses", "rencana", "visi",
               "strategy", "focus", "success"],
    "process": ["teknologi", "sistem", "mesin", "mekanisme", "otomatis", "coding", "program", "software", "produksi", "digital",
                "teknis", "aplikasi", "data", "tech", "system", "machine", "automation", "ai"],
    "steps": ["langkah", "cara", "panduan", "tahap", "checklist", "tutorial", "step", "steps", "guide", "daftar", "urutan",
              "prosedur"],
    "compare": ["perbedaan", "vs", "versus", "bandingkan", "perbandingan", "kelebihan", "kekurangan", "pilih", "beda", "compare",
                "comparison", "pro", "kontra"],
    "chat": ["obrolan", "percakapan", "podcast", "wawancara", "dialog", "bicara", "komunikasi", "tanya", "jawab", "talk",
             "interview", "diskusi"],
}


def pick_hero(text):
    """Jenis ilustrasi kartu judul dari kata kunci tema `text`. Tanpa kata kunci: dipilih stabil dari hash teks
    (judul berbeda -> ilustrasi bervariasi, judul yang sama selalu sama); teks kosong -> flow."""
    t = str(text or "").lower()
    if not t.strip():
        return "flow"
    words = re.findall(r"[a-z0-9]+", t)
    best, best_n = None, 0
    for kind, kws in _HERO_WORDS.items():
        n = sum(1 for w in words for k in kws if w == k or (len(k) >= 4 and w.startswith(k)))
        if n > best_n:
            best, best_n = kind, n
    if best:
        return best
    return HERO_KINDS[int(hashlib.sha1(t.strip().encode("utf-8")).hexdigest(), 16) % len(HERO_KINDS)]


_HERO_CHOSEN = {}       # teks -> jenis ilustrasi (stabil per teks selama satu proses render)
_HERO_RECENT = []       # jenis yang baru dipakai kartu judul / intro / hook sebelumnya (maks 3)


def _hero_ranked(key):
    """Jenis ilustrasi urut dari paling cocok: kata kunci dulu, sisanya berputar menurut hash teks (teks kosong: flow dulu)."""
    words = re.findall(r"[a-z0-9]+", key)
    scored = []
    for kind, kws in _HERO_WORDS.items():
        n = sum(1 for w in words for k in kws if w == k or (len(k) >= 4 and w.startswith(k)))
        if n:
            scored.append((-n, HERO_KINDS.index(kind), kind))
    out = [k for _n, _i, k in sorted(scored)]
    if not key:
        return ["flow"] + [k for k in HERO_KINDS if k != "flow"]
    off = int(hashlib.sha1(key.encode("utf-8")).hexdigest(), 16) % len(HERO_KINDS)
    return out + [k for k in (HERO_KINDS[off:] + HERO_KINDS[:off]) if k not in out]


def pick_hero_varied(text):
    """Seperti pick_hero, tetapi menghindari jenis yang baru dipakai kartu lain di video yang sama (hook, intro, judul scene
    jadi berbeda-beda). Teks yang sama selalu mendapat jenis yang sama selama proses render berjalan."""
    key = str(text or "").strip().lower()
    if key in _HERO_CHOSEN:
        return _HERO_CHOSEN[key]
    ranked = _hero_ranked(key)
    kind = next((k for k in ranked if k not in _HERO_RECENT[-2:]), ranked[0])
    _HERO_CHOSEN[key] = kind
    _HERO_RECENT.append(kind)
    del _HERO_RECENT[:-3]
    return kind


def hero_variant(text):
    """Bilangan stabil 1..9973 dari teks kartu: mengubah tata letak coretan dekoratif latar (0 = latar bawaan)."""
    key = str(text or "").strip().lower()
    return 1 + int(hashlib.sha1(("v:" + key).encode("utf-8")).hexdigest()[:8], 16) % 9973 if key else 0


def _hero(d, W, H, th, rng, sketch, name, kind="flow", nxt=None):
    u = min(W, 0.5625 * H)
    cx, cy = W / 2.0, 0.48 * H
    amp = 0.0034 * W * 2 if sketch else 0.0
    lw = max(3, int(0.0075 * W * 2))
    dark = not th["light"]
    ink = th["ink"]

    def P(fx, fy):
        return (2 * (cx + fx * u), 2 * (cy + fy * u))

    def R(f):
        return f * u * 2

    def tone(k):
        c = COLORS[k]
        return _mix(c, (255, 255, 255), 0.18) if dark else _mix(c, (0, 0, 0), 0.06)

    def rbox(fx, fy, w, h, k, fill_a=None):
        x0, y0 = P(fx - w / 2, fy - h / 2)
        x1, y1 = P(fx + w / 2, fy + h / 2)
        pts = _rrect_pts(x0, y0, x1, y1, (y1 - y0) * 0.14)
        c = tone(k)
        d.polygon(pts, fill=_mix(th["bg"], c, 0.28 if dark else 0.14) + (fill_a or 150,))
        _ln(d, pts + [pts[0]], c + (235,), lw, rng, amp)
        return x0, y0, x1, y1

    def bar(x0, y0, x1, y1, a=130):
        d.rounded_rectangle((x0, y0, x1, y1), radius=lw, fill=ink + (a,))

    def head(p, q, c, size=0.05):
        ang = math.atan2(q[1] - p[1], q[0] - p[0])
        hs = R(size)
        d.polygon([q, (q[0] - hs * math.cos(ang - 0.45), q[1] - hs * math.sin(ang - 0.45)),
                   (q[0] - hs * math.cos(ang + 0.45), q[1] - hs * math.sin(ang + 0.45))], fill=c + (245,))

    def gear(fx, fy, r, teeth, k):
        c = tone(k)
        gx, gy = P(fx, fy)
        pts, step = [], 2 * math.pi / teeth
        for i in range(teeth):
            a = i * step
            for da, rr in ((-0.30, 0.78), (-0.17, 1.0), (0.17, 1.0), (0.30, 0.78)):
                pts.append((gx + R(r) * rr * math.cos(a + da * step * 2), gy + R(r) * rr * math.sin(a + da * step * 2)))
        d.polygon(pts, fill=_mix(th["bg"], c, 0.45) + (215,))
        _ln(d, pts + [pts[0]], c + (240,), lw, rng, amp * 0.5)
        hr = R(r) * 0.34
        d.ellipse((gx - hr, gy - hr, gx + hr, gy + hr), fill=th["bg"] + (255,), outline=c + (240,), width=lw)

    # lingkaran latar konsentris (kedalaman), sama untuk semua jenis
    for rr, al in ((0.62, 34), (0.82, 22)):
        d.ellipse((2 * cx - rr * u * 2, 2 * cy - rr * u * 2, 2 * cx + rr * u * 2, 2 * cy + rr * u * 2),
                  outline=th["accent"] + (al,), width=lw)

    if kind == "growth":
        if nxt:
            d = nxt()
        d.line([P(-0.38, 0.30), P(-0.38, -0.32)], fill=ink + (170,), width=lw)
        d.line([P(-0.38, 0.30), P(0.38, 0.30)], fill=ink + (170,), width=lw)
        cols = ("teal", "yellow", "orange", "green", "pink")
        tops = []
        for i, hgt in enumerate((0.12, 0.20, 0.30, 0.42, 0.54)):
            if nxt:
                d = nxt()
            x = -0.30 + i * 0.14
            bx0, by0 = P(x, 0.29 - hgt)
            bx1, by1 = P(x + 0.09, 0.29)
            d.rounded_rectangle((bx0, by0, bx1, by1), radius=lw, fill=tone(cols[i]) + (215,))
            tops.append((x + 0.045, 0.29 - hgt - 0.06))
        if nxt:
            d = nxt()
        pts = [P(*p) for p in tops]
        _ln(d, pts[:-1] + [pts[-1]], tone("red") + (245,), lw + 2, rng, amp * 0.5)
        head(pts[-2], pts[-1], tone("red"))
        if nxt:
            d = nxt()
        kx, ky = P(-0.20, -0.27)
        kr = R(0.07)
        d.ellipse((kx - kr, ky - kr, kx + kr, ky + kr), fill=tone("yellow") + (240,), outline=ink + (160,), width=lw)
        d.ellipse((kx - kr * 0.55, ky - kr * 0.55, kx + kr * 0.55, ky + kr * 0.55), outline=ink + (150,), width=max(2, lw // 2))
    elif kind == "idea":
        if nxt:
            d = nxt()
        bx, by = P(0.0, -0.06)
        br = R(0.20)
        c = tone("yellow")
        d.ellipse((bx - br * 1.5, by - br * 1.5, bx + br * 1.5, by + br * 1.5), fill=c + (36,))
        d.ellipse((bx - br, by - br, bx + br, by + br), fill=c + (95,))
        d.arc((bx - br, by - br, bx + br, by + br), 130, 410, fill=c + (255,), width=lw + 1)
        d.line([(bx - br * 0.35, by + br * 0.55), (bx - br * 0.15, by - br * 0.1), (bx, by + br * 0.2),
                (bx + br * 0.15, by - br * 0.1), (bx + br * 0.35, by + br * 0.55)], fill=ink + (190,), width=lw)
        for j in range(3):
            yy = by + br * (1.12 + 0.22 * j)
            d.line([(bx - br * (0.5 - 0.1 * j), yy), (bx + br * (0.5 - 0.1 * j), yy)], fill=ink + (175,), width=lw)
        if nxt:
            d = nxt()
        for a in range(0, 360, 30):
            if 55 < a < 125:
                continue
            ra = math.radians(a)
            d.line([(bx + br * 1.25 * math.cos(ra), by + br * 1.25 * math.sin(ra)),
                    (bx + br * 1.7 * math.cos(ra), by + br * 1.7 * math.sin(ra))], fill=c + (255,), width=lw)
        if nxt:
            d = nxt()
        for (sx, sy, k) in ((-0.34, -0.30, "pink"), (0.34, -0.22, "teal"), (0.30, 0.24, "purple"), (-0.32, 0.20, "orange")):
            _dd_sparkle(d, P(sx, sy)[0], P(sx, sy)[1], R(0.045), tone(k) + (235,), lw, rng, amp)
    elif kind == "target":
        if nxt:
            d = nxt()
        tx, ty = P(0.0, 0.02)
        for rr, k, a in ((0.34, "red", 70), (0.26, None, 40), (0.18, "red", 120), (0.10, None, 60), (0.045, "red", 255)):
            col = tone(k) if k else th["bg"]
            d.ellipse((tx - R(rr), ty - R(rr), tx + R(rr), ty + R(rr)), fill=col + (a if k else 230,),
                      outline=tone("red") + (230,), width=lw)
        if nxt:
            d = nxt()
        p0, p1 = P(0.34, -0.36), (tx, ty)
        d.line([p0, p1], fill=ink + (230,), width=lw + 1)
        head(p0, p1, tone("yellow"), 0.05)
        for off in (0.0, 0.035):
            q = (p0[0] - (p1[0] - p0[0]) * off * 0.9, p0[1] - (p1[1] - p0[1]) * off * 0.9)
            d.line([q, (q[0] + R(0.05), q[1] - R(0.02))], fill=tone("teal") + (240,), width=lw)
            d.line([q, (q[0] + R(0.02), q[1] - R(0.05))], fill=tone("teal") + (240,), width=lw)
        if nxt:
            d = nxt()
        fx, fy = P(-0.34, -0.24)
        d.line([(fx, fy), (fx, fy - R(0.18))], fill=ink + (190,), width=lw)
        d.polygon([(fx, fy - R(0.18)), (fx + R(0.12), fy - R(0.14)), (fx, fy - R(0.10))], fill=tone("green") + (240,))
    elif kind == "process":
        if nxt:
            d = nxt()
        gear(-0.13, -0.05, 0.23, 10, "blue")
        if nxt:
            d = nxt()
        gear(0.24, 0.16, 0.15, 8, "orange")
        if nxt:
            d = nxt()
        gear(0.20, -0.26, 0.10, 6, "teal")
        if nxt:
            d = nxt()
        rbox(-0.18, 0.31, 0.30, 0.10, "green")
        a, b = P(0.0, 0.31), P(0.13, 0.31)
        d.line([a, b], fill=tone("green") + (245,), width=lw + 1)
        head(a, b, tone("green"), 0.04)
    elif kind == "steps":
        for i, (fy, k, done, wf) in enumerate(((-0.24, "green", True, 0.46), (0.0, "blue", True, 0.38), (0.24, "orange", False, 0.42))):
            if nxt:
                d = nxt()
            x0, y0 = P(-0.34, fy - 0.055)
            x1, y1 = P(-0.234, fy + 0.055)
            c = tone(k)
            d.rounded_rectangle((x0, y0, x1, y1), radius=lw, fill=_mix(th["bg"], c, 0.2) + (170,), outline=c + (240,), width=lw)
            if done:
                d.line([(x0 + (x1 - x0) * 0.22, (y0 + y1) / 2), (x0 + (x1 - x0) * 0.44, y1 - (y1 - y0) * 0.24),
                        (x1 - (x1 - x0) * 0.12, y0 - (y1 - y0) * 0.12)], fill=c + (255,), width=lw + 2)
            tx0 = P(-0.17, 0)[0]
            bar(tx0, P(0, fy - 0.02)[1] - lw * 0.7, tx0 + R(wf) * 0.9, P(0, fy - 0.02)[1] + lw * 0.7, 150)
            bar(tx0, P(0, fy + 0.03)[1] - lw * 0.6, tx0 + R(wf) * 0.6, P(0, fy + 0.03)[1] + lw * 0.6, 95)
        a, b = P(-0.29, -0.17), P(-0.29, -0.07)
    elif kind == "compare":
        for fx, k, good in ((-0.25, "blue", True), (0.25, "orange", False)):
            if nxt:
                d = nxt()
            x0, y0, x1, y1 = rbox(fx, 0.0, 0.32, 0.62, k, 120)
            c = tone(k)
            d.rounded_rectangle((x0, y0, x1, y0 + R(0.10)), radius=lw, fill=c + (230,))
            for j in range(3):
                yy = P(0, -0.12 + j * 0.15)[1]
                ic = tone("green" if good else "red")
                ix = x0 + R(0.06)
                d.ellipse((ix - R(0.025), yy - R(0.025), ix + R(0.025), yy + R(0.025)), fill=ic + (235,))
                bar(ix + R(0.06), yy - lw * 0.7, ix + R(0.06) + R(0.16 - 0.025 * j), yy + lw * 0.7, 140)
        if nxt:
            d = nxt()
        vx, vy = P(0.0, 0.0)
        vr = R(0.08)
        d.ellipse((vx - vr, vy - vr, vx + vr, vy + vr), fill=th["accent"] + (255,), outline=th["bg"] + (255,), width=lw)
        d.polygon([(vx + vr * 0.15, vy - vr * 0.62), (vx - vr * 0.38, vy + vr * 0.08), (vx + vr * 0.02, vy + vr * 0.08),
                   (vx - vr * 0.15, vy + vr * 0.62), (vx + vr * 0.38, vy - vr * 0.08), (vx - vr * 0.02, vy - vr * 0.08)],
                  fill=th["bg"] + (255,))
    elif kind == "chat":
        for fx, fy, k, tail in ((-0.10, -0.16, "blue", -1), (0.10, 0.14, "orange", 1)):
            if nxt:
                d = nxt()
            x0, y0, x1, y1 = rbox(fx, fy, 0.54, 0.24, k, 170)
            c = tone(k)
            tx = x0 + R(0.08) if tail < 0 else x1 - R(0.08)
            d.polygon([(tx, y1 - 1), (tx + tail * R(0.10), y1 - 1), (tx + tail * R(0.02), y1 + R(0.08))], fill=c + (235,))
            for j, fr in enumerate((0.80, 0.55)):
                yy = (y0 + y1) / 2 + (j - 0.5) * R(0.07)
                bar(x0 + R(0.06), yy - lw * 0.7, x0 + R(0.06) + (x1 - x0 - R(0.12)) * fr, yy + lw * 0.7, 140)
        if nxt:
            d = nxt()
        for j in range(3):
            dx, dy = P(-0.34 + j * 0.05, 0.31)
            d.ellipse((dx - R(0.013), dy - R(0.013), dx + R(0.013), dy + R(0.013)), fill=ink + (150,))
    else:
        _hero_flow(d, W, H, th, rng, sketch, name, nxt)


def _make_base(name, W, H, hero, split=False, variant=0):
    """Latar papan bertema (gradien + cahaya + tekstur + coretan dekoratif). hero=True menambah ilustrasi di tengah
    (untuk kartu judul / intro); hero=False dipakai di belakang elemen papan (dekorasi hanya halus di tepi)."""
    th = THEMES[name]
    rng = random.Random(f"{name}-{W}x{H}-{hero or 0}" + (f"-v{variant}" if variant else ""))
    grad = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), th["bg2"]), Image.new("RGB", (W, H), th["bg"]), grad)
    acc = th["accent"]
    u = min(W, 0.5625 * H)

    # --- cahaya & tekstur per tema
    if name == "chalk":
        _glow(img, 0.5 * W, 0.28 * H, 0.8 * W, (255, 255, 255), 0.07)

        def streaks(d, s):
            for _ in range(8):
                y0 = rng.uniform(0.0, 1.0) * H
                d.line([(-0.1 * W * s, y0 * s), (1.1 * W * s, (y0 + rng.uniform(0.1, 0.3) * W) * s)],
                       width=max(2, int(rng.uniform(0.04, 0.10) * W * s)), fill=rng.randint(70, 140))
        _tint(img, (255, 255, 255), _soft_mask(W, H, streaks, 0.03 * W), 0.10)

        def dust(d, s):
            for _ in range(26):
                x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.006, 0.02) * W
                d.ellipse(((x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s), fill=rng.randint(120, 220))
        _tint(img, (255, 255, 255), _soft_mask(W, H, dust, 0.012 * W), 0.12)
        _vignette(img, 0.42)
        img = _grain(img, 0.07)
    elif name == "paper":
        _glow(img, 0.25 * W, 0.15 * H, 0.9 * W, (255, 244, 214), 0.30)
        _vignette(img, 0.10, (150, 120, 80))
        img = _grain(img, 0.05)
    elif name == "slide":
        _glow(img, 0.98 * W, 0.06 * H, 0.75 * W, acc, 0.22)
        _glow(img, 0.00 * W, 0.70 * H, 0.80 * W, (150, 100, 230), 0.15)
        _glow(img, 0.88 * W, 0.97 * H, 0.60 * W, (0, 190, 200), 0.12)
        _vignette(img, 0.05, (30, 40, 90))
        img = _grain(img, 0.025)
    elif name == "whiteboard":
        _glow(img, 0.30 * W, 0.10 * H, 0.95 * W, (255, 255, 255), 0.40)

        def glare(d, s):
            for k in range(3):
                x0 = rng.uniform(0.0, 0.9) * W
                d.polygon([((x0) * s, 0), ((x0 + 0.10 * W) * s, 0), ((x0 + 0.55 * W) * s, H * s), ((x0 + 0.45 * W) * s, H * s)], fill=170)
        _tint(img, (255, 255, 255), _soft_mask(W, H, glare, 0.03 * W), 0.35)

        def ghost(d, s):                          # sisa hapusan spidol
            for _ in range(5):
                y0 = rng.uniform(0.0, 1.0) * H
                d.line([(rng.uniform(0, 0.3) * W * s, y0 * s), (rng.uniform(0.6, 1.0) * W * s, (y0 + rng.uniform(-0.1, 0.1) * W) * s)],
                       width=max(2, int(rng.uniform(0.03, 0.07) * W * s)), fill=120)
        _tint(img, (110, 125, 150), _soft_mask(W, H, ghost, 0.02 * W), 0.07)
        _vignette(img, 0.05, (90, 100, 120))
        img = _grain(img, 0.02)
    elif name == "blueprint":
        _glow(img, 0.50 * W, 0.38 * H, 0.95 * W, (120, 190, 255), 0.20)
        _vignette(img, 0.36, (0, 8, 36))
        img = _grain(img, 0.035)
    elif name == "sticky":
        _glow(img, 0.35 * W, 0.20 * H, 0.9 * W, (255, 226, 176), 0.22)

        def cork(lo, hi):
            def fn(d, s):
                for _ in range(520):
                    x, y, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.002, 0.0065) * W
                    d.ellipse(((x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s), fill=rng.randint(lo, hi))
            return fn
        _tint(img, (88, 58, 32), _soft_mask(W, H, cork(150, 230), 0.0016 * W), 0.34)
        _tint(img, (238, 206, 158), _soft_mask(W, H, cork(150, 230), 0.0016 * W), 0.30)
        _vignette(img, 0.22, (60, 36, 16))
        img = _grain(img, 0.06)
    elif name == "comic":
        _glow(img, 0.50 * W, 0.30 * H, 0.85 * W, (255, 255, 235), 0.28)
        _vignette(img, 0.10, (150, 80, 0))
        img = _grain(img, 0.025)
    elif name == "notebook":
        _glow(img, 0.25 * W, 0.12 * H, 0.9 * W, (255, 250, 228), 0.30)
        _vignette(img, 0.08, (150, 130, 90))
        img = _grain(img, 0.04)
    elif name == "modern":
        img = _grain(img, 0.012)
    elif name == "soft":            # bersih: dua cahaya lembut di sudut, tanpa grain
        _glow(img, 0.92 * W, 0.04 * H, 0.85 * W, (199, 210, 254), 0.35)
        _glow(img, 0.04 * W, 0.92 * H, 0.75 * W, (186, 230, 253), 0.28)
    else:   # dark
        _glow(img, 0.92 * W, 0.10 * H, 0.75 * W, acc, 0.30)
        _glow(img, 0.02 * W, 0.62 * H, 0.85 * W, (139, 92, 246), 0.24)
        _glow(img, 0.55 * W, 1.02 * H, 0.75 * W, (59, 130, 246), 0.18)
        _vignette(img, 0.45)
        img = _grain(img, 0.04)
    if hero:
        _glow(img, 0.5 * W, 0.48 * H, 0.62 * u, (255, 255, 255) if th["light"] else acc, 0.20 if th["light"] else 0.16)

    d = ImageDraw.Draw(img)
    # --- kertas: garis kotak + garis margin + lubang binder
    gkind = th.get("grid_kind", "paper") if th["grid"] else None
    if gkind == "lined":                     # buku catatan: garis tulis mendatar + garis margin merah
        step = max(18, int(0.052 * W))
        for y in range(int(0.07 * H) % step + step // 2, H, step):
            d.line([(0, y), (W, y)], fill=th["grid"], width=max(1, int(0.0018 * W)))
        mx = int(0.125 * W)
        d.line([(mx, 0), (mx, H)], fill=(236, 138, 138), width=max(1, int(0.003 * W)))
        d.line([(mx + int(0.008 * W), 0), (mx + int(0.008 * W), H)], fill=(240, 160, 160), width=1)
    elif gkind in ("paper", "blue"):
        step = max(16, int(0.045 * W)) if gkind == "paper" else max(14, int(0.040 * W))
        major = _mix(th["grid"], th["ink"], 0.18 if gkind == "paper" else 0.30)
        for k, x in enumerate(range(0, W, step)):
            d.line([(x, 0), (x, H)], fill=major if k % 5 == 0 else th["grid"], width=1)
        for k, y in enumerate(range(0, H, step)):
            d.line([(0, y), (W, y)], fill=major if k % 5 == 0 else th["grid"], width=1)
    if gkind == "paper":
        mx = int(0.105 * W)
        d.line([(mx, 0), (mx, H)], fill=(238, 140, 140), width=max(1, int(0.003 * W)))
        hr = max(5, int(0.017 * W))
        for fy in (0.16, 0.5, 0.84):
            hx, hy = int(0.05 * W), int(fy * H)
            d.ellipse((hx - hr - 2, hy - hr - 2, hx + hr + 2, hy + hr + 2), fill=(214, 208, 192))
            d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=(110, 104, 96))
            d.ellipse((hx - hr, hy - hr + 3, hx + hr, hy + hr), fill=(76, 72, 68))

    # --- coretan dekoratif (kanvas 2x agar halus)
    ov = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    sketch = name in ("chalk", "paper", "whiteboard", "sticky", "notebook")
    avoid = [(0.5, 0.32, 0.27, 0.20), (0.5, 0.80, 0.28, 0.11)]
    if hero:
        avoid = [(0.5, 0.48, 0.46, 0.26), (0.5, 0.11, 0.5, 0.11)]
    lw = max(2, int(0.0042 * W * 2))
    pens = {"chalk": [th["ink"]], "paper": [(224, 86, 60), (59, 130, 246), (52, 168, 83), (245, 124, 0)],
            "slide": [acc, (150, 100, 230), (0, 172, 193)], "dark": [acc, (167, 139, 250), (96, 165, 250)],
            "whiteboard": [(37, 99, 235), (214, 40, 40), (22, 163, 74), (30, 41, 59)],
            "blueprint": [(196, 228, 255), (128, 196, 255)],
            "sticky": [(206, 62, 54), (40, 100, 200), (56, 138, 70), (236, 150, 20)],
            "comic": [(228, 38, 62), (30, 30, 50), (20, 110, 220)],
            "notebook": [(28, 48, 112), (200, 58, 58), (28, 48, 112)],
            "modern": [(240, 140, 56), (62, 150, 100), (253, 205, 60), (24, 66, 52)],
            "soft": [(99, 102, 241), (20, 184, 166), (251, 146, 60)]}[name]
    alpha = {"chalk": 58, "paper": 105, "slide": 62, "dark": 78, "whiteboard": 96, "blueprint": 70, "sticky": 92,
             "comic": 88, "notebook": 92, "modern": 110, "soft": 64}[name]
    if not hero:
        alpha = int(alpha * 0.8)
    kinds = SKETCH_DOODLES if sketch else GEO_DOODLES
    for (x, y) in _spots(rng, W, H, 15, avoid, 0.21):
        fn = rng.choice(kinds)
        r = rng.uniform(0.026, 0.055) * W * 2
        fn(od, x * 2, y * 2, r, rng.choice(pens) + (alpha,), lw, rng, 0.003 * W * 2 if sketch else 0.0)

    if name == "dark":    # rasi bintang (titik terhubung) di pojok
        for (cx0, cy0) in ((0.88, 0.07), (0.10, 0.60), (0.90, 0.58)):
            nodes = [(cx0 * W + rng.uniform(-0.17, 0.17) * W, cy0 * H + rng.uniform(-0.07, 0.07) * H) for _ in range(8)]
            for i, a in enumerate(nodes):
                near = sorted(nodes, key=lambda b: math.dist(a, b))[1:3]
                for b in near:
                    od.line([(a[0] * 2, a[1] * 2), (b[0] * 2, b[1] * 2)], fill=acc + (46,), width=max(2, lw // 2))
            for a in nodes:
                rr = 0.005 * W * 2
                od.ellipse((a[0] * 2 - rr, a[1] * 2 - rr, a[0] * 2 + rr, a[1] * 2 + rr), fill=acc + (120,))
    if name in ("slide", "dark"):   # petak titik-titik
        for (x0f, y0f) in ((0.66, 0.045), (0.04, 0.60 if not hero else 0.70)):
            for i in range(8):
                for j in range(5):
                    x, y = (x0f * W + i * 0.036 * W) * 2, (y0f * H + j * 0.036 * W) * 2
                    rr = 0.0032 * W * 2
                    od.ellipse((x - rr, y - rr, x + rr, y + rr), fill=acc + (86,))
    if name == "blueprint":    # tanda registrasi di pojok + garis ukur tipis
        for (fx, fy) in ((0.055, 0.030), (0.945, 0.030), (0.055, 0.60), (0.945, 0.60)):
            cx_, cy_, rr = fx * W * 2, fy * H * 2, 0.024 * W * 2
            od.ellipse((cx_ - rr, cy_ - rr, cx_ + rr, cy_ + rr), outline=acc + (120,), width=max(2, lw // 2))
            od.line([(cx_ - rr * 1.6, cy_), (cx_ + rr * 1.6, cy_)], fill=acc + (120,), width=max(2, lw // 2))
            od.line([(cx_, cy_ - rr * 1.6), (cx_, cy_ + rr * 1.6)], fill=acc + (120,), width=max(2, lw // 2))
    if name == "comic":    # titik halftone di dua pojok
        for (ox, oy, sx, sy) in ((1.0, 0.0, -1, 1), (0.0, 0.62, 1, 1)):
            step = 0.030 * W * 2
            for i in range(14):
                for j in range(14):
                    px_, py_ = (ox * W * 2) + sx * (i + (j % 2) * 0.5) * step, (oy * H * 2) + sy * j * step * 0.9
                    k = max(0.0, 1.0 - math.hypot(i, j) / 13.0)
                    rr = 0.0105 * W * 2 * k
                    if rr > 1.5:
                        od.ellipse((px_ - rr, py_ - rr, px_ + rr, py_ + rr), fill=(255, 150, 40, 130))
    if name == "sticky":    # paku payung merah di dua pojok atas
        for (fx, fy) in ((0.075, 0.034), (0.925, 0.034)):
            cx_, cy_, rr = fx * W * 2, fy * H * 2, 0.017 * W * 2
            od.ellipse((cx_ - rr + 4, cy_ - rr + 7, cx_ + rr + 4, cy_ + rr + 7), fill=(0, 0, 0, 70))
            od.ellipse((cx_ - rr, cy_ - rr, cx_ + rr, cy_ + rr), fill=(206, 48, 48, 255), outline=(120, 20, 20, 255), width=max(2, lw // 2))
            od.ellipse((cx_ - rr * 0.55, cy_ - rr * 0.6, cx_ - rr * 0.1, cy_ - rr * 0.15), fill=(255, 190, 190, 220))
    if name == "notebook":    # spiral buku di tepi kiri
        sp_step = 0.050 * W * 2
        y_ = 0.03 * H * 2
        while y_ < H * 2:
            hx = 0.040 * W * 2
            hr = 0.0085 * W * 2
            od.ellipse((hx - hr, y_ - hr, hx + hr, y_ + hr), fill=(70, 66, 60, 255))
            od.line([(0.006 * W * 2, y_ + hr * 0.2), (0.080 * W * 2, y_ - hr * 0.7)], fill=(150, 156, 168, 255), width=max(3, int(0.0075 * W * 2)))
            od.line([(0.006 * W * 2, y_ - hr * 0.2), (0.080 * W * 2, y_ - hr * 1.2)], fill=(226, 230, 238, 255), width=max(2, int(0.0022 * W * 2)))
            y_ += sp_step
    if name in ("paper",):    # selotip di pojok atas
        for (x, y, ang, col) in ((0.06, 0.012, -38, (255, 196, 90)), (0.94, 0.012, 38, (130, 190, 240))):
            tw_, th_ = 0.20 * W * 2, 0.055 * W * 2
            pts = [(-tw_ / 2, -th_ / 2), (tw_ / 2, -th_ / 2), (tw_ / 2 - 6, 0), (tw_ / 2, th_ / 2), (-tw_ / 2, th_ / 2), (-tw_ / 2 + 6, 0)]
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            od.polygon([(x * W * 2 + px * ca - py * sa, y * H * 2 + px * sa + py * ca) for px, py in pts], fill=col + (150,))
    hlayers, op = [], {"chalk": 0.80, "paper": 0.88, "slide": 0.95, "dark": 0.92, "whiteboard": 0.92, "blueprint": 0.90,
                       "sticky": 0.90, "comic": 0.95, "notebook": 0.90, "modern": 0.95, "soft": 0.95}[name]
    if hero:
        hk = hero if isinstance(hero, str) and hero in HERO_KINDS else "flow"
        if split:      # tiap bagian ilustrasi di lapisan sendiri (untuk animasi menggambar)
            def nxt():
                lay = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
                hlayers.append(lay)
                return ImageDraw.Draw(lay)
            _hero(nxt(), W, H, th, rng, sketch, name, hk, nxt)
        else:
            _hero(od, W, H, th, rng, sketch, name, hk)
        ov = _alpha(ov, op)
    ov = _down(ov, W, H)
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(img)

    # --- bingkai (papan tulis) / bilah aksen (tema terang)
    fkind = th.get("frame_kind", "wood")
    if th["frame"] and fkind == "metal":
        fw = max(6, int(0.014 * W))
        for i in range(fw):
            f = i / float(fw)
            c = _mix((236, 240, 246), th["frame"], min(1.0, f * 1.6)) if f < 0.5 else _mix(th["frame"], (96, 104, 116), (f - 0.5) * 1.4)
            d.rectangle((i, i, W - 1 - i, H - 1 - i), outline=c)
        sh_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh_ov)
        for k in range(8):
            sd.rectangle((fw + k, fw + k, W - 1 - fw - k, H - 1 - fw - k), outline=(0, 0, 0, int(46 * (1 - k / 8.0))))
        img = Image.alpha_composite(img.convert("RGBA"), sh_ov).convert("RGB")
    elif th["frame"] and fkind == "panel":
        fw = max(8, int(0.016 * W))
        d.rectangle((0, 0, W - 1, H - 1), outline=th["frame"], width=fw)
        gap = fw + max(3, int(0.006 * W))
        d.rectangle((gap, gap, W - 1 - gap, H - 1 - gap), outline=_mix(th["frame"], th["bg"], 0.25), width=max(2, int(0.003 * W)))
    elif th["frame"]:
        fw = max(6, int(0.018 * W))
        for i in range(fw):
            c = _mix(th["frame"], (0, 0, 0), 0.25 * i / fw)
            if i < 2:
                c = _mix(th["frame"], (255, 255, 255), 0.22)
            d.rectangle((i, i, W - 1 - i, H - 1 - i), outline=c)
        for _ in range(70):                       # serat kayu
            x0, y0 = rng.uniform(0, W), rng.uniform(0, fw)
            ln = rng.uniform(0.05, 0.22) * W
            sh = _mix(th["frame"], (0, 0, 0), rng.uniform(0.15, 0.4))
            d.line([(x0, y0), (x0 + ln, y0 + rng.uniform(-1, 1))], fill=sh)
            d.line([(x0, H - 1 - y0), (x0 + ln, H - 1 - y0 + rng.uniform(-1, 1))], fill=sh)
            y1 = rng.uniform(0, H)
            d.line([(y0, y1), (y0 + rng.uniform(-1, 1), y1 + rng.uniform(0.03, 0.12) * H)], fill=sh)
            d.line([(W - 1 - y0, y1), (W - 1 - y0 + rng.uniform(-1, 1), y1 + rng.uniform(0.03, 0.12) * H)], fill=sh)
        sh_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh_ov)
        for k in range(10):                       # bayangan sisi dalam bingkai
            sd.rectangle((fw + k, fw + k, W - 1 - fw - k, H - 1 - fw - k), outline=(0, 0, 0, int(80 * (1 - k / 10.0))))
        img = Image.alpha_composite(img.convert("RGBA"), sh_ov).convert("RGB")
    elif name == "slide":
        bh = max(5, int(0.010 * H))
        bar = Image.linear_gradient("L").rotate(90).resize((W, bh))
        img.paste(Image.composite(Image.new("RGB", (W, bh), (150, 100, 230)), Image.new("RGB", (W, bh), acc), bar), (0, 0))
    elif name == "dark":
        bh = max(3, int(0.006 * H))
        bar = Image.linear_gradient("L").rotate(90).resize((W, bh))
        img.paste(Image.composite(Image.new("RGB", (W, bh), (139, 92, 246)), Image.new("RGB", (W, bh), acc), bar), (0, 0))
    if not split:
        return img
    parts = []
    for k, lay in enumerate(hlayers):
        pt = _make_part(_down(_alpha(lay, op), W, H), k)
        if pt:
            parts.append(pt)
    return img, parts


@lru_cache(maxsize=48)
def _build_base(name, W, H, hero, variant=0):
    return _make_base(name, W, H, hero, False, variant)


@lru_cache(maxsize=6)
def _hero_pack(name, W, H, kind, variant=0):
    """(latar tanpa ilustrasi, bagian-bagian ilustrasi) untuk animasi menggambar."""
    return _make_base(name, W, H, kind, True, variant)


def _make_part(lay, k):
    """Satu bagian ilustrasi (RGBA W x H) -> crop + lapisan garis tepi + peta sapuan (kiri-kanan / atas-bawah / diagonal)."""
    bb = lay.getchannel("A").getbbox()
    if not bb:
        return None
    x0, y0 = max(0, bb[0] - 3), max(0, bb[1] - 3)
    x1, y1 = min(lay.size[0], bb[2] + 3), min(lay.size[1], bb[3] + 3)
    crop = lay.crop((x0, y0, x1, y1))
    w, h = crop.size
    a = crop.getchannel("A")
    band = ImageChops.subtract(a, a.filter(ImageFilter.MinFilter(5)))
    edge = crop.copy()
    edge.putalpha(band)
    hg = Image.linear_gradient("L").rotate(90).resize((w, h))
    vg = Image.linear_gradient("L").resize((w, h))
    g = (hg, vg, ImageChops.add(hg, vg, scale=2.0))[k % 3]
    return {"xy": (x0, y0), "full": crop, "edge": edge, "g": g}


class HeroAnim:
    """Animasi menggambar ilustrasi kartu judul / intro: tiap bagian digambar garis tepinya dulu (menyapu),
    warnanya menyusul; bagian dimulai berurutan. frame(t) -> gambar RGB (t >= durasi: gambar lengkap)."""

    SOFT = 40

    def __init__(self, theme, W, H, text, duration):
        self.W, self.H = int(W), int(H)
        self.kind = pick_hero_varied(text)
        self.base, self.parts = _hero_pack(_theme_name(theme), self.W, self.H, self.kind, hero_variant(text))
        n = len(self.parts)
        self.dur = max(0.6, float(duration))
        self.dpart = max(0.45, self.dur * 0.34)
        self.stag = (self.dur - self.dpart) / (n - 1) if n > 1 else 0.0
        self._pre = None            # (k, gambar RGBA dengan k bagian pertama sudah lengkap)

    def _prefix(self, k):
        if self._pre is None or self._pre[0] > k:
            self._pre = (0, self.base.convert("RGBA"))
        k0, img = self._pre
        for i in range(k0, k):
            p = self.parts[i]
            img.alpha_composite(p["full"], dest=p["xy"])
        self._pre = (k, img)
        return img

    def _mask(self, g, prog):
        top = prog * (255 + self.SOFT)
        lut = [max(0, min(255, int((top - v) * 255 / self.SOFT))) for v in range(256)]
        return g.point(lut)

    def _partial(self, img, p, q):
        st = min(1.0, q / 0.62)
        fl = min(1.0, max(0.0, (q - 0.30) / 0.70))
        st, fl = st * st * (3 - 2 * st), fl * fl * (3 - 2 * fl)
        ms = self._mask(p["g"], st)
        mf = self._mask(p["g"], fl)
        e = p["edge"].copy()
        ea = ImageChops.multiply(ImageChops.multiply(p["edge"].getchannel("A"), ms), ImageChops.invert(mf))
        e.putalpha(ea)
        img.alpha_composite(e, dest=p["xy"])
        if fl > 0:
            f = p["full"].copy()
            f.putalpha(ImageChops.multiply(p["full"].getchannel("A"), mf))
            img.alpha_composite(f, dest=p["xy"])

    def frame(self, t):
        n = len(self.parts)
        done = sum(1 for i in range(n) if t >= i * self.stag + self.dpart)
        img = self._prefix(done).copy()
        for i in range(done, n):
            q = (t - i * self.stag) / self.dpart
            if q <= 0:
                break
            self._partial(img, self.parts[i], q)
        return img.convert("RGB")


def _theme_name(theme):
    t = str(theme or "").strip().lower()
    return t if t in THEMES else DEFAULT_THEME


# ---------------------------------------------------------------- kelas utama
def _put(img, spr, x, y):
    """Tempel sprite RGBA di (x, y). Kanvas RGB: paste biasa; kanvas RGBA (mode overlay): komposit alfa yang benar."""
    if img.mode != "RGBA":
        img.paste(spr, (x, y), spr)
        return
    if spr.mode != "RGBA":
        spr = spr.convert("RGBA")
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(img.width, x + spr.width), min(img.height, y + spr.height)
    if x1 <= x0 or y1 <= y0:
        return
    part = spr.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    img.paste(Image.alpha_composite(img.crop((x0, y0, x1, y1)), part), (x0, y0))


class Board2D:
    """Papan presentasi untuk satu scene. frame(t) -> gambar RGB baru; t = waktu absolut (detik) seperti kata di renderer."""

    FADE_OUT = 0.35

    def __init__(self, spec, W, H, sent_starts=None, base_t=0.0, palette=None, title_sentences=None, title_spec=None, fx=None, overlay=False, stage_ratio=None):
        self.W, self.H = int(W), int(H)
        self.overlay = bool(overlay)       # hybrid: gambar hanya elemen papan di kanvas transparan (latar cerita dari luar)
        nsent = max(1, len(sent_starts or []))
        spec = normalize_board_spec(spec, nsent)
        spec = apply_wadah_options(spec, (fx or {}).get("frame"), (fx or {}).get("steps"))
        if self.overlay:
            spec = dict(spec, camera="off", _stage_ratio=float(stage_ratio or STAGE_RATIO_OVERLAY))      # latar cerita diam: tanpa zoom kamera; papan di atas kepala tokoh (backdrop: stage_ratio penuh)
        if palette and str(palette).lower() in THEMES:
            spec = dict(spec, theme=str(palette).lower())
        self.spec = spec
        self.theme = THEMES[spec["theme"]]
        for k_ in ("text_anim", "counter", "cursor", "pop"):      # pengaturan dari proyek/scene menimpa spesifikasi
            v_ = (fx or {}).get(k_)
            if v_ not in (None, ""):
                spec[k_] = board_fx.norm_anim(v_) if k_ == "text_anim" else board_fx.norm_bool(v_, True)
        self.slide_mode = bool((fx or {}).get("slide"))       # layar bergantian (geser) + efek panah antar layar
        _en = fx_cv.norm_enter((fx or {}).get("enter"))       # cara kartu masuk (pop | flip | fold | blur | none)
        if _en:
            spec["enter"] = _en
        _po = fx_cv.norm_post((fx or {}).get("post"))         # tampilan film papan: vignette, grain, blur, blend
        if _po:
            spec["post"] = _po
        self.post_cfg = None if self.overlay else (spec.get("post") or None)      # overlay: efek film dipasang pada hasil gabungan (hybrid2d)
        self.slide_arrows = []
        if self.slide_mode:
            _sp, self.slide_arrows = slideify_spec(spec)
            spec["elements"] = _sp["elements"]
            spec["camera"] = "off"                              # elemen sudah besar: tanpa zoom kamera
        self.strip_n = len({e["slide"] for e in spec["elements"] if e["type"] in SLIDE_BODY}) if self.slide_mode else 0
        if self.strip_n >= 2:
            spec["_strip"] = True                               # sisakan pita di bawah papan untuk strip langkah
        paged = self.overlay and not self.slide_mode and float(spec["_stage_ratio"]) <= STAGE_RATIO_OVERLAY
        if paged:
            spec = _paginate_overlay(spec)
            self.spec = spec
        self.items, self.stage = layout_board(spec, self.W, self.H)
        if paged:
            for it in self.items:
                it["_lo"] = int(OVERLAY_MIN_FONT * self.W)
        for it in self.items:
            it["pad"] = max(4, int((0.034 if self.theme.get("soft") else 0.012) * self.W))
            own = it.get("fx") or {}
            it["fx_eff"] = {"anim": own.get("anim") or spec["text_anim"],
                            "counter": spec["counter"] if own.get("counter") is None else own["counter"],
                            "cursor": spec["cursor"], "dur": 2.0}
            it["pop_in"] = (bool(spec.get("pop", True)) or it.get("enter") == "pop") and it["type"] in ("box", "photo", "step")
            mode = it.get("enter") or spec.get("enter") or "pop"
            if mode == "none":
                it["pop_in"] = False
            it["enter_eff"] = mode if (mode in ("flip", "fold", "blur") and it["type"] in ENTER_TYPES) else None
            if it["enter_eff"]:
                it["pop_in"] = False                        # satu efek masuk saja per kartu
        self.sent_starts = list(sent_starts or [base_t])
        self.base_t = float(base_t)
        self.base = self._make_base()
        self.cam_kf = []
        # kartu judul: latar + ilustrasi tengah yang menyesuaikan tema judul scene (+ teks elemen kalimat pertama)
        _parts = [str(x) for x in (title_sentences or []) if str(x).strip()]
        _parts += [str(e.get("text") or e.get("caption") or "") for e in self.spec["elements"]
                   if e.get("sentence", 0) == 0 and e["type"] in ("title", "text", "box", "chart", "diagram")]
        self.hero_kind = pick_hero_varied(" ".join(_parts))
        self.title_base = _build_base(self.spec["theme"], self.W, self.H, self.hero_kind, hero_variant(" ".join(_parts)))
        self._hero_text = " ".join(_parts)
        self.hero_anim = None
        self.title_scene = None          # diisi saat fit_title_timeline: ilustrasi kartu judul digambar bertahap
        self._title_end = 0.0
        self._schedule()

    # ---- latar papan
    def _make_base(self):
        return _build_base(self.spec["theme"], self.W, self.H, False).copy()

    # ---- jadwal
    def _schedule(self):
        starts = self.sent_starts
        ends = [starts[i + 1] if i + 1 < len(starts) else starts[i] + 8.0 for i in range(len(starts))]
        per = {}
        for it in sorted(self.items, key=lambda o: (o["type"] in ("arrow", "highlight"), o["idx"])):
            per.setdefault(max(0, min(len(starts) - 1, it["sentence"])), []).append(it)
        for k, group in per.items():
            span = max(0.8, ends[k] - starts[k])
            base_dur = []
            for it in group:
                tp = it["type"]
                _cnt = bool((it.get("fx_eff") or {}).get("counter"))
                _nums = _cnt and any(board_fx.has_countable(x) for x in (it.get("items") or []) + [it.get("text") or ""]
                                     + [c for r_ in (it.get("rows") or []) for c in r_])
                if tp == "list":
                    d = (0.8 if _nums else 0.5) * len(it["items"]) + 0.5
                elif tp == "table":
                    d = 0.45 * (len(it["rows"]) + 1) + (1.7 if _nums else 0.9)
                elif tp == "chart":
                    d = min(3.4, 2.0 + 0.14 * len(it.get("labels") or it.get("points") or []))
                elif tp == "diagram":
                    d = min(3.8, 1.8 + 0.35 * len(it.get("items") or []))
                elif tp in ("arrow", "highlight"):
                    d = 0.9
                elif tp == "title":
                    d = max(1.0, len(it["text"]) * 0.05)
                else:
                    d = max(0.9, len(it.get("text", "")) * 0.04)
                    if _nums:
                        d = max(d, 1.9)        # angka berhitung naik butuh waktu cukup agar terbaca
                if tp == "title" and _nums:
                    d = max(d, 1.9)
                base_dur.append(d)
            stagger = 0.4
            need = 0.1 + stagger * (len(group) - 1) + max(base_dur)
            f = min(1.0, max(0.35, 0.9 * span / need))
            for n, (it, d) in enumerate(zip(group, base_dur)):
                it["t0"] = starts[k] + 0.10 * f + stagger * f * n
                it["dur"] = max(0.3, d * f)
                if it.get("fx_eff"):
                    it["fx_eff"]["dur"] = it["dur"]
        # kartu foto: setelah kartu berikutnya muncul, kartu sebelumnya diredupkan (fokus pindah ke yang baru)
        for sl in {i["slide"] for i in self.items if i["type"] == "photo"}:
            cards = sorted([i for i in self.items if i["slide"] == sl and i["type"] == "photo"], key=lambda o: o["idx"])
            for a_, b_ in zip(cards, cards[1:]):
                a_["_next_t0"] = b_["t0"]
        # isi wadah: muncul bergantian di tempat yang sama; isi lama hilang saat isi berikutnya muncul
        for fr_ in [i for i in self.items if i["type"] == "frame"]:
            kids_ = sorted([i for i in self.items if i.get("_in") is fr_], key=lambda o: o["t0"])
            for a_, b_ in zip(kids_, kids_[1:]):
                a_["_swap_t0"] = b_["t0"]
        # layar: layar berikutnya menghapus papan sebelumnya
        first = {}
        for it in self.items:
            first[it["slide"]] = min(first.get(it["slide"], 1e9), it["t0"])
        order = sorted(first)
        self._slide_end = {s: (first[order[i + 1]] if i + 1 < len(order) else None) for i, s in enumerate(order)}
        self._slide_first = first
        # mode slide: jendela geser antar layar berurutan (layar lama keluar ke kiri, layar baru masuk dari kanan)
        self._tr, self._tr_in, self._tr_out = [], {}, {}
        if self.slide_mode:
            by_t = sorted(first, key=lambda s_: first[s_])
            arrows = {(a_["a"], a_["b"]): a_ for a_ in self.slide_arrows}
            for i, a_ in enumerate(by_t[:-1]):
                b_ = by_t[i + 1]
                gap = (first[by_t[i + 2]] - first[b_]) if i + 2 < len(by_t) else 1e9
                ar = arrows.get((a_, b_))
                dur = max(0.25, min(SLIDE_DUR, 0.8 * gap))
                tr = {"t0": first[b_], "dur": dur, "out": a_, "in": b_, "arrow": ar}
                self._tr.append(tr)
                self._tr_in[b_], self._tr_out[a_] = tr, tr
        try:
            self._build_camera()
        except Exception as exc:       # noqa: BLE001  kamera gagal -> papan tetap diam
            print(f"[board2d] kamera virtual gagal: {exc}", flush=True)
            self.cam_kf = []

    # ---- kamera virtual: zoom/pan halus ke elemen yang sedang dibahas, kembali ke tampilan penuh saat ganti layar
    @staticmethod
    def _union(rects):
        return (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))

    def _focus_rect(self, group):
        rects = [it["rect"] for it in group if it["type"] not in ("arrow", "highlight", "title", "step") and it.get("rect")]
        if not rects:
            for it in group:
                if it["type"] == "arrow":
                    rects += [it[k]["rect"] for k in ("_s", "_d") if isinstance(it.get(k), dict) and it[k].get("rect")]
                elif it["type"] == "highlight" and it.get("trect"):
                    rects.append(tuple(it["trect"]))
        return self._union(rects) if rects else None

    def _cam_state(self, rect, bottom, smax):
        """(x0, y0, skala) jendela kamera yang memuat `rect`; (0, 0, 1) = tampilan penuh."""
        W, H = float(self.W), float(self.H)
        ov = (0.0, 0.0, 1.0)
        if rect is None or smax <= 1.04:
            return ov
        bw, bh = max(1.0, rect[2] - rect[0]), max(1.0, rect[3] - rect[1])
        s = min(smax, W / (bw * 1.25), H / (bh * 1.4))
        cx, cy = (rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0
        m = 0.012 * W
        while s >= 1.04:
            w, h = W / s, H / s
            x0 = min(max(cx - w / 2.0, 0.0), W - w)
            y0 = min(max(cy - h / 2.0, 0.0), H - h)
            y0 = min(max(y0, bottom - CAM_LIMIT * H / s), H - h)
            if rect[1] >= y0 + m and rect[3] <= y0 + h - m and rect[0] >= x0 + m and rect[2] <= x0 + w - m \
                    and (bottom - y0) * s <= CAM_LIMIT * H + 1:
                return (x0, y0, s)
            s -= 0.02
        return ov

    def _build_camera(self):
        smax = CAMERA_MODES.get(self.spec.get("camera", "normal"), 1.0)
        self.cam_kf = []
        if smax <= 1.04 or not self.items:
            return
        ov = (0.0, 0.0, 1.0)
        kf = []

        def add(t, st):
            kf.append((max(t, kf[-1][0]) if kf else t, st))

        for sl in sorted(self._slide_first):
            body = [i for i in self.items if i["slide"] == sl and i.get("rect")]
            if not body:
                continue
            bottom = max(i["rect"][3] for i in body if i["type"] not in ("arrow", "highlight")) \
                if any(i["type"] not in ("arrow", "highlight") for i in body) else 0.0
            add(self._slide_first[sl], ov)
            cur = ov
            groups = {}
            for it in body:
                groups.setdefault(it["sentence"], []).append(it)
            titles = [i for i in body if i["type"] == "title"]
            prev = None
            for _k, grp in sorted(groups.items(), key=lambda kv: min(i["t0"] for i in kv[1])):
                t_g = min(i["t0"] for i in grp)
                # jendela kamera memuat: elemen kalimat ini + kalimat sebelumnya (alur tetap terlihat) + judul layar (tidak terpotong)
                rs = [self._focus_rect(grp), prev] + [i["rect"] for i in titles if i["t0"] <= t_g]
                rs = [r for r in rs if r]
                tgt = self._cam_state(self._union(rs) if rs else None, bottom, smax)
                prev = self._focus_rect(grp)
                ta = t_g - 0.05
                add(ta, cur)
                add(ta + CAM_MOVE, tgt)
                cur = tgt
            end = self._slide_end.get(sl)
            if end is not None and cur != ov:
                add(end - 0.5, cur)
                add(end, ov)
        self.cam_kf = kf if any(st[2] > 1.0 for _t, st in kf) else []

    def _cam_at(self, t):
        kf = self.cam_kf
        if not kf or t <= kf[0][0]:
            return (0.0, 0.0, 1.0)
        for i in range(len(kf) - 1):
            t0, a = kf[i]
            t1, b = kf[i + 1]
            if t0 <= t < t1:
                u = (t - t0) / (t1 - t0)
                u = u * u * (3.0 - 2.0 * u)
                return tuple(a[j] + (b[j] - a[j]) * u for j in range(3))
        return kf[-1][1]

    def _apply_camera(self, img, t):
        x0, y0, s = self._cam_at(t)
        if s <= 1.003:
            return img
        return img.transform((self.W, self.H), Image.AFFINE, (1.0 / s, 0.0, x0, 0.0, 1.0 / s, y0), resample=Image.BICUBIC)

    def _final(self, it):
        if it["_final"] is None:
            it["_final"] = render_item(it, 1.0, self.theme, self.W)
        return it["_final"]

    def frame(self, t):
        img = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0)) if self.overlay else self.base.copy()
        body = [i for i in self.items if i["type"] != "highlight"]
        marks = [i for i in self.items if i["type"] == "highlight"]
        for it in body + marks:
            if t < it["t0"]:
                continue
            end = None if self.slide_mode else self._slide_end.get(it["slide"])
            dx = 0
            if self.slide_mode:
                dx = self._slide_dx(it["slide"], t)
                if dx is None:
                    continue
            fade = 1.0
            if end is not None:
                if t >= end + self.FADE_OUT:
                    continue
                if t >= end:
                    fade = 1.0 - (t - end) / self.FADE_OUT
            p = (t - it["t0"]) / it["dur"]
            soft = bool(self.theme.get("soft")) and it["type"] not in ("highlight", "arrow")
            pe = 1.0 - (1.0 - _clamp(p)) ** 3 if soft else p         # tema halus: easing keluar (cepat lalu melambat)
            spr = self._final(it) if p >= 1.0 else render_item(it, max(pe, 1e-3), self.theme, self.W)
            _nx = it.get("_next_t0")
            _sw = it.get("_swap_t0")
            if _sw is not None and t >= _sw:
                fade = fade * (1.0 - _clamp((t - _sw) / 0.3))
                if fade <= 0.0:
                    continue
            if _nx is not None and t >= _nx:
                fade = fade * (1.0 - 0.45 * _clamp((t - _nx) / 0.6))
            rise = 0
            if soft and p < 1.0:                                      # muncul memudar sambil naik pelan
                u = _clamp(p / 0.55)
                fade = fade * u * u * (3.0 - 2.0 * u)
                rise = int((1.0 - u) ** 3 * 0.03 * self.H)
            if fade < 1.0:
                spr = _alpha(spr, fade)
            ox, oy = it["rect"][0] - it["pad"], it["rect"][1] - it["pad"] + rise
            if it.get("enter_eff") and p < 0.34:       # kartu berputar / membuka / fokus (OpenCV, cadangan Pillow)
                res = fx_cv.enter_sprite(spr, it["enter_eff"], p / 0.34)
                if res is None:
                    continue
                spr, ddx, ddy = res
                ox, oy = ox + ddx, oy + ddy
            if it.get("pop_in") and p < 0.34:        # kotak muncul membesar dengan pantulan kecil
                sc_ = board_fx.pop_scale(p)
                sw, sh = max(2, int(spr.width * sc_)), max(2, int(spr.height * sc_))
                spr = spr.resize((sw, sh), Image.LANCZOS)
                ox, oy = ox + (it["rect"][2] - it["rect"][0] + 2 * it["pad"] - sw) // 2, oy + (it["rect"][3] - it["rect"][1] + 2 * it["pad"] - sh) // 2
            _put(img, spr, ox + dx, oy)
            if it["type"] == "arrow" and p >= 1.0 and it.get("path"):
                self._packets(img, it, t - (it["t0"] + it["dur"]), fade, dx)
        if self.slide_mode:
            self._draw_step_strip(img, t)
        if self.post_cfg:
            try:
                img = fx_cv.post(img.convert("RGB"), self.post_cfg, t)
            except Exception as exc:       # noqa: BLE001  efek gagal -> papan tampil apa adanya
                print(f"[board2d] efek tampilan gagal: {exc!r}", flush=True)
                self.post_cfg = None
        return self._apply_camera(img, t) if self.cam_kf else img

    # ---- mode slide: geser antar layar + efek panah
    @staticmethod
    def _ease(u):
        u = _clamp(u)
        return u * u * (3.0 - 2.0 * u)

    def _slide_dx(self, slide, t):
        """Geseran horizontal (px) layar `slide` pada waktu t; None = layar sudah keluar sepenuhnya."""
        tr = self._tr_in.get(slide)
        if tr and tr["t0"] <= t < tr["t0"] + tr["dur"]:
            return int(round((1.0 - self._ease((t - tr["t0"]) / tr["dur"])) * self.W))
        tr = self._tr_out.get(slide)
        if tr and t >= tr["t0"]:
            u = (t - tr["t0"]) / tr["dur"]
            return None if u >= 1.0 else -int(round(self._ease(u) * self.W))
        return 0

    def _draw_step_strip(self, img, t):
        """Strip langkah tipis di bawah papan: satu titik per layar, penanda aktif bergeser mengikuti slide.
        Konektor antar titik terisi saat geser; panah antar-layar dari spesifikasi jadi kepala panah di konektornya
        (label panah tampil kecil di atasnya bila muat). Tidak menutupi isi slide."""
        n = self.strip_n
        if n < 2 or t < min(self._slide_first.values()):
            return
        W, H, th = self.W, self.H, self.theme
        hs, S = int(STRIP_H * H), 3
        pos = 0.0
        for tr in self._tr:
            if t >= tr["t0"]:
                pos = tr["out"] + self._ease((t - tr["t0"]) / tr["dur"])
        sp = min(0.10 * W, 0.84 * W / (n - 1))
        r = max(3.0, min(0.0115 * W, sp * 0.2))
        xs = [W / 2.0 + (i - (n - 1) / 2.0) * sp for i in range(n)]
        cy = hs / 2.0
        ink, acc, bg = tuple(th["ink"]), tuple(th["accent"]), tuple(th["bg"])
        arrows = {(a["a"], a["b"]): a for a in self.slide_arrows}
        lw = max(2, int(0.0045 * W * S))
        im = Image.new("RGBA", (W * S, hs * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i in range(n - 1):
            x0, x1, y = (xs[i] + r * 1.7) * S, (xs[i + 1] - r * 1.7) * S, cy * S
            d.line([(x0, y), (x1, y)], fill=ink + (80,), width=lw)
            prog = _clamp(pos - i)
            if prog > 0:
                d.line([(x0, y), (x0 + (x1 - x0) * prog, y)], fill=acc + (255,), width=lw + S)
            ar = arrows.get((i, i + 1))
            if ar:
                hl = r * 1.1 * S
                head = [(x1 - hl, y - hl), (x1 + hl * 0.15, y), (x1 - hl, y + hl)]
                d.line(head, fill=(acc if prog >= 0.98 else ink) + ((255,) if prog >= 0.98 else (110,)), width=lw + S, joint="curve")
                lab = str(ar.get("label") or "")[:10]
                if lab:
                    f = _font(th["body_font"], int(0.024 * W * S))
                    if f.getlength(lab) <= (x1 - x0) * 1.15:
                        d.text(((x0 + x1) / 2.0 - f.getlength(lab) / 2.0, y - r * 1.5 * S - 0.026 * W * S), lab, font=f, fill=ink + (190,))
        for i, x in enumerate(xs):
            if pos >= i - 1e-6:
                d.ellipse((( x - r) * S, (cy - r) * S, (x + r) * S, (cy + r) * S), fill=acc + (255,))
            else:
                d.ellipse(((x - r) * S, (cy - r) * S, (x + r) * S, (cy + r) * S), fill=bg + (255,), outline=ink + (120,), width=lw)
        fi = min(int(pos), n - 1)
        px = xs[fi] + (xs[min(n - 1, fi + 1)] - xs[fi]) * (pos - fi)
        R = r * 1.75
        d.ellipse(((px - R) * S, (cy - R) * S, (px + R) * S, (cy + R) * S), outline=acc + (255,), width=lw)
        strip = im.resize((W, hs), Image.LANCZOS)
        _put(img, strip, 0, self.stage[3])

    # ---- paket data yang meluncur di sepanjang panah (setelah panah selesai digambar)
    PKT_PERIOD = 1.7          # detik per lintasan
    PKT_GAP = 0.9             # jeda diam antar lintasan (detik)

    def _packets(self, img, it, tt, fade, dx=0):
        path = it["path"]
        cum = it.get("_cum")
        if cum is None:
            cum = [0.0]
            for a, b in zip(path, path[1:]):
                cum.append(cum[-1] + math.dist(a, b))
            it["_cum"] = cum
        total = cum[-1]
        if total < 4:
            return
        cyc = self.PKT_PERIOD + self.PKT_GAP
        col = _item_color(it, self.theme, default="orange") if it.get("color") else self.theme["accent"]
        W = self.W
        r = 0.011 * W
        for k, (lag, size, alpha) in enumerate(((0.0, 1.0, 1.0), (0.07, 0.72, 0.55), (0.14, 0.5, 0.3))):
            u = ((tt - lag * self.PKT_PERIOD) % cyc) / self.PKT_PERIOD
            if tt - lag * self.PKT_PERIOD < 0 or u > 1.0:
                continue
            e = u * u * (3 - 2 * u)                       # ease in-out
            d = e * (total - 0.035 * W)                   # berhenti sebelum kepala panah
            i = max(1, next((j for j, c in enumerate(cum) if c >= d), len(cum) - 1))
            seg = (cum[i] - cum[i - 1]) or 1.0
            f = (d - cum[i - 1]) / seg
            x = path[i - 1][0] + (path[i][0] - path[i - 1][0]) * f
            y = path[i - 1][1] + (path[i][1] - path[i - 1][1]) * f
            fa = min(1.0, u / 0.12, (1.0 - u) / 0.12) * alpha * fade
            if fa <= 0:
                continue
            rr = r * size
            S = 4
            box = int(rr * 3) + 2
            tile = Image.new("RGBA", (box * 2 * S, box * 2 * S), (0, 0, 0, 0))
            dt = ImageDraw.Draw(tile)
            c0 = box * S
            gr_ = rr * 2.1 * S
            dt.ellipse((c0 - gr_, c0 - gr_, c0 + gr_, c0 + gr_), fill=col + (int(60 * fa),))
            rs = rr * S
            dt.ellipse((c0 - rs, c0 - rs, c0 + rs, c0 + rs), fill=col + (int(255 * fa),),
                       outline=self.theme["bg"] + (int(255 * fa),), width=max(1, S))
            tile = tile.resize((box * 2, box * 2), Image.LANCZOS)
            _put(img, tile, int(x) + dx - box, int(y) - box)

    # ---- kartu judul: papan kosong (teks judul scene digambar renderer di atasnya)
    def fit_title_timeline(self, total):
        """Jadwal menggambar ilustrasi kartu judul: selesai sekitar 80% durasi fase judul (maks 4 detik)."""
        try:
            dur = min(4.0, max(1.0, 0.8 * float(total)))
            self.hero_anim = HeroAnim(self.spec["theme"], self.W, self.H, self._hero_text, dur)
            self.title_scene = self.hero_anim
            self._title_end = dur
        except Exception as exc:       # noqa: BLE001  gagal -> kartu judul diam
            print(f"[board2d] animasi kartu judul gagal: {exc}", flush=True)
            self.hero_anim, self.title_scene, self._title_end = None, None, 0.0

    def title_frame(self, t=None):
        if self.hero_anim is not None:
            return self.hero_anim.frame(1e9 if t is None else max(0.0, float(t)))
        return self.title_base.copy()

    # ---- area animasi per kalimat: zoom pelan ke elemen utama yang sedang dijelaskan
    def anim_areas(self, sentences):
        """Latar 2D tanpa efek zoom area (papan presentasi tetap diam, elemen hanya muncul bertahap)."""
        return []


def theme_image(W, H, theme=None, text=None):
    """Gambar diam latar intro: papan bertema + ilustrasi yang menyesuaikan tema `text` (teks intro)."""
    return _build_base(_theme_name(theme), int(W), int(H), pick_hero_varied(text), hero_variant(text)).copy()
