"""Efek transisi antar frame/scene: fade, slide, cover, wipe, zoom, blur, flash, dip, circle, none."""
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


def _ensure_rgb(img):
    return img.convert("RGB") if img.mode != "RGB" else img


def _blend(img_a, img_b, alpha):
    """Blend dua gambar dengan alpha 0..1 (0 = img_a, 1 = img_b)."""
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    return Image.blend(a, b, alpha)


def _slide(img_a, img_b, t, direction="left"):
    """Geser img_b masuk dari samping, img_a keluar ke sisi lain."""
    W, H = img_a.size
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    off = int(W * t)
    out = Image.new("RGB", (W, H))
    if direction == "left":  # b masuk dari kanan
        out.paste(a.crop((off, 0, W, H)), (0, 0))
        out.paste(b.crop((0, 0, off, H)), (W - off, 0))
    elif direction == "right":  # b masuk dari kiri
        out.paste(a.crop((0, 0, W - off, H)), (off, 0))
        out.paste(b.crop((W - off, 0, W, H)), (0, 0))
    elif direction == "up":  # b masuk dari bawah
        off = int(H * t)
        out.paste(a.crop((0, off, W, H)), (0, 0))
        out.paste(b.crop((0, 0, W, off)), (0, H - off))
    elif direction == "down":
        off = int(H * t)
        out.paste(a.crop((0, 0, W, H - off)), (0, off))
        out.paste(b.crop((0, H - off, W, H)), (0, 0))
    return out


def _zoom(img_a, img_b, t):
    """Zoom-in: img_b membesar dari tengah, img_a memudar."""
    W, H = img_a.size
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    scale = 1.0 + 0.25 * (1.0 - t)  # b dari 1.25x -> 1.0x
    new_w = int(W * scale)
    new_h = int(H * scale)
    bz = b.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - W) // 2
    top = (new_h - H) // 2
    b_crop = bz.crop((left, top, left + W, top + H))
    return Image.blend(a, b_crop, t)


def _wipe(img_a, img_b, t, direction="left"):
    """Wipe: img_b menutupi img_a dari satu sisi."""
    W, H = img_a.size
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    out = a.copy()
    if direction == "left":
        w = int(W * t)
        out.paste(b.crop((0, 0, w, H)), (0, 0))
    elif direction == "right":
        w = int(W * t)
        out.paste(b.crop((W - w, 0, W, H)), (W - w, 0))
    elif direction == "up":
        h = int(H * t)
        out.paste(b.crop((0, 0, W, h)), (0, 0))
    elif direction == "down":
        h = int(H * t)
        out.paste(b.crop((0, H - h, W, H)), (0, H - h))
    return out


def _cover(img_a, img_b, t, direction="left"):
    """Cover: img_b meluncur menutupi img_a yang diam di tempat (beda dengan slide yang mendorong)."""
    W, H = img_a.size
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    out = a.copy()
    if direction == "left":  # b masuk dari kanan
        off = int(W * t)
        out.paste(b.crop((0, 0, off, H)), (W - off, 0))
    elif direction == "right":  # b masuk dari kiri
        off = int(W * t)
        out.paste(b.crop((W - off, 0, W, H)), (0, 0))
    elif direction == "up":  # b masuk dari bawah
        off = int(H * t)
        out.paste(b.crop((0, 0, W, off)), (0, H - off))
    elif direction == "down":  # b masuk dari atas
        off = int(H * t)
        out.paste(b.crop((0, H - off, W, H)), (0, 0))
    return out


def _blur(img_a, img_b, t):
    """Blur: kedua gambar memburam di tengah transisi lalu jernih lagi (cross-blur)."""
    W, _ = img_a.size
    r = max(1.0, W * 0.035) * (1.0 - abs(2.0 * t - 1.0))  # puncak di t = 0.5
    a = _ensure_rgb(img_a).filter(ImageFilter.GaussianBlur(r))
    b = _ensure_rgb(img_b).filter(ImageFilter.GaussianBlur(r))
    return Image.blend(a, b, t)


def _dip(img_a, img_b, t, color):
    """Dip ke warna (hitam = dip-to-black, putih = flash): a -> warna -> b."""
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    solid = Image.new("RGB", a.size, color)
    if t < 0.5:
        return Image.blend(a, solid, t * 2.0)
    return Image.blend(solid, b, (t - 0.5) * 2.0)


def _circle(img_a, img_b, t):
    """Circle (iris): img_b terbuka dari lingkaran yang membesar di tengah layar."""
    W, H = img_a.size
    a = _ensure_rgb(img_a)
    b = _ensure_rgb(img_b)
    r = int(((W / 2) ** 2 + (H / 2) ** 2) ** 0.5 * t)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse((W // 2 - r, H // 2 - r, W // 2 + r, H // 2 + r), fill=255)
    return Image.composite(b, a, mask)


def apply_transition(img_a, img_b, t, kind="fade", direction="left"):
    """Kembalikan frame transisi dari img_a ke img_b pada progres t (0..1)."""
    t = max(0.0, min(1.0, float(t)))
    if kind == "none" or t <= 0:
        return _ensure_rgb(img_a)
    if t >= 1:
        return _ensure_rgb(img_b)
    if kind == "fade":
        return _blend(img_a, img_b, t)
    if kind == "slide":
        return _slide(img_a, img_b, t, direction)
    if kind == "zoom":
        return _zoom(img_a, img_b, t)
    if kind == "wipe":
        return _wipe(img_a, img_b, t, direction)
    if kind == "cover":
        return _cover(img_a, img_b, t, direction)
    if kind == "blur":
        return _blur(img_a, img_b, t)
    if kind == "flash":
        return _dip(img_a, img_b, t, (255, 255, 255))
    if kind == "dip":
        return _dip(img_a, img_b, t, (0, 0, 0))
    if kind == "circle":
        return _circle(img_a, img_b, t)
    # default
    return _blend(img_a, img_b, t)


TRANSITIONS = ("fade", "slide", "cover", "wipe", "zoom", "blur", "flash", "dip", "circle", "none")
