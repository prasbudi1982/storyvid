"""Paket publikasi: saran judul / deskripsi / hashtag (AI) dan pembuat thumbnail.

Saran metadata
  suggest(...)  -> {"titles": [{"text", "angle"}], "description", "hashtags": [...], "thumb": {"texts": [...], "image_prompt"}}
  Rantai penyedia sama dengan draft naskah: Nawaku -> Groq -> NVIDIA -> Gemini/Groq (story_gen._ai_json).

Thumbnail
  best_frame(video)                      -> gambar PIL (frame paling tajam/kontras dari video)
  frame_at(video, detik)                 -> gambar PIL pada waktu tertentu
  compose(img, aspect, text, ...)        -> gambar JPEG siap unggah (teks besar + kontur, kata **penting** berwarna aksen)
Gambar latar bisa dari generator gambar AI (imagegen, TANPA teks: teks digambar sendiri agar huruf selalu benar)
atau dari frame video. Dipakai app.py (/api/publish-kit, /api/cover-make).
"""
import io
import os
import re
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, ImageStat

from . import assets, dialog, story_gen

PLATFORMS = ("youtube", "shorts", "tiktok", "instagram")
COVER_ASPECTS = {"16:9": (1280, 720), "9:16": (1080, 1920), "1:1": (1080, 1080)}
TEXT_STYLES = ("yellow", "white", "box")
TEXT_POS = ("top", "center", "bottom")
ACCENT = (255, 214, 64)
MAX_JPEG_BYTES = 1_900_000          # batas thumbnail YouTube 2 MB

_PLATFORM_RULES = {
    "youtube": "YouTube video panjang: judul maksimal 70 karakter, kata kunci utama di depan, deskripsi 3-4 paragraf pendek.",
    "shorts": "YouTube Shorts: judul maksimal 60 karakter, to the point, deskripsi 1-2 kalimat.",
    "tiktok": "TikTok: judul/caption maksimal 90 karakter, nada santai, deskripsi 1-2 kalimat.",
    "instagram": "Instagram Reels: caption pembuka kuat satu kalimat, lalu 1-2 kalimat, nada hangat.",
}


# ---------------------------------------------------------------- saran metadata (AI)
def story_digest(title, intro_text, scenes, max_chars=3800):
    """Ringkasan teks cerita untuk prompt: judul, intro, lalu narasi tiap scene (penanda [A]/[B] dan ** dibuang)."""
    parts = []
    if title:
        parts.append(f"Judul/tema: {title}")
    if intro_text:
        parts.append(f"Intro: {intro_text}")
    for i, sc in enumerate(scenes or [], 1):
        if not isinstance(sc, dict):
            continue
        t = dialog.MARK_RE.sub(" ", assets.strip_emphasis(str(sc.get("text") or ""))).strip()
        if t:
            parts.append(f"Scene {i}: {t}")
    out = "\n".join(parts)
    if len(out) > max_chars:      # potong dari tengah: awal (pembuka) dan akhir (penutup) paling penting
        half = max_chars // 2
        out = out[:half] + "\n...\n" + out[-half:]
    return out


def _prompt(digest, platform, aspect):
    rule = _PLATFORM_RULES.get(platform, _PLATFORM_RULES["youtube"])
    return f"""Kamu editor konten video berbahasa Indonesia. Dari naskah video di bawah, buat paket publikasi.

ATURAN PLATFORM: {rule}

Kembalikan HANYA satu JSON object (tanpa markdown) dengan bentuk persis:
{{
  "titles": [{{"text": "judul", "angle": "penasaran|angka|emosi|manfaat|kontras"}}],
  "description": "deskripsi siap tempel",
  "hashtags": ["#satu", "#dua"],
  "thumb": {{"texts": ["TEKS 1", "TEKS 2", "TEKS 3"], "image_prompt": "prompt gambar bahasa Inggris"}}
}}

Ketentuan:
- titles: 5 judul dengan sudut pandang BERBEDA (angle berbeda-beda). Menarik tapi jujur: jangan menjanjikan hal yang tidak ada di naskah, jangan huruf besar semua, jangan emoji.
- description: kalimat pertama = pengait yang kuat; isi harus sesuai naskah; akhiri satu baris ajakan menonton/mengikuti.
- hashtags: 8-12 buah, relevan, tanpa spasi, campuran populer dan spesifik.
- thumb.texts: 3 pilihan teks thumbnail, MAKSIMAL 4 kata, huruf besar, tanpa emoji, singkat dan memancing rasa ingin tahu. Boleh bungkus 1 kata kunci dengan ** (contoh: "RAHASIA **TERLARANG**").
- thumb.image_prompt: bahasa Inggris, satu adegan paling dramatis/menarik dari cerita, subjek utama besar dan jelas, kontras tinggi, warna kuat, rasio {aspect}, sisakan area kosong yang tenang untuk teks, TANPA teks/huruf/logo/watermark di gambar.

NASKAH:
{digest}
"""


def _chat_json(prompt, nawaku_key=None, groq_key=None, nvidia_key=None, gemini_key=None, max_tokens=2500):
    """Coba penyedia berurutan sampai ada JSON object. Melempar RuntimeError (pesan Indonesia) bila semua gagal."""
    story_gen._load_env()
    nawaku_key = nawaku_key or os.environ.get("NAWAKU_API_KEY")
    groq_key = groq_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("GROQ_API_KEY")
    nvidia_key = nvidia_key or os.environ.get("NVIDIA_API_KEY")
    gemini_key = gemini_key or os.environ.get("GEMINI_API_KEY")
    providers = []
    if story_gen.OpenAI is not None:
        if nawaku_key:
            providers.append(("Nawaku", story_gen.OpenAI(api_key=nawaku_key, timeout=120, max_retries=1,
                              base_url=os.environ.get("NAWAKU_BASE_URL") or story_gen.NAWAKU_BASE_URL),
                              os.environ.get("NAWAKU_DRAFT_MODEL") or story_gen.NAWAKU_DEFAULT_MODEL))
        if groq_key:
            providers.append(("Groq", story_gen.OpenAI(api_key=groq_key, timeout=120, max_retries=1,
                              base_url=os.environ.get("OPENAI_BASE_URL") or "https://api.groq.com/openai/v1"),
                              story_gen.DEFAULT_MODEL))
        if nvidia_key:
            providers.append(("NVIDIA", story_gen.OpenAI(api_key=nvidia_key, timeout=120, max_retries=1,
                              base_url=story_gen.NVIDIA_BASE_URL),
                              os.environ.get("NVIDIA_MODEL") or story_gen.NVIDIA_DEFAULT_MODEL))
    errors = []
    for name, client, model in providers:
        try:
            r = client.chat.completions.create(model=model, temperature=0.8, max_tokens=max_tokens,
                                               messages=[{"role": "user", "content": prompt}])
            return story_gen._parse_json_object(r.choices[0].message.content, name)
        except Exception as e:  # noqa: BLE001  lanjut ke penyedia berikutnya
            errors.append(f"{name}: {str(e)[:120]}")
            print(f"[publish-kit] {name} gagal: {e}", flush=True)
    if gemini_key or groq_key:     # cadangan terakhir: Gemini (lalu Groq Qwen) lewat helper yang sudah ada
        res = story_gen._ai_json(prompt, gemini_key or "", story_gen.GEMINI_DEFAULT_MODEL,
                                 expect="object", max_tokens=max_tokens, tag="publish-kit")
        if res:
            return res
        errors.append("Gemini/Groq Qwen: tidak menjawab")
    if not (providers or gemini_key):
        raise RuntimeError("API key AI belum diatur (NAWAKU_API_KEY, GROQ_API_KEY, NVIDIA_API_KEY, atau GEMINI_API_KEY).")
    raise RuntimeError("Semua penyedia AI gagal: " + "; ".join(errors))


def _clean_hashtags(raw):
    out, seen = [], set()
    for h in raw if isinstance(raw, list) else re.split(r"[\s,]+", str(raw or "")):
        t = re.sub(r"[^\w]", "", str(h), flags=re.UNICODE)
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append("#" + t)
        if len(out) >= 15:
            break
    return out


def _clean_thumb_text(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    words = s.split(" ")[:4]
    return " ".join(words)[:34].strip()


def clean_result(ai, platform="youtube"):
    """Rapikan JSON AI: batas panjang, buang yang kosong, pastikan bentuknya tetap. Melempar RuntimeError bila kosong."""
    ai = ai if isinstance(ai, dict) else {}
    cap = {"shorts": 60, "tiktok": 90, "instagram": 100}.get(platform, 70)
    titles = []
    for it in ai.get("titles") if isinstance(ai.get("titles"), list) else []:
        text = str(it.get("text") if isinstance(it, dict) else it or "").strip().strip('"')
        if not text:
            continue
        angle = str(it.get("angle") or "").strip().lower()[:20] if isinstance(it, dict) else ""
        titles.append({"text": text[:cap + 30], "angle": angle, "too_long": len(text) > cap})
    th = ai.get("thumb") if isinstance(ai.get("thumb"), dict) else {}
    texts = [t for t in (_clean_thumb_text(x) for x in (th.get("texts") if isinstance(th.get("texts"), list) else [])) if t][:5]
    res = {
        "platform": platform,
        "titles": titles[:6],
        "description": str(ai.get("description") or "").strip()[:4000],
        "hashtags": _clean_hashtags(ai.get("hashtags")),
        "thumb": {"texts": texts, "image_prompt": str(th.get("image_prompt") or "").strip()[:700]},
    }
    if not (res["titles"] or res["description"]):
        raise RuntimeError("AI tidak menghasilkan judul atau deskripsi. Coba ulangi.")
    return res


def suggest(title, intro_text, scenes, platform="youtube", aspect="16:9", **keys):
    """Saran judul, deskripsi, hashtag, teks thumbnail dan prompt gambar thumbnail dari naskah."""
    platform = platform if platform in PLATFORMS else "youtube"
    digest = story_digest(title, intro_text, scenes)
    if len(digest) < 20:
        raise ValueError("Naskah masih kosong. Isi atau buat scene dulu agar AI punya bahan.")
    return clean_result(_chat_json(_prompt(digest, platform, aspect), **keys), platform)


# ---------------------------------------------------------------- frame video
def _duration(video):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", video], timeout=60)
    return max(0.1, float(out.strip()))


def frame_at(video, t, width=None):
    """Frame video pada detik t sebagai gambar PIL RGB (ukuran asli, atau dikecilkan ke `width`)."""
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, float(t)):.3f}", "-i", video, "-frames:v", "1"]
    if width:
        cmd += ["-vf", f"scale={int(width)}:-2"]
    cmd += ["-f", "image2pipe", "-vcodec", "png", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=120)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("Gagal mengambil frame dari video: " + r.stderr.decode("utf-8", "replace")[-200:])
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def _score(im):
    """Skor frame: tajam (tepi), kontras, berwarna; hukuman bila terlalu gelap/terang."""
    g = im.convert("L")
    edge = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0]
    st = ImageStat.Stat(g)
    contrast, mean = st.stddev[0], st.mean[0]
    r, gg, b = im.split()
    sat = ImageStat.Stat(ImageChops.difference(r, gg)).mean[0] + ImageStat.Stat(ImageChops.difference(gg, b)).mean[0]
    score = edge * 1.0 + contrast * 0.6 + sat * 0.4
    if mean < 40 or mean > 220:
        score *= 0.5
    return score


def best_frame(video, samples=14):
    """Frame terbaik dari video: contoh `samples` titik antara 8% dan 92% durasi, pilih skor tertinggi.
    Mengembalikan (gambar PIL ukuran asli, detik)."""
    dur = _duration(video)
    best_t, best_s = dur * 0.3, -1.0
    for k in range(samples):
        t = dur * (0.08 + 0.84 * k / max(1, samples - 1))
        try:
            s = _score(frame_at(video, t, width=360))
        except Exception:  # noqa: BLE001  satu titik gagal tidak menghentikan pencarian
            continue
        if s > best_s:
            best_t, best_s = t, s
    return frame_at(video, best_t), best_t


# ---------------------------------------------------------------- font & teks
_FONT_FALLBACKS = (
    "/system/fonts/Roboto-Black.ttf", "/system/fonts/Roboto-Bold.ttf", "/system/fonts/NotoSans-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def _font(fonts_dir, name, size):
    cands = []
    if name and fonts_dir:
        cands.append(os.path.join(fonts_dir, os.path.basename(name)))
    if fonts_dir:
        cands.append(os.path.join(fonts_dir, "font.ttf"))
    cands += _FONT_FALLBACKS
    for p in cands:
        try:
            return ImageFont.truetype(p, int(size))
        except OSError:
            continue
    try:
        return ImageFont.load_default(int(size))
    except TypeError:
        return ImageFont.load_default()


def _tokens(text):
    """'RAHASIA **TERLARANG** ini' -> [(kata, aksen?)]. Penanda ** boleh melingkupi beberapa kata."""
    out, accent = [], False
    for part in re.split(r"(\*\*)", str(text or "")):
        if part == "**":
            accent = not accent
            continue
        out += [(w, accent) for w in part.split()]
    return out


def _layout(tokens, fonts_dir, font_name, box_w, box_h, start, max_lines):
    """Cari ukuran font terbesar (<= start) yang membuat teks muat di kotak. Return (font, baris, tinggi_baris)."""
    size = int(start)
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while True:
        font = _font(fonts_dir, font_name, size)
        space = probe.textlength(" ", font=font)
        lines, cur, cur_w = [], [], 0.0
        for w, acc in tokens:
            ww = probe.textlength(w, font=font)
            if cur and cur_w + space + ww > box_w:
                lines.append(cur)
                cur, cur_w = [], 0.0
            cur_w += (space if cur else 0) + ww
            cur.append((w, acc, ww))
        if cur:
            lines.append(cur)
        line_h = int(size * 1.12)
        too_wide = any(sum(t[2] for t in ln) + space * (len(ln) - 1) > box_w for ln in lines)
        if (len(lines) <= max_lines and len(lines) * line_h <= box_h and not too_wide) or size <= 24:
            return font, lines, line_h, space
        size = int(size * 0.92)


def _color(style, acc, has_accent):
    """Warna kata: kata **aksen** kuning; gaya 'yellow' tanpa aksen = semua kuning; selain itu putih."""
    if acc or (style == "yellow" and not has_accent):
        return ACCENT
    return (255, 255, 255)


def _draw_text(canvas, text, aspect, style, pos, fonts_dir, font_name):
    W, H = canvas.size
    tokens = _tokens(text)
    if not tokens:
        return canvas
    has_accent = any(a for _w, a in tokens)
    margin = int(W * 0.06)
    box_w = W - 2 * margin
    vertical = H > W
    box_h = int(H * (0.30 if vertical else 0.46))
    start = int(H * (0.085 if vertical else 0.20))
    font, lines, line_h, space = _layout(tokens, fonts_dir, font_name, box_w, box_h, start, 4 if vertical else 3)
    total_h = len(lines) * line_h
    if pos == "top":
        y0 = int(H * (0.12 if vertical else 0.07))      # Shorts/Reels menutupi bawah: teks vertikal di atas
    elif pos == "center":
        y0 = (H - total_h) // 2
    else:
        y0 = H - total_h - int(H * (0.14 if vertical else 0.07))
    pad = int(line_h * 0.35)
    # pita gelap lembut di belakang teks supaya terbaca di latar apa pun
    scrim = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    top, bot = max(0, y0 - pad * 2), min(H, y0 + total_h + pad * 2)
    for yy in range(top, bot):
        edge = min(yy - top, bot - yy) / max(1.0, (bot - top) / 2.0)
        sd.line([(0, yy), (W, yy)], fill=(0, 0, 0, int(150 * min(1.0, edge * 1.6))))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), scrim)
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shd = ImageDraw.Draw(shadow)
    d = ImageDraw.Draw(canvas)
    stroke = max(2, int(font.size * 0.09))
    y = y0
    for ln in lines:
        lw = sum(t[2] for t in ln) + space * (len(ln) - 1)
        x = (W - lw) / 2.0
        if style == "box":
            d.rounded_rectangle([x - pad, y - pad // 2, x + lw + pad, y + line_h - pad // 4], radius=int(pad * 0.7),
                                fill=(15, 15, 20, 215))
        for w, acc, ww in ln:
            if style == "box":
                d.text((x, y), w, font=font, fill=_color(style, acc, has_accent))
            else:
                base = _color(style, acc, has_accent)
                shd.text((x + stroke * 0.5, y + stroke * 0.9), w, font=font, fill=(0, 0, 0, 200),
                         stroke_width=stroke, stroke_fill=(0, 0, 0, 200))
                d.text((x, y), w, font=font, fill=base, stroke_width=stroke, stroke_fill=(0, 0, 0))
            x += ww + space
        y += line_h
    if style != "box":
        shadow = shadow.filter(ImageFilter.GaussianBlur(stroke * 0.8))
        canvas = Image.alpha_composite(canvas, shadow)
        # gambar ulang teks di atas bayangan agar bayangan tidak menutupi huruf
        d = ImageDraw.Draw(canvas)
        y = y0
        for ln in lines:
            lw = sum(t[2] for t in ln) + space * (len(ln) - 1)
            x = (W - lw) / 2.0
            for w, acc, ww in ln:
                base = _color(style, acc, has_accent)
                d.text((x, y), w, font=font, fill=base, stroke_width=stroke, stroke_fill=(0, 0, 0))
                x += ww + space
            y += line_h
    return canvas


# ---------------------------------------------------------------- komposisi akhir
def _fit(img, size):
    """Isi kanvas `size`. Rasio mirip -> potong tengah. Rasio jauh beda (mis. frame 9:16 untuk thumbnail 16:9)
    -> latar buram dari gambar yang sama + gambar utuh di tengah, supaya subjek tidak terpotong."""
    W, H = size
    ar_i, ar_c = img.width / float(img.height), W / float(H)
    if abs(ar_i / ar_c - 1.0) <= 0.18:
        return ImageOps.fit(img, size, Image.LANCZOS, centering=(0.5, 0.45))
    bg = ImageOps.fit(img, size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(max(W, H) * 0.02))
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    fg = ImageOps.contain(img, size, Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    return bg


def compose(img, aspect="16:9", text="", style="yellow", pos=None, fonts_dir=None, font_name=None):
    """Gambar latar + teks -> JPEG bytes (<= ~1.9 MB)."""
    aspect = aspect if aspect in COVER_ASPECTS else "16:9"
    size = COVER_ASPECTS[aspect]
    style = style if style in TEXT_STYLES else "yellow"
    if pos not in TEXT_POS:
        pos = "top" if aspect == "9:16" else "bottom"
    base = _fit(img.convert("RGB"), size)
    base = ImageEnhance.Contrast(base).enhance(1.08)
    base = ImageEnhance.Color(base).enhance(1.12)
    canvas = _draw_text(base.convert("RGBA"), text, aspect, style, pos, fonts_dir, font_name) if str(text or "").strip() \
        else base.convert("RGBA")
    rgb = canvas.convert("RGB")
    q = 92
    while True:
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() <= MAX_JPEG_BYTES or q <= 60:
            return buf.getvalue()
        q -= 8
