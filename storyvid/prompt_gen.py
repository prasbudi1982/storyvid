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

from . import assets, dialog, story_gen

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


def _say(turns, max_words=40, voice=False):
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
    if len({_who(spk) for spk, _ in turns if str(_).strip()}) < 2:      # satu pembicara: monolog ke kamera
        return "speaking directly to the camera with natural lip movements and gestures, " + ", then ".join(out) + \
               " (speaking the quoted words as written)"
    return "the characters talk to each other in turns with natural lip movements and gestures, " + ", then ".join(out) + \
           " (speaking the quoted words as written)"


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
            "film": film, "n_clips": n_clips if film else 0, "turns": turns, "ai_dialog": ai_dialog, "vlog": vlog,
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


def build_ai_prompt(theme, intro_text, scenes, style_hint="", character_hint=""):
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
                     "for them in the shots (same language as the scene description); if nobody would speak, write none")
        if s.get("vlog"):
            head += ("; VLOG style: handheld/selfie, natural daylight. A talks alone to the camera or explains what he sees; "
                     "each shot has type \"talk\" (A visible, speaking to camera) or \"see\" (A NOT visible: camera shows the object/place A talks about, A is voice-over); "
                     "alternate as the story needs")
        if s.get("film"):
            head += (f", FILM scene: exactly {s['n_clips']} consecutive shots that play back to back as ONE continuous scene "
                     "(no narration; the picture alone tells the story)")
        head += "]"
        label = "\n  scene description: " if s.get("film") else "\n  narration: "
        body = " ".join(s["sents"])
        if s.get("film") and s.get("dialog") and s.get("turns"):
            label = "\n  dialogue by shot (each shot must show its lines being spoken): "
            body = " || ".join(
                f"shot {k}: " + (" / ".join(f"{a}: {t}" for a, t in part) if part else "(no lines; characters react silently)")
                for k, part in enumerate(_split_turns(s["turns"], s["n_clips"]), 1))
        if len(body) > (900 if s.get("film") and s.get("dialog") else 600):
            body = body[:(900 if s.get("film") and s.get("dialog") else 600)] + "..."
        lines.append(head + label + body + (f"\n  title: {s['title']}" if s["title"] else ""))
    need_title = any(s["title"] for s in scenes)
    any_script = any(s.get("dialog") and s.get("film") for s in scenes)      # naskah [A]/[B], khusus scene mode film
    any_ai_dialog = any(s.get("ai_dialog") for s in scenes)                     # dialog ditentukan AI, khusus scene mode film
    any_lip_dialog = any(s.get("dialog") and s.get("kind") == "frames" and s.get("mode") == "lipsync" for s in scenes)
    any_dialog = any_script or any_ai_dialog or any_lip_dialog
    char_words = max([60] + [24 * (2 + len(s.get("extra") or [])) for s in scenes if s.get("dialog") and s.get("kind") == "frames" and s.get("mode") == "lipsync"])
    schema = ['"style": "global visual style for ALL images: medium, palette, lighting, mood. English, max 25 words"',
              ('"character": "recurring character/subject look (age, clothes, colors) so every image matches; English, max 25 words; empty string if no recurring character"'
               if not any_dialog else
               '"character": "recurring look of ALL speaking characters so every image matches; English, each labeled with the same label used in the dialogue (A, B or the name), e.g. \'A: ... B: ...\' (age, clothes, colors)' + (', fixed left-to-right positions as stated in the scene' if any_lip_dialog else '') + ', max ' + str(char_words) + ' words"')]
    if (intro_text or "").strip():
        schema.append('"intro": "opening title background image prompt, English, max 25 words, no text in image"')
    scene_fields = ['"i": scene number',
                    '"base": "English, max 35 words: subject, setting, time/weather, mood, composition. Do NOT repeat the global style"',
                    '"char": true if the recurring character appears in this scene, else false']
    if need_title:
        scene_fields.append('"title": "only for scenes that have a title: English, max 20 words, background image for that title card"')
    if any(s.get("film") for s in scenes):
        scene_fields.insert(2, '"place": "only for FILM scenes: English, max 18 words, the location/time/weather/light ONLY, no character and no action"')
    scene_fields.append('"deltas": ["only for [frames] scenes with deltas: English, max 12 words each, ONLY what changes vs base (pose, expression, position)"]')
    scene_fields.append('"motion": "only for [video] scenes that are NOT FILM scenes: English, max 20 words, camera/subject movement, smooth"')
    if any(s.get("film") for s in scenes):
        scene_fields.append(
            '"shots": [{"action": "only for FILM scenes, one object per shot, exactly the requested count, in story order: English, max 30 words, '
            'what visibly happens in this shot (action + camera move), must NOT contradict "start". Every shot after the first MUST start exactly where the previous shot ended '
            '(same place, same character, same pose and position, same light); no cuts inside a shot; each shot is about 8-10 seconds'
            + ('. For DIALOG scenes the action must show the characters talking in turns exactly as in that shot\'s dialogue (who speaks, gestures, the listeners reacting)' if any_dialog else '') + '", '
            + ('"type": "talk" or "see" (VLOG scenes only), ' if any(s.get("vlog") for s in scenes) else '') + '"start": "English, max 12 words: the exact FIRST frame of this shot (character pose/position, camera framing), still pose only, no movement; for shot 2+ identical to the previous shot\'s end (except "see" shots: start on the object itself)", '
            '"end": "English, max 12 words: the exact final frame of this shot (character pose/position, camera framing); unless the shot is type \"see\", the character\'s face must be large, clearly visible and facing the camera"'
            + (', "say": [{"who": "character label, same as in character field", "line": "spoken line, max 14 words, same language as the scene description"}]'
               ' (only for scenes marked DIALOG BY AI; 0-3 lines per shot in speaking order; the action must show them speaking; empty list if nobody speaks in this shot)' if any_ai_dialog else '')
            + '}]')
    return (
        "You write prompts for AI image/video generators for a vertical (9:16) narrated short video.\n"
        "Rules: output ONLY valid JSON, English prompts, concise, concrete, visual (no abstract words), "
        "no text/letters in images, no real people or brand names, keep the same character and art direction across all scenes, "
        "whole body of people/animals fully visible"
        + (" (except dialogue scenes: natural seated or upper-body framing with clear faces)" if any_lip_dialog else "")
        + ", keep composition simple.\n"
        "Omit fields that do not apply to a scene (do not output empty ones).\n\n"
        f"Video theme: {theme or '-'}\n"
        + (f"Opening text: {intro_text}\n" if (intro_text or "").strip() else "")
        + (f"Required global visual style (the \"style\" field MUST express this): {style_hint}\n" if style_hint else "")
        + (f"Required recurring character look, already used in earlier episodes (the \"character\" field MUST keep exactly this look; set \"char\" true for every scene where this character appears): {character_hint}\n" if character_hint else "")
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


def compose(scenes, ai, intro_text="", style_hint="", character_hint=""):
    """Gabungkan jawaban AI + aturan tetap menjadi daftar prompt final per scene. Mengembalikan (hasil, peringatan)."""
    warnings = []
    style = _words(style_hint, 45) if style_hint else _words(ai.get("style"), 30)   # gaya preset pengguna menang atas pilihan AI
    has_dialog = any((x.get("film") and (x.get("dialog") or x.get("ai_dialog")))
                     or (x.get("dialog") and x.get("kind") == "frames" and x.get("mode") == "lipsync") for x in scenes)   # film atau lipsync percakapan
    _maxc = max([65] + [26 * (2 + len(x.get("extra") or [])) for x in scenes if x.get("dialog") and x.get("kind") == "frames" and x.get("mode") == "lipsync"])
    character = _words(character_hint, 45) if character_hint else _words(ai.get("character"), _maxc if has_dialog else 30)   # tokoh episode sebelumnya dikunci
    by_i = {}
    for pos, it in enumerate([x for x in (ai.get("scenes") or []) if isinstance(x, dict)]):
        try:
            by_i[int(it.get("i"))] = it
        except (TypeError, ValueError):
            by_i.setdefault(pos + 1, it)      # tanpa nomor: pakai urutan
    res_scenes = []
    for n, s in enumerate(scenes, 1):
        it = by_i.get(n) or {}
        base = _words(it.get("base"), 45)
        if not base:
            base = _words(s["sents"][0], 25)
            warnings.append(f"Scene {n}: AI tidak memberi deskripsi, memakai kalimat pertama narasi.")
        with_char = character if it.get("char") is not False else ""
        items = []
        kind = s["kind"]
        if kind == "image":
            items.append({"label": "Gambar scene", "file": f"bg_scene_{n}",
                          "prompt": _join(base, with_char, style, _SUFFIX_IMAGE)})
        elif kind == "video" and s.get("film"):
            raw = [x for x in (it.get("shots") if isinstance(it.get("shots"), list) else []) if isinstance(x, dict)]
            shots = [(_words(x.get("action"), 34), _words(x.get("end"), 14), _words(x.get("start"), 14),
                      "see" if (s.get("vlog") and str(x.get("type")).strip().lower() == "see") else "talk") for x in raw if _words(x.get("action"), 34)]
            place = _words(it.get("place"), 22) or base
            need = s["n_clips"]
            if len(shots) < need:
                warnings.append(f"Scene {n}: AI hanya memberi {len(shots)} dari {need} shot; sisanya diisi lanjutan umum, edit manual bila perlu.")
            shots = shots[:need]
            while len(shots) < need:
                shots.append(("the action continues naturally and smoothly from the previous shot", "", "", "talk"))
            prev_end = ""
            parts = _split_turns(s["turns"], need) if (s.get("dialog") and s.get("turns")) else None   # dialog hanya di mode film
            if s.get("ai_dialog"):      # dialog tulisan AI: tiap shot membawa baris bicaranya sendiri
                parts = []
                for sh in [x for x in raw if _words(x.get("action"), 34)][:need]:     # sejajar dengan daftar shots
                    lines = sh.get("say") if isinstance(sh.get("say"), list) else []
                    parts.append([(_who(x.get("who") or "A"), _words(x.get("line"), 18)) for x in lines
                                  if isinstance(x, dict) and _words(x.get("line"), 18)][:3])
                parts += [[] for _ in range(need - len(parts))]
                if not any(parts):
                    warnings.append(f"Scene {n}: AI tidak membuat dialog (tidak ada tokoh yang bicara menurut ceritanya).")
            for k, (action, end, start, typ) in enumerate(shots, 1):
                see = typ == "see"      # vlog: kamera menyorot objek, tokoh tidak tampak
                wc = "" if see else with_char
                say = _say(parts[k - 1], voice=see) if parts else ""
                if parts and not say and not s.get("ai_dialog"):
                    say = "the characters stay in frame and react silently, no speech"
                first = prev_end if (k > 1 and prev_end and not see) else start      # pose awal klip = akhir klip sebelumnya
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
        elif kind == "video":
            motion = _words(it.get("motion"), 26) or "slow gentle camera push-in, subtle natural movement"
            items.append({"label": "Gambar awal (image-to-video)", "file": f"bg_scene_{n}",
                          "prompt": _join(base, with_char, style, _SUFFIX_IMAGE)})
            items.append({"label": "Gerak (untuk image-to-video)", "file": f"bg_scene_{n}.mp4",
                          "prompt": _join(motion, "smooth motion, no cuts, no text")})
            items.append({"label": "Prompt video lengkap (text-to-video)", "file": f"bg_scene_{n}.mp4",
                          "prompt": _join(base, motion, with_char, style, "vertical 9:16, smooth motion, no cuts, no text, no watermark")})
        else:  # frames
            mode = s["mode"]
            lip_labels = None
            if mode == "lipsync":
                if s.get("dialog"):
                    with_char = None           # diisi di bawah setelah daftar karakter scene diketahui
                    sl = s.get("slots") or {"A": "A", "B": "B"}
                    cast = _lip_cast(sl, s.get("extra"), s.get("seats"))
                    with_char = _char_for(character, [c["label"] for c in cast])      # hanya tokoh yang ada di scene ini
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
                    pr = _join(base, d, with_char, style, _SUFFIX_FRAMES)
                items.append({"label": lab, "file": f"anim_scene_{n}/bg_{i}.png", "prompt": pr})
        if s["title"]:
            tb = _words(it.get("title"), 28)
            if tb:
                items.append({"label": "Gambar judul scene", "file": f"judul_scene_{n}",
                              "prompt": _join(tb, style, _SUFFIX_TITLE)})
        res_scenes.append({"index": n - 1, "kind": kind, "kind_label": (f"film{' vlog' if s.get('vlog') else ''}, {s['n_clips']} klip nyambung" if s.get("film") else
                                                          (f"frame animasi · kiri→kanan: {', '.join(c['label'] for c in _lip_cast(s['slots'], s.get('extra'), s.get('seats')))}"
                                                           if (kind == "frames" and s.get("mode") == "lipsync" and s.get("dialog") and s.get("slots")) else _KIND_LABEL[kind])), "mode": s["mode"], "items": items})
    intro = None
    if (intro_text or "").strip():
        ib = _words(ai.get("intro"), 30)
        if ib:
            intro = {"label": "Gambar judul intro", "file": "judul_intro", "prompt": _join(ib, style, _SUFFIX_TITLE)}
    return {"style": style, "character": character, "intro": intro, "scenes": res_scenes}, warnings


def generate(theme, intro_text, raw_scenes, gemini_api_key=None, model=None, style_hint="", character_hint=""):
    """Satu panggilan AI -> prompt final. Melempar ValueError/RuntimeError dengan pesan Indonesia bila gagal."""
    scenes = prepare_scenes(raw_scenes)
    if not scenes:
        raise ValueError("Belum ada scene bertext. Tambah scene atau buat draft dulu.")
    story_gen._load_env()
    key = (gemini_api_key or "").strip() or os.environ.get("GEMINI_API_KEY", "")
    if not key and not os.environ.get("GROQ_API_KEY"):
        raise RuntimeError("API key AI belum diatur (GEMINI_API_KEY atau GROQ_API_KEY).")
    ai = story_gen._ai_json(build_ai_prompt(theme, intro_text, scenes, style_hint, character_hint), key, model or story_gen.GEMINI_DEFAULT_MODEL,
                            expect="object", max_tokens=(5500 if any(x.get("film") for x in scenes) else 3500), tag="prompt-gambar")
    if not ai:
        raise RuntimeError("AI tidak menjawab (cek koneksi/API key atau coba lagi).")
    res, warnings = compose(scenes, ai, intro_text, style_hint, character_hint)
    res["warnings"] = warnings
    return res
