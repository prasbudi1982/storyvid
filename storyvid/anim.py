"""Animasi menulis (typewriter modern) tanpa OpenCV.

Mendukung style font terpusat (lihat storyvid/font_styles.py):
gradient, outline, glow, shadow, letter spacing, uppercase.

Gaya quote intro (bisa dikombinasikan): bg-shade (panel bayangan), left-border (garis kiri),
italic-quote (huruf miring). Ukuran font: otomatis sesuai jumlah karakter, atau manual.
"""
import math
import os
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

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


def _make_quote_panel(rect, fs, shade, bar, accent):
    """Gambar panel quote SEKALI (RGBA): bayangan sudut membulat (sisi kiri rata bila ada border) + border kiri."""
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


def _apply_quote_panel(base_rgba, panel, t):
    """Panel memudar masuk dan border kiri memanjang ke bawah (t = detik sejak teks mulai)."""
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
                       lead_frames=0, tail_frames=0, typing_frames_n=None, bg_fx=None, anim=None):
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
    parts = parse_quote(quote)
    shade, bar, italic = "bg-shade" in parts, "left-border" in parts, "italic-quote" in parts
    panel_on = shade or bar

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
    panel = (_make_quote_panel(layout["rect"], layout["fs"], shade, bar, _quote_accent(style))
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
                 label=None, max_h_ratio=AUTO_MAX_H_RATIO):
        self.w, self.h = int(w), int(h)
        self.style = get_style(style_id or DEFAULT_STYLE)
        parts = parse_quote(quote)
        self.shade, self.bar, self.italic = "bg-shade" in parts, "left-border" in parts, "italic-quote" in parts
        panel_on = self.shade or self.bar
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
                                        _quote_accent(self.style))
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

    def apply(self, img, t, dur, anim=None, glow=None, reveal=None):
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
            _apply_quote_panel(over, self.panel, t)
        if self.label_layer is not None:
            over = Image.alpha_composite(over, _scale_alpha(self.label_layer, out_cubic(min(1.0, t / 0.4))))
        g = glow if glow is not None else self.style.get("glow")
        if g:
            over = _composite_glow(over, layer, g[0], g[1])
        else:
            over = Image.alpha_composite(over, layer)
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

    def apply(self, img, t, dur, times):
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
        if out_a < 1.0:
            over = _scale_alpha(over, out_a)
        return Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
