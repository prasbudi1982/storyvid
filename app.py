#!/usr/bin/env python3
"""storyvid UI: API web sederhana untuk upload aset, generate cerita (AI) dan render video."""
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from PIL import Image, ImageDraw, ImageFont, ImageOps

import asyncio
import edge_tts

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
ASSETS = ROOT / "assets"  # aset global (dibagi semua projek): assets/fonts, assets/bgm, assets/sfx
PROJECTS = ROOT / "projects"
DEFAULT_PROJECT = "default"
DEFAULT_VOICE = "id-ID-ArdiNeural"
TRANSITIONS = ("fade", "slide_left", "slide_right", "zoom_in", "wipe_left", "none")

sys.path.insert(0, str(ROOT))
from storyvid import aistudio_tts, videogen, imagegen, assets, story_gen, font_styles, tts, tts_presets, scene2d, style_ai, prompt_gen, style_presets, publish_kit, dialog, script_formats, film_check, fx_cv, collage, cutout, stickers, story2d, keypop, hybrid2d  # noqa: E402
from storyvid.anim import INTRO_ANIMS  # noqa: E402

app = Flask(__name__)
CORS(app)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # 40 MB per upload

# ---------------------------------------------------------------- projek
# Satu projek = satu folder projects/<nama>/ berisi aset (bg),
# output, stories, dan cache sendiri. Font (assets/fonts), BGM (assets/bgm), SFX (assets/sfx), dan kode bersifat global.
_PROJ_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}$")


def _slug(name):
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", str(name or "").strip()).strip("_-")[:40]


class ProjectDirs:
    def __init__(self, name):
        self.name = name
        self.root = PROJECTS / name
        self.assets = self.root / "assets"
        self.bg = self.assets / "bg"
        self.ref = self.assets / "ref"   # gambar awal image-to-video + frame referensi hasil ekstrak (bukan background)
        self.entities = self.assets / "entities"  # gambar karakter, lokasi, properti cerita (bukan background/ref)
        self.title = self.bg  # gambar judul diarahkan ke assets/bg
        self.bgm = Path(assets.GLOBAL_BGM_DIR)   # BGM global (bukan per projek)
        self.sfx = Path(assets.GLOBAL_SFX_DIR)   # SFX global (bukan per projek)
        self.output = self.root / "output"
        self.stories = self.root / "stories"
        self.thumbs = self.root / "cache" / "thumbs"

    def ensure(self):
        for d in (self.bg, self.entities, self.sfx, self.output, self.stories, self.thumbs):
            d.mkdir(parents=True, exist_ok=True)
        try:
            assets.migrate_refs(str(self.root))   # gambar awal lama yang sebarisan dengan videonya di bg -> assets/ref
        except OSError:
            pass
        return self


def _project_error(msg, code):
    from flask import abort, make_response
    abort(make_response(jsonify({"ok": False, "error": msg}), code))


def _pd():
    """Folder projek untuk request ini: header X-Project atau query ?project= (default: 'default')."""
    name = (request.headers.get("X-Project") or request.args.get("project") or DEFAULT_PROJECT).strip()
    if not _PROJ_RE.match(name):
        _project_error(f"Nama projek tidak valid: {name}", 400)
    d = ProjectDirs(name)
    if not d.root.is_dir():
        if name != DEFAULT_PROJECT:
            _project_error(f"Projek '{name}' tidak ditemukan", 404)
    return d.ensure()


def _migrate_legacy():
    """Pindahkan aset/output lama (assets/bg, output, dst) ke projects/default saat pertama kali."""
    d = PROJECTS / DEFAULT_PROJECT
    if d.exists():
        return
    d.mkdir(parents=True, exist_ok=True)
    moves = [(ROOT / "assets" / n, d / "assets" / n)
             for n in ("bg", "titles", "cache_bg_video")]
    moves += [(ROOT / "output", d / "output"), (ROOT / "stories", d / "stories"),
              (ROOT / "cache" / "thumbs", d / "cache" / "thumbs")]
    for src, dst in moves:
        if src.exists():
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                print(f"[projek] dipindah ke projects/default: {src.relative_to(ROOT)}", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[projek] gagal memindah {src}: {e}", flush=True)


_migrate_legacy()
ProjectDirs(DEFAULT_PROJECT).ensure()
assets.bgm_dir()
_n_bgm = assets.migrate_project_bgms(str(PROJECTS))   # BGM lama per-projek -> folder global
if _n_bgm:
    print(f"[bgm] {_n_bgm} file BGM projek dipindah ke assets/bgm (global)", flush=True)
assets.sfx_dir()
_n_sfx = assets.migrate_project_sfx(str(PROJECTS))   # SFX lama per-projek -> folder global
if _n_sfx:
    print(f"[sfx] {_n_sfx} file SFX projek dipindah ke assets/sfx (global)", flush=True)


# Status render global (sederhana, untuk satu user)
render_lock = threading.Lock()
STATUS_FILE = ROOT / "cache" / "render_status.json"

def _load_status():
    try:
        if STATUS_FILE.is_file():
            return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"running": False, "message": "Idle", "progress": 0, "output": None, "error": None}

def _save_status():
    try:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATUS_FILE.write_text(json.dumps(render_status), encoding="utf-8")
    except Exception:
        pass

render_status = _load_status()
last_story_path = None

# Handle proses render aktif (untuk cancel) dan flag pembatalan.
_render_proc = None
_render_cancelled = False

# Status tersimpan di disk bisa basi kalau proses sebelumnya mati/crash tanpa update.
# Saat startup, tidak ada thread render yang berjalan, jadi paksa running=False.
if render_status.get("running"):
    render_status["running"] = False
    if not render_status.get("error"):
        render_status["message"] = "Idle (render sebelumnya terhenti)"

_PROG_SCENE = re.compile(r"\[scene (\d+)\]")
_PROG_FRAME = re.compile(r"render (\d+)/(\d+) frame")


def _set(**kw):
    render_status.update(kw)
    _save_status()


def _pick(requested, available, allow_empty=False):
    """Pilih aset yang dipakai render. Kosong = semua aset yang ada, kecuali allow_empty=True
    (UI memang mengirim daftar kosong karena semua di-uncheck)."""
    if isinstance(requested, str):
        requested = [requested]
    out = []
    for r in requested or []:
        m = assets.match_name(r, available)
        if m and m not in out:
            out.append(m)
    if out or allow_empty:
        return out
    return list(available)


def _num(data, key, default, cast=float, lo=None, hi=None):
    try:
        v = cast(data.get(key, default))
    except (TypeError, ValueError):
        v = default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _font_file(name):
    """Nama file font valid di assets/fonts (anti path-traversal), selain itu None."""
    nm = os.path.basename(str(name or "").strip())
    if nm and nm.lower().endswith((".ttf", ".otf")) and (ASSETS / "fonts" / nm).is_file():
        return nm
    return None


def _choice(value, allowed):
    """Nilai dropdown yang dikenal (huruf kecil) atau None."""
    v = str(value or "").strip().lower()
    return v if v in allowed else None


def _quote_list(v):
    """Gaya quote intro: None = bawaan (semua aktif); [] = teks polos; atau subset yang dikenal."""
    if v is None:
        return None
    if isinstance(v, str):
        v = v.split(",")
    if not isinstance(v, (list, tuple)):
        return None
    got = {str(x).strip().lower() for x in v}
    return [x for x in ("bg-shade", "left-border", "italic-quote") if x in got]


def _clean_out_name(name):
    name = re.sub(r"[^\w\-.]+", "_", os.path.basename(str(name or "")).strip()).strip("._")
    if not name:
        name = f"story_{int(time.time())}"
    if not name.lower().endswith(".mp4"):
        name += ".mp4"
    return name


# ---------------------------------------------------------------- render job

def _norm_effects(cur):
    """Rapikan efek cinematic satu scene (nilai valid + rentang aman). Tidak ada penggabungan global."""
    cur = cur if isinstance(cur, dict) else {}

    def _f(k, lo, hi):
        try:
            v = float(cur.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0
        return 0.0 if v <= 0 else max(lo, min(hi, v))

    out = dict(cur)
    out["vignette"] = _f("vignette", 0, 0.9)
    out["glow"] = bool(cur.get("glow"))
    for k, allowed in (("kenburns", assets.CINEMATIC_KENBURNS), ("grade", assets.CINEMATIC_GRADES)):
        v = str(cur.get(k) or "none")
        out[k] = v if v in allowed else "none"
    for k, lo, hi in (("kb_amount", 0.02, 0.4), ("grade_amount", 0.0, 1.0),
                      ("grain", 0.0, 1.0), ("letterbox", 0.0, 0.25), ("bloom", 0.0, 1.0)):
        out[k] = _f(k, lo, hi)
    return out


def _prepare_names(p, pd):
    """Daftar nama bg video dan bg yang boleh dipakai (dari pilihan UI)."""
    # Video background: daftar dari UI dipakai apa adanya (kosong = tidak ada video yang dipakai).
    # Tanpa key bg_videos di request (klien lain) = semua video yang ada.
    if p.get("bg_videos") is None:
        bg_videos = list(assets.list_bg_videos(pd.root))
    else:
        bg_videos = _pick(p["bg_videos"], assets.list_bg_videos(pd.root), allow_empty=True)
    # Gambar bg kosong boleh jika video bg dipilih (video menjadi sumber latar).
    bg_names = _pick(p["bg_files"], assets.list_bgs(pd.root),
                      allow_empty=bool(bg_videos) or p.get("bg_source") == "2d" or p.get("bg_mix") in ("card", "collage"))
    # Video background juga boleh dipilih sebagai bg scene (gabung ke daftar bg yang tersedia untuk AI).
    for v in bg_videos:
        if v not in bg_names:
            bg_names.append(v)
    return bg_videos, bg_names


_STYLE_KEYS = ("title_font", "title_effect", "title_style", "title_duration", "title_pause_before",
               "title_pause_after", "transition_in", "transition_dir", "transition_duration", "transition_sfx",
               "title_transition", "title_transition_duration", "title_transition_sfx",
               "bg_frame_mode", "bg_fps", "frame_transition", "frame_transition_duration", "frame_sfx",
               "area_effect", "text_pos", "title_pos", "title_size", "effects")


# Field gaya yang dipilih AI saat draft (style_ai). Dengan ai_style aktif, isian gaya dari UI TIDAK menimpa pilihan AI
# (di UI semua field gaya selalu berisi nilai bawaan, jadi tidak bisa dibedakan dari pilihan sengaja pengguna).
_AI_STYLE_KEYS = frozenset(_STYLE_KEYS) - {"bg_frame_mode", "bg_fps"}


def _merge_scene_hints(story, hints, pd, ai_style=False):
    """Sisipkan isian scene dari UI ke hasil AI. Scene tambahan buatan AI mewarisi gaya
    (judul, transisi, cinematic) dari scene terakhir yang diisi pengguna, supaya seragam.
    ai_style=True: gaya (font, transisi, efek suara, cinematic, ...) tetap pilihan AI; hanya teks/judul/bg/bgm dan
    pengaturan animasi background dari UI yang dipakai."""
    # Sisipkan judul per-scene dari UI (scene_hints) ke output AI,
    # supaya kartu judul per-scene tampil sesuai yang diisi di UI.
    # Jika UI tidak mengisi title, generate otomatis dari teks scene
    # (kalimat pertama) supaya renderer selalu punya title per scene.
    for i, sc in enumerate(story.get("scenes", [])):
        if i < len(hints):
            # Ada petunjuk dari UI: kartu judul scene HANYA jika deskripsinya diisi di UI.
            # (Tidak ada lagi pembuatan otomatis dari kalimat pertama; judul dari AI dibuang.)
            sc["title"] = str(hints[i].get("title") or "").strip()
        # Tanpa petunjuk scene dari UI (murni AI): judul dari AI dipertahankan apa adanya.

        # (3) Gambar kartu judul scene: pilihan per scene dari UI, atau bergilir dari
        # daftar khusus scene (scene_title_images). Kosong = kartu memakai bg scene.
        # Tidak memakai gambar pre-roll/intro global.
        if sc.get("title") and i < len(hints):
            hint_img = os.path.basename(str(hints[i].get("title_image") or ""))
            if hint_img and (pd.title / hint_img).is_file():
                sc["title_image"] = hint_img
        for _k in ("title_effect", "title_style", "title_font",
                   "transition_in", "transition_dir", "bgm",
                   "bg_frame_mode", "frame_transition", "frame_sfx", "title_transition",
                   "title_transition_sfx", "transition_sfx", "area_effect", "text_pos", "title_pos", "title_size",
                   "open_mode", "open_anim", "open_quote"):  # style & transisi per scene dari UI
            if ai_style and _k in _AI_STYLE_KEYS:
                continue
            if i < len(hints) and str(hints[i].get(_k) or "").strip():
                sc[_k] = str(hints[i][_k]).strip()
        if not ai_style and i < len(hints) and hints[i].get("ambience"):     # suara latar yang diisi pengguna di UI
            sc["ambience"] = assets.clean_ambience(hints[i]["ambience"])
        if i < len(hints) and hints[i].get("title_duration") and not (ai_style and "title_duration" in _AI_STYLE_KEYS):
            try:
                sc["title_duration"] = float(hints[i]["title_duration"])
            except (TypeError, ValueError):
                pass

        # Pengaturan animasi per scene dari UI (fps bg, lipsync bg) -> scene
        for _k in ("bg_fps", "transition_duration", "title_pause_before", "title_pause_after",
                   "frame_transition_duration", "title_transition_duration"):
            if ai_style and _k in _AI_STYLE_KEYS:
                continue
            if i < len(hints) and hints[i].get(_k):
                try:
                    sc[_k] = float(hints[i][_k])
                except (TypeError, ValueError):
                    pass
        if i < len(hints) and hints[i].get("bg_lipsync"):
            sc["bg_lipsync"] = True

        # Sisipkan efek visual dari UI (vignette, glow) ke scene
        if not ai_style and i < len(hints) and hints[i].get("effects"):
            try:
                sc["effects"] = hints[i]["effects"]
            except (TypeError, ValueError):
                pass
    assets.fill_scene_title_images(pd.root, story.get("scenes"))   # aturan baku judul_scene_<n> (hanya yang masih kosong)
    style_src = hints[-1] if hints and not ai_style else None
    if style_src:
        for sc in story.get("scenes", [])[len(hints):]:
            for k in _STYLE_KEYS:
                if style_src.get(k) not in (None, ""):
                    sc[k] = copy.deepcopy(style_src[k])
    return story


def _draft_story(p, pd, progress_cb=None):
    """Buat draft cerita (daftar scene) dengan AI. Tidak merender apa pun."""
    bg_videos, bg_names = _prepare_names(p, pd)
    # Map nama bg -> path lengkap (ukuran asli bg) untuk analisis visual
    bg_map = {}
    bg_paths = []
    for bn in bg_names:
        bp = assets.find_bg(pd.root, bn)
        if bp:
            bg_map[bn] = bp
            bg_paths.append(bp)

    # Urutan bg per scene sesuai scene_hints (setiap scene pakai bg yang berbeda)
    scene_bg_paths = []
    for s in p["scenes"]:
        bp = assets.find_bg(pd.root, s.get("bg", "")) if s.get("bg") else None
        if bp:
            scene_bg_paths.append(bp)

    # AI ikut memilih gaya video (transisi, efek suara, cinematic, font, gaya font, ...) bila ai_style aktif.
    ai_style = bool(p.get("ai_style", True)) or bool(style_presets.get(p.get("style_preset")))
    style_catalog = _style_catalog(pd) if ai_style else None

    warnings = []
    try:
        story = story_gen.generate_story(
            p["theme"],
            bg_names=bg_names, scene_hints=p["scenes"],
            bg_map=bg_map,
            scene_bg_paths=scene_bg_paths,
            gemini_api_key=p.get("gemini_api_key") or None,
            gemini_model="gemini-3.5-flash-lite",
            aistudio_api_key=p.get("aistudio_api_key") or None,
            progress_cb=progress_cb or (lambda msg, pct: None),
            warn_cb=warnings.append,
            style_catalog=style_catalog,
            style_preset=p.get("style_preset") or None,
            sentences_per_scene=p.get("sentences_per_scene") or None,
            script_format=p.get("script_format") or None,
            web_search=bool(p.get("web_search")),
            reference_text=p.get("reference_text") or None,
            web_sources_out=p.setdefault("web_sources", []))
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Gagal generate cerita AI: {e}") from e
    return _merge_scene_hints(story, p["scenes"], pd, ai_style=ai_style), warnings


def _style_catalog(pd):
    """Katalog nilai gaya yang valid (font di assets/fonts, SFX global, BGM global, preset suara) untuk AI dan preset gaya."""
    fonts_dir = ASSETS / "fonts"
    font_files = sorted(f.name for f in fonts_dir.iterdir()
                        if f.suffix.lower() in (".ttf", ".otf")) if fonts_dir.is_dir() else []
    return style_ai.style_catalog(font_files, assets.list_sfx(pd.root), assets.list_bgms())


def _clean_cast(raw):
    """Pemeran dialog dari UI/JSON: {nama: {"voice", "preset"}} -> dibersihkan (nama valid, maksimal 8 entri)."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for name, v in raw.items():
        nm = dialog.canon(name)
        if not nm or not dialog.MARK_RE.fullmatch(f"[{nm}]") or not isinstance(v, dict):
            continue
        voice = str(v.get("voice") or "").strip()[:80]
        preset = str(v.get("preset") or "").strip()
        preset = tts_presets.normalize(preset) if preset else ""
        if voice or preset:
            out[nm] = {"voice": voice, "preset": preset}
        if len(out) >= 8:
            break
    return out


def _make_story(p, bg_names, scene_titles):
    """Daftar scene final dari UI -> dict cerita siap render (dipakai render penuh dan preview)."""
    story = {"title": p["theme"] or "Cerita", "scenes": copy.deepcopy(p["scenes"])}
    # Gambar kartu judul per scene yang tidak diisi dibagikan bergilir oleh sanitize_story.
    story["title_images"] = scene_titles
    story = assets.sanitize_story(story, bg_names)
    if not story["scenes"]:
        raise RuntimeError("Semua scene kosong. Isi teks minimal satu scene.")

    # Suara pilihan UI (engine + voice) dipakai persis seperti saat tombol tes suara:
    # buang suara bawaan di root/scene yang akan menimpa pilihan itu.
    if p.get("tts_voice"):
        story.pop("voice", None)
        for _sc in story.get("scenes", []):
            _sc.pop("voice", None)

    if p.get("tts_cast"):
        story["cast"] = _clean_cast(p["tts_cast"])      # pemeran dialog: suara per pembicara bernama
    for sc in story["scenes"]:
        sc.pop("title_bg", None)          # background judul animasi (video/frame) sudah dihapus: judul = gambar diam
        sc.pop("title_bg_fps", None)
        sc["effects"] = _norm_effects(sc.get("effects"))
        # Sumber background global menimpa isian per scene (tidak boleh campur 2D / non-2D dalam satu video).
        sc["bg_source"] = p["bg_source"]
        sc["bg_mix"] = p.get("bg_mix") if p["bg_source"] == "file" else "off"
        sc["bg2d_palette"] = p["bg2d_palette"]
        sc["bg2d_style"] = p["bg2d_style"]
        sc["bg2d_board_theme"] = p["bg2d_board_theme"]
        sc["bg2d_text_anim"] = p.get("bg2d_text_anim") or ""
        sc["bg2d_counter"] = p.get("bg2d_counter") or ""
        sc["bg2d_slide"] = p.get("bg2d_slide") or ""
        sc["bg2d_frame"] = p.get("bg2d_frame") or ""
        sc["bg2d_steps"] = p.get("bg2d_steps") or ""
        sc["bg2d_enter"] = p.get("bg2d_enter") or ""      # kartu papan 2D: selalu
        # kartu judul quote: efek masuk hanya jika transisi awal = tanpa transisi
        sc["title_card_enter"] = (p.get("bg2d_enter") or "") if str(p.get("open_transition") or "none") == "none" else ""
        sc["bg2d_post"] = p.get("bg2d_post") or ""
        sc["bg2d_dim"] = p.get("bg2d_dim", 0.4)      # redup latar gambar/video di bawah papan (bg_mix=backdrop)
        sc["collage_opts"] = p.get("collage") or {}      # kolase objek: gaya masuk / gerak bawaan + latar
        sc["story_opts"] = p.get("story") or {}          # cerita 2D: lokasi, waktu, intensitas, perencana
        sc["script_format"] = p.get("script_format") or ""
        if p["bg_source"] == "2d":
            sc["title_image"] = ""
    return story


def _build_cmd(p, story_path, out_path, titles):
    """Argumen main.py dari parameter render (dipakai render penuh dan preview)."""
    pd = p["pd"]
    cmd = [sys.executable, "-u", "main.py", str(story_path),
           "--size", p["size"], "--fps", str(p["fps"]), "--out", str(out_path),
           "--project-root", str(pd.root)]
    cmd += ["--bg-mix", (p.get("bg_mix") or "off") if p["bg_source"] == "file" else "off"]
    cmd += ["--bg-source", p["bg_source"], "--bg2d-palette", p["bg2d_palette"],
            "--bg2d-style", p["bg2d_style"]]
    if p.get("bg2d_board_theme"):
        cmd += ["--bg2d-board-theme", p["bg2d_board_theme"]]
    # Efek kartu masuk (hook, intro, ringkasan) hanya jika transisi awal = tanpa transisi
    if p.get("bg2d_enter") and str(p.get("open_transition") or "none") == "none":
        cmd += ["--card-enter", p["bg2d_enter"]]
    if p.get("hook_mode") and p["hook_mode"] != "off":
        cmd += ["--hook-mode", p["hook_mode"], "--hook-anim", p.get("hook_anim") or "word"]
        if p.get("hook_text"):
            cmd += ["--hook-text", p["hook_text"]]
        if p.get("hook_duration"):
            cmd += ["--hook-duration", str(p["hook_duration"])]
    if p.get("cold_open"):
        cmd += ["--cold-open"]
    _cpt = script_formats.concept_for(p.get("script_format")) or p.get("concept")   # format naskah menentukan konsep otomatis
    if _cpt and _cpt != "off":
        cmd += ["--concept", _cpt]
    if p.get("recap_mode") and p["recap_mode"] != "off":
        cmd += ["--recap-mode", p["recap_mode"]]
        if p.get("recap_points"):
            cmd += ["--recap-points", p["recap_points"]]
        if p.get("recap_title"):
            cmd += ["--recap-title", p["recap_title"]]
    if p.get("open_mode") and p["open_mode"] != "title":
        cmd += ["--open-mode", p["open_mode"], "--open-anim", p.get("open_anim") or "fade"]
    if p["intro_text"]:
        cmd += ["--intro-text", p["intro_text"]]
        if p["intro_duration"] is not None:  # None = otomatis sesuai panjang teks (main.py)
            cmd += ["--intro-duration", str(p["intro_duration"])]
        if p.get("intro_style"):
            cmd += ["--intro-style", str(p["intro_style"])]
        if p.get("intro_anim"):
            cmd += ["--intro-anim", str(p["intro_anim"])]
        if p.get("typing_sound"):
            cmd += ["--typing-sound"]
            cmd += ["--typing-sound-volume", str(p.get("typing_sound_volume", 0.6))]
        if p.get("intro_quote") is not None:   # None = bawaan (semua aktif); [] = teks polos
            cmd += ["--intro-quote", ",".join(p["intro_quote"]) or "none"]
        if p.get("intro_bg") in ("bubble", "splash", "torn", "sticky", "brush", "comic", "glass", "fire", "blood"):   # latar bentuk di belakang teks
            cmd += ["--intro-bg", p["intro_bg"]]
        if p.get("intro_font_pct"):            # kosong = otomatis sesuai jumlah karakter
            cmd += ["--intro-font-pct", str(p["intro_font_pct"])]
    # Opsi di bawah berlaku SELALU (sebelumnya salah masuk blok intro_text, sehingga
    # style highlight, transisi, dan BGM hilang bila judul intro kosong).
    if p.get("highlight_style"):
        cmd += ["--highlight-style", str(p["highlight_style"])]
    cmd += ["--intro-transition", str(p.get("intro_transition", "fade"))]
    cmd += ["--intro-pause-before", str(p["intro_pause_before"]),
            "--intro-pause-after", str(p["intro_pause_after"]),
            "--end-pause", str(p["end_pause"]),
            "--open-transition", p["open_transition"],
            "--open-transition-duration", str(p["open_transition_duration"]),
            "--sfx-volume", str(p["sfx_volume"]),
            "--sentence-pause", str(p.get("sentence_pause", "dynamic")),
            "--pause-scale", str(p.get("pause_scale", 1.0)),
            "--tts-unit", str(p.get("tts_unit", "scene"))]
    if p.get("open_sfx"):
        cmd += ["--open-sfx", p["open_sfx"]]
    if p.get("bgm"):
        cmd += ["--bgm", str(p["bgm"])]
        cmd += ["--bgm-volume", str(p.get("bgm_volume", 0.20))]
        cmd += ["--bgm-fade-in", str(p.get("bgm_fade_in", 1.0))]
        cmd += ["--bgm-fade-out", str(p.get("bgm_fade_out", 2.5))]
        if p.get("bgm_ducking"):
            cmd += ["--bgm-ducking", "--bgm-duck-depth", str(p.get("bgm_duck_depth", 12.0)),
                    "--bgm-duck-hold", str(p.get("bgm_duck_hold", 0.6))]
    if titles:
        cmd += ["--title-images", ",".join(titles), "--title-duration", str(p["title_duration"])]
    # Efek gambar intro / judul pre-roll: cinematic + animasi area AI.
    cmd += ["--intro-effects", json.dumps(_norm_effects(p.get("intro_effects")), ensure_ascii=False),
            "--intro-area-effect", p.get("intro_area_effect") or "auto"]
    if (p.get("stickers") or {}).get("mode", "off") != "off":
        cmd += ["--stickers", json.dumps(p["stickers"], ensure_ascii=False)]
    if p.get("tts_engine"):
        cmd += ["--tts-engine", str(p["tts_engine"])]
    if p.get("tts_voice"):
        cmd += ["--voice", str(p["tts_voice"])]
    if p.get("tts_preset"):
        cmd += ["--tts-preset", str(p["tts_preset"])]
    if p.get("narasi_font"):
        cmd += ["--narasi-font", str(p["narasi_font"])]
    if p.get("intro_font"):
        cmd += ["--intro-font", str(p["intro_font"])]
    if p.get("quote_style"):
        cmd += ["--quote-style", str(p["quote_style"])]
    if p.get("emphasis_style"):
        cmd += ["--emphasis-style", str(p["emphasis_style"])]
    if p.get("emphasis_color"):
        cmd += ["--emphasis-color", str(p["emphasis_color"])]
    if p.get("narasi_display"):
        cmd += ["--narasi-display", str(p["narasi_display"])]
    if p.get("keypop_style"):
        cmd += ["--keypop-style", str(p["keypop_style"])]
    return cmd


def run_generate_and_render(p):
    """Bangun cerita (AI atau scene manual), sinkronkan dengan aset, lalu render via main.py."""
    pd = p["pd"]
    global last_story_path
    global _render_proc, _render_cancelled
    try:
        BUILD.mkdir(parents=True, exist_ok=True)
        pd.output.mkdir(parents=True, exist_ok=True)
        pd.stories.mkdir(parents=True, exist_ok=True)
        _render_proc = None
        _render_cancelled = False
        out_name = p["out_name"]
        out_path = pd.output / out_name

        bg_videos, bg_names = _prepare_names(p, pd)
        titles = [t for t in (os.path.basename(str(x)) for x in p["title_images"])
                  if (pd.title / t).is_file()]
        # Media judul opening yang dipilih dari UI: HANYA gambar diam (video / folder animasi tidak didukung untuk
        # judul). Daftar aset memakai nama TANPA ekstensi, sedangkan main.py --title-images butuh nama file asli,
        # jadi di sini dicari file gambar sebenarnya. Media pilihan ditaruh PALING DEPAN
        # (dengan intro_text hanya media pertama yang jadi latar judul).
        picked = []
        nm = os.path.basename(str(p.get("title_bg") or "")).strip()
        if nm:
            path = assets.find_bg(pd.root, nm)
            if path:
                picked.append(os.path.basename(path))
            else:
                print(f"[title] gambar judul '{nm}' tidak ditemukan di assets/bg (video / animasi tidak didukung)", flush=True)
        titles = picked + [t for t in titles if t not in picked]
        scene_titles = [t for t in (os.path.basename(str(x)) for x in p["scene_title_images"])
                        if (pd.title / t).is_file()]
        if p["bg_source"] == "2d":
            # Sumber 2D global: kartu judul scene dan background intro digambar otomatis (kata kunci tema);
            # media judul dari aset diabaikan walau masih tersisa di form.
            titles, scene_titles = [], []

        # Daftar scene dari UI adalah FINAL: dipakai apa adanya, tanpa AI dan tanpa pengaturan global.
        # (Draft scene dibuat lewat /api/story-draft, lalu diedit di tab Scene.)
        story = _make_story(p, bg_names, scene_titles)

        story_path = pd.stories / f"{out_name.rsplit('.', 1)[0]}.json"
        story_path.write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
        last_story_path = story_path
        n_scenes = len(story["scenes"])
        _set(message=f"Cerita siap ({n_scenes} scene), menyiapkan suara...", progress=70)

        cmd = _build_cmd(p, story_path, out_path, titles) + ["--scene-cache"]   # scene tak berubah dibaca dari cache

        env = dict(os.environ, PYTHONUNBUFFERED="1")
        _render_proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", bufsize=1, env=env)
        tail = deque(maxlen=25)
        for line in _render_proc.stdout:  # '\r' juga dianggap pemisah baris (universal newlines)
            line = line.strip()
            if not line:
                continue
            # Cek permintaan batal dari endpoint /api/cancel
            if _render_cancelled:
                try:
                    _render_proc.terminate()
                except Exception:
                    pass
                break
            tail.append(line)
            m = _PROG_SCENE.search(line)
            if m:
                n = int(m.group(1))
                _set(message=f"Menyiapkan suara scene {n}/{n_scenes}...",
                     progress=30 + int(15 * min(n, n_scenes) / max(n_scenes, 1)))
            m = _PROG_FRAME.search(line)
            if m:
                done, total = int(m.group(1)), max(int(m.group(2)), 1)
                _set(message=f"Render frame {done}/{total}...",
                     progress=min(99, 45 + int(54 * done / total)))
        _render_proc.wait()

        if _render_cancelled:
            _set(error="Render dibatalkan oleh pengguna.", message="Dibatalkan", progress=100)
            return

        if _render_proc.returncode != 0:
            err = "\n".join(tail) or "Gagal render"
            print(f"[render error] {err}", flush=True)
            _set(error=err, message="Gagal render video", progress=100)
            return
        if not out_path.is_file():
            _set(error="Render selesai tetapi file output tidak ditemukan.",
                 message="Gagal render video", progress=100)
            return

        _set(message="Selesai!", progress=100, output=out_name)

    except Exception as e:  # noqa: BLE001
        print(f"[job error] {e}", flush=True)
        _set(error=str(e), message="Terjadi kesalahan", progress=100)
    finally:
        render_status["running"] = False


# ---------------------------------------------------------------- upload

def _save_image(file, target, mode, max_side):
    """Validasi file benar-benar gambar, perbaiki rotasi EXIF (foto HP), kecilkan, simpan sebagai PNG."""
    _save_image_from(file.stream, target, mode, max_side)


def _save_image_from(stream, target, mode, max_side):
    """Sama dengan _save_image, tapi dari stream/BytesIO apa pun (dipakai upload dan generator AI)."""
    try:
        im = ImageOps.exif_transpose(Image.open(stream)).convert(mode)
    except Exception as e:  # noqa: BLE001
        raise ValueError("File bukan gambar yang valid (pakai PNG/JPG/WEBP).") from e
    im.thumbnail((max_side, max_side))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    im.save(tmp, "PNG")
    tmp.replace(target)


def _is_object_name(name):
    """Aset objek kolase: obj_scene_<n>_<k> (satu objek satu gambar, harus transparan)."""
    return bool(re.fullmatch(r"obj_scene_\d+_\d+", str(name or "")))


def _save_object_image(stream, target, max_side=1280):
    """Simpan aset objek kolase sebagai PNG RGBA: transparansi asli dipertahankan; gambar berlatar polos dipotong otomatis."""
    try:
        im = ImageOps.exif_transpose(Image.open(stream))
        im.load()
    except Exception as e:  # noqa: BLE001
        raise ValueError("File bukan gambar yang valid (pakai PNG/JPG/WEBP).") from e
    note = ""
    if cutout.has_alpha(im):
        im = im.convert("RGBA")
    else:
        im = cutout.cutout(im)
        note = "latar polos dipotong otomatis" if im.getchannel("A").getextrema()[0] < 255 else "latar tidak terdeteksi (gambar tidak dipotong; pakai PNG transparan)"
    im.thumbnail((max_side, max_side))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    im.save(tmp, "PNG")
    tmp.replace(target)
    return note


def _handle_upload(ftype):
    pd = _pd()
    raw_name = request.form.get("name", "").strip()
    obj_note = ""
    file = request.files.get("file")
    if not file:
        return jsonify({"ok": False, "error": "file wajib diisi"}), 400
    if not raw_name:
        raw_name = os.path.splitext(file.filename or "")[0]
    name = assets.safe_name(raw_name)

    try:
        if ftype == "bg":
            target = pd.bg / f"{name}.png"
            for e in assets.IMG_EXT:  # buang duplikat nama sama beda ekstensi
                old = pd.bg / f"{name}{e}"
                if old.exists() and old != target:
                    old.unlink()
            if _is_object_name(name):      # objek kolase: alpha dipertahankan (tidak diratakan ke RGB)
                obj_note = _save_object_image(file.stream, target)
            else:
                _save_image(file, target, "RGB", 1920)
            for e in assets.VIDEO_EXT:  # video bernama sama + cache framenya dibuang (gambar baru yang dipakai)
                oldv = pd.bg / f"{name}{e}"
                if oldv.is_file():
                    oldv.unlink()
                    _purge_video_cache(oldv)
            used, fname = name, target.name
        elif ftype == "title":
            target = pd.title / f"title_{name}.png"
            _save_image(file, target, "RGB", 1920)
            used, fname = target.name, target.name
        else:
            return jsonify({"ok": False, "error": "type harus 'bg' atau 'title'"}), 400
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    # name = nama yang dipakai AI/renderer (sudah dinormalisasi); path hanya info
    return jsonify({"ok": True, "type": ftype, "name": used, "file": fname, "path": str(target), **({"note": obj_note} if obj_note else {})})


@app.route("/api/upload", methods=["POST"])
def api_upload():
    """Upload background ('bg') atau gambar judul ('title')."""
    return _handle_upload(request.form.get("type", "").strip())


@app.route("/api/image-styles")
def api_image_styles():
    """Daftar gaya gambar AI (realistik, ilustrasi, sketsa, ...) untuk dropdown UI."""
    return jsonify({"ok": True, "styles": imagegen.style_list()})


def _load_ref_image(pd, ref_file, max_side=1024):
    """Muat gambar referensi dari aset projek sebagai bytes PNG (sisi terpanjang <= max_side), atau None bila belum ada.

    ref_file memakai penamaan sama seperti 'file' di item prompt:
      'anim_scene_2/bg_0.png' -> assets/bg/anim_scene_2/bg_0.png; 'bg_scene_2' -> assets/bg/bg_scene_2.* lalu assets/ref/bg_scene_2.*
    """
    ref_file = str(ref_file or "").strip().replace("\\", "/")
    if not ref_file:
        return None
    cands = []
    m = re.fullmatch(r"([\w\-]+)/bg_(\d+)\.png", ref_file)
    if m:
        cands.append(pd.bg / assets.safe_name(m.group(1)) / f"bg_{int(m.group(2))}.png")
    else:
        stem = assets.safe_name(os.path.splitext(ref_file)[0], default="")
        if stem:
            for folder in (pd.bg, pd.ref):
                cands.extend(folder / f"{stem}{e}" for e in assets.IMG_EXT)
    for p in cands:
        if p.is_file():
            try:
                with Image.open(p) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((max_side, max_side))
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    return buf.getvalue()
            except Exception:  # noqa: BLE001
                return None
    return None


def _load_entity_image(pd, name, max_side=768):
    """Bytes PNG gambar aset cerita (assets/entities) untuk dipakai sebagai referensi, atau None bila belum ada."""
    name = str(name or "").strip()
    if not name:
        return None
    p = assets.find_entity(pd.root, name)
    if not p:
        return None
    try:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            im.save(buf, "PNG")
            return buf.getvalue()
    except Exception:  # noqa: BLE001
        return None


_ENTITY_GROUPS = ("character", "location", "prop")
_ENTITY_GROUP_EN = {"character": "character", "location": "location", "prop": "prop"}


def _open_entity_pil(pd, name, max_side=768):
    """Gambar aset cerita sebagai PIL RGB (sisi terpanjang <= max_side), atau None bila belum ada / rusak."""
    name = str(name or "").strip()
    p = assets.find_entity(pd.root, name) if name else None
    if not p:
        return None
    try:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((max_side, max_side))
            return im.copy()
    except Exception:  # noqa: BLE001
        return None


def _compose_entity_sheet(items, etype):
    """Gabung beberapa gambar aset sejenis jadi SATU lembar acuan, tiap gambar diberi label nama (digambar dengan kode, bukan AI).

    items: [(nama, PIL.Image RGB)]. Karakter/properti: sel persegi, maks 3 kolom; lokasi: sel 16:9, maks 2 kolom. Hasil: bytes PNG."""
    n = len(items)
    cw, ch = (512, 288) if etype == "location" else (384, 384)
    cols = min(n, 2 if etype == "location" else 3)
    rows = -(-n // cols)
    pad, bar = 12, 44
    sheet = Image.new("RGB", (cols * (cw + pad) + pad, rows * (ch + bar + pad) + pad), (238, 238, 238))
    draw = ImageDraw.Draw(sheet)
    font_path = ASSETS / "fonts" / "Poppins-Bold.ttf"

    def _font(size):
        try:
            return ImageFont.truetype(str(font_path), size)
        except Exception:  # noqa: BLE001
            return ImageFont.load_default()

    for i, (name, im) in enumerate(items):
        x = pad + (i % cols) * (cw + pad)
        y = pad + (i // cols) * (ch + bar + pad)
        draw.rectangle([x, y, x + cw - 1, y + ch + bar - 1], fill=(255, 255, 255), outline=(190, 190, 190))
        pic = ImageOps.contain(im, (cw, ch))
        sheet.paste(pic, (x + (cw - pic.width) // 2, y + (ch - pic.height) // 2))
        label = str(name or "").strip()[:40] or f"#{i + 1}"
        size = 26
        f = _font(size)
        while size > 12 and draw.textlength(label, font=f) > cw - 12:
            size -= 2
            f = _font(size)
        tw = draw.textlength(label, font=f)
        draw.text((x + (cw - tw) / 2, y + ch + (bar - size) / 2 - 2), label, font=f, fill=(30, 30, 30))
    buf = io.BytesIO()
    sheet.save(buf, "PNG")
    return buf.getvalue()


def _entity_refs_and_notes(pd, raw, max_refs=2, used=None):
    """Dari daftar aset scene ([{type,name,desc,file}], urutan penting: karakter dulu) -> (gambar acuan, catatan teks).

    Aset sejenis (karakter / lokasi / properti) digabung jadi SATU lembar acuan berlabel nama, jadi satu jenis hanya memakai satu slot
    gambar (maks max_refs slot; sisa slot dipakai frame sebelumnya). Jenis yang hanya punya satu gambar dilampirkan apa adanya.
    Catatan teks: deskripsi aset yang tidak terlampir gambarnya (maks 5) + keterangan isi tiap lembar."""
    items = []
    for e in (raw if isinstance(raw, list) else [])[:8]:
        if not isinstance(e, dict):
            continue
        et = str(e.get("type") or "").strip()
        items.append({
            "name": str(e.get("name") or "").strip()[:60],
            "desc": " ".join(str(e.get("desc") or "").split())[:260],
            "type": et,
            "gtype": et if et in _ENTITY_GROUPS else "prop",
            "file": str(e.get("file") or "").strip(),
            "has_img": False,
        })
    imgs, sheet_notes = [], []
    for gtype in _ENTITY_GROUPS:
        if len(imgs) >= max_refs:
            break
        members = []
        for it in items:
            if it["gtype"] == gtype and it["file"]:
                im = _open_entity_pil(pd, it["file"])
                if im is not None:
                    members.append((it, im))
        if not members:
            continue
        if len(members) == 1:
            buf = io.BytesIO()
            members[0][1].save(buf, "PNG")
            imgs.append(buf.getvalue())
        else:
            imgs.append(_compose_entity_sheet([(it["name"] or it["file"], im) for it, im in members], gtype))
            labels = ", ".join(it["name"] or it["file"] for it, _ in members)
            sheet_notes.append(f"one reference sheet shows several {_ENTITY_GROUP_EN[gtype]}s, each picture labeled with its name ({labels}): "
                               f"match every labeled {_ENTITY_GROUP_EN[gtype]} exactly (the labels are for identification only, never draw them)")
        for it, _ in members:
            it["has_img"] = True
            if used is not None:
                used.append(it["file"])      # nama aset yang benar-benar terlampir (untuk pesan di UI)
    notes = list(sheet_notes)
    count = 0
    for it in items:
        # aset yang gambarnya terlampir tidak diulang deskripsinya di prompt (identitas sudah dari gambar referensi)
        if it["name"] and it["desc"] and count < 5 and not it["has_img"]:
            notes.append(f"{it['name']}" + (f" ({it['type']})" if it["type"] else "") + f": {it['desc']}")
            count += 1
    return imgs, notes


def _scene_number(name):
    """Ambil angka scene dari nama target, mis. 'bg_scene_3' -> 3, 'anim_scene_2/bg_0.png' -> 2."""
    m = re.search(r"scene_(\d+)", str(name or ""))
    return int(m.group(1)) if m else None


def _prev_scene_bg_bytes(pd, target_name):
    """Bytes background scene N-1 untuk target scene N, atau None (scene pertama / belum ada).

    Urutan pencarian:
      1. bg statis scene sebelumnya: bg_scene_{N-1}.* di assets/bg
      2. jika target frame animasi anim_scene_X/bg_K.png: frame terakhir folder animasi scene sebelumnya (anim_scene_{X-1}/bg_*.png tertinggi)
      3. fallback: file bg_scene_*.png flat dengan angka scene < N tertinggi di assets/bg
    """
    name = str(target_name or "").strip().replace("\\", "/")
    n = _scene_number(name)
    if not n or n <= 1:
        return None
    prev = n - 1
    cands = [pd.bg / f"bg_scene_{prev}{e}" for e in assets.IMG_EXT]
    mm = re.fullmatch(r"([\w\-]+)/bg_(\d+)\.png", name)
    if mm:
        folder = mm.group(1)
        m2 = re.match(r"(.*)_(\d+)$", folder)
        if m2:
            prev_dir = pd.bg / f"{m2.group(1)}_{int(m2.group(2)) - 1}"
            if prev_dir.is_dir():
                frames = sorted(prev_dir.glob("bg_*.png"))
                if frames:
                    cands.append(frames[-1])
    best = None
    for p in pd.bg.glob("bg_scene_*.png"):
        m3 = re.search(r"scene_(\d+)", p.name)
        if m3 and int(m3.group(1)) < n:
            if best is None or int(m3.group(1)) > int(best[0]):
                best = (m3.group(1), p)
    if best:
        cands.append(best[1])
    for p in cands:
        if p.is_file():
            try:
                with Image.open(p) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((1024, 1024))
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    return buf.getvalue()
            except Exception:  # noqa: BLE001
                return None
    return None


@app.route("/api/generate-image", methods=["POST"])
def api_generate_image():
    """Buat gambar dengan AI (rantai Nawaku -> AI Studio, diatur di .env) dari satu prompt, lalu otomatis simpan ke aset projek.

    Dipakai tombol "Buat gambar" di hasil "Prompt gambar/video (AI)" tab Scene. JSON:
      prompt (wajib), aspect ('9:16' bawaan | '16:9' | '1:1' | '3:4' | '4:3'),
      style (opsional, id dari /api/image-styles; kosong/'auto' = ikut prompt), dan salah satu:
      - file: nama target persis seperti di item prompt. Aturan:
          'anim_scene_2/bg_0.png' -> frame animasi (assets/bg/anim_scene_2/bg_0.png)
          'judul_scene_2' / 'judul_intro' -> gambar judul (title_<nama>.png)
          'bg_scene_2' -> background gambar diam (bg_scene_2.png)
          '*.mp4' -> ditolak (itu prompt video, bukan gambar)
        Nama yang sama ditimpa (membuat ulang hasil sebelumnya).
      - type ('bg'|'title') + name (opsional): mode umum, nama yang sudah ada tidak ditimpa (diberi akhiran _2, _3, ...).
    """
    pd = _pd()
    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"ok": False, "error": "Prompt gambar kosong"}), 400
    aspect = str(data.get("aspect") or "9:16").strip()
    if aspect not in imagegen.ASPECTS:
        aspect = "9:16"

    # --- tentukan target simpan (sebelum memanggil API berbayar, supaya input salah ditolak gratis)
    file = str(data.get("file") or "").strip().replace("\\", "/")
    overwrite = bool(file)
    folder = idx = None
    is_ref = bool(data.get("ref"))      # gambar awal / referensi video: disimpan di assets/ref, bukan assets/bg
    if file:
        m = re.fullmatch(r"([\w\-]+)/bg_(\d+)\.png", file)
        if m:
            ftype, folder, idx = "frame", assets.safe_name(m.group(1)), int(m.group(2))
            base = folder
        elif os.path.splitext(file)[1].lower() in assets.VIDEO_EXT:
            return jsonify({"ok": False, "error": "Itu prompt video, bukan gambar. Buat videonya di generator video."}), 400
        else:
            base = assets.safe_name(file, default="")
            if not base:
                return jsonify({"ok": False, "error": "Nama file target tidak valid"}), 400
            ftype = "title" if base.startswith("judul_") else ("ref" if is_ref else "bg")
    else:
        ftype = str(data.get("type") or "bg").strip()
        if ftype not in ("bg", "title"):
            return jsonify({"ok": False, "error": "type harus 'bg' atau 'title'"}), 400
        base = assets.safe_name(str(data.get("name") or "").strip(), default="") or f"ai_{int(time.time())}"

    full_prompt = imagegen.apply_style(prompt, data.get("style"))
    if ftype != "title" and "no text" not in prompt.lower():
        full_prompt += "\n\nNo text, no letters, no captions, no watermark, no logo."
    ref_image = _load_ref_image(pd, data.get("ref_file")) if data.get("ref_file") else None
    ref_auto = False
    if ref_image is None and ftype != "title" and not _is_object_name(base):      # objek kolase berdiri sendiri: bukan lanjutan bg scene sebelumnya
        ref_image = _prev_scene_bg_bytes(pd, file or base)
        ref_auto = bool(ref_image)
    # Aset cerita scene ini (karakter/lokasi/properti): gambar aset jadi acuan tambahan (total maks 3 bersama frame/bg sebelumnya),
    # deskripsinya ditambahkan ke prompt supaya tampilan tetap konsisten antar scene.
    entity_refs, ent_instruction = [], None
    ref_names = []
    if ref_image:
        ref_names.append(str(data.get("ref_file") or "").strip() or "gambar scene sebelumnya")
    if data.get("entities"):
        e_imgs, e_notes = _entity_refs_and_notes(pd, data.get("entities"), max_refs=3 - (1 if ref_image else 0), used=ref_names)
        entity_refs = e_imgs
        if e_notes:
            full_prompt += "\n\nKeep these story elements consistent: " + " | ".join(e_notes) + "."
        if e_imgs:
            ent_instruction = imagegen.REF_INSTRUCTION_MULTI
    ref_list = ([ref_image] if ref_image else []) + entity_refs
    gen_info = {}
    try:
        raw = imagegen.generate_image(
            full_prompt,
            aspect=aspect,
            nawaku_key=str(data.get("nawaku_api_key") or "").strip() or None,
            aistudio_key=str(data.get("aistudio_api_key") or "").strip() or None,
            ref_image=ref_list or None,
            ref_instruction=ent_instruction,
            info=gen_info,
        )
    except imagegen.ImageGenError as e:
        return jsonify({"ok": False, "error": str(e)}), 502
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"Gagal membuat gambar: {e}"}), 500

    pd.bg.mkdir(parents=True, exist_ok=True)
    pd.title.mkdir(parents=True, exist_ok=True)
    pd.ref.mkdir(parents=True, exist_ok=True)

    def _taken(n):
        if ftype == "title":
            return (pd.title / f"title_{n}.png").exists()
        return any((pd.bg / f"{n}{e}").exists() for e in (*assets.IMG_EXT, *assets.VIDEO_EXT)) or (pd.bg / n).is_dir()

    if ftype == "frame":
        if (pd.bg / folder).exists() and not (pd.bg / folder).is_dir():
            return jsonify({"ok": False, "error": f"'{folder}' sudah dipakai file, bukan folder animasi"}), 409
        target = pd.bg / folder / f"bg_{idx}.png"
        name = folder
    else:
        name = base
        if not overwrite:
            i = 2
            while _taken(name):
                name, i = f"{base}_{i}", i + 1
        elif ftype == "bg" and (pd.bg / name).is_dir():
            return jsonify({"ok": False, "error": f"'{name}' sudah dipakai folder animasi"}), 409
        target = (pd.title / f"title_{name}.png") if ftype == "title" else ((pd.ref if ftype == "ref" else pd.bg) / f"{name}.png")
        if overwrite and ftype == "ref":
            for e in assets.IMG_EXT:   # buang duplikat nama sama beda ekstensi di folder referensi
                old = pd.ref / f"{name}{e}"
                if old.exists() and old != target:
                    old.unlink()
        if overwrite and ftype == "bg":
            for e in assets.IMG_EXT:   # buang duplikat nama sama beda ekstensi (video dibiarkan)
                old = pd.bg / f"{name}{e}"
                if old.exists() and old != target:
                    old.unlink()
    obj_note = ""
    try:
        if ftype == "bg" and _is_object_name(name):      # objek kolase: latar polos dipotong -> PNG transparan
            obj_note = _save_object_image(io.BytesIO(raw), target)
        else:
            _save_image_from(io.BytesIO(raw), target, "RGB", 1920)
    except ValueError:
        return jsonify({"ok": False, "error": "Gateway mengembalikan data yang bukan gambar valid"}), 502
    used = target.name if ftype == "title" else name
    saved = ("ref/" + target.name) if ftype == "ref" else target.relative_to(pd.bg).as_posix()
    return jsonify({"ok": True, "type": ftype, "name": used, "file": target.name, "saved": saved, "path": str(target),
                    "ref_used": bool(gen_info.get("ref_used")),
                    "ref_names": ref_names if gen_info.get("ref_used") else [],
                    "ref_auto": ref_auto,
                    "note": gen_info.get("note") or obj_note or ("" if ref_image or not data.get("ref_file")
                                                                 else "Gambar referensi belum ada di aset (buat frame/scene sebelumnya dulu); dibuat dari prompt teks saja.")})


# ---------------------------------------------------------------- generate entity image (karakter / lokasi / properti)

_ENTITY_TYPE_PROMPT = {
    "character": "full body / waist-up portrait, neutral standing pose, plain clean background, character reference sheet style, consistent design",
    "location": "wide establishing shot of the location, no people, clear layout, natural lighting",
    "prop": "single object centered, plain clean background, product reference style",
}


def _entity_prompt(etype, desc, style=None):
    base = _ENTITY_TYPE_PROMPT.get(etype, _ENTITY_TYPE_PROMPT["prop"])
    p = f"{base}. {desc.strip()}"
    return imagegen.apply_style(p, style)


@app.route("/api/generate-entity", methods=["POST"])
def api_generate_entity():
    """Buat gambar aset cerita (karakter/lokasi/properti) dengan AI, simpan ke assets/entities/ projek.

    JSON:
      id (opsional), type (character|location|prop), name, desc (wajib, deskripsi visual),
      style (opsional), aspect (opsional; default 1:1 karakter/prop, 16:9 lokasi),
      nawaku_api_key / aistudio_api_key (opsional, sama seperti /api/generate-image),
      ref_entity (opsional: nama aset entitas lain sebagai referensi gaya),
      overwrite (opsional, default true; false = beri nama _2, _3, ... bila sudah ada).
    """
    pd = _pd()
    data = request.get_json(silent=True) or {}
    etype = str(data.get("type") or "prop").strip().lower()
    if etype not in ("character", "location", "prop"):
        return jsonify({"ok": False, "error": "type harus 'character', 'location', atau 'prop'"}), 400

    desc = str(data.get("desc") or "").strip()
    if not desc:
        return jsonify({"ok": False, "error": "desc (deskripsi visual) wajib diisi"}), 400

    raw_id = str(data.get("id") or "").strip()
    raw_name = str(data.get("name") or "").strip()
    base_slug = _slug(raw_id or raw_name or f"entity_{int(time.time())}")
    prefix = {"character": "char", "location": "loc", "prop": "prop"}[etype]
    base = f"{prefix}_{base_slug}"

    default_aspect = "16:9" if etype == "location" else "1:1"
    aspect = str(data.get("aspect") or default_aspect).strip()
    if aspect not in imagegen.ASPECTS:
        aspect = default_aspect

    style = data.get("style")
    prompt = _entity_prompt(etype, desc, style)

    pd.entities.mkdir(parents=True, exist_ok=True)

    ref_image = None
    ref_used = False
    ref_entity = str(data.get("ref_entity") or "").strip()
    if ref_entity:
        ref_path = assets.find_entity(pd.root, ref_entity)
        if ref_path:
            try:
                with Image.open(ref_path) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.thumbnail((1024, 1024))
                    buf = io.BytesIO()
                    im.save(buf, "PNG")
                    ref_image = buf.getvalue()
            except Exception:  # noqa: BLE001
                ref_image = None

    gen_info = {}
    try:
        raw = imagegen.generate_image(
            prompt,
            aspect=aspect,
            nawaku_key=str(data.get("nawaku_api_key") or "").strip() or None,
            aistudio_key=str(data.get("aistudio_api_key") or "").strip() or None,
            ref_image=ref_image,
            info=gen_info,
        )
    except imagegen.ImageGenError as e:
        return jsonify({"ok": False, "error": str(e)}), 502
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"Gagal membuat gambar entitas: {e}"}), 500

    overwrite = bool(data.get("overwrite", True))
    target = pd.entities / f"{base}.png"
    name = base
    if not overwrite:
        i = 2
        while target.exists():
            name = f"{base}_{i}"
            target = pd.entities / f"{name}.png"
            i += 1
    else:
        for e in assets.IMG_EXT:
            old = pd.entities / f"{base}{e}"
            if old.exists() and old != target:
                try:
                    old.unlink()
                except OSError:  # noqa: BLE001
                    pass

    try:
        _save_image_from(io.BytesIO(raw), target, "RGB", 1920)
    except ValueError:
        return jsonify({"ok": False, "error": "Gateway mengembalikan data yang bukan gambar valid"}), 502

    ref_used = bool(gen_info.get("ref_used"))
    return jsonify({
        "ok": True,
        "type": etype,
        "name": name,
        "file": target.name,
        "path": str(target),
        "url": f"/api/entity-image?name={name}",
        "ref_used": ref_used,
        "prompt": prompt,
        "note": gen_info.get("note") or "",
    })


@app.route("/api/latar-ai", methods=["GET", "POST"])
def api_latar_ai():
    """Latar AI projek. POST {mode: "off"|"all"} menyalakan / mematikan; {redraw: true} menghapus latar tersimpan."""
    root = _pd().root
    flag, folder = root / "latar_ai.json", root / "assets" / "latar"
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        if data.get("mode") == "all":
            flag.write_text('["*"]', encoding="utf-8")
        elif data.get("mode") == "off":
            flag.unlink(missing_ok=True)
        if data.get("redraw") is True:
            for f in folder.glob("*.json"):
                f.unlink(missing_ok=True)
    try:
        names = json.loads(flag.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        names = []
    mode = "off" if not isinstance(names, list) or not names else ("all" if "*" in names else "some")
    return jsonify({"ok": True, "mode": mode, "count": len(list(folder.glob("*.json")))})


@app.route("/api/entity-image")
def api_entity_image():
    """Serve gambar aset entitas (karakter/lokasi/properti) dari assets/entities/ projek.

    Query: ?name=<nama tanpa ekstensi atau dengan ekstensi>
    """
    pd = _pd()
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({"ok": False, "error": "name wajib diisi"}), 400
    p = assets.find_entity(pd.root, name)
    if not p or not os.path.isfile(p):
        return jsonify({"ok": False, "error": "Entitas tidak ditemukan"}), 404
    return send_file(p, mimetype="image/png")


@app.route("/api/entity-sheet")
def api_entity_sheet():
    """Pratinjau lembar acuan berlabel (sama dengan yang dilampirkan saat membuat gambar scene) untuk satu jenis aset.

    Query: type=character|location|prop, items=JSON [{"n": nama, "f": file}, ...] (maks 8). Satu gambar -> dikembalikan apa adanya."""
    pd = _pd()
    etype = request.args.get("type", "").strip().lower()
    if etype not in ("character", "location", "prop"):
        return jsonify({"ok": False, "error": "type harus 'character', 'location', atau 'prop'"}), 400
    try:
        raw = json.loads(request.args.get("items", "[]"))
    except ValueError:
        return jsonify({"ok": False, "error": "items bukan JSON valid"}), 400
    members = []
    for it in (raw if isinstance(raw, list) else [])[:8]:
        if not isinstance(it, dict):
            continue
        im = _open_entity_pil(pd, it.get("f"))
        if im is not None:
            members.append((str(it.get("n") or it.get("f") or "").strip()[:60], im))
    if not members:
        return jsonify({"ok": False, "error": "Belum ada gambar aset untuk jenis ini"}), 404
    if len(members) == 1:
        buf = io.BytesIO()
        members[0][1].save(buf, "PNG")
        data = buf.getvalue()
    else:
        data = _compose_entity_sheet(members, etype)
    return send_file(io.BytesIO(data), mimetype="image/png")


# ---------------------------------------------------------------- generate video (AI Studio)
_VIDGEN_JOBS = {}          # job_id -> {phase: busy|done|error, text, saved}
_VIDGEN_LOCK = threading.Lock()


@app.route("/api/generate-video", methods=["POST"])
def api_generate_video():
    """Mulai pembuatan video AI (text-to-video, gateway AI Studio) dari satu prompt; hasil otomatis disimpan ke aset.

    JSON: prompt (wajib), file (target persis seperti item prompt, mis. 'bg_scene_2.mp4' -> assets/bg/bg_scene_2.mp4),
    mode ('t2v' bawaan | 'sfv' = video dari gambar awal; gambar diambil dari aset bg dengan nama sama seperti file).
    Pembuatan memakan waktu lama, jadi berjalan di latar: balas {job_id}; pantau lewat GET /api/generate-video/<job_id>.
    """
    pd = _pd()
    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"ok": False, "error": "Prompt video kosong"}), 400
    file = str(data.get("file") or "").strip().replace("\\", "/")
    base = assets.safe_name(os.path.splitext(file)[0], default="") if file else ""
    if not base:
        base = f"ai_video_{int(time.time())}"
    pd.bg.mkdir(parents=True, exist_ok=True)
    if (pd.bg / base).is_dir():
        return jsonify({"ok": False, "error": f"'{base}' sudah dipakai folder animasi"}), 409
    target = pd.bg / f"{base}.mp4"
    bg_dir = pd.bg
    mode = "sfv" if str(data.get("mode") or "t2v").lower() == "sfv" else "t2v"
    media = None
    if mode == "sfv":   # gambar awal diperiksa sebelum memanggil API berbayar
        src = assets.find_ref(pd.root, base) or next((bg_dir / f"{base}{e}" for e in assets.IMG_EXT if (bg_dir / f"{base}{e}").is_file()), None)
        _prev_clip, _chain, _note, _ref = None, [], "", None
        if not src:
            # Klip lanjutan mode film (bg_scene_<n>_k<k>, k > 1): gambar awal = frame terakhir klip sebelumnya,
            # supaya potongan klip dalam satu scene nyambung (tokoh, posisi, dan cahaya sama).
            _m = re.match(r"^(.*)_k(\d+)$", base)
            if _m and int(_m.group(2)) > 1:
                _kk = int(_m.group(2))
                _prev_clip = assets.find_bg_video(pd.root, f"{_m.group(1)}_k{_kk - 1}")
                _chain = [c for c in (assets.find_bg_video(pd.root, f"{_m.group(1)}_k{j}") for j in range(_kk - 1, 0, -1)) if c][:3]
                _ref = assets.find_ref(pd.root, f"{_m.group(1)}_k1") or next((bg_dir / f"{_m.group(1)}_k1{e}" for e in assets.IMG_EXT if (bg_dir / f"{_m.group(1)}_k1{e}").is_file()), None)
        if not src and not _prev_clip:
            return jsonify({"ok": False, "error": f"Gambar awal '{base}' belum ada di aset. Buat gambarnya dulu (item \"Gambar awal\"), "
                                                   "atau untuk klip lanjutan buat klip sebelumnya dulu."}), 400
        try:
            if _prev_clip:
                pd.ref.mkdir(parents=True, exist_ok=True)
                _out = str(pd.ref / f"{base}_startframe.jpg")      # frame hasil ekstrak = referensi, disimpan di assets/ref (bukan bg)
                if not os.environ.get("GEMINI_API_KEY"):
                    story_gen._load_env()
                _gk = str(data.get("gemini_api_key") or "").strip() or os.environ.get("GEMINI_API_KEY", "")
                # frame awal = frame terakhir yang wajah tokohnya jelas (Gemini Vision memilih; klip sebelumnya, lalu yang lebih lama)
                for _c in _chain:
                    src = videogen.face_frame_ai(_c, _out, _gk, ref_path=_ref, tag=base)
                    if src:
                        break
                if not src:
                    src = videogen.last_frame(_prev_clip, _out)
                    _note = "Wajah tidak ditemukan, memakai frame terakhir." if _gk else "GEMINI_API_KEY kosong, memakai frame terakhir."
            media = [videogen.encode_media(src)]
        except Exception as e:  # noqa: BLE001
            return jsonify({"ok": False, "error": f"Gambar awal tidak bisa dibaca: {e}"}), 400
    job_id = f"{int(time.time() * 1000)}_{base}"
    with _VIDGEN_LOCK:
        for j, st in list(_VIDGEN_JOBS.items()):   # satu pekerjaan aktif per nama target
            if j.endswith("_" + base) and st["phase"] == "busy":
                return jsonify({"ok": True, "job_id": j, "already": True})
        _VIDGEN_JOBS[job_id] = {"phase": "busy", "text": "Mengirim ke AI Studio...", "saved": "", "note": _note if mode == "sfv" else ""}
    if not os.environ.get("AISTUDIO_API_KEY"):
        story_gen._load_env()

    def _run():
        def _say(t):
            _VIDGEN_JOBS[job_id]["text"] = t
        try:
            raw = videogen.generate_video(prompt, mode=mode, media=media, on_status=_say)
            tmp = target.with_suffix(".part")
            tmp.write_bytes(raw)
            os.replace(tmp, target)
            for e in assets.VIDEO_EXT:        # buang video nama sama beda ekstensi
                old = bg_dir / f"{base}{e}"
                if old.exists() and old != target:
                    old.unlink()
            _VIDGEN_JOBS[job_id].update(phase="done", text="", saved=target.name)
        except Exception as e:  # noqa: BLE001
            _VIDGEN_JOBS[job_id].update(phase="error", text=str(e))

    threading.Thread(target=_run, daemon=True).start()
    return jsonify({"ok": True, "job_id": job_id})


@app.route("/api/generate-video/<job_id>")
def api_generate_video_status(job_id):
    st = _VIDGEN_JOBS.get(job_id)
    if not st:
        return jsonify({"ok": False, "error": "Pekerjaan tidak ditemukan (server restart?)"}), 404
    return jsonify({"ok": True, **st})


@app.route("/api/upload_title", methods=["POST"])
def api_upload_title():
    """Kompatibilitas lama: sama dengan /api/upload dengan type=title."""
    return _handle_upload("title")


@app.route("/api/upload_bg_anim", methods=["POST"])
def api_upload_bg_anim():
    """Upload multiple frame animasi background ke assets/bg/<nama>/bg_N.png."""
    pd = _pd()
    files = request.files.getlist("file")
    if not files:
        return jsonify({"ok": False, "error": "file wajib diisi"}), 400
    raw_name = request.form.get("name", "").strip()
    if not raw_name:
        return jsonify({"ok": False, "error": "nama wajib diisi"}), 400
    name = assets.safe_name(raw_name)
    if not name:
        return jsonify({"ok": False, "error": "nama tidak valid"}), 400

    d = pd.bg / name
    d.mkdir(parents=True, exist_ok=True)

    saved = []
    for f in files:
        if not f.filename:
            continue
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in assets.IMG_EXT:
            continue
        try:
            _save_image(f, d / f"bg_{len(saved)}.png", "RGB", 1920)
            saved.append(f"bg_{len(saved)}.png")
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400

    if not saved:
        return jsonify({"ok": False, "error": "tidak ada file gambar valid"}), 400

    return jsonify({"ok": True, "type": "bg_anim", "name": name, "frames": saved, "path": str(d)})


@app.route("/api/upload_bg_video", methods=["POST"])
def api_upload_bg_video():
    """Upload file video background (mp4/mov/mkv/webm) ke assets/bg/<nama>.<ext>."""
    pd = _pd()
    file = request.files.get("file")
    if not file:
        return jsonify({"ok": False, "error": "file wajib diisi"}), 400
    raw_name = request.form.get("name", "").strip() or os.path.splitext(file.filename or "")[0]
    name = assets.safe_name(raw_name)
    if not name:
        return jsonify({"ok": False, "error": "nama file tidak valid"}), 400
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in assets.VIDEO_EXT:
        return jsonify({"ok": False, "error": f"format video harus salah satu dari: {', '.join(assets.VIDEO_EXT)}"}), 400
    pd.bg.mkdir(parents=True, exist_ok=True)
    target = pd.bg / f"{name}{ext}"
    # Hapus file lama dengan nama sama tapi ekstensi berbeda
    for e in assets.VIDEO_EXT:
        old = pd.bg / f"{name}{e}"
        if old.exists() and old != target:
            old.unlink()
    file.save(str(target))
    _purge_video_cache(target)      # frame hasil ekstrak video lama (nama sama) tidak boleh dipakai lagi
    for e in assets.IMG_EXT:        # gambar diam bernama sama akan mengalahkan video di renderer: buang
        old_img = pd.bg / f"{name}{e}"
        if old_img.is_file():
            old_img.unlink()
    return jsonify({"ok": True, "type": "bg_video", "name": name, "file": target.name, "path": str(target)})


@app.route("/api/upload_bgm", methods=["POST"])
def api_upload_bgm():
    """Upload file audio BGM global (mp3/wav/ogg/m4a/flac); dipakai semua projek."""
    pd = _pd()
    file = request.files.get("file")
    if not file:
        return jsonify({"ok": False, "error": "file wajib diisi"}), 400
    raw_name = request.form.get("name", "").strip() or os.path.splitext(file.filename or "")[0]
    name = assets.safe_name(raw_name)
    if not name:
        return jsonify({"ok": False, "error": "nama file tidak valid"}), 400
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in assets.BGM_EXT:
        return jsonify({"ok": False, "error": f"format audio harus salah satu dari: {', '.join(assets.BGM_EXT)}"}), 400
    pd.bgm.mkdir(parents=True, exist_ok=True)
    target = pd.bgm / f"{name}{ext}"
    # Hapus file lama dengan nama sama tapi ekstensi berbeda
    for e in assets.BGM_EXT:
        old = pd.bgm / f"{name}{e}"
        if old.exists() and old != target:
            old.unlink()
    file.save(str(target))
    return jsonify({"ok": True, "name": name, "file": target.name, "path": str(target)})


@app.route("/api/delete_bgm", methods=["POST"])
def api_delete_bgm():
    """Hapus file BGM."""
    pd = _pd()
    name = request.form.get("name", "").strip()
    if not name:
        return jsonify({"ok": False, "error": "name wajib diisi"}), 400
    target = assets.find_bgm(pd.root, assets.safe_name(name))
    if not target:
        return jsonify({"ok": False, "error": "BGM tidak ditemukan"}), 404
    try:
        os.remove(target)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 500
    return jsonify({"ok": True})


@app.route("/api/bgm/<path:name>")
def api_bgm_file(name):
    """Stream file BGM global untuk preview audio di UI."""
    pd = _pd()
    target = assets.find_bgm(pd.root, assets.safe_name(name))
    if not target:
        return jsonify({"ok": False, "error": "BGM tidak ditemukan"}), 404
    return send_file(target, conditional=True)


@app.route("/api/sfx")
def api_sfx_list():
    """Daftar efek suara global untuk dropdown UI."""
    pd = _pd()
    return jsonify({"ok": True, "sfx": assets.list_sfx(pd.root),
                    "transitions": list(assets.TRANSITIONS)})


@app.route("/api/upload_sfx", methods=["POST"])
def api_upload_sfx():
    """Upload file efek suara global (mp3/wav/ogg/m4a/flac); dipakai semua projek."""
    pd = _pd()
    file = request.files.get("file")
    if not file:
        return jsonify({"ok": False, "error": "file wajib diisi"}), 400
    raw_name = request.form.get("name", "").strip() or os.path.splitext(file.filename or "")[0]
    name = assets.safe_name(raw_name)
    if not name:
        return jsonify({"ok": False, "error": "nama file tidak valid"}), 400
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in assets.SFX_EXT:
        return jsonify({"ok": False, "error": f"format audio harus salah satu dari: {', '.join(assets.SFX_EXT)}"}), 400
    pd.sfx.mkdir(parents=True, exist_ok=True)
    target = pd.sfx / f"{name}{ext}"
    for e in assets.SFX_EXT:  # hapus file lama bernama sama beda ekstensi
        old = pd.sfx / f"{name}{e}"
        if old.exists() and old != target:
            old.unlink()
    file.save(str(target))
    return jsonify({"ok": True, "name": name, "file": target.name})


@app.route("/api/delete_sfx", methods=["POST"])
def api_delete_sfx():
    """Hapus file efek suara."""
    pd = _pd()
    name = request.form.get("name", "").strip()
    target = assets.find_sfx(pd.root, assets.safe_name(name)) if name else None
    if not target:
        return jsonify({"ok": False, "error": "Efek suara tidak ditemukan"}), 404
    os.remove(target)
    return jsonify({"ok": True})


@app.route("/api/sfx/<path:name>")
def api_sfx_file(name):
    """Stream file efek suara global untuk preview di UI."""
    pd = _pd()
    target = assets.find_sfx(pd.root, assets.safe_name(name))
    if not target:
        return jsonify({"ok": False, "error": "Efek suara tidak ditemukan"}), 404
    return send_file(target, conditional=True)


def _clean_video_settings(raw):
    """Pengaturan tingkat VIDEO dari JSON impor ("pengaturan_video").

    Hanya kunci yang dikenal; nilai dipaksa ke tipe dan rentang valid, yang tidak valid dibuang."""
    if not isinstance(raw, dict):
        return {}
    out = {}

    def num(key, lo, hi, cast=float):
        if key in raw:
            try:
                out[key] = min(hi, max(lo, cast(raw[key])))
            except (TypeError, ValueError):
                pass

    def text(key, allowed=None, base=False):
        if key in raw and isinstance(raw[key], str):
            v = raw[key].strip()
            v = os.path.basename(v) if base else v
            if allowed is None or v in allowed:
                out[key] = v

    def flag(key):
        if key in raw and isinstance(raw[key], bool):
            out[key] = raw[key]

    flag("cold_open")
    text("concept", assets.CONCEPT_MODES)
    text("recap_title")
    text("recap_points")
    text("hook_mode", assets.HOOK_MODES)
    text("hook_text")
    text("hook_anim", INTRO_ANIMS)
    num("hook_duration", 2.5, 9.0)
    text("open_mode", assets.OPEN_MODES)
    text("open_anim", INTRO_ANIMS)
    size = str(raw.get("size") or "").lower().strip()
    if re.fullmatch(r"\d{3,4}x\d{3,4}", size):
        out["size"] = size
    num("fps", 5, 60, int)
    text("out_name", base=True)
    for k in ("intro_pause_before", "intro_pause_after", "end_pause"):
        num(k, 0.0, 15.0)
    text("intro_style")
    text("intro_anim", INTRO_ANIMS)
    if "intro_quote" in raw and (raw["intro_quote"] is None or isinstance(raw["intro_quote"], (list, str))):
        out["intro_quote"] = _quote_list(raw["intro_quote"])
    text("intro_bg", ("", "bubble", "splash", "torn", "sticky", "brush", "comic", "glass", "fire", "blood"))   # latar bentuk di belakang teks hook/intro
    if "intro_font_pct" in raw and raw["intro_font_pct"] is None:        out["intro_font_pct"] = None                      # otomatis
    else:
        num("intro_font_pct", 2.0, 16.0)
    text("intro_font", base=True)
    text("intro_transition", assets.TRANSITIONS)
    flag("typing_sound")
    num("typing_sound_volume", 0.0, 2.0)
    text("open_transition", assets.TRANSITIONS)
    num("open_transition_duration", 0.1, 5.0)
    text("open_sfx", base=True)
    num("sfx_volume", 0.0, 2.0)
    text("sentence_pause", assets.PAUSE_MODES)
    text("tts_unit", ("scene", "sentence"))
    num("pause_scale", assets.PAUSE_SCALE_RANGE[0], assets.PAUSE_SCALE_RANGE[1])
    text("narasi_font", base=True)
    text("highlight_style")
    text("quote_style", ("", "left-border", "bg-shade", "italic-quote"))
    text("emphasis_style", ("", "bold", "underline", "bg-highlight"))
    text("emphasis_color", ("", "gold", "rainbow"))
    text("narasi_display", ("", "full", "highlight", "summary", "keypop"))
    text("keypop_style", ("",) + keypop.STYLES)
    num("title_duration", 0.5, 60.0)
    text("title_media", base=True)
    text("intro_area_effect", assets.AREA_EFFECTS)
    if isinstance(raw.get("intro_effects"), dict):
        out["intro_effects"] = _norm_effects(raw["intro_effects"])
    text("script_format", ("",) + tuple(script_formats.IDS))      # format naskah ikut tersimpan di JSON (dipakai arah visual prompt gambar)
    text("bg_source", assets.BG_SOURCES)
    text("bg_mix", assets.BG_MIX)
    text("bg2d_palette", ("auto",) + tuple(scene2d.PALETTES))
    text("bg2d_style", assets.BG2D_STYLES)
    text("bg2d_board_theme", ("",) + tuple(assets.BOARD_THEMES))
    text("bg2d_text_anim", ("",) + tuple(assets.BOARD_TEXT_ANIMS))
    text("bg2d_counter", ("", "on", "off"))
    text("bg2d_slide", ("", "on"))
    text("bg2d_frame", ("",) + ("off", "phone", "tablet", "window", "card"))
    text("bg2d_steps", ("", "on", "off"))
    num("bg2d_dim", 0.0, 0.85)       # redup latar gambar/video di bawah papan (bg_mix=backdrop)
    text("bg2d_enter", ("",) + tuple(fx_cv.ENTER_MODES))
    if "bg2d_post" in raw and isinstance(raw["bg2d_post"], str):
        _bp = raw["bg2d_post"].strip()
        if not _bp or fx_cv.canon_preset(_bp):
            out["bg2d_post"] = fx_cv.canon_preset(_bp)
    if isinstance(raw.get("stickers"), dict):
        out["stickers"] = stickers.normalize_opts(raw["stickers"])
    if isinstance(raw.get("story"), dict):
        out["story"] = _clean_story_opts(raw["story"])
    if isinstance(raw.get("collage"), dict):
        out["collage"] = _clean_collage_opts(raw["collage"])      # kartu "Kolase objek": gaya masuk, gerak, latar
    text("tts_engine")
    text("tts_voice")
    if isinstance(raw.get("tts_cast"), dict):
        out["tts_cast"] = _clean_cast(raw["tts_cast"])
    text("tts_preset", tts_presets.names())
    text("bgm", base=True)
    num("bgm_volume", 0.0, 1.5)
    num("bgm_fade_in", 0.0, 20.0)
    num("bgm_fade_out", 0.0, 20.0)
    flag("bgm_ducking")
    num("bgm_duck_depth", 3.0, 30.0)
    num("bgm_duck_hold", 0.0, 2.0)
    return out


def _canon_asset(name, options, strip_ext=False, prefix=""):
    """Samakan nama aset dari JSON dengan nama yang dipakai UI: cocok persis, tanpa/dengan ekstensi, tanpa/dengan
    awalan (mis. "judul_scene_1" -> "title_judul_scene_1.png"), tanpa beda huruf besar/kecil. Tak cocok -> apa adanya."""
    name = os.path.basename(str(name or "")).strip()
    if not name or not options:
        return name
    exts = tuple(assets.IMG_EXT) + tuple(assets.VIDEO_EXT) + tuple(assets.BGM_EXT)
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in exts else name

    def key(x):
        return (os.path.splitext(x)[0] if os.path.splitext(x)[1].lower() in exts else x).lower()

    by_key = {}
    for o in options:
        by_key.setdefault(key(o), o)
    for k in (stem.lower(), (prefix + stem).lower()):
        if k in by_key:
            hit = by_key[k]
            return os.path.splitext(hit)[0] if strip_ext else hit
    for o in options:
        if o.lower() == name.lower():
            return o
    return name


def _resolve_scene_assets(s, root, n=None):
    """Samakan nama aset di satu scene JSON impor dengan aset yang benar-benar ada (sebelum diedit di UI)."""
    bgs = assets.list_bgs(root)
    titles = assets.list_titles(root)
    bgms = assets.list_bgms(root)
    if s.get("bg"):
        s["bg"] = _canon_asset(s["bg"], bgs, strip_ext=True)
    if s.get("title_image"):
        s["title_image"] = _canon_asset(s["title_image"], titles, prefix="title_")
    if s.get("bgm"):
        s["bgm"] = _canon_asset(s["bgm"], bgms, strip_ext=True)
    s["ambience"] = assets.clean_ambience(s.get("ambience"), bgms)    # suara latar: nama harus ada di assets/bgm
    # aturan baku: judul_scene_<n> terbaca otomatis bila title_image kosong
    if n and str(s.get("title") or "").strip() and not str(s.get("title_image") or "").strip():
        s["title_image"] = assets.auto_title_image(root, n)
    return s


def _parse_story(data):
    """Validasi + normalisasi JSON cerita (format ekspor/impor "storyvid-cerita") ke bentuk yang dibaca UI.
    Dipakai impor manual (/api/upload-story) dan muat otomatis projek (/api/project-story). Melempar ValueError bila tidak valid."""
    if not isinstance(data, dict):
        raise ValueError("Root JSON harus berupa objek")
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Field 'scenes' harus berupa array dan tidak kosong")

    # Normalisasi setiap scene ke field yang dipakai renderer
    norm_scenes = []
    for i, s in enumerate(scenes):
        if not isinstance(s, dict):
            raise ValueError(f"Scene ke-{i+1} harus berupa objek")
        norm_scenes.append({
            **{k: v for k, v in s.items() if isinstance(k, str)},  # field lain (effects, lipsync, bg_fps, title_font, ...) tetap ada
            "bg": str(s.get("bg") or "").strip(),
            "text": str(s.get("text") or "").strip(),
            "title": str(s.get("title") or "").strip(),
            "title_image": str(s.get("title_image") or "").strip(),
            "title_effect": str(s.get("title_effect") or "").strip(),
            "bgm": str(s.get("bgm") or "").strip(),
            "tone": tts_presets.normalize(s.get("tone")) if str(s.get("tone") or "").strip() else "",   # kosong = ikut intonasi global
            "transition_in": str(s.get("transition_in") or "").strip(),
            "transition_dir": str(s.get("transition_dir") or "").strip(),  # kosong = ikut global
            "transition_duration": s.get("transition_duration", 0),     # 0 = ikut global
            "anim": str(s.get("anim") or "karaoke").strip(),
        })
        _resolve_scene_assets(norm_scenes[-1], _pd().root, i + 1)

    # Normalisasi title_images: array nama file (tanpa path), abaikan yang kosong
    _titles_on_disk = assets.list_titles(_pd().root)
    title_images = [
        _canon_asset(x, _titles_on_disk, prefix="title_")
        for x in (data.get("title_images") or [])
        if str(x).strip()
    ]

    _root = _pd().root
    _settings = _clean_video_settings(data.get("pengaturan_video") or data.get("settings"))

    # Pilihan aset (centang) yang tersimpan di JSON: hanya nama yang masih ada di disk. None = tidak tersimpan (semua aktif).
    selected_assets = None
    _sel = data.get("aset_dipilih")
    if isinstance(_sel, dict):
        _bgs_disk = assets.list_bgs(_root)
        _vids_disk = assets.list_bg_videos(_root)

        def _keep(names, disk):
            if not isinstance(names, list):
                return None
            out, seen = [], set()
            for x in names:
                n = _canon_asset(x, disk)
                if n in disk and n not in seen:
                    seen.add(n)
                    out.append(n)
            return out

        selected_assets = {
            "bg_files": _keep(_sel.get("bg_files"), _bgs_disk),
            "bg_videos": _keep(_sel.get("bg_videos"), _vids_disk),
        }

    # Nama aset di scene yang tidak ditemukan di disk (hanya informasi, nama tetap disimpan apa adanya)
    def _stem(x):
        return os.path.splitext(str(x))[0].lower()

    _bg_known = {_stem(x) for x in (list(assets.list_bgs(_root)) + list(assets.list_bg_videos(_root)) + list(assets.list_bg_anim(_root)))}
    _title_known = {_stem(x) for x in assets.list_titles(_root)}
    _bgm_known = {_stem(x) for x in assets.list_bgms(_root)}
    _is_2d = "2d" in str((_settings or {}).get("bg_source") or "").lower()
    missing_assets = []
    for i, s in enumerate(norm_scenes):
        n = i + 1
        if s.get("bg") and not _is_2d and _stem(s["bg"]) not in _bg_known:
            missing_assets.append({"scene": n, "kind": "bg", "name": s["bg"]})
        if s.get("title_image") and _stem(s["title_image"]) not in _title_known:
            missing_assets.append({"scene": n, "kind": "title_image", "name": s["title_image"]})
        if s.get("bgm") and _stem(s["bgm"]) not in _bgm_known:
            missing_assets.append({"scene": n, "kind": "bgm", "name": s["bgm"]})

    return {
        "selected_assets": selected_assets,
        "missing_assets": missing_assets,
        "theme": str(data.get("theme") or data.get("video_theme") or "").strip(),
        "title": str(data.get("title") or "").strip(),
        "intro_text": str(data.get("intro_text") or data.get("intro") or "").strip(),
        "title_images": title_images,
        "settings": _settings,
        "scenes": norm_scenes,
        # Hasil "Buat prompt" gambar/video yang ikut tersimpan di JSON (dipulihkan apa adanya di tab Scene)
        "prompts": data.get("prompt_gambar_video") if isinstance(data.get("prompt_gambar_video"), dict) else None,
        # Data serial/episode (nomor episode, ringkasan alur, tokoh & gaya gambar) untuk tombol Extend episode
        "series": _clean_series(data.get("seri")),
        # Entitas cerita (karakter, lokasi, properti)
        "entities": data.get("entities") if isinstance(data.get("entities"), list) else [],
    }


@app.route("/api/upload-story", methods=["POST"])
def api_upload_story():
    """Upload file JSON cerita (tema, judul, intro, pengaturan_video, scenes). Tidak langsung render.
    Hanya parse & validasi supaya diedit di UI sebelum generate."""
    file = request.files.get("file")
    if not file:
        return jsonify({"ok": False, "error": "file wajib diisi"}), 400
    try:
        data = json.load(file)
    except Exception as e:
        return jsonify({"ok": False, "error": f"JSON tidak valid: {e}"}), 400
    try:
        return jsonify({"ok": True, **_parse_story(data)})
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400


# Cerita aktif projek (isi form tab Cerita/Scene/Tampilan/Audio). Disimpan otomatis saat tombol Generate Video ditekan
# dan dimuat otomatis saat projek dipilih. Format sama dengan "Simpan JSON" (_format "storyvid-cerita").
PROJECT_STORY_FILE = "cerita.json"


@app.route("/api/project-story", methods=["GET"])
def api_project_story_get():
    """Cerita tersimpan projek ini, sudah dinormalisasi seperti hasil impor. story=null bila belum ada / tidak terbaca."""
    p = _pd().root / PROJECT_STORY_FILE
    if not p.is_file():
        return jsonify({"ok": True, "story": None})
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        story = _parse_story(data)
    except (ValueError, OSError) as e:
        print(f"[projek] {PROJECT_STORY_FILE} tidak bisa dimuat: {e}", flush=True)
        return jsonify({"ok": True, "story": None, "warning": f"Cerita tersimpan tidak bisa dimuat: {e}"})
    return jsonify({"ok": True, "story": story, "saved_at": data.get("_disimpan") if isinstance(data, dict) else None})


@app.route("/api/project-story", methods=["PUT", "POST"])
def api_project_story_put():
    """Simpan JSON cerita (hasil buildStoryJson di frontend) ke folder projek. Penulisan atomik (tmp lalu ganti)."""
    pd = _pd()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"ok": False, "error": "Body harus berupa objek JSON"}), 400
    if not isinstance(data.get("scenes"), list) or not data["scenes"]:
        return jsonify({"ok": False, "error": "Field 'scenes' harus berupa array dan tidak kosong"}), 400
    target = pd.root / PROJECT_STORY_FILE
    tmp = target.with_name(target.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
    except OSError as e:
        return jsonify({"ok": False, "error": f"Gagal menulis {PROJECT_STORY_FILE}: {e}"}), 500
    return jsonify({"ok": True, "file": PROJECT_STORY_FILE})


@app.route("/api/assets")
def api_assets():
    """Daftar aset yang benar-benar ada di disk (nama = yang dipakai AI)."""
    pd = _pd()
    return jsonify({"backgrounds": assets.list_bgs(pd.root),
                    "bg_anim": assets.list_bg_anim(pd.root),
                    "bg_videos": assets.list_bg_videos(pd.root),
                    "refs": assets.list_refs(pd.root),
                    "titles": assets.list_titles(pd.root)})


@app.route("/api/highlight-styles")
def api_highlight_styles():
    """Daftar style highlight karaoke untuk dropdown UI."""
    return jsonify({
        "ok": True,
        "default": font_styles.DEFAULT_HIGHLIGHT,
        "styles": font_styles.list_highlight_styles(),
    })


@app.route("/api/title-effects")
def api_title_effects():
    """Daftar efek teks judul scene untuk dropdown UI."""
    return jsonify({"ok": True, "default": assets.DEFAULT_TITLE_EFFECT,
                    "effects": list(assets.TITLE_EFFECTS)})


@app.route("/api/bgms")
def api_bgms():
    """Daftar BGM untuk dropdown UI."""
    pd = _pd()
    return jsonify({"ok": True, "bgms": assets.list_bgms(pd.root)})


@app.route("/api/font-styles")
def api_font_styles():
    """Daftar style font typewriter untuk dropdown UI."""
    return jsonify({
        "ok": True,
        "default": font_styles.DEFAULT_STYLE,
        "styles": font_styles.list_styles(),
    })


@app.route("/api/fonts")
def api_fonts():
    """Daftar file font (.ttf/.otf) di assets/fonts untuk dropdown narasi."""
    fonts_dir = ASSETS / "fonts"
    fonts = []
    if fonts_dir.is_dir():
        for f in sorted(fonts_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in (".ttf", ".otf"):
                fonts.append({"id": f.name, "label": f.name})
    return jsonify({"ok": True, "fonts": fonts})


@app.route("/api/tts-voices")
def api_tts_voices():
    """Daftar suara TTS per engine untuk dropdown frontend."""
    try:
        edge_voices = asyncio.run(edge_tts.list_voices())
    except Exception as e:  # noqa: BLE001
        edge_voices = []

    voices = {
        "gtts": [
            {"id": "id", "label": "Indonesia (gTTS)"},
            {"id": "en", "label": "English (gTTS)"},
        ],
        "espeak": [
            {"id": "id", "label": "Indonesia (eSpeak)"},
            {"id": "en+m1", "label": "English Male (eSpeak)"},
            {"id": "en+f1", "label": "English Female (eSpeak)"},
        ],
        "aistudio": aistudio_tts.voice_list(),
        "edge": [
            {"id": v.get("Name"), "label": v.get("FriendlyName") or v.get("Name")}
            for v in edge_voices
            if v.get("Locale", "").split("-")[0] == "id"
               or "Multilingual" in str(v.get("FriendlyName", ""))
        ],
    }
    return jsonify({"ok": True, "voices": voices, "default": DEFAULT_VOICE})


@app.route("/api/dialog-speakers", methods=["POST"])
def api_dialog_speakers():
    """Pembicara yang terdeteksi di teks scene bermode percakapan + suara otomatis untuk yang belum dipilih.

    JSON: scenes ([{text}]), engine, voice, cast ({nama: {voice, preset}}).
    Respons: speakers [{name, kind: 'a'|'b'|'named', voice, auto}] (urutan muncul pertama)."""
    data = request.get_json(silent=True) or {}
    texts = [str(s.get("text") or "") for s in (data.get("scenes") or []) if isinstance(s, dict)]
    engine = str(data.get("engine") or "edge")
    voice = str(data.get("voice") or DEFAULT_VOICE)
    names = dialog.speakers_in(texts)
    cast = _clean_cast(data.get("cast"))
    plan = dialog.plan_cast(names, engine, voice, cast)
    out = []
    for nm in names:
        k = dialog.key(nm)
        pl = plan.get(k, {})
        out.append({"name": nm, "kind": k if k in ("a", "b") else "named",
                    "voice": pl.get("voice", voice), "auto": bool(pl.get("auto", True))})
    return jsonify({"ok": True, "speakers": out, "max": dialog.MAX_SPEAKERS})


@app.route("/api/tts-presets")
def api_tts_presets():
    """Daftar preset intonasi suara (formal, santai, horror, ...) untuk dropdown frontend."""
    return jsonify({"ok": True, "presets": tts_presets.listing(), "default": tts_presets.DEFAULT})


@app.route("/api/tts-test", methods=["POST"])
def api_tts_test():
    """Coba suara TTS: kirim teks, engine, voice; balik file audio."""
    pd = _pd()
    import tempfile
    from flask import send_file

    data = request.get_json(silent=True) or {}
    text = str(data.get("text") or "Ini coba suara TTS.")
    engine = str(data.get("engine") or "edge")
    voice = str(data.get("voice") or DEFAULT_VOICE)
    gtts_lang = str(data.get("gtts_lang") or "id")
    preset = tts_presets.normalize(data.get("preset"))

    cache_dir = pd.output / "tts_test"
    try:
        apath, _ = tts.synth(text, voice, str(cache_dir), engine=engine, gtts_lang=gtts_lang, preset=preset)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 500

    return send_file(apath, mimetype="audio/mpeg", as_attachment=False)


def _wants_video():
    """Permintaan ini datang dari elemen <video> (bukan <img>)? Sec-Fetch-Dest: video (Chrome/Firefox/Safari baru),
    Accept: video/*, atau header Range (Safari lama; <img> tidak pernah mengirim Range)."""
    h = request.headers
    return (h.get("Sec-Fetch-Dest", "").lower() == "video"
            or h.get("Accept", "").lower().startswith("video/")
            or bool(h.get("Range")))


@app.route("/api/asset/<kind>/<path:name>")
def api_asset_file(kind, name):
    """Kirim gambar aset (untuk thumbnail di frontend)."""
    pd = _pd()
    if kind == "bg":
        p = None
        if _wants_video():
            # <video> yang meminta nama yang SAMA dengan sebuah gambar (mis. klip_k1.png + klip_k1.mp4) harus dapat videonya,
            # bukan gambar: kalau tidak, elemen video menerima png dan tidak bisa diputar / dipreview.
            p = assets.find_bg_video(pd.root, assets.safe_name(name))
        if not p:
            p = assets.find_bg(pd.root, assets.safe_name(name))
        if not p:
            # fallback: folder animasi bg (bg_0.png di dalam folder)
            cand = pd.bg / assets.safe_name(name) / "bg_0.png"
            if cand.is_file():
                p = str(cand)
        if not p:
            # fallback: video background (mp4/mov/mkv/webm)
            p = assets.find_bg_video(pd.root, assets.safe_name(name))
    elif kind == "bg_video":
        p = assets.find_bg_video(pd.root, assets.safe_name(name))
    elif kind == "ref":
        p = assets.find_ref(pd.root, assets.safe_name(name))
    elif kind == "title":
        p = pd.title / os.path.basename(name)
    else:
        p = None
    if not p or not Path(p).is_file():
        return jsonify({"ok": False, "error": "Aset tidak ditemukan"}), 404
    resp = send_file(p, conditional=True)
    resp.headers.add("Vary", "Sec-Fetch-Dest, Accept, Range")     # gambar & video bernama sama: respons bergantung jenis permintaan
    return resp


def _purge_video_cache(video_path):
    """Hapus cache frame video (assets/cache_bg_video/<nama>[_fps<N>]) milik sebuah file video.
    Tanpa ini, mengunggah video baru dengan nama yang sama akan memakai frame lama."""
    pd = _pd()
    base = assets.safe_name(os.path.splitext(os.path.basename(str(video_path)))[0])   # tanpa ekstensi video
    cdir = pd.assets / "cache_bg_video"
    if not base or not cdir.is_dir():
        return
    for d in cdir.iterdir():
        if d.is_dir() and (d.name in (base, base + ".tmp") or d.name.startswith(base + "_fps")):
            shutil.rmtree(d, ignore_errors=True)


@app.route("/api/delete", methods=["POST"])
def api_delete():
    """Hapus background (gambar / animasi / video), gambar judul, atau gambar referensi."""
    pd = _pd()
    ftype = request.form.get("type", "").strip()
    name = request.form.get("name", "").strip()
    if not ftype or not name:
        return jsonify({"ok": False, "error": "type dan name wajib diisi"}), 400

    if ftype == "bg_anim":
        # animasi background = FOLDER frame assets/bg/<nama>/bg_0.png, bg_1.png, ...
        target = pd.bg / assets.safe_name(name)
        if not target.is_dir():
            return jsonify({"ok": False, "error": "Animasi background tidak ditemukan"}), 404
        shutil.rmtree(target)
    elif ftype == "bg":
        safe = assets.safe_name(name)
        target = assets.find_bg(pd.root, safe)
        if target:
            os.remove(target)
        elif (pd.bg / safe).is_dir():
            # nama ini ternyata folder animasi (klien lama mengirim type "bg")
            shutil.rmtree(pd.bg / safe)
        else:
            return jsonify({"ok": False, "error": "Background tidak ditemukan"}), 404
    elif ftype == "title":
        target = pd.title / os.path.basename(name)
        if not target.is_file():
            return jsonify({"ok": False, "error": "Gambar judul tidak ditemukan"}), 404
        target.unlink()
    elif ftype == "bg_video":
        target = assets.find_bg_video(pd.root, assets.safe_name(name))
        if not target:
            return jsonify({"ok": False, "error": "Video background tidak ditemukan"}), 404
        os.remove(target)
        _purge_video_cache(target)
    elif ftype == "ref":
        target = assets.find_ref(pd.root, assets.safe_name(name))
        if not target:
            return jsonify({"ok": False, "error": "Gambar referensi tidak ditemukan"}), 404
        os.remove(target)
    else:
        return jsonify({"ok": False, "error": "type harus 'bg', 'bg_anim', 'title', 'bg_video', atau 'ref'"}), 400
    return jsonify({"ok": True})


# ---------------------------------------------------------------- generate / status / download

@app.route("/")
def index():
    return jsonify({"ok": True, "message": "API StoryVid aktif (Frontend/UI telah dihapus)"})


def _params_from(data, pd, theme, scenes, size):
    """Parameter render dari payload UI (dipakai /api/generate dan /api/preview)."""
    params = {
        "theme": theme,
        "scenes": scenes,
        "size": size,
        "fps": _num(data, "fps", 24, int, 1, 60),
        "out_name": _clean_out_name(data.get("out_name") or "hasil.mp4"),
        "intro_text": str(data.get("intro_text") or "").strip(),
        "narasi_font": _font_file(data.get("narasi_font")),
        "intro_font": _font_file(data.get("intro_font")),
        "quote_style": _choice(data.get("quote_style"), ("left-border", "bg-shade", "italic-quote")),
        "emphasis_style": _choice(data.get("emphasis_style"), ("bold", "underline", "bg-highlight")),
        "emphasis_color": _choice(data.get("emphasis_color"), ("gold", "rainbow")),
        "narasi_display": _choice(data.get("narasi_display"), ("full", "highlight", "summary", "keypop")),
        "keypop_style": _choice(data.get("keypop_style"), keypop.STYLES),
        "intro_style": str(data.get("intro_style") or "").strip() or None,
        "intro_anim": _choice(data.get("intro_anim"), INTRO_ANIMS) or "typewriter",
        # Hook pembuka (kalimat menarik diputar sebelum intro) dan gaya pembuka scene (banner judul | kartu quote)
        "cold_open": bool(data.get("cold_open", False)),
        "recap_mode": _choice(data.get("recap_mode"), assets.RECAP_MODES) or "off",
        "recap_title": str(data.get("recap_title") or "").strip()[:40],
        "recap_points": "|".join(assets.clean_recap_points(data.get("recap_points"))),
        "hook_mode": _choice(data.get("hook_mode"), assets.HOOK_MODES) or "off",
        "hook_text": str(data.get("hook_text") or "").strip()[:300],
        "hook_anim": _choice(data.get("hook_anim"), INTRO_ANIMS) or "word",
        "hook_duration": (_num(data, "hook_duration", 4.0, float, 2.5, 9.0)
                          if data.get("hook_duration") not in (None, "") else None),
        "open_mode": _choice(data.get("open_mode"), assets.OPEN_MODES) or "title",
        "open_anim": _choice(data.get("open_anim"), INTRO_ANIMS) or "fade",
        "typing_sound": bool(data.get("typing_sound", False)),
        "typing_sound_volume": _num(data, "typing_sound_volume", 0.6, float, 0.0, 1.0),
        "highlight_style": str(data.get("highlight_style") or "").strip() or None,
        "intro_transition": str(data.get("intro_transition") or "fade").strip(),
        "intro_pause_before": _num(data, "intro_pause_before", 1.0, float, 0.0, 15.0),
        "intro_pause_after": _num(data, "intro_pause_after", 3.0, float, 0.0, 15.0),
        "end_pause": _num(data, "end_pause", 0.0, float, 0.0, 15.0),
        "open_transition": (str(data.get("open_transition") or "none").strip().lower()
                            if str(data.get("open_transition") or "none").strip().lower() in assets.TRANSITIONS else "none"),
        "open_transition_duration": _num(data, "open_transition_duration", 0.8, float, 0.1, 5.0),
        "open_sfx": os.path.basename(str(data.get("open_sfx") or "").strip()),
        "sfx_volume": _num(data, "sfx_volume", 0.8, float, 0.0, 2.0),
        "sentence_pause": (str(data.get("sentence_pause") or "dynamic").strip().lower()
                           if str(data.get("sentence_pause") or "dynamic").strip().lower() in assets.PAUSE_MODES else "dynamic"),
        "pause_scale": _num(data, "pause_scale", 1.0, float, assets.PAUSE_SCALE_RANGE[0], assets.PAUSE_SCALE_RANGE[1]),
        "tts_unit": "sentence" if str(data.get("tts_unit") or "").strip().lower() == "sentence" else "scene",
        "bgm": str(data.get("bgm") or "").strip() or None,
        "bgm_volume": _num(data, "bgm_volume", 0.20, float, 0.0, 1.0),
        "bgm_fade_in": _num(data, "bgm_fade_in", 1.0, float, 0.0, 10.0),
        "bgm_fade_out": _num(data, "bgm_fade_out", 2.5, float, 0.0, 10.0),
        "bgm_ducking": bool(data.get("bgm_ducking", False)),
        "bgm_duck_depth": _num(data, "bgm_duck_depth", 12.0, float, 3.0, 30.0),    # kedalaman ducking (dB)
        "bgm_duck_hold": _num(data, "bgm_duck_hold", 0.6, float, 0.0, 2.0),        # detik jeda yang tetap dianggap bicara
        "intro_quote": _quote_list(data.get("intro_quote")),
        "intro_bg": _choice(data.get("intro_bg"), ("bubble", "splash", "torn", "sticky", "brush", "comic", "glass", "fire", "blood")) or "",
        "intro_font_pct": (_num(data, "intro_font_pct", 7.5, float, 2.0, 16.0)
                           if data.get("intro_font_pct") not in (None, "") else None),
        "intro_duration": (_num(data, "intro_duration", 2.0, float, 0.5, 30)
                           if data.get("intro_duration") not in (None, "") else None),
        # Sumber background GLOBAL (berlaku sama untuk semua scene): file aset atau 2D otomatis dari cerita.
        "bg_source": _choice(data.get("bg_source"), assets.BG_SOURCES) or "file",
        "bg_mix": _choice(data.get("bg_mix"), assets.BG_MIX) or "off",      # gabung bg gambar + 2D (hanya sumber file)
        "bg2d_palette": _choice(data.get("bg2d_palette"), assets.BG2D_PALETTES) or "auto",
        "bg2d_style": _choice(data.get("bg2d_style"), assets.BG2D_STYLES) or "board",
        "bg2d_board_theme": _choice(data.get("bg2d_board_theme"), assets.BOARD_THEMES) or "",
        "bg2d_text_anim": _choice(data.get("bg2d_text_anim"), assets.BOARD_TEXT_ANIMS) or "",
        "bg2d_counter": _choice(data.get("bg2d_counter"), ("on", "off")) or "",
        "bg2d_slide": _choice(data.get("bg2d_slide"), ("on",)) or "",
        "bg2d_frame": _choice(data.get("bg2d_frame"), ("off", "phone", "tablet", "window", "card")) or "",
        "bg2d_steps": _choice(data.get("bg2d_steps"), ("on", "off")) or "",
        "bg2d_enter": _choice(data.get("bg2d_enter"), fx_cv.ENTER_MODES) or "",
        "bg2d_post": fx_cv.canon_preset(data.get("bg2d_post")),
        "bg2d_dim": _num(data, "bg2d_dim", 0.4, float, 0.0, 0.85),      # redup latar gambar/video di bawah papan (bg_mix=backdrop)
        "collage": _clean_collage_opts(data.get("collage")),
        "story": _clean_story_opts(data.get("story")),
        "stickers": stickers.normalize_opts(data.get("stickers")),      # kartu "Stiker hidup": emoji, ikon vektor, maskot
        "script_format": script_formats.clean_id(data.get("script_format")),      # format naskah: papan 2D mengikuti jenis video (mis. bandingkan = tabel A vs B)
        "bg_files": data.get("bg_files") or [],
        "bg_videos": (data.get("bg_videos") if isinstance(data.get("bg_videos"), list) else None),
        "title_images": data.get("title_images") or [],            # gambar intro/pre-roll global
        "scene_title_images": data.get("scene_title_images") or [],  # gambar kartu judul per scene
        "title_bg": str(data.get("title_bg") or "").strip(),     # gambar diam pilihan untuk kartu judul opening
        "intro_effects": data.get("intro_effects") if isinstance(data.get("intro_effects"), dict) else {},
        "intro_area_effect": _choice(data.get("intro_area_effect"), assets.AREA_EFFECTS) or "auto",
        "title_duration": _num(data, "title_duration", 3.0, float, 0.5, 30),
        "tts_engine": str(data.get("tts_engine") or "gtts"),
        "tts_voice": str(data.get("tts_voice") or DEFAULT_VOICE),
        "tts_cast": _clean_cast(data.get("tts_cast")),                # pemeran dialog bernama: {nama: {voice, preset}}
        "tts_preset": tts_presets.normalize(data.get("tts_preset")),   # intonasi suara global (scene bisa menimpa lewat 'tone')
        "nvidia_api_key": str(data.get("nvidia_api_key") or "").strip(),
        "gemini_api_key": str(data.get("gemini_api_key") or "").strip(),
        "pd": pd,
    }
    return params


@app.route("/api/generate", methods=["POST"])
def api_generate():
    pd = _pd()
    data = request.get_json(silent=True) or {}
    theme = str(data.get("video_theme") or "").strip()
    scenes = [s for s in (data.get("scenes") or [])
              if isinstance(s, dict) and str(s.get("text") or "").strip()]
    if not scenes:
        return jsonify({"ok": False, "error": "Belum ada scene. Buat draft cerita dengan AI atau tambah scene manual di tab Scene."}), 400

    size = str(data.get("size") or "720x1280")
    if not re.fullmatch(r"\d{3,4}x\d{3,4}", size):
        return jsonify({"ok": False, "error": f"Ukuran video tidak valid: {size}"}), 400

    params = _params_from(data, pd, theme, scenes, size)

    # running di-set di sini (bukan di dalam thread) supaya polling pertama frontend tidak melihat status basi
    with render_lock:
        if render_status["running"]:
            return jsonify({"ok": False, "error": "Sedang render, tunggu selesai"}), 409
        render_status.update(running=True, message="Menyiapkan...", progress=2, output=None, error=None,
                             project=pd.name)

    threading.Thread(target=run_generate_and_render, args=(params,), daemon=True).start()
    return jsonify({"ok": True, "message": "Render dimulai", "out_name": params["out_name"]})


# ---------------------------------------------------------------- preview (tanpa render penuh)
preview_lock = threading.Lock()
PREVIEW_TIMEOUT = 240
RENDER_SCENE_TIMEOUT = 1800   # render scene beresolusi penuh + TTS asli bisa lama


def _preview_dir(pd):
    d = pd.root / "cache" / "preview"
    d.mkdir(parents=True, exist_ok=True)
    return d


@app.route("/api/preview", methods=["POST"])
def api_preview():
    """Preview satu scene TANPA render penuh.

    mode "frames": deretan gambar PNG pada waktu tertentu (times = detik atau "40%" dari durasi; bawaan 9 titik merata).
    mode "video":  klip kecil (lebar 360, 12 fps) scene itu saja, tanpa intro/BGM.
    tts "quick" (bawaan): suara tiruan, offline dan cepat (timing kira-kira); "real": TTS sebenarnya (hasil cache dipakai ulang)."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    theme = str(data.get("video_theme") or "").strip()
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict) and str(s.get("text") or "").strip()]
    if not scenes:
        return jsonify({"ok": False, "error": "Belum ada scene dengan teks."}), 400
    try:
        idx = int(data.get("scene_index", 0))
    except (TypeError, ValueError):
        idx = 0
    if not 0 <= idx < len(scenes):
        return jsonify({"ok": False, "error": "Nomor scene tidak valid."}), 400
    size = str(data.get("size") or "720x1280")
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", size)
    if not m:
        return jsonify({"ok": False, "error": f"Ukuran video tidak valid: {size}"}), 400
    mode = "video" if data.get("mode") == "video" else "frames"
    W0, H0 = int(m.group(1)), int(m.group(2))
    pw = min(W0, 360 if mode == "video" else 540)
    ph = max(2, int(round(H0 * pw / float(W0) / 2.0)) * 2)
    params = _params_from(data, pd, theme, scenes, f"{pw}x{ph}")
    params.update(intro_text="", open_transition="none", open_sfx="", bgm=None, typing_sound=False,
                  fps=12 if mode == "video" else params["fps"], title_bg="")
    if render_status.get("running"):
        return jsonify({"ok": False, "error": "Sedang render video, tunggu selesai."}), 409
    if not preview_lock.acquire(blocking=False):
        return jsonify({"ok": False, "error": "Preview lain sedang berjalan."}), 409
    try:
        pdir = _preview_dir(pd)
        for old in pdir.glob("frame_*.png"):
            old.unlink(missing_ok=True)
        for old in pdir.glob("clip_*.mp4"):
            old.unlink(missing_ok=True)
        _bg_videos, bg_names = _prepare_names(params, pd)
        scene_titles = [] if params["bg_source"] == "2d" else [
            t for t in (os.path.basename(str(x)) for x in params["scene_title_images"]) if (pd.title / t).is_file()]
        try:
            story = _make_story(params, bg_names, scene_titles)
        except RuntimeError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        if idx >= len(story["scenes"]):
            return jsonify({"ok": False, "error": "Scene itu kosong setelah disaring."}), 400
        story_path = pdir / "story.json"
        story_path.write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
        stamp = str(int(time.time()))
        out = pdir / (f"clip_{stamp}.mp4" if mode == "video" else "frame.mp4")
        cmd = _build_cmd(params, story_path, out, []) + ["--only-scene", str(idx + 1)]
        if data.get("tts") != "real":
            cmd += ["--dummy-tts"]
        if mode == "frames":
            times = data.get("times")
            if not isinstance(times, list) or not times:
                times = ["%g%%" % (i * 12.5) for i in range(9)]
            times = [str(t) for t in times[:24] if re.fullmatch(r"\d+(\.\d+)?%?", str(t))]
            cmd += ["--preview-times", ",".join(times)]
        env = dict(os.environ, PYTHONUNBUFFERED="1", STORYVID_BUILD=str(pdir / "build"))
        try:
            r = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=PREVIEW_TIMEOUT)
        except subprocess.TimeoutExpired:
            return jsonify({"ok": False, "error": "Preview terlalu lama (lebih dari %d detik)." % PREVIEW_TIMEOUT}), 504
        if r.returncode != 0:
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-12:]) or "Preview gagal"
            print(f"[preview error] {tail}", flush=True)
            return jsonify({"ok": False, "error": tail}), 500
        dur = None
        mm = re.search(r"\[preview\] durasi=([0-9.]+)", r.stdout)
        if mm:
            dur = float(mm.group(1))
        ts = int(time.time())
        if mode == "video":
            if not out.is_file():
                return jsonify({"ok": False, "error": "Klip preview tidak terbentuk."}), 500
            return jsonify({"ok": True, "mode": "video", "url": f"/api/preview/file/{out.name}?t={ts}"})
        frames = []
        for k, tt in enumerate(re.findall(r"\[preview\] frame (\d+) t=([0-9.]+)", r.stdout)):
            f = pdir / f"frame_{tt[0]}.png"
            if f.is_file():
                frames.append({"url": f"/api/preview/file/{f.name}?t={ts}", "t": float(tt[1])})
        if not frames:
            return jsonify({"ok": False, "error": "Tidak ada frame yang terbentuk."}), 500
        return jsonify({"ok": True, "mode": "frames", "duration": dur, "frames": frames})
    except Exception as e:  # noqa: BLE001
        print(f"[preview error] {e}", flush=True)
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        preview_lock.release()


@app.route("/api/render-scene", methods=["POST"])
def api_render_scene():
    """Render SATU scene beresolusi penuh ke cache scene (lossless), memakai TTS asli.

    Render penuh berikutnya membaca scene ini dari cache, jadi hanya scene yang berubah yang digambar ulang.
    Pengaturan (ukuran, fps, gaya) HARUS sama dengan render penuh agar cache terpakai (kunci cache menjamin itu).
    Mengembalikan klip kecil (tanpa suara) untuk ditonton + ukuran cache."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    theme = str(data.get("video_theme") or "").strip()
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict) and str(s.get("text") or "").strip()]
    if not scenes:
        return jsonify({"ok": False, "error": "Belum ada scene dengan teks."}), 400
    try:
        idx = int(data.get("scene_index", 0))
    except (TypeError, ValueError):
        idx = 0
    if not 0 <= idx < len(scenes):
        return jsonify({"ok": False, "error": "Nomor scene tidak valid."}), 400
    size = str(data.get("size") or "720x1280")
    if not re.fullmatch(r"(\d{3,4})x(\d{3,4})", size):
        return jsonify({"ok": False, "error": f"Ukuran video tidak valid: {size}"}), 400
    params = _params_from(data, pd, theme, scenes, size)
    if render_status.get("running"):
        return jsonify({"ok": False, "error": "Sedang render video, tunggu selesai."}), 409
    if not preview_lock.acquire(blocking=False):
        return jsonify({"ok": False, "error": "Preview/render scene lain sedang berjalan."}), 409
    try:
        pdir = _preview_dir(pd)
        for old in pdir.glob("clip_*.mp4"):
            old.unlink(missing_ok=True)
        _bg_videos, bg_names = _prepare_names(params, pd)
        scene_titles = [] if params["bg_source"] == "2d" else [
            t for t in (os.path.basename(str(x)) for x in params["scene_title_images"]) if (pd.title / t).is_file()]
        try:
            story = _make_story(params, bg_names, scene_titles)
        except RuntimeError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        if idx >= len(story["scenes"]):
            return jsonify({"ok": False, "error": "Scene itu kosong setelah disaring."}), 400
        story_path = pdir / "story_render_scene.json"
        story_path.write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = _build_cmd(params, story_path, pdir / "unused.mp4", []) + ["--cache-scenes", str(idx + 1)]
        env = dict(os.environ, PYTHONUNBUFFERED="1", STORYVID_BUILD=str(pdir / "build_scene"))
        try:
            r = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=RENDER_SCENE_TIMEOUT)
        except subprocess.TimeoutExpired:
            return jsonify({"ok": False, "error": "Render scene terlalu lama (lebih dari %d menit)." % (RENDER_SCENE_TIMEOUT // 60)}), 504
        if r.returncode != 0:
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-12:]) or "Render scene gagal"
            print(f"[render-scene error] {tail}", flush=True)
            return jsonify({"ok": False, "error": tail}), 500
        mm = re.search(r"\[cache-scenes\] scene \d+ OK key=([0-9a-f]+) size=(\d+)", r.stdout)
        if not mm:
            return jsonify({"ok": False, "error": "Cache scene tidak terbentuk."}), 500
        cache_file = pd.root / "cache" / "scenes" / f"scene_{mm.group(1)}.mkv"
        if not cache_file.is_file():
            return jsonify({"ok": False, "error": "File cache scene tidak ditemukan."}), 500
        out = pdir / f"clip_{int(time.time())}.mp4"
        try:   # klip kecil tanpa suara dari cache, hanya untuk ditonton di UI
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(cache_file), "-an",
                            "-vf", "scale=360:-2", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
                           check=True, capture_output=True, timeout=300)
        except Exception as e:  # noqa: BLE001
            print(f"[render-scene] klip tonton gagal: {e}", flush=True)
            out = None
        hit = "sudah ada di cache" in r.stdout
        return jsonify({"ok": True, "cached_before": hit, "cache_mb": round(int(mm.group(2)) / 1048576.0, 1),
                        "url": f"/api/preview/file/{out.name}?t={int(time.time())}" if out else None})
    except Exception as e:  # noqa: BLE001
        print(f"[render-scene error] {e}", flush=True)
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        preview_lock.release()


@app.route("/api/preview/file/<path:name>")
def api_preview_file(name):
    pd = _pd()
    root = _preview_dir(pd).resolve()
    f = (root / os.path.basename(name)).resolve()
    if root not in f.parents or not f.is_file():
        return jsonify({"ok": False, "error": "File tidak ditemukan"}), 404
    mime = "video/mp4" if f.suffix == ".mp4" else "image/png"
    resp = send_file(f, mimetype=mime, conditional=True)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/film-check", methods=["POST"])
def api_film_check():
    """Validasi kecocokan teks scene untuk mode film (voice over mati). Body: {text, film_style?} atau {scenes: [{text, film_style?}]}."""
    data = request.get_json(silent=True) or {}
    if isinstance(data.get("scenes"), list):
        return jsonify({"ok": True, "results": film_check.check_scenes(data["scenes"])})
    return jsonify({"ok": True, "result": film_check.check_scene(data.get("text"), vlog=str(data.get("film_style") or "").lower() == "vlog")})


@app.route("/api/script-formats", methods=["GET"])
def api_script_formats():
    """Daftar format naskah untuk dropdown generate draft (cerita, edukasi, drama, vlog, ...)."""
    return jsonify({"ok": True, "formats": script_formats.list_formats()})


@app.route("/api/style-presets", methods=["GET"])
def api_style_presets():
    """Daftar preset gaya video untuk dropdown di UI."""
    return jsonify({"ok": True, "presets": style_presets.list_presets()})


@app.route("/api/style-presets/apply", methods=["POST"])
def api_style_presets_apply():
    """Nilai gaya sebuah preset untuk `count` scene + pengaturan tingkat video (aksi sekali jalan di UI:
    hasilnya disalin ke scene, bukan pengaturan global yang menimpa scene)."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    pid = str(data.get("preset") or "").strip().lower()
    if not style_presets.get(pid):
        return jsonify({"ok": False, "error": "Preset gaya tidak dikenal"}), 400
    try:
        count = max(1, min(200, int(data.get("count") or 1)))
    except (TypeError, ValueError):
        count = 1
    cat = _style_catalog(pd)
    return jsonify({"ok": True, "preset": pid,
                    "scenes": [style_presets.scene_style(pid, i, count, cat) for i in range(count)],
                    "settings": _clean_video_settings(style_presets.video_settings(pid, cat))})


@app.route("/api/reference/youtube", methods=["POST"])
def api_reference_youtube():
    """Ambil transkrip video YouTube (cadangan: Gemini menonton videonya) untuk disunting sebelum jadi bahan draft."""
    from storyvid import youtube
    url = youtube.find_url((request.get_json(silent=True) or {}).get("url"))
    if not url:
        return jsonify({"ok": False, "error": "Link YouTube tidak dikenali"}), 400
    story_gen._load_env()
    try:
        text, src = youtube.fetch_text(url, os.environ.get("GEMINI_API_KEY"), story_gen.GEMINI_DEFAULT_MODEL)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 502
    return jsonify({"ok": True, "text": text, "source": src, "url": url})


@app.route("/api/reference/web", methods=["POST"])
def api_reference_web():
    """Cari di web (Tavily) dan kembalikan teks yang bisa disunting sebelum jadi bahan draft."""
    from storyvid import websearch
    data = request.get_json(silent=True) or {}
    query = " ".join(str(data.get("query") or "").split())
    if not query:
        return jsonify({"ok": False, "error": "Isi kata kunci pencarian dulu"}), 400
    story_gen._load_env()
    try:
        found = websearch.tavily_search(query, topic="news" if data.get("news") is True else "general")
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 502
    text = websearch.editable_text(found)
    if not text:
        return jsonify({"ok": False, "error": "Tidak ada hasil. Coba kata kunci lain"}), 404
    return jsonify({"ok": True, "text": text, "sources": websearch.sources_of(found)})


@app.route("/api/story-draft", methods=["POST"])
def api_story_draft():
    """Buat draft scene dengan AI (tanpa render). Hasilnya diedit di tab Scene lalu dirender apa adanya."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    theme = str(data.get("video_theme") or "").strip()
    if not theme and str(data.get("reference_text") or "").strip():
        theme = "Buat naskah cerita dari bahan referensi"       # tema boleh kosong bila bahan referensi sudah diisi
    if not theme:
        return jsonify({"ok": False, "error": "Isi judul/tema atau bahan referensi dulu untuk membuat draft"}), 400
    hints = [s for s in (data.get("scenes") or [])
             if isinstance(s, dict) and str(s.get("text") or "").strip()]
    params = {
        "theme": theme,
        "scenes": hints,
        "bg_files": data.get("bg_files") or [],
        "bg_videos": (data.get("bg_videos") if isinstance(data.get("bg_videos"), list) else None),
        "gemini_api_key": str(data.get("gemini_api_key") or "").strip(),
        "ai_style": data.get("ai_style") is not False,   # bawaan aktif: AI memilih gaya video juga
        # Preset gaya video (style_presets): menggantikan pilihan gaya AI; kosong/"auto" = AI memilih sendiri.
        "style_preset": (str(data.get("style_preset") or "").strip().lower()
                         if style_presets.get(data.get("style_preset")) else ""),
    }
    params["ai_style"] = params["ai_style"] or bool(params["style_preset"])
    params["script_format"] = script_formats.clean_id(data.get("script_format"))      # format naskah (cerita/edukasi/drama/vlog/...); "" = otomatis
    params["web_search"] = data.get("web_search") is True       # referensi web (Tavily); hanya bila diminta eksplisit
    params["reference_text"] = str(data.get("reference_text") or "").strip()[:12000]       # bahan referensi hasil suntingan pengguna
    # Batas kalimat per scene untuk narasi AI (story_gen.SENT_LIMIT_RANGE); kosong = bawaan story_gen.
    params["sentences_per_scene"] = _num(data, "sentences_per_scene", story_gen.SENT_LIMIT_DEFAULT, int,
                                         story_gen.SENT_LIMIT_RANGE[0], story_gen.SENT_LIMIT_RANGE[1])
    try:
        story, warnings = _draft_story(params, pd)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 500
    scenes = [s for s in (story.get("scenes") or []) if isinstance(s, dict)]
    if not scenes:
        return jsonify({"ok": False, "error": "AI tidak menghasilkan scene. Coba ubah tema lalu ulangi."}), 502
    return jsonify({"ok": True, "title": story.get("title") or theme,
                    "intro_text": story.get("intro_text") or "",
                    "description": story.get("description") or "",
                    "scenes": scenes, "warnings": warnings, "script_format": params.get("script_format") or "",
                    "web_sources": params.get("web_sources") or [],
                    # Aset cerita (tokoh, lokasi, properti) hasil AI; scene merujuk lewat id di scene["entities"].
                    "entities": story.get("entities") if isinstance(story.get("entities"), list) else [],
                    # Pengaturan tingkat video pilihan AI (font narasi/intro, highlight, transisi pembuka, cinematic intro, ...),
                    # divalidasi seperti "pengaturan_video" JSON impor; kosong bila ai_style dimatikan.
                    "settings": _clean_video_settings(story.get("settings")) if params["ai_style"] else {}})


# Kunci per scene yang DIWARISI dari episode sebelumnya saat extend (gaya video, transisi, efek, bgm, intonasi, ...).
_CARRY_KEYS = tuple(_STYLE_KEYS) + ("bgm", "tone", "anim", "open_mode", "open_anim", "open_quote")


def _clean_series(raw):
    """Data serial di JSON cerita (kunci "seri"): nomor episode, ringkasan alur per episode, tokoh & gaya gambar."""
    raw = raw if isinstance(raw, dict) else {}
    try:
        ep = max(1, min(999, int(raw.get("episode") or 1)))
    except (TypeError, ValueError):
        ep = 1
    rk = raw.get("ringkasan") if isinstance(raw.get("ringkasan"), list) else []
    return {
        "episode": ep,
        "ringkasan": [str(x).strip()[:700] for x in rk if str(x).strip()][-30:],
        "karakter": str(raw.get("karakter") or "").strip()[:400],
        "gaya": str(raw.get("gaya") or "").strip()[:300],
    }


def _one_line(text, n):
    t = " ".join(str(text or "").replace("**", "").split())
    return t if len(t) <= n else t[:n].rstrip() + "..."


def _heuristic_summary(scenes, n=500):
    """Ringkasan cadangan (bila AI tidak memberi): kalimat pertama tiap scene."""
    parts = []
    for sc in scenes:
        sents = assets.split_into_sentences(assets.clean_markup(str(sc.get("text") or "")))
        if sents:
            parts.append(sents[0])
    return _one_line(" ".join(parts), n)


def _scene_kind(sc, anim_names, video_names):
    """Jenis background scene untuk prompt gambar (sama dengan aturan "Otomatis" di PromptPanel)."""
    bg = str(sc.get("bg") or "")
    if bg and bg in anim_names:
        return "frames"
    if bg and bg in video_names:
        return "video"
    return "image"


@app.route("/api/story-extend", methods=["POST"])
def api_story_extend():
    """Extend cerita: tulis EPISODE BARU yang melanjutkan JSON cerita yang ada (tema, scene, tokoh, prompt gambar, pengaturan).

    Episode lama ditimpa di UI (diarsipkan dulu ke projects/<nama>/episodes/). Alur dan tokoh dijaga lewat naskah episode
    sebelumnya + ringkasan serial; gaya per scene diwarisi dari episode sebelumnya; tokoh/gaya gambar dikunci saat prompt
    gambar episode baru dibuat. Pengaturan tingkat video tidak diubah."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    prev = [copy.deepcopy(x) for x in (data.get("scenes") or [])
            if isinstance(x, dict) and str(x.get("text") or "").strip()]
    if not prev:
        return jsonify({"ok": False, "error": "Belum ada episode sebelumnya. Impor JSON cerita atau buat draft dulu, lalu extend."}), 400
    theme = str(data.get("video_theme") or "").strip() or "Cerita bersambung"
    series = _clean_series(data.get("series"))
    ep_prev, ep_new = series["episode"], series["episode"] + 1
    prompts_prev = data.get("prompts") if isinstance(data.get("prompts"), dict) else {}
    character = str(prompts_prev.get("character") or "").strip() or series["karakter"]
    style = str(prompts_prev.get("style") or "").strip() or series["gaya"]
    bg_source = "2d" if str(data.get("bg_source") or "file") == "2d" else "file"
    gemini_key = str(data.get("gemini_api_key") or "").strip()
    intro_prev = str(data.get("intro_text") or "").strip()
    keep_titles = any(str(x.get("title") or "").strip() for x in prev)
    n_sent = _num(data, "sentences_per_scene", story_gen.SENT_LIMIT_DEFAULT, int,
                  story_gen.SENT_LIMIT_RANGE[0], story_gen.SENT_LIMIT_RANGE[1])
    _bg_videos, bg_names = _prepare_names({"bg_files": data.get("bg_files") or [],
                                           "bg_videos": (data.get("bg_videos") if isinstance(data.get("bg_videos"), list) else None),
                                           "bg_source": bg_source}, pd)
    cont = {
        "episode": ep_new, "n_scenes": max(2, min(8, len(prev))), "theme": theme,
        "description": str(data.get("description") or "").strip(), "intro_text": intro_prev,
        "scenes": prev, "series_summary": series["ringkasan"], "character": character, "style": style,
        "direction": str(data.get("direction") or "").strip(), "keep_titles": keep_titles,
        "ambience_names": assets.list_bgms(pd.root),     # suara latar yang boleh dipilih AI (dari assets/bgm)
        "entities": [e for e in (data.get("entities") or []) if isinstance(e, dict)],   # aset cerita lama: id dipakai ulang
    }
    main_bgm = str(data.get("main_bgm") or "").strip().lower()
    warnings = []
    try:
        story = story_gen.generate_story(
            theme, bg_names=bg_names, gemini_api_key=gemini_key or None, gemini_model="gemini-3.5-flash-lite",
            aistudio_api_key=str(data.get("aistudio_api_key") or "").strip() or None,
            warn_cb=warnings.append, sentences_per_scene=n_sent, continuation=cont,
            script_format=script_formats.clean_id(data.get("script_format")) or None)
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"Gagal membuat episode lanjutan: {e}"}), 500
    scenes = [x for x in (story.get("scenes") or []) if isinstance(x, dict)]
    if not scenes:
        return jsonify({"ok": False, "error": "AI tidak menghasilkan scene. Coba ulang extend."}), 502

    # Gaya video tiap scene diwarisi dari episode sebelumnya (bergilir bila jumlah scene berbeda); judul mengikuti pola lama.
    for i, sc in enumerate(scenes):
        ref = prev[i % len(prev)]
        for k in _CARRY_KEYS:
            if ref.get(k) not in (None, ""):
                sc[k] = copy.deepcopy(ref[k])
        sc["title_image"] = ""
        if not keep_titles:
            sc["title"] = ""
        sc["bg_source"] = bg_source
        # suara latar episode baru dipilih AI (tidak diwarisi); tanpa nama yang sama dengan BGM utama
        sc["ambience"] = [x for x in assets.clean_ambience(sc.get("ambience"), cont["ambience_names"])
                          if x["name"].lower() != main_bgm]
    if bg_source != "2d":
        assets.fill_scene_title_images(pd.root, scenes)   # aturan baku judul_scene_<n> (hanya yang masih kosong)

    # Ringkasan serial: episode sebelumnya (bila belum ada) + episode baru.
    summ = list(series["ringkasan"])
    if not summ:
        ps = _one_line(story.get("previous_summary"), 600) or _heuristic_summary(prev)
        if ps:
            summ.append(f"Episode {ep_prev}: {ps}")
    ns = _one_line(story.get("episode_summary"), 600) or _heuristic_summary(scenes)
    if ns:
        summ.append(f"Episode {ep_new}: {ns}")

    # Prompt gambar episode baru: tokoh & gaya lama DIKUNCI (hanya dibuat bila sebelumnya sudah ada tokoh/gaya gambar).
    new_prompts = None
    if bg_source != "2d" and data.get("make_prompts", True) is not False and (character or style):
        anim_names, video_names = set(assets.list_bg_anim(pd.root)), set(assets.list_bg_videos(pd.root))
        try:
            new_prompts = prompt_gen.generate(
                theme, str(story.get("intro_text") or ""),
                [{"text": x["text"], "title": x.get("title") or "", "bg": x.get("bg") or "",
                  "bg_frame_mode": x.get("bg_frame_mode") or "fps", "kind": _scene_kind(x, anim_names, video_names)}
                 for x in scenes],
                gemini_api_key=gemini_key, style_hint=style, character_hint=character,
                script_format=script_formats.clean_id(data.get("script_format")))
        except Exception as e:  # noqa: BLE001
            warnings.append(f"Prompt gambar episode baru belum dibuat ({e}). Tekan \"Buat prompt\" di tab Scene; "
                            "tokoh dan gaya gambar lama tetap tersimpan di serial.")
    if new_prompts:
        character = str(new_prompts.get("character") or character)
        style = str(new_prompts.get("style") or style)

    # Arsipkan episode lama (format sama dengan \"Simpan JSON\", bisa diimpor lagi) sebelum UI menimpanya.
    archived = ""
    try:
        arch = data.get("archive") if isinstance(data.get("archive"), dict) else {
            "_format": "storyvid-cerita", "_versi": 1, "theme": theme, "intro_text": intro_prev, "scenes": prev,
            "prompt_gambar_video": prompts_prev or None, "seri": series}
        adir = pd.root / "episodes"
        adir.mkdir(parents=True, exist_ok=True)
        fn = f"episode_{ep_prev}_{time.strftime('%Y%m%d_%H%M%S')}.json"
        (adir / fn).write_text(json.dumps(arch, ensure_ascii=False, indent=2), encoding="utf-8")
        archived = f"episodes/{fn}"
    except OSError as e:
        warnings.append(f"Episode lama tidak bisa diarsipkan otomatis ({e}). Simpan JSON manual bila perlu.")

    # Aset cerita: id lama yang dipakai ulang AI tetap membawa gambarnya (file); aset lama yang tidak disebut AI tetap dipertahankan.
    old_ents = {str(e.get("id") or ""): e for e in cont["entities"] if str(e.get("id") or "")}
    new_ents = [dict(e) for e in (story.get("entities") if isinstance(story.get("entities"), list) else []) if isinstance(e, dict)]
    seen_ids = set()
    for e in new_ents:
        eid = str(e.get("id") or "")
        seen_ids.add(eid)
        if eid in old_ents and not str(e.get("file") or "").strip():
            e["file"] = str(old_ents[eid].get("file") or "")
    new_ents += [dict(e) for i, e in old_ents.items() if i not in seen_ids]

    return jsonify({"ok": True, "episode": ep_new, "title": story.get("title") or theme,
                    "intro_text": story.get("intro_text") or "", "description": story.get("description") or "",
                    "scenes": scenes, "warnings": warnings, "prompts": new_prompts, "archived": archived,
                    "entities": new_ents,
                    "series": {"episode": ep_new, "ringkasan": summ[-30:], "karakter": character, "gaya": style}})


def _entity_character_hint(entities):
    """Tokoh dari Aset Cerita (type=character, ada deskripsi) -> 'Nama: ciri; Nama2: ciri' untuk prompt_gen (character_hint).
    Dengan ini prompt gambar/video memakai tokoh yang sama dengan gambar aset, bukan tokoh karangan AI. '' bila tidak ada."""
    segs = []
    for e in (entities if isinstance(entities, list) else []):
        if not isinstance(e, dict) or str(e.get("type") or "") != "character":
            continue
        name = re.sub(r"[^\w.\- ]+", " ", str(e.get("name") or "")).strip()[:24].strip()
        desc = re.sub(r"\s+", " ", str(e.get("desc") or "")).strip(" .;")
        if not name or not desc:
            continue
        name = name[0].upper() + name[1:]                  # format tokoh prompt_gen: nama diawali huruf kapital
        desc = re.sub(r"\.\s+", ", ", desc)                # satu kalimat per tokoh (kalimat berikutnya dibuang prompt_gen)
        segs.append(f"{name}: {desc}")
    return "; ".join(segs)


def _entity_prompt_list(raw_entities, scenes, image_style=None):
    """Prompt gambar tiap aset cerita (karakter, lokasi, properti) + nomor scene yang memakainya, urut sesuai scene.
    Prompt sama persis dengan yang dipakai /api/generate-entity. Aset yang belum dipakai scene mana pun ikut, dengan scenes=[]."""
    ents = prompt_gen.clean_entities(raw_entities)
    used = {}
    for n, s in enumerate(scenes, 1):
        for i in (s.get("entities") if isinstance(s.get("entities"), list) else []):
            used.setdefault(str(i).strip().lower(), []).append(n)
    order = {"character": 0, "location": 1, "prop": 2}
    out = []
    for e in ents:
        out.append({"id": e["id"], "type": e["type"], "name": e["name"], "desc": e["desc"], "file": e["file"] + ".png",
                    "scenes": used.get(e["id"].lower(), []),
                    "prompt": _entity_prompt(e["type"], e["desc"], image_style) if e["desc"] else ""})
    out.sort(key=lambda x: (0 if x["scenes"] else 1, (x["scenes"] or [0])[0], order[x["type"]]))
    return out


def _clean_collage_opts(raw):
    """Pengaturan kartu "Kolase objek": gaya masuk + gerak bawaan, dan latar (kertas | warna | gambar)."""
    raw = raw if isinstance(raw, dict) else {}
    enter = _choice(raw.get("enter"), tuple(collage.ENTERS) + tuple(collage.CV_ENTERS) + ("none",)) or ""
    motion = _choice(raw.get("motion"), tuple(collage.MOTIONS)) or ""
    bg = _choice(raw.get("bg"), collage.BG_MODES) or "paper"
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(raw.get("color") or "").strip())
    return {"enter": enter, "motion": motion, "bg": bg, "color": ("#" + m.group(1).lower()) if m else "",
            "image": os.path.basename(str(raw.get("image") or "").strip()),
            "text": "off" if str(raw.get("text") or "").strip().lower() == "off" else "on"}      # teks papan di atas kolase


def _clean_story_opts(raw):
    """Pengaturan kartu "Cerita 2D": lokasi / waktu tetap (kosong = otomatis), intensitas, kamera, perencana."""
    raw = raw if isinstance(raw, dict) else {}
    return {"genre": _choice(raw.get("genre"), assets.STORY_GENRES) or "horror",
            "setting": _choice(raw.get("setting"), story2d.SETTINGS) or "",
            "time": _choice(raw.get("time"), story2d.TIMES) or "",
            "intensity": _choice(raw.get("intensity"), story2d.INTENSITIES) or "mid",
            "camera": "off" if str(raw.get("camera") or "").lower() == "off" else "on",
            "look": str(raw.get("look") or "").lower() if str(raw.get("look") or "").lower() in ("color", "modern", "shadow", "stickman") else "silhouette",
            "dim": hybrid2d.clean_dim(raw.get("dim")),          # hybrid: redup adegan cerita di belakang papan (0..0.85)
            "planner": "keyword" if str(raw.get("planner") or "").lower() == "keyword" else "ai"}


@app.route("/api/story2d/options")
def api_story2d_options():
    return jsonify({"genres": list(assets.STORY_GENRES), "settings": list(story2d.SETTINGS), "times": list(story2d.TIMES),
                    "dim": {"default": hybrid2d.DIM_DEFAULT, "max": hybrid2d.DIM_MAX},
                    "kinds": list(story2d.KINDS), "poses": list(story2d.POSES), "props": list(story2d.PROPS),
                    "fx": list(story2d.FX), "intensities": list(story2d.INTENSITIES),
                    "by_genre": {g: {"settings": list(story2d.GENRE_SETTINGS[g]), "times": list(story2d.GENRE_TIMES[g]),
                                     "kinds": list(story2d.GENRE_KINDS[g]), "props": list(story2d.GENRE_PROPS[g]),
                                     "poses": list(story2d.GENRE_POSES[g])} for g in story2d.GENRES}})


@app.route("/api/stickers/catalog")
def api_stickers_catalog():
    """Katalog Stiker hidup untuk UI: varian maskot, ekspresi, pose, kulit, ikon, emoji, gaya masuk/gerak."""
    return jsonify(stickers.catalog())


@app.route("/api/stickers/preview")
def api_stickers_preview():
    """PNG pratinjau satu stiker: ?kind=mascot|icon|emoji&name=...&px=160."""
    kind = _choice(request.args.get("kind"), ("mascot", "icon", "emoji")) or "icon"
    try:
        px = max(32, min(512, int(request.args.get("px") or 160)))
    except ValueError:
        px = 160
    name = str(request.args.get("name") or "").strip().lower()
    if kind == "icon" and not stickers.icon_exists(name):
        return jsonify({"error": "stiker tidak ditemukan"}), 404
    try:
        data = stickers.preview_png(kind, name, px)
    except Exception:       # noqa: BLE001  (nama emoji tak dikenal, dll.)
        data = None
    if not data:
        return jsonify({"error": "stiker tidak ditemukan"}), 404
    import io
    return send_file(io.BytesIO(data), mimetype="image/png", max_age=3600)


@app.route("/api/collage-assets", methods=["POST"])
def api_collage_assets():
    """Aset objek obj_scene_<n>_<k> yang ada untuk satu scene (urut), plus daftar kalimat scene. JSON: scene (nomor, mulai 1), text."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    try:
        n = max(1, int(data.get("scene") or 1))
    except (TypeError, ValueError):
        n = 1
    sentences = [x for x in assets.split_into_sentences(str(data.get("text") or "")) if x.strip()]
    objs = [{"name": nm, "file": os.path.basename(p)} for nm, p in collage.find_objects(pd.root, n)]
    return jsonify({"ok": True, "scene": n, "objects": objs, "sentences": sentences})


@app.route("/api/collage-plan", methods=["POST"])
def api_collage_plan():
    """Rencana kolase satu scene dari AI (melihat gambar objek): isi awal daftar objek di tab Scene. JSON: scene (nomor), text,
    names (opsional, urutan objek; kosong = aset obj_scene_<n>_<k> yang ada)."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    try:
        n = max(1, int(data.get("scene") or 1))
    except (TypeError, ValueError):
        n = 1
    sentences = [x for x in assets.split_into_sentences(str(data.get("text") or "")) if x.strip()]
    if not sentences:
        return jsonify({"ok": False, "error": "Teks scene kosong."}), 400
    names = [os.path.splitext(os.path.basename(str(x)))[0] for x in (data.get("names") or []) if str(x).strip()]
    found = [(nm, assets.find_bg(pd.root, nm)) for nm in (names or [nm for nm, _p in collage.find_objects(pd.root, n)])]
    found = [(nm, p) for nm, p in found if p][:collage.MAX_PER_SENT * len(sentences)]
    if not found:
        return jsonify({"ok": False, "error": f"Belum ada aset objek untuk scene {n} (obj_scene_{n}_1, obj_scene_{n}_2, ...)."}), 400
    story_gen._load_env()
    key = str(data.get("gemini_api_key") or "").strip() or os.environ.get("GEMINI_API_KEY", "")
    spec = None
    try:
        spec = collage.ai_plan([x[0] for x in found], [x[1] for x in found], sentences, key or None, tag=f"scene {n}")
    except Exception as e:  # noqa: BLE001
        print(f"[kolase] rencana AI gagal: {e}", flush=True)
    note = ""
    if spec is None or not spec["objects"]:
        spec = collage.heuristic_plan([x[0] for x in found], len(sentences))
        note = "AI tidak tersedia: objek disebar rata mengikuti kalimat."
    objs = [{k: o.get(k, "") for k in ("name", "sentence", "word", "pos", "size", "enter", "motion", "exit")} for o in spec["objects"]]
    return jsonify({"ok": True, "scene": n, "objects": objs, "sentences": sentences, "note": note})


@app.route("/api/scene-prompts", methods=["POST"])
def api_scene_prompts():
    """Prompt gambar / video / frame animasi (bahasa Inggris, 9:16) untuk scene di daftar, dibuat AI.
    Tidak berlaku untuk latar 2D. Satu panggilan AI untuk semua scene (lihat storyvid/prompt_gen.py)."""
    data = request.get_json(silent=True) or {}
    if str(data.get("bg_source") or "file") == "2d":
        return jsonify({"ok": False, "error": "Latar 2D digambar otomatis dari cerita, jadi tidak perlu prompt gambar."}), 400
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict) and str(s.get("text") or "").strip()]
    if not scenes:
        return jsonify({"ok": False, "error": "Belum ada scene bertext. Tambah scene atau buat draft dulu."}), 400
    if str(data.get("bg_mix") or "off") == "collage":
        # kolase objek: satu prompt per objek (obj_scene_<n>_<k>), gaya seragam; latar polos scene hanya bila mode latar = gambar
        _opts = _clean_collage_opts(data.get("collage"))
        try:
            res = prompt_gen.generate_collage(
                str(data.get("video_theme") or "").strip(), str(data.get("intro_text") or "").strip(), scenes,
                gemini_api_key=str(data.get("gemini_api_key") or "").strip(),
                style_hint=imagegen.style_directive(data.get("image_style")) or style_presets.image_style(data.get("style_preset")),
                script_format=script_formats.clean_id(data.get("script_format")),
                with_bg=_opts.get("bg") == "image")
        except ValueError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        except Exception as e:  # noqa: BLE001
            return jsonify({"ok": False, "error": str(e)}), 502
        res["entities"] = []
        return jsonify({"ok": True, **res})
    try:
        res = prompt_gen.generate(
            str(data.get("video_theme") or "").strip(), str(data.get("intro_text") or "").strip(), scenes,
            gemini_api_key=str(data.get("gemini_api_key") or "").strip(),
            # tokoh dari Aset Cerita dikunci (sama dengan gambar aset); kosong = AI membuat tokoh sendiri
            character_hint=_entity_character_hint(data.get("entities")),
            entities=data.get("entities"),       # aset cerita jadi gambar referensi: prompt bg_/judul_ tidak mengulang deskripsinya
            # gaya gambar pilihan pengguna (realistik, sketsa, ...) menang atas gaya preset
            style_hint=imagegen.style_directive(data.get("image_style")) or style_presets.image_style(data.get("style_preset")),
            photo_card=str(data.get("bg_mix") or "off") == "card",      # gabung 2D: gambar jadi kartu foto (komposisi persegi)
            script_format=script_formats.clean_id(data.get("script_format")))      # format naskah: arah visual (iklan = produk, tutorial = langkah, ...)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 502
    res["entities"] = _entity_prompt_list(data.get("entities"), scenes, data.get("image_style"))
    return jsonify({"ok": True, **res})


@app.route("/api/cancel", methods=["POST"])
def api_cancel():
    """Batalkan render yang sedang berjalan."""
    global _render_cancelled, _render_proc
    with render_lock:
        if not render_status.get("running"):
            return jsonify({"ok": False, "error": "Tidak ada render yang berjalan"}), 400
        _render_cancelled = True
    # Terminate langsung (jika masih ada proses)
    try:
        if _render_proc is not None and _render_proc.poll() is None:
            _render_proc.terminate()
    except Exception:
        pass
    _set(message="Membatalkan render...", progress=render_status.get("progress", 0))
    return jsonify({"ok": True})


@app.route("/api/status")
def api_status():
    return jsonify(render_status)


@app.route("/api/download/<path:filename>")
def api_download(filename):
    pd = _pd()
    root = pd.output.resolve()
    p = (pd.output / os.path.basename(filename)).resolve()
    if root not in p.parents or not p.is_file():
        return jsonify({"ok": False, "error": "File tidak ditemukan"}), 404
    # inline untuk pemutar <video>; tambah ?dl=1 untuk paksa download
    return send_file(p, mimetype="video/mp4", as_attachment=request.args.get("dl") == "1",
                     download_name=p.name, conditional=True)


@app.route("/api/videos")
def api_videos():
    """Daftar file video hasil generate di folder output."""
    pd = _pd()
    pd.output.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(pd.output.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True):
        files.append({
            "name": p.name,
            "size": p.stat().st_size,
            "mtime": p.stat().st_mtime,
        })
    return jsonify({"ok": True, "videos": files})


@app.route("/api/thumbnail/<path:filename>")
def api_thumbnail(filename):
    """Buat/kembalikan thumbnail (frame tengah) dari video hasil render."""
    pd = _pd()
    pd.thumbs.mkdir(parents=True, exist_ok=True)
    root = pd.output.resolve()
    p = (pd.output / os.path.basename(filename)).resolve()
    if root not in p.parents or not p.is_file():
        return jsonify({"ok": False, "error": "Video tidak ditemukan"}), 404

    thumb = pd.thumbs / f"{p.stem}.jpg"
    if not thumb.is_file():
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", "00:00:01",
                    "-i", str(p),
                    "-frames:v", "1",
                    "-q:v", "3",
                    str(thumb),
                ],
                check=True,
                capture_output=True,
            )
        except Exception as e:  # noqa: BLE001
            return jsonify({"ok": False, "error": str(e)}), 500

    return send_file(thumb, mimetype="image/jpeg")


# ---------------------------------------------------------------- paket publikasi: judul, deskripsi, hashtag, thumbnail
def _covers_dir(pd):
    d = pd.output / "thumbnails"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cover_path(pd, name):
    """Path file thumbnail di folder thumbnails projek (anti path-traversal), atau None."""
    root = _covers_dir(pd).resolve()
    p = (root / os.path.basename(str(name or ""))).resolve()
    return p if root in p.parents and p.is_file() else None


@app.route("/api/publish-kit", methods=["POST"])
def api_publish_kit():
    """Saran judul (5 sudut pandang), deskripsi, hashtag, teks thumbnail dan prompt gambar thumbnail dari naskah.

    JSON (semua opsional): platform ('youtube'|'shorts'|'tiktok'|'instagram'), aspect ('16:9'|'9:16'|'1:1'),
    video_theme, intro_text, scenes. Tanpa scenes, memakai cerita tersimpan projek (cerita.json)."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    title = str(data.get("video_theme") or "").strip()
    intro = str(data.get("intro_text") or "").strip()
    scenes = [x for x in (data.get("scenes") or []) if isinstance(x, dict)]
    if not scenes:
        f = pd.root / PROJECT_STORY_FILE
        try:
            saved = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        except (ValueError, OSError):
            saved = {}
        scenes = [x for x in (saved.get("scenes") or []) if isinstance(x, dict)]
        title = title or str(saved.get("theme") or "").strip()
        intro = intro or str(saved.get("intro_text") or "").strip()
    platform = str(data.get("platform") or "youtube").strip().lower()
    aspect = str(data.get("aspect") or "16:9").strip()
    try:
        res = publish_kit.suggest(
            title, intro, scenes, platform=platform, aspect=aspect,
            nawaku_key=str(data.get("nawaku_api_key") or "").strip() or None,
            gemini_key=str(data.get("gemini_api_key") or "").strip() or None)
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e)}), 502
    res["ok"] = True
    res["theme"] = title
    return jsonify(res)


@app.route("/api/cover-make", methods=["POST"])
def api_cover_make():
    """Buat thumbnail JPEG: gambar latar + teks besar (digambar sendiri, jadi huruf selalu benar).

    JSON: source ('ai' | 'frame' | 'src'), aspect ('16:9' | '9:16' | '1:1'), text (boleh pakai **kata aksen**),
    text_style ('yellow'|'white'|'box'), text_pos ('top'|'center'|'bottom'; kosong = otomatis), font (file di assets/fonts).
      - ai:    prompt (wajib), style (id gaya gambar AI, opsional) -> gambar dibuat lewat rantai Nawaku -> AI Studio
      - frame: video (nama file di output), time (detik; kosong = frame terbaik otomatis)
      - src:   src (latar dari panggilan sebelumnya) -> hanya ganti teks/gaya, tanpa biaya AI lagi
    Respons memuat 'src' agar latar bisa dipakai ulang."""
    pd = _pd()
    data = request.get_json(silent=True) or {}
    aspect = str(data.get("aspect") or "16:9").strip()
    if aspect not in publish_kit.COVER_ASPECTS:
        return jsonify({"ok": False, "error": "aspect harus 16:9, 9:16 atau 1:1"}), 400
    source = str(data.get("source") or "ai").strip().lower()
    cdir = _covers_dir(pd)
    text = str(data.get("text") or "").strip()[:140]
    base = "thumb"
    src_name, picked_t = None, None
    try:
        if source == "src":
            sp = _cover_path(pd, data.get("src"))
            if not sp or not sp.name.startswith("_src_"):
                return jsonify({"ok": False, "error": "Latar sebelumnya tidak ditemukan, buat ulang dari awal"}), 404
            img, src_name = Image.open(sp).convert("RGB"), sp.name
        elif source == "frame":
            vname = os.path.basename(str(data.get("video") or ""))
            vp = (pd.output / vname).resolve()
            if not vname or pd.output.resolve() not in vp.parents or not vp.is_file():
                return jsonify({"ok": False, "error": "Video tidak ditemukan di output projek"}), 404
            base = assets.safe_name(vp.stem, default="cover")
            t = data.get("time")
            if t in (None, ""):
                img, picked_t = publish_kit.best_frame(str(vp))
            else:
                picked_t = max(0.0, float(t))
                img = publish_kit.frame_at(str(vp), picked_t)
        elif source == "ai":
            prompt = str(data.get("prompt") or "").strip()
            if not prompt:
                return jsonify({"ok": False, "error": "Prompt gambar thumbnail kosong"}), 400
            full = imagegen.apply_style(prompt, data.get("style"))
            if "no text" not in prompt.lower():
                full += "\n\nNo text, no letters, no captions, no watermark, no logo."
            raw = imagegen.generate_image(
                full, aspect=aspect,
                nawaku_key=str(data.get("nawaku_api_key") or "").strip() or None,
                aistudio_key=str(data.get("aistudio_api_key") or "").strip() or None)
            img = Image.open(io.BytesIO(raw)).convert("RGB")
        else:
            return jsonify({"ok": False, "error": "source harus 'ai', 'frame' atau 'src'"}), 400
    except imagegen.ImageGenError as e:
        return jsonify({"ok": False, "error": str(e)}), 502
    except (ValueError, OSError) as e:
        return jsonify({"ok": False, "error": f"Gambar latar tidak valid: {e}"}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"Gagal membuat latar thumbnail: {e}"}), 500

    ts = int(time.time() * 1000)
    if src_name is None:      # simpan latar mentah supaya teks bisa diganti tanpa membuat gambar/frame lagi
        src_name = f"_src_{ts}.jpg"
        img.save(cdir / src_name, "JPEG", quality=95)
        for old in sorted(cdir.glob("_src_*.jpg"), key=lambda x: x.stat().st_mtime)[:-12]:
            old.unlink(missing_ok=True)      # simpan 12 latar terakhir saja
    try:
        jpg = publish_kit.compose(img, aspect, text, str(data.get("text_style") or "yellow"),
                                  str(data.get("text_pos") or "") or None,
                                  fonts_dir=str(ASSETS / "fonts"), font_name=_font_file(data.get("font")))
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"Gagal menyusun thumbnail: {e}"}), 500
    name = f"cover_{base}_{aspect.replace(':', 'x')}_{ts}.jpg"
    (cdir / name).write_bytes(jpg)
    return jsonify({"ok": True, "name": name, "src": src_name, "aspect": aspect, "bytes": len(jpg),
                    "time": picked_t, "url": f"/api/cover/{name}"})


@app.route("/api/cover/<path:name>")
def api_cover_file(name):
    pd = _pd()
    p = _cover_path(pd, name)
    if not p:
        return jsonify({"ok": False, "error": "Thumbnail tidak ditemukan"}), 404
    return send_file(p, mimetype="image/jpeg", as_attachment=request.args.get("dl") == "1", download_name=p.name)


@app.route("/api/cover/<path:name>", methods=["DELETE"])
def api_cover_delete(name):
    p = _cover_path(_pd(), name)
    if not p:
        return jsonify({"ok": False, "error": "Thumbnail tidak ditemukan"}), 404
    p.unlink()
    return jsonify({"ok": True})


@app.route("/api/covers")
def api_covers():
    """Daftar thumbnail jadi (terbaru dulu); latar mentah (_src_*) tidak ikut."""
    pd = _pd()
    items = [{"name": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime}
             for p in sorted(_covers_dir(pd).glob("cover_*.jpg"), key=lambda x: x.stat().st_mtime, reverse=True)]
    return jsonify({"ok": True, "covers": items})


@app.route("/api/video/<path:filename>", methods=["DELETE"])
def api_delete_video(filename):
    """Hapus file video hasil generate."""
    pd = _pd()
    root = pd.output.resolve()
    p = (pd.output / os.path.basename(filename)).resolve()
    if root not in p.parents or not p.is_file():
        return jsonify({"ok": False, "error": "Video tidak ditemukan"}), 404
    p.unlink()
    return jsonify({"ok": True})


@app.route("/api/story")
def api_story():
    """Lihat JSON cerita terakhir yang dirender (jika ada)."""
    pd = _pd()
    p = last_story_path
    if not p or not Path(p).exists():
        cands = sorted(pd.stories.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        p = cands[0] if cands else None
    if p:
        return jsonify(json.loads(Path(p).read_text(encoding="utf-8")))
    return jsonify({"error": "belum ada cerita"}), 404


# ---------------------------------------------------------------- projek: daftar / buat / hapus

@app.route("/api/projects")
def api_projects():
    """Daftar projek (folder di projects/)."""
    PROJECTS.mkdir(parents=True, exist_ok=True)
    out = []
    for d in sorted(PROJECTS.iterdir(), key=lambda x: x.name.lower()):
        if d.is_dir() and _PROJ_RE.match(d.name):
            vids = list((d / "output").glob("*.mp4")) if (d / "output").is_dir() else []
            out.append({"name": d.name, "videos": len(vids)})
    return jsonify({"ok": True, "projects": out, "default": DEFAULT_PROJECT})


@app.route("/api/projects", methods=["POST"])
def api_project_create():
    data = request.get_json(silent=True) or {}
    name = _slug(data.get("name"))
    if not name:
        return jsonify({"ok": False, "error": "Nama projek wajib diisi (huruf, angka, _ atau -)"}), 400
    if (PROJECTS / name).exists():
        return jsonify({"ok": False, "error": f"Projek '{name}' sudah ada"}), 409
    ProjectDirs(name).ensure()
    return jsonify({"ok": True, "name": name})


@app.route("/api/projects/<name>", methods=["DELETE"])
def api_project_delete(name):
    if not _PROJ_RE.match(name):
        return jsonify({"ok": False, "error": "Nama projek tidak valid"}), 400
    if name == DEFAULT_PROJECT:
        return jsonify({"ok": False, "error": "Projek default tidak bisa dihapus"}), 400
    target = PROJECTS / name
    if not target.is_dir():
        return jsonify({"ok": False, "error": "Projek tidak ditemukan"}), 404
    with render_lock:
        if render_status.get("running") and render_status.get("project") == name:
            return jsonify({"ok": False, "error": "Projek ini sedang dipakai render"}), 409
    shutil.rmtree(target)
    return jsonify({"ok": True})


if __name__ == "__main__":
    # Default 5050 supaya tidak bentrok dengan mcp-server (3000).
    # Pakai BACKEND_PORT (bukan PORT, karena PORT dipakai mcp-server).
    app.run(host="0.0.0.0", port=int(os.environ.get("BACKEND_PORT", "5050")), debug=False)
