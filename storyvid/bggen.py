"""Latar Cerita 2D buatan AI. AI hanya mengirim DATA (warna + bentuk), kode di sini yang memeriksa dan menggambar.

Hasil disimpan per projek di assets/latar/<kunci>.json; hapus file itu untuk meminta gambar ulang.
Gagal / tidak valid -> None, dan Cerita 2D memakai latar bawaan.
Dinyalakan per projek lewat latar_ai.json: daftar judul scene, atau ["*"] untuk semua scene.
"""
import hashlib
import json
import math
import os
import re

from PIL import Image

MAX_SHAPES, MIN_SHAPES, MAX_PTS = 120, 10, 24
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _color(v):
    v = str(v or "").strip()
    return v.lower() if _HEX.fullmatch(v) else None


def _num(v):
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    return round(max(-0.2, min(1.2, float(v))), 4) if ok else None


def clean(raw):
    """Data mentah -> {"sky": [atas, bawah], "shapes": [...]} atau None. Idempoten."""
    if not isinstance(raw, dict):
        return None
    sky = raw.get("sky")
    sky = [_color(c) for c in sky[:2]] if isinstance(sky, list) else []
    if len(sky) != 2 or not all(sky):
        return None
    out = []
    items = raw.get("shapes") if isinstance(raw.get("shapes"), list) else []
    for sh in items[:MAX_SHAPES]:
        if not isinstance(sh, dict) or not _color(sh.get("fill")):
            continue
        fill = _color(sh.get("fill"))
        box = sh.get("ellipse")
        if isinstance(box, list) and len(box) == 4:
            b = [_num(v) for v in box]
            if None not in b and b[2] > b[0] and b[3] > b[1]:
                out.append({"ellipse": b, "fill": fill})
            continue
        pts = []
        for q in (sh.get("pts") if isinstance(sh.get("pts"), list) else [])[:MAX_PTS]:
            if isinstance(q, list) and len(q) >= 2:
                x, y = _num(q[0]), _num(q[1])
                if x is not None and y is not None:
                    pts.append([x, y])
        if len(pts) >= 3:
            out.append({"pts": pts, "fill": fill})
    return {"sky": sky, "shapes": out} if len(out) >= MIN_SHAPES else None


def paint(data, far, W, Wp, H):
    """Gambar data bersih ke lapisan far (_SD selebar Wp). -> langit / dinding RGB (W x H)."""
    rgb = lambda c: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))      # noqa: E731
    m = Image.linear_gradient("L").resize((W, H), Image.BILINEAR)
    sky = Image.composite(Image.new("RGB", (W, H), rgb(data["sky"][1])), Image.new("RGB", (W, H), rgb(data["sky"][0])), m)
    for sh in data["shapes"]:
        col = rgb(sh["fill"]) + (255,)
        if "ellipse" in sh:
            x0, y0, x1, y1 = sh["ellipse"]
            far.ell(x0 * Wp, y0 * H, x1 * Wp, y1 * H, col)
        else:
            far.poly([(x * Wp, y * H) for x, y in sh["pts"]], col)
    return sky


def _prompt(sentences, title, setting, tm, ground):
    return (
        "Kamu ilustrator latar bergaya flat vector. Gambar HANYA latar (tanpa manusia, hewan, tulisan, darah) untuk scene vertikal 9:16.\n"
        f"Judul: {title}\nNarasi: {' '.join(sentences)}\nLokasi kira-kira: {setting}; waktu: {tm}.\n"
        "Balas SATU objek JSON saja:\n"
        '{"sky": ["#rrggbb", "#rrggbb"], "shapes": [{"pts": [[x, y], ...], "fill": "#rrggbb"}, {"ellipse": [x0, y0, x1, y1], "fill": "#rrggbb"}]}\n'
        f"Aturan: koordinat 0..1 (x kiri ke kanan, y atas ke bawah). Garis tanah di y = {ground:.2f}.\n"
        "sky = warna atas dan bawah langit (atau dinding bila dalam ruangan).\n"
        "Urutan shapes dari paling belakang ke paling depan: pemandangan jauh, bangunan / dinding, "
        f"lantai atau tanah (wajib menutup penuh x 0..1 dari y {ground:.2f} sampai 1), lalu detail.\n"
        "40 sampai 90 shapes, maksimal 24 titik per bentuk. Buat khas sesuai narasi dan berlapis (jendela, pintu, atap, pohon, perabot).\n"
        f"Bagian tengah di sekitar y {ground - 0.20:.2f} sampai {ground + 0.06:.2f} jangan diisi benda besar mencolok karena ditempati tokoh."
    )


def generate(sentences, title, setting, tm, ground, project, api_key=None, tag="latar"):
    """-> data latar bersih (dari file projek atau AI), atau None."""
    isi = re.sub(r"[^a-z0-9]+", "", " ".join(sentences).lower())      # tidak berubah walau pemotongan kalimat / tanda baca beda
    key = hashlib.sha1(json.dumps(["latar-v1", isi, str(title).strip(), setting, tm], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    path = os.path.join(project, "assets", "latar", f"{key}.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = clean(json.load(f))
        if data:
            return data
    except (OSError, ValueError):
        pass
    from . import story_gen
    story_gen._load_env()
    try:
        raw = story_gen._ai_json(_prompt(sentences, title, setting, tm, ground), api_key or os.environ.get("GEMINI_API_KEY"),
                                 story_gen.GEMINI_DEFAULT_MODEL, expect="object", max_tokens=12288, tag=tag)
    except Exception as e:  # noqa: BLE001
        print(f"[{tag}] latar AI gagal: {e}", flush=True)
        return None
    data = clean(raw)
    if data:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            pass
    return data


def enabled(project, title):
    try:
        with open(os.path.join(project, "latar_ai.json"), encoding="utf-8") as f:
            names = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(names, list) and ("*" in names or str(title).strip() in names)
