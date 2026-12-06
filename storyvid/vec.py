"""Lapisan gambar vektor (pycairo) untuk papan 2D.

Dipakai oleh board2d untuk garis tebal berujung bulat, ujung panah yang lembut, isi kotak bergradien, dan titik
"pena" yang menyala di ujung garis saat digambar bertahap. Semua fungsi menggambar ke layer Pillow RGBA yang ada
(koordinat piksel layer, sama seperti ImageDraw), tanpa numpy.

Bila pycairo tidak terpasang (mis. Termux tanpa pycairo) atau STORYVID_VEC=0, OK = False dan pemanggil memakai
Pillow seperti sebelumnya.
"""
import math
import os

from PIL import Image

try:
    if os.environ.get("STORYVID_VEC", "1") == "0":
        raise ImportError("dimatikan lewat STORYVID_VEC=0")
    import cairo
    OK = True
except Exception:          # noqa: BLE001  pycairo tidak ada -> cadangan Pillow
    cairo = None
    OK = False


def _rgba(c):
    a = c[3] if len(c) > 3 else 255
    return c[0] / 255.0, c[1] / 255.0, c[2] / 255.0, a / 255.0


def _mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a[:3], b[:3]))


class _Canvas:
    """Konteks cairo di atas layer kosong; saat keluar hasilnya digabung (alpha_composite) ke layer Pillow."""

    def __init__(self, layer):
        self.layer = layer

    def __enter__(self):
        self.w, self.h = self.layer.size
        self.surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, self.w, self.h)
        self.cr = cairo.Context(self.surf)
        self.cr.set_antialias(cairo.ANTIALIAS_BEST)
        return self.cr

    def __exit__(self, et, ev, tb):
        if et is not None:
            return False
        self.surf.flush()
        data = bytes(self.surf.get_data())
        im = Image.frombuffer("RGBA", (self.w, self.h), data, "raw", "BGRa", self.surf.get_stride(), 1)
        self.layer.alpha_composite(im)
        return False


def stroke(layer, pts, color, width):
    """Garis patah tebal dengan ujung dan sambungan bulat."""
    pts = [(float(x), float(y)) for x, y in pts]
    if len(pts) < 2:
        return
    with _Canvas(layer) as cr:
        cr.set_line_width(width)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_source_rgba(*_rgba(color))
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        cr.stroke()


def polygon(layer, pts, color, soften=0.0):
    """Segi banyak terisi; soften > 0 membulatkan sudutnya (mis. kepala panah)."""
    pts = [(float(x), float(y)) for x, y in pts]
    if len(pts) < 3:
        return
    with _Canvas(layer) as cr:
        cr.set_source_rgba(*_rgba(color))
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        cr.close_path()
        cr.fill_preserve()
        if soften > 0:
            cr.set_line_width(soften)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            cr.stroke()
        else:
            cr.new_path()


def rrect(layer, box, radius, color, shade=0.0):
    """Persegi panjang membulat terisi. shade > 0: gradien halus (atas lebih terang, bawah sedikit lebih gelap)."""
    x0, y0, x1, y1 = [float(v) for v in box]
    r = max(0.0, min(float(radius), (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    with _Canvas(layer) as cr:
        cr.new_sub_path()
        cr.arc(x1 - r, y0 + r, r, -math.pi / 2, 0)
        cr.arc(x1 - r, y1 - r, r, 0, math.pi / 2)
        cr.arc(x0 + r, y1 - r, r, math.pi / 2, math.pi)
        cr.arc(x0 + r, y0 + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        if shade > 0:
            top = _mix(color, (255, 255, 255), shade)
            bot = _mix(color, (0, 0, 0), shade * 0.6)
            g = cairo.LinearGradient(0, y0, 0, y1)
            g.add_color_stop_rgba(0.0, *_rgba(top))
            g.add_color_stop_rgba(1.0, *_rgba(bot))
            cr.set_source(g)
        else:
            cr.set_source_rgba(*_rgba(color))
        cr.fill()


def glow_dot(layer, pt, color, radius):
    """Titik bercahaya (ujung 'pena' saat garis sedang digambar)."""
    x, y = float(pt[0]), float(pt[1])
    with _Canvas(layer) as cr:
        g = cairo.RadialGradient(x, y, 0, x, y, radius)
        r_, g_, b_, _a = _rgba(color)
        g.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.95)
        g.add_color_stop_rgba(0.35, r_, g_, b_, 0.75)
        g.add_color_stop_rgba(1.0, r_, g_, b_, 0.0)
        cr.set_source(g)
        cr.arc(x, y, radius, 0, 2 * math.pi)
        cr.fill()
