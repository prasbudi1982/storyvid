"""Definisi style font terpusat untuk typewriter, scene, dan API/UI.

Setiap style berisi:
- id, label, description: untuk UI
- font_file:   nama file di assets/fonts/ (None = auto)
- font_size:   rasio lebar video
- fill:        warna utama (RGB)
- gradient:    (warna_atas, warna_bawah) atau None
- outline:     (lebar_px_pada_720, warna RGB) atau None
- shadow:      (offset_x, offset_y, alpha) atau None
- glow:        (radius_px, alpha) atau None
- letter_spacing: px tambahan antar karakter
- uppercase:   bool
"""

FONT_STYLES = {
    "elegant_white": {
        "id": "elegant_white",
        "label": "Elegant White",
        "font_file": None,
        "font_size": 0.060,
        "fill": (255, 255, 255),
        "gradient": None,
        "outline": None,
        "shadow": (0, 2, 150),
        "glow": (5, 70),
        "letter_spacing": 0,
        "uppercase": False,
        "description": "Putih bersih dengan shadow lembut — default.",
    },
    "gold_luxury": {
        "id": "gold_luxury",
        "label": "Gold Luxury",
        "font_file": None,
        "font_size": 0.082,
        "fill": (255, 215, 120),
        "gradient": ((255, 235, 160), (200, 150, 40)),
        "outline": (2, (80, 50, 10)),
        "shadow": (0, 3, 180),
        "glow": (7, 90),
        "letter_spacing": 1,
        "uppercase": False,
        "description": "Emas hangat dengan gradient & outline — mewah.",
    },
    "neon_cyan": {
        "id": "neon_cyan",
        "label": "Neon Cyan",
        "font_file": None,
        "font_size": 0.080,
        "fill": (200, 255, 255),
        "gradient": ((220, 255, 255), (0, 220, 255)),
        "outline": None,
        "shadow": (0, 0, 0),
        "glow": (9, 140),
        "letter_spacing": 1,
        "uppercase": True,
        "description": "Biru neon dengan glow kuat — futuristik.",
    },
    "sunset_gradient": {
        "id": "sunset_gradient",
        "label": "Sunset Gradient",
        "font_file": None,
        "font_size": 0.080,
        "fill": (255, 180, 120),
        "gradient": ((255, 220, 140), (240, 90, 120)),
        "outline": None,
        "shadow": (0, 2, 160),
        "glow": (6, 100),
        "letter_spacing": 0,
        "uppercase": False,
        "description": "Gradient hangat oranye→merah muda — dramatis.",
    },
    "soft_pastel": {
        "id": "soft_pastel",
        "label": "Soft Pastel",
        "font_file": None,
        "font_size": 0.078,
        "fill": (255, 240, 250),
        "gradient": ((255, 245, 250), (200, 220, 255)),
        "outline": (1, (40, 40, 60)),
        "shadow": (0, 2, 120),
        "glow": (4, 60),
        "letter_spacing": 0,
        "uppercase": False,
        "description": "Pastel lembut pink→biru — ramah & hangat.",
    },
    "mono_bold": {
        "id": "mono_bold",
        "label": "Mono Bold",
        "font_file": None,
        "font_size": 0.084,
        "fill": (255, 255, 255),
        "gradient": None,
        "outline": (3, (0, 0, 0)),
        "shadow": (0, 3, 200),
        "glow": None,
        "letter_spacing": 2,
        "uppercase": True,
        "description": "Putih tebal dengan outline hitam — tegas & terbaca.",
    },
    "horor_blood": {
        "id": "horor_blood",
        "label": "Horor Darah",
        "font_file": "Anton-Regular.ttf",
        "font_size": 0.090,
        "fill": (120, 10, 10),
        "gradient": ((180, 40, 40), (60, 0, 0)),
        "outline": (3, (0, 0, 0)),
        "shadow": (0, 3, 200),
        "glow": (10, 120),
        "letter_spacing": 2,
        "uppercase": True,
        "description": "Merah darah dengan outline hitam & glow merah — cocok cerita horor.",
    },
}

DEFAULT_STYLE = "elegant_white"


def get_style(style_id):
    """Ambil style berdasarkan id; fallback ke DEFAULT_STYLE."""
    return FONT_STYLES.get(style_id) or FONT_STYLES[DEFAULT_STYLE]


def list_styles():
    """List untuk dropdown UI (ringkas)."""
    out = []
    for s in FONT_STYLES.values():
        out.append({
            "id": s["id"],
            "label": s["label"],
            "description": s["description"],
            "uppercase": s["uppercase"],
            "preview": {
                "fill": list(s["fill"]),
                "gradient": [list(c) for c in s["gradient"]] if s["gradient"] else None,
            },
        })
    return out


def resolve_font_file(font_file, font_name, root):
    """Resolusi path font: font_file dari style > font_name dari caller > auto."""
    import os
    for cand in (font_file, font_name):
        if cand:
            p = os.path.join(root, "assets", "fonts", cand)
            if os.path.exists(p):
                return p
    candidates = (
        "assets/fonts/font.ttf",
        "assets/fonts/DroidSans-Bold.ttf",
        "assets/fonts/Anton-Regular.ttf",
        "/system/fonts/Roboto-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    for c in candidates:
        p = c if os.path.isabs(c) else os.path.join(root, c)
        if os.path.exists(p):
            return p
    return None

# ============================================================
# Style highlight narasi (karaoke)
# ============================================================
HIGHLIGHT_STYLES = {
    "gold_on_black": {
        "id": "gold_on_black", "label": "Gold on Black",
        "bg_color": (10, 10, 10, 220),
        "text_gradient": ((255, 235, 130), (240, 170, 20)),
        "glow_color": (255, 200, 80),
        "glow_radius": 6, "glow_alpha": 110,
        "pad_x": 14, "pad_y": 7, "radius": 10, "fade_in": 0.15,
    },
    "white_on_dark": {
        "id": "white_on_dark", "label": "White on Dark",
        "bg_color": (0, 0, 0, 210),
        "text_gradient": ((255, 255, 255), (215, 215, 225)),
        "glow_color": (200, 200, 255),
        "glow_radius": 4, "glow_alpha": 80,
        "pad_x": 12, "pad_y": 6, "radius": 8, "fade_in": 0.12,
    },
    "neon_cyan": {
        "id": "neon_cyan", "label": "Neon Cyan",
        "bg_color": (0, 5, 10, 230),
        "text_gradient": ((200, 255, 255), (0, 220, 255)),
        "glow_color": (0, 220, 255),
        "glow_radius": 8, "glow_alpha": 130,
        "pad_x": 14, "pad_y": 7, "radius": 10, "fade_in": 0.15,
    },
    "sunset": {
        "id": "sunset", "label": "Sunset",
        "bg_color": (15, 5, 5, 225),
        "text_gradient": ((255, 220, 150), (240, 90, 80)),
        "glow_color": (255, 140, 90),
        "glow_radius": 6, "glow_alpha": 110,
        "pad_x": 14, "pad_y": 7, "radius": 10, "fade_in": 0.15,
    },
}

DEFAULT_HIGHLIGHT = "gold_on_black"


def list_highlight_styles():
    return [{
        "id": h["id"], "label": h["label"],
        "bg": list(h["bg_color"]),
        "gradient": [list(c) for c in h["text_gradient"]],
    } for h in HIGHLIGHT_STYLES.values()]


def get_highlight_style(hid=None):
    return HIGHLIGHT_STYLES.get(hid) or HIGHLIGHT_STYLES[DEFAULT_HIGHLIGHT]

