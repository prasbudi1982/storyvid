"""Generator gambar dengan rantai penyedia: Nawaku -> fallback AI Studio.

Pengaturan di .env (nilai true/false, juga 1/0, yes/no, on/off):
  NAWAKU_IMAGE=true      aktifkan Nawaku untuk gambar   (tak diisi: aktif bila NAWAKU_API_KEY ada)
  AISTUDIO_IMAGE=true    aktifkan AI Studio untuk gambar (tak diisi: aktif bila AISTUDIO_API_KEY ada)
Kombinasi: keduanya true -> Nawaku dulu, bila gagal (saldo, key, endpoint, jaringan, dsb.) lanjut AI Studio;
           satu true -> hanya itu; keduanya false -> error yang menjelaskan cara mengaktifkan.

Nawaku   (OpenAI-compatible): NAWAKU_API_KEY, NAWAKU_BASE_URL (https://api.nawaku.com/v1), NAWAKU_IMAGE_MODEL.
           Urutan: POST {base}/images/generations, lalu {base}/chat/completions (modalities image+text).
AI Studio: AISTUDIO_API_KEY, AISTUDIO_BASE_URL (https://aistudio.id/v1), AISTUDIO_IMAGE_MODEL (banana-pro),
           AISTUDIO_IMAGE_SIZE (1024x1024). POST {base}/images/generations, response_format=url.
Dipakai app.py (/api/generate-image); bytes gambar disimpan ke aset oleh pemanggil.
"""
import base64
import os
import re
import time

from storyvid import aistudio_tts

NAWAKU_BASE_URL = "https://api.nawaku.com/v1"
NAWAKU_MODEL = "google/gemini-3.1-flash-lite-image"
AISTUDIO_BASE_URL = aistudio_tts.DEFAULT_BASE_URL
AISTUDIO_MODEL = "banana-pro"
AISTUDIO_SIZE = "1024x1024"
ASPECTS = ("9:16", "16:9", "1:1", "3:4", "4:3")
TIMEOUT = 180

# Gaya visual gambar AI: id -> (label UI, arahan gaya untuk model). "auto" = tanpa arahan (model menentukan sendiri).
IMAGE_STYLES = {
    "auto":        ("Otomatis (ikut prompt)", ""),
    "realistic":   ("Realistik (foto)", "photorealistic photograph, natural lighting, realistic textures, sharp detail, shot on a professional camera"),
    "cinematic":   ("Sinematik", "cinematic film still, dramatic lighting, shallow depth of field, anamorphic look, rich color grading"),
    "illustration": ("Ilustrasi digital", "polished digital illustration, clean shapes, rich colors, detailed concept-art feel"),
    "flat":        ("Flat / vektor", "flat vector illustration, simple geometric shapes, solid colors, no gradients, clean edges, minimal shading"),
    "sketch":      ("Sketsa pensil", "hand-drawn pencil sketch, visible graphite strokes, cross-hatching, monochrome on paper texture"),
    "ink":         ("Tinta / garis hitam-putih", "black ink drawing, bold line art, high contrast black and white, woodcut-like shading"),
    "watercolor":  ("Cat air", "soft watercolor painting, bleeding washes, paper grain, delicate pigment gradients"),
    "oil":         ("Lukisan cat minyak", "classical oil painting, visible brush strokes, rich impasto texture, painterly lighting"),
    "anime":       ("Anime", "anime style illustration, clean cel shading, expressive vivid colors, detailed background art"),
    "cartoon":     ("Kartun", "playful 2D cartoon style, thick outlines, bright saturated colors, simplified exaggerated forms"),
    "comic":       ("Komik / pop art", "comic book style, halftone dots, bold inked outlines, dynamic composition, pop-art colors"),
    "3d":          ("Render 3D", "stylized 3D render, soft global illumination, smooth materials, high-quality CGI"),
    "papercut":    ("Paper cut / kolase", "layered paper-cut collage, handmade cut-out shapes, subtle drop shadows, craft texture"),
    "minimal":     ("Minimalis", "minimalist composition, lots of negative space, limited color palette, simple forms"),
    "vintage":     ("Vintage / retro", "retro vintage poster look, faded colors, film grain, 1970s print aesthetic"),
    "neon":        ("Neon / cyberpunk", "neon cyberpunk aesthetic, glowing lights, dark moody city atmosphere, vivid magenta and cyan"),
}


def style_list():
    """[{id, label}] untuk dropdown UI (urutan = urutan IMAGE_STYLES)."""
    return [{"id": k, "label": v[0]} for k, v in IMAGE_STYLES.items()]


def style_directive(style):
    """Arahan gaya (bahasa Inggris) untuk satu id gaya; '' bila kosong / 'auto' / tak dikenal."""
    return (IMAGE_STYLES.get(str(style or "").strip().lower()) or ("", ""))[1]


def apply_style(prompt, style):
    """Tambahkan arahan gaya ke prompt. Gaya kosong / 'auto' / tak dikenal -> prompt apa adanya."""
    directive = style_directive(style)
    return f"{prompt}\n\nVisual style: {directive}." if directive else prompt

_DATA_URI = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,([A-Za-z0-9+/=\s]+)")


class ImageGenError(RuntimeError):
    pass


def _b64(s):
    s = re.sub(r"\s+", "", s or "")
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _from_url(url, headers, requests):
    m = _DATA_URI.match(url or "")
    if m:
        return _b64(m.group(1))
    if str(url).startswith(("http://", "https://")):
        r = requests.get(url, timeout=TIMEOUT)
        if r.status_code in (401, 403) and headers:
            r = requests.get(url, headers={"Authorization": headers.get("Authorization", "")}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise ImageGenError(f"gagal mengunduh gambar hasil (HTTP {r.status_code})")
        return r.content
    return None


def _extract_images(data, headers, requests):
    """Ambil semua gambar (bytes) dari respons berformat OpenAI Images / chat / Gemini native."""
    out = []
    if not isinstance(data, dict):
        return out
    # OpenAI Images: {"data":[{"b64_json":..} | {"url":..}]}
    for it in data.get("data") or []:
        if not isinstance(it, dict):
            continue
        if it.get("b64_json"):
            out.append(_b64(it["b64_json"]))
        elif it.get("url"):
            b = _from_url(it["url"], headers, requests)
            if b:
                out.append(b)
    # Chat completions: message.images[].image_url.url, content[] bagian image_url, atau data URI di teks
    for ch in data.get("choices") or []:
        msg = (ch or {}).get("message") or {}
        for im in msg.get("images") or []:
            url = (im.get("image_url") or {}).get("url") if isinstance(im, dict) else None
            b = _from_url(url, headers, requests) if url else None
            if b:
                out.append(b)
        content = msg.get("content")
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                url = (part.get("image_url") or {}).get("url") if part.get("type") == "image_url" else None
                b = _from_url(url, headers, requests) if url else None
                if b:
                    out.append(b)
        elif isinstance(content, str):
            for m in _DATA_URI.finditer(content):
                out.append(_b64(m.group(1)))
    # Gemini native: candidates[].content.parts[].inlineData.data
    for cand in data.get("candidates") or []:
        for part in ((cand or {}).get("content") or {}).get("parts") or []:
            blob = part.get("inlineData") or part.get("inline_data") or {}
            if blob.get("data"):
                out.append(_b64(blob["data"]))
    return out


def _err_text(r):
    try:
        j = r.json()
        e = j.get("error", j)
        if isinstance(e, dict):
            e = e.get("message") or e
        return str(e)[:300]
    except Exception:  # noqa: BLE001
        return (r.text or "")[:300]


def _post(requests, url, headers, body):
    """POST dengan 1x ulang untuk 429/5xx sementara."""
    r = requests.post(url, headers=headers, json=body, timeout=TIMEOUT)
    if r.status_code in (429, 502, 503, 504):
        time.sleep(3)
        r = requests.post(url, headers=headers, json=body, timeout=TIMEOUT)
    return r


def _flag(name, default):
    v = os.environ.get(name)
    if v is None or not str(v).strip():
        return default
    return str(v).strip().lower() in ("1", "true", "yes", "on", "ya")


def _load_env():
    try:
        from storyvid import story_gen
        story_gen._load_env()   # muat .env bila belum (tidak menimpa env yang ada)
    except Exception:  # noqa: BLE001
        pass


def providers(nawaku_key=None, aistudio_key=None):
    """Rantai aktif sesuai .env: list [(nama, kunci)] dengan urutan Nawaku lalu AI Studio."""
    _load_env()
    nk = (nawaku_key or os.environ.get("NAWAKU_API_KEY") or "").strip()
    ak = (aistudio_key or aistudio_tts._load_key() or "").strip()
    chain = []
    if _flag("NAWAKU_IMAGE", bool(nk)):
        chain.append(("Nawaku", nk))
    if _flag("AISTUDIO_IMAGE", bool(ak)):
        chain.append(("AI Studio", ak))
    return chain


# Penyedia yang menerima gambar referensi (chat/completions multimodal). AI Studio hanya teks.
_REF_PROVIDERS = ("Nawaku", "AI Studio")
REF_INSTRUCTION = ("The attached image is the previous frame of the SAME continuous animation/scene. Keep exactly the same place, "
                   "character design, outfit, art style, colors, light and camera framing; change only what the description below says.\n\n")
# Beberapa gambar acuan aset cerita (karakter/lokasi/properti) + opsional frame sebelumnya: dipakai bersama.
REF_INSTRUCTION_MULTI = ("The attached images are visual references for the SAME story: character, location and prop reference sheets "
                         "(and possibly the previous frame). Keep every referenced character's face, hair, outfit and proportions, "
                         "every referenced location's layout and look, and every referenced prop's design exactly as in the references, "
                         "in the same art style; compose a new image that follows the description below. A reference sheet may show several "
                         "pictures with a name label under each: the labels only tell who or what is who, so use them to match names in the "
                         "description, and never draw the labels, frames or sheet layout in the new image.\n\n")


def _as_refs(ref_image):
    """ref_image bisa bytes tunggal atau daftar bytes (maks 3) -> daftar bytes tanpa yang kosong."""
    if not ref_image:
        return []
    items = list(ref_image) if isinstance(ref_image, (list, tuple)) else [ref_image]
    return [b for b in items if b][:3]


def _ref_data_uri(ref_image):
    """Bytes gambar -> data URI untuk content image_url."""
    import base64
    mime = "image/png"
    if ref_image[:3] == b"\xff\xd8\xff":
        mime = "image/jpeg"
    elif ref_image[:4] == b"RIFF":
        mime = "image/webp"
    return f"data:{mime};base64," + base64.b64encode(ref_image).decode("ascii")


def _nawaku(prompt, key, aspect, requests, ref_image=None, ref_instruction=None):
    base = (os.environ.get("NAWAKU_BASE_URL") or NAWAKU_BASE_URL).rstrip("/")
    model = os.environ.get("NAWAKU_IMAGE_MODEL") or NAWAKU_MODEL
    where = f"Nawaku: {base}, model: {model}"
    if not key:
        raise ImageGenError("NAWAKU_API_KEY belum diatur")
    if "aistudio" in base.lower():
        raise ImageGenError(f"NAWAKU_BASE_URL menunjuk ke AI Studio ({base}); set ke {NAWAKU_BASE_URL}")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    full_prompt = f"{prompt}\n\nAspect ratio {aspect}."
    content = full_prompt
    refs = _as_refs(ref_image)
    if refs:
        full_prompt = (ref_instruction or REF_INSTRUCTION) + full_prompt
        content = [{"type": "text", "text": full_prompt}] + [
            {"type": "image_url", "image_url": {"url": _ref_data_uri(b)}} for b in refs]
    errors = []
    try:
        r = None if refs else _post(requests, f"{base}/images/generations", headers,
                  {"model": model, "prompt": full_prompt, "n": 1, "aspect_ratio": aspect})
        if r is None:
            pass   # dengan gambar referensi: langsung ke chat/completions (images/generations hanya menerima teks)
        elif r.status_code == 200:
            imgs = _extract_images(r.json(), headers, requests)
            if imgs:
                return imgs[0]
            errors.append("images/generations: respons tanpa gambar")
        elif r.status_code in (401, 403):
            raise ImageGenError(f"API key ditolak (HTTP {r.status_code}): {_err_text(r)}")
        elif r.status_code == 402:
            raise ImageGenError(f"saldo belum memenuhi syarat gambar (biasanya min. $1): {_err_text(r)}")
        elif r.status_code != 404:   # 404 = endpoint tak ada di Nawaku; normal, lanjut ke chat/completions
            errors.append(f"images/generations HTTP {r.status_code}: {_err_text(r)}")
    except requests.RequestException as e:
        errors.append(f"images/generations: {type(e).__name__}: {e}")
    try:
        r = _post(requests, f"{base}/chat/completions", headers,
                  {"model": model, "modalities": ["image", "text"],
                   "messages": [{"role": "user", "content": content}],
                   "image_config": {"aspect_ratio": aspect}})
        if r.status_code == 200:
            imgs = _extract_images(r.json(), headers, requests)
            if imgs:
                return imgs[0]
            errors.append("chat/completions: respons tanpa gambar")
        elif r.status_code in (401, 403):
            raise ImageGenError(f"API key ditolak (HTTP {r.status_code}): {_err_text(r)}")
        elif r.status_code == 402:
            raise ImageGenError(f"saldo belum memenuhi syarat gambar (biasanya min. $1): {_err_text(r)}")
        else:
            errors.append(f"chat/completions HTTP {r.status_code}: {_err_text(r)}")
    except requests.RequestException as e:
        errors.append(f"chat/completions: {type(e).__name__}: {e}")
    raise ImageGenError(f"({where}) " + " | ".join(errors))


def _aistudio(prompt, key, aspect, requests, ref_image=None, ref_instruction=None):
    base = (os.environ.get("AISTUDIO_BASE_URL") or AISTUDIO_BASE_URL).rstrip("/")
    model = os.environ.get("AISTUDIO_IMAGE_MODEL") or AISTUDIO_MODEL
    where = f"AI Studio: {base}, model: {model}"
    if not key:
        raise ImageGenError("AISTUDIO_API_KEY belum diatur")
    from storyvid import aihttp
    requests = aihttp                       # header browser + curl_cffi bila ada (hindari verifikasi bot gateway)
    headers = aihttp.headers(key)
    full_prompt = prompt
    body = {"model": model, "prompt": prompt, "size": os.environ.get("AISTUDIO_IMAGE_SIZE") or AISTUDIO_SIZE,
            "aspect_ratio": aspect, "response_format": "url", "n": 1}
    refs = _as_refs(ref_image)
    if refs:
        full_prompt = (ref_instruction or REF_INSTRUCTION) + full_prompt
        body["prompt"] = full_prompt
        body["image_references"] = [_ref_data_uri(b) for b in refs]
    try:
        r = _post(requests, f"{base}/images/generations", headers, body)
    except requests.RequestException as e:
        raise ImageGenError(f"({where}) tidak terjangkau: {type(e).__name__}: {e}") from e
    if aihttp.challenge_message(r):
        raise ImageGenError(aihttp.challenge_message(r))
    if r.status_code in (401, 403):
        raise ImageGenError(f"API key ditolak (HTTP {r.status_code}): {_err_text(r)}")
    if r.status_code == 402:
        raise ImageGenError(f"saldo/kredit tidak cukup: {_err_text(r)}")
    if r.status_code != 200:
        raise ImageGenError(f"({where}) HTTP {r.status_code}: {_err_text(r)}")
    try:
        data = r.json()
    except ValueError:
        raise ImageGenError(f"({where}) respons bukan JSON") from None
    if isinstance(data, dict) and data.get("success") is False:
        raise ImageGenError(f"({where}) {_err_text(r)}")
    imgs = _extract_images(data, headers, requests)
    if not imgs:
        keys = list(data) if isinstance(data, dict) else type(data).__name__
        raise ImageGenError(f"({where}) respons tanpa gambar (field: {keys})")
    return imgs[0]


_RUNNERS = {"Nawaku": _nawaku, "AI Studio": _aistudio}


def generate_image(prompt, aspect="9:16", nawaku_key=None, aistudio_key=None, ref_image=None, info=None, ref_instruction=None):
    """Buat satu gambar dari prompt lewat rantai penyedia aktif. Mengembalikan bytes gambar (PNG/JPEG/WEBP).

    ref_image: bytes tunggal atau daftar bytes (maks 3). ref_instruction: awalan prompt untuk acuan (bawaan REF_INSTRUCTION)."""
    import requests

    prompt = str(prompt or "").strip()
    if not prompt:
        raise ImageGenError("Prompt gambar kosong")
    aspect = aspect if aspect in ASPECTS else "9:16"
    chain = providers(nawaku_key, aistudio_key)
    if not chain:
        raise ImageGenError("Tidak ada penyedia gambar aktif. Isi NAWAKU_API_KEY dan/atau AISTUDIO_API_KEY di .env "
                            "dan pastikan NAWAKU_IMAGE / AISTUDIO_IMAGE tidak diset false, lalu restart server.")
    errors = []
    info = info if info is not None else {}
    info["ref_used"], info["note"] = False, ""
    ref_image = _as_refs(ref_image)
    if ref_image:
        ref_errs = []
        for name, key in chain:
            if name not in _REF_PROVIDERS:
                continue
            try:
                img = _RUNNERS[name](prompt, key, aspect, requests, ref_image=ref_image, ref_instruction=ref_instruction)
                info["ref_used"] = True
                return img
            except ImageGenError as e:
                ref_errs.append(f"[{name}] {e}")
        detail = " | ".join(ref_errs)[:200] if ref_errs else "tidak ada penyedia aktif yang mendukung referensi"
        info["note"] = f"Gambar referensi tidak dipakai ({detail}); gambar dibuat dari prompt teks saja."
    for name, key in chain:
        try:
            return _RUNNERS[name](prompt, key, aspect, requests)
        except ImageGenError as e:
            errors.append(f"[{name}] {e}")
    raise ImageGenError("Gagal membuat gambar. " + " -> ".join(errors))
