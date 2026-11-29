"""Ikon kecil untuk papan presentasi: memakai pustaka objek flat scene2d (rumah, mobil, uang, ponsel, ...).

  resolve(icon, text, auto=True) -> kunci elemen scene2d atau None
      icon  : nama eksplisit ("money", "uang", "toko", ...) atau "none"/False untuk mematikan
      text  : teks elemen; bila icon kosong dan auto=True, ikon dicari dari kata kunci teks
  sprite(key, px)                -> gambar RGBA persegi px x px (ikon di tengah), di-cache
"""
from functools import lru_cache

from PIL import Image

from . import scene2d

# bentuk yang terlalu lebar/pipih atau tidak cocok sebagai ikon kecil
_SKIP_AUTO = {"desk", "hill", "water", "stars", "bird", "cloud", "custom", "mountain"}
_OFF = {"none", "no", "off", "false", "tidak", "-", ""}


def is_off(icon):
    """True bila pengguna mematikan ikon secara eksplisit (agar tidak dicari otomatis lagi)."""
    return icon is False or (icon is not None and icon is not True and _norm(icon) in _OFF and _norm(icon) != "")


def keep(icon, key):
    """Nilai yang disimpan di spec: kunci ikon, \"none\" (dimatikan eksplisit), atau None (otomatis/tidak ada)."""
    return key or ("none" if is_off(icon) else None)


def usable(key):
    return bool(key) and key != "none"


def _norm(v):
    return " ".join(str(v or "").lower().split())


def _by_name(n):
    if n in scene2d.ELEMENTS and n != "custom":
        return n
    syn = scene2d.SYNONYMS.get(n)
    if syn in scene2d.ELEMENTS:
        return syn
    for typ, words in scene2d._KEYWORDS:
        if typ in scene2d.ELEMENTS and typ != "custom" and any(scene2d._has_word(n, w) for w in words):
            return typ
    return None


def resolve(icon, text="", auto=True):
    """Kunci elemen untuk ikon, atau None."""
    if icon is False:
        return None
    n = _norm(icon)
    if n == "none":
        return None
    if icon is not None and icon is not True and n not in _OFF and n != "auto":
        return _by_name(n)
    if n in _OFF and n != "" and icon is not None and icon is not True:
        return None
    if not auto:
        return None
    t = _norm(text)
    if not t:
        return None
    for typ, words in scene2d._KEYWORDS:
        if typ in scene2d.ELEMENTS and typ not in _SKIP_AUTO and any(scene2d._has_word(t, w) for w in words):
            return typ
    return None


@lru_cache(maxsize=96)
def _sprite(key, px):
    d = scene2d.ELEMENTS[key]
    ctx = {"night": False, "sky": (206, 232, 250)}
    shapes = d["build"](d["main"], dict(ctx, variant=None, skin=None, hair=None))
    A = max(0.2, float(d["A"]))
    if A >= 1.0:
        h, w = px, max(2, int(round(px / A)))
    else:
        w, h = px, max(2, int(round(px * A)))
    spr = scene2d.render_shapes(shapes, w, h, scene2d.PALETTES["day"], p=None, pad=0)
    out = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    out.paste(spr, ((px - spr.width) // 2, (px - spr.height) // 2), spr)
    return out


def sprite(key, px):
    """Salinan baru supaya pemanggil boleh mengubahnya."""
    px = max(8, int(px))
    return _sprite(key, px).copy()


def paste(layer, key, cx, cy, size, a=1.0):
    """Tempel ikon `key` (persegi `size` px) berpusat di (cx, cy) pada layer RGBA; a = opasitas 0-1."""
    if not usable(key) or a <= 0.01:
        return
    spr = sprite(key, size)
    if a < 0.999:
        spr.putalpha(spr.getchannel("A").point(lambda v: int(v * a)))
    s = spr.width
    layer.paste(spr, (int(round(cx - s / 2.0)), int(round(cy - s / 2.0))), spr)
