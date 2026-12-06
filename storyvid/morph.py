"""Morphing bentuk 2D: dua kontur di-resample dengan jumlah titik sama, disejajarkan, lalu diinterpolasi per frame.

Dipakai board_math (diagram "morph": kotak -> lingkaran -> bintang ...; grafik "morph": satu grafik berubah ke grafik lain).
numpy dipakai bila terpasang (cepat); bila tidak (mis. Termux tanpa numpy) otomatis memakai Python murni dengan hasil sama.
STORYVID_CV=0 memaksa Python murni.
"""
import math
import os

try:
    if os.environ.get("STORYVID_CV", "1") == "0":
        raise ImportError("dimatikan lewat STORYVID_CV=0")
    import numpy as np
except Exception:          # noqa: BLE001  numpy tidak ada -> Python murni
    np = None

N_POINTS = 120                      # jumlah titik kontur setelah resample


# ---------------------------------------------------------------- bentuk bawaan (koordinat -1..1, y ke bawah)
def _reg(n, r=1.0, start=-90.0, sx=1.0, sy=1.0):
    return [(r * sx * math.cos(math.radians(start + 360.0 * i / n)),
             r * sy * math.sin(math.radians(start + 360.0 * i / n))) for i in range(n)]


def _star(n=5, ro=1.0, ri=0.42):
    out = []
    for i in range(n * 2):
        r = ro if i % 2 == 0 else ri
        a = math.radians(-90.0 + 180.0 * i / n)
        out.append((r * math.cos(a), r * math.sin(a)))
    return out


def _heart(n=96):
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        out.append((x / 17.0, (y + 2.5) / 17.0))
    return out


def _cross(a=0.34):
    return [(-a, -1), (a, -1), (a, -a), (1, -a), (1, a), (a, a), (a, 1), (-a, 1), (-a, a), (-1, a), (-1, -a), (-a, -a)]


SHAPES = {
    "square": lambda: [(-1, -1), (1, -1), (1, 1), (-1, 1)],
    "rect": lambda: [(-1, -0.6), (1, -0.6), (1, 0.6), (-1, 0.6)],
    "circle": lambda: _reg(72),
    "ellipse": lambda: _reg(72, sy=0.62),
    "triangle": lambda: [(0, -1), (1, 0.75), (-1, 0.75)],
    "diamond": lambda: [(0, -1), (1, 0), (0, 1), (-1, 0)],
    "pentagon": lambda: _reg(5),
    "hexagon": lambda: _reg(6, start=0.0),
    "star": _star,
    "heart": _heart,
    "plus": _cross,
    "arrow": lambda: [(-1, -0.3), (0.1, -0.3), (0.1, -0.75), (1, 0), (0.1, 0.75), (0.1, 0.3), (-1, 0.3)],
}
ALIAS = {
    "kotak": "square", "persegi": "square", "box": "square", "kotak_bulat": "square",
    "persegi_panjang": "rect", "rectangle": "rect", "balok": "rect",
    "lingkaran": "circle", "bulat": "circle", "bola": "circle", "cincin": "circle",
    "elips": "ellipse", "oval": "ellipse",
    "segitiga": "triangle", "segi_tiga": "triangle",
    "belah_ketupat": "diamond", "wajik": "diamond", "ketupat": "diamond",
    "segilima": "pentagon", "segi_lima": "pentagon", "segienam": "hexagon", "segi_enam": "hexagon",
    "bintang": "star", "hati": "heart", "love": "heart", "tambah": "plus", "silang": "plus", "cross": "plus",
    "panah": "arrow",
}


def shape_name(s):
    """Nama bentuk dari teks bebas ('Kotak', 'segi enam', 'circle') -> kunci SHAPES, atau None bila tak dikenal."""
    k = str(s or "").strip().lower().replace(" ", "_").replace("-", "_")
    k = ALIAS.get(k, k)
    return k if k in SHAPES else None


def shape_points(name):
    fn = SHAPES.get(shape_name(name) or "")
    return [(float(x), float(y)) for x, y in fn()] if fn else None


def fit_points(pts):
    """Titik bebas (dari AI/JSON) -> terpusat dan diskalakan ke kotak -1..1 dengan rasio tetap."""
    pts = [(float(p[0]), float(p[1])) for p in pts]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    s = max(max(xs) - min(xs), max(ys) - min(ys)) / 2.0 or 1.0
    return [((x - cx) / s, (y - cy) / s) for x, y in pts]


# ---------------------------------------------------------------- resample & penyejajaran
def _area(pts):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def resample(pts, n=N_POINTS):
    """Kontur tertutup -> n titik berjarak sama sepanjang keliling."""
    pts = [(float(x), float(y)) for x, y in pts]
    if len(pts) < 2:
        return pts * n if pts else [(0.0, 0.0)] * n
    if np is not None:
        a = np.asarray(pts + [pts[0]], dtype=np.float64)
        seg = np.hypot(np.diff(a[:, 0]), np.diff(a[:, 1]))
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        total = cum[-1] or 1.0
        u = np.linspace(0.0, total, n, endpoint=False)
        return list(zip(np.interp(u, cum, a[:, 0]).tolist(), np.interp(u, cum, a[:, 1]).tolist()))
    ext = pts + [pts[0]]
    cum = [0.0]
    for p, q in zip(ext, ext[1:]):
        cum.append(cum[-1] + math.dist(p, q))
    total = cum[-1] or 1.0
    out, j = [], 0
    for i in range(n):
        u = total * i / n
        while j < len(cum) - 2 and cum[j + 1] < u:
            j += 1
        L = (cum[j + 1] - cum[j]) or 1.0
        f = (u - cum[j]) / L
        out.append((ext[j][0] + (ext[j + 1][0] - ext[j][0]) * f, ext[j][1] + (ext[j + 1][1] - ext[j][1]) * f))
    return out


def align(a, b):
    """Putar titik awal (dan arah putar) kontur b supaya paling dekat dengan a: perpindahan titik jadi minimal."""
    n = len(a)
    if _area(a) * _area(b) < 0:
        b = b[::-1]
    if np is not None:
        A, B = np.asarray(a), np.asarray(b)
        idx = (np.arange(n)[:, None] + np.arange(n)[None, :]) % n
        d = ((B[idx] - A[None, :, :]) ** 2).sum(axis=(1, 2))
        k = int(np.argmin(d))
        return [tuple(p) for p in B[idx[k]].tolist()]
    best, bk = None, 0
    for k in range(0, n, 2):
        d = sum((b[(k + i) % n][0] - a[i][0]) ** 2 + (b[(k + i) % n][1] - a[i][1]) ** 2 for i in range(0, n, 3))
        if best is None or d < best:
            best, bk = d, k
    return b[bk:] + b[:bk]


def lerp_points(a, b, u):
    if np is not None:
        A, B = np.asarray(a), np.asarray(b)
        return [tuple(p) for p in (A + (B - A) * u).tolist()]
    return [(p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u) for p, q in zip(a, b)]


def ease_io(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


class Morpher:
    """Urutan kontur A -> B -> C ...; at(pos) dengan pos 0..len-1 memberi kontur antara (pelan di ujung, cepat di tengah)."""

    def __init__(self, contours, n=N_POINTS):
        seq = []
        for c in contours:
            r = resample(c, n)
            seq.append(align(seq[-1], r) if seq else r)
        self.seq = seq

    def __len__(self):
        return len(self.seq)

    def at(self, pos):
        pos = max(0.0, min(len(self.seq) - 1.0, pos))
        i = min(int(pos), len(self.seq) - 2) if len(self.seq) > 1 else 0
        if len(self.seq) == 1:
            return self.seq[0]
        return lerp_points(self.seq[i], self.seq[i + 1], ease_io(pos - i))


# ---------------------------------------------------------------- deret nilai (grafik morph)
def resample_series(xs, ys, n):
    """Deret (x, y) -> n nilai y pada x berjarak sama (interpolasi linear); dipakai agar dua grafik beda jumlah titik bisa di-morph."""
    xs, ys = [float(v) for v in xs], [float(v) for v in ys]
    if len(xs) == 1:
        return [ys[0]] * n
    x0, x1 = xs[0], xs[-1]
    if np is not None:
        return np.interp(np.linspace(x0, x1, n), xs, ys).tolist()
    out, j = [], 0
    for i in range(n):
        x = x0 + (x1 - x0) * i / max(1, n - 1)
        while j < len(xs) - 2 and xs[j + 1] < x:
            j += 1
        L = (xs[j + 1] - xs[j]) or 1.0
        out.append(ys[j] + (ys[j + 1] - ys[j]) * (x - xs[j]) / L)
    return out
