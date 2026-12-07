"""Seni vektor untuk stiker: ikon flat dan karakter maskot (semua digambar kode, tanpa file gambar).

Memakai primitif scene2d (S = bentuk terisi, L = garis tebal, koordinat lokal: lebar = 1) dan scene2d.render_shapes,
jadi gaya sama dengan latar 2D. Semua fungsi menghasilkan RGBA dan di-cache.

  render_icon(nama, px, color=None, p=None)  -> RGBA px x px (ikon di tengah); p = 0..1 animasi menggambar
  render_mascot(...)                         -> RGBA karakter (ekspresi, mulut mengikuti suara, kedip, pose)
"""
import math
from functools import lru_cache

from PIL import Image

from . import scene2d
from .scene2d import ell, L, rect, S, shade, _dome, _star

_PAL = scene2d.PALETTES["day"]
WHITE = (255, 255, 255)
INK = (44, 40, 52)


def _poly_arc(cx, cy, r, a0, a1, n=18):
    """Titik busur (derajat; sumbu y ke bawah, 270 = atas)."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def _ring(cx, cy, rx, ry, color, lw, n=40):
    pts = ell(cx, cy, rx, ry, n)
    return L(pts + [pts[0]], color, lw)


def _rot90(pts, k):
    """Putar titik (koordinat 0..1) k x 90 derajat searah jarum jam di sekitar (0.5, 0.5)."""
    out = pts
    for _ in range(k % 4):
        out = [(1.0 - y, x) for x, y in out]
    return out


# ---------------------------------------------------------------- ikon
def _i_check(c, ctx):
    return [S(ell(.5, .5, .46, .46, 48), c), L([(.27, .52), (.43, .68), (.74, .34)], WHITE, .11)]


def _i_cross(c, ctx):
    return [S(ell(.5, .5, .46, .46, 48), c), L([(.33, .33), (.67, .67)], WHITE, .105), L([(.67, .33), (.33, .67)], WHITE, .105)]


def _i_question(c, ctx):
    arc = _poly_arc(.5, .36, .15, 180, 405, 20)
    return [S(ell(.5, .5, .46, .46, 48), c),
            L(arc + [(.5, .56), (.5, .60)], WHITE, .085), S(ell(.5, .74, .052, .052, 16), WHITE)]


def _i_alert(c, ctx):
    return [S([(.5, .07), (.96, .88), (.04, .88)], shade(c, .78)), S([(.5, .14), (.89, .83), (.11, .83)], c),
            L([(.5, .38), (.5, .60)], INK, .085), S(ell(.5, .72, .05, .05, 16), INK)]


def _i_bulb(c, ctx):
    out = []
    for a in (-150, -120, -90, -60, -30):
        r0, r1 = .40, .50
        pa = math.radians(a)
        out.append(L([(.5 + r0 * math.cos(pa), .36 + r0 * math.sin(pa)), (.5 + r1 * math.cos(pa), .36 + r1 * math.sin(pa))],
                     shade(c, .95), .035, emit=True))
    out += [S(ell(.5, .38, .25, .26, 40), c, emit=True), S([(.37, .56), (.63, .56), (.58, .76), (.42, .76)], c),
            S(rect(.39, .74, .61, .80), (150, 156, 168)), S(rect(.42, .81, .58, .87), (110, 116, 128)),
            L([(.44, .50), (.5, .40), (.56, .50)], (240, 150, 40), .03), S(ell(.40, .27, .045, .07, 12), (255, 252, 214))]
    return out


def _i_magnifier(c, ctx):
    return [L([(.64, .64), (.90, .90)], (90, 64, 50), .13),
            S(ell(.42, .42, .34, .34, 48), c), S(ell(.42, .42, .26, .26, 48), (214, 238, 252)),
            S(ell(.33, .32, .07, .045, 12), WHITE)]


def _i_clock(c, ctx):
    out = [S(ell(.5, .5, .46, .46, 48), c), S(ell(.5, .5, .38, .38, 48), (250, 250, 252))]
    for k in range(12):
        a = math.radians(30 * k)
        out.append(L([(.5 + .30 * math.sin(a), .5 - .30 * math.cos(a)), (.5 + .35 * math.sin(a), .5 - .35 * math.cos(a))], INK, .02))
    out += [L([(.5, .5), (.5, .24)], INK, .04), L([(.5, .5), (.68, .58)], INK, .04), S(ell(.5, .5, .035, .035, 12), (214, 70, 70))]
    return out


def _i_chart_up(c, ctx):
    g = (62, 170, 92)
    return [S(rect(.10, .62, .30, .90), c), S(rect(.38, .46, .58, .90), shade(c, 1.1)), S(rect(.66, .30, .86, .90), shade(c, 1.2)),
            L([(.10, .46), (.38, .30), (.54, .38), (.84, .10)], g, .06), S([(.94, .04), (.74, .08), (.90, .26)], g)]


def _i_chart_down(c, ctx):
    r = (214, 70, 70)
    return [S(rect(.10, .30, .30, .90), shade(c, 1.2)), S(rect(.38, .46, .58, .90), shade(c, 1.1)), S(rect(.66, .62, .86, .90), c),
            L([(.10, .12), (.38, .32), (.54, .24), (.84, .54)], r, .06), S([(.94, .62), (.72, .58), (.86, .40)], r)]


def _i_lock(c, ctx):
    sh = _poly_arc(.5, .36, .17, 180, 360, 14)
    return [L([(.33, .50), (.33, .36)] + sh[1:-1] + [(.67, .36), (.67, .50)], (140, 146, 158), .075),
            S(rect(.20, .46, .80, .92), c), S(rect(.20, .46, .80, .54), shade(c, 1.15)),
            S(ell(.5, .66, .06, .06, 16), INK), S([(.47, .68), (.53, .68), (.55, .80), (.45, .80)], INK)]


def _i_key(c, ctx):
    return [_ring(.30, .34, .17, .17, c, .10), L([(.43, .47), (.88, .88)], c, .085), L([(.72, .72), (.64, .80)], c, .07),
            L([(.82, .82), (.74, .90)], c, .07)]


def _i_shield(c, ctx):
    pts = [(.5, .05), (.90, .19), (.86, .56), (.5, .95), (.14, .56), (.10, .19)]
    return [S(pts, shade(c, .78)), S([(.5, .05), (.90, .19), (.86, .56), (.5, .95)], c),
            L([(.32, .48), (.46, .62), (.70, .34)], WHITE, .09)]


def _i_target(c, ctx):
    out = []
    for r, col in ((.46, c), (.37, WHITE), (.27, c), (.17, WHITE), (.08, c)):
        out.append(S(ell(.5, .5, r, r, 48), col))
    out += [L([(.5, .5), (.90, .10)], (70, 70, 84), .035), S([(.92, .06), (.80, .10), (.90, .20)], (232, 190, 60)),
            S([(.78, .08), (.70, .12), (.76, .18)], (214, 70, 70))]
    return out


def _i_star(c, ctx):
    return [S(_star(.5, .54, .48, 5), shade(c, .8)), S(_star(.5, .54, .40, 5), c, emit=True)]


def _i_bell(c, ctx):
    body = [(.20, .74), (.27, .52), (.35, .30), (.50, .22), (.65, .30), (.73, .52), (.80, .74)]
    return [S(ell(.5, .16, .05, .05, 12), shade(c, .8)), S(body, c), S(rect(.15, .72, .85, .80), shade(c, .85)),
            S(ell(.5, .87, .09, .07, 16), shade(c, .8)), S([(.34, .34), (.40, .30), (.34, .62)], shade(c, 1.4))]


def _i_mail(c, ctx):
    return [S(rect(.06, .22, .94, .80), c), L([(.06, .24), (.5, .58), (.94, .24)], shade(c, .62), .035),
            L([(.06, .78), (.38, .50)], shade(c, .8), .02), L([(.94, .78), (.62, .50)], shade(c, .8), .02),
            S(ell(.86, .24, .11, .11, 20), (226, 70, 70))]


def _i_flag(c, ctx):
    return [L([(.20, .08), (.20, .96)], (110, 80, 56), .05), S([(.20, .12), (.86, .12), (.70, .30), (.86, .48), (.20, .48)], c),
            S([(.20, .12), (.86, .12), (.80, .20), (.20, .20)], shade(c, 1.25))]


def _i_rocket(c, ctx):
    red = (222, 70, 70)
    return [S([(.42, .64), (.58, .64), (.5, .97)], (250, 160, 40), emit=True), S([(.46, .64), (.54, .64), (.5, .84)], (255, 226, 110), emit=True),
            S([(.34, .46), (.18, .68), (.18, .80), (.34, .66)], red), S([(.66, .46), (.82, .68), (.82, .80), (.66, .66)], red),
            S([(.5, .03), (.63, .16), (.69, .38), (.67, .64), (.33, .64), (.31, .38), (.37, .16)], (244, 246, 250)),
            S([(.5, .03), (.63, .16), (.37, .16)], red), S(ell(.5, .36, .085, .085, 20), (90, 150, 220)),
            S(ell(.5, .36, .05, .05, 16), (190, 226, 250))]


def _i_trophy(c, ctx):
    d = shade(c, .72)
    return [L([(.28, .18), (.12, .20), (.12, .36), (.31, .42)], d, .05), L([(.72, .18), (.88, .20), (.88, .36), (.69, .42)], d, .05),
            S([(.26, .10), (.74, .10), (.69, .42), (.58, .55), (.42, .55), (.31, .42)], c), S([(.30, .13), (.38, .13), (.36, .40), (.34, .40)], shade(c, 1.35)),
            S(rect(.45, .55, .55, .70), d), S(rect(.30, .70, .70, .82), shade(c, .8)), S(rect(.24, .82, .76, .92), d)]


def _i_arrow(k):
    def build(c, ctx):
        pts = [(.06, .38), (.54, .38), (.54, .14), (.94, .5), (.54, .86), (.54, .62), (.06, .62)]
        return [S(_rot90(pts, k), c)]
    return build


def _i_chat(c, ctx):
    return [S(ell(.5, .42, .45, .33, 48), c), S([(.24, .60), (.16, .92), (.50, .70)], c),
            S(ell(.30, .42, .045, .045, 12), WHITE), S(ell(.50, .42, .045, .045, 12), WHITE), S(ell(.70, .42, .045, .045, 12), WHITE)]


def _i_pin(c, ctx):
    return [S([(.24, .42), (.76, .42), (.5, .96)], c), S(ell(.5, .36, .29, .29, 40), c), S(ell(.5, .36, .12, .12, 20), WHITE)]


def _i_sparkle(c, ctx):
    def star4(cx, cy, r):
        k = r * .26
        return [(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k), (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)]
    return [S(star4(.46, .54, .42), c, emit=True), S(star4(.82, .18, .15), shade(c, 1.2), emit=True), S(star4(.16, .84, .12), shade(c, 1.2), emit=True)]


def _i_flame(c, ctx):
    outer = [(.50, .03), (.62, .22), (.76, .42), (.82, .62), (.74, .84), (.50, .97), (.26, .84), (.18, .62), (.26, .44), (.36, .34), (.40, .18)]
    inner = [(.50, .40), (.62, .58), (.66, .76), (.50, .93), (.34, .76), (.38, .58)]
    return [S(outer, c, emit=True), S(inner, (255, 214, 82), emit=True), S([(.5, .62), (.57, .76), (.5, .90), (.43, .76)], (255, 246, 190), emit=True)]


def _i_bolt(c, ctx):
    return [S([(.60, .03), (.20, .56), (.46, .56), (.36, .97), (.82, .38), (.54, .38)], c, emit=True)]


def _i_eye(c, ctx):
    top = [(.05 + .90 * i / 16, .5 - .27 * math.sin(math.pi * i / 16)) for i in range(17)]
    bot = [(.95 - .90 * i / 16, .5 + .27 * math.sin(math.pi * i / 16)) for i in range(1, 16)]
    return [S(top + bot, WHITE), L(top + bot + [top[0]], INK, .03), S(ell(.5, .5, .2, .2, 28), c), S(ell(.5, .5, .1, .1, 20), INK),
            S(ell(.56, .43, .045, .045, 12), WHITE)]


def _i_hourglass(c, ctx):
    return [S([(.22, .10), (.78, .10), (.54, .50), (.78, .90), (.22, .90), (.46, .50)], (206, 232, 248)),
            S([(.30, .15), (.70, .15), (.53, .41), (.47, .41)], c), S([(.28, .86), (.72, .86), (.58, .66), (.42, .66)], c),
            S(rect(.14, .03, .86, .11), (120, 86, 60)), S(rect(.14, .89, .86, .97), (120, 86, 60))]


def _i_calendar(c, ctx):
    out = [S(rect(.10, .16, .90, .92), (250, 250, 252)), S(rect(.10, .16, .90, .38), c),
           L([(.30, .08), (.30, .24)], INK, .05), L([(.70, .08), (.70, .24)], INK, .05)]
    for r in range(2):
        for k in range(3):
            out.append(S(rect(.20 + k * .24, .48 + r * .21, .32 + k * .24, .58 + r * .21), shade(c, 1.3) if (r + k) % 2 else (200, 206, 218)))
    return out


def _i_cart(c, ctx):
    return [L([(.04, .12), (.18, .12), (.30, .62), (.82, .62)], INK, .05), S([(.20, .26), (.94, .26), (.84, .56), (.30, .56)], c),
            L([(.44, .28), (.46, .54)], shade(c, 1.35), .02), L([(.62, .28), (.62, .54)], shade(c, 1.35), .02),
            S(ell(.38, .82, .07, .07, 16), INK), S(ell(.76, .82, .07, .07, 16), INK)]


def _i_plus(c, ctx):
    return [S(ell(.5, .5, .46, .46, 48), c), L([(.5, .26), (.5, .74)], WHITE, .11), L([(.26, .5), (.74, .5)], WHITE, .11)]


def _i_wifi(c, ctx):
    out = [S(ell(.5, .82, .07, .07, 16), c)]
    for r in (.24, .42, .60):
        out.append(L(_poly_arc(.5, .86, r, 225, 315, 14), c, .07))
    return out


# nama -> (rasio tinggi/lebar, warna utama, builder, kata kunci)
ICONS = {
    "check":     (1.0, (62, 170, 92), _i_check, "benar selesai berhasil ceklis centang lolos setuju valid ok"),
    "cross":     (1.0, (214, 70, 70), _i_cross, "salah gagal batal tolak ditolak larangan error tidak"),
    "question":  (1.0, (66, 124, 214), _i_question, "pertanyaan bertanya apa mengapa kenapa bagaimana tanya misteri"),
    "alert":     (1.0, (246, 196, 52), _i_alert, "peringatan bahaya waspada hati-hati awas risiko ancaman warning"),
    "bulb":      (1.0, (255, 214, 64), _i_bulb, "ide gagasan inspirasi solusi ilham kreatif terpikir"),
    "magnifier": (1.0, (120, 150, 190), _i_magnifier, "cari periksa teliti selidik riset analisis telusuri investigasi"),
    "clock":     (1.0, (90, 120, 190), _i_clock, "jam waktu pukul menit durasi tenggat cepat lambat"),
    "chart_up":  (1.0, (70, 130, 210), _i_chart_up, "naik meningkat tumbuh pertumbuhan untung laba melonjak sukses"),
    "chart_down": (1.0, (230, 120, 90), _i_chart_down, "turun menurun rugi anjlok krisis merosot gagal bangkrut"),
    "lock":      (1.0, (238, 188, 66), _i_lock, "kunci terkunci aman keamanan privasi sandi rahasia lindungi"),
    "key":       (1.0, (232, 182, 60), _i_key, "kunci akses rahasia kunci-jawaban pembuka"),
    "shield":    (1.0, (66, 124, 214), _i_shield, "perisai lindungi pelindung keamanan aman jaminan garansi"),
    "target":    (1.0, (214, 70, 70), _i_target, "target sasaran tujuan fokus bidik misi capaian"),
    "star":      (1.0, (255, 208, 62), _i_star, "bintang favorit unggul terbaik rating ulasan kualitas"),
    "bell":      (1.0, (240, 192, 62), _i_bell, "lonceng notifikasi pemberitahuan pengumuman pengingat"),
    "mail":      (1.0, (250, 250, 253), _i_mail, "surat email pesan kirim kotak-masuk undangan"),
    "flag":      (1.0, (222, 70, 70), _i_flag, "bendera tanda penanda tonggak garis-finis negara"),
    "rocket":    (1.0, (222, 70, 70), _i_rocket, "roket meluncur melesat startup cepat peluncuran terbang"),
    "trophy":    (1.0, (240, 192, 62), _i_trophy, "juara piala menang prestasi penghargaan kemenangan"),
    "arrow_right": (1.0, (66, 124, 214), _i_arrow(0), "lanjut menuju kemudian selanjutnya arah maju berikutnya"),
    "arrow_down": (1.0, (66, 124, 214), _i_arrow(1), "turun bawah menurun kebawah"),
    "arrow_left": (1.0, (66, 124, 214), _i_arrow(2), "kembali mundur sebelumnya"),
    "arrow_up":  (1.0, (66, 124, 214), _i_arrow(3), "naik atas meningkat keatas"),
    "chat":      (1.0, (66, 124, 214), _i_chat, "bicara obrolan percakapan komentar pesan diskusi tanggapan"),
    "pin":       (1.0, (222, 70, 70), _i_pin, "lokasi tempat alamat titik peta posisi"),
    "sparkle":   (1.0, (255, 214, 64), _i_sparkle, "berkilau kilau ajaib mempesona bersih baru istimewa"),
    "flame":     (1.0, (240, 110, 40), _i_flame, "api panas membara kobaran viral tren populer semangat"),
    "bolt":      (1.0, (255, 208, 40), _i_bolt, "petir kilat listrik cepat energi tenaga mendadak"),
    "eye":       (1.0, (70, 130, 200), _i_eye, "mata lihat melihat perhatikan awasi pengamatan pandangan"),
    "hourglass": (1.0, (226, 180, 70), _i_hourglass, "waktu menunggu lama sabar pasir tenggat"),
    "calendar":  (1.0, (222, 80, 80), _i_calendar, "tanggal jadwal bulan hari kalender tahun agenda"),
    "cart":      (1.0, (66, 124, 214), _i_cart, "belanja keranjang beli pembelian toko-online"),
    "plus":      (1.0, (62, 170, 92), _i_plus, "tambah menambah plus bonus lebih"),
    "wifi":      (1.0, (66, 124, 214), _i_wifi, "wifi sinyal internet jaringan online koneksi"),
}

# elemen scene2d yang pantas jadi ikon (kunci elemen -> kata kunci tambahan); sisanya (langit/tanah/gedung) terlalu lebar
_ELEMENT_ICONS = ("heart", "gear", "money", "phone", "laptop", "cup", "book", "house", "shop", "car", "boat", "tree", "sun", "moon",
                  "cloud", "box", "glasses", "lamp", "flower", "building", "campfire", "bird", "window")


def icon_names():
    return list(ICONS) + [k for k in _ELEMENT_ICONS if k in scene2d.ELEMENTS and k not in ICONS]


def icon_words(name):
    """Kata kunci ikon (Indonesia + Inggris) untuk pencocokan otomatis."""
    if name in ICONS:
        return ICONS[name][3].split()
    return list(scene2d._KEYWORDS_DICT.get(name, []))


def has_icon(name):
    return name in ICONS or (name in _ELEMENT_ICONS and name in scene2d.ELEMENTS)


def _icon_parts(name, color):
    ctx = {"night": False, "sky": (206, 232, 250), "variant": None, "skin": None, "hair": None}
    if name in ICONS:
        A, main, build, _w = ICONS[name]
        return build(tuple(color) if color else main, ctx), float(A)
    d = scene2d.ELEMENTS[name]
    return d["build"](tuple(color) if color else d["main"], ctx), float(d["A"])


@lru_cache(maxsize=160)
def _render_icon(name, px, color, p):
    shapes, A = _icon_parts(name, color)
    A = max(0.2, A)
    if A >= 1.0:
        h, w = px, max(2, int(round(px / A)))
    else:
        w, h = px, max(2, int(round(px * A)))
    spr = scene2d.render_shapes(shapes, w, h, _PAL, p=p, pad=0)
    out = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    out.paste(spr, ((px - spr.width) // 2, (px - spr.height) // 2), spr)
    return out


def render_icon(name, px, color=None, p=None):
    """Ikon `name` persegi px x px. color = (r,g,b) menimpa warna utama; p = 0..1 animasi menggambar (None = jadi)."""
    px = max(8, int(px))
    col = tuple(int(x) for x in color) if color else None
    if p is not None:
        p = round(max(0.0, min(1.0, float(p))) * 24) / 24.0     # kuantisasi supaya cache efektif
        if p >= 1.0:
            p = None
    return _render_icon(name, px, col, p).copy()


# ---------------------------------------------------------------- maskot
MASCOT_VARIANTS = ("man", "woman", "child", "elder", "worker", "farmer", "merchant", "doctor", "robot")
EXPRESSIONS = ("happy", "neutral", "surprised", "sad", "thinking", "angry", "excited", "scared")
POSES = ("idle", "wave", "cheer", "point", "think", "shrug", "hands_up")
SKINS = scene2d.SKIN_TONES
_SHIRT = {"man": (66, 120, 204), "woman": (214, 96, 130), "child": (240, 170, 60), "elder": (124, 110, 150), "worker": (70, 96, 150),
          "farmer": (168, 128, 78), "merchant": (206, 92, 72), "doctor": (246, 248, 252), "robot": (150, 170, 196)}
_ASPECT = {"child": 1.44, "robot": 1.52}
_DARK_RED = (112, 42, 50)
_PINK = (238, 132, 146)


def mascot_aspect(variant):
    return _ASPECT.get(variant, 1.62)


def _mix(a, b, t):
    return scene2d.mix(a, b, t)


def _brows(expr, col):
    """Alis menurut ekspresi (dua garis)."""
    y = .262
    if expr in ("surprised", "scared"):
        y = .222
        l, r = [(.34, y + .01), (.40, y - .008), (.46, y + .006)], [(.54, y + .006), (.60, y - .008), (.66, y + .01)]
    elif expr == "sad":
        l, r = [(.33, .285), (.46, .252)], [(.54, .252), (.67, .285)]
    elif expr == "angry":
        l, r = [(.33, .245), (.46, .285)], [(.54, .285), (.67, .245)]
    elif expr == "thinking":
        l, r = [(.34, .272), (.46, .272)], [(.54, .226), (.66, .24)]
    elif expr in ("happy", "excited"):
        l, r = [(.34, .272), (.40, .252), (.46, .262)], [(.54, .262), (.60, .252), (.66, .272)]
    else:
        l, r = [(.34, .268), (.46, .262)], [(.54, .262), (.66, .268)]
    return [L(l, col, .02), L(r, col, .02)]


def _eyes(expr, blink):
    """Mata: terbuka (bulat + kilau), kedip/gembira (garis/busur), kaget (besar)."""
    out = []
    for cx in (.40, .60):
        if expr == "excited" or (expr == "happy" and blink == 2):          # mata bahagia ^ ^
            out.append(L(_poly_arc(cx, .345, .038, 200, 340, 8), INK, .02))
        elif blink:
            out.append(L([(cx - .035, .335), (cx + .035, .335)], INK, .02))
        elif expr in ("surprised", "scared"):
            out += [S(ell(cx, .335, .05, .062, 18), WHITE), S(ell(cx, .335, .024, .03, 12), INK), S(ell(cx + .008, .322, .009, .009, 8), WHITE)]
        else:
            ry = .042 if expr in ("sad", "angry") else .048
            out += [S(ell(cx, .335, .032, ry, 14), INK), S(ell(cx + .009, .318, .01, .012, 8), WHITE)]
    if expr == "sad" and not blink:
        out.append(S(ell(.34, .43, .014, .022, 10), (140, 200, 240)))      # air mata
    return out


def _mouth(expr, level):
    cx, cy = .5, .472
    if level > 0:
        rx = .036 + .011 * level
        ry = .012 + .016 * level
        out = []
        if expr in ("happy", "excited", "neutral", "thinking"):
            out.append(S(ell(cx, cy, rx, ry, 20), _DARK_RED))
            if level >= 2:
                out.append(S(ell(cx, cy + ry * .55, rx * .6, ry * .42, 12), _PINK))
            if expr in ("happy", "excited"):
                out.append(S(rect(cx - rx * .75, cy - ry, cx + rx * .75, cy - ry + .012), WHITE))
        else:
            out.append(S(ell(cx, cy + (.006 if expr == "sad" else 0), rx * .9, ry, 20), _DARK_RED))
            if level >= 2:
                out.append(S(ell(cx, cy + ry * .5, rx * .55, ry * .4, 12), _PINK))
        return out
    if expr == "happy":
        return [L([(.43, .458), (.47, .482), (.53, .482), (.57, .458)], _DARK_RED, .02)]
    if expr == "excited":
        pts = [(cx + .075 * math.cos(math.pi * i / 12), .455 + .062 * math.sin(math.pi * i / 12)) for i in range(13)]
        return [S(pts, _DARK_RED), S(ell(cx, .497, .04, .018, 12), _PINK), S(rect(.44, .455, .56, .468), WHITE)]
    if expr == "sad":
        return [L([(.44, .486), (.5, .458), (.56, .486)], _DARK_RED, .02)]
    if expr == "surprised":
        return [S(ell(cx, .48, .03, .036, 14), _DARK_RED)]
    if expr == "angry":
        return [L([(.44, .485), (.5, .468), (.56, .485)], _DARK_RED, .02)]
    if expr == "thinking":
        return [L([(.45, .478), (.56, .464)], _DARK_RED, .02)]
    if expr == "scared":
        return [L([(.43, .48), (.47, .468), (.5, .48), (.53, .468), (.57, .48)], _DARK_RED, .018)]
    return [L([(.45, .474), (.55, .474)], _DARK_RED, .02)]


def _arms(pose, wave, sleeve, skin):
    """(garis lengan, tangan) menurut pose; wave -1..1 = ayunan."""
    w = .05 * wave
    a = {
        "idle": ([[(.30, .70), (.19 - w * .3, 1.04)], [(.70, .70), (.81 + w * .3, 1.04)]], [(.19 - w * .3, 1.06), (.81 + w * .3, 1.06)]),
        "wave": ([[(.30, .70), (.19, 1.04)], [(.70, .70), (.88, .62), (.91 + w, .40)]], [(.19, 1.06), (.91 + w, .37)]),
        "cheer": ([[(.30, .70), (.14, .50), (.12 - w * .5, .27)], [(.70, .70), (.86, .50), (.88 + w * .5, .27)]], [(.12 - w * .5, .24), (.88 + w * .5, .24)]),
        "point": ([[(.30, .70), (.19, 1.04)], [(.70, .70), (.90, .66), (1.0 - .02, .60 + w * .4)]], [(.19, 1.06), (.985, .60 + w * .4)]),
        "think": ([[(.30, .70), (.19, 1.04)], [(.70, .70), (.78, .92), (.60, .60)]], [(.19, 1.06), (.58, .575)]),
        "shrug": ([[(.30, .70), (.14, .90), (.10 - w * .3, .78)], [(.70, .70), (.86, .90), (.90 + w * .3, .78)]], [(.10 - w * .3, .76), (.90 + w * .3, .76)]),
        "hands_up": ([[(.30, .70), (.15, .64), (.15, .46 + w * .3)], [(.70, .70), (.85, .64), (.85, .46 + w * .3)]], [(.15, .43 + w * .3), (.85, .43 + w * .3)]),
    }[pose if pose in POSES else "idle"]
    lines = [L(pts, sleeve, .085) for pts in a[0]]
    hands = [S(ell(x, y, .052, .052, 14), skin) for x, y in a[1]]
    return lines, hands


def _hair_front(v, hair, expr):
    """Rambut / topi bagian depan menurut varian."""
    if v == "woman":
        return [S(_dome(.5, .27, .295, .23, 16), hair), S([(.23, .30), (.30, .14), (.5, .105), (.72, .14), (.77, .30), (.64, .20), (.42, .20)], hair)]
    if v == "child":
        return [S(_dome(.5, .24, .285, .20, 16), hair), S([(.40, .09), (.5, .01), (.56, .09)], hair), S(rect(.225, .22, .26, .33), hair),
                S(rect(.74, .22, .775, .33), hair)]
    if v == "elder":
        return [S(ell(.245, .34, .05, .10, 12), (236, 236, 242)), S(ell(.755, .34, .05, .10, 12), (236, 236, 242)),
                S(_dome(.5, .15, .20, .08, 12), (236, 236, 242))]
    if v == "worker":
        hat = (248, 202, 52)
        return [S(_dome(.5, .225, .31, .21, 16), hat), S(rect(.19, .215, .81, .26), shade(hat, .86)), S(rect(.46, .06, .54, .20), shade(hat, 1.1))]
    if v == "farmer":
        straw = (228, 198, 112)
        return [S(_dome(.5, .15, .22, .15, 14), straw), S(ell(.5, .16, .41, .055, 24), shade(straw, .93)), S(rect(.29, .125, .71, .165), (190, 70, 60))]
    if v == "merchant":
        cap = (206, 74, 64)
        return [S(_dome(.5, .22, .285, .17, 14), cap), S([(.5, .20), (.86, .22), (.86, .255), (.5, .25)], shade(cap, .8))]
    return [S(_dome(.5, .27, .29, .22, 16), hair), S([(.25, .30), (.32, .15), (.5, .10), (.70, .14), (.75, .30), (.62, .21), (.40, .23)], hair)]


def _mascot_human(v, expr, mouth, blink, pose, wave, skin, hair, shirt):
    A = mascot_aspect(v)
    pants = (52, 62, 92) if v != "woman" else (96, 80, 130)
    if v == "farmer":
        pants = (96, 78, 52)
    if v == "doctor":
        pants = (80, 110, 140)
    legs_end = A - .10
    out = []
    if v == "woman":
        out.append(S(ell(.5, .44, .325, .40, 40), hair))            # rambut panjang di belakang
    out += [S(rect(.32, 1.06, .48, legs_end), pants), S(rect(.52, 1.06, .68, legs_end), pants),
            S(ell(.38, legs_end + .015, .125, .05, 16), (44, 44, 54)), S(ell(.62, legs_end + .015, .125, .05, 16), (44, 44, 54))]
    if v == "woman":
        out.append(S([(.26, 1.00), (.74, 1.00), (.84, 1.26), (.16, 1.26)], shade(shirt, .86)))
    out.append(S([(.29, .62), (.71, .62), (.75, 1.10), (.25, 1.10)], shirt))
    if v == "worker":
        out += [S([(.31, .64), (.69, .64), (.72, 1.08), (.28, 1.08)], (240, 132, 40)), S(rect(.28, .86, .72, .93), (236, 236, 224))]
    elif v == "merchant":
        out.append(S([(.34, .74), (.66, .74), (.69, 1.10), (.31, 1.10)], (248, 248, 252)))
    elif v == "doctor":
        out += [S([(.5, .64), (.62, .64), (.5, .98)], (200, 220, 238)), L([(.40, .66), (.40, .84), (.5, .92), (.60, .84), (.60, .66)], (70, 80, 96), .02),
                S(ell(.5, .93, .03, .03, 10), (70, 80, 96))]
    sleeve = shade(shirt, .84) if v != "doctor" else (232, 236, 242)
    arm_lines, hands = _arms(pose, wave, sleeve, skin)
    out += arm_lines + hands
    out += [S(rect(.45, .52, .55, .65), shade(skin, .92)), S(ell(.5, .31, .27, .265, 48), skin)]
    if v == "elder":
        out += [S([(.38, .52), (.62, .52), (.5, .70)], (236, 236, 242))]
    if v == "woman" or v == "child" or v == "elder" or v == "man" or v == "doctor" or v in ("worker", "farmer", "merchant"):
        pass
    out += _hair_front(v, hair, expr)
    cheek = _mix(skin, (240, 120, 130), .45)
    if expr in ("happy", "excited", "neutral", "thinking"):
        out += [S(ell(.325, .425, .045, .026, 12), cheek), S(ell(.675, .425, .045, .026, 12), cheek)]
    out += _brows(expr, hair if v not in ("elder", "worker") else (120, 120, 130) if v == "elder" else (60, 44, 36))
    out += _eyes(expr, blink)
    out.append(S(ell(.5, .405, .013, .01, 8), shade(skin, .82)))
    if v == "elder":
        out += [_ring(.40, .335, .07, .062, (70, 70, 82), .014), _ring(.60, .335, .07, .062, (70, 70, 82), .014), L([(.47, .335), (.53, .335)], (70, 70, 82), .014)]
    out += _mouth(expr, mouth)
    if v == "elder":
        out.append(S(ell(.5, .435, .075, .022, 14), (236, 236, 242)))          # kumis (di atas mulut)
    return out, A


def _mascot_robot(expr, mouth, blink, pose, wave, shirt):
    A = mascot_aspect("robot")
    metal, dark, glow = shade(shirt, 1.12), (38, 46, 70), (96, 232, 250)
    out = [S(rect(.31, 1.06, .45, 1.40), shade(metal, .8)), S(rect(.55, 1.06, .69, 1.40), shade(metal, .8)),
           S(ell(.38, 1.42, .12, .05, 16), dark), S(ell(.62, 1.42, .12, .05, 16), dark),
           S(rect(.26, .56, .74, 1.10), shirt), S(rect(.34, .66, .66, .84), dark), S(ell(.42, .75, .04, .04, 12), (240, 120, 100), emit=True),
           S(ell(.58, .75, .04, .04, 12), glow, emit=True), S(rect(.34, .92, .66, .96), shade(shirt, .8))]
    arm_pts = {"idle": [[(.26, .64), (.12, .98)], [(.74, .64), (.88, .98)]],
               "wave": [[(.26, .64), (.12, .98)], [(.74, .64), (.90, .60), (.92 + .05 * wave, .38)]],
               "cheer": [[(.26, .64), (.10, .46), (.10, .26)], [(.74, .64), (.90, .46), (.90, .26)]],
               "point": [[(.26, .64), (.12, .98)], [(.74, .64), (.98, .62)]],
               "think": [[(.26, .64), (.12, .98)], [(.74, .64), (.80, .86), (.62, .52)]],
               "shrug": [[(.26, .64), (.10, .84), (.08, .72)], [(.74, .64), (.90, .84), (.92, .72)]],
               "hands_up": [[(.26, .64), (.12, .60), (.12, .42)], [(.74, .64), (.88, .60), (.88, .42)]]}[pose if pose in POSES else "idle"]
    for pts in arm_pts:
        out += [L(pts, shade(metal, .85), .07), S(ell(pts[-1][0], pts[-1][1] + .01, .052, .052, 12), dark)]
    out += [S(rect(.46, .50, .54, .60), shade(metal, .8)),
            L([(.5, .09), (.5, .02)], (110, 118, 134), .025), S(ell(.5, .03, .04, .04, 12), (232, 90, 90), emit=True),
            S(rect(.14, .24, .22, .38), shade(metal, .8)), S(rect(.78, .24, .86, .38), shade(metal, .8)),
            S([(.22, .10), (.78, .10), (.80, .14), (.80, .50), (.76, .54), (.24, .54), (.20, .50), (.20, .14)], metal),
            S(rect(.27, .17, .73, .41), dark)]
    for cx in (.40, .60):
        if blink or expr == "excited":
            out.append(L(_poly_arc(cx, .30, .045, 200, 340, 8) if expr == "excited" else [(cx - .045, .30), (cx + .045, .30)], glow, .022, emit=True))
        elif expr in ("surprised", "scared"):
            out.append(S(ell(cx, .29, .058, .075, 16), glow, emit=True))
        else:
            out.append(S(ell(cx, .29, .045, .052 if expr not in ("angry", "sad") else .04, 16), glow, emit=True))
    if expr == "angry":
        out += [L([(.33, .21), (.46, .25)], (255, 120, 100), .03, emit=True), L([(.54, .25), (.67, .21)], (255, 120, 100), .03, emit=True)]
    elif expr == "sad":
        out += [L([(.33, .24), (.46, .21)], glow, .025, emit=True), L([(.54, .21), (.67, .24)], glow, .025, emit=True)]
    if mouth > 0:
        out.append(S(rect(.38, .455, .62, .455 + .018 + .016 * mouth), glow, emit=True))
        out.append(S(rect(.38, .46, .62, .465), dark))
    elif expr in ("happy", "excited"):
        out.append(L([(.40, .455), (.45, .475), (.55, .475), (.60, .455)], glow, .022, emit=True))
    elif expr == "sad":
        out.append(L([(.42, .48), (.5, .455), (.58, .48)], glow, .022, emit=True))
    else:
        out.append(L([(.42, .47), (.58, .47)], glow, .022, emit=True))
    return out, A


@lru_cache(maxsize=512)
def _render_mascot(v, expr, mouth, blink, pose, wave_q, skin, hair, shirt, h_px, flip):
    wave = wave_q / 4.0
    if v == "robot":
        shapes, A = _mascot_robot(expr, mouth, blink, pose, wave, shirt)
    else:
        shapes, A = _mascot_human(v, expr, mouth, blink, pose, wave, skin, hair, shirt)
    w = max(8, int(round(h_px / A)))
    spr = scene2d.render_shapes(shapes, w, h_px, _PAL, p=None, pad=0)
    return spr.transpose(Image.FLIP_LEFT_RIGHT) if flip else spr


def render_mascot(variant="man", expr="happy", mouth=0, blink=0, pose="idle", wave=0.0, height=300, skin=None, hair=None, color=None,
                  flip=False):
    """Karakter maskot setinggi `height` px (lebar mengikuti rasio). mouth 0..3 (0 = tertutup); blink 0/1;
    wave -1..1 mengayunkan lengan. skin: nama/RGB; hair/color: RGB. Hasil di-cache menurut keadaan yang dikuantisasi."""
    v = variant if variant in MASCOT_VARIANTS else "man"
    ex = expr if expr in EXPRESSIONS else "happy"
    sk = scene2d._skin(skin) if skin else SKINS["light"]
    sk = tuple(sk)
    hr = tuple(hair) if hair else ((236, 236, 242) if v == "elder" else (58, 40, 32) if v != "woman" else (70, 44, 36))
    sh = tuple(color) if color else _SHIRT[v]
    wq = int(round(max(-1.0, min(1.0, float(wave))) * 4))
    return _render_mascot(v, ex, max(0, min(3, int(mouth))), 1 if blink else 0, pose if pose in POSES else "idle", wq, sk, hr, sh,
                          max(24, int(height)), bool(flip)).copy()
