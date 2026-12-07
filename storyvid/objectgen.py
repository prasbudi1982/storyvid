"""Generator objek dinamis untuk Cerita 2D (semua genre: horor, noir, dongeng, fantasi).

Tujuan: benda di narasi digambar sesuai isi cerita, lengkap dengan HUBUNGANNYA: kopi di atas meja, tokoh memegang payung,
tokoh memakai topi / kacamata / tas, kucing di samping tokoh. Tidak ada daftar benda yang ditulis manual.

Alur (AI hanya menghasilkan DATA JSON, tidak ada kode yang dijalankan):
  1. relasi   : satu panggilan AI mengubah narasi jadi daftar objek + relasinya
                {name, sentence, rel: ground|on|held|worn|beside|high, holder, target, slot, rel_h, x}.
  2. gambar   : tiap objek digambar satu per satu sebagai poligon `shapes` + titik jangkar `anchors`
                (base = menapak, top = permukaan atas, grip = titik genggam, fit = titik menempel di tubuh). Di-cache per nama.
  3. letak    : story2d.StoryBoard mencocokkan jangkar dengan permukaan / tangan / kepala / badan tokoh tiap frame (kode biasa).
Hasilnya ditambahkan ke spec["props"] sebagai properti `custom` (lihat story2d.normalize_spec untuk field-nya).

Cadangan: bila AI gagal menggambar, dipakai bentuk bawaan sederhana (meja, kursi, cangkir, topi, kacamata, hewan umum); selain itu dilewati.
"""
import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

from . import scene2d, story2d
from .collage import _canon

MAX_OBJECTS = story2d.MAX_CUSTOM          # objek per scene
MAX_PER_SENTENCE = 3
_DRAW_ATTEMPTS = 2
_CACHE_VER = "og1"

# pelengkap yang SUDAH tergambar pada tokoh bawaan: jangan didaftarkan lagi sebagai objek
_BUILTIN_WEAR = {"wizard": "topi penyihir, jubah, jenggot, tongkat", "knight": "zirah, helm, pedang, perisai", "king": "mahkota, jubah, jenggot",
                 "princess": "mahkota, gaun, rambut panjang", "farmer": "caping", "detective": "topi fedora, mantel", "femme": "topi, gaun",
                 "thug": "topi baret", "elf": "busur, telinga runcing", "woman": "gaun / rambut panjang"}

_SLOT_WORDS = (("eyes", ("kacamata", "kaca mata", "glasses", "goggle")),
               ("head", ("topi", "helm", "mahkota", "peci", "caping", "kopiah", "kerudung", "hijab", "tiara", "bando", "hat", "cap", "helmet", "crown")),
               ("feet", ("sepatu", "sandal", "bot", "boots", "shoe")),
               ("back", ("ransel", "tas punggung", "jubah", "cape", "sayap", "backpack")),
               ("torso", ("baju", "jaket", "jas", "rompi", "celemek", "kemeja", "mantel", "kaos", "syal", "dasi", "tas", "coat", "jacket", "shirt")))


def _has_word(text, word):
    return re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text) is not None


def _infer_slot(name):
    n = str(name or "").lower()
    for slot, words in _SLOT_WORDS:
        if any(_has_word(n, w) for w in words):
            return slot
    return "torso"


def _builtin_kinds(name):
    """Jenis properti bawaan story2d yang namanya cocok dengan `name` (mis. 'lentera tua' -> {'lantern'})."""
    n = str(name or "").lower()
    ks = {k for w, k in story2d._A_PROP.items() if _has_word(n, w.replace("_", " "))}
    ks.update(k for k in story2d.PROPS if _has_word(n, k))
    return ks


# ---------------------------------------------------------------- 1. relasi objek dari narasi
def _relations_prompt(sentences, chars, genre):
    narasi = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences))
    cast = "\n".join(f"- id={c['id']} (jenis {c['kind']}), muncul di kalimat {c['enter']}, posisi x={float(c.get('x') or 0.5):.2f}"
                     for c in chars) or "- (belum ada tokoh)"
    wear = "\n".join(f"- {c['id']} ({c['kind']}) sudah punya: {_BUILTIN_WEAR[c['kind']]}" for c in chars if c["kind"] in _BUILTIN_WEAR)
    return (
        "Dari narasi berikut (indeks kalimat mulai 0), daftarkan benda KONKRET yang terlihat di adegan dan HUBUNGANNYA dengan tokoh atau benda lain."
        f"\n{narasi}\n\nTokoh yang sudah digambar (JANGAN didaftarkan sebagai objek):\n{cast}\n"
        + (f"Pelengkap yang sudah menempel pada tokoh (JANGAN digambar ulang):\n{wear}\n" if wear else "") +
        "\nTiap objek punya field:\n"
        "- sentence: kalimat tempat objek pertama kali muncul. name: frasa pendek bahasa narasi (mis. \"cangkir kopi\"). living: true bila hewan / orang.\n"
        "- rel (hubungan), pilih SATU:\n"
        "  * ground = berdiri di tanah / lantai (perabot, kotak, hewan). Boleh beri x (0.1-0.9) yang tidak menumpuk posisi tokoh.\n"
        "  * on = diletakkan DI ATAS benda lain (cangkir di atas meja). target = name benda penyangga; benda penyangga WAJIB juga terdaftar.\n"
        "  * held = dipegang / dibawa / digenggam / dipanggul tokoh. holder = id tokoh.\n"
        "  * worn = dipakai tokoh (topi, kacamata, ransel, jaket, sepatu). holder = id tokoh, slot = head | eyes | torso | feet | back.\n"
        "  * beside = di dekat tokoh (duduk di sebelahnya, diletakkan di dekat kakinya). holder = id tokoh.\n"
        "  * high = melayang / tergantung tinggi di langit.\n"
        "- rel_h: tinggi benda sebagai pecahan tinggi tubuh dewasa (cangkir 0.07, buku 0.06, laptop 0.06, kursi 0.5, meja 0.42, payung 0.7, ransel 0.3, tongkat 0.9, kucing 0.3, perahu 1.2). "
        "Untuk topi dan kacamata boleh dikosongkan.\n"
        f"Aturan: maksimal {MAX_PER_SENTENCE} objek per kalimat dan {MAX_OBJECTS} objek total. Pilih hanya benda yang disebut atau jelas tersirat dalam narasi. "
        "Abaikan konsep abstrak, kata ganti, dan latar umum (langit, tanah, pohon, hutan, rumput, awan, bulan). "
        "Pilih rel dari cara narasi menyebut benda itu (\"di atas\", \"memegang\", \"memakai\", \"di samping\"); bila tidak ada petunjuk hubungan, pakai ground.\n"
        'Output HANYA JSON array: [{"sentence": 0, "name": "meja kayu", "living": false, "rel": "ground", "x": 0.7, "rel_h": 0.42}, '
        '{"sentence": 0, "name": "cangkir kopi", "living": false, "rel": "on", "target": "meja kayu", "rel_h": 0.07}, '
        '{"sentence": 1, "name": "topi jerami", "living": false, "rel": "worn", "holder": "petani", "slot": "head"}]'
    )


def _normalize(items, n_sent, chars):
    """Daftar mentah AI -> daftar objek bersih (relasi valid, target / pemilik ada, jumlah dibatasi)."""
    by_id = {str(c["id"]).lower(): c for c in chars}
    out, seen = [], set()
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name = " ".join(str(it.get("name") or "").split()).lower()[:40]
        if not name or name in seen:
            continue
        if any(name == str(c["id"]).lower() or name == c["kind"] for c in chars):          # tokoh bukan objek
            continue
        try:
            si = max(0, min(n_sent - 1, int(it.get("sentence", 0))))
        except (TypeError, ValueError):
            si = 0
        rel = _canon(it.get("rel") or it.get("place"), story2d.PLACES, story2d._A_PLACE) or "ground"
        h = str(it.get("holder") or "").strip().lower()
        hc = by_id.get(h) or next((c for c in chars if h and (c["kind"] == h or h in str(c["id"]).lower())), None)
        if rel in ("held", "worn", "beside") and hc is None and len(chars) == 1:
            hc = chars[0]
        if rel in ("held", "worn", "beside") and hc is None:
            rel = "ground"
        try:
            rel_h = max(0.02, min(1.6, float(it.get("rel_h")))) if it.get("rel_h") is not None and not isinstance(it.get("rel_h"), bool) else None
        except (TypeError, ValueError):
            rel_h = None
        try:
            x = max(0.06, min(0.94, float(it.get("x")))) if it.get("x") is not None and not isinstance(it.get("x"), bool) else None
        except (TypeError, ValueError):
            x = None
        living = bool(it.get("living")) or scene2d.living_kind(name) == "being"
        seen.add(name)
        out.append({"sentence": si, "name": name, "living": living, "rel": rel, "holder": hc["id"] if hc else "",
                    "target": " ".join(str(it.get("target") or "").split()).lower()[:40],
                    "slot": (_canon(it.get("slot"), story2d.SLOTS, story2d._A_SLOT) or _infer_slot(name)) if rel == "worn" else "",
                    "rel_h": rel_h, "x": x if rel == "ground" else None})
    for it in out:                                   # target `on` harus objek lain yang terdaftar; kalau tidak, benda berdiri di tanah
        if it["rel"] != "on":
            continue
        tg = it["target"]
        q = next((o for o in out if o is not it and tg and o["name"] == tg), None) or \
            next((o for o in out if o is not it and tg and (tg in o["name"] or o["name"] in tg)), None)
        if q is not None:
            it["target"] = q["name"]
            continue
        c = next((c for c in chars if tg and (tg == str(c["id"]).lower() or tg == c["kind"])), None)
        if c is not None:                            # "di atas" tokoh -> di sampingnya
            it["rel"], it["holder"], it["target"] = "beside", c["id"], ""
        else:
            it["rel"], it["target"] = "ground", ""
    per, picked = {}, []
    sup = {o["target"] for o in out if o["rel"] == "on"}
    for it in sorted(out, key=lambda o: 0 if o["name"] in sup else 1):          # penyangga didahulukan agar benda di atasnya tidak kehilangan alas
        if per.get(it["sentence"], 0) >= MAX_PER_SENTENCE or len(picked) >= MAX_OBJECTS:
            continue
        per[it["sentence"]] = per.get(it["sentence"], 0) + 1
        picked.append(it)
    names = {o["name"] for o in picked}
    picked = [o for o in picked if o["rel"] != "on" or o["target"] in names]
    return sorted(picked, key=lambda o: (o["sentence"], 0 if o["name"] in sup else 1))


# ---------------------------------------------------------------- 2. gambar objek (poligon + jangkar)
_EX_TABLE = json.dumps({"name": "meja", "shapes": [
    {"pts": [[0.0, 0.0], [1.0, 0.0], [1.0, 0.12], [0.0, 0.12]], "fill": "#b98b55"},
    {"pts": [[0.07, 0.12], [0.17, 0.12], [0.17, 1.0], [0.07, 1.0]], "fill": "#8d6339"},
    {"pts": [[0.83, 0.12], [0.93, 0.12], [0.93, 1.0], [0.83, 1.0]], "fill": "#8d6339"}],
    "anchors": {"base": [0.5, 1.0], "top": [0.0, 1.0, 0.0]}}, ensure_ascii=False, separators=(",", ":"))
_EX_CUP = json.dumps({"name": "cangkir kopi", "shapes": [
    {"pts": [[0.1, 0.2], [0.8, 0.2], [0.72, 1.0], [0.18, 1.0]], "fill": "#f1ece4"},
    {"pts": [[0.1, 0.2], [0.8, 0.2], [0.79, 0.34], [0.11, 0.34]], "fill": "#5b3a24"},
    {"pts": [[0.8, 0.35], [0.98, 0.4], [0.97, 0.65], [0.76, 0.72]], "line": "#f1ece4", "lw": 0.07}],
    "anchors": {"base": [0.45, 1.0], "grip": [0.95, 0.5], "fit": [0.5, 0.5]}}, ensure_ascii=False, separators=(",", ":"))


def _draw_prompt(it, sentence, support):
    from . import story_gen
    name, living = it["name"], it["living"]
    if living and scene2d.is_animal(name):
        ex, hint = story_gen._CUSTOM_ANIMAL_EXAMPLE, ("hewan: badan, kepala, telinga / ciri khas, kaki sampai dasar, ekor, mata. Sesuaikan anatomi "
                                                    "(ikan: tanpa kaki, ada sirip dan ekor; burung: sayap dan paruh; ular: badan melengkung)")
    elif living:
        ex, hint = story_gen._CUSTOM_FIGURE_EXAMPLE, "tokoh: kepala, badan, dua lengan, dua kaki sampai dasar, lalu ciri kostum / atribut"
    else:
        ex, hint = (_EX_TABLE if support else _EX_CUP), "benda: siluet utama dulu, lalu bagian dan detail penting yang membuatnya langsung dikenali"
    role = []
    if support:
        role.append("benda ini MENYANGGA benda lain: wajib isi anchors.top = garis permukaan datar bagian atasnya [x0, x1, y]")
    if it["rel"] == "on":
        role.append("benda ini diletakkan di atas benda lain: isi anchors.base = titik dasar yang menapak")
    if it["rel"] == "held":
        role.append("benda ini dipegang tangan: isi anchors.grip = bagian yang digenggam (gagang, tengah tongkat)")
    if it["rel"] == "worn":
        role.append(f"benda ini dipakai di {it['slot']}: gambar tampak samping / depan seperti dipakai, isi anchors.fit = titik yang menempel pada tubuh "
                    "(topi: tengah bagian bawah; kacamata: tengah; ransel / jaket: tengah)")
    return (
        f"Anda ilustrator flat vector. Gambar SATU objek: \"{name}\" untuk kalimat narasi: \"{sentence}\".\n"
        f"Susun dari bentuk poligon pada kotak lokal 0..1 (0,0 = kiri-atas, 1,1 = kanan-bawah). Isi: {hint}.\n"
        + ("Peran: " + "; ".join(role) + ".\n" if role else "") +
        "Format tiap bentuk: {\"pts\": [[x,y], ...], \"fill\": \"#rrggbb\" atau null, \"outline\": \"#rrggbb\" atau null, "
        "\"line\": \"#rrggbb\" atau null (bentuk terbuka), \"lw\": 0.02, \"curve\": true/false (haluskan sudut)}. "
        f"Minimal {6 if living else 2} bentuk, maksimal 16, tiap bentuk maksimal 40 titik; bentuk belakang dulu, detail terakhir. "
        "Proporsi mengikuti objek aslinya, isi kotak penuh, warna sesuai objek.\n"
        "anchors (opsional, pecahan 0..1 dari KOTAK TERLUAR gambarmu; 0,0 = pojok kiri-atas gambar, 1,1 = pojok kanan-bawah): "
        "base [x,y] titik menapak; top [x0,x1,y] permukaan datar atas; grip [x,y] titik genggam; fit [x,y] titik menempel di tubuh.\n"
        f"Contoh format & kualitas yang diharapkan: {ex}\n"
        'Output HANYA JSON object: {"name": "...", "shapes": [...], "anchors": {...}}. Bila objek benar-benar tidak bisa digambar, jawab {"skip": true}.'
    )


def _ring(cx, cy, r, n=10):
    import math
    return [[round(cx + r * math.cos(2 * math.pi * k / n), 3), round(cy + r * math.sin(2 * math.pi * k / n), 3)] for k in range(n + 1)]


def _fallback(name, living):
    """Bentuk bawaan sederhana bila AI gagal: hewan umum, atau beberapa benda sehari-hari. None bila tidak ada."""
    if living:
        fig = scene2d.fallback_figure(name)
        return {"shapes": fig, "anchors": {}} if fig else None
    n = str(name or "").lower()
    rect = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]      # noqa: E731
    if _has_word(n, "meja") or _has_word(n, "table") or _has_word(n, "desk"):
        return {"shapes": [{"pts": rect(0, 0, 1, 0.12), "fill": "#b98b55"}, {"pts": rect(0.07, 0.12, 0.17, 1), "fill": "#8d6339"},
                           {"pts": rect(0.83, 0.12, 0.93, 1), "fill": "#8d6339"}],
                "anchors": {"base": [0.5, 1.0], "top": [0.0, 1.0, 0.0]}}
    if _has_word(n, "kursi") or _has_word(n, "chair") or _has_word(n, "bangku"):
        return {"shapes": [{"pts": rect(0, 0, 0.14, 0.55), "fill": "#8d6339"}, {"pts": rect(0, 0.5, 1, 0.62), "fill": "#b98b55"},
                           {"pts": rect(0.04, 0.62, 0.16, 1), "fill": "#8d6339"}, {"pts": rect(0.84, 0.62, 0.96, 1), "fill": "#8d6339"}],
                "anchors": {"base": [0.5, 1.0], "top": [0.0, 1.0, 0.5]}}
    if any(_has_word(n, w) for w in ("cangkir", "gelas", "mug", "cup", "kopi")):
        return {"shapes": [{"pts": [[0.1, 0.2], [0.8, 0.2], [0.72, 1.0], [0.18, 1.0]], "fill": "#f1ece4"},
                           {"pts": rect(0.1, 0.2, 0.8, 0.34), "fill": "#5b3a24"},
                           {"pts": [[0.8, 0.35], [0.98, 0.4], [0.97, 0.65], [0.76, 0.72]], "line": "#f1ece4", "lw": 0.07}],
                "anchors": {"base": [0.45, 1.0], "grip": [0.95, 0.5], "fit": [0.5, 0.5]}}
    if any(_has_word(n, w) for w in ("topi", "hat", "caping", "peci")):
        return {"shapes": [{"pts": [[0.22, 0.8], [0.28, 0.18], [0.72, 0.18], [0.78, 0.8]], "fill": "#6b4a2b"},
                           {"pts": [[0.0, 0.8], [1.0, 0.8], [0.96, 0.96], [0.04, 0.96]], "fill": "#5a3d22"}],
                "anchors": {"fit": [0.5, 0.9]}}
    if any(_has_word(n, w) for w in ("kacamata", "glasses")):
        return {"shapes": [{"pts": _ring(0.25, 0.5, 0.2), "fill": "#a9d4ee", "line": None}, {"pts": _ring(0.75, 0.5, 0.2), "fill": "#a9d4ee"},
                           {"pts": _ring(0.25, 0.5, 0.2), "line": "#222222", "lw": 0.05}, {"pts": _ring(0.75, 0.5, 0.2), "line": "#222222", "lw": 0.05},
                           {"pts": [[0.45, 0.45], [0.55, 0.45]], "line": "#222222", "lw": 0.05}],
                "anchors": {"fit": [0.5, 0.5]}}
    return None


def _good(raw, living):
    if not isinstance(raw, dict) or raw.get("skip"):
        return None
    shapes, _asp = scene2d._custom_shapes(raw.get("shapes"))
    if not shapes or len(shapes) < (5 if living else 2):
        return None
    return {"shapes": raw.get("shapes"), "anchors": story2d.clean_anchors(raw.get("anchors"))}


def _draw_object(it, sentence, support, api_key, model, tag, cache_dir):
    """Satu objek -> {"shapes", "anchors"} dari cache / AI / bentuk bawaan, atau None."""
    from . import story_gen
    ofile = None
    if cache_dir:
        ofile = os.path.join(cache_dir, "og-" + hashlib.sha1(f"{_CACHE_VER}|{it['name']}|{it['living']}|{support}|{it['rel']}".encode("utf-8")).hexdigest()[:16] + ".json")
        if os.path.isfile(ofile):
            try:
                got = _good(json.load(open(ofile, encoding="utf-8")), it["living"])
                if got:
                    return got
            except (OSError, ValueError):
                pass
    res = None
    for attempt in range(_DRAW_ATTEMPTS):
        raw = story_gen._ai_json(_draw_prompt(it, sentence, support), api_key, model, max_tokens=6144,
                                 tag=f"{tag} gambar '{it['name']}'", prefer="groq" if attempt else None)
        if isinstance(raw, dict) and raw.get("skip"):
            break
        res = _good(raw, it["living"])
        if res:
            break
        print(f"[objectgen] {tag}: gambar '{it['name']}' kurang rinci -> ulang", flush=True)
    if res:
        if ofile:
            try:
                os.makedirs(cache_dir, exist_ok=True)
                json.dump(res, open(ofile, "w", encoding="utf-8"), ensure_ascii=False)
            except OSError:
                pass
        return res
    fb = _fallback(it["name"], it["living"])
    if fb:
        print(f"[objectgen] {tag}: '{it['name']}' memakai bentuk bawaan", flush=True)
    return fb


# ---------------------------------------------------------------- 3. rakit ke spesifikasi cerita
def plan_relations(sentences, chars, genre, api_key, model, tag="cerita", cache_dir=None):
    """Daftar objek + relasinya dari narasi (di-cache per narasi + tokoh). [] bila AI tidak tersedia."""
    from . import story_gen
    ckey = hashlib.sha1(json.dumps([_CACHE_VER, genre, sentences, [(c["id"], c["kind"], c["enter"]) for c in chars]], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
    cfile = os.path.join(cache_dir, f"rel-{ckey}.json") if cache_dir else None
    if cfile and os.path.isfile(cfile):
        try:
            return _normalize(json.load(open(cfile, encoding="utf-8")), len(sentences), chars)
        except (OSError, ValueError):
            pass
    raw = story_gen._ai_json(_relations_prompt(sentences, chars, genre), api_key, model, expect="array", max_tokens=2048, tag=f"{tag} relasi objek")
    if raw is None:
        return []
    items = _normalize(raw, len(sentences), chars)
    if cfile:
        try:
            os.makedirs(cache_dir, exist_ok=True)
            json.dump(items, open(cfile, "w", encoding="utf-8"), ensure_ascii=False)
        except OSError:
            pass
    return items


def generate(spec, sentences, api_key, tag="cerita", cache_dir=None, model=None):
    """Tambahkan objek buatan AI (properti `custom` dengan relasi) ke spesifikasi cerita. Semua genre.

    Mengembalikan spec baru; spec yang sama bila tidak ada AI, tidak ada objek, atau sudah berisi properti custom."""
    if not isinstance(spec, dict) or not sentences:
        return spec
    if any(p.get("kind") == "custom" for p in spec.get("props") or []):
        return spec
    if not (api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GROQ_API_KEY")):
        return spec
    from . import story_gen
    model = model or story_gen.GEMINI_DEFAULT_MODEL
    api_key = api_key or os.environ.get("GEMINI_API_KEY") or ""
    genre = spec.get("genre") or "horror"
    chars = [{"id": c["id"], "kind": c["kind"], "enter": c.get("enter", 0), "x": c.get("x", 0.5)} for c in spec.get("characters") or []]
    objs = plan_relations(sentences, chars, genre, api_key, model, tag=tag, cache_dir=cache_dir)
    builtin = [p for p in spec.get("props") or []]
    cover = story2d.covered_words(genre) if genre in story2d._FILTERED_GENRES else set()
    keep = []
    for it in objs:
        nm = it["name"]
        if it["rel"] in ("ground", "high", "beside") and not it["living"]:
            if any(p["kind"] in _builtin_kinds(nm) for p in builtin):                       # sudah digambar properti bawaan
                continue
            if cover and any(w in nm or (len(nm) > 3 and nm in w) for w in cover):          # sudah ditangani latar / properti genre
                continue
        keep.append(it)
    if not keep:
        return spec
    supports = {o["target"] for o in keep if o["rel"] == "on"}
    jobs = [(it, sentences[it["sentence"]], it["name"] in supports) for it in keep]
    with ThreadPoolExecutor(max_workers=min(4, len(jobs))) as ex:
        drawn = list(ex.map(lambda j: _draw_object(j[0], j[1], j[2], api_key, model, tag, cache_dir), jobs))
    customs, names = [], set()
    for (it, _s, _sup), d in zip(jobs, drawn):
        if d and d.get("shapes"):
            names.add(it["name"])
    for (it, _s, _sup), d in zip(jobs, drawn):
        if not (d and d.get("shapes")):
            continue
        rel, target = it["rel"], it["target"]
        if rel == "on" and target not in names:         # penyangganya gagal digambar -> berdiri di tanah
            rel, target = "ground", ""
        customs.append({"kind": "custom", "name": it["name"], "sentence": it["sentence"], "shapes": d["shapes"], "anchors": d.get("anchors") or {},
                        "place": rel, "holder": it["holder"], "target": target, "slot": it["slot"], "rel_h": it["rel_h"],
                        "x": it["x"], "size": "medium"})
    if not customs:
        return spec
    for c in customs:                                    # properti bawaan yang sama dengan benda berelasi (mis. lentera yang dipegang) tidak digambar dobel
        if c["place"] in ("held", "worn", "on"):
            for kd in _builtin_kinds(c["name"]):
                dup = next((p for p in builtin if p["kind"] == kd and abs(int(p.get("sentence", 0)) - c["sentence"]) <= 1), None)
                if dup is not None:
                    builtin.remove(dup)
    print(f"[objectgen] {tag}: " + ", ".join(
        f"{c['name']} ({c['place']}{' ' + c['holder'] if c['holder'] else ''}{' ' + c['target'] if c['target'] else ''}{' ' + c['slot'] if c['slot'] else ''})"
        for c in customs), flush=True)
    out = dict(spec)
    out["props"] = builtin + customs
    return out
