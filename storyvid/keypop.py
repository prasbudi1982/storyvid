"""Kata kunci besar (narasi_display = "keypop"): gaya teks yang ditentukan AI, penggambaran gaya, dan penempatan otomatis.

- Gaya per kata kunci: plain | board (papan teks miring) | stamp (stempel) | sticker | ribbon (pita) | marker (stabilo) | neon.
  AI memilih gaya + warna + kemiringan sesuai makna kata & suasana (ai_plan); tanpa kunci/AI gagal -> heuristic_plan.
- Penempatan: choose_slot() menguji beberapa posisi di frame yang sudah jadi dan memilih area paling sepi
  (sedikit tepi/detail), supaya teks tidak menumpuk objek.
"""
import hashlib
import json
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

STYLES = ("plain", "board", "stamp", "sticker", "ribbon", "marker", "neon")
# nama -> (warna isi, warna tulisan di atas isi)
COLORS = {
    "yellow": ((255, 214, 64), (30, 30, 30)),
    "red": ((226, 60, 52), (255, 255, 255)),
    "blue": ((52, 120, 235), (255, 255, 255)),
    "green": ((52, 178, 110), (255, 255, 255)),
    "pink": ((240, 90, 160), (255, 255, 255)),
    "orange": ((250, 140, 40), (30, 30, 30)),
    "purple": ((140, 92, 220), (255, 255, 255)),
    "white": ((255, 255, 255), (30, 30, 30)),
    "black": ((28, 28, 32), (255, 255, 255)),
}
DEFAULT_COLOR = {"plain": "white", "board": "yellow", "stamp": "red", "sticker": "yellow",
                 "ribbon": "red", "marker": "yellow", "neon": "pink"}
DEFAULT_TILT = {"plain": 0.0, "board": -4.0, "stamp": -10.0, "sticker": 5.0, "ribbon": -3.0, "marker": -2.0, "neon": 0.0}
TILT_MAX = 15.0


# ------------------------------------------------------------------ rencana gaya
def normalize_item(raw, fallback=None):
    """Satu entri gaya yang pasti valid: {"style", "color", "tilt"}."""
    raw = raw if isinstance(raw, dict) else {}
    fb = fallback or {"style": "plain", "color": "white", "tilt": 0.0}
    style = str(raw.get("style") or raw.get("gaya") or "").strip().lower()
    if style not in STYLES:
        return dict(fb)
    color = str(raw.get("color") or raw.get("warna") or "").strip().lower()
    if color not in COLORS:
        color = DEFAULT_COLOR[style]
    try:
        tilt = float(raw.get("tilt", raw.get("miring", DEFAULT_TILT[style])))
    except (TypeError, ValueError):
        tilt = DEFAULT_TILT[style]
    if style in ("plain", "neon"):
        tilt = 0.0
    return {"style": style, "color": color, "tilt": max(-TILT_MAX, min(TILT_MAX, tilt))}


_CYCLE = [("sticker", "yellow", 5.0), ("plain", "white", 0.0), ("ribbon", "blue", -3.0),
          ("board", "green", -4.0), ("sticker", "pink", -6.0), ("plain", "white", 0.0)]


def heuristic_plan(phrases, force_style=None):
    """Tanpa AI: penyangkal -> stempel merah; angka -> papan; penegasan/kutipan -> stabilo; sisanya bergilir."""
    out, k = [], 0
    for p in phrases:
        if force_style in STYLES:
            it = {"style": force_style}
        elif p.get("neg"):
            it = {"style": "stamp", "color": "red", "tilt": -10 if k % 2 == 0 else 9}
        elif p.get("number"):
            it = {"style": "board", "color": "yellow", "tilt": -4 if k % 2 == 0 else 4}
        elif p.get("bold") or p.get("quote"):
            it = {"style": "marker", "color": "yellow", "tilt": -2}
        else:
            st, col, tl = _CYCLE[k % len(_CYCLE)]
            it = {"style": st, "color": col, "tilt": tl}
            k += 1
        out.append(normalize_item(it))
    return out


def plan_key(phrases, theme="", force_style=None):
    blob = json.dumps([[p.get("text"), p.get("neg"), p.get("number"), p.get("bold"), p.get("quote")] for p in phrases]
                      + [theme, force_style or ""], ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:20]


def _prompt(phrases, theme, context):
    lines = []
    for i, p in enumerate(phrases):
        tags = [n for n, f in (("penyangkal", p.get("neg")), ("angka", p.get("number")),
                               ("penegasan", p.get("bold")), ("kutipan", p.get("quote"))) if f]
        lines.append(f'{i}. "{p["text"]}" (kalimat {int(p.get("sent", 0)) + 1})' + (f' [{", ".join(tags)}]' if tags else ""))
    return f"""Kamu art director video pendek vertikal (9:16) berbahasa Indonesia. Tentukan GAYA TEKS untuk tiap KATA KUNCI BESAR yang muncul di layar tepat saat diucapkan (efek kinetic typography).

GAYA (style):
- plain: huruf tebal berkontur, netral
- board: papan teks / label kotak berwarna, agak miring; cocok fakta, angka, istilah
- stamp: stempel bergaris ganda, miring, tinta pudar; cocok larangan, peringatan, "tidak/bukan", status (BAHAYA, SALAH, LUNAS)
- sticker: huruf berwarna dengan garis tepi putih tebal ala stiker; cocok emosi, seru, lucu, ringan
- ribbon: pita / banner horizontal berwarna; cocok nama, judul bagian, penekanan netral
- marker: sorotan stabilo di belakang teks; cocok poin penting dan kesimpulan
- neon: huruf bercahaya; cocok malam, misteri, horor, teknologi
WARNA (color): {", ".join(COLORS)}.
tilt: sudut miring dalam derajat, -14 sampai 14 (plain dan neon 0; ribbon -4..4; stamp 8..14 atau -8..-14).

ATURAN: sesuaikan gaya dengan MAKNA kata dan suasana cerita; variasikan (jangan 3 kata berurutan bergaya sama); pakai stamp/neon seperlunya; warna harus kontras dan serasi dengan suasana. Jangan mengubah teks kata kunci.
Balas HANYA satu JSON object (tanpa markdown): {{"items":[{{"i":0,"style":"stamp","color":"red","tilt":-10}}]}} dengan SATU entri per kata kunci (i = nomor di daftar).

TEMA / SUASANA: {theme or "(tidak disebut)"}
NARASI SCENE: {context[:700]}
KATA KUNCI:
""" + "\n".join(lines)


def ai_plan(phrases, theme="", context="", api_key=None, tag="", ai_json=None):
    """Rencana gaya dari AI (Gemini lalu Groq lewat story_gen._ai_json). None bila AI tidak menjawab;
    entri yang hilang / tak valid diisi heuristic_plan."""
    if not phrases:
        return []
    if ai_json is None:
        from . import story_gen
        ai_json = lambda prompt: story_gen._ai_json(prompt, api_key or "", story_gen.GEMINI_DEFAULT_MODEL,   # noqa: E731
                                                    expect="object", max_tokens=2500, tag=tag or "keypop")
    res = ai_json(_prompt(phrases, theme, context))
    items = res.get("items") if isinstance(res, dict) else None
    if not isinstance(items, list) or not items:
        return None
    base = heuristic_plan(phrases)
    out = list(base)
    for it in items:
        try:
            i = int(it.get("i"))
        except (AttributeError, TypeError, ValueError):
            continue
        if 0 <= i < len(out):
            out[i] = normalize_item(it, fallback=base[i])
    return out


# ------------------------------------------------------------------ gambar gaya
def render(lines, font, fs, item, accent=None, seed=0):
    """Layer RGBA satu kata kunci (sudah miring, margin transparan di sekeliling) untuk gaya `item`.
    accent: warna paksa untuk gaya plain (mis. emas untuk kata penegasan)."""
    style = item["style"]
    fill, ink = COLORS[item["color"]]
    lh = int(fs * 1.2)
    tw = max(font.getlength(ln) for ln in lines)
    th = lh * len(lines)
    padx, pady = int(fs * 0.38), int(fs * 0.16)
    m = int(fs * 0.7)
    bw, bh = int(tw) + 2 * padx, th + 2 * pady
    cw, ch = bw + 2 * m, bh + 2 * m
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    box = (m, m, m + bw, m + bh)
    rad = int(fs * 0.22)
    dark = tuple(int(c * 0.62) for c in fill)

    def put_text(draw, color, ox=0.0, oy=0.0, stroke=0, stroke_fill=None):
        y = m + pady + oy
        for ln in lines:
            x = m + padx + (tw - font.getlength(ln)) / 2 + ox
            draw.text((x, y), ln, font=font, fill=color, stroke_width=stroke, stroke_fill=stroke_fill)
            y += lh

    def shadow(draw_fn, dx, dy, blur, alpha):
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(sh), dx, dy, (0, 0, 0, alpha))
        return sh.filter(ImageFilter.GaussianBlur(blur))

    if style == "plain":
        # "black" diganti putih: huruf hitam berkontur hitam tidak terbaca
        col = accent or (fill if item["color"] not in ("white", "black") else (255, 255, 255))
        sw = max(3, int(round(fs * 0.09)))
        put_text(d, (0, 0, 0, 140), sw * 0.6, sw * 0.8, sw, (0, 0, 0, 140))
        put_text(d, (*col, 255), 0, 0, sw, (0, 0, 0, 255))

    elif style == "board":
        sh = shadow(lambda dr, dx, dy, c: dr.rounded_rectangle((box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy),
                                                               rad, fill=c), 6, 9, fs * 0.05, 120)
        layer.alpha_composite(sh)
        bwid = max(3, int(fs * 0.05))
        d.rounded_rectangle(box, rad, fill=(*fill, 255), outline=(*dark, 255), width=bwid)
        ins = int(fs * 0.09)
        d.rounded_rectangle((box[0] + ins, box[1] + ins, box[2] - ins, box[3] - ins), max(2, rad - ins // 2),
                            outline=(255, 255, 255, 110), width=max(1, bwid // 2))
        r = max(3, int(fs * 0.045))
        for nx, ny in ((box[0] + ins * 1.9, box[1] + ins * 1.9), (box[2] - ins * 1.9, box[1] + ins * 1.9),
                       (box[0] + ins * 1.9, box[3] - ins * 1.9), (box[2] - ins * 1.9, box[3] - ins * 1.9)):
            d.ellipse((nx - r, ny - r, nx + r, ny + r), fill=(*dark, 255))
        if sum(ink) > 600:
            put_text(d, (*ink, 255))
        else:
            put_text(d, (*ink, 255), 0, 0, 0)

    elif style == "stamp":
        col = fill if item["color"] not in ("white", "yellow") else COLORS["red"][0]
        lw = max(3, int(fs * 0.07))
        d.rounded_rectangle(box, rad, outline=(*col, 235), width=lw)
        ins = int(fs * 0.12)
        d.rounded_rectangle((box[0] + ins, box[1] + ins, box[2] - ins, box[3] - ins), max(2, rad - ins // 2),
                            outline=(*col, 235), width=max(2, lw // 3))
        put_text(d, (*col, 235))
        # tinta aus: bintik transparan acak (seed tetap supaya hasil render konsisten)
        rnd = random.Random(seed)
        holes = Image.frombytes("L", (cw, ch), rnd.randbytes(cw * ch)).point(lambda v: 0 if v < 30 else 255)
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), holes))

    elif style == "sticker":
        col = fill if item["color"] != "white" else COLORS["yellow"][0]
        sw = max(6, int(fs * 0.17))

        def _txt(dr, dx, dy, c):
            y = m + pady + dy
            for ln in lines:
                dr.text((m + padx + (tw - font.getlength(ln)) / 2 + dx, y), ln, font=font, fill=c,
                        stroke_width=sw + 3, stroke_fill=c)
                y += lh
        layer.alpha_composite(shadow(_txt, 5, 8, fs * 0.04, 130))
        put_text(d, (25, 25, 25, 255), 0, 0, sw + 3, (25, 25, 25, 255))
        put_text(d, (*col, 255), 0, 0, sw, (255, 255, 255, 255))

    elif style == "ribbon":
        x0, x1 = m - int(fs * 0.3), m + bw + int(fs * 0.3)
        notch = int(fs * 0.22)
        poly = [(x0, m), (x1, m), (x1 - notch, m + bh / 2), (x1, m + bh), (x0, m + bh), (x0 + notch, m + bh / 2)]
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(px + 5, py + 8) for px, py in poly], fill=(0, 0, 0, 120))
        layer.alpha_composite(sh.filter(ImageFilter.GaussianBlur(fs * 0.04)))
        d.polygon(poly, fill=(*fill, 255))
        lt = max(2, int(fs * 0.035))
        d.rectangle((x0 + notch, m + int(fs * 0.05), x1 - notch, m + int(fs * 0.05) + lt), fill=(255, 255, 255, 90))
        d.rectangle((x0 + notch, m + bh - int(fs * 0.05) - lt, x1 - notch, m + bh - int(fs * 0.05)), fill=(*dark, 255))
        put_text(d, (*ink, 255), 0, 0, 2 if sum(ink) > 600 else 0, (0, 0, 0, 200))

    elif style == "marker":
        sk = int(fs * 0.05)
        for i, ln in enumerate(lines):                  # satu sapuan stabilo per baris
            w = font.getlength(ln)
            xa = m + padx + (tw - w) / 2 - padx * 0.75
            xb = xa + w + padx * 1.5
            y0, y1 = m + pady + i * lh + int(fs * 0.27), m + pady + i * lh + int(fs * 1.27)
            d.polygon([(xa + sk, y0), (xb, y0 - sk), (xb - sk, y1), (xa, y1 + sk)], fill=(*fill, 238))
        put_text(d, (*ink, 255))

    else:  # neon
        col = fill if item["color"] not in ("white", "black") else COLORS["pink"][0]
        d.rounded_rectangle(box, rad, fill=(0, 0, 0, 90))
        glow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        put_text(ImageDraw.Draw(glow), (*col, 255), 0, 0, max(2, int(fs * 0.03)), (*col, 255))
        g1 = glow.filter(ImageFilter.GaussianBlur(fs * 0.16))
        g2 = glow.filter(ImageFilter.GaussianBlur(fs * 0.06))
        for g in (g1, g1, g2):
            layer.alpha_composite(g)
        core = tuple(min(255, int(c + (255 - c) * 0.72)) for c in col)
        put_text(d, (*core, 255))

    tilt = float(item.get("tilt") or 0.0)
    if abs(tilt) > 0.3:
        layer = layer.rotate(tilt, resample=Image.BICUBIC, expand=True)
    return layer


# ------------------------------------------------------------------ penempatan
def busyness(img, box):
    """Seberapa 'ramai' area box pada gambar (tepi + variasi kecerahan; kecil = area sepi)."""
    crop = img.crop(box).convert("L")
    w, h = crop.size
    if w < 3 or h < 3:
        return 0.0
    s = 96.0 / max(w, h)
    if s < 1:
        crop = crop.resize((max(3, int(w * s)), max(3, int(h * s))))
    edge = ImageStat.Stat(crop.filter(ImageFilter.FIND_EDGES)).mean[0]
    return edge + 0.5 * ImageStat.Stat(crop).stddev[0]


def choose_slot(probes, W, H, size, inner=0):
    """Pilih titik tengah (cx, cy) piksel yang paling sepi untuk layer berukuran `size`.
    probes: daftar frame RGB (mis. frame sekarang + frame papan 2D beberapa saat lagi); skor tiap posisi = yang terburuk.
    inner: margin transparan layer (tidak dihitung sebagai area teks)."""
    w, h = max(1, size[0] - 2 * inner), max(1, size[1] - 2 * inner)
    xs = (0.5,) if w > 0.62 * W else (0.5, 0.3, 0.7)
    best, best_s = (W / 2.0, H * 0.5), None
    for fy in (0.50, 0.30, 0.70, 0.16, 0.84):
        for fx in xs:
            cx = min(max(fx * W, w / 2 + 0.03 * W), W - w / 2 - 0.03 * W)
            cy = min(max(fy * H, h / 2 + 0.03 * H), H - h / 2 - 0.03 * H)
            box = (int(cx - w / 2), int(cy - h / 2), int(cx + w / 2), int(cy + h / 2))
            sc = max(busyness(p, box) for p in probes)
            sc += 6.0 * (abs(fy - 0.5) * 2 + abs(fx - 0.5) * 2)       # sedikit condong ke tengah
            if best_s is None or sc < best_s:
                best, best_s = (cx, cy), sc
    return best
