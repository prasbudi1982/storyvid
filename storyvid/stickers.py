"""Stiker hidup: emoji, ikon vektor, dan karakter maskot yang muncul di atas video agar tampilan lebih hidup.

Tiga jenis:
  emoji   gambar emoji berwarna (Noto Emoji, assets/emoji/<kode>.png; katalog di sticker_data.py)
  icon    ikon vektor flat digambar kode (sticker_art.py): ceklis, bohlam, grafik, roket, ... + objek pustaka scene2d
  maskot  karakter vektor di pojok layar: ekspresi per kalimat, kedip, mulut mengikuti suara, pose (melambai, bersorak, ...)

Spesifikasi per scene (scene["stickers"] di JSON, atau hasil AI / kata kunci):
  {"items": [{"kind": "emoji", "name": "fire", "sentence": 0, "word": "api", "pos": "right-top", "size": "medium",
              "enter": "pop", "motion": "pulse", "exit": "sentence", "color": "#ff8800"}],
   "mascot": [{"sentence": 0, "expr": "happy", "pose": "wave"}]}
Semua field selain kind + name boleh kosong (otomatis). Pengaturan global (kartu "Stiker hidup") ada di opts:
  {"mode": "off|auto|manual", "kinds": ["emoji", "icon"], "density": "low|mid|high", "enter": "", "motion": "", "style": "sticker|flat",
   "scope": "file|all", "mascot": {"on": true, "variant": "man", "pos": "right", "size": "medium", "skin": "light", "talk": true}}

  python -m storyvid.stickers fetch          unduh emoji katalog yang belum ada
  python -m storyvid.stickers sheet out.png  lembar contoh semua ikon + maskot (pratinjau)
"""
import hashlib
import json
import math
import os
import re
from functools import lru_cache

from PIL import Image, ImageFilter

from . import scene2d, sticker_art as art
from .character import lip_index
from .collage import _back, _bounce, _canon, _clamp, _find_word, _out_cubic, _pos
from .sticker_data import EMOJI

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMOJI_DIR = os.path.join(APP_ROOT, "assets", "emoji")
NOTO_URL = "https://raw.githubusercontent.com/googlefonts/noto-emoji/v2.042/png/128/emoji_u%s.png"

KINDS = ("emoji", "icon")
MODES = ("off", "auto", "manual")
DENSITIES = ("low", "mid", "high")
SCOPES = ("file", "all")
STYLES = ("sticker", "flat")
ENTERS = ("pop", "bounce", "fade", "slide_left", "slide_right", "slide_up", "slide_down", "spin", "zoom", "draw")
MOTIONS = ("still", "float", "bounce", "wobble", "pulse", "swing", "spin", "heartbeat")
EXITS = ("sentence", "hold", "scene")
SIZES = ("small", "medium", "large")
MASCOT_SIZES = SIZES
MASCOT_POS = ("left", "right")
MAX_PER_SENT = 3
DENSITY_MAX = {"low": 1, "mid": 2, "high": 3}
DENSITY_RATE = {"low": 0.5, "mid": 1.0, "high": 1.8}      # target sticker per kalimat
SIZE_FRAC = {"small": 0.16, "medium": 0.22, "large": 0.30}      # sisi sprite = pecahan * unit panggung
MASCOT_H = {"small": 0.20, "medium": 0.27, "large": 0.34}       # tinggi maskot = pecahan tinggi layar
ENTER_T = 0.45
OUT_T = 0.30
HOLD_T = 2.8
MARGIN = 0.012
_ALIAS_KIND = {"ikon": "icon", "vector": "icon", "vektor": "icon", "icons": "icon", "emojis": "emoji"}
_ALIAS_ENTER = {"muncul": "pop", "zoom_in": "zoom", "putar": "spin", "jatuh": "bounce", "drop": "bounce", "gambar": "draw",
                "geser_kiri": "slide_left", "geser_kanan": "slide_right", "geser_atas": "slide_down", "geser_bawah": "slide_up"}
_ALIAS_MOTION = {"diam": "still", "melayang": "float", "goyang": "wobble", "denyut": "pulse", "none": "still", "putar": "spin",
                 "ayun": "swing", "lompat": "bounce", "detak": "heartbeat"}
_ALIAS_SIZE = {"kecil": "small", "sedang": "medium", "besar": "large", "s": "small", "m": "medium", "l": "large"}
_AUTO_ORDER = ("right-top", "left-top", "right-middle", "left-middle", "center-top", "right-bottom", "left-bottom", "center-middle")
_XS = {"left": 0.17, "center": 0.5, "right": 0.83}
_YS = {"top": 0.17, "middle": 0.5, "bottom": 0.83}
_NAME_MOTION = {"gear": "spin", "cycle": "spin", "heart": "heartbeat", "bell": "swing", "alarm": "swing", "clock": "wobble",
                "fire": "pulse", "flame": "pulse", "bolt": "pulse", "lightning": "pulse", "rocket": "float", "bulb": "pulse",
                "star": "pulse", "sparkle": "pulse", "sparkles": "pulse", "ghost": "float", "money_bag": "bounce", "party": "bounce",
                "check": "pulse", "alert": "wobble", "warning": "wobble", "siren": "wobble", "hourglass": "wobble"}
_AUTO_MOTION = ("float", "wobble", "pulse", "bounce")
_AUTO_ENTER = ("pop", "bounce", "zoom", "spin", "pop")

_BY_NAME = {e["name"]: e for e in EMOJI}
_BY_CODE = {e["code"]: e for e in EMOJI}


# ---------------------------------------------------------------- emoji
def emoji_code(s):
    """Glyph emoji / nama pendek / kode hex -> kode berkas (mis. '1f525', '1f9d1_200d_1f4bb'); '' bila tidak dikenal."""
    s = str(s or "").strip()
    if not s:
        return ""
    if s.lower() in _BY_NAME:
        return _BY_NAME[s.lower()]["code"]
    if re.fullmatch(r"[0-9a-fA-F]{2,6}([_-][0-9a-fA-F]{2,6})*", s) and not s.isalpha():
        code = s.lower().replace("-", "_")
        return "_".join(p for p in code.split("_") if p != "fe0f")
    cps = [ord(c) for c in s if ord(c) not in (0xfe0f, 0x20e3)]
    if not cps or all(c < 0x2000 for c in cps):
        return ""
    return "_".join(f"{c:x}" for c in cps)


def emoji_glyph(code):
    return "".join(chr(int(c, 16)) for c in str(code).split("_") if c)


_fetch_failed = set()


def fetch_emoji(code, timeout=20):
    """Unduh satu emoji (Noto 128 px) ke assets/emoji bila belum ada. True bila berkasnya ada setelahnya."""
    path = os.path.join(EMOJI_DIR, f"{code}.png")
    if os.path.isfile(path):
        return True
    if code in _fetch_failed:
        return False
    try:
        import urllib.request
        os.makedirs(EMOJI_DIR, exist_ok=True)
        with urllib.request.urlopen(NOTO_URL % code, timeout=timeout) as r:
            data = r.read()
        if not data.startswith(b"\x89PNG"):
            raise ValueError("bukan PNG")
        with open(path, "wb") as f:
            f.write(data)
        return True
    except Exception as e:  # noqa: BLE001  tanpa jaringan / emoji tidak ada -> stiker dilewati
        _fetch_failed.add(code)
        print(f"[stiker] emoji {code} tidak tersedia: {e}", flush=True)
        return False


@lru_cache(maxsize=256)
def _emoji_base(code):
    path = os.path.join(EMOJI_DIR, f"{code}.png")
    if not os.path.isfile(path) and not fetch_emoji(code):
        return None
    try:
        return Image.open(path).convert("RGBA")
    except Exception as e:  # noqa: BLE001
        print(f"[stiker] emoji {code} rusak: {e}", flush=True)
        return None


@lru_cache(maxsize=256)
def _emoji_sized(code, px):
    base = _emoji_base(code)
    if base is None:
        return None
    return base.resize((px, px), Image.LANCZOS)


def emoji_image(code, px):
    im = _emoji_sized(code, max(8, int(px)))
    return im.copy() if im is not None else None


# ---------------------------------------------------------------- nama -> katalog
def icon_exists(name):
    return art.has_icon(str(name or "").strip().lower())


def resolve(kind, name):
    """(kind, nama kanonik) atau None. emoji: slug/glyph/kode; icon: nama ikon. Tanpa kind: ditebak dari nama."""
    nm = str(name or "").strip()
    if not nm:
        return None
    kind = _canon(kind, KINDS, _ALIAS_KIND)
    low = nm.lower().replace(" ", "_")
    if kind in ("", "icon") and icon_exists(low):
        return "icon", low
    if kind in ("", "emoji"):
        code = emoji_code(nm) or emoji_code(low)
        if code:
            return "emoji", (_BY_CODE[code]["name"] if code in _BY_CODE else code)
    if kind == "icon":
        for alias in (low.replace("-", "_"), low.split("_")[0]):
            if icon_exists(alias):
                return "icon", alias
    return None


def emoji_names():
    return [e["name"] for e in EMOJI]


def _words_of(kind, name):
    if kind == "emoji":
        e = _BY_NAME.get(name)
        return e["words"] if e else []
    return art.icon_words(name)


# ---------------------------------------------------------------- opsi global + spesifikasi
def _hex(v):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(v or "").strip())
    return "#" + m.group(1).lower() if m else ""


def _rgb(h):
    h = _hex(h)
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) if h else None


def normalize_opts(raw):
    """Pengaturan global kartu "Stiker hidup", dibersihkan. mode 'off' = fitur mati."""
    raw = raw if isinstance(raw, dict) else {}
    mode = _canon(raw.get("mode"), MODES) or "off"
    kinds = [k for k in (_canon(x, KINDS, _ALIAS_KIND) for x in (raw.get("kinds") if isinstance(raw.get("kinds"), list) else KINDS)) if k]
    kinds = [k for i, k in enumerate(kinds) if k not in kinds[:i]] or list(KINDS)
    m = raw.get("mascot") if isinstance(raw.get("mascot"), dict) else {}
    variant = str(m.get("variant") or "man").strip().lower()
    skin = str(m.get("skin") or "light").strip().lower()
    return {
        "mode": mode, "kinds": kinds,
        "density": _canon(raw.get("density"), DENSITIES) or "mid",
        "enter": _canon(raw.get("enter"), ENTERS, _ALIAS_ENTER), "motion": _canon(raw.get("motion"), MOTIONS, _ALIAS_MOTION),
        "style": _canon(raw.get("style"), STYLES) or "sticker", "scope": _canon(raw.get("scope"), SCOPES) or "file",
        "mascot": {"on": bool(m.get("on")), "variant": variant if variant in art.MASCOT_VARIANTS else "man",
                   "pos": _canon(m.get("pos"), MASCOT_POS, {"kiri": "left", "kanan": "right"}) or "right",
                   "size": _canon(m.get("size"), MASCOT_SIZES, _ALIAS_SIZE) or "medium",
                   "skin": skin if skin in art.SKINS else "light", "hair": _hex(m.get("hair")), "color": _hex(m.get("color")),
                   "talk": bool(m.get("talk", True))},
    }


def _fmt_pos(v):
    xk, yk = _pos(v)
    return "-".join(x for x in (xk, yk) if x)


def normalize_spec(raw, n_sent, opts=None):
    """Spesifikasi stiker bersih untuk satu scene. raw boleh dict {"items", "mascot"} atau daftar item langsung."""
    if isinstance(raw, list):
        raw = {"items": raw}
    raw = raw if isinstance(raw, dict) else {}
    n_sent = max(1, int(n_sent))
    kinds = (opts or {}).get("kinds") or list(KINDS)
    items = []
    for o in raw.get("items") or raw.get("stickers") or []:
        if not isinstance(o, dict):
            continue
        r = resolve(o.get("kind") or o.get("type"), o.get("name") or o.get("icon") or o.get("emoji") or o.get("glyph"))
        if not r:
            continue
        try:
            s = int(o.get("sentence", 0))
        except (TypeError, ValueError):
            s = 0
        items.append({"kind": r[0], "name": r[1], "sentence": max(0, min(n_sent - 1, s)),
                      "word": " ".join(str(o.get("word") or "").split())[:40], "pos": _fmt_pos(o.get("pos")),
                      "size": _canon(o.get("size"), SIZES, _ALIAS_SIZE) or "medium",
                      "enter": _canon(o.get("enter"), ENTERS, _ALIAS_ENTER), "motion": _canon(o.get("motion"), MOTIONS, _ALIAS_MOTION),
                      "exit": _canon(o.get("exit"), EXITS) or "sentence", "color": _hex(o.get("color"))})
    counts, out = {}, []
    for o in items:        # kelebihan di satu kalimat bergeser ke kalimat berikutnya; di kalimat terakhir dibuang
        s = o["sentence"]
        while counts.get(s, 0) >= MAX_PER_SENT and s < n_sent - 1:
            s += 1
        if counts.get(s, 0) >= MAX_PER_SENT:
            continue
        o["sentence"] = s
        counts[s] = counts.get(s, 0) + 1
        out.append(o)
    beats, seen = [], set()
    mraw = raw.get("mascot")
    for b in (mraw.get("beats") if isinstance(mraw, dict) else mraw) or []:
        if not isinstance(b, dict):
            continue
        try:
            s = int(b.get("sentence", 0))
        except (TypeError, ValueError):
            continue
        if not 0 <= s < n_sent or s in seen:
            continue
        seen.add(s)
        ex = _canon(b.get("expr") or b.get("expression"), art.EXPRESSIONS)
        po = _canon(b.get("pose"), art.POSES)
        if ex or po:
            beats.append({"sentence": s, "expr": ex, "pose": po})
    return {"items": out, "mascot": sorted(beats, key=lambda x: x["sentence"])}


def apply_options(spec, opts, manual=False):
    """Pilihan global menimpa masuk/gerak hasil rencana otomatis; spesifikasi manual: hanya mengisi yang kosong."""
    opts = opts or {}
    enter, motion = opts.get("enter") or "", opts.get("motion") or ""
    items = []
    for o in spec.get("items") or []:
        o = dict(o)
        if enter and (not manual or not o.get("enter")):
            o["enter"] = enter
        if motion and (not manual or not o.get("motion")):
            o["motion"] = motion
        items.append(o)
    return dict(spec, items=items)


# ---------------------------------------------------------------- rencana otomatis (kata kunci)
_MOOD_WORDS = [
    ("excited", ["berhasil", "sukses", "juara", "menang", "hebat", "luar biasa", "bahagia", "senang", "gembira", "mantap", "bangga", "rayakan", "selamat"]),
    ("surprised", ["tiba-tiba", "ternyata", "mengejutkan", "kaget", "terkejut", "mendadak", "anehnya", "tak disangka", "ternyata"]),
    ("scared", ["takut", "ngeri", "seram", "horor", "hantu", "mencekam", "menyeramkan", "gelap", "teror", "bahaya"]),
    ("sad", ["sedih", "kehilangan", "gagal", "menangis", "rugi", "bangkrut", "menyesal", "pilu", "kecewa", "sendirian", "duka"]),
    ("angry", ["marah", "kesal", "geram", "emosi", "murka", "benci", "dendam", "penipu", "curang"]),
    ("thinking", ["mungkin", "bayangkan", "pikirkan", "bagaimana", "mengapa", "kenapa", "apakah", "ide", "rahasia", "misteri", "pertanyaan"]),
]
_STOP_ICON = {"plus", "star", "key", "pin"}      # kata kunci terlalu umum: dipakai hanya bila cocok kuat


def _tokens(sentence):
    return re.findall(r"[A-Za-z\u00c0-\u024f0-9][A-Za-z\u00c0-\u024f0-9'\-]*", sentence)


def _match_word(sentence, words):
    """Kata pertama di kalimat yang cocok dengan salah satu kata kunci (atau None)."""
    low = sentence.lower()
    best = None
    for w in words:
        if scene2d._has_word(low, w):
            m = re.search(r"\b" + re.escape(w), low)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), w)
    if best is None:
        return None
    for tok in _tokens(sentence):
        if tok.lower().startswith(best[1]) or best[1].startswith(tok.lower()):
            return tok
    return best[1]


def _mood(sentence):
    low = sentence.lower()
    for ex, words in _MOOD_WORDS:
        if any(scene2d._has_word(low, w) for w in words):
            return ex
    if "?" in sentence:
        return "thinking"
    if "!" in sentence:
        return "excited"
    return ""


def _default_pose(expr):
    return {"excited": "cheer", "surprised": "hands_up", "scared": "hands_up", "thinking": "think", "happy": "idle"}.get(expr, "idle")


def heuristic_plan(sentences, opts=None):
    """Rencana tanpa AI: stiker dari kata kunci per kalimat (emoji / ikon), maskot dari suasana kalimat."""
    opts = normalize_opts(opts) if not (isinstance(opts, dict) and "kinds" in opts and "density" in opts) else opts
    n_sent = max(1, len(sentences))
    per = DENSITY_MAX[opts["density"]]
    rate = DENSITY_RATE[opts["density"]]
    kinds = opts["kinds"]
    items, used, quota = [], {}, 0.0
    for si, s in enumerate(sentences):
        quota += rate
        cands = []
        for kind in kinds:
            names = emoji_names() if kind == "emoji" else art.icon_names()
            for nm in names:
                if kind == "icon" and nm in _STOP_ICON and "icon" in kinds and "emoji" in kinds:
                    continue
                w = _match_word(s, _words_of(kind, nm))
                if w:
                    # emoji lebih ekspresif; ikon menang bila emoji tidak ada yang cocok (urutan stabil)
                    cands.append((0 if kind == kinds[0] else 1, len(w) * -1, kind, nm, w))
        cands.sort()
        take, seen_words = 0, set()
        for _pri, _l, kind, nm, w in cands:
            if take >= per or quota < 0.999:
                break
            if used.get((kind, nm), -9) >= si - 1 or w.lower() in seen_words:         # tidak mengulang stiker yang sama berurutan
                continue
            seen_words.add(w.lower())
            used[(kind, nm)] = si
            items.append({"kind": kind, "name": nm, "sentence": si, "word": w})
            take += 1
            quota -= 1.0
        quota = min(quota, 2.0)
    beats = []
    for si, s in enumerate(sentences):
        ex = _mood(s) or ("happy" if si == 0 else "")
        if ex:
            beats.append({"sentence": si, "expr": ex, "pose": "wave" if si == 0 and ex == "happy" else _default_pose(ex)})
    return normalize_spec({"items": items, "mascot": beats}, n_sent, opts)


# ---------------------------------------------------------------- rencana AI
def _plan_prompt(sentences, opts):
    narasi = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences))
    kinds = opts["kinds"]
    mx = DENSITY_MAX[opts["density"]]
    rate = {"low": "sekitar 1 stiker tiap 2 kalimat", "mid": "sekitar 1 stiker per kalimat", "high": "1-3 stiker per kalimat"}[opts["density"]]
    cat = []
    if "emoji" in kinds:
        cat.append("EMOJI (kind=emoji): " + ", ".join(emoji_names()))
    if "icon" in kinds:
        cat.append("IKON VEKTOR (kind=icon): " + ", ".join(art.icon_names()))
    mascot = ("\nMaskot (karakter di pojok layar) ikut bereaksi: beri satu entri `mascot` per kalimat dengan expr "
              f"({'|'.join(art.EXPRESSIONS)}) dan pose ({'|'.join(art.POSES)}) yang cocok dengan suasana kalimat. "
              "Fakta biasa: expr happy/neutral + pose idle; kaget: surprised + hands_up; berhasil/senang: excited + cheer; "
              "bertanya/merenung: thinking + think; sedih: sad + idle; marah: angry + idle; seram: scared + hands_up; "
              "sapaan/pembuka: happy + wave; tidak tahu: neutral + shrug; menunjuk sesuatu: point. Variasikan, jangan sama terus.\n") if opts["mascot"]["on"] else ""
    return (
        "Kamu penata stiker animasi untuk video bercerita. Narasi satu scene (kalimat bernomor mulai dari 0):\n"
        f"{narasi}\n\n"
        "Pilih stiker (emoji / ikon) yang muncul di atas video tepat saat kata pemicunya diucapkan, agar video terasa hidup.\n"
        + "\n".join(cat) + "\n"
        'Balas HANYA JSON: {"items":[{"sentence":0,"kind":"emoji","name":"fire","word":"api","pos":"right-top","size":"medium",'
        '"enter":"pop","motion":"pulse","exit":"sentence"}]' + (',"mascot":[{"sentence":0,"expr":"happy","pose":"wave"}]' if opts["mascot"]["on"] else "") + "}\n"
        "Aturan:\n"
        f"- {rate}; maksimal {mx} per kalimat. Lewati kalimat yang tidak punya benda/suasana yang jelas. Jangan menumpuk stiker.\n"
        "- name HARUS salah satu nama dari katalog di atas (huruf persis). Pilih yang paling cocok dengan makna kata, bukan sekadar mirip.\n"
        "- word: SATU kata persis dari kalimat itu yang memicu stiker (huruf sama seperti di kalimat); wajib diisi.\n"
        "- Jangan mengulang stiker yang sama di kalimat berurutan. Campur emoji dan ikon bila keduanya tersedia: emoji untuk perasaan/benda, "
        "ikon untuk konsep (ceklis, grafik, ide, target).\n"
        '- pos: sumbu x (left|center|right) + y (top|middle|bottom), contoh "right-top"; kosongkan agar otomatis. Item satu kalimat harus beda posisi.\n'
        "- size: small|medium|large (inti kalimat: medium/large; pelengkap: small).\n"
        f"- enter: {'|'.join(ENTERS)}. Variasikan. (draw hanya untuk ikon vektor: digambar garis demi garis).\n"
        f"- motion: {'|'.join(MOTIONS)} sesuai sifat benda (api/lampu: pulse; jam/lonceng: swing; roda gigi: spin; hati: heartbeat; benda ringan: float).\n"
        "- exit: sentence (hilang saat kalimat berikutnya mulai) | hold (tampil sebentar ~3 detik) | scene (tetap sampai scene selesai).\n"
        + mascot + "Hanya isi dari narasi; jangan mengarang."
    )


def ai_plan(sentences, opts, api_key=None, tag="scene"):
    """Rencana stiker dari AI (Gemini lalu Qwen). Mengembalikan spesifikasi ternormalisasi atau None bila AI tidak tersedia."""
    from . import story_gen
    opts = normalize_opts(opts) if "density" not in (opts or {}) else opts
    n_sent = max(1, len(sentences))
    raw = story_gen._ai_json(_plan_prompt(sentences, opts), api_key, story_gen.GEMINI_DEFAULT_MODEL, expect="object",
                             max_tokens=3072, tag=f"{tag} stiker")
    if not isinstance(raw, dict):
        return None
    spec = normalize_spec({"items": raw.get("items"), "mascot": raw.get("mascot")}, n_sent, opts)
    spec["items"] = [o for o in spec["items"] if o["kind"] in opts["kinds"]]
    if not spec["items"] and not spec["mascot"]:
        return None
    return spec


def plan_key(sentences, opts):
    sig = {"s": sentences, "kinds": opts["kinds"], "density": opts["density"], "mascot": opts["mascot"]["on"], "v": "stiker-v1"}
    return hashlib.sha1(json.dumps(sig, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:20]


# ---------------------------------------------------------------- gambar sprite
def _sticker_fx(im, W, border=True):
    """Tepi putih tipis (gaya stiker) + bayangan lembut. Ukuran bertambah oleh ruang tepi."""
    b = max(2, int(0.006 * W)) if border else 0
    pad = b + max(6, int(0.016 * W))
    size = (im.width + 2 * pad, im.height + 2 * pad)
    a = Image.new("L", size, 0)
    a.paste(im.getchannel("A"), (pad, pad))
    sil = a.filter(ImageFilter.MaxFilter(2 * b + 1)) if b else a
    sh = sil.filter(ImageFilter.GaussianBlur(max(2, int(0.007 * W)))).point(lambda v: int(v * 0.34))
    sh_full = Image.new("L", size, 0)
    sh_full.paste(sh, (0, max(2, int(0.005 * W))))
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


def sprite(kind, name, px, color=None, p=None):
    """Sprite RGBA persegi px x px (tanpa tepi stiker). None bila gambar tidak tersedia."""
    if kind == "emoji":
        return emoji_image(emoji_code(name), px)
    return art.render_icon(name, px, _rgb(color) if color else None, p)


def preview_png(kind, name, px=160):
    """Bytes PNG pratinjau (untuk UI)."""
    import io
    if kind == "mascot":
        im = art.render_mascot(name if name in art.MASCOT_VARIANTS else "man", "happy", 0, 0, "idle", 0, px)
    else:
        im = sprite(kind, name, px)
    if im is None:
        return None
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def catalog():
    """Katalog untuk UI: emoji (nama, glyph, kata kunci), ikon, dan opsi maskot / animasi."""
    return {"emoji": [{"name": e["name"], "glyph": e["glyph"], "words": e["words"][:6]} for e in EMOJI],
            "icons": art.icon_names(), "variants": list(art.MASCOT_VARIANTS), "expressions": list(art.EXPRESSIONS),
            "poses": list(art.POSES), "skins": list(art.SKINS), "enters": list(ENTERS), "motions": list(MOTIONS),
            "exits": list(EXITS), "sizes": list(SIZES)}


# ---------------------------------------------------------------- penyaji
def zone_for(text_pos):
    """Pita vertikal layar (pecahan tinggi) yang aman untuk stiker: tidak menimpa blok teks narasi."""
    tp = str(text_pos or "bottom-center")
    if tp.startswith("top"):
        return 0.40, 0.95
    if tp.startswith("middle"):
        return 0.05, 0.36
    return 0.05, 0.62


def _rect_hit(a, b, gap=0):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def _rect_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


class StickerLayer:
    """Lapisan stiker satu scene. draw(img, t, lip) menempel stiker aktif pada frame RGB (t = detik absolut di scene,
    sama dengan waktu kata di renderer); lip = level suara 0..1 untuk mulut maskot."""

    def __init__(self, spec, opts, W, H, sent_starts, words=None, ranges=None, text_pos="bottom-center", base_t=0.0, end_t=None):
        self.W, self.H = int(W), int(H)
        self.opts = normalize_opts(opts)
        starts = [float(x) for x in (sent_starts or [base_t])]
        self.starts = starts
        self.base_t = float(base_t)
        self.end_t = float(end_t) if end_t else (starts[-1] + 6.0)
        spec = normalize_spec(spec, len(starts), self.opts)
        self.unit = min(self.W, self.H * 0.56)
        y0, y1 = zone_for(text_pos)
        self.zone = (self.W * 0.04, y0 * self.H, self.W * 0.96, y1 * self.H)
        self.mascot = self._build_mascot(spec) if self.opts["mascot"]["on"] else None
        self.items = self._layout(spec, words or [], ranges or [])

    # ---- maskot
    def _build_mascot(self, spec):
        m = self.opts["mascot"]
        zx0, zy0, zx1, zy1 = self.zone
        h = min(MASCOT_H[m["size"]] * self.H, (zy1 - zy0) * 0.92, self.W * 0.5 * art.mascot_aspect(m["variant"]))
        h = int(max(60, h))
        w = int(round(h / art.mascot_aspect(m["variant"])))
        margin = 0.025 * self.W
        cx = (zx1 - margin - w / 2.0) if m["pos"] == "right" else (zx0 + margin + w / 2.0)
        beats = {}
        last = {"expr": "happy", "pose": "idle"}
        by_s = {b["sentence"]: b for b in spec.get("mascot") or []}
        for s in range(len(self.starts)):
            b = by_s.get(s)
            if b:
                ex = b["expr"] or last["expr"]
                last = {"expr": ex, "pose": b["pose"] or _default_pose(ex)}
            beats[s] = dict(last)
        return {"h": h, "w": w, "cx": cx, "foot": zy1, "beats": beats, "rect": (cx - w / 2.0, zy1 - h, cx + w / 2.0, zy1),
                "t0": self.base_t + 0.10, "flip": m["pos"] == "right",
                "skin": m["skin"], "hair": _rgb(m["hair"]), "color": _rgb(m["color"]), "talk": m["talk"], "variant": m["variant"]}

    def _sentence_of(self, t):
        si = 0
        for k, st in enumerate(self.starts):
            if t + 1e-6 >= st:
                si = k
            else:
                break
        return si

    # ---- tata letak + jadwal
    def _slot_rect(self, key, w, h):
        zx0, zy0, zx1, zy1 = self.zone
        xk, yk = _pos(key)
        cx = zx0 + _XS[xk or "right"] * (zx1 - zx0)
        cy = zy0 + _YS[yk or "top"] * (zy1 - zy0)
        cx = _clamp(cx, zx0 + w / 2.0, max(zx0 + w / 2.0, zx1 - w / 2.0))
        cy = _clamp(cy, zy0 + h / 2.0, max(zy0 + h / 2.0, zy1 - h / 2.0))
        return cx, cy, (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0)

    def _make_sprite(self, o):
        side = int(max(24, SIZE_FRAC[o["size"]] * self.unit))
        flat = self.opts["style"] == "flat"
        if o["kind"] == "emoji":
            base = emoji_image(emoji_code(o["name"]), side)
            if base is None:
                return None
            return base if flat else _sticker_fx(base, self.W)
        base = art.render_icon(o["name"], side, _rgb(o["color"]) if o["color"] else None)
        return base if flat else _sticker_fx(base, self.W)

    def _layout(self, spec, words, ranges):
        W, H = self.W, self.H
        n = len(self.starts)
        out, placed = [], []
        mrect = self.mascot["rect"] if self.mascot else None
        by_s = {}
        for o in spec["items"]:
            by_s.setdefault(o["sentence"], []).append(o)
        for s in sorted(by_s):
            lo = self.starts[s]
            nxt = self.starts[s + 1] if s + 1 < n else None
            hi = nxt if nxt is not None else self.end_t
            for j, o in enumerate(by_s[s]):
                spr = self._make_sprite(o)
                if spr is None:
                    continue
                t = None
                if words and s < len(ranges):
                    k = _find_word(words, ranges[s][0], ranges[s][1], o["word"])
                    if k is not None:
                        t = float(words[k]["start"]) - 0.06
                if t is None:
                    t = lo + 0.15 + 0.4 * j
                t0 = max(lo, min(t, max(lo, hi - ENTER_T - 0.1)))
                if o["exit"] == "scene":
                    t1 = None
                elif o["exit"] == "hold":
                    t1 = min(t0 + HOLD_T, hi if nxt is not None else self.end_t)
                else:
                    t1 = nxt
                span_end = t1 if t1 is not None else self.end_t
                cands = ([o["pos"]] if o["pos"] else []) + [p for p in _AUTO_ORDER if p != o["pos"]]
                best = None
                for key in cands:
                    cx, cy, rect = self._slot_rect(key, spr.width, spr.height)
                    clash = _rect_area(rect, mrect) if mrect else 0.0
                    for r2, a, b in placed:
                        if a < span_end and t0 < b:
                            clash += _rect_area(rect, r2)
                    if best is None or clash < best[0] - 1e-6:
                        best = (clash, cx, cy, rect)
                    if clash <= 0.0:
                        break
                _c, cx, cy, rect = best
                placed.append((rect, t0, span_end))
                idx = len(out)
                enter = o["enter"] or self.opts["enter"] or _AUTO_ENTER[idx % len(_AUTO_ENTER)]
                if enter == "draw" and o["kind"] != "icon":
                    enter = "pop"
                motion = o["motion"] or self.opts["motion"] or _NAME_MOTION.get(o["name"]) or _AUTO_MOTION[idx % len(_AUTO_MOTION)]
                out.append({"spr": spr, "kind": o["kind"], "name": o["name"], "color": o["color"], "cx": cx, "cy": cy, "t0": t0, "t1": t1,
                            "enter": enter, "motion": motion, "phase": 1.9 * idx, "side": spr.width})
        return out

    # ---- gambar
    def _draw_frame(self, it, p):
        """Sprite ikon pada kemajuan menggambar p (0..1), dengan tepi stiker bila gaya stiker."""
        side = int(max(24, SIZE_FRAC[next((o for o in ("small", "medium", "large") if True), "medium")] * self.unit))
        return None

    def _pose(self, it, t):
        W, H = self.W, self.H
        if t < it["t0"] or (it["t1"] is not None and t >= it["t1"] + OUT_T):
            return None
        spr, cx, cy = it["spr"], it["cx"], it["cy"]
        tt = t - it["t0"]
        u = _clamp(tt / ENTER_T)
        enter = it["enter"]
        alpha, sc, rot = 1.0, 1.0, 0.0
        if u < 1.0:
            e = _out_cubic(u)
            if enter == "pop":
                sc = 0.35 + 0.65 * _back(u)
                alpha = min(1.0, u * 3.0)
            elif enter == "bounce":
                cy -= (1.0 - _bounce(u)) * 0.20 * H
                alpha = min(1.0, u * 4.0)
            elif enter == "fade":
                alpha = u
            elif enter in ("slide_left", "slide_right"):
                cx += (-1.0 if enter == "slide_left" else 1.0) * (1.0 - e) * 0.40 * W
                alpha = min(1.0, u * 2.5)
            elif enter in ("slide_up", "slide_down"):
                cy += (1.0 if enter == "slide_up" else -1.0) * (1.0 - e) * 0.20 * H
                alpha = min(1.0, u * 2.5)
            elif enter == "spin":
                sc = 0.2 + 0.8 * _back(u)
                rot = (1.0 - e) * 300.0
                alpha = min(1.0, u * 3.0)
            elif enter == "zoom":
                sc = 2.2 - 1.2 * e
                alpha = min(1.0, u * 2.5)
            elif enter == "draw":
                spr = self._icon_draw(it, u)
                alpha = 1.0
        else:
            ph = 2.0 * math.pi * tt
            m = it["motion"]
            if m == "float":
                cy += 0.008 * H * math.sin(ph / 3.0 + it["phase"])
            elif m == "bounce":
                cy -= abs(math.sin(ph / 1.8 + it["phase"])) * 0.018 * H
            elif m == "wobble":
                rot = 6.0 * math.sin(ph / 1.9 + it["phase"])
            elif m == "swing":
                rot = 16.0 * math.sin(ph / 1.2 + it["phase"]) * math.exp(-0.0 * tt)
            elif m == "pulse":
                sc = 1.0 + 0.06 * math.sin(ph / 1.3 + it["phase"])
            elif m == "heartbeat":
                x = (tt + it["phase"]) % 1.1
                sc = 1.0 + 0.16 * (math.exp(-((x - 0.12) / 0.07) ** 2) + 0.7 * math.exp(-((x - 0.38) / 0.08) ** 2))
            elif m == "spin":
                rot = (tt * 70.0 + it["phase"] * 20.0) % 360.0
        if it["t1"] is not None and t >= it["t1"]:
            v = _clamp((t - it["t1"]) / OUT_T)
            alpha *= 1.0 - v
            sc *= 1.0 - 0.18 * v
        if alpha <= 0.004:
            return None
        if abs(sc - 1.0) > 0.004:
            spr = spr.resize((max(2, int(spr.width * sc)), max(2, int(spr.height * sc))), Image.BILINEAR)
        if abs(rot) > 0.3:
            spr = spr.rotate(rot, resample=Image.BICUBIC, expand=True)
        if alpha < 0.996:
            spr = spr.copy()
            spr.putalpha(spr.getchannel("A").point(lambda v: int(v * alpha)))
        return spr, cx, cy

    def _icon_draw(self, it, u):
        """Ikon digambar bertahap (garis berjalan lalu warna masuk); tanpa tepi stiker selama menggambar."""
        key = (round(u * 20) / 20.0)
        cache = it.setdefault("_draw", {})
        if key not in cache:
            side = it["side"]
            raw = art.render_icon(it["name"], max(24, int(side - 2 * (side - side * 0.8) / 2)), _rgb(it["color"]) if it["color"] else None, key)
            canvas = Image.new("RGBA", it["spr"].size, (0, 0, 0, 0))
            canvas.paste(raw, ((canvas.width - raw.width) // 2, (canvas.height - raw.height) // 2), raw)
            cache[key] = canvas
        return cache[key]

    def _paste(self, img, spr, cx, cy):
        img.paste(spr, (int(round(cx - spr.width / 2.0)), int(round(cy - spr.height / 2.0))), spr)

    def _draw_mascot(self, img, t, lip):
        m = self.mascot
        tt = t - m["t0"]
        if tt < 0:
            return
        beat = m["beats"][self._sentence_of(t)]
        mouth = lip_index(lip, 4) if m["talk"] else 0
        blink = 1 if ((t + 0.7) % 3.6) < 0.13 else 0
        wave = math.sin(2 * math.pi * 1.7 * t)
        spr = art.render_mascot(m["variant"], beat["expr"], mouth, blink, beat["pose"], wave, m["h"], m["skin"], m["hair"], m["color"], m["flip"])
        u = _clamp(tt / 0.55)
        sc = 1.0 + 0.012 * math.sin(2 * math.pi * t / 2.8)
        dy = 0.0
        alpha = 1.0
        if u < 1.0:
            sc *= 0.55 + 0.45 * _back(u)
            dy = (1.0 - _out_cubic(u)) * 0.06 * self.H
            alpha = min(1.0, u * 3.0)
        elif mouth:
            dy = -0.004 * self.H * mouth
        if abs(sc - 1.0) > 0.003:
            spr = spr.resize((max(2, int(spr.width * sc)), max(2, int(spr.height * sc))), Image.BILINEAR)
        if alpha < 0.996:
            spr.putalpha(spr.getchannel("A").point(lambda v: int(v * alpha)))
        # bayangan lantai lembut di kaki
        sh = Image.new("RGBA", (int(m["w"] * 0.9), max(6, int(m["h"] * 0.04))), (0, 0, 0, 0))
        from PIL import ImageDraw
        ImageDraw.Draw(sh).ellipse((0, 0, sh.width - 1, sh.height - 1), fill=(0, 0, 0, int(70 * alpha)))
        sh = sh.filter(ImageFilter.GaussianBlur(max(2, sh.height // 3)))
        self._paste(img, sh, m["cx"], m["foot"] + sh.height * 0.1)
        img.paste(spr, (int(round(m["cx"] - spr.width / 2.0)), int(round(m["foot"] - spr.height + dy))), spr)

    def draw(self, img, t, lip=0.0):
        """Tempel stiker + maskot yang aktif pada waktu t ke `img` (RGB, diubah di tempat); mengembalikan img."""
        if self.mascot is not None:
            self._draw_mascot(img, t, float(lip or 0.0))
        for it in self.items:
            pose = self._pose(it, t)
            if pose is None:
                continue
            spr, cx, cy = pose
            self._paste(img, spr, cx, cy)
        return img


# ---------------------------------------------------------------- CLI
def fetch_all(log=print):
    """Unduh emoji katalog yang belum ada (paralel kecil). Mengembalikan (berhasil, gagal)."""
    import concurrent.futures as cf
    todo = [e["code"] for e in EMOJI if not os.path.isfile(os.path.join(EMOJI_DIR, f"{e['code']}.png"))]
    if not todo:
        log("[stiker] semua emoji katalog sudah ada")
        return len(EMOJI), 0
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(fetch_emoji, todo))
    ok = sum(1 for r in res if r)
    log(f"[stiker] unduh {ok}/{len(todo)} emoji")
    return len(EMOJI) - (len(todo) - ok), len(todo) - ok


def contact_sheet(path, px=96):
    """Lembar contoh: semua ikon vektor + maskot (varian x ekspresi) + sebagian emoji, sebagai PNG."""
    names = art.icon_names()
    cols = 10
    rows_i = (len(names) + cols - 1) // cols
    rows_m = len(art.MASCOT_VARIANTS)
    mh = px * 2
    W = cols * (px + 8) + 8
    H = rows_i * (px + 8) + rows_m * (mh + 8) + 3 * (px + 8) + 24
    sheet = Image.new("RGB", (W, H), (236, 238, 244))
    y = 8
    for k, nm in enumerate(names):
        sheet.paste(art.render_icon(nm, px), (8 + (k % cols) * (px + 8), y + (k // cols) * (px + 8)), art.render_icon(nm, px))
    y += rows_i * (px + 8) + 8
    for v in art.MASCOT_VARIANTS:
        for k, ex in enumerate(art.EXPRESSIONS):
            im = art.render_mascot(v, ex, 0 if k % 2 == 0 else 2, 0, art.POSES[k % len(art.POSES)], 0.4, mh)
            sheet.paste(im, (8 + k * (int(mh / 1.6) + 6), y), im)
        y += mh + 8
    for k, e in enumerate(EMOJI[:cols * 3]):
        im = emoji_image(e["code"], px)
        if im is not None:
            sheet.paste(im, (8 + (k % cols) * (px + 8), y + (k // cols) * (px + 8)), im)
    sheet.save(path)
    return path


if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch":
        fetch_all()
    elif cmd == "sheet":
        print(contact_sheet(sys.argv[2] if len(sys.argv) > 2 else "stiker_sheet.png"))
    else:
        print(__doc__)
