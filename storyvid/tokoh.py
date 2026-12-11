"""Resep tampilan tokoh Cerita 2D. AI hanya memilih komponen + warna (data), kode ini yang memeriksa dan menggambar.

Resep disimpan per projek di resep_tokoh.json ({id tokoh: resep}), jadi tokoh konsisten di semua scene dan bisa diubah manual.
Isi {"_mati": true} di file itu untuk mematikan. Kerangka tubuh tetap bawaan, sehingga semua pose tetap jalan.
"""
import json
import math
import os
import re

KINDS = ("man", "woman", "child", "official", "farmer")      # tokoh manusia biasa; kostum khusus / hewan tidak diubah
PILIHAN = {"rambut": ("pendek", "panjang", "keriting", "sanggul", "kuncir", "botak"),
           "atasan": ("kemeja", "kaos", "hoodie", "jaket", "jas", "seragam", "gamis"),
           "bawahan": ("celana", "celana_pendek", "rok", "rok_panjang"),
           "kepala": ("tanpa", "peci", "hijab", "caping", "helm", "topi")}
AKSESORI = ("kacamata", "kumis", "janggut", "tas", "tanda_pengenal", "dasi", "celemek")
WARNA = {"kulit": "#c99a74", "warna_rambut": "#32221c", "warna_atasan": "#3e6698", "warna_bawahan": "#2d3750", "warna_kepala": "#2b2b33"}
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def clean(raw):
    """Data mentah -> resep lengkap dan valid, atau None. Idempoten."""
    if not isinstance(raw, dict) or not any(k in raw for k in list(PILIHAN) + list(WARNA)):
        return None
    out = {}
    for k, opts in PILIHAN.items():
        v = str(raw.get(k) or "").strip().lower().replace(" ", "_")
        out[k] = v if v in opts else opts[0]
    for k, default in WARNA.items():
        v = str(raw.get(k) or "").strip()
        out[k] = v.lower() if _HEX.fullmatch(v) else default
    acc = raw.get("aksesori") if isinstance(raw.get("aksesori"), (list, tuple)) else []
    out["aksesori"] = [a for a in AKSESORI if a in acc]
    return out


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def as_key(r):
    """Resep -> tuple yang bisa masuk kunci cache sprite."""
    return tuple((k, tuple(v) if isinstance(v, list) else v) for k, v in sorted(r.items()))


def back(d, X, Y, r, head, hr):
    """Bagian di belakang badan / kepala."""
    def ell(x0, y0, x1, y1, col):
        d.ellipse((X(head[0] + hr * x0), Y(head[1] + hr * y0), X(head[0] + hr * x1), Y(head[1] + hr * y1)), fill=col)

    hair = rgb(r["warna_rambut"])
    if r["kepala"] == "hijab":
        ell(-1.3, 1.3, 1.15, -2.1, rgb(r["warna_kepala"]))
    elif r["rambut"] == "sanggul":
        ell(-1.55, 0.75, -0.55, -0.25, hair)
    elif r["rambut"] == "kuncir":
        ell(-1.8, 0.35, -0.7, -1.25, hair)
    if r["atasan"] == "hoodie" and r["kepala"] != "hijab":
        ell(-1.35, 0.95, 0.9, -1.35, tuple(int(v * 0.8) for v in rgb(r["warna_atasan"])))


def front(d, X, Y, r, head, hr, ey, sh, hip, unit, S):
    """Detail baju, wajah, kepala, dan aksesori (digambar sebelum lengan depan)."""
    acc = r["aksesori"]
    hx, hy = head
    sx, sy = sh
    mid = (sy + hip[1]) / 2.0
    lw = max(2, int(0.011 * unit * S))
    top_col = rgb(r["warna_atasan"])
    shade = tuple(int(v * 0.65) for v in top_col)
    hat = rgb(r["warna_kepala"])

    def poly(pts, col):
        d.polygon([(X(x), Y(y)) for x, y in pts], fill=col)

    def line(a, b, col, w=lw):
        d.line((X(a[0]), Y(a[1]), X(b[0]), Y(b[1])), fill=col, width=w)

    def ell(x, y, rx, ry, col):
        d.ellipse((X(x - rx), Y(y + ry), X(x + rx), Y(y - ry)), fill=col)

    if r["atasan"] in ("jas", "jaket"):
        poly([(sx - 0.03, sy - 0.01), (sx + 0.04, sy - 0.01), (sx + 0.005, mid)], (238, 238, 242))
        if r["atasan"] == "jaket":
            line((sx + 0.005, mid), (sx + 0.005, hip[1] + 0.01), shade)
    elif r["atasan"] in ("kemeja", "seragam"):
        poly([(sx - 0.035, sy - 0.005), (sx, sy - 0.045), (sx + 0.005, sy - 0.005)], (240, 240, 244))
        poly([(sx + 0.005, sy - 0.005), (sx + 0.012, sy - 0.045), (sx + 0.048, sy - 0.005)], (240, 240, 244))
        line((sx + 0.006, sy - 0.05), (sx + 0.006, hip[1] + 0.02), shade, max(1, lw // 2))
        if r["atasan"] == "seragam":
            ell(sx + 0.045, sy - 0.085, 0.016, 0.016, (232, 190, 60))
    if "dasi" in acc:
        poly([(sx - 0.006, sy - 0.04), (sx + 0.018, sy - 0.04), (sx + 0.026, mid - 0.03), (sx + 0.006, mid - 0.06),
              (sx - 0.014, mid - 0.03)], (172, 40, 48))
    if "celemek" in acc:
        poly([(sx - 0.045, mid + 0.02), (sx + 0.055, mid + 0.02), (hip[0] + 0.08, hip[1] - 0.11), (hip[0] - 0.07, hip[1] - 0.11)],
             (232, 222, 200))
    if "tanda_pengenal" in acc:
        line((sx - 0.04, sy - 0.01), (sx + 0.005, mid), (196, 52, 52))
        line((sx + 0.05, sy - 0.01), (sx + 0.005, mid), (196, 52, 52))
        d.rectangle((X(sx - 0.025), Y(mid), X(sx + 0.035), Y(mid - 0.065)), fill=(236, 238, 244))
    if "tas" in acc:
        line((sx - 0.07, sy - 0.02), (hip[0] + 0.08, hip[1] + 0.03), (92, 62, 40), lw * 2)
        d.rounded_rectangle((X(hip[0] + 0.03), Y(hip[1] + 0.09), X(hip[0] + 0.15), Y(hip[1] - 0.03)), radius=lw * 2, fill=(130, 90, 56))

    hair = rgb(r["warna_rambut"])
    if "janggut" in acc:
        d.chord((X(hx - hr * 0.55), Y(hy + hr * 0.2), X(hx + hr * 0.95), Y(hy - hr * 1.22)), 20, 160, fill=hair)
    if "kumis" in acc:
        ell(hx + hr * 0.4, ey - hr * 0.3, hr * 0.32, hr * 0.09, hair)
    if "kacamata" in acc:
        gw = max(2, int(hr * unit * S * 0.07))
        for dx in (0.12, 0.62):
            x = hx + hr * dx
            d.rectangle((X(x - hr * 0.21), Y(ey + hr * 0.2), X(x + hr * 0.21), Y(ey - hr * 0.2)), outline=(30, 30, 40), width=gw)
        line((hx + hr * 0.33, ey), (hx + hr * 0.41, ey), (30, 30, 40), gw)

    top = hy + hr * 0.62
    if r["kepala"] == "hijab":
        d.chord((X(hx - hr * 1.1), Y(hy + hr * 1.22), X(hx + hr * 1.08), Y(hy - hr * 0.62)), 160, 350, fill=hat)
    else:
        if r["rambut"] == "keriting":
            for i in range(10):
                a = math.radians(50 + i * 21)
                ell(hx + math.cos(a) * hr * 0.92, hy + math.sin(a) * hr * 0.96, hr * 0.27, hr * 0.27, hair)
        if r["kepala"] == "peci":
            poly([(hx - hr * 0.85, top), (hx - hr * 0.7, top + hr * 0.75), (hx + hr * 0.75, top + hr * 0.75), (hx + hr * 0.9, top)], hat)
        elif r["kepala"] == "caping":
            poly([(hx - hr * 1.8, top), (hx, top + hr * 1.05), (hx + hr * 1.8, top)], hat)
        elif r["kepala"] == "helm":
            d.chord((X(hx - hr * 1.18), Y(top + hr * 0.95), X(hx + hr * 1.18), Y(top - hr * 0.75)), 180, 360, fill=hat)
            line((hx - hr * 1.2, top + hr * 0.08), (hx + hr * 1.4, top + hr * 0.08), hat, lw)
        elif r["kepala"] == "topi":
            d.chord((X(hx - hr * 1.0), Y(top + hr * 0.75), X(hx + hr * 1.0), Y(top - hr * 0.55)), 180, 360, fill=hat)
            ell(hx + hr * 0.9, top + hr * 0.1, hr * 0.65, hr * 0.12, hat)


def _prompt(chars, sentences, title):
    daftar = ", ".join(f"{c['id']} ({c['kind']})" for c in chars)
    opsi = "; ".join(f"{k}: {' | '.join(v)}" for k, v in PILIHAN.items())
    return (
        "Kamu penata kostum animasi 2D. Tentukan tampilan tiap tokoh sesuai cerita, budaya, usia, dan profesinya. "
        "Buat tokoh saling berbeda jelas.\n"
        f"Judul: {title}\nNarasi: {' '.join(sentences)}\nTokoh (id (jenis)): {daftar}\n"
        f"Pilihan: {opsi}; aksesori (boleh kosong, maks 3): {' | '.join(AKSESORI)}.\n"
        f"Warna hex #rrggbb untuk: {', '.join(WARNA)}.\n"
        'Balas SATU objek JSON saja: {"<id>": {"rambut": "...", "atasan": "...", "bawahan": "...", "kepala": "...", '
        '"aksesori": [], "kulit": "#...", "warna_rambut": "#...", "warna_atasan": "#...", "warna_bawahan": "#...", "warna_kepala": "#..."}}'
    )


def apply(spec, sentences, title, project, api_key=None, use_ai=True, tag="tokoh"):
    """Pasang resep ke tokoh spec (diubah di tempat): dari file projek, sisanya diminta ke AI lalu disimpan."""
    chars = [c for c in spec.get("characters") or [] if c.get("kind") in KINDS]
    if not chars or spec.get("look") in ("shadow", "stickman"):
        return spec
    path = os.path.join(project, "resep_tokoh.json")
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
    except FileNotFoundError:
        saved = {}
    except (OSError, ValueError) as e:
        print(f"[{tag}] resep_tokoh.json tidak terbaca, tidak ditimpa: {e}", flush=True)
        return spec
    if not isinstance(saved, dict) or saved.get("_mati"):
        return spec
    baru = [c for c in chars if not clean(saved.get(c["id"]))]
    if baru and use_ai:
        from . import story_gen
        story_gen._load_env()
        try:
            raw = story_gen._ai_json(_prompt(baru, sentences, title), api_key or os.environ.get("GEMINI_API_KEY"),
                                     story_gen.GEMINI_DEFAULT_MODEL, expect="object", max_tokens=2048, tag=f"{tag} resep tokoh")
        except Exception as e:  # noqa: BLE001
            print(f"[{tag}] resep tokoh gagal: {e}", flush=True)
            raw = None
        got = {c["id"]: clean((raw or {}).get(c["id"])) for c in baru} if isinstance(raw, dict) else {}
        got = {k: v for k, v in got.items() if v}
        if got:
            saved.update(got)
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(saved, f, ensure_ascii=False, indent=2)
            except OSError:
                pass
    for c in chars:
        r = clean(saved.get(c["id"]))
        if r:
            c["resep"] = r
    return spec
