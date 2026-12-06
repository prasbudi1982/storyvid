"""Prompt gambar / video / frame animasi per scene (dibuat AI, bahasa Inggris, 9:16).

Dipakai tombol "Buat prompt" di tab Scene (endpoint /api/scene-prompts). TIDAK dipakai untuk latar 2D
(digambar otomatis dari cerita). Satu panggilan AI untuk semua scene; supaya hemat token dan konsisten:

  - AI menulis gaya visual SEKALI (style) + deskripsi tokoh berulang SEKALI (character);
  - tiap scene hanya `base` (subjek, latar, waktu, mood, komposisi), plus
      * frame animasi : `deltas` pendek (hanya yang berubah per frame), jumlahnya mengikuti mode
      * video         : `motion` satu kalimat gerak kamera/objek
  - aplikasi yang menggabungkan menjadi prompt final (base + delta + tokoh + gaya + akhiran tetap);
  - mode lipsync: perubahan mulut diisi aplikasi (0 token); mode sentence: jumlah frame = jumlah kalimat.

Jenis per scene: "image" (gambar diam), "video", "frames" (folder frame animasi).
"""
import os
import re

from . import assets, dialog, film_check, script_formats, story_gen

KINDS = ("image", "video", "frames")
MAX_SCENES = 12
MAX_FRAMES = 8
MAX_CLIPS = 6          # klip per scene (mode film)
DEFAULT_CLIPS = 3
LIPSYNC_DELTAS = (
    "the character's mouth closed, lips together, calm neutral expression",
    "the character's mouth slightly open, speaking",
    "the character's mouth wide open, speaking",
)
LIPSYNC_LABELS = ("diam", "mulut setengah", "mulut lebar")

# Percakapan dua karakter + lipsync: 5 frame. 0 = keduanya diam, 1-2 = slot A bicara, 3-4 = slot B bicara
# (urutan ini dipakai renderer). Slot A = karakter di KIRI gambar, slot B = karakter di KANAN gambar.
LIPSYNC_DIALOG_LABELS = ("semua diam", "{A} setengah", "{A} lebar", "{B} setengah", "{B} lebar")

_SUFFIX_IMAGE = "vertical 9:16, whole subject visible and not cropped, empty lower third for subtitles, no text, no letters, no watermark"
_SUFFIX_FRAMES = ("vertical 9:16, same camera angle, same background and same colors in every frame, whole subject visible and not cropped, "
                  "empty lower third for subtitles, no text, no letters, no watermark")
_SUFFIX_LIPSYNC = ("same image in every frame except the mouth; vertical 9:16, all characters visible with clear faces, natural setting, empty lower third, no text, no watermark")
_SUFFIX_CARD = ("square 4:5 composition, ONE clear main subject centered with the key objects separated and fully visible, "
                "simple uncluttered background, soft even light, no text, no letters, no watermark")      # gambar akan jadi kartu foto di papan 2D
MAX_CARDS = 4          # kartu foto maksimal per scene (sama dengan board2d.MAX_CARDS)


def _card_groups(s):
    """Indeks kalimat per kartu: satu kartu per kalimat (maks 4); kalimat lebih banyak dibagi rata. Rumus sama dengan main._apply_bg_mix."""
    n_sent = max(1, len(s["sents"]))
    n = min(n_sent, MAX_CARDS)
    return [[i for i in range(n_sent) if i * n // n_sent == g] for g in range(n)]


_SUFFIX_TITLE = "vertical 9:16, large calm empty area in the middle for title text, no text, no letters, no watermark"

_KIND_LABEL = {"image": "gambar diam", "video": "video", "frames": "frame animasi"}


def _clean_kind(k):
    k = str(k or "").strip().lower()
    return k if k in KINDS else "image"


def _words(s, n):
    """Potong ke n kata (jaga-jaga bila AI terlalu panjang; hemat token + prompt tetap ringkas)."""
    parts = str(s or "").replace("\n", " ").split()
    return " ".join(parts[:n]).strip(" ,.;")


def _join(*parts):
    return ", ".join(p.strip(" ,.;") for p in parts if p and str(p).strip(" ,.;"))


def _who(spk):
    """Penanda pembicara giliran percakapan -> 'A'/'B' (angka 0/1 dari parser ikut dipetakan)."""
    t = str(spk).strip()
    if t in ("0", "1"):
        return "AB"[int(t)]
    return t.upper() if len(t) <= 1 else (t or "A")      # "a" -> "A"; nama tokoh (mis. Budi) dipertahankan


def _split_turns(turns, n):
    """Bagi giliran bicara berurutan ke n klip (potongan berurutan, selisih paling banyak 1 giliran)."""
    n, total = max(1, n), len(turns)
    return [turns[k * total // n:(k + 1) * total // n] for k in range(n)]


def _say(turns, max_words=40, voice=False, partner=False, alone=False):
    """Kalimat dialog untuk prompt video: siapa bicara apa (kutipan persis dari teks scene, bahasa aslinya)."""
    out, used = [], 0
    for spk, txt in turns:
        words = str(txt).split()
        if used >= max_words or not words:
            continue
        take = words[:max_words - used]
        used += len(take)
        out.append(f'character {_who(spk)} says "{" ".join(take)}"')
    if not out:
        return ""
    if voice:       # shot "see" (vlog): tokoh tidak tampak, suara jadi voice-over
        return "voice-over by " + ", then ".join(out).replace("character ", "", 1) + \
               " (A is not visible, no lip movement, speaking the quoted words as written)"
    if len({_who(spk) for spk, _ in turns if str(_).strip()}) < 2 and partner:     # satu pembicara, ada tokoh lain di scene
        return "speaking to the other character in the scene (not to the camera) with natural lip movements and gestures, " + \
               ", then ".join(out) + " (speaking the quoted words as written)"
    if len({_who(spk) for spk, _ in turns if str(_).strip()}) < 2 and alone:       # sendirian di scene (cerita punya banyak tokoh)
        return "speaking quietly to himself or herself (not to the camera) with natural lip movements, " + \
               ", then ".join(out) + " (speaking the quoted words as written)"
    if len({_who(spk) for spk, _ in turns if str(_).strip()}) < 2:      # satu pembicara: monolog ke kamera
        return "speaking directly to the camera with natural lip movements and gestures, " + ", then ".join(out) + \
               " (speaking the quoted words as written)"
    return "the characters talk to each other in turns with natural lip movements and gestures, " + ", then ".join(out) + \
           " (speaking the quoted words as written)"


_QUOTE_RE = re.compile(r'[\"\u201c]([^\"\u201c\u201d]{2,220})[\"\u201d]')


def _extract_quotes(text):
    """Kutipan ucapan dalam teks scene (termasuk yang diberi 'gumamnya', 'bisiknya', 'batinnya'):
    [{'q', 'frac' (posisi 0-1 dalam teks), 'before', 'after'}]. Dipakai agar ucapan tokoh tidak hilang."""
    text = str(text or "")
    out = []
    for m in _QUOTE_RE.finditer(text):
        q = m.group(1).strip().strip(",;:-").strip()
        if len(q.split()) < 1 or not re.search(r"\w", q):
            continue
        out.append({"q": q, "frac": m.start() / max(1, len(text)),
                    "before": _QUOTE_RE.sub(" . ", text[:m.start()]), "after": text[m.end():m.end() + 45]})
    return out[:8]


def _labels_of(character):
    """Label tokoh dari 'Nama: ciri. Nama2: ciri' -> ['Nama', 'Nama2']."""
    return [m.group(1).strip() for m in _SEG_RE.finditer(str(character or ""))]


def _guess_speaker(qt, labels, default="A"):
    """Tebak siapa yang bicara: nama tokoh di sebutan pembicara tepat setelah kutipan ('kata Ibu'), lalu nama tokoh
    terakhir yang disebut sebelum kutipan, lalu tokoh pertama."""
    if not labels:
        return default
    def find(label, s):
        pat = r"(?<!\w)" + re.escape(label.split()[0].lower()) + r"(?!\w)"
        return [m.start() for m in re.finditer(pat, s.lower())]
    after = re.split(r"[.!?]", qt.get("after", ""))[0]
    if not re.search(r"(?i)\b(kata|ujar|sahut|bisik|ucap|tanya|jawab|gumam|seru|teriak|batin|lirih|berkata|lanjut|timpal)", after):
        after = ""      # tanpa kata kerja ucap, nama setelah kutipan biasanya awal kalimat baru, bukan pembicara
    hits = [(min(find(l, after)), l) for l in labels if find(l, after)]
    if hits:
        return min(hits)[1]
    before = qt.get("before", "")
    segs = [x for x in re.split(r"[.!?]", before) if x.strip()]
    for lead in reversed(segs[-2:]):      # kalimat pengantar kutipan (atau kalimat sebelumnya): pembicara = subjek = nama yang disebut PERTAMA
        first_hit = [(min(find(l, lead)), l) for l in labels if find(l, lead)]
        if first_hit:
            return min(first_hit)[1]
    last = [(max(find(l, before)), l) for l in labels if find(l, before)]
    if last:
        return max(last)[1]
    return labels[0]


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _merge_quotes(parts, quotes, labels, need):
    """Pastikan setiap kutipan di teks scene diucapkan di salah satu shot: yang belum dipakai AI ditambahkan ke shot sesuai
    posisinya dalam teks (maks 3 baris per shot, urutan bicara mengikuti teks). Mengembalikan parts baru."""
    parts = [list(p) for p in (parts or [])]
    while len(parts) < need:
        parts.append([])
    have = " | ".join(_norm(t) for p in parts for _w, t in p)
    for qt in quotes or []:
        key = _norm(" ".join(qt["q"].split()[:6]))
        if key and key in have:
            continue
        k = min(need - 1, int(qt["frac"] * need))
        while k < need and len(parts[k]) >= 3:
            k += 1
        if k >= need:
            continue
        parts[k].append((_who(_guess_speaker(qt, labels)), _words(qt["q"], 24)))
        have += " | " + _norm(qt["q"])
    return parts


_SEG_RE = re.compile(r"([A-Z][\w.\- ]{0,24}):\s*(.*?)(?=(?:\s*[;.]\s*[A-Z][\w.\- ]{0,24}:\s)|$)", re.S)
_AR_RE = re.compile(r"(?i),?\s*(?:vertical\s+)?9:16(?:\s+aspect\s+ratio)?")


def _strip_ar(s):
    """Buang sebutan rasio 9:16 dari gaya/deskripsi (akhiran tetap sudah memuatnya) agar prompt tidak berulang."""
    return re.sub(r"\s{2,}", " ", _AR_RE.sub("", str(s or ""))).strip(" ,.;")


def _char_for(character, labels):
    """Deskripsi tokoh 'Nama: ciri; Nama2: ciri' disaring hanya untuk tokoh yang ada di scene ini; kalimat penutup umum
    (mis. 'Fixed seated positions ...') dibuang karena latar dan posisi sudah ada di deskripsi scene. Format tak dikenali -> utuh."""
    segs = [(m.group(1).strip(), re.split(r"\.\s+(?=[A-Z])", m.group(2))[0].strip(" .;")) for m in _SEG_RE.finditer(str(character or ""))]
    if len(segs) < 2:
        return character
    keys = [dialog.key(x) for x in labels]
    keep = [(n, d) for n, d in segs if any(dialog.key(n) == k or dialog.key(n) in k or k in dialog.key(n) for k in keys)]
    return "; ".join(f"{n}: {d}" for n, d in keep) if keep else character


_SAME_RE = re.compile(r"\s*\(\s*same (?:person|man|woman|character) as [^)]*\)", re.I)


def _match_labels(labels, text):
    """Label tokoh yang namanya (kata pertama) disebut di teks."""
    t = str(text or "").lower()
    out = []
    for l in labels:
        parts = str(l).split()
        if parts and re.search(r"(?<!\w)" + re.escape(parts[0].lower()) + r"(?!\w)", t):
            out.append(l)
    return out


def _valid_cast(labels, raw):
    """Daftar cast dari AI -> label tokoh yang dikenal (urutan mengikuti daftar karakter)."""
    if not isinstance(raw, list):
        return []
    keys = [dialog.key(x) for x in raw if isinstance(x, str) and x.strip()]
    return [l for l in labels if any(dialog.key(l) == k or (len(k) >= 3 and (k in dialog.key(l) or dialog.key(l) in k)) for k in keys)]


_SAME_NAMES_RE = re.compile(r"same (?:person|man|woman|character) as ([^)]+)", re.I)


def _same_groups(character):
    """Kelompok nama yang orangnya sama ('(same person as X)'): [{key, key}, ...]."""
    groups = []
    for m in _SEG_RE.finditer(str(character or "")):
        mm = _SAME_NAMES_RE.search(m.group(2))
        if not mm:
            continue
        ks = {dialog.key(m.group(1))} | {dialog.key(x) for x in re.split(r"\s*(?:,|/|&|\band\b)\s*", mm.group(1)) if x.strip()}
        merged = [g for g in groups if g & ks]
        for g in merged:
            ks |= g
            groups.remove(g)
        groups.append(ks)
    return groups


def _one_per_person(labels, groups, prefer):
    """Bila beberapa label adalah orang yang sama (menyamar), sisakan satu: yang ada di prefer, jika tidak yang pertama."""
    out, dropped = list(labels), set()
    for g in groups:
        inn = [l for l in out if dialog.key(l) in g]
        if len(inn) > 1:
            keep = next((l for l in inn if l in prefer), inn[0])
            dropped |= {l for l in inn if l != keep}
    return [l for l in out if l not in dropped]


def _pick_cast(labels, shot_cast, scene_cast, shot_text, scene_text):
    """Tokoh yang tampil di satu klip: cast shot dari AI + nama yang disebut di aksi/frame/pembicara; bila kosong,
    cast scene dari AI, lalu nama di teks scene, terakhir semua tokoh. Urutan mengikuti daftar karakter."""
    got = set(_valid_cast(labels, shot_cast)) | set(_match_labels(labels, shot_text))
    if not got:
        got = set(_valid_cast(labels, scene_cast)) | set(_match_labels(labels, scene_text))
    return [l for l in labels if l in got] or list(labels)


def _cast_for_clip(character, labels, shot_cast, scene_cast, shot_text, scene_text):
    """_pick_cast + satu orang hanya satu kali (tokoh menyamar: pilih yang disebut AI untuk shot/scene, lalu yang disebut di aksi)."""
    picked = _pick_cast(labels, shot_cast, scene_cast, shot_text, scene_text)
    prefer = (_valid_cast(labels, shot_cast) or _match_labels(labels, shot_text) or _valid_cast(labels, scene_cast))
    return _one_per_person(picked, _same_groups(character), prefer)


def _prompt_char(character, labels):
    """Deskripsi tokoh untuk prompt: hanya tokoh yang tampil; penanda '(same person as X)' dibuang (hanya untuk AI)."""
    return _SAME_RE.sub("", str(_char_for(character, labels) or "")).strip()


def ent_slug(s):
    """Id aset dari nama: huruf kecil, selain a-z0-9 jadi '_' (sama dengan slugify di frontend useEntities)."""
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")[:40]


def char_segments(character):
    """[(nama, ciri)] dari 'Nama: ciri; Nama2: ciri' (penanda '(same person as X)' dibuang)."""
    out = []
    for m in _SEG_RE.finditer(str(character or "")):
        desc = _SAME_RE.sub("", re.split(r"\.\s+(?=[A-Z])", m.group(2))[0]).strip(" .;")
        if m.group(1).strip() and desc:
            out.append((m.group(1).strip(), desc))
    return out


def _ref_chars(character, labels, files=None):
    """Tokoh sebagai RUJUKAN aset (bukan deskripsi berulang): 'Raka (reference image char_raka: ...)'. Hanya tokoh yang tampil.
    Format tokoh tak dikenali -> deskripsi biasa."""
    segs = char_segments(character)
    if not segs:
        return _prompt_char(character, labels)
    keys = [dialog.key(x) for x in labels]
    keep = [n for n, _d in segs if any(dialog.key(n) == k or dialog.key(n) in k or k in dialog.key(n) for k in keys)] or [n for n, _d in segs]
    files = files or {}
    return "; ".join(f"{n} (attached reference image {files.get(dialog.key(n)) or 'char_' + ent_slug(n)}: exactly the same face, hair and outfit)" for n in keep)


_PLACE_NOUNS = (r"office|living room|bedroom|room|mansion|house|hall|ballroom|balcony|garden|hallway|corridor|kitchen|restaurant|cafe|street|"
                r"hospital|school|apartment|villa|lobby|terrace|rooftop|studio|shop|store|park|courtyard|library|ward")
_PLACE_RE = re.compile(r"(?:,\s*|\s+)(?:in|inside|at|within|on)\s+(?:the|a|an)\s+(?:[\w'-]+\s+){0,3}?(?:" + _PLACE_NOUNS + r")\b", re.I)


def _strip_place(text):
    """Buang frasa tempat ('in the office', 'in the luxury living room') dari deskripsi AI; tempat sudah ditentukan gambar aset lokasi."""
    out = _PLACE_RE.sub("", str(text or ""))
    return re.sub(r"\s{2,}", " ", out).replace(" ,", ",").strip(" ,")


def _fix_map(text, scene_text):
    """'map' dalam bahasa Indonesia = map berkas; AI kadang menerjemahkannya jadi 'map' (peta). Ganti jadi 'folder' di luar tanda kutip."""
    low = str(scene_text or "").lower()
    if not re.search(r"(?<!\w)map(?!\w)", low) or re.search(r"(?<!\w)peta(?!\w)", low):
        return text
    segs = str(text).split('"')
    for i in range(0, len(segs), 2):         # segmen genap = di luar kutipan ucapan
        segs[i] = re.sub(r"\bmaps\b", "folders", re.sub(r"\bmap\b", "folder", segs[i], flags=re.I), flags=re.I)
    return '"'.join(segs)


def _lip_slots(turns):
    """Peta slot lipsync -> label pembicara, sama dengan aturan main.py: [A]/[B] tetap di slotnya, nama lain mengisi slot
    kosong menurut urutan muncul. Mengembalikan ({"A": label, "B": label}, [pembicara tanpa slot])."""
    slots, order = {}, []
    for spk, _ in turns or []:
        k = dialog.key(spk)
        if k not in [dialog.key(x) for x in order]:
            order.append(spk)
    for spk in order:
        k = dialog.key(spk)
        if k in ("a", "b"):
            slots[k.upper()] = k.upper()
    extra = []
    for spk in order:
        k = dialog.key(spk)
        if k in ("a", "b"):
            continue
        free = [x for x in ("A", "B") if x not in slots]
        if free:
            slots[free[0]] = str(spk)
        else:
            extra.append(str(spk))
    for x in ("A", "B"):
        slots.setdefault(x, x)
    return slots, extra


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _pos_name(i, n):
    if n == 2:
        return ("left", "right")[i]
    if n == 3:
        return ("left", "center", "right")[i]
    return "far left" if i == 0 else "far right" if i == n - 1 else f"{_ordinal(i + 1)} from left"


def _lip_cast(slots, extra, seats=None):
    """Karakter di gambar, urut kiri -> kanan. Hanya slot A dan B yang mulutnya bergerak; yang lain digambar mulut tertutup.
    seats = urutan duduk TETAP seluruh cerita (urutan muncul pertama di semua scene): tiap tokoh selalu di kursi yang sama
    di semua scene, tidak tergantung siapa bicara lebih dulu. Tanpa seats: urutan A, lainnya, B."""
    people = [(slots["A"], "A")] + [(str(e), None) for e in (extra or [])] + [(slots["B"], "B")]
    sk = [dialog.key(x) for x in (seats or [])]
    if sk and all(dialog.key(l) in sk for l, _ in people):
        people.sort(key=lambda x: sk.index(dialog.key(x[0])))
        n = len(sk)
        return [{"label": l, "slot": sl, "pos": _pos_name(sk.index(dialog.key(l)), n)} for l, sl in people]
    n = len(people)
    return [{"label": l, "slot": sl, "pos": _pos_name(i, n)} for i, (l, sl) in enumerate(people)]


def _ref(c):
    return f"{c['label']} ({c['pos']})"


def _lip_dialog_deltas(slots, extra=(), seats=None):
    cast = _lip_cast(slots, extra, seats)
    ca = next(c for c in cast if c["slot"] == "A")
    cb = next(c for c in cast if c["slot"] == "B")
    others = [c for c in cast if c["slot"] is None]
    names = " and ".join(_ref(c) for c in cast) if len(cast) == 2 else ", ".join(_ref(c) for c in cast[:-1]) + " and " + _ref(cast[-1])
    quiet = (", " + ", ".join(_ref(c) for c in others) + " mouth closed") if others else ""
    return [f"{names} all with mouths closed, calm, listening",
            f"{_ref(ca)} mouth slightly open, speaking; {_ref(cb)} mouth closed{quiet}",
            f"{_ref(ca)} mouth wide open, speaking; {_ref(cb)} mouth closed{quiet}",
            f"{_ref(cb)} mouth slightly open, speaking; {_ref(ca)} mouth closed{quiet}",
            f"{_ref(cb)} mouth wide open, speaking; {_ref(ca)} mouth closed{quiet}"]


def _frame_count(kind, mode, n_sent, dialog_scene=False):
    """Jumlah frame yang dibutuhkan (None = AI yang memilih 2-6 untuk loop fps)."""
    if kind != "frames":
        return 0
    if mode == "lipsync":
        return len(LIPSYNC_DIALOG_LABELS if dialog_scene else LIPSYNC_DELTAS)
    if mode == "sentence":
        return max(1, min(MAX_FRAMES, n_sent))
    return None


_ENT_PREFIX = {"character": "char", "location": "loc", "prop": "prop"}
_ENT_LABEL = {"character": "characters", "location": "locations", "prop": "props"}


def clean_entities(raw):
    """Aset cerita dari frontend -> [{id, type, name, desc, file}] (hanya karakter/lokasi/properti yang punya id dan nama)."""
    out, seen = [], set()
    for e in (raw if isinstance(raw, list) else []):
        if not isinstance(e, dict):
            continue
        et = str(e.get("type") or "").strip().lower()
        eid = str(e.get("id") or "").strip()
        name = " ".join(str(e.get("name") or "").split())[:60]
        if et not in _ENT_PREFIX or not eid or not name or eid in seen:
            continue
        seen.add(eid)
        out.append({"id": eid, "type": et, "name": name, "desc": " ".join(str(e.get("desc") or "").split())[:300],
                    "file": f"{_ENT_PREFIX[et]}_{ent_slug(eid)}"})
    return out[:12]


def _scene_ents(s, ents):
    """Aset yang dipakai scene ini, urut karakter, lokasi, properti."""
    ids = {x.lower() for x in (s.get("ent_ids") or [])}
    order = {"character": 0, "location": 1, "prop": 2}
    return sorted([e for e in ents if e["id"].lower() in ids], key=lambda e: order[e["type"]])


def _ref_note(scene_ents):
    """Satu kalimat rujukan aset scene: identitas dari gambar referensi, bukan dari deskripsi teks."""
    if not scene_ents:
        return ""
    return ("reference images attached for identity, keep exactly the same look and do not redraw them differently: "
            + ", ".join(f"{e['name']} = {e['file']}" for e in scene_ents))


def prepare_scenes(raw_scenes):
    """Rapikan scene dari frontend: teks bersih, kalimat, jenis, mode frame, jumlah frame."""
    out = []
    for sc in (raw_scenes or [])[:MAX_SCENES]:
        if not isinstance(sc, dict):
            continue
        text = assets.clean_markup(str(sc.get("text") or "")).strip()
        if not text:
            continue
        is_dialog = dialog.has_dialog(text)
        turns = None
        if is_dialog:   # penanda [A]/[B] bukan bagian narasi untuk prompt gambar; giliran bicara disimpan untuk prompt video
            parsed = dialog.parse(text)
            turns = [(_who(a), str(b).strip()) for a, b in parsed if str(b).strip()]
            text = dialog.display_text(parsed)
        kind = _clean_kind(sc.get("kind"))
        film = str(sc.get("narration") or "on").strip().lower() in ("off", "false", "0", "no", "mati")
        if film:
            kind = "video"      # mode film: scene berisi beberapa klip video yang nyambung
        mode = str(sc.get("bg_frame_mode") or "fps").strip().lower()
        mode = mode if mode in ("fps", "sentence", "lipsync") else "fps"
        sents = assets.split_into_sentences(text) or [text]
        # Dialog mode film: "ai" (bawaan) = AI menentukan dialog dari alur cerita scene; "off" = tanpa dialog.
        # Teks bertanda [A]/[B] tetap dipakai persis sebagai naskah (kecuali "off").
        film_dialog = str(sc.get("film_dialog") or "ai").strip().lower()
        film_dialog = "off" if film_dialog in ("off", "false", "0", "no", "tanpa") else "ai"
        if film and film_dialog == "off":
            is_dialog, turns = False, None
        ai_dialog = bool(film and film_dialog == "ai" and not is_dialog)
        quotes = _extract_quotes(text) if ai_dialog else []
        vlog = bool(film and str(sc.get("film_style") or "cine").strip().lower() == "vlog")
        # Jumlah klip mode film: film_clips = angka (manual) atau "auto"/kosong/0 -> otomatis dari teks scene
        # (1 klip per 2 kalimat, dibulatkan ke atas, batas 1..MAX_CLIPS).
        _fc = sc.get("film_clips")
        if isinstance(_fc, str) and _fc.strip().lower() in ("", "auto", "otomatis"):
            _fc = 0
        try:
            _fc = int(_fc or 0)
        except (TypeError, ValueError):
            _fc = 0
        n_clips = max(1, min(MAX_CLIPS, _fc if _fc > 0 else -(-len(sents) // 2)))
        out.append({
            "text": text, "sents": sents, "title": str(sc.get("title") or "").replace("**", "").strip(),
            "kind": kind, "mode": mode if kind == "frames" else None, "dialog": is_dialog,
            "n_frames": _frame_count(kind, mode, len(sents), is_dialog),
            "film": film, "n_clips": n_clips if film else 0, "turns": turns, "ai_dialog": ai_dialog, "quotes": quotes, "vlog": vlog,
            "ent_ids": [str(x).strip() for x in (sc.get("entities") if isinstance(sc.get("entities"), list) else []) if str(x).strip()][:8],
        })
        if is_dialog and turns:
            out[-1]["slots"], out[-1]["extra"] = _lip_slots(turns)
    seats, seen = [], set()      # urutan duduk tetap seluruh cerita
    for sc_ in out:
        for spk, _t in sc_.get("turns") or []:
            if dialog.key(spk) not in seen:
                seen.add(dialog.key(spk))
                seats.append(str(spk))
    for sc_ in out:
        if sc_.get("dialog") and sc_.get("turns"):
            sc_["seats"] = seats
    return out


def build_ai_prompt(theme, intro_text, scenes, style_hint="", character_hint="", photo_card=False, script_format="", ents=None):
    ents = ents or []
    lead = script_formats.visual_lead(script_format) if script_format else "character"      # product = subjek tetap berupa produk (iklan, review)
    product_mode = lead == "product"        # iklan / review: tiap scene menampilkan produknya, bukan tokoh
    thing_cards = lead != "character"       # produk / subjek (edukasi, fakta, berita, ...): kartu menampilkan bendanya, bukan tokoh
    lines = []
    for i, s in enumerate(scenes, 1):
        head = f"Scene {i} [{s['kind']}"
        if s["kind"] == "frames":
            nf = s["n_frames"]
            if s["mode"] == "lipsync":
                head += ", lipsync: frames differ only by mouth -> no deltas"
                if not s.get("dialog"):
                    head += "; ONE main character/subject with a large, clearly visible face, facing the viewer (describe it in base)"
                if s.get("dialog"):
                    cast = _lip_cast(s.get("slots") or {"A": "A", "B": "B"}, s.get("extra"), s.get("seats"))
                    head += (f"; DIALOG LIPSYNC: exactly {len(cast)} characters in every frame, left to right: "
                             + ", ".join(c["label"] for c in cast)
                             + ". FIRST infer the setting from the narration/theme (podcast or interview = seated at a table with microphones in a studio; "
                               "meal = around a table; classroom, office, etc.) and place them NATURALLY in that setting, NOT standing in a row. "
                               "Faces large and clear so mouths are visible; same fixed seats/positions in every frame; "
                               "base must describe the setting, the furniture/props and where each character sits")
            elif s["mode"] == "sentence":
                head += f", one frame per sentence: {nf} deltas"
            else:
                head += ", looping motion: 2-6 deltas"
        if s.get("film") and s.get("dialog"):
            head += ("; DIALOG: the characters (A, B and any others in the scene description) talk to each other, "
                     "all speaking characters fully visible in the same frame (describe them all in base, one speaking at a time)")
        if s.get("ai_dialog"):
            head += ("; DIALOG BY AI: read the story of this scene; if characters in it would talk to each other, write short spoken lines "
                     "for them in the shots (same language as the scene description); quoted words in the text are always spoken lines "
                     "(even muttered or whispered); when two characters are in the scene let the other one answer or react with a short line when it fits; "
                     "if nobody would speak, write none")
        if s.get("vlog"):
            head += ("; VLOG style: handheld/selfie, natural daylight. A talks alone to the camera or explains what he sees; "
                     "each shot has type \"talk\" (A visible, speaking to camera) or \"see\" (A NOT visible: camera shows the object/place A talks about, A is voice-over); "
                     "alternate as the story needs")
        if s.get("film"):
            head += (f", FILM scene: exactly {s['n_clips']} consecutive shots that play back to back as ONE continuous scene "
                     "(no narration; the picture alone tells the story)")
        card_scene = bool(photo_card and s["kind"] == "image" and not s.get("film"))
        if card_scene:
            head += f", CARD scene: exactly {len(_card_groups(s))} cards"
        head += "]"
        label = "\n  scene description: " if s.get("film") else "\n  narration: "
        body = " ".join(s["sents"])
        if s.get("film") and s.get("dialog") and s.get("turns"):
            label = "\n  dialogue by shot (each shot must show its lines being spoken): "
            body = " || ".join(
                f"shot {k}: " + (" / ".join(f"{a}: {t}" for a, t in part) if part else "(no lines; characters react silently)")
                for k, part in enumerate(_split_turns(s["turns"], s["n_clips"]), 1))
        _lim = 1100 if s.get("film") and (s.get("dialog") or s.get("ai_dialog")) else 600
        if len(body) > _lim:
            body = body[:_lim] + "..."
        qline = ""
        if s.get("ai_dialog") and s.get("quotes"):
            qline = ("\n  spoken lines found in the text, in story order (EVERY one must be spoken by the right character in the shot where it happens, "
                     "even if the text says muttered/whispered/thought; use the words exactly): "
                     + " ; ".join('"' + q["q"] + '"' for q in s["quotes"]))
        cline = ""
        if card_scene:
            cline = (("\n  cards (each card = ONE image, shown as numbered cards in this order; one consistent art style; each card shows ONLY the product, object or subject of its own "
                      "sentence(s); no people unless the sentence itself is about a person): ") if thing_cards else
                     ("\n  cards (each card = ONE image, shown as numbered storyboard cards in this order; the SAME people, place, light and style in every card; "
                      "each card shows ONLY the moment of its own sentence(s)): ")) \
                    + " | ".join(f"card {g}: " + " ".join(s["sents"][i] for i in grp) for g, grp in enumerate(_card_groups(s), 1))
        _se = _scene_ents(s, ents)
        aline = ("\n  assets in this scene (reference images are attached): " + ", ".join(f"{e['name']} ({e['type']}, id {e['id']})" for e in _se)) if _se else ""
        _sl_ = [e for e in _se if e["type"] == "location"]
        _sc_ = [e for e in _se if e["type"] == "character"]
        if _sl_:
            aline += (f"\n  PLACE = location asset {_sl_[0]['name']} (loc id {_sl_[0]['id']}): its image is attached, so \"base\" and \"title\" must NOT name or describe the place "
                      "(no office/room/mansion/hall/interior words, no furniture, no architecture); write only what the people do, their pose, camera angle and mood, and put time/light in \"light\"")
        if _sc_:
            aline += "\n  PEOPLE in this scene (only these may appear): " + ", ".join(e["name"] for e in _sc_)
        lines.append(head + label + body + qline + cline + aline + (f"\n  title: {s['title']}" if s["title"] else ""))
    need_title = any(s["title"] for s in scenes)
    any_script = any(s.get("dialog") and s.get("film") for s in scenes)      # naskah [A]/[B], khusus scene mode film
    any_ai_dialog = any(s.get("ai_dialog") for s in scenes)                     # dialog ditentukan AI, khusus scene mode film
    any_lip_dialog = any(s.get("dialog") and s.get("kind") == "frames" and s.get("mode") == "lipsync" for s in scenes)
    any_dialog = any_script or any_ai_dialog or any_lip_dialog
    any_film = any(s.get("film") for s in scenes)
    any_card = any(photo_card and s["kind"] == "image" and not s.get("film") for s in scenes)
    # scene gambar / video / frame biasa (bukan film, bukan kartu) pada format berpusat tokoh: lokasi tetap + penyambung antar scene
    plain_flow = lead == "character" and any(not s.get("film") and not (photo_card and s["kind"] == "image") for s in scenes)
    use_bible = any_film or (any_card and not thing_cards)        # tokoh + lokasi tetap antar klip film / antar kartu foto (bukan untuk kartu produk)
    char_words = max([60] + [24 * (2 + len(s.get("extra") or [])) for s in scenes if s.get("dialog") and s.get("kind") == "frames" and s.get("mode") == "lipsync"])
    schema = ['"style": "global visual style for ALL images: medium, palette, lighting, mood. English, max 25 words"',
              ('"character": "recurring character/subject look (age, clothes, colors) so every image matches; English, max 25 words; empty string if no recurring character"'
               if not any_dialog else
               '"character": "recurring look of ALL speaking characters so every image matches; English, each labeled with the same label used in the dialogue (A, B or the name), e.g. \'A: ... B: ...\' (age, clothes, colors)' + (', fixed left-to-right positions as stated in the scene' if any_lip_dialog else '') + ', max ' + str(char_words) + ' words"')]
    if use_bible:
        char_words = max(char_words, 150)
        schema[1] = ('"character": "every person who appears, ONE entry per person, format \'Name: ...; Name2: ...\' with the names used in the story and no other colons; '
                     'each entry max 30 words: age, FACE (shape, skin tone), HAIR, build, clothes and key props, so the same face can be drawn in every clip or card. '
                     'If the story or the theme shows that two names or looks are the SAME person (disguise, undercover, alias; check the theme), keep one entry per name used in the story, '
                     'give both entries the IDENTICAL age, face, hair and build, change only clothes and accessories, and end each entry with \'(same person as OtherName)\'; '
                     'max ' + str(char_words) + ' words in total"')
        schema.append('"locations": [{"id": "short_lowercase_id", "desc": "English, max 22 words: architecture, materials, colors, furniture and props of this place, no people, no time of day"}] '
                      '(FILM and CARD scenes only: one entry per distinct place in the story; a place that returns in later scenes is ONE entry so it looks identical every time)')
    elif plain_flow:
        schema.append('"locations": [{"id": "short_lowercase_id", "desc": "English, max 22 words: architecture, materials, colors, furniture and props of this place, no people, no time of day"}] '
                      '(one entry per distinct place in the story; a place that returns in later scenes is ONE entry so it looks identical every time)')
    if (intro_text or "").strip():
        schema.append('"intro": "opening title background image prompt, English, max 25 words, no text in image"')
    if product_mode:
        schema[1] = ('"character": "shared visual identity of the product line so all products look like one brand: packaging style, colors, materials, props; English, max 25 words; '
                     'NO people; empty string if the products are unrelated; no brand text or logo letters"')
    _char_flag = ('"product": "English, max 30 words: the exact product(s) THIS scene is about, true to their physical look (type, shape, color, packaging, contents), taken from the '
                  'narration and the scene title; different scenes about different products get different descriptions; empty string for a scene that shows only the problem"' if product_mode
                  else '"char": true if the recurring character appears in this scene, else false')
    scene_fields = ['"i": scene number',
                    '"base": "English, max 35 words: subject, setting, time/weather, mood, composition. Do NOT repeat the global style"',
                    _char_flag]
    if need_title:
        scene_fields.append('"title": "only for scenes that have a title: English, max 20 words, background image for that title card"')
    if use_bible:
        scene_fields.insert(2, '"loc": "only for FILM and CARD scenes: id of this scene\'s place from the locations list (the same id whenever the story returns to the same place)"')
        scene_fields.insert(3, '"light": "only for FILM and CARD scenes: time of day, weather and light of THIS scene only, English, max 8 words"')
        scene_fields.insert(4, '"place": "only for FILM and CARD scenes whose place is NOT in locations: English, max 18 words, the location/time/weather/light ONLY, no character and no action"')
        scene_fields.insert(5, '"cast": ["only for FILM and CARD scenes: names of the characters visible anywhere in this scene, exactly as in the character field"]')
    elif plain_flow:
        scene_fields[1] = ('"base": "English, max 35 words: subject, action, mood, composition. When "loc" is given do NOT describe the place again '
                           '(only what happens in it). Do NOT repeat the global style"')
        scene_fields.insert(2, '"loc": "id of this scene\'s place from the locations list (the same id whenever the story returns to the same place)"')
        scene_fields.insert(3, '"light": "time of day, weather and light of THIS scene only, English, max 8 words"')
    if any_card:
        scene_fields.append('"cards": [{"product": "English, max 30 words: the product, object or subject this card shows, true to its look (from its own sentence)", "shot": "English, max 30 words: composition and angle for THIS card only, one clear main subject centered, no people, no text"}] (only for CARD scenes: exactly the requested number of cards, in order, each card the product or aspect of its own sentence)' if thing_cards else '"cards": [{"cast": ["names of the characters visible in this card, exactly as in the character field, max 3"], '
                            '"shot": "English, max 30 words: composition, subject and visible action of THIS card only; one clear main subject, key objects separated and fully visible, '
                            'no text"}] (only for CARD scenes: exactly the requested number of cards, in story order, each card a different moment of the same place)')
    scene_fields.append('"deltas": ["only for [frames] scenes with deltas: English, max 12 words each, the pose, expression and position in THAT frame, '
                        'a small step on from the previous frame (frame 1 = a small step from base) so the frames play as one continuous motion; '
                        'describe ONLY what changes versus the previous frame (pose, expression, position of limbs/objects); NEVER change camera angle, background, light, colors or outfit"]')
    scene_fields.append('"motion": "only for [video] scenes that are NOT FILM scenes: English, max 20 words, camera/subject movement, smooth"')
    if plain_flow:
        scene_fields.append('"carry": "English, max 14 words: the state at the END of this scene (where the character is, what they hold or do, the light, the key prop) '
                            'so the next scene can start from it; omit for FILM and CARD scenes"')
        scene_fields.append('"cont": true if this scene continues directly from the previous scene (same place, same moment or shortly after), else false; when true, base MUST start from the previous scene\'s carry state (same character position, same place, same light) and only add what happens next')
    if any(s.get("film") for s in scenes):
        scene_fields.append(
            '"shots": [{"action": "only for FILM scenes, one object per shot, exactly the requested count, in story order: English, max 30 words, '
            'what visibly happens in this shot (action + camera move), must match the start field of this shot. Every shot after the first MUST start exactly where the previous shot ended '
            '(same place, same character, same pose and position, same light); no cuts inside a shot; each shot is about 8-10 seconds'
            + ('. For DIALOG scenes the action must show the characters talking in turns exactly as in that shot\'s dialogue (who speaks, gestures, the listeners reacting)' if any_dialog else '') + '", '
            + ('"type": "talk or see (VLOG scenes only)", ' if any(s.get("vlog") for s in scenes) else '') + '"cast": ["names of the characters visible in this shot, exactly as in the character field, max 3"], "start": "English, max 12 words: the exact FIRST frame of this shot (character pose/position, camera framing), still pose only, no movement; for shot 2+ identical to the previous shot\'s end (except see-type shots: start on the object itself)", '
            '"end": "English, max 12 words: the exact final frame of this shot (character pose/position, camera framing); unless the shot is see-type, the character\'s face must be large, clearly visible and facing the camera"'
            + (', "say": [{"who": "character label, same as in character field", "line": "spoken line, max 20 words, same language as the scene description"}]'
               ' (only for scenes marked DIALOG BY AI; 0-3 lines per shot in speaking order; the action must show them speaking; empty list if nobody speaks in this shot)' if any_ai_dialog else '')
            + '}]')
    return (
        "You write prompts for AI image/video generators for a vertical (9:16) narrated short video.\n"
        "Rules: output ONLY valid JSON, English prompts, concise, concrete, visual (no abstract words), "
        "no text/letters in images, no real people or brand names, keep the same "
        + ("product look" if lead == "product" else "character") + " and art direction across all scenes, "
        "whole body of people/animals fully visible"
        + (" (except dialogue scenes: natural seated or upper-body framing with clear faces)" if any_lip_dialog else "")
        + ", keep composition simple.\n"
        "Omit fields that do not apply to a scene (do not output empty ones).\n"
        + ("FILM/CARD continuity rules: (1) the whole film is ONE story: every person keeps the same face, hair, age and outfit in every scene unless the story visibly changes it; "
           "a disguised person or one who goes by two names is still ONE person with ONE face; (2) call a person by exactly one name in the action/start/end fields, "
           "never by two names and never just 'the man'; (3) a place that appears again later reuses the same locations entry and loc id, only the light changes; "
           "(4) cast lists ONLY people actually visible, at most 3 per shot, never people the text does not mention; "
           "(5) the first shot of a scene shows clearly who is where, and continues logically from the end of the previous scene when the place is the same; "
           "(6) recurring props (name tag, folder, flash drive, cleaning cart) look identical every time; "
           "(7) Indonesian 'map' means a paper document folder: write 'folder', never 'map'; "
           "(8) CARD scenes: the cards of one scene tell ONE continuous story in order, same people and same place in every card, only the moment and the camera angle change.\n" if use_bible else "")
        + "\n"
        + script_formats.visual_block(script_format) + "\n"
        + ("Subject = the PRODUCT of each scene. Field \"product\" gives, per scene, the exact product(s) that scene is about (a video about several products shows a different product in each scene); "
           "\"character\" is only the shared look of the product line. NEVER invent a recurring person or character; no people unless the narration describes someone using the product, and then only partly (hands, upper body).\n" if lead == "product" else "")
        + ("No fixed subject: leave \"character\" empty and \"char\" false unless a person truly recurs through the narration; each image shows what its own scene is about.\n" if lead == "subject" else "")
        + "\n"
        f"Video theme: {theme or '-'}\n"
        + (f"Opening text: {intro_text}\n" if (intro_text or "").strip() else "")
        + (f"Required global visual style (the \"style\" field MUST express this): {style_hint}\n" if style_hint else "")
        + (f"Required recurring character look, already used in earlier episodes (the \"character\" field MUST keep exactly this look; set \"char\" true for every scene where this character appears): {character_hint}\n" if character_hint else "")
        + (("Story assets with attached reference images (their look is FIXED by the images): "
            + "; ".join(f"{_ENT_LABEL[k]}: " + ", ".join(f"{e['name']} (id {e['id']})" for e in ents if e["type"] == k)
                        for k in ("character", "location", "prop") if any(e["type"] == k for e in ents))
            + ". NEVER describe their appearance (face, hair, clothes, architecture, colors, shape, material) in any field, "
              "and NEVER name or re-describe a place that has a location asset (no 'in the office', 'in the living room', 'luxury bedroom'); "
              "never show a character that is not listed under the assets of that scene; "
              "refer to characters and props by name, and write only action, composition, camera, light and mood. "
              "For a place that is a location asset use its id as \"loc\" (and in the locations list), without inventing a new id or description. "
              "Title and background prompts must not repeat these descriptions either.\n") if ents else "")
        + "\n" + "\n".join(lines) + "\n\n"
        "JSON schema:\n{\n  " + ",\n  ".join(schema) + ",\n  \"scenes\": [ {" + ", ".join(scene_fields) + "} ]\n}\n")


def _fix_deltas(deltas, need):
    """Samakan jumlah delta dengan kebutuhan (need None = bebas 2-6)."""
    ds = [_words(d, 14) for d in (deltas if isinstance(deltas, list) else []) if str(d or "").strip()]
    if need is None:
        ds = ds[:6]
        while len(ds) < 2:
            ds.append(ds[-1] if ds else "slight movement")
        return ds
    ds = ds[:need]
    while len(ds) < need:
        ds.append(ds[-1] if ds else "slight change of pose")
    return ds


def compose(scenes, ai, intro_text="", style_hint="", character_hint="", photo_card=False, script_format="", use_refs=True, ents=None):
    ents = ents or []
    """Gabungkan jawaban AI + aturan tetap menjadi daftar prompt final per scene. Mengembalikan (hasil, peringatan).
    use_refs: tokoh dan lokasi di prompt scene ditulis sebagai rujukan gambar aset (char_/loc_), bukan deskripsi berulang;
    deskripsi lengkapnya hanya ada di prompt aset (hasil["entities"])."""
    warnings = []
    style = _words(style_hint, 45) if style_hint else _words(ai.get("style"), 30)   # gaya preset pengguna menang atas pilihan AI
    has_dialog = any((x.get("film") and (x.get("dialog") or x.get("ai_dialog")))
                     or (x.get("dialog") and x.get("kind") == "frames" and x.get("mode") == "lipsync") for x in scenes)   # film atau lipsync percakapan
    _maxc = max([65] + [26 * (2 + len(x.get("extra") or [])) for x in scenes if x.get("dialog") and x.get("kind") == "frames" and x.get("mode") == "lipsync"])
    product_mode = script_formats.visual_lead(script_format) == "product"
    thing_cards = script_formats.visual_lead(script_format) != "character"
    char_lead = (script_formats.visual_lead(script_format) if script_format else "character") == "character"      # sama dengan `lead` di build_ai_prompt
    any_film = any(x.get("film") for x in scenes) or (not thing_cards and any(photo_card and x["kind"] == "image" for x in scenes))
    if any_film:
        _maxc = max(_maxc, 150)
    character = _words(character_hint, 150 if any_film else 45) if character_hint else _words(ai.get("character"), _maxc if (has_dialog or any_film) else 30)   # tokoh episode sebelumnya dikunci

    by_i = {}
    for pos, it in enumerate([x for x in (ai.get("scenes") or []) if isinstance(x, dict)]):
        try:
            by_i[int(it.get("i"))] = it
        except (TypeError, ValueError):
            by_i.setdefault(pos + 1, it)      # tanpa nomor: pakai urutan
    locs = {}
    for x in (ai.get("locations") if isinstance(ai.get("locations"), list) else []):
        if isinstance(x, dict) and str(x.get("id") or "").strip() and _words(x.get("desc"), 26):
            locs[str(x["id"]).strip().lower()] = _words(x.get("desc"), 26)
    ent_loc_ids = set()      # lokasi dari aset cerita: ditulis sebagai rujukan gambar, deskripsinya tidak diulang
    for e in ents:
        if e["type"] == "location":
            locs.setdefault(e["id"].lower(), _words(e["desc"], 26) or _words(e["name"], 6))
            ent_loc_ids.add(e["id"].lower())
    # Mode rujukan aset: tokoh/lokasi di prompt scene = nama file aset (char_/loc_), deskripsi lengkap hanya di prompt aset
    refs_on = bool(use_refs) and char_lead and not product_mode and bool(char_segments(character))
    _files = {dialog.key(e["name"]): e["file"] for e in ents if e["type"] == "character"}      # nama tokoh -> nama file aset (char_luhan), bukan char_lu_han
    _pc = (lambda c, l: _ref_chars(c, l, _files)) if refs_on else _prompt_char
    _cf = (lambda c, l: _ref_chars(c, l, _files)) if refs_on else _char_for

    def _loc_desc(lid, light=""):
        lid = str(lid or "").strip().lower()
        if lid in locs:
            return _join(f"same location as attached reference image loc_{ent_slug(lid)}" if (refs_on or lid in ent_loc_ids) else locs[lid], light)
        return light
    res_scenes = []
    prev_carry = ""; prev_ref = ""       # kondisi akhir scene sebelumnya (field "carry" AI, atau frame terakhir), dipakai scene lanjutan
    for n, s in enumerate(scenes, 1):
        it = dict(by_i.get(n) or {})
        s_ents = _scene_ents(s, ents)
        _sl = [e["id"].lower() for e in s_ents if e["type"] == "location"]
        if _sl and str(it.get("loc") or "").strip().lower() not in ent_loc_ids:
            it["loc"] = _sl[0]       # scene yang punya aset lokasi memakai lokasi itu
        base = _words(it.get("base"), 45)
        _loc_ents = [e for e in s_ents if e["type"] == "location"]
        _chr_ents = [e for e in s_ents if e["type"] == "character"]
        if _loc_ents:
            base = _strip_place(base)      # tempat sudah ada di gambar aset lokasi: jangan didefinisikan lagi di prompt
        if not base:
            base = _words(s["sents"][0], 25)
            if not s.get("film") and not (photo_card and s["kind"] == "image"):        # scene film/kartu memakai place/loc, bukan base
                warnings.append(f"Scene {n}: AI tidak memberi deskripsi, memakai kalimat pertama narasi.")
        with_char = (_pc(character, _labels_of(character)) if refs_on else character) if it.get("char") is not False else ""
        if _chr_ents and not product_mode:      # tokoh scene = aset karakter yang dipilih untuk scene ini (bukan semua tokoh cerita)
            with_char = ("; ".join(f"{e['name']} (attached reference image {e['file']}: exactly the same face, hair and outfit)" for e in _chr_ents)
                         if it.get("char") is not False else "")
        prod_s = _words(it.get("product"), 34) if product_mode else ""
        if product_mode:          # iklan / review: produk scene ini (+ identitas lini produk), bukan tokoh
            with_char = _join(prod_s, character) if prod_s else ""
            if not prod_s and n > 1:
                warnings.append(f"Scene {n}: AI tidak menyebut produk, gambar mengikuti deskripsi scene saja (cek manual).")
        if s.get("film"):         # validasi: teks scene film harus berupa adegan yang bisa difilmkan
            _fc = film_check.check_scene(s.get("text"), vlog=bool(s.get("vlog")))
            if _fc["level"] != film_check.OK:
                warnings.append(f"Scene {n} (mode film): teks kurang cocok untuk film ({_fc['score']}/100). " + " ".join(_fc["reasons"][:2]) +
                                (" Saran: " + _fc["tips"][0] if _fc["tips"] else ""))
        items = []
        kind = s["kind"]
        # scene biasa (bukan film/kartu): pakai lokasi + cahaya dari daftar locations dan sambung dari akhir scene sebelumnya,
        # supaya gambar/video/frame antar scene berkesinambungan (sebelumnya field loc/light/carry/cont diminta ke AI tapi tidak dipakai)
        place_p, cont_p, end_p, ref_in = "", "", "", ""
        if not s.get("film") and not (photo_card and kind == "image"):
            _lp = locs.get(str(it.get("loc") or "").strip().lower())
            _lt = _words(it.get("light"), 10)
            place_p = _loc_desc(it.get("loc"), _lt) if _lp else _lt
            end_p = _words(it.get("carry"), 16)
            if it.get("cont") is True and prev_carry:
                cont_p = "continues directly from the previous scene, same place, same light, same character, opening state: " + prev_carry
                ref_in = prev_ref      # gambar terakhir scene sebelumnya dipakai sebagai referensi otomatis (bila sudah dibuat)
            prev_carry = end_p
        prev_ref = ""                  # diisi lagi di bawah bila scene ini menghasilkan gambar bernama (gambar diam / video / frame)
        if kind == "image" and photo_card and not s.get("film") and thing_cards:
            # gabung 2D, iklan / review: tiap kartu menampilkan produk kalimatnya; tanpa tokoh, lokasi, dan cast
            ai_cards = [c for c in (it.get("cards") if isinstance(it.get("cards"), list) else []) if isinstance(c, dict)]
            for g, grp in enumerate(_card_groups(s), 1):
                c = ai_cards[g - 1] if g - 1 < len(ai_cards) else {}
                sent_txt = " ".join(s["sents"][i] for i in grp)
                shot = _words(c.get("shot"), 34) or base or _words(sent_txt, 30)
                prod_c = _words(c.get("product"), 34) or prod_s
                if not _words(c.get("shot"), 34):
                    warnings.append(f"Scene {n} kartu {g}: AI tidak memberi deskripsi, memakai deskripsi scene.")
                items.append({"label": f"Gambar kartu {g} (kalimat {grp[0] + 1})", "file": f"bg_scene_{n}_s{g}",
                              "prompt": _join(prod_c, shot, character, _strip_ar(style), _SUFFIX_CARD)})
        elif kind == "image" and photo_card and not s.get("film"):
            # gabung 2D: SATU kartu per kalimat (maks 4), semua kartu satu scene memakai tokoh, lokasi, dan gaya yang sama
            _loc = locs.get(str(it.get("loc") or "").strip().lower())
            place_c = _loc_desc(it.get("loc"), _words(it.get("light"), 10)) if _loc else (_words(it.get("place"), 22) or base)
            ai_cards = [c for c in (it.get("cards") if isinstance(it.get("cards"), list) else []) if isinstance(c, dict)]
            labs_c = _labels_of(character)
            for g, grp in enumerate(_card_groups(s), 1):
                c = ai_cards[g - 1] if g - 1 < len(ai_cards) else {}
                sent_txt = " ".join(s["sents"][i] for i in grp)
                shot = _words(c.get("shot"), 34)
                if not shot:
                    shot = _words(sent_txt, 30)
                    warnings.append(f"Scene {n} kartu {g}: AI tidak memberi deskripsi, memakai kalimat narasi.")
                cast = _cast_for_clip(character, labs_c, c.get("cast"), it.get("cast"), shot, sent_txt)
                items.append({"label": f"Gambar kartu {g} (kalimat {grp[0] + 1})", "file": f"bg_scene_{n}_s{g}",
                              "prompt": _fix_map(_join(place_c, shot, _pc(character, cast), _strip_ar(style), _SUFFIX_CARD), s["text"])})
        elif kind == "image":
            items.append({"label": "Gambar scene", "file": f"bg_scene_{n}",
                          "prompt": _join(base, place_p, cont_p, with_char, style, _SUFFIX_IMAGE),
                          **({"ref_file": ref_in} if ref_in else {})})
            prev_ref = f"bg_scene_{n}"
        elif kind == "video" and s.get("film"):
            raw = [x for x in (it.get("shots") if isinstance(it.get("shots"), list) else []) if isinstance(x, dict)]
            shots = [(_words(x.get("action"), 34), _words(x.get("end"), 14), _words(x.get("start"), 14),
                      "see" if (s.get("vlog") and str(x.get("type")).strip().lower() == "see") else "talk", x.get("cast")) for x in raw if _words(x.get("action"), 34)]
            _loc = locs.get(str(it.get("loc") or "").strip().lower())
            if _loc:      # lokasi yang sama di scene berbeda memakai deskripsi yang sama, hanya cahaya/waktu yang berubah
                place = _loc_desc(it.get("loc"), _words(it.get("light"), 10))
            else:
                place = _words(it.get("place"), 22)
                if not place:
                    place = base
                    warnings.append(f"Scene {n}: AI tidak memberi lokasi, memakai kalimat pertama cerita (cek manual).")
            need = s["n_clips"]
            if len(shots) < need:
                warnings.append(f"Scene {n}: AI hanya memberi {len(shots)} dari {need} shot; sisanya diisi lanjutan umum, edit manual bila perlu.")
            shots = shots[:need]
            while len(shots) < need:
                shots.append(("the action continues naturally and smoothly from the previous shot", "", "", "talk", None))
            prev_end = ""
            parts = _split_turns(s["turns"], need) if (s.get("dialog") and s.get("turns")) else None   # dialog hanya di mode film
            if s.get("ai_dialog"):      # dialog tulisan AI: tiap shot membawa baris bicaranya sendiri
                parts = []
                for sh in [x for x in raw if _words(x.get("action"), 34)][:need]:     # sejajar dengan daftar shots
                    lines = sh.get("say") if isinstance(sh.get("say"), list) else []
                    parts.append([(_who(x.get("who") or "A"), _words(x.get("line"), 24)) for x in lines
                                  if isinstance(x, dict) and _words(x.get("line"), 24)][:3])
                parts += [[] for _ in range(need - len(parts))]
                if s.get("quotes"):      # kutipan di teks scene yang terlewat AI ditambahkan ke shot yang sesuai
                    parts = _merge_quotes(parts, s["quotes"], _labels_of(character), need)
                if not any(parts):
                    warnings.append(f"Scene {n}: AI tidak membuat dialog (tidak ada tokoh yang bicara menurut ceritanya).")
            for k, (action, end, start, typ, scast) in enumerate(shots, 1):
                see = typ == "see"      # vlog: kamera menyorot objek, tokoh tidak tampak
                wc = "" if see else with_char
                _labs = _labels_of(character)
                _here = [l for l in _labs if _guess_speaker({"before": s["text"], "after": ""}, [l], "") and
                         re.search(r"(?<!\w)" + re.escape(l.split()[0].lower()) + r"(?!\w)", s["text"].lower())]
                say = _say(parts[k - 1], voice=see, partner=len(_here) >= 2, alone=len(_labs) >= 2 and len(_here) < 2) if parts else ""
                if parts and not say and not s.get("ai_dialog"):
                    say = "the characters stay in frame and react silently, no speech"
                first = prev_end if (k > 1 and prev_end and not see) else start      # pose awal klip = akhir klip sebelumnya
                # hanya tokoh yang tampil di klip ini yang dideskripsikan (cast AI + nama di aksi/frame/pembicara)
                _speakers = " ".join(str(_who(sp)) for sp, _t in (parts[k - 1] if parts else []))
                wc = "" if see else _pc(character, _cast_for_clip(character, _labs, scast, it.get("cast"), " ".join([action, start, end, first, _speakers]), s["text"]))
                cont = ("continues directly from the last frame of the previous clip, same place, same light" + ("" if see else ", same character with the exact same face and appearance")
                        + (f" (last frame: {prev_end})" if (prev_end and not see) else "")) if k > 1 else ""
                tail = ("vertical 9:16, handheld smartphone vlog look, natural light, " if s.get("vlog") else "vertical 9:16, ") + \
                       "smooth continuous motion, no cuts, no text, no watermark"
                f = f"bg_scene_{n}_k{k}"
                if k == 1:
                    # gambar awal = foto diam: latar + pose awal saja (tanpa gerak kamera/aksi)
                    items.append({"label": "Gambar awal klip 1 (image-to-video)", "file": f,
                                  "prompt": _join(place, first or base, wc, style, _SUFFIX_IMAGE)})
                    items.append({"label": "Gerak klip 1 (untuk image-to-video)", "file": f + ".mp4",
                                  "prompt": _join(action, say, "smooth motion, no cuts, no text")})
                else:
                    items.append({"label": f"Gerak klip {k} (lanjut dari frame akhir klip {k - 1}, image-to-video)", "file": f + ".mp4",
                                  "prompt": _join(cont, action, say, "same location and lighting, smooth motion, no cuts, no text")})
                # text-to-video berdiri sendiri: tanpa rujukan "shot sebelumnya"
                items.append({"label": f"Prompt video klip {k} lengkap (text-to-video, berdiri sendiri)", "file": f + ".mp4",
                              "prompt": _join(wc, place, ("opening frame: " + first) if first else "", action, say, style, tail)})
                prev_end = end or prev_end
            for _it in items:
                _it["prompt"] = _fix_map(_it["prompt"], s["text"])
        elif kind == "video":
            motion = _words(it.get("motion"), 26) or "slow gentle camera push-in, subtle natural movement"
            items.append({"label": "Gambar awal (image-to-video)", "file": f"bg_scene_{n}",
                          "prompt": _join(base, place_p, cont_p, with_char, style, _SUFFIX_IMAGE),
                          **({"ref_file": ref_in} if ref_in else {})})
            prev_ref = f"bg_scene_{n}"
            items.append({"label": "Gerak (untuk image-to-video)", "file": f"bg_scene_{n}.mp4",
                          "prompt": _join(motion, ("ending on: " + end_p) if end_p else "", "smooth motion, no cuts, no text")})
            items.append({"label": "Prompt video lengkap (text-to-video)", "file": f"bg_scene_{n}.mp4",
                          "prompt": _join(base, place_p, cont_p, motion, ("ending on: " + end_p) if end_p else "", with_char, style, "vertical 9:16, smooth motion, no cuts, no text, no watermark")})
        else:  # frames
            mode = s["mode"]
            lip_labels = None
            if mode == "lipsync":
                if s.get("dialog"):
                    with_char = None           # diisi di bawah setelah daftar karakter scene diketahui
                    sl = s.get("slots") or {"A": "A", "B": "B"}
                    cast = _lip_cast(sl, s.get("extra"), s.get("seats"))
                    with_char = _cf(character, [c["label"] for c in cast])      # hanya tokoh yang ada di scene ini
                    deltas = _lip_dialog_deltas(sl, s.get("extra"), s.get("seats"))
                    lip_labels = [t.format(A=sl["A"], B=sl["B"]) for t in LIPSYNC_DIALOG_LABELS]
                    if s.get("extra"):
                        warnings.append(f"Scene {n}: {len(cast)} karakter digambar; hanya {sl['A']} dan {sl['B']} yang mulutnya bergerak, "
                                        f"{', '.join(s['extra'])} diam.")
                else:
                    deltas = list(LIPSYNC_DELTAS)
                    lip_labels = list(LIPSYNC_LABELS)
            else:
                got = len([d for d in (it.get("deltas") if isinstance(it.get("deltas"), list) else []) if str(d or "").strip()])
                deltas = _fix_deltas(it.get("deltas"), s["n_frames"])
                if s["n_frames"] is not None and got < s["n_frames"]:
                    warnings.append(f"Scene {n}: AI hanya memberi {got} dari {s['n_frames']} perubahan frame; sisanya menyalin frame terakhir, edit manual bila perlu.")
            if mode == "sentence" and len(s["sents"]) > MAX_FRAMES:
                warnings.append(f"Scene {n}: {len(s['sents'])} kalimat, frame dibatasi {MAX_FRAMES}. Pecah scene agar 1 kalimat = 1 frame.")
            for i, d in enumerate(deltas):
                lab = f"Frame {i + 1}/{len(deltas)}"
                if mode == "sentence" and i < len(s["sents"]):
                    lab += f" (kalimat {i + 1})"
                if lip_labels:
                    base_l, style_l = _strip_ar(base), _strip_ar(style)      # akhiran lipsync sudah memuat 9:16
                    if i == 0:
                        lab += f" · {lip_labels[i]} (referensi)"
                        pr = _join(base_l, with_char, d, style_l, _SUFFIX_LIPSYNC)
                    else:
                        # frame 2+ = edit dari frame 1 (lampirkan frame 1 sebagai gambar referensi di aplikasi pembuat gambar)
                        lab += f" · {lip_labels[i]} (edit frame 1)"
                        pr = _join(f"Edit the attached reference image (frame 1): change ONLY the mouth, {d}",
                                   "keep everything else exactly identical: same characters, faces, seats, outfits, camera angle, background, lighting and colors",
                                   "reference scene: " + _join(base_l, with_char), "vertical 9:16, no text, no watermark")
                else:
                    pr = _join(base, place_p, cont_p, with_char, style,
                               f"frame {i + 1} of {len(deltas)} of ONE continuous animation, identical to the other frames except: {d}",
                               _SUFFIX_FRAMES)
                ref_f = ""
                if i > 0:      # lipsync: edit dari frame 1; frame biasa: lanjut dari frame sebelumnya
                    ref_f = f"anim_scene_{n}/bg_0.png" if lip_labels else f"anim_scene_{n}/bg_{i - 1}.png"
                elif ref_in and not lip_labels:
                    ref_f = ref_in
                items.append({"label": lab, "file": f"anim_scene_{n}/bg_{i}.png", "prompt": pr,
                              **({"ref_file": ref_f} if ref_f else {})})
            if deltas:
                prev_ref = f"anim_scene_{n}/bg_{len(deltas) - 1}.png"
        if s["title"]:
            tb = _words(it.get("title"), 28)
            if _loc_ents:      # lokasi dari aset: judul = rujukan lokasi itu (kosong, tanpa orang), bukan deskripsi tempat baru
                tb = _join(", ".join(f"same location as attached reference image {e['file']}" for e in _loc_ents) + ", empty, no people",
                           _words(it.get("light"), 10))
            if tb:
                items.append({"label": "Gambar judul scene", "file": f"judul_scene_{n}",
                              "prompt": _join(tb, style, _SUFFIX_TITLE)})
        if s_ents:       # rujukan aset scene ke semua prompt gambar/video scene ini (kecuali prompt gerak image-to-video)
            _note = _ref_note(s_ents)
            _note_loc = _ref_note(_loc_ents)
            for _it in items:
                if str(_it.get("label") or "").startswith("Gerak"):
                    continue
                if str(_it.get("label") or "") == "Gambar judul scene":      # judul = latar kosong: hanya rujukan lokasi
                    if _loc_ents:
                        _it["prompt"] = _join(_it["prompt"], _note_loc)
                        _it["entities"] = [e["id"] for e in _loc_ents]
                    continue
                _it["prompt"] = _join(_it["prompt"], _note)
                _it["entities"] = [e["id"] for e in s_ents]
        res_scenes.append({"index": n - 1, "kind": kind, "kind_label": (f"film{' vlog' if s.get('vlog') else ''}, {s['n_clips']} klip nyambung" if s.get("film") else
                                                          (f"frame animasi · kiri→kanan: {', '.join(c['label'] for c in _lip_cast(s['slots'], s.get('extra'), s.get('seats')))}"
                                                           if (kind == "frames" and s.get("mode") == "lipsync" and s.get("dialog") and s.get("slots")) else _KIND_LABEL[kind])), "mode": s["mode"], "items": items})
    intro = None
    if (intro_text or "").strip():
        ib = _words(ai.get("intro"), 30)
        if ib:
            intro = {"label": "Gambar judul intro", "file": "judul_intro", "prompt": _join(ib, style, _SUFFIX_TITLE)}
    return {"style": style, "character": character, "intro": intro, "scenes": res_scenes}, warnings


def generate(theme, intro_text, raw_scenes, gemini_api_key=None, model=None, style_hint="", character_hint="", photo_card=False, script_format="", entities=None):
    """Satu panggilan AI -> prompt final. Melempar ValueError/RuntimeError dengan pesan Indonesia bila gagal."""
    scenes = prepare_scenes(raw_scenes)
    ents = clean_entities(entities)
    if not scenes:
        raise ValueError("Belum ada scene bertext. Tambah scene atau buat draft dulu.")
    story_gen._load_env()
    key = (gemini_api_key or "").strip() or os.environ.get("GEMINI_API_KEY", "")
    if not key and not os.environ.get("GROQ_API_KEY"):
        raise RuntimeError("API key AI belum diatur (GEMINI_API_KEY atau GROQ_API_KEY).")
    ai = story_gen._ai_json(build_ai_prompt(theme, intro_text, scenes, style_hint, character_hint, photo_card, script_format, ents), key, model or story_gen.GEMINI_DEFAULT_MODEL,
                            expect="object", max_tokens=(7500 if any(x.get("film") for x in scenes) else (6000 if photo_card else 3500)), tag="prompt-gambar")
    if not ai:
        raise RuntimeError("AI tidak menjawab (cek koneksi/API key atau coba lagi).")
    res, warnings = compose(scenes, ai, intro_text, style_hint, character_hint, photo_card=photo_card, script_format=script_format, ents=ents)
    res["warnings"] = warnings
    return res


# ---------------------------------------------------------------- kolase objek (bg_mix = collage)
# Satu objek = satu gambar: obj_scene_<n>_<k> (k urut mengikuti alur narasi). Gaya seragam supaya kolase kompak.
_SUFFIX_OBJECT = ("single isolated object, die-cut sticker / paper cut-out style, centered, the whole object fully visible and not cropped, "
                  "plain flat pure white background with nothing else (no ground, no shadow, no scene), square composition, "
                  "no text, no letters, no watermark")
_SUFFIX_PLAIN_BG = ("vertical 9:16, plain empty backdrop with a subtle paper texture, nothing on it, no objects, no people, "
                    "no text, no letters, no watermark")
MAX_COLLAGE_OBJECTS = 16      # per scene (batas atas mutlak; efektif min(ini, MAX_PER_SENTENCE x jumlah kalimat))
MAX_PER_SENTENCE = 4          # sama dengan collage.MAX_PER_SENT


def _collage_quota(n_sent):
    """(minimal, target, maksimal) objek per scene: kolase = BANYAK gambar, minimal satu per kalimat, target sekitar dua per kalimat."""
    n_sent = max(1, n_sent)
    hi = min(MAX_COLLAGE_OBJECTS, MAX_PER_SENTENCE * n_sent)
    return min(hi, max(2, n_sent)), min(hi, max(3, 2 * n_sent)), hi


def build_collage_prompt(theme, intro_text, scenes, style_hint="", script_format="", with_bg=False):
    lines = []
    for i, s in scenes:      # scenes = [(nomor scene, scene)]
        lo, tgt, hi = _collage_quota(len(s["sents"]))
        lines.append(f"Scene {i} (sentences numbered from 0) - write {tgt} objects (minimum {lo}, maximum {hi}):\n"
                     + "\n".join(f"  {k}. {t}" for k, t in enumerate(s["sents"])))
    fields = ['"i": scene number',
              f'"objects": [{{"sentence": sentence number (integer, from 0), "word": "ONE word copied exactly from that sentence (same spelling) '
              f'that triggers the object when spoken; empty string if none fits", "object": "English, max 20 words: ONE single physical object '
              f'drawn as a flat sticker, true to its look (shape, colors, material)"}}] (the object count stated for that scene, in story order; '
              f'EVERY sentence gets at least 1 object, rich sentences get 2 to {MAX_PER_SENTENCE}, never more than {MAX_PER_SENTENCE} per sentence)']
    if with_bg:
        fields.append('"bg": "English, max 14 words: color and texture of a plain empty backdrop that fits the mood of this scene"')
    return (
        "You plan the images for an explainer video in the Vox cut-out collage style: MANY small objects pop up one after another on a plain paper "
        "backdrop, each exactly when its trigger word is spoken in the narration. A collage needs many images, so never be stingy: "
        "cover every sentence and every concrete noun, action or idea worth showing.\n"
        "Rules: output ONLY valid JSON. English prompts, concise, concrete and visual. ONE object per image: a single thing (laptop, coin, "
        "megaphone, house), never a whole scene, never several objects, no background. Every object in a scene must be DIFFERENT "
        "(no duplicates, no near-duplicates). Abstract ideas become a simple symbolic object "
        "(idea = light bulb, growth = potted plant, danger = warning sign). People only as ONE simple character cut-out when the sentence is "
        "truly about a person. No text, letters, logos or brand names on the objects. All objects share one flat art style.\n"
        + script_formats.visual_block(script_format) + "\n"
        f"Video theme: {theme or '-'}\n"
        + (f"Opening text: {intro_text}\n" if (intro_text or "").strip() else "")
        + (f"Required global visual style (the \"style\" field MUST express this): {style_hint}\n" if style_hint else "")
        + "\n" + "\n".join(lines) + "\n\n"
        "JSON schema:\n{\n  \"style\": \"one shared art style for ALL objects: medium, palette, line, shading. English, max 25 words\",\n"
        "  \"scenes\": [ {" + ", ".join(fields) + "} ]\n}\n")


def _word_in(word, sent):
    w = re.sub(r"[^\w]+", "", str(word or "").lower())
    return bool(w) and any(w == re.sub(r"[^\w]+", "", t.lower()) for t in str(sent or "").split())


def compose_collage(scenes, ai, style_hint="", with_bg=False):
    """Jawaban AI + aturan tetap -> prompt objek per scene (obj_scene_<n>_<k>). Mengembalikan (hasil, peringatan)."""
    warnings = []
    style = _words(style_hint, 45) if style_hint else _words(ai.get("style"), 30)
    by_i = {}
    for pos, it in enumerate([x for x in (ai.get("scenes") or []) if isinstance(x, dict)]):
        try:
            by_i[int(it.get("i"))] = it
        except (TypeError, ValueError):
            by_i.setdefault(pos + 1, it)
    res_scenes = []
    for n, s in scenes:      # scenes = [(nomor scene, scene)]
        it = by_i.get(n) or {}
        n_sent = len(s["sents"])
        lo, _tgt, hi = _collage_quota(n_sent)
        objs, per, seen = [], {}, set()
        for o in [x for x in (it.get("objects") if isinstance(it.get("objects"), list) else []) if isinstance(x, dict)]:
            desc = _strip_ar(_words(o.get("object"), 26))
            if not desc or _norm(desc) in seen:
                continue
            try:
                sn = int(o.get("sentence"))
            except (TypeError, ValueError):
                sn = len(objs) * n_sent // max(1, len(objs) + 1)
            sn = max(0, min(n_sent - 1, sn))
            if per.get(sn, 0) >= MAX_PER_SENTENCE or len(objs) >= hi:
                continue
            per[sn] = per.get(sn, 0) + 1
            seen.add(_norm(desc))
            word = " ".join(str(o.get("word") or "").split()).split(" ")[0][:30]
            objs.append((sn, word if _word_in(word, s["sents"][sn]) else "", desc))
        if not objs:      # AI tidak memberi objek: satu objek per kalimat (maks 4) dari teks kalimat
            warnings.append(f"Scene {n}: AI tidak memberi objek, memakai kalimat narasi sebagai deskripsi (edit manual).")
            missing = list(range(min(n_sent, MAX_PER_SENTENCE)))
        else:      # kalimat tanpa objek diisi dari teks kalimat agar kolase tidak bolong
            missing = [k for k in range(n_sent) if not per.get(k)][:max(0, hi - len(objs))]
            if missing:
                warnings.append(f"Scene {n}: {len(missing)} kalimat belum punya objek, diisi dari teks kalimat (edit manual atau buat ulang).")
        for k in missing:
            objs.append((k, "", _words(s["sents"][k], 14)))
        objs.sort(key=lambda x: x[0])
        items = []
        for k, (sn, word, desc) in enumerate(objs, 1):
            label = f"Objek {k} (kalimat {sn + 1}" + (f", kata \"{word}\")" if word else ")")
            items.append({"label": label, "file": f"obj_scene_{n}_{k}", "sentence": sn, "word": word,
                          "prompt": _join(desc, style, _SUFFIX_OBJECT)})
        if with_bg:
            bg = _words(it.get("bg"), 18) or "soft warm off-white paper"
            items.append({"label": "Latar polos scene", "file": f"bg_scene_{n}", "prompt": _join(bg, style, _SUFFIX_PLAIN_BG)})
        res_scenes.append({"index": n - 1, "kind": "image", "kind_label": f"kolase objek, {len(objs)} gambar", "mode": None, "items": items})
    return {"style": style, "character": "", "intro": None, "scenes": res_scenes, "collage": True}, warnings


def generate_collage(theme, intro_text, raw_scenes, gemini_api_key=None, model=None, style_hint="", script_format="", with_bg=False):
    """Satu panggilan AI -> prompt objek kolase per scene. Scene mode film dilewati. Melempar ValueError/RuntimeError berpesan Indonesia."""
    scenes = [(n, s) for n, s in enumerate(prepare_scenes(raw_scenes), 1) if not s.get("film")]      # nomor scene tetap (aset obj_scene_<n>_<k>)
    if not scenes:
        raise ValueError("Belum ada scene bernarasi. Mode film tidak didukung kolase objek.")
    story_gen._load_env()
    key = (gemini_api_key or "").strip() or os.environ.get("GEMINI_API_KEY", "")
    if not key and not os.environ.get("GROQ_API_KEY"):
        raise RuntimeError("API key AI belum diatur (GEMINI_API_KEY atau GROQ_API_KEY).")
    n_obj = sum(_collage_quota(len(s["sents"]))[1] for _n, s in scenes)      # target objek seluruh scene -> anggaran token (~55 token/objek)
    ai = story_gen._ai_json(build_collage_prompt(theme, intro_text, scenes, style_hint, script_format, with_bg), key,
                            model or story_gen.GEMINI_DEFAULT_MODEL, expect="object", max_tokens=min(16000, max(4000, 800 + 60 * n_obj + 60 * len(scenes))), tag="prompt-objek")
    if not ai:
        raise RuntimeError("AI tidak menjawab (cek koneksi/API key atau coba lagi).")
    res, warnings = compose_collage(scenes, ai, style_hint, with_bg)
    res["warnings"] = warnings
    return res
