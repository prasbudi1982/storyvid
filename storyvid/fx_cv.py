"""Efek gambar untuk papan 2D: kartu berputar / melipat (perspektif), vignette, film grain, blur, dan blend mode.

OpenCV + numpy dipakai bila terpasang (cepat). Bila tidak (mis. Termux), semua efek otomatis jatuh ke Pillow dengan
tampilan yang sama; tidak ada yang berhenti. STORYVID_CV=0 memaksa Pillow.

  enter_sprite(spr, mode, u)   sprite RGBA masuk: flip (berputar di sumbu tengah) | fold (membuka dari engsel kiri) | blur
  post(img, cfg, t)            pascaproses satu frame RGB: vignette, grain, blur, blend (lihat norm_post)
"""
import math
import os
from functools import lru_cache

from PIL import Image, ImageChops, ImageFilter

try:
    if os.environ.get("STORYVID_CV", "1") == "0":
        raise ImportError("dimatikan lewat STORYVID_CV=0")
    import numpy as np
except Exception:          # noqa: BLE001
    np = None
try:
    if np is None:
        raise ImportError("butuh numpy")
    import cv2
except Exception:          # noqa: BLE001
    cv2 = None
HAS_NP, HAS_CV = np is not None, cv2 is not None

ENTER_MODES = ("pop", "flip", "fold", "blur", "none")
BLEND_MODES = ("normal", "multiply", "screen", "overlay", "soft_light", "add", "darken", "lighten")
PRESETS = {
    "film": {"vignette": 0.30, "grain": 0.05, "blend": [{"mode": "overlay", "color": "#ffb066", "opacity": 0.10}]},
    "cinema": {"vignette": 0.38, "grain": 0.03, "blend": [{"mode": "soft_light", "color": "#2a6f97", "opacity": 0.22, "shape": "bottom"}]},
    "vintage": {"vignette": 0.34, "grain": 0.07, "blend": [{"mode": "multiply", "color": "#e3c49a", "opacity": 0.30}]},
    "warm": {"vignette": 0.12, "blend": [{"mode": "soft_light", "color": "#ff9a3c", "opacity": 0.25, "shape": "radial"}]},
    "soft": {"vignette": 0.18},
    # gaya channel Musafir Waktu: flat vector berlapis, pinggir gelap kebiruan-ungu yang tebal, butiran lembut (bukan pasir kasar)
    "musafir": {"vignette": 0.46, "vignette_color": "#120f1c", "grain": 0.04, "grain_size": 1.5,
                "blend": [{"mode": "soft_light", "color": "#ffc98a", "opacity": 0.16, "shape": "radial"},
                          {"mode": "multiply", "color": "#2b3350", "opacity": 0.14, "shape": "bottom"}]},
}
PRESET_ALIAS = {"musafir_waktu": "musafir", "musafirwaktu": "musafir", "mw": "musafir"}


def canon_preset(v):
    """Nama preset tampilan film yang dikenali (alias dipetakan ke nama aslinya), atau "" bila tidak dikenal."""
    k = str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
    k = PRESET_ALIAS.get(k, k)
    return k if k in PRESETS else ""


def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


_ENTER_ALIAS = {"putar": "flip", "berputar": "flip", "balik": "flip", "rotate": "flip", "spin": "flip", "card": "flip",
                "lipat": "fold", "melipat": "fold", "buka": "fold", "unfold": "fold", "book": "fold",
                "buram": "blur", "fokus": "blur", "focus": "blur", "muncul": "pop", "membesar": "pop",
                "tanpa": "none", "off": "none", "mati": "none", "langsung": "none"}


def norm_enter(v, default=None):
    """Cara kartu masuk: pop | flip | fold | blur | none (alias Indonesia diterima). Tak dikenal / kosong -> default."""
    k = str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
    k = _ENTER_ALIAS.get(k, k)
    return k if k in ENTER_MODES else default


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- perspektif (kartu berputar / melipat)
def _solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            raise ValueError("titik sudut sejajar")
        M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                if f:
                    M[r] = [x - f * y for x, y in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


def homography(src, dst):
    """Koefisien (a..h): (x, y) -> ((ax+by+c)/(gx+hy+1), (dx+ey+f)/(gx+hy+1)) yang memetakan 4 titik src ke dst."""
    A, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return _solve(A, b)


def warp_quad(img, quad, size):
    """Sprite RGBA diubah bentuknya menjadi segi empat quad = [kiri-atas, kanan-atas, kanan-bawah, kiri-bawah] pada kanvas size.
    Alfa diperlakukan 'premultiplied' agar tepi bersih (tanpa pinggiran gelap)."""
    w, h = img.size
    cw, ch = int(size[0]), int(size[1])
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    if HAS_CV:
        co = homography(src, quad)
        M = np.array(co + [1.0], dtype=np.float64).reshape(3, 3)
        arr = np.asarray(img.convert("RGBA"), dtype=np.float32).copy()
        arr[..., :3] *= arr[..., 3:4] / 255.0
        out = cv2.warpPerspective(arr, M, (cw, ch), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                  borderValue=(0, 0, 0, 0))
        al = out[..., 3:4] / 255.0
        out[..., :3] = np.clip(out[..., :3] / np.maximum(al, 1e-4), 0, 255)
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
    co = homography(quad, src)             # Pillow memetakan piksel keluaran -> masukan
    return img.convert("RGBa").transform((cw, ch), Image.PERSPECTIVE, co, Image.BILINEAR).convert("RGBA")


def _shade(img, k):
    """Gelapkan RGB sebesar faktor k (0-1) tanpa mengubah alfa (kartu yang membelakangi cahaya)."""
    if k >= 0.995:
        return img
    r, g, b, a = img.split()
    rgb = Image.merge("RGB", (r, g, b)).point(lambda v: int(v * k))
    out = rgb.convert("RGBA")
    out.putalpha(a)
    return out


def _turn(spr, theta, hinge_left):
    """Sprite diputar sebesar theta (radian; 0 = menghadap penuh, pi/2 = tepi) pada sumbu vertikal. Mengembalikan (gambar, dx, dy)."""
    w, h = spr.size
    d = 3.2 * w                                    # jarak kamera (makin besar makin datar)
    c, s = math.cos(theta), math.sin(theta)
    mx, my = int(0.05 * w), int(0.14 * h)
    cw, ch = w + 2 * mx, h + 2 * my

    def proj(x, y):                                # x relatif ke sumbu (px), y relatif ke tengah
        z = x * s
        k = d / (d + z)
        return x * c * k, y * k

    if hinge_left:
        xl, xr = 0.0, float(w)
        ox = mx                                    # sumbu = tepi kiri sprite
    else:
        xl, xr = -w / 2.0, w / 2.0
        ox = mx + w / 2.0
    oy = my + h / 2.0
    quad = []
    for x, y in ((xl, -h / 2.0), (xr, -h / 2.0), (xr, h / 2.0), (xl, h / 2.0)):
        px, py = proj(x, y)
        quad.append((ox + px, oy + py))
    out = warp_quad(spr, quad, (cw, ch))
    return _shade(out, 1.0 - 0.38 * math.sin(theta)), -mx, -my


def _blur_rgba(img, radius):
    if radius < 0.4:
        return img
    if HAS_CV:
        arr = np.asarray(img.convert("RGBA"), dtype=np.float32).copy()
        arr[..., :3] *= arr[..., 3:4] / 255.0
        arr = cv2.GaussianBlur(arr, (0, 0), radius)
        al = arr[..., 3:4] / 255.0
        arr[..., :3] = np.clip(arr[..., :3] / np.maximum(al, 1e-4), 0, 255)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    return img.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")


def enter_sprite(spr, mode, u):
    """Sprite RGBA yang sedang masuk pada progres u (0-1). Mengembalikan (gambar, dx, dy) atau None bila belum terlihat.
    dx, dy = geseran posisi tempel (margin tambahan di sekeliling sprite)."""
    u = _clamp(u)
    if mode == "blur":
        k = 1.0 - u * u * (3 - 2 * u)
        out = _blur_rgba(spr, k * 0.022 * spr.size[0])
        if k > 0.02:
            r, g, b, a = out.split()
            out.putalpha(a.point(lambda v: int(v * (1.0 - 0.6 * k))))
        return out, 0, 0
    if mode in ("flip", "fold"):
        e = u * u * (3 - 2 * u)
        theta = (1.0 - e) * math.radians(88.0)
        if u <= 0.0:
            return None
        try:
            return _turn(spr, theta, mode == "fold")
        except Exception:      # noqa: BLE001  perspektif gagal -> tampil biasa
            return spr, 0, 0
    return spr, 0, 0


# ---------------------------------------------------------------- vignette, grain, blur, blend (frame RGB)
def _color(v, default=(0, 0, 0)):
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        try:
            return tuple(int(_clamp(float(x), 0, 255)) for x in v[:3])
        except (TypeError, ValueError):
            return default
    s = str(v or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)) if len(s) == 6 else default
    except ValueError:
        return default


@lru_cache(maxsize=4)
def _vig_np(W, H):
    y, x = np.ogrid[:H, :W]
    nx, ny = (x - (W - 1) / 2.0) / (W / 2.0), (y - (H - 1) / 2.0) / (H / 2.0)
    r = np.sqrt(nx * nx + ny * ny) / math.sqrt(2.0)
    return (np.clip((r - 0.35) / 0.65, 0.0, 1.0) ** 1.8).astype(np.float32)


@lru_cache(maxsize=4)
def _vig_pil(W, H):
    g = Image.radial_gradient("L").resize((W, H), Image.BILINEAR)
    return g.point(lambda v: int(255 * _clamp((v - 90) / 150.0) ** 1.6))


def vignette(img, strength, color=(0, 0, 0)):
    """Pinggir gambar digelapkan (atau diwarnai). img RGB; hasil gambar RGB baru."""
    s = _clamp(strength)
    if s <= 0.001:
        return img
    W, H = img.size
    if HAS_NP:
        a = np.asarray(img, dtype=np.float32)
        m = (_vig_np(W, H) * s)[..., None]
        out = a * (1.0 - m) + np.asarray(color, dtype=np.float32) * m
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
    out = img.copy()
    out.paste(color, (0, 0, W, H), _vig_pil(W, H).point(lambda v: int(v * s)))
    return out


def grain(img, amount, seed=0, size=1.0):
    """Butiran film (derau terang-gelap yang berganti tiap frame). amount ~ 0.02 halus, 0.1 kasar.
    size > 1 membuat butiran menggumpal lembut (mis. 1.5); butiran lebih tipis di hitam/putih murni."""
    amt = _clamp(amount, 0.0, 0.4)
    if amt <= 0.001:
        return img
    W, H = img.size
    size = _clamp(_num(size, 1.0), 1.0, 4.0)
    if HAS_NP:
        rng = np.random.default_rng(int(seed) & 0x7FFFFFFF)
        if size > 1.01:
            sw, sh = max(2, int(W / size)), max(2, int(H / size))
            n = rng.standard_normal((sh, sw)).astype(np.float32)
            if HAS_CV:
                n = cv2.resize(n, (W, H), interpolation=cv2.INTER_LINEAR)
            else:
                n = np.asarray(Image.fromarray(n, "F").resize((W, H), Image.BILINEAR), dtype=np.float32)
            n *= size ** 0.5                       # menjaga kekuatan setelah diperhalus
        else:
            n = rng.standard_normal((H, W)).astype(np.float32)
        a = np.asarray(img, dtype=np.float32)
        lum = (a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114) / 255.0
        w = 0.55 + 0.45 * (1.0 - np.abs(2.0 * lum - 1.0))
        out = a + (n * (amt * 140.0) * w)[..., None]
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
    n = Image.effect_noise((W, H), 48).convert("RGB")
    if size > 1.01:
        n = n.filter(ImageFilter.GaussianBlur(size * 0.5))
    return Image.blend(img, ImageChops.add(img, n, 1.0, -128), min(0.5, amt * 1.4))


def blur(img, radius):
    r = max(0.0, float(radius))
    if r < 0.3:
        return img
    if HAS_CV:
        return Image.fromarray(cv2.GaussianBlur(np.asarray(img), (0, 0), r), "RGB")
    return img.filter(ImageFilter.GaussianBlur(r))


@lru_cache(maxsize=16)
def _layer_np(W, H, color, shape):
    c = np.asarray(color, dtype=np.float32)
    if shape in ("top", "bottom", "radial"):
        if shape == "radial":
            y, x = np.ogrid[:H, :W]
            nx, ny = (x - W / 2.0) / (W / 2.0), (y - H * 0.4) / (H / 2.0)
            m = np.clip(1.0 - np.sqrt(nx * nx + ny * ny) / 1.15, 0.0, 1.0)
        else:
            v = np.linspace(0.0, 1.0, H, dtype=np.float32)
            m = (1.0 - v if shape == "top" else v)[:, None] * np.ones((1, W), dtype=np.float32)
        return c[None, None, :], m.astype(np.float32)[..., None]
    return c[None, None, :], np.ones((H, W, 1), dtype=np.float32)


def blend(img, color, mode="normal", opacity=1.0, shape="flat"):
    """Satu lapis warna (rata / gradien) digabung ke img dengan blend mode (multiply, screen, overlay, soft_light, ...)."""
    op = _clamp(opacity)
    mode = mode if mode in BLEND_MODES else "normal"
    if op <= 0.001:
        return img
    W, H = img.size
    color = _color(color)
    if HAS_NP:
        b = np.asarray(img, dtype=np.float32) / 255.0
        c, m = _layer_np(W, H, color, shape)
        l = np.broadcast_to(c / 255.0, b.shape)
        if mode == "multiply":
            r = b * l
        elif mode == "screen":
            r = 1.0 - (1.0 - b) * (1.0 - l)
        elif mode == "overlay":
            r = np.where(b < 0.5, 2.0 * b * l, 1.0 - 2.0 * (1.0 - b) * (1.0 - l))
        elif mode == "soft_light":
            r = (1.0 - 2.0 * l) * b * b + 2.0 * l * b
        elif mode == "add":
            r = np.minimum(1.0, b + l)
        elif mode == "darken":
            r = np.minimum(b, l)
        elif mode == "lighten":
            r = np.maximum(b, l)
        else:
            r = l
        out = b + (r - b) * (op * m)
        return Image.fromarray(np.clip(out * 255.0, 0, 255).astype(np.uint8), "RGB")
    layer = Image.new("RGB", (W, H), color)
    fn = {"multiply": "multiply", "screen": "screen", "overlay": "overlay", "soft_light": "soft_light",
          "add": "add", "darken": "darker", "lighten": "lighter"}.get(mode)
    f = getattr(ImageChops, fn, None) if fn else None
    mixed = f(img, layer) if f else layer
    if shape in ("top", "bottom", "radial"):
        if shape == "radial":
            mask = ImageChops.invert(_vig_pil(W, H))
        else:
            mask = Image.linear_gradient("L").resize((W, H), Image.BILINEAR)      # hitam di atas -> putih di bawah
            if shape == "top":
                mask = mask.transpose(Image.FLIP_TOP_BOTTOM)
        return Image.composite(Image.blend(img, mixed, op), img, mask)
    return Image.blend(img, mixed, op)


# ---------------------------------------------------------------- konfigurasi & jalur pascaproses
def norm_post(raw):
    """Pengaturan pascaproses dari JSON -> dict rapi atau None (mati).
    Bentuk: "film" (preset: film | cinema | vintage | warm | soft) atau
    {"vignette": 0.3, "grain": 0.05, "blur": 0, "blend": [{"mode": "overlay", "color": "#ffb066", "opacity": 0.1, "shape": "flat|radial|top|bottom"}]}."""
    if raw in (None, "", False, "off", "none", 0):
        return None
    if isinstance(raw, str):
        k = raw.strip().lower().replace(" ", "_").replace("-", "_")
        raw = PRESETS.get(PRESET_ALIAS.get(k, k))
        if raw is None:
            return None
    if not isinstance(raw, dict):
        return None
    out = {"vignette": _clamp(_num(raw.get("vignette"), 0.0)), "grain": _clamp(_num(raw.get("grain"), 0.0), 0.0, 0.3),
           "blur": _clamp(_num(raw.get("blur"), 0.0), 0.0, 12.0), "blend": [],
           "vignette_color": _color(raw.get("vignette_color", raw.get("warna_vignette")), (0, 0, 0)),
           "grain_size": _clamp(_num(raw.get("grain_size"), 1.0), 1.0, 4.0)}
    lst = raw.get("blend")
    for b in (lst if isinstance(lst, (list, tuple)) else [lst] if isinstance(lst, dict) else [])[:3]:
        if not isinstance(b, dict):
            continue
        mode = str(b.get("mode") or "normal").strip().lower().replace("-", "_").replace(" ", "_")
        shape = str(b.get("shape") or "flat").strip().lower()
        out["blend"].append({"mode": mode if mode in BLEND_MODES else "normal", "color": str(b.get("color") or "#000000"),
                             "opacity": _clamp(_num(b.get("opacity"), 0.2)), "shape": shape if shape in ("flat", "radial", "top", "bottom") else "flat"})
    if not (out["vignette"] or out["grain"] or out["blur"] or out["blend"]):
        return None
    return out


def post(img, cfg, t=0.0, fps=24):
    """Pascaproses satu frame RGB: blur -> blend -> vignette -> grain (butiran paling akhir agar tidak ikut diburamkan)."""
    if not cfg:
        return img
    if cfg.get("blur"):
        img = blur(img, cfg["blur"])
    for b in cfg.get("blend") or []:
        img = blend(img, b["color"], b["mode"], b["opacity"], b["shape"])
    if cfg.get("vignette"):
        img = vignette(img, cfg["vignette"], cfg.get("vignette_color") or (0, 0, 0))
    if cfg.get("grain"):
        img = grain(img, cfg["grain"], int(max(0.0, t) * fps), cfg.get("grain_size", 1.0))
    return img
