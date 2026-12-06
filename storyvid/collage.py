"""Kolase objek (gaya motion graphic Vox): 1 objek = 1 gambar berlatar transparan, tiap objek jadi layer sendiri.

Aset: assets/bg/obj_scene_<n>_<k>.png (k = 1, 2, ... berurutan, mengikuti alur narasi).
Objek muncul berurutan di atas latar kertas, tepat saat kata pemicunya diucapkan.

Spesifikasi di scene["scene2d"]:
  {"style": "collage", "theme": "paper", "border": true,
   "objects": [{"name": "obj_scene_1_1", "sentence": 0, "word": "laptop", "pos": "left-top",
                "size": "medium", "enter": "pop", "motion": "float", "exit": "sentence"}, ...]}
Semua field selain name boleh kosong (otomatis). CollageBoard memakai antarmuka yang sama dengan
board2d.Board2D (frame, title_frame, ...), jadi renderer tidak perlu cabang khusus."""
import math
import os
import re

from PIL import Image, ImageFilter, ImageOps

from . import assets, board2d, fx_cv

MAX_PER_SENT = 4          # objek aktif per kalimat
ENTERS = ("pop", "fade", "slide_left", "slide_right", "slide_up", "slide_down", "drop")
CV_ENTERS = ("flip", "fold", "blur")          # efek kartu masuk OpenCV (sama dengan papan 2D)
MOTIONS = ("still", "float", "wobble", "pulse")
EXITS = ("sentence", "scene")
SIZES = ("small", "medium", "large")
# Lebar maksimal sisi terpanjang (pecahan lebar layar): sendirian boleh besar, berdua / lebih harus muat bersebelahan.
SIZE_SINGLE = {"small": 0.40, "medium": 0.58, "large": 0.78}
SIZE_MULTI = {"small": 0.26, "medium": 0.34, "large": 0.42}
CAP_H = {1: 0.50, 2: 0.36, 3: 0.26, 4: 0.26}     # tinggi maksimal objek (pecahan tinggi layar) menurut jumlah objek di kalimat
XS = {"left": 0.28, "center": 0.50, "right": 0.72}
YF = {"top": 0.26, "middle": 0.50, "bottom": 0.75}      # posisi vertikal sebagai pecahan zona objek (ZONE_TOP..ZONE_BOTTOM)
ZONE_TOP, ZONE_BOTTOM = 0.07, 0.64      # teks narasi mulai ~0,66 tinggi layar: objek tidak boleh turun ke sana
TEXT_H = 0.09                           # tinggi pita teks papan di atas (zona objek turun sebesar ini bila scene punya teks)
TEXT_MAX_WORDS = 7
TEXT_FADE = 0.25
DOCK_H = 0.15                           # tinggi baris "parkir" di atas: objek lama yang bertahan menyusut ke sini
DOCK_X = (0.17, 0.44, 0.71)             # pusat sel parkir (pecahan lebar layar), maksimal 3 objek lama
DOCK_T = 0.5
ENTER_T = 0.55
OUT_T = 0.35
BG_MODES = ("paper", "color", "image")
_SLOTS = {1: [("center", "middle")],
          2: [("left", "middle"), ("right", "middle")],
          3: [("left", "top"), ("right", "top"), ("center", "bottom")],
          4: [("left", "top"), ("right", "top"), ("left", "bottom"), ("right", "bottom")]}
_AUTO_MOTION = ("float", "wobble", "float", "pulse")

_POS_ALIAS = {"kiri": "left", "kanan": "right", "tengah": "center", "atas": "top", "bawah": "bottom",
              "centre": "center", "mid": "middle"}
_SIZE_ALIAS = {"kecil": "small", "sedang": "medium", "besar": "large", "s": "small", "m": "medium", "l": "large"}
_ENTER_ALIAS = {"zoom": "pop", "muncul": "pop", "jatuh": "drop", "geser_kiri": "slide_left", "geser_kanan": "slide_right",
                "geser_atas": "slide_down", "geser_bawah": "slide_up", "putar": "flip", "buka": "fold", "fokus": "blur"}
_MOTION_ALIAS = {"diam": "still", "melayang": "float", "goyang": "wobble", "denyut": "pulse", "none": "still"}


def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def _out_cubic(u):
    return 1.0 - (1.0 - u) ** 3


def _back(u):
    x = u - 1.0
    return 1.0 + 2.70158 * x ** 3 + 1.70158 * x * x


def _bounce(u):
    n1, d1 = 7.5625, 2.75
    if u < 1.0 / d1:
        return n1 * u * u
    if u < 2.0 / d1:
        u -= 1.5 / d1
        return n1 * u * u + 0.75
    if u < 2.5 / d1:
        u -= 2.25 / d1
        return n1 * u * u + 0.9375
    u -= 2.625 / d1
    return n1 * u * u + 0.984375


def _canon(v, options, aliases=None):
    s = str(v or "").strip().lower().replace("-", "_").replace(" ", "_")
    s = (aliases or {}).get(s, s)
    return s if s in options else ""


def _pos(v):
    """'left-top' / 'kiri atas' -> (x, y) dengan x: left|center|right|None, y: top|middle|bottom|None."""
    xk = yk = None
    for tok in re.split(r"[\s_,/\-]+", str(v or "").strip().lower()):
        tok = _POS_ALIAS.get(tok, tok)
        if tok in ("left", "right"):
            xk = tok
        elif tok in ("top", "bottom", "middle"):
            yk = tok
        elif tok == "center":
            xk = xk or "center"
    return xk, yk


def _fmt_pos(v):
    xk, yk = _pos(v)
    return "-".join(x for x in (xk, yk) if x)


# ---------------------------------------------------------------- aset + spesifikasi
def find_objects(root, n, limit=16):
    """[(nama, path)] aset obj_scene_<n>_1, _2, ... (berurutan, berhenti di nomor yang tidak ada)."""
    out = []
    for k in range(1, limit + 1):
        nm = f"obj_scene_{n}_{k}"
        p = assets.find_bg(root, nm)
        if not p:
            break
        out.append((nm, p))
    return out


def resolve_assets(root, n, manual=None):
    """Aset objek scene ke-n: nama dari spesifikasi manual (scene2d style=collage) bila ada, selain itu aturan nama baku."""
    if isinstance(manual, dict) and manual.get("style") == "collage":
        out = []
        for o in manual.get("objects") or []:
            nm = str((o or {}).get("name") or (o or {}).get("src") or "").strip() if isinstance(o, dict) else ""
            p = assets.find_bg(root, nm) if nm else None
            if p:
                out.append((os.path.splitext(os.path.basename(p))[0], p))
        if out:
            return out
    return find_objects(root, n)


def normalize_spec(raw, n_sent):
    """Spesifikasi kolase bersih: field valid, kalimat dalam rentang, maksimal MAX_PER_SENT objek per kalimat."""
    raw = raw if isinstance(raw, dict) else {}
    n_sent = max(1, int(n_sent))
    objs = []
    for o in raw.get("objects") or []:
        if not isinstance(o, dict):
            continue
        name = os.path.basename(str(o.get("name") or o.get("src") or o.get("file") or "").strip())
        if not name:
            continue
        try:
            s = int(o.get("sentence", 0))
        except (TypeError, ValueError):
            s = 0
        src = str(o.get("src") or "")
        objs.append({
            "name": name,
            "src": src if src and os.path.isfile(src) else "",
            "sentence": max(0, min(n_sent - 1, s)),
            "word": " ".join(str(o.get("word") or "").split())[:40],
            "pos": _fmt_pos(o.get("pos")),
            "size": _canon(o.get("size"), SIZES, _SIZE_ALIAS) or "medium",
            "enter": _canon(o.get("enter"), ENTERS + CV_ENTERS + ("none",), _ENTER_ALIAS),
            "motion": _canon(o.get("motion"), MOTIONS, _MOTION_ALIAS),
            "exit": _canon(o.get("exit"), EXITS) or "sentence",
        })
    counts, out = {}, []
    for o in objs:      # kelebihan di satu kalimat bergeser ke kalimat berikutnya; di kalimat terakhir dibuang
        s = o["sentence"]
        while counts.get(s, 0) >= MAX_PER_SENT and s < n_sent - 1:
            s += 1
        if counts.get(s, 0) >= MAX_PER_SENT:
            continue
        o["sentence"] = s
        counts[s] = counts.get(s, 0) + 1
        out.append(o)
    theme = str(raw.get("theme") or "").strip().lower()
    bg_path = str(raw.get("bg_path") or "")
    return {"style": "collage", "theme": theme if theme in board2d.THEMES else "paper",
            "border": bool(raw.get("border", True)), "objects": out, "texts": _clean_texts(raw.get("texts"), n_sent),
            # latar + gaya bawaan (kosong = ikut pengaturan global kartu "Kolase objek")
            "bg_mode": _canon(raw.get("bg_mode") or raw.get("bg"), BG_MODES),
            "bg_color": _hex(raw.get("bg_color") or raw.get("color")),
            "bg_image": os.path.basename(str(raw.get("bg_image") or "").strip()),
            "bg_path": bg_path if bg_path and os.path.isfile(bg_path) else "",
            "default_enter": _canon(raw.get("default_enter"), ENTERS + CV_ENTERS + ("none",), _ENTER_ALIAS),
            "default_motion": _canon(raw.get("default_motion"), MOTIONS, _MOTION_ALIAS)}


def _clean_texts(raw, n_sent):
    """Teks papan kolase: [{"sentence", "text"}], satu per kalimat (yang pertama menang), maks TEXT_MAX_WORDS kata, urut kalimat."""
    seen, out = set(), []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict):
            continue
        try:
            sn = int(it.get("sentence", 0))
        except (TypeError, ValueError):
            continue
        txt = " ".join(str(it.get("text") or "").replace("\n", " ").split()[:TEXT_MAX_WORDS]).strip(" ,.;:")
        if not txt or not 0 <= sn < n_sent or sn in seen:
            continue
        seen.add(sn)
        out.append({"sentence": sn, "text": txt})
    return sorted(out, key=lambda x: x["sentence"])


def _hex(v):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(v or "").strip())
    return "#" + m.group(1).lower() if m else ""


def apply_options(spec, opts, root, n, scene_bg="", manual=False):
    """Terapkan pengaturan global kartu "Kolase objek" (opts: enter, motion, bg, color, image) ke spesifikasi scene n.
    Rencana otomatis (AI / sebar rata): pilihan global menimpa pilihan masuk/gerak AI. Spesifikasi manual (JSON / daftar di tab Scene):
    isian per objek tetap menang, pilihan global hanya mengisi yang kosong."""
    opts = opts if isinstance(opts, dict) else {}
    out = dict(spec)
    if str(opts.get("text") or "").lower() == "off":
        out["texts"] = []
    enter = _canon(opts.get("enter"), ENTERS + CV_ENTERS + ("none",), _ENTER_ALIAS)
    motion = _canon(opts.get("motion"), MOTIONS, _MOTION_ALIAS)
    if enter and not out.get("default_enter"):
        out["default_enter"] = enter
    if motion and not out.get("default_motion"):
        out["default_motion"] = motion
    if not manual and (enter or motion):
        out["objects"] = [dict(o, **({"enter": ""} if enter else {}), **({"motion": ""} if motion else {})) for o in out["objects"]]
    mode = out.get("bg_mode") or _canon(opts.get("bg"), BG_MODES) or "paper"
    if mode == "color":
        out["bg_color"] = out.get("bg_color") or _hex(opts.get("color"))
        if not out["bg_color"]:
            mode = "paper"
    elif mode == "image":
        cands = [out.get("bg_image"), f"bg_scene_{n}", os.path.basename(str(opts.get("image") or "")), os.path.basename(str(scene_bg or ""))]
        path = ""
        for nm in cands:
            if nm and not str(nm).startswith("obj_scene_"):
                path = assets.find_bg(root, nm) or ""
                if path:
                    break
        out["bg_path"] = path
        if not path:
            print(f"[kolase] scene {n}: gambar latar tidak ditemukan -> latar kertas", flush=True)
            mode = "paper"
    out["bg_mode"] = mode
    return out


def attach_paths(spec, root):
    """Isi src tiap objek dari assets/bg; objek yang filenya tidak ada dibuang."""
    keep = []
    for o in spec.get("objects") or []:
        p = assets.find_bg(root, o["name"])
        if not p:
            print(f"[kolase] aset '{o['name']}' tidak ditemukan di assets/bg/, dilewati", flush=True)
            continue
        o["src"] = p
        keep.append(o)
    return dict(spec, objects=keep)


def heuristic_plan(names, n_sent):
    """Rencana tanpa AI: objek disebar rata mengikuti urutan kalimat; posisi, masuk, dan gerak otomatis."""
    n_sent = max(1, int(n_sent))
    names = list(names)[:MAX_PER_SENT * n_sent]
    n = len(names)
    return normalize_spec({"objects": [{"name": nm, "sentence": k * n_sent // n} for k, nm in enumerate(names)]}, n_sent)


# ---------------------------------------------------------------- rencana AI (melihat gambar objek)
def _plan_prompt(sentences, n_obj, blind=False):
    narasi = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences))
    seen = ("Isi gambar tidak terlihat; anggap objek berurutan mengikuti alur narasi dan pilih kata pemicu yang berurutan. "
            if blind else "")
    return (
        "Kamu penata gerak motion graphic explainer gaya Vox. Narasi satu scene, kalimat bernomor mulai dari 0:\n"
        f"{narasi}\n\n"
        f"Ada {n_obj} gambar objek berlatar transparan (Gambar 1..{n_obj}, urut). Tiap objek muncul di atas kertas, "
        f"tepat saat kata pemicunya diucapkan. {seen}\n"
        'Balas HANYA JSON: {"objects":[{"k":1,"sentence":0,"word":"...","pos":"left-top","size":"medium",'
        '"enter":"pop","motion":"float","exit":"sentence"}],"texts":[{"sentence":0,"text":"..."}]}\n'
        "Aturan:\n"
        f"- Tepat satu entri per gambar (k = nomor gambar 1..{n_obj}). Urutan k mengikuti alur narasi: sentence tidak boleh turun saat k naik.\n"
        "- word: SATU kata persis dari kalimat itu yang paling cocok dengan isi gambar (huruf sama seperti di kalimat); kosongkan bila tidak ada.\n"
        f"- Maksimal {MAX_PER_SENT} objek per kalimat; objek dalam kalimat yang sama harus beda posisi.\n"
        '- pos: sumbu x (left|center|right) dan y (top|middle|bottom), contoh "left-top"; kosongkan agar otomatis.\n'
        "- size: small|medium|large (objek utama kalimat: large atau medium; pelengkap: small).\n"
        "- enter: pop|fade|slide_left|slide_right|slide_up|slide_down|drop|flip|fold|blur. Variasikan, jangan sama semua.\n"
        "- motion: still|float|wobble|pulse sesuai sifat objek (api/lampu: pulse; benda ringan: float; benda yang bisa goyang: wobble; "
        "benda berat atau kaku: still).\n"
        "- exit: sentence (hilang saat kalimat berikutnya mulai) atau scene (tetap sampai scene selesai).\n"
        f"- texts: TEKS PAPAN di bagian atas layar, tampil saat kalimatnya dibacakan dan diganti oleh teks kalimat berikutnya. "
        f"Kalimat 0 = judul scene. Tiap teks maks {TEXT_MAX_WORDS} kata, berupa judul / kata kunci / poin inti (BUKAN salinan kalimat), "
        "bahasa sama dengan narasi. Maks 1 teks per kalimat; lewati kalimat yang tidak butuh teks. Isi hanya dari narasi, jangan mengarang angka.\n"
    )


def _thumb_b64(path, side=256):
    import base64
    import io
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        rgb = bg.convert("RGB")
        rgb.thumbnail((side, side))
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=78)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def _gemini_vision(prompt, paths, api_key, model):
    import requests
    from . import story_gen
    parts = [{"text": prompt}]
    for k, p in enumerate(paths, 1):
        parts.append({"text": f"Gambar {k}:"})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": _thumb_b64(p)}})
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
        headers={"Content-Type": "application/json"},
        json={"contents": [{"parts": parts}],
              "generationConfig": {"temperature": 0.3, "maxOutputTokens": 3072, "responseMimeType": "application/json"}},
        timeout=90)
    r.raise_for_status()
    cand = (r.json().get("candidates") or [{}])[0]
    text = "".join(str(pt.get("text") or "") for pt in (cand.get("content", {}).get("parts") or [])).strip()
    if not text:
        raise RuntimeError(f"Gemini kosong (finishReason={cand.get('finishReason')})")
    return story_gen._parse_json_object(text, "kolase")


def ai_plan(names, paths, sentences, api_key=None, tag="scene"):
    """Rencana objek dari AI: Gemini melihat gambar objek; cadangan: AI teks saja (objek dianggap berurutan).
    Mengembalikan spesifikasi ternormalisasi, atau None bila AI tidak tersedia."""
    from . import story_gen
    n_obj, n_sent = len(names), max(1, len(sentences))
    if not n_obj:
        return None
    model = story_gen.GEMINI_DEFAULT_MODEL
    raw = None
    if api_key:
        try:
            raw = _gemini_vision(_plan_prompt(sentences, n_obj), paths, api_key, model)
        except Exception as e:  # noqa: BLE001  AI gagal -> coba teks saja, lalu rencana otomatis
            print(f"[kolase] {tag}: Gemini vision gagal: {e}", flush=True)
    if raw is None:
        raw = story_gen._ai_json(_plan_prompt(sentences, n_obj, blind=True), api_key, model, expect="object",
                                 max_tokens=3072, tag=f"{tag} kolase")
    items = raw.get("objects") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return None
    by_k = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            k = int(it.get("k"))
        except (TypeError, ValueError):
            continue
        if 1 <= k <= n_obj and k not in by_k:
            by_k[k] = it
    objs, prev = [], 0
    for k in range(1, n_obj + 1):
        it = dict(by_k.get(k) or {})
        try:
            s = int(it.get("sentence"))
        except (TypeError, ValueError):
            s = (k - 1) * n_sent // n_obj
        s = max(prev, min(n_sent - 1, s))      # urutan kalimat tidak mundur
        prev = s
        it.update(name=names[k - 1], sentence=s)
        objs.append(it)
    return normalize_spec({"objects": objs, "texts": raw.get("texts")}, n_sent)


# ---------------------------------------------------------------- render
def _norm_word(s):
    return re.sub(r"[^0-9a-zA-Z\u00c0-\u024f]+", "", str(s or "").lower())


def _find_word(words, a, b, target):
    parts = str(target or "").split()
    t = _norm_word(parts[0]) if parts else ""
    if not t:
        return None
    for k in range(a, min(b, len(words) - 1) + 1):
        w = _norm_word(words[k].get("text", ""))
        if w and (w == t or (min(len(w), len(t)) >= 4 and (w.startswith(t) or t.startswith(w)))):
            return k
    return None


def _make_text_sprite(text, theme_name, W, H, base):
    """Teks papan satu kalimat: maks 2 baris, rata tengah, huruf judul tema; warna menyesuaikan terang/gelap latar bagian atas."""
    from PIL import ImageDraw, ImageStat
    th = board2d.THEMES.get(theme_name) or board2d.THEMES["paper"]
    band = base.crop((0, 0, W, max(2, int(0.16 * H)))).convert("L")
    dark_bg = ImageStat.Stat(band).mean[0] < 140
    ink, edge = ((247, 247, 247), (18, 20, 30)) if dark_bg else ((28, 32, 48), (255, 255, 255))
    max_w = int(0.88 * W)
    size, lines, font = int(0.052 * H), [], None
    while True:
        font = board2d._font(th["title_font"], size)
        lines = board2d._wrap(text, font, max_w)
        if (len(lines) <= 2 and all(font.getlength(x) <= max_w for x in lines)) or size <= int(0.03 * H):
            break
        size -= 2
    lines = lines[:2]
    lh = int(size * 1.22)
    sw = max(1, size // 14)
    pad = sw + 4
    w = int(max(font.getlength(x) for x in lines)) + 2 * pad
    h = lh * len(lines) + 2 * pad
    spr = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr)
    for i, ln in enumerate(lines):
        d.text(((w - font.getlength(ln)) / 2.0, pad + i * lh), ln, font=font, fill=ink + (255,), stroke_width=sw, stroke_fill=edge + (255,))
    return spr


def _make_sprite(path, bw, bh, border, W):
    """Layer objek: dipotong rapat, dipas ke kotak bw x bh, tepi putih tipis (stiker) + bayangan lembut. Ukuran dengan ruang tepi."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    bb = im.getchannel("A").getbbox()
    if bb:
        im = im.crop(bb)
    w, h = im.size
    s = min(bw / float(w), bh / float(h))
    nw, nh = max(2, int(w * s)), max(2, int(h * s))
    im = im.resize((nw, nh), Image.LANCZOS)
    b = max(2, int(0.007 * W)) if border else 0
    pad = b + max(8, int(0.02 * W))
    size = (nw + 2 * pad, nh + 2 * pad)
    a = Image.new("L", size, 0)
    a.paste(im.getchannel("A"), (pad, pad))
    sil = a.filter(ImageFilter.MaxFilter(2 * b + 1)) if b else a
    sh = sil.filter(ImageFilter.GaussianBlur(max(2, int(0.008 * W)))).point(lambda v: int(v * 0.32))
    sh_full = Image.new("L", size, 0)
    sh_full.paste(sh, (0, max(2, int(0.006 * W))))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", size, (0, 0, 0, 255))
    shadow.putalpha(sh_full)
    out.alpha_composite(shadow)
    if b:
        white = Image.new("RGBA", size, (255, 255, 255, 255))
        white.putalpha(sil)
        out.alpha_composite(white)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.paste(im, (pad, pad))
    out.alpha_composite(layer)
    return out


def _make_base(spec, theme_name, W, H):
    """Latar kolase: kertas bertema (bawaan) | warna polos + butiran kertas tipis | gambar scene (bg_scene_<n>)."""
    mode = spec.get("bg_mode") or "paper"
    if mode == "image" and spec.get("bg_path"):
        try:
            return ImageOps.fit(ImageOps.exif_transpose(Image.open(spec["bg_path"])).convert("RGB"), (W, H), Image.LANCZOS)
        except Exception as e:  # noqa: BLE001  gambar rusak -> kertas
            print(f"[kolase] gambar latar tidak terbaca: {e}", flush=True)
    elif mode == "color" and spec.get("bg_color"):
        c = spec["bg_color"]
        base = Image.new("RGB", (W, H), tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)))
        try:
            grain = Image.effect_noise((W, H), 18).convert("RGB")
            base = Image.blend(base, grain, 0.035)
        except Exception:  # noqa: BLE001
            pass
        return base
    return board2d._build_base(theme_name, W, H, False).convert("RGB")


class CollageBoard:
    """Latar kolase objek untuk satu scene. frame(t) -> gambar RGB baru; t = waktu absolut (detik) seperti kata di renderer."""

    def __init__(self, spec, W, H, sent_starts=None, base_t=0.0, palette=None, title_sentences=None, title_spec=None,
                 fx=None, words=None, ranges=None):
        self.W, self.H = int(W), int(H)
        starts = [float(x) for x in (sent_starts or [base_t])]
        spec = normalize_spec(spec, len(starts))
        theme = str(palette or "").strip().lower()
        self.theme_name = theme if theme in board2d.THEMES else spec["theme"]
        self.base = _make_base(spec, self.theme_name, self.W, self.H)
        self.title_scene = None          # kartu judul = latar kertas polos (tanpa ilustrasi yang digambar bertahap)
        self._title_end = 0.0
        self.post_cfg = fx_cv.norm_post((fx or {}).get("post")) or None
        self._fx_enter = fx_cv.norm_enter((fx or {}).get("enter")) or ""
        self._def_enter = spec.get("default_enter") or ""
        self._def_motion = spec.get("default_motion") or ""
        self.starts = starts
        # teks papan hanya digambar bila scene punya aset objek yang bisa dipakai
        has_assets = any(o.get("src") and os.path.isfile(o["src"]) for o in spec["objects"])
        self._texts_spec = spec.get("texts") if has_assets else []
        self.zone_top = ZONE_TOP + (TEXT_H if self._texts_spec else 0.0)
        self.objs = self._layout(spec, words or [], ranges or [])
        self.texts = self._build_texts()

    # ---- antarmuka yang dipakai renderer
    def fit_title_timeline(self, dur):
        return None

    def anim_areas(self, sentences=None):
        return []

    def title_frame(self, t=None):
        return self.base.copy()

    # ---- teks papan
    def _build_texts(self):
        """Sprite teks per kalimat di pita atas: tampil dari awal kalimatnya sampai teks berikutnya (atau akhir scene)."""
        items = [x for x in (self._texts_spec or []) if x["sentence"] < len(self.starts)]
        out = []
        for k, it in enumerate(items):
            try:
                spr = _make_text_sprite(it["text"], self.theme_name, self.W, self.H, self.base)
            except Exception as e:  # noqa: BLE001  teks gagal digambar -> dilewati
                print(f"[kolase] teks papan gagal: {e!r}", flush=True)
                continue
            t1 = self.starts[items[k + 1]["sentence"]] if k + 1 < len(items) else None
            out.append({"spr": spr, "t0": self.starts[it["sentence"]], "t1": t1})
        return out

    def _draw_texts(self, img, t):
        for o in self.texts:
            if t < o["t0"] or (o["t1"] is not None and t >= o["t1"]):
                continue
            a = _clamp((t - o["t0"]) / TEXT_FADE)
            if o["t1"] is not None:
                a = min(a, _clamp((o["t1"] - t) / TEXT_FADE))
            if a <= 0.004:
                continue
            spr = board2d._alpha(o["spr"], a)
            cy = (ZONE_TOP - 0.02 + TEXT_H / 2.0) * self.H + (1.0 - a) * 0.01 * self.H
            img.paste(spr, (int(round((self.W - spr.width) / 2.0)), int(round(cy - spr.height / 2.0))), spr)

    # ---- tata letak + jadwal
    def _layout(self, spec, words, ranges):
        """Objek per kalimat; objek ber-exit "scene" bertahan: saat objek baru datang mereka menyusut dan geser ke baris parkir di atas
        (maks MAX_PER_SENT objek aktif; yang paling lama dilepas bila kelebihan)."""
        W, H = self.W, self.H
        groups = {}
        for i, o in enumerate(spec["objects"]):
            groups.setdefault(o["sentence"], []).append(i)
        out, carried = [], []
        for s, idxs in sorted(groups.items()):
            lo = self.starts[s]
            nxt = self.starts[s + 1] if s + 1 < len(self.starts) else None
            hi = nxt if nxt is not None else lo + 8.0
            while carried and len(carried) + len(idxs) > MAX_PER_SENT:
                carried.pop(0)["t1"] = lo         # paling lama: memudar saat kalimat baru mulai
            dock = bool(carried)
            if dock:
                for j, c in enumerate(carried):
                    spr = c["spr"]
                    ts = min(1.0, DOCK_H * H * 0.94 / spr.height, 0.25 * W / spr.width)
                    c["kf"].append((lo + 0.05, DOCK_X[min(j, len(DOCK_X) - 1)] * W, (self.zone_top + DOCK_H / 2.0) * H, ts))
            zt = self.zone_top + (DOCK_H + 0.015 if dock else 0.0)
            zh = ZONE_BOTTOM - zt
            m = min(MAX_PER_SENT, len(idxs))
            rows = 2 if m >= 3 else 1
            cap_h = min(CAP_H[m], zh / rows - 0.01)
            slots = _SLOTS[m]
            fracs = SIZE_SINGLE if m == 1 else SIZE_MULTI
            fresh = []
            for j, i in enumerate(idxs):
                o = spec["objects"][i]
                path = o.get("src") or ""
                if not path or not os.path.isfile(path):
                    continue
                xk, yk = _pos(o["pos"])
                sx, sy = slots[min(j, len(slots) - 1)]
                xk, yk = xk or sx, yk or sy
                try:
                    spr = _make_sprite(path, fracs[o["size"]] * W, cap_h * H, spec["border"], W)
                except Exception as e:  # noqa: BLE001  gambar rusak -> objek dilewati
                    print(f"[kolase] '{o['name']}' tidak terbaca: {e}", flush=True)
                    continue
                half_w, half_h = spr.width / 2.0, spr.height / 2.0
                cx = _clamp(XS[xk] * W, half_w + 0.01 * W, max(half_w + 0.01 * W, W - half_w - 0.01 * W))
                cy = _clamp((zt + YF[yk] * zh) * H, zt * H + half_h, max(zt * H + half_h, ZONE_BOTTOM * H - half_h))
                t = None
                if words and s < len(ranges):
                    k = _find_word(words, ranges[s][0], ranges[s][1], o["word"])
                    if k is not None:
                        t = float(words[k]["start"]) - 0.08
                if t is None:
                    t = lo + 0.12 + 0.55 * j
                t0 = max(lo, min(t, hi - 0.45))
                enter = o["enter"] or self._def_enter or self._fx_enter
                if not enter:
                    enter = {"left": "slide_left", "right": "slide_right"}.get(xk, ("pop", "drop")[j % 2])
                ob = {"spr": spr, "cx": cx, "cy": cy, "t0": t0,
                      "t1": nxt if o["exit"] == "sentence" else None, "kf": [],
                      "enter": enter, "motion": o["motion"] or self._def_motion or _AUTO_MOTION[len(out) % len(_AUTO_MOTION)],
                      "phase": 1.7 * len(out)}
                out.append(ob)
                if ob["t1"] is None:
                    fresh.append(ob)
            carried.extend(fresh)
        return out

    # ---- gambar
    def _pose(self, o, t):
        """(sprite, cx, cy) objek pada waktu t, atau None bila belum / tidak lagi tampil."""
        W, H = self.W, self.H
        if t < o["t0"] or (o["t1"] is not None and t >= o["t1"] + OUT_T):
            return None
        spr, cx, cy = o["spr"], o["cx"], o["cy"]
        sc0 = 1.0
        for tk, tx, ty, ts in o["kf"]:        # geser + menyusut ke baris parkir
            if t < tk:
                break
            p = _clamp((t - tk) / DOCK_T)
            e = p * p * (3.0 - 2.0 * p)
            cx, cy, sc0 = cx + (tx - cx) * e, cy + (ty - cy) * e, sc0 + (ts - sc0) * e
        tt = t - o["t0"]
        u = _clamp(tt / ENTER_T)
        enter = o["enter"]
        alpha, sc, rot = 1.0, sc0, 0.0
        if enter != "none" and u < 1.0:
            e = _out_cubic(u)
            if enter == "pop":
                sc *= 0.55 + 0.45 * _back(u)
                alpha = min(1.0, u * 3.0)
            elif enter == "fade":
                alpha = u
            elif enter in ("slide_left", "slide_right"):
                cx += (-1.0 if enter == "slide_left" else 1.0) * (1.0 - e) * 0.45 * W
                alpha = min(1.0, u * 2.5)
            elif enter in ("slide_up", "slide_down"):
                cy += (1.0 if enter == "slide_up" else -1.0) * (1.0 - e) * 0.30 * H
                alpha = min(1.0, u * 2.5)
            elif enter == "drop":
                cy -= (1.0 - _bounce(u)) * 0.45 * H
                alpha = min(1.0, u * 4.0)
            elif enter in CV_ENTERS:
                try:
                    res = fx_cv.enter_sprite(spr, enter, u)
                except Exception:  # noqa: BLE001  efek gagal -> muncul memudar
                    res = (spr, 0, 0)
                    alpha = u
                if res is None:
                    return None
                spr, dx, dy = res
                cx, cy = cx + dx, cy + dy
        if u >= 1.0 or enter == "none":
            ph = 2.0 * math.pi * tt
            if o["motion"] == "float":
                cy += 0.007 * H * math.sin(ph / 3.0 + o["phase"])
            elif o["motion"] == "wobble":
                rot = 2.5 * math.sin(ph / 2.2 + o["phase"])
            elif o["motion"] == "pulse":
                sc *= 1.0 + 0.03 * math.sin(ph / 1.6 + o["phase"])
        if o["t1"] is not None and t >= o["t1"]:
            v = _clamp((t - o["t1"]) / OUT_T)
            alpha *= 1.0 - v
            sc *= 1.0 - 0.12 * v
        if alpha <= 0.004:
            return None
        if abs(sc - 1.0) > 0.004:
            spr = spr.resize((max(2, int(spr.width * sc)), max(2, int(spr.height * sc))), Image.BILINEAR)
        if abs(rot) > 0.05:
            spr = spr.rotate(rot, resample=Image.BICUBIC, expand=True)
        return board2d._alpha(spr, alpha), cx, cy

    def frame(self, t):
        img = self.base.copy()
        for o in self.objs:
            pose = self._pose(o, t)
            if pose is None:
                continue
            spr, cx, cy = pose
            img.paste(spr, (int(round(cx - spr.width / 2.0)), int(round(cy - spr.height / 2.0))), spr)
        if self.texts:
            self._draw_texts(img, t)
        if self.post_cfg:
            try:
                img = fx_cv.post(img.convert("RGB"), self.post_cfg, t)
            except Exception as exc:  # noqa: BLE001  efek gagal -> kolase tampil apa adanya
                print(f"[kolase] efek tampilan gagal: {exc!r}", flush=True)
                self.post_cfg = None
        return img
