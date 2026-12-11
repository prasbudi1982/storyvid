#!/usr/bin/env python3
"""storyvid: cerita (JSON) -> video MP4 vertikal, dengan teks karaoke dan karakter kartun."""
import argparse
import hashlib
import math
import json
import os
import re
import subprocess
import shutil
import time

from PIL import Image, ImageOps

from storyvid import tokoh, bggen, assets, audio, board2d, collage, dialog, hybrid2d, keypop, objectgen, scene2d, script_formats, stickers, story2d, story_gen, tts, tts_presets, vidchain
from storyvid.audio import mix_bgm, typing_click_track, mix_audio, mix_ambience
from storyvid.anim import iter_video_frames, render_handwriting, INTRO_ANIMS, QuoteCard, RecapCard
from storyvid.renderer import SceneRender, TitleFx
from storyvid.video import FFmpegWriter
from storyvid.transitions import apply_transition, TRANSITIONS
ROOT = os.path.dirname(os.path.abspath(__file__))
PROJ = ROOT  # folder projek aktif (aset bg/karakter/bgm); default = ROOT (mode CLI lama)
CACHE = os.path.join(ROOT, "cache")
BUILD = os.environ.get("STORYVID_BUILD") or os.path.join(ROOT, "build")   # preview memakai folder sendiri agar tidak bentrok dengan render
DEFAULT_VOICE = "id-ID-ArdiNeural"

# --- Konstanta intro typewriter (judul global) ---
INTRO_CPS = 10.0            # kecepatan ketik (karakter/detik)
INTRO_TYPEWRITER_MIN = 3.0  # durasi minimal animasi ketik (detik)
INTRO_LEAD = 1.0            # jeda BG title sebelum typewriter mulai (detik)
INTRO_TAIL = 3.0            # jeda BG + teks lengkap sebelum scene (detik)


def _tone_of(sc, a, story):
    """Preset intonasi suara: field 'tone' scene > --tts-preset > 'tone' cerita > netral."""
    return tts_presets.normalize(sc.get("tone") or getattr(a, "tts_preset", None) or story.get("tone"))


def _pick(arg, available):
    """--bg-files (dipisah koma) -> nama aset yang valid; kosong = semua aset."""
    names = []
    for x in (arg or "").split(","):
        m = assets.match_name(x.strip(), available)
        if m and m not in names:
            names.append(m)
    return names or list(available)


def _resolve_text_areas(sc, n):
    """Posisi teks tiap kalimat scene ke-n: STATIS, satu preset 3x3 (bawaan bawah tengah) untuk semua kalimat."""
    sentences = [x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()]
    if not sentences:
        return
    sc["text_areas"] = [assets.static_text_area(sc.get("text_pos"), x) for x in sentences]
    print(f"[scene {n}] posisi teks statis: {sc.get('text_pos')}", flush=True)


def _resolve_board(sc, n, sentences, title, api_key=None):
    """Latar 2D gaya papan presentasi (bg2d_style=board): spesifikasi elemen dari JSON, cache, atau AI (cadangan: alur kotak)."""
    spec = None
    n_sent = max(1, len(sentences))
    if isinstance(sc.get("scene2d"), dict) and sc["scene2d"].get("style") == "board":     # spesifikasi manual dari JSON
        spec = board2d.normalize_board_spec(sc["scene2d"], n_sent)
        if spec["elements"]:
            print(f"[scene {n}] papan: spesifikasi dari JSON ({len(spec['elements'])} elemen)", flush=True)
        else:
            spec = None
    if spec is None:
        _cards = [(("foto" if len(sc.get("_mix_photos") or []) == 1 else f"foto{k + 1}"), ph["sentence"])
                  for k, ph in enumerate(sc.get("_mix_photos") or [])]
        _fmt = "bandingkan" if script_formats.clean_id(sc.get("script_format")) == "bandingkan" else ""      # hanya format yang memengaruhi papan
        _key_src = ["board-v2p" if _cards else "board-v1", sentences, title, _cards] + ([_fmt] if _fmt else [])      # format lain: kunci cache lama tetap
        key = hashlib.sha1(json.dumps(_key_src, ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
        cache_file = os.path.join(PROJ, "cache", "scene2d", f"board-{key}.json")
        if os.path.isfile(cache_file):
            try:
                spec = json.load(open(cache_file, encoding="utf-8"))
                print(f"[scene {n}] papan: dari cache", flush=True)
            except (OSError, ValueError):
                spec = None
        if spec is None:
            story_gen._load_env()
            print(f"[scene {n}] papan: AI menyusun elemen dari cerita ...", flush=True)
            spec = story_gen.board_spec_for_scene(sentences, api_key or os.environ.get("GEMINI_API_KEY"), tag=f"scene {n}",
                                                  photos=_cards, script_format=_fmt or None)
            if spec is None:
                print(f"[scene {n}] papan: AI tidak tersedia -> alur kotak dari kalimat", flush=True)
                spec = board2d.heuristic_board_spec(sentences, title=title)    # tidak di-cache
            else:
                try:
                    os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                    json.dump(spec, open(cache_file, "w", encoding="utf-8"), ensure_ascii=False)
                except OSError:
                    pass
    _photos = sc.get("_mix_photos") or []
    if _photos and not any(e.get("type") == "photo" for e in spec["elements"]):
        # gabung 2D (kartu foto): satu kartu per kalimat (maks 4), muncul saat kalimatnya dibacakan; panah menghubungkan urutannya
        cards, arrows = [], []
        for k, ph in enumerate(_photos):
            cid = "foto" if len(_photos) == 1 else f"foto{k + 1}"
            cards.append({"type": "photo", "id": cid, "sentence": ph["sentence"], "src": ph["src"]})
            if k > 0:
                arrows.append({"type": "arrow", "from": cards[k - 1]["id"], "to": cid, "sentence": ph["sentence"]})
        spec = dict(spec, elements=cards + arrows + list(spec["elements"]))
    sc["scene2d"] = spec
    sc.pop("title_scene2d", None)
    print(f"[scene {n}] papan: tema {sc.get('bg2d_board_theme') or spec['theme']}, elemen: "
          + ", ".join(f"{e['type']}@{e['sentence']}" for e in spec["elements"]), flush=True)
    return True


def _apply_bg_mix(sc, n):
    """Gabung bg gambar + 2D (bg_mix=card): scene ber-bg gambar diam dirender sebagai papan 2D dengan foto sebagai kartu.

    Satu kartu per kalimat (maks 4): gambar bg_scene_<n>_s1, _s2, ... (urut); tiap kartu muncul saat kalimatnya dibacakan.
    Bila gambar per kalimat tidak ada, bg scene (satu gambar diam) dipakai sebagai satu kartu. Kalimat lebih banyak dari gambar
    dibagi rata (kartu k muncul di kalimat pertama kelompoknya). Tidak untuk video/frame, mode film, atau bg kosong."""
    sc.pop("_mix_photos", None)
    if str(sc.get("bg_mix") or "off").lower() != "card" or str(sc.get("bg_source") or "file").lower() != "file":
        return False
    if _narration_off(sc):
        print(f"[scene {n}] gabung 2D dilewati: mode film tidak didukung", flush=True)
        return False
    found = []
    for k in range(1, 5):
        p = assets.find_bg(PROJ, f"bg_scene_{n}_s{k}")
        if not p:
            break
        found.append(p)
    n_sent = max(1, len([x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()]))
    if found:
        found = found[:n_sent]
        photos = [{"src": p, "sentence": next(i for i in range(n_sent) if i * len(found) // n_sent == k)} for k, p in enumerate(found)]
    else:
        p = assets.find_bg(PROJ, sc.get("bg", ""))
        if not p:
            print(f"[scene {n}] gabung 2D dilewati: tidak ada gambar kartu (bg_scene_{n}_s1 / bg scene bukan gambar diam) -> latar biasa", flush=True)
            return False
        photos = [{"src": p, "sentence": 0}]
    sc["_mix_photos"] = photos
    sc["bg_source"] = "2d"          # dirender sebagai papan; foto masuk lewat elemen kartu
    print(f"[scene {n}] gabung 2D: {len(photos)} kartu foto (kalimat " + ", ".join(str(x['sentence'] + 1) for x in photos) + ")", flush=True)
    return True


def _apply_bg_backdrop(sc, n):
    """Gambar/video jadi latar papan 2D (bg_mix=backdrop): scene ber-bg gambar, kumpulan frame, atau video dirender sebagai
    papan presentasi transparan di atas bg itu (diredupkan, bg2d_dim). Renderer memakai BackdropBoard bila sc["_backdrop"].

    Hanya gaya papan (bukan cerita siluet / hybrid / kolase), bukan mode film, dan bg scene harus ada; selain itu latar biasa."""
    sc.pop("_backdrop", None)
    if str(sc.get("bg_mix") or "off").lower() != "backdrop" or str(sc.get("bg_source") or "file").lower() != "file":
        return False
    if _narration_off(sc):
        print(f"[scene {n}] latar papan dilewati: mode film tidak didukung", flush=True)
        return False
    _bg = sc.get("bg", "")
    if not (assets.find_bg(PROJ, _bg) or assets.find_bg_video(PROJ, _bg) or assets.list_bg_frames(PROJ, _bg)):
        print(f"[scene {n}] latar papan dilewati: tidak ada gambar/video bg untuk scene ini -> latar biasa", flush=True)
        return False
    # "Gaya 2D" (board/story/hybrid) hanya pilihan untuk sumber 2D dan disembunyikan saat sumber = file, jadi nilai sisa
    # (mis. hybrid dari pemakaian lama) tidak boleh membatalkan backdrop: backdrop selalu papan presentasi.
    if str(sc.get("bg2d_style") or "board").lower() != "board":
        print(f"[scene {n}] latar papan: gaya 2D '{sc.get('bg2d_style')}' (sisa pengaturan lama) diabaikan, memakai papan presentasi", flush=True)
    sc["bg2d_style"] = "board"
    _sd = sc.get("scene2d") if isinstance(sc.get("scene2d"), dict) else {}
    if _sd.get("style") != "board":
        sc.pop("scene2d", None)         # spesifikasi gaya lain (story/hybrid/collage) yang basi: papan disusun ulang
    sc["_backdrop"] = True
    sc["bg_source"] = "2d"          # dirender lewat jalur papan 2D; bg tetap dibaca renderer sebagai lapisan dasar
    print(f"[scene {n}] latar papan: bg '{_bg}' sebagai latar di bawah papan (redup {sc.get('bg2d_dim', 0.4)})", flush=True)
    return True


def _apply_collage(sc, n):
    """Kolase objek (bg_mix=collage): scene dirender sebagai kolase dari aset obj_scene_<n>_<k> (PNG transparan, 1 objek = 1 gambar).
    Tidak untuk mode film, atau scene tanpa aset objek (-> latar biasa)."""
    sc.pop("_collage_objs", None)
    if str(sc.get("bg_mix") or "off").lower() != "collage" or str(sc.get("bg_source") or "file").lower() != "file":
        return False
    if _narration_off(sc):
        print(f"[scene {n}] kolase dilewati: mode film tidak didukung", flush=True)
        return False
    found = collage.resolve_assets(PROJ, n, sc.get("scene2d"))
    if not found:
        print(f"[scene {n}] kolase dilewati: tidak ada aset obj_scene_{n}_1 -> latar biasa", flush=True)
        return False
    sc["_collage_objs"] = found
    sc["bg_source"] = "2d"          # dirender lewat jalur latar 2D dengan CollageBoard
    return True


def _resolve_collage(sc, n, sentences, api_key=None):
    """Spesifikasi kolase scene: dari JSON (scene2d style=collage), cache, atau AI melihat gambar objek (cadangan: sebar rata)."""
    objs = sc.pop("_collage_objs", None) or []
    n_sent = max(1, len(sentences))
    names, paths = [x[0] for x in objs], [x[1] for x in objs]
    spec = None
    manual = False
    if isinstance(sc.get("scene2d"), dict) and sc["scene2d"].get("style") == "collage":      # spesifikasi manual dari JSON / daftar objek di tab Scene
        spec = collage.normalize_spec(sc["scene2d"], n_sent)
        manual = bool(spec["objects"])
        if spec["objects"]:
            print(f"[scene {n}] kolase: spesifikasi dari JSON ({len(spec['objects'])} objek)", flush=True)
        else:
            spec = None
    if spec is None:
        sig = []
        for _nm, _p in objs:
            try:
                sig.append((_nm, os.path.getsize(_p), int(os.path.getmtime(_p))))
            except OSError:
                sig.append((_nm, 0, 0))
        key = hashlib.sha1(json.dumps(["collage-v2", sentences, sig], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
        cache_file = os.path.join(PROJ, "cache", "scene2d", f"collage-{key}.json")
        if os.path.isfile(cache_file):
            try:
                spec = collage.normalize_spec(json.load(open(cache_file, encoding="utf-8")), n_sent)
                print(f"[scene {n}] kolase: dari cache", flush=True)
            except (OSError, ValueError):
                spec = None
        if spec is None or not spec["objects"]:
            story_gen._load_env()
            print(f"[scene {n}] kolase: AI menata {len(names)} objek dari cerita ...", flush=True)
            spec = collage.ai_plan(names, paths, sentences, api_key or os.environ.get("GEMINI_API_KEY"), tag=f"scene {n}")
            if spec is None or not spec["objects"]:
                print(f"[scene {n}] kolase: AI tidak tersedia -> objek disebar rata mengikuti kalimat", flush=True)
                spec = collage.heuristic_plan(names, n_sent)       # tidak di-cache
            else:
                try:
                    os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                    json.dump(spec, open(cache_file, "w", encoding="utf-8"), ensure_ascii=False)
                except OSError:
                    pass
    spec = collage.attach_paths(spec, PROJ)
    spec = collage.apply_options(spec, sc.get("collage_opts"), PROJ, n, scene_bg=str(sc.get("bg") or ""), manual=manual)
    if not spec["objects"]:
        sc["bg_source"] = "file"
        sc.pop("scene2d", None)
        print(f"[scene {n}] kolase: tidak ada objek yang bisa dipakai -> latar biasa", flush=True)
        return False
    sc["scene2d"] = spec
    sc.pop("title_scene2d", None)
    print(f"[scene {n}] kolase: " + ", ".join(f"{o['name']}@{o['sentence'] + 1}" + (f"({o['word']})" if o["word"] else "")
                                             for o in spec["objects"]), flush=True)
    return True


_STORY_PREV = {}      # lokasi / waktu scene sebelumnya: dipakai bila scene ini tidak menyebutnya (kelanjutan cerita)
_STORY_CAST = []      # pemeran tetap cerita 2D: tokoh yang sama memakai id / kind / warna / ukuran yang sama di semua scene


def _is_story_scene(sc):
    sd = sc.get("scene2d") if isinstance(sc.get("scene2d"), dict) else {}
    return str(sc.get("bg_source") or "file").lower() == "2d" and (str(sc.get("bg2d_style") or "board").lower() in ("story", "hybrid") or sd.get("style") in ("story", "hybrid"))


def _plan_story_cast(story, api_key=None):
    """Pemeran tetap untuk seluruh cerita 2D, disusun SEKALI dari semua scene (sebelum --only-scene mempersempit scene), supaya
    pratinjau satu scene pun memakai rupa tokoh yang sama dengan render penuh. Di-cache per naskah; AI gagal -> daftar dibangun
    berurutan dari tokoh tiap scene (apply_cast)."""
    del _STORY_CAST[:]
    scs = [sc for sc in story.get("scenes") or [] if isinstance(sc, dict) and _is_story_scene(sc)]
    if not scs:
        return
    first = scs[0]
    opts = first.get("story_opts") if isinstance(first.get("story_opts"), dict) else {}
    _fs = first["scene2d"] if isinstance(first.get("scene2d"), dict) else {}
    _fs = _fs.get("story") if _fs.get("style") == "hybrid" and isinstance(_fs.get("story"), dict) else _fs
    genre = str(opts.get("genre") or _fs.get("genre") or "horror").lower()
    genre = genre if genre in story2d.GENRES else "horror"
    if str(opts.get("planner") or "ai").lower() == "keyword":
        return
    scenes = [[x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()] for sc in scs]
    title = str(story.get("title") or "").strip()
    key = hashlib.sha1(json.dumps(["cast-v1", genre, scenes, title], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
    cache_file = os.path.join(PROJ, "cache", "scene2d", f"cast-{key}.json")
    cast = []
    if os.path.isfile(cache_file):
        try:
            cast = story2d.normalize_cast(json.load(open(cache_file, encoding="utf-8")), genre)
            for e in cast:
                e["fixed"] = True
        except (OSError, ValueError):
            cast = []
    if not cast:
        story_gen._load_env()
        print(f"[cerita] AI menyusun pemeran tetap ({len(scenes)} scene) ...", flush=True)
        cast = story2d.ai_cast(scenes, api_key or os.environ.get("GEMINI_API_KEY"), theme=title, genre=genre)
        if cast:
            try:
                os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                json.dump({"cast": cast}, open(cache_file, "w", encoding="utf-8"), ensure_ascii=False)
            except OSError:
                pass
    _STORY_CAST.extend(cast)
    if cast:
        print("[cerita] pemeran tetap: " + ", ".join(f"{e['id']} ({e['kind']})" for e in cast), flush=True)


def _resolve_story(sc, n, sentences, title, api_key=None):
    """Latar 2D gaya cerita (bg2d_style=story, genre horor): spesifikasi dari JSON, cache, AI, atau kata kunci."""
    n_sent = max(1, len(sentences))
    opts = sc.get("story_opts") if isinstance(sc.get("story_opts"), dict) else {}
    spec, manual = None, False
    # Adegan tetap per projek (adegan2d.json: judul scene -> spesifikasi story2d); bertahan walau cerita disimpan ulang dari UI.
    try:
        with open(os.path.join(PROJ, "adegan2d.json"), encoding="utf-8") as fh:
            fixed = json.load(fh).get(str(sc.get("title") or "").strip())
    except (OSError, ValueError, AttributeError):
        fixed = None
    if isinstance(fixed, dict) and not isinstance(sc.get("scene2d"), dict):
        sc["scene2d"] = dict(fixed, style="story")
    if isinstance(sc.get("scene2d"), dict) and sc["scene2d"].get("style") == "story":      # spesifikasi manual dari JSON
        spec = story2d.normalize_spec(sc["scene2d"], n_sent)
        manual = bool(spec["characters"] or spec["props"] or spec["fx"])
        if manual:
            print(f"[scene {n}] cerita: spesifikasi dari JSON", flush=True)
        else:
            spec = None
    if spec is None:
        use_ai = str(opts.get("planner") or "ai").lower() != "keyword"
        genre = str(opts.get("genre") or (sc["scene2d"].get("genre") if isinstance(sc.get("scene2d"), dict) else "") or "horror").lower()
        genre = genre if genre in story2d.GENRES else "horror"
        key = hashlib.sha1(json.dumps(["story-v1" if genre == "horror" else f"story-v{2 if genre == 'education' else 1}-{genre}", sentences, title], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
        cache_file = os.path.join(PROJ, "cache", "scene2d", f"story-{key}.json")
        if use_ai and os.path.isfile(cache_file):
            try:
                spec = story2d.normalize_spec(json.load(open(cache_file, encoding="utf-8")), n_sent)
                print(f"[scene {n}] cerita: dari cache", flush=True)
            except (OSError, ValueError):
                spec = None
        if spec is None and use_ai:
            story_gen._load_env()
            print(f"[scene {n}] cerita: AI menyusun adegan {genre} ...", flush=True)
            spec = story2d.ai_spec(sentences, api_key or os.environ.get("GEMINI_API_KEY"), theme=title, tag=f"scene {n}", genre=genre,
                                   cast=_STORY_CAST)
            if spec is not None:
                try:
                    os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                    json.dump(spec, open(cache_file, "w", encoding="utf-8"), ensure_ascii=False)
                except OSError:
                    pass
        if spec is not None:        # tokoh disamakan dengan pemeran tetap SEBELUM objek AI dibuat (objek dipegang / dipakai merujuk id tokoh)
            spec = story2d.apply_cast(spec, _STORY_CAST)
        if spec is not None and use_ai:           # semua genre: benda di narasi digambar AI lengkap dengan relasinya (di atas benda, dipegang, dipakai, ...)
            try:
                story_gen._load_env()
                spec = objectgen.generate(spec, sentences, api_key or os.environ.get("GEMINI_API_KEY"), tag=f"scene {n}",
                                          cache_dir=os.path.join(PROJ, "cache", "scene2d"))
            except Exception as e:  # noqa: BLE001
                print(f"[scene {n}] cerita: objek AI gagal: {e}", flush=True)
        if spec is None:
            print(f"[scene {n}] cerita: {'AI tidak tersedia -> ' if use_ai else ''}adegan dari kata kunci", flush=True)
            spec = story2d.heuristic_spec(sentences, theme=title, genre=genre)       # tidak di-cache
    spec = story2d.apply_cast(spec, _STORY_CAST, lock=not manual)       # idempoten; tokoh dari JSON manual hanya didaftarkan, tidak ditimpa
    if not spec.get("setting"):
        spec["setting"] = _STORY_PREV.get("setting", "")
    if not spec.get("time"):
        spec["time"] = _STORY_PREV.get("time", "")
    spec = story2d.apply_options(spec, opts, manual=manual)
    _STORY_PREV.update(setting=spec["setting"], time=spec["time"])
    spec = tokoh.apply(spec, sentences, str(sc.get("title") or title), PROJ, api_key,
                       use_ai=str(opts.get("planner") or "ai").lower() != "keyword", tag=f"scene {n}")
    if bggen.enabled(PROJ, sc.get("title") or ""):
        latar = bggen.generate(sentences, str(sc.get("title") or title), spec["setting"], spec["time"],
                               story2d.GROUND_Y.get(spec["setting"], 0.66), PROJ, api_key, tag=f"scene {n}")
        if latar:
            spec["backdrop"] = latar
        print(f"[scene {n}] latar: {'buatan AI' if latar else 'bawaan (AI gagal)'}", flush=True)
    sc["scene2d"] = spec
    sc.pop("title_scene2d", None)
    print(f"[scene {n}] cerita: {spec['setting']}/{spec['time']}; tokoh: "
          + (", ".join(f"{c['id']}:{c['kind']}@{c['enter'] + 1}" for c in spec["characters"]) or "-")
          + "; properti: " + (", ".join(f"{p['kind']}@{p['sentence'] + 1}" for p in spec["props"]) or "-")
          + "; efek: " + (", ".join(f"{f['kind']}@{f['sentence'] + 1}" for f in spec["fx"]) or "-"), flush=True)
    return True


def _resolve_hybrid(sc, n, sentences, title, api_key=None):
    """Latar 2D hybrid (bg2d_style=hybrid): adegan cerita (story2d) + papan presentasi (board2d) dalam satu scene.
    Tiap bagian disusun oleh resolver-nya sendiri (JSON manual, cache, AI, atau cadangan); hasilnya digabung jadi
    scene["scene2d"] = {style: hybrid, dim, story, board}. Spesifikasi manual: {"style": "hybrid", "dim": 0.4, "story": {...}, "board": {...}}."""
    opts = sc.get("story_opts") if isinstance(sc.get("story_opts"), dict) else {}
    raw = sc.get("scene2d") if hybrid2d.is_hybrid(sc.get("scene2d")) else {}
    dim = raw.get("dim") if raw.get("dim") is not None else opts.get("dim")
    sc["scene2d"] = dict(raw["story"], style="story") if isinstance(raw.get("story"), dict) else None
    if sc["scene2d"] is None:
        sc.pop("scene2d")
    _resolve_story(sc, n, sentences, title, api_key)
    story_spec = sc["scene2d"]
    sc["scene2d"] = dict(raw["board"], style="board") if isinstance(raw.get("board"), dict) else None
    if sc["scene2d"] is None:
        sc.pop("scene2d")
    _resolve_board(sc, n, sentences, title, api_key)
    board_spec = sc["scene2d"]
    sc["scene2d"] = hybrid2d.make_spec(story_spec, board_spec, dim)
    sc.pop("title_scene2d", None)
    print(f"[scene {n}] hybrid: cerita {story_spec['genre']}/{story_spec['setting']} + papan {len(board_spec['elements'])} elemen, "
          f"redup {sc['scene2d']['dim']:.2f}", flush=True)
    return True


def _story_backdrop(sc, W, H, t=2.0):
    """Gambar latar cerita tanpa tokoh / properti / efek (untuk intro dan hook): lokasi + waktu scene."""
    sd = sc.get("scene2d") if isinstance(sc.get("scene2d"), dict) else {}
    if hybrid2d.is_hybrid(sd):          # hybrid: adegan cerita diredupkan dengan warna tema papan (teks intro / hook tetap terbaca)
        return hybrid2d.backdrop(sd, W, H, t, theme=sc.get("bg2d_board_theme"))
    spec = {"style": "story", "genre": sd.get("genre"), "setting": sd.get("setting"), "time": sd.get("time"), "intensity": sd.get("intensity"),
            "look": sd.get("look")}
    return story2d.StoryBoard(spec, W, H, [0.0], base_t=0.0).frame(t).convert("RGB")


def _resolve_scene2d(sc, n, api_key=None):
    """Latar 2D otomatis (bg_source=2d): satu gaya saja, yaitu papan presentasi untuk video explainer.

    Spesifikasi papan dari scene["scene2d"] (JSON) dipakai apa adanya; selain itu dari cache atau AI.
    Mengembalikan True bila scene memakai latar 2D."""
    if str(sc.get("bg_source") or "file").lower() != "2d":
        sc.pop("scene2d", None)
        return False
    sentences = [x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()]
    if sc.get("_collage_objs") is not None:       # kolase objek (diset _apply_collage)
        return _resolve_collage(sc, n, sentences, api_key)
    title = str(sc.get("title") or "").strip()
    _spec2d = sc.get("scene2d") if isinstance(sc.get("scene2d"), dict) else {}
    if str(sc.get("bg2d_style") or "board").lower() == "hybrid" or _spec2d.get("style") == "hybrid":
        return _resolve_hybrid(sc, n, sentences, title, api_key)
    if str(sc.get("bg2d_style") or "board").lower() == "story" or _spec2d.get("style") == "story":
        return _resolve_story(sc, n, sentences, title, api_key)
    return _resolve_board(sc, n, sentences, title, api_key)


def _auto_film_clips(n):
    """Klip video scene ke-n dari aset menurut aturan nama hasil "Buat prompt": bg_scene_<n>_k1, _k2, ...
    (atau satu klip bg_scene_<n>). Kosong bila tidak ada."""
    names = []
    for k in range(1, 10):
        nm = f"bg_scene_{n}_k{k}"
        if not assets.find_bg_video(PROJ, nm):
            break
        names.append(nm)
    if not names and assets.find_bg_video(PROJ, f"bg_scene_{n}"):
        names = [f"bg_scene_{n}"]
    return names


def _resolve_clip_chain(sc, n, W, H, fps):
    """Mode multi klip: bg + bg_clips (urut) disambung jadi satu video latar (crossfade), lalu dipasang sebagai bg scene.
    Selanjutnya alur video biasa berlaku (video lebih pendek dari narasi: tahan/loop/pintar; lebih panjang: terpotong).
    Mode film + film_auto: klip scene diambil otomatis dari aset (bg_scene_<n>_k1, _k2, ...), mengalahkan pilihan manual."""
    if (_narration_off(sc) and sc.get("film_auto")
            and str(sc.get("bg_source") or "file").lower() == "file"):
        auto = _auto_film_clips(n)
        if auto:
            sc["bg"], sc["bg_clips"] = auto[0], auto[1:]
            print(f"[scene {n}] mode film otomatis: klip dari aset = {', '.join(auto)}", flush=True)
        else:
            print(f"[scene {n}] PERINGATAN mode film otomatis: tidak ada aset bg_scene_{n}_k1 / bg_scene_{n}; "
                  f"memakai pilihan manual (bila ada)", flush=True)
    clips = sc.get("bg_clips")
    first = str(sc.get("bg") or "").strip()
    _mk = re.match(r"^(.*)_k1$", os.path.splitext(first)[0])
    if (not isinstance(clips, list) or not clips) and _mk:
        # Aturan nama hasil "Buat prompt" mode film: bg_scene_<n>_k1, _k2, ... -> klip lanjutan dikumpulkan otomatis
        clips = []
        for k in range(2, 10):
            nm = f"{_mk.group(1)}_k{k}"
            if not assets.find_bg_video(PROJ, nm):
                break
            clips.append(nm)
        if clips:
            print(f"[scene {n}] klip lanjutan ditemukan otomatis: {', '.join(clips)}", flush=True)
    if not isinstance(clips, list) or not clips or str(sc.get("bg_source") or "file").lower() != "file":
        return
    if not first or assets.bg_kind(PROJ, first) != "video":
        print(f"[scene {n}] bg_clips diabaikan: background pertama harus video", flush=True)
        return
    try:
        xf = float(sc.get("clip_xfade", 0.3))
    except (TypeError, ValueError):
        xf = 0.3
    name = vidchain.build_chain(PROJ, [first] + clips, W, H, fps, xf, with_audio=_narration_off(sc))
    if name:
        sc["bg_chain_src"] = [first] + [c for c in clips]
        sc["bg"] = name
    else:
        print(f"[scene {n}] gagal menyambung klip -> memakai klip pertama saja", flush=True)


def _narration_off(sc):
    """Mode film: scene tanpa voice over dan tanpa teks narasi (narration = off)."""
    return str(sc.get("narration") or "on").strip().lower() in ("off", "false", "0", "no", "mati")


def _film_duration(sc):
    """Durasi scene mode film (detik, tanpa kartu judul): panjang video latar (otomatis). Tanpa video (latar 2D atau
    data lama) -> film_duration (bawaan 6); form hanya menyediakan field ini untuk latar 2D."""
    p = assets.find_bg_video(PROJ, sc.get("bg", "")) if str(sc.get("bg_source") or "file").lower() == "file" else None
    d = vidchain._probe_duration(p) if p else 0.0
    if d <= 0:
        try:
            d = float(sc.get("film_duration") or 6.0)
        except (TypeError, ValueError):
            d = 6.0
    return min(600.0, max(1.0, d))


def _bg_reference(sc):
    """File gambar untuk dibaca AI: bg biasa, frame pertama bg animasi, atau frame pertama bg video."""
    bg_name = sc.get("bg", "")
    return (assets.find_bg(PROJ, bg_name)
            or next(iter(assets.list_bg_frames(PROJ, bg_name) or []), None)
            or next(iter(assets.list_bg_video_frames(PROJ, bg_name, fps=assets.bg_video_fps(sc)) or []), None))


def _cached_anim_areas(ref, sentences, api_key, tag):
    """Area animasi AI untuk `sentences` pada gambar `ref`, di-cache di <projek>/cache/anim_areas
    (kunci: gambar + kalimat). None bila AI gagal total (tanpa API key / error)."""
    try:
        st = os.stat(ref)
        key = hashlib.sha1(json.dumps(["anim-v2", ref, st.st_mtime_ns, st.st_size, sentences], ensure_ascii=False)
                           .encode("utf-8")).hexdigest()[:20]
    except OSError:
        key = None
    cache_file = os.path.join(PROJ, "cache", "anim_areas", f"{key}.json") if key else None
    if cache_file and os.path.isfile(cache_file):
        try:
            cached = json.load(open(cache_file, encoding="utf-8"))
            if isinstance(cached, list) and len(cached) == len(sentences):
                print(f"[{tag}] area animasi: dari cache", flush=True)
                return cached
        except (OSError, ValueError):
            pass
    print(f"[{tag}] area animasi: AI membaca gambar ...", flush=True)
    story_gen._load_env()   # baca GEMINI_API_KEY / GROQ_API_KEY dari .env (tidak menimpa env yang ada)
    areas = story_gen.anim_areas_for_scene(
        sentences, ref, api_key or os.environ.get("GEMINI_API_KEY"), tag=tag)
    if areas is None:
        return None
    if cache_file:
        try:
            os.makedirs(os.path.dirname(cache_file), exist_ok=True)
            json.dump(areas, open(cache_file, "w", encoding="utf-8"), ensure_ascii=False)
        except OSError:
            pass
    return areas


def _is_smart_video(sc, kind=None):
    """Scene berlatar video file (mode fps) dengan perilaku tahan-frame pintar (video_end=smart)."""
    kind = kind or assets.bg_kind(PROJ, sc.get("bg", ""))
    return (kind == "video" and str(sc.get("bg_source") or "file").lower() == "file"
            and str(sc.get("bg_frame_mode") or "fps").lower() == "fps"
            and assets.video_end_mode(sc) == "smart")


HOLD_MAX_EACH = 5.0      # detik: tahanan per titik tidak lebih panjang dari ini (jumlah titik menyesuaikan)
HOLD_MAX_POINTS = 4


def _plan_video_hold(sc, n, words, ranges, title_dur, narr, api_key=None):
    """Tahan-frame pintar, jumlah titik otomatis. Video lebih pendek dari narasi (selisih D): jumlah titik
    K = ceil(D / HOLD_MAX_EACH) (maks HOLD_MAX_POINTS), tiap tahanan D/K detik. Untuk tiap titik AI memilih kalimat
    yang paling cocok dengan frame video pada saat kalimat itu mulai (frame yang ditampilkan di titik ke-j adalah
    video detik H - jumlah tahanan sebelumnya, jadi dihitung persis); frame ditahan + dianimasikan, lalu video lanjut.
    Hasil: sc['video_hold']={'holds':[{'h': detik narasi mulai tahan, 'dur', 'sentence'}...]} dan sc['anim_areas']
    per kalimat dari frame yang menahannya. False bila tak perlu/gagal (pemanggil jatuh ke tahan-akhir)."""
    if not _is_smart_video(sc):
        return False
    fps = assets.bg_video_fps(sc)
    vf = list(assets.list_bg_video_frames(PROJ, sc.get("bg", ""), fps=fps) or [])
    sents = [x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()]
    if not vf or not sents or not words or not ranges:
        return False
    clip = len(vf) / fps
    if narr <= clip + 0.2:
        return False                       # video cukup panjang: tak perlu ditahan
    D = narr - clip
    K = max(1, min(HOLD_MAX_POINTS, int(math.ceil(D / HOLD_MAX_EACH - 1e-9))))
    d = D / K
    starts = [words[min(s, len(words) - 1)]["start"] - title_dur for s, _e in ranges][:len(sents)]
    vp = assets.find_bg_video(PROJ, sc.get("bg", "")) or ""
    try:
        st = os.stat(vp)
        vkey = [vp, st.st_mtime_ns, st.st_size]
    except OSError:
        vkey = [vp]
    holds, prev_s, prev_v = [], -1, 0.0
    for j in range(K):
        cand = []
        for i in range(prev_s + 1, len(starts)):
            h = starts[i]
            v = h - sum(x["dur"] for x in holds)           # video detik yang tampil saat kalimat i mulai
            if v < max(0.3, prev_v + 0.8) or v > clip - 0.4:
                continue
            if holds and h < holds[-1]["h"] + holds[-1]["dur"]:
                continue                                   # jendela tahan tak boleh tumpang tindih
            if h + d > narr + 0.05:
                continue
            cand.append((i, h, v))
        if not cand:
            break
        if len(cand) > 8:                                  # batasi jumlah gambar ke AI
            cand = [cand[round(k * (len(cand) - 1) / 7)] for k in range(8)]
        items = [{"sentence": sents[i], "path": vf[min(len(vf) - 1, int(v * fps))]} for i, _h, v in cand]
        key = hashlib.sha1(json.dumps(["hold-v2", vkey, fps, sents, j, round(d, 2), [x["sentence"] for x in holds],
                                       [(i, round(v, 2)) for i, _h, v in cand]], ensure_ascii=False)
                           .encode("utf-8")).hexdigest()[:20]
        cache_file = os.path.join(PROJ, "cache", "video_hold", f"{key}.json")
        pick = None
        if os.path.isfile(cache_file):
            try:
                pick = int(json.load(open(cache_file, encoding="utf-8")).get("pick"))
            except (OSError, ValueError, TypeError):
                pick = None
            if pick is not None and not (0 <= pick < len(items)):
                pick = None
        if pick is None:
            story_gen._load_env()
            pick = story_gen.pick_video_hold(items, api_key or os.environ.get("GEMINI_API_KEY"),
                                             tag=f"scene {n} titik {j + 1}/{K}")
            if pick is not None:
                try:
                    os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                    json.dump({"pick": pick}, open(cache_file, "w", encoding="utf-8"))
                except OSError:
                    pass
        if pick is None or not (0 <= pick < len(items)):
            break
        si, h, v = cand[pick]
        holds.append({"h": round(h, 3), "dur": d, "sentence": si, "v": v})
        prev_s, prev_v = si, v
    if not holds:
        print(f"[scene {n}] tahan frame pintar: tak ada titik yang cocok/AI tidak memilih -> tahan frame terakhir", flush=True)
        return False
    # titik yang terpilih lebih sedikit dari K: sisa durasi dibebankan ke tahanan terakhir (total tetap D)
    holds[-1]["dur"] = D - sum(x["dur"] for x in holds[:-1])
    # area animasi per kalimat dari frame yang menahannya (kalimat di luar tahanan: tanpa animasi)
    wins = [(x["h"], x["h"] + x["dur"]) for x in holds]
    ends = starts[1:] + [narr]
    areas = [{"sentence": sents[i], "label": "", "living": False, "box": None, "effect": "zoom"}
             for i in range(len(starts))]
    for j, x in enumerate(holds):
        idx = []
        for i in range(len(starts)):
            ov = [min(ends[i], w1) - max(starts[i], w0) for w0, w1 in wins]
            if max(ov) >= 0.9 and ov.index(max(ov)) == j:
                idx.append(i)
        if not idx:
            continue
        got = _cached_anim_areas(vf[min(len(vf) - 1, int(x["v"] * fps))], [sents[i] for i in idx], api_key,
                                 f"scene {n} (tahan video titik {j + 1} @{x['v']:.1f}s)")
        for k, i in enumerate(idx):
            if got is not None and k < len(got) and isinstance(got[k], dict):
                areas[i] = got[k]
    sc["anim_areas"] = areas
    sc["video_hold"] = {"holds": [{"h": x["h"], "dur": round(x["dur"], 3), "sentence": x["sentence"]} for x in holds]}
    print(f"[scene {n}] tahan frame pintar: {len(holds)} titik (kalimat "
          f"{', '.join(str(x['sentence'] + 1) for x in holds)}), total ditahan {D:.1f}s lalu video lanjut", flush=True)
    return True


def _resolve_anim_areas(sc, n, api_key=None, force_end_hold=False):
    """Area animasi per kalimat scene ke-n, dipetakan Gemini/Qwen dari ISI tiap kalimat.

    Contoh: kalimat menyebut laptop -> kotak di sekeliling laptop (efek zoom); kopi panas -> cangkir
    dengan uap. Renderer menganimasikan bagian itu saat kalimat dibacakan (sisa gambar diam). Hasil di-cache di
    <projek>/cache/anim_areas (kunci: gambar + kalimat), jadi render ulang tidak memanggil AI lagi.

    - Gambar diam: satu panggilan AI untuk semua kalimat (satu gambar).
    - Frame animasi dengan pergantian frame BERDASARKAN KALIMAT: kalimat ke-N memakai frame ke-N, jadi area tiap
      kalimat dibaca dari frame-nya sendiri (satu panggilan kecil per kalimat, di-cache).
    - Frame animasi mode fps / lipsync, video, dan latar 2D: tanpa deteksi (gerak sudah dari background itu sendiri).
    Mati (area_effect=none), bg tidak ada, atau AI gagal -> scene tampil tanpa animasi area."""
    sc["anim_areas"] = []
    if sc.get("area_effect", "zoom") == "none":
        return
    _kind = assets.bg_kind(PROJ, sc.get("bg", ""))
    if _is_smart_video(sc, _kind) and not force_end_hold:
        return      # tahan frame pintar: direncanakan setelah TTS (waktu kalimat pasti) oleh _plan_video_hold
    if (_kind == "video" and str(sc.get("bg_source") or "file").lower() == "file"
            and str(sc.get("video_end") or "hold").strip().lower() != "loop"
            and str(sc.get("bg_frame_mode") or "fps").lower() == "fps"):
        # Video lebih pendek dari narasi: frame terakhir ditahan dan dihidupkan, area dibaca AI dari frame terakhir itu.
        _fps = assets.bg_video_fps(sc)
        _vf = list(assets.list_bg_video_frames(PROJ, sc.get("bg", ""), fps=_fps) or [])
        _sents = [x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()]
        _est = len(str(sc.get("text", "")).split()) / 2.6 + 0.5      # perkiraan lama narasi (detik)
        if _vf and _sents and _est > len(_vf) / _fps + 0.2:
            areas = _cached_anim_areas(_vf[-1], _sents, api_key, f"scene {n} (frame akhir video)")
            if areas is not None:
                sc["anim_areas"] = areas
                print(f"[scene {n}] video lebih pendek dari narasi: frame akhir ditahan + animasi area "
                      f"{sum(1 for x in areas if x.get('box'))}/{len(areas)} kalimat", flush=True)
            else:
                print(f"[scene {n}] area animasi frame akhir gagal -> hanya zoom pelan", flush=True)
            return
    if str(sc.get("bg_source") or "file").lower() != "file" or _kind not in ("image", "frames"):
        print(f"[scene {n}] area animasi: background '{sc.get('bg', '')}' ({_kind}/2D) -> tanpa deteksi objek", flush=True)
        return
    if _kind == "frames" and str(sc.get("bg_frame_mode") or "fps").lower() != "sentence":
        print(f"[scene {n}] area animasi: frame animasi mode '{sc.get('bg_frame_mode') or 'fps'}' -> tanpa deteksi "
              "(aktif hanya bila pergantian frame berdasarkan kalimat)", flush=True)
        return
    sentences = [x for x in assets.split_into_sentences(str(sc.get("text", ""))) if x.strip()]
    if not sentences:
        return
    if _kind == "frames":
        frames = list(assets.list_bg_frames(PROJ, sc.get("bg", "")) or [])
        if not frames:
            print(f"[scene {n}] area animasi: frame '{sc.get('bg', '')}' tidak ditemukan -> tanpa animasi", flush=True)
            return
        areas = []
        for si, sent in enumerate(sentences):
            got = _cached_anim_areas(frames[min(si, len(frames) - 1)], [sent], api_key, f"scene {n} kalimat {si + 1}")
            if got is None:
                print(f"[scene {n}] area animasi gagal (tanpa API key / error AI) -> tanpa animasi", flush=True)
                return
            areas.append(got[0])
        sc["anim_areas"] = areas
        print(f"[scene {n}] area animasi frame: {sum(1 for x in areas if x.get('box'))}/{len(areas)} kalimat punya area", flush=True)
        return
    ref = _bg_reference(sc)
    if not ref:
        print(f"[scene {n}] area animasi: background '{sc.get('bg', '')}' tidak ditemukan -> tanpa animasi", flush=True)
        return
    areas = _cached_anim_areas(ref, sentences, api_key, f"scene {n}")
    if areas is None:
        print(f"[scene {n}] area animasi gagal (tanpa API key / error AI) -> tanpa animasi", flush=True)
        return
    sc["anim_areas"] = areas
    print(f"[scene {n}] area animasi: {sum(1 for x in areas if x.get('box'))}/{len(areas)} kalimat punya area", flush=True)


def _title_ref_image(sc):
    """Gambar diam dasar kartu judul scene: title_image pilihan, atau gambar background scene
    (frame pertama bila background berupa frame animasi / video)."""
    p = assets.find_title(PROJ, sc.get("title_image")) if str(sc.get("title_image") or "").strip() else None
    return p or _bg_reference(sc)


def _hook_background(story, scenes, title_imgs, hook_text, W, H):
    """Latar hook. Urutan:
    (1) scene asal kalimat hook berlatar 2D -> papan presentasi bertema teks hook, TIDAK digelapkan;
    (2) gambar judul scene (title_image) dari scene tempat kalimat hook diambil (digelapkan);
    (3) gambar intro (title_imgs[0]) bila scene itu tidak punya gambar judul (digelapkan);
    (4) polos gelap bila keduanya tidak ada."""
    _dark = lambda im: Image.blend(im, Image.new("RGB", (W, H), (0, 0, 0)), 0.55)
    scs = story.get("scenes") or []
    si, _k = assets.locate_sentence(story, hook_text)
    sc = scs[si] if si < len(scs) and isinstance(scs[si], dict) else {}
    if str(sc.get("bg_source") or "file").lower() == "2d":
        try:
            _sd = sc.get("scene2d") if isinstance(sc.get("scene2d"), dict) else {}
            if _sd.get("style") in ("story", "hybrid"):
                print(f"[hook] latar: adegan cerita 2D (scene {si + 1})", flush=True)
                return _story_backdrop(sc, W, H)
            _theme = str(sc.get("bg2d_board_theme") or _sd.get("theme") or "")
            print(f"[hook] latar: papan presentasi 2D (scene {si + 1})", flush=True)
            return board2d.theme_image(W, H, _theme, text=hook_text).convert("RGB")
        except Exception as e:
            print(f"[hook] papan 2D gagal: {e}", flush=True)
    _timg = getattr(scenes[si], "title_img", None) if si < len(scenes) else None
    if _timg is not None:
        print(f"[hook] latar: gambar judul scene {si + 1}", flush=True)
        return _dark(_timg.convert("RGB"))
    if title_imgs:
        print("[hook] latar: gambar intro (scene asal tanpa gambar judul)", flush=True)
        return _dark(Image.frombytes("RGB", (W, H), title_imgs[0][2]))
    print("[hook] latar: polos gelap (tanpa gambar judul scene maupun intro)", flush=True)
    return Image.new("RGB", (W, H), (12, 14, 20))


def _resolve_title_area(ref, text, kind, tag, api_key=None):
    """Area animasi AI (dict: box, effect, label, living) untuk SATU gambar kartu judul / intro, atau None.

    kind = "judul" (judul scene) | "intro". Hasil di-cache di <projek>/cache/anim_areas (kunci: gambar + teks + jenis),
    jadi render ulang tidak memanggil AI lagi. Tanpa API key / AI gagal / tidak ada objek cocok -> None (tanpa animasi)."""
    if not ref or not str(text or "").strip():
        return None
    try:
        st = os.stat(ref)
        key = hashlib.sha1(json.dumps(["title-anim-v1", kind, ref, st.st_mtime_ns, st.st_size, str(text)],
                                      ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
    except OSError:
        return None
    cache_file = os.path.join(PROJ, "cache", "anim_areas", f"title-{key}.json")
    if os.path.isfile(cache_file):
        try:
            cached = json.load(open(cache_file, encoding="utf-8"))
            if isinstance(cached, dict) or cached is None:
                print(f"[{tag}] area animasi gambar: dari cache", flush=True)
                return cached or None
        except (OSError, ValueError):
            pass
    print(f"[{tag}] area animasi gambar: AI membaca gambar ...", flush=True)
    story_gen._load_env()
    area = story_gen.anim_area_for_title(text, ref, api_key or os.environ.get("GEMINI_API_KEY"), kind=kind, tag=tag)
    if area is None:
        print(f"[{tag}] area animasi gagal (tanpa API key / error AI) -> tanpa animasi area", flush=True)
        return None            # gagal total: tidak di-cache (coba lagi di render berikutnya)
    if not area.get("box"):
        area = {}              # AI tidak menemukan objek: di-cache sebagai kosong
    else:
        print(f"[{tag}] area animasi gambar: {area.get('label') or 'objek'} -> {area.get('effect')}", flush=True)
    try:
        os.makedirs(os.path.dirname(cache_file), exist_ok=True)
        json.dump(area, open(cache_file, "w", encoding="utf-8"), ensure_ascii=False)
    except OSError:
        pass
    return area or None


def _resolve_title_anim_area(sc, n, api_key=None):
    """scene["title_anim_area"]: area AI untuk gambar kartu judul scene (latar 2D digambar sendiri -> tanpa AI)."""
    sc["title_anim_area"] = None
    title = str(sc.get("title") or "").strip()
    if not title or str(sc.get("area_effect") or "auto").strip().lower() == "none":
        return
    if str(sc.get("bg_source") or "file").strip().lower() != "file":
        return
    sc["title_anim_area"] = _resolve_title_area(_title_ref_image(sc), title, "judul", f"scene {n} judul", api_key)


def _narration_by_sentence(sc, n, tokens, voice, engine, tone, a, wav, end_pad):
    """Narasi scene per KALIMAT: tiap kalimat disintesis + di-cache sendiri, lalu disambung dengan jeda.

    Jeda antar kalimat = target (assets.sentence_pause bila --sentence-pause dynamic, selain itu 0.30 dtk) dikurangi
    hening alami di ujung kalimat, jadi total jeda tetap sesuai target. Timing kata dihitung per kalimat (edge-tts:
    WordBoundary asli per kalimat). Menulis wav narasi (+ hening akhir 0.5 + end_pad) dan mengembalikan spans
    [(mulai, akhir)] per token relatif awal narasi. None bila tidak bisa (-> jalur per scene yang lama)."""
    import wave
    try:
        ranges = assets.sentence_ranges(sc["text"], len(tokens))
        words = sc["text"].split()
        if len(ranges) < 2 or len(words) != len(tokens):
            return None
        dyn = getattr(a, "sentence_pause", "dynamic") == "dynamic"
        scale = getattr(a, "pause_scale", 1.0)
        dummy = engine == "dummy"
        units, hits = [], 0
        for si, (i0, i1) in enumerate(ranges):
            raw = " ".join(words[i0:i1 + 1])
            ttext = assets.strip_emphasis(raw).strip()
            if not any(ch.isalnum() for ch in ttext):
                return None
            if tts.is_cached(ttext, voice, CACHE, dummy=dummy, engine=engine, gtts_lang="id", preset=tone):
                hits += 1
            src_i, b_i = tts.synth(ttext, voice, CACHE, dummy=dummy, engine=engine, gtts_lang="id", preset=tone)
            wav_i = os.path.join(BUILD, f"s{n:02d}_u{si:02d}.wav")
            audio.to_wav(src_i, wav_i, pad=0.0)
            sps, spe, gaps_i = audio.speech_analysis(wav_i)
            toks_i = [t["text"] for t in tokens[i0:i1 + 1]]
            sp_i = tts.align_words(toks_i, [(0, len(toks_i) - 1)], sps, spe, gaps_i, b_i)
            if len(sp_i) != len(toks_i):
                return None
            units.append({"wav": wav_i, "raw": raw, "sps": sps, "spe": spe, "spans": sp_i})
        chunks, spans, sr, sw, off = [], [], None, None, 0
        for si, u in enumerate(units):
            with wave.open(u["wav"], "rb") as r:
                if r.getnchannels() != 1:
                    return None
                if sr is None:
                    sr, sw = r.getframerate(), r.getsampwidth()
                elif (r.getframerate(), r.getsampwidth()) != (sr, sw):
                    return None
                data = r.readframes(r.getnframes())
            t0 = off / float(sr)
            spans.extend((s0 + t0, e0 + t0) for s0, e0 in u["spans"])
            chunks.append(data)
            off += len(data) // sw
            if si < len(units) - 1:
                dur_i = len(data) / float(sw * sr)
                nxt = units[si + 1]
                target = assets.sentence_pause(u["raw"], nxt["raw"], si, scale) if dyn else 0.30
                fill = max(0.0, target - max(0.0, dur_i - u["spe"]) - max(0.0, nxt["sps"]))
                k = int(round(fill * sr))
                chunks.append(b"\x00" * (k * sw))
                off += k
        k = int(round((0.5 + end_pad) * sr))
        chunks.append(b"\x00" * (k * sw))
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(sw)
            w.setframerate(sr)
            w.writeframes(b"".join(chunks))
        print(f"[scene {n}] suara per kalimat: {len(units)} kalimat ({hits} dari cache, {len(units) - hits} disintesis)", flush=True)
        return spans if len(spans) == len(tokens) else None
    except Exception as e:  # noqa: BLE001  mode per kalimat tidak boleh menggagalkan render -> jalur per scene
        print(f"[suara per kalimat] dilewati scene {n}: {e}", flush=True)
        return None


def _apply_sentence_pauses(sc, tokens, wav, bounds, scale):
    """Jeda dinamis antar kalimat: sisipkan hening tambahan di tengah jeda alami tiap batas kalimat (audio TTS tidak
    disintesis ulang, jadi logat/prosodi tetap) lalu geser timing kata. Return spans [(mulai, akhir)] per token,
    relatif awal narasi (sudah memperhitungkan jeda baru), atau None bila tidak ada yang disisipkan."""
    try:
        toks = [t["text"] for t in tokens]
        sps, spe, gaps0 = audio.speech_analysis(wav)
        ranges = assets.sentence_ranges(sc["text"], len(tokens))
        spans0 = tts.align_words(toks, ranges, sps, spe, gaps0, bounds)
        if len(spans0) != len(tokens):
            return None
        plan = assets.pause_plan(sc["text"], spans0, len(tokens), scale)
        if not plan:
            return None
        tmp = wav + ".pause.wav"
        done = audio.insert_silences(wav, tmp, [(t, d) for t, d, _ in plan])
        if not done:
            return None
        os.replace(tmp, wav)
        spans = []
        for si, (i0, i1) in enumerate(ranges):
            off = sum(d for _, d, k in plan if k <= si)
            spans.extend((spans0[i][0] + off, spans0[i][1] + off) for i in range(i0, i1 + 1))
        return spans if len(spans) == len(tokens) else None
    except Exception as e:  # noqa: BLE001  jeda dinamis tidak boleh menggagalkan render
        print(f"[jeda] dilewati: {e}", flush=True)
        return None


def _scene_transition(sc_cfg, n, a):
    """(kind, arah, durasi detik) transisi MASUK scene ke-n. Satu sumber untuk render dan efek suara."""
    default_kind = a.intro_transition if n == 1 else a.scene_transition
    kind = str(sc_cfg.get("transition_in") or default_kind or "fade").strip().lower()
    if kind not in TRANSITIONS:
        kind = default_kind or "fade"
    tdir = str(sc_cfg.get("transition_dir") or a.transition_dir or "left").strip().lower()
    if tdir not in ("left", "right", "up", "down"):
        tdir = a.transition_dir
    try:
        tdur = float(sc_cfg.get("transition_duration") or a.transition_duration)
    except (TypeError, ValueError):
        tdur = float(a.transition_duration)
    return kind, tdir, tdur


def _plan_ambience(story_scenes, scenes, pre_frames, fps):
    """Segmen ambience (suara latar) pada timeline video: scene berurutan dengan suara latar yang sama (nama DAN volume)
    digabung jadi satu segmen kontinu, jadi hujan di scene 2-3 tidak putus di batas scene."""
    done, open_seg = [], {}
    t = pre_frames / float(fps)
    for sc, sr in zip(story_scenes, scenes):
        t0, t1 = t, t + sr.n / float(fps)
        t = t1
        cur = {}
        for it in assets.clean_ambience(sc.get("ambience")):
            path = assets.find_bgm(PROJ, it["name"])
            if not path:
                print(f"[ambience] file '{it['name']}' tidak ditemukan di assets/bgm/ (global), dilewati", flush=True)
                continue
            cur[(it["name"], it["volume"])] = path
        for key in list(open_seg):
            if key in cur:
                open_seg[key]["end"] = t1          # suara yang sama berlanjut ke scene ini
            else:
                done.append(open_seg.pop(key))
        for key, path in cur.items():
            if key not in open_seg:
                open_seg[key] = {"path": path, "name": key[0], "volume": key[1], "start": t0, "end": t1}
    return done + list(open_seg.values())


def _plan_sfx_events(scenes, pre_frames, a, extra_events=()):
    """Daftar efek suara [(detik_absolut, path)] dari semua transisi: pembuka video, masuk scene,
    judul -> konten, dan antar kalimat (frame animasi). Nama yang filenya tidak ada dilewati."""
    events = []

    def add(t, name):
        name = str(name or "").strip()
        if not name:
            return
        path = assets.find_sfx(PROJ, name)
        if not path:
            print(f"[sfx] '{name}' tidak ditemukan di assets/sfx/ (global), dilewati", flush=True)
            return
        events.append((t, path))

    if a.open_transition in TRANSITIONS and a.open_transition != "none" and a.open_transition_duration > 0:
        add(0.0, a.open_sfx)
    start = pre_frames
    for n, s in enumerate(scenes, 1):
        sc_cfg = getattr(s, "scene", None) or {}
        kind, _tdir, tdur = _scene_transition(sc_cfg, n, a)
        if kind != "none" and tdur > 0 and (n > 1 or pre_frames > 0):
            add(start / a.fps, sc_cfg.get("transition_sfx"))
        for t_in_scene, name in s.sfx_events():
            add(start / a.fps + t_in_scene, name)
        start += s.n
    events.extend(extra_events)
    return events


def _sticker_opts(a):
    """Pengaturan "Stiker hidup" dari CLI: --stickers JSON (kartu UI) lalu pintasan --sticker-mode / --mascot menimpa."""
    raw = {}
    if getattr(a, "stickers", None):
        try:
            raw = json.loads(a.stickers)
        except (TypeError, ValueError):
            print("[stiker] --stickers bukan JSON valid, diabaikan", flush=True)
            raw = {}
    raw = dict(raw) if isinstance(raw, dict) else {}
    m = dict(raw.get("mascot") or {}) if isinstance(raw.get("mascot"), dict) else {}
    if getattr(a, "sticker_mode", None):
        raw["mode"] = a.sticker_mode
    if getattr(a, "mascot", False):
        m["on"] = True
        if raw.get("mode") in (None, "", "off"):
            raw["mode"] = "auto"
    if getattr(a, "mascot_variant", None):
        m["variant"] = a.mascot_variant
    raw["mascot"] = m
    return stickers.normalize_opts(raw)


def _plan_keypop(sc, n, sr, api_key=None):
    """Gaya kata kunci besar satu scene (mode narasi_display=keypop): AI memilih gaya/warna/kemiringan per kata kunci
    (papan miring, stempel, stiker, ...); tanpa kunci / AI gagal -> aturan kata kunci. Di-cache supaya render ulang konsisten.
    Field scene "keypop_style" (salah satu gaya) memaksa satu gaya untuk seluruh scene."""
    phrases = sr.keypop_phrases()
    if not phrases:
        return
    force = str(sc.get("keypop_style") or "").strip().lower()
    force = force if force in keypop.STYLES else None
    theme = " ".join(x for x in (str(sc.get("title") or ""), str(sc.get("mood") or "")) if x).strip()
    cdir = os.path.join(CACHE, "keypop")
    cpath = os.path.join(cdir, keypop.plan_key(phrases, theme, force) + ".json")
    plan, src = None, ""
    if os.path.exists(cpath):
        try:
            with open(cpath, encoding="utf-8") as f:
                plan, src = [keypop.normalize_item(x) for x in json.load(f)], "cache"
            if len(plan) != len(phrases):
                plan = None
        except (OSError, ValueError, TypeError):
            plan = None
    if plan is None:
        if force is None:
            try:
                plan = keypop.ai_plan(phrases, theme, str(sc.get("text") or ""), api_key, tag=f"scene {n}")
                src = "AI"
            except Exception as e:      # noqa: BLE001
                print(f"[scene {n}] kata kunci besar: AI gagal ({type(e).__name__}), pakai aturan kata kunci", flush=True)
        if plan is None:
            plan, src = keypop.heuristic_plan(phrases, force), ("manual" if force else "aturan kata kunci")
        try:
            os.makedirs(cdir, exist_ok=True)
            with open(cpath, "w", encoding="utf-8") as f:
                json.dump(plan, f, ensure_ascii=False)
        except OSError:
            pass
    sr.set_keypop_plan(plan)
    print(f"[scene {n}] kata kunci besar ({src}): " + ", ".join(f"{p['text']}={q['style']}" for p, q in zip(phrases, plan)),
          flush=True)


def _plan_stickers(sc, n, sentences, opts, api_key=None):
    """Rencana stiker + maskot satu scene (disimpan di sc["sticker_spec"]). Mode manual: hanya dari sc["stickers"];
    mode auto: rencana AI (bila ada kunci) atau kata kunci, di-cache supaya render ulang tidak berubah."""
    if opts["mode"] == "off" or not sentences:
        return None
    n_sent = len(sentences)
    manual = sc.get("stickers") if isinstance(sc.get("stickers"), (dict, list)) else None
    spec = stickers.normalize_spec(manual, n_sent, opts) if manual else None
    if spec and not (spec["items"] or spec["mascot"]):
        spec = None
    if spec is not None:
        spec = stickers.apply_options(spec, opts, manual=True)
        src = "manual"
    elif opts["mode"] == "manual":
        spec, src = {"items": [], "mascot": []}, "manual (kosong)"
    else:
        cdir = os.path.join(CACHE, "stickers")
        cpath = os.path.join(cdir, stickers.plan_key(sentences, opts) + ".json")
        spec, src = None, ""
        if os.path.exists(cpath):
            try:
                with open(cpath, encoding="utf-8") as f:
                    spec, src = stickers.normalize_spec(json.load(f), n_sent, opts), "cache"
            except (OSError, ValueError):
                spec = None
        if spec is None:
            try:        # ai_plan sendiri mengembalikan None bila tidak ada kunci / AI gagal -> kata kunci
                spec = stickers.ai_plan(sentences, opts, api_key, tag=f"scene {n}")
                src = "AI"
            except Exception as e:      # noqa: BLE001
                print(f"[scene {n}] stiker: AI gagal ({type(e).__name__}), pakai kata kunci", flush=True)
            if spec is None:
                spec, src = stickers.heuristic_plan(sentences, opts), "kata kunci"
            try:
                os.makedirs(cdir, exist_ok=True)
                with open(cpath, "w", encoding="utf-8") as f:
                    json.dump(spec, f, ensure_ascii=False)
            except OSError:
                pass
        spec = stickers.apply_options(spec, opts, manual=False)
    print(f"[scene {n}] stiker ({src}): {len(spec['items'])} item"
          + (f", maskot {opts['mascot']['variant']}" if opts["mascot"]["on"] else ""), flush=True)
    return spec


def main():
    global PROJ, INTRO_LEAD, INTRO_TAIL
    ap = argparse.ArgumentParser()
    ap.add_argument("story", nargs="?", default=None, help="file JSON cerita (diabaikan jika -g dipakai)")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--intro-pause-before", type=float, default=INTRO_LEAD,
                    help="jeda background sebelum teks intro mulai diketik (detik)")
    ap.add_argument("--intro-pause-after", type=float, default=INTRO_TAIL,
                    help="jeda background + teks intro lengkap sebelum scene 1 (detik)")
    ap.add_argument("--end-pause", type=float, default=0.0,
                    help="jeda akhir setelah narasi scene terakhir, frame terakhir ditahan (detik)")
    ap.add_argument("--open-transition", metavar="KIND", default="none",
                    help="transisi pembuka video dari layar hitam: " + ", ".join(TRANSITIONS))
    ap.add_argument("--open-transition-duration", type=float, default=0.8,
                    help="durasi transisi pembuka (detik)")
    ap.add_argument("--open-sfx", metavar="NAMA", default="",
                    help="efek suara untuk transisi pembuka (nama file di assets/sfx/)")
    ap.add_argument("--sfx-volume", type=float, default=0.8,
                    help="volume semua efek suara transisi (0..2)")
    ap.add_argument("--sentence-pause", choices=assets.PAUSE_MODES, default="dynamic",
                    help="jeda antar kalimat narasi: dynamic = panjang jeda menyesuaikan tanda baca, panjang kalimat, "
                         "penekanan dan dialog (default); off = hanya jeda alami suara")
    ap.add_argument("--tts-unit", choices=("scene", "sentence"), default="scene",
                    help="satuan sintesis suara: scene = satu audio per scene (prosodi paling mulus, default); "
                         "sentence = satu audio per kalimat dan di-cache per kalimat (ubah satu kalimat -> hanya "
                         "kalimat itu yang disintesis ulang; timing kata per kalimat, jeda antar kalimat dari --sentence-pause)")
    ap.add_argument("--pause-scale", type=float, default=1.0,
                    help="pengali jeda dinamis (%.1f-%.1f, default 1.0; makin besar makin lega)" % assets.PAUSE_SCALE_RANGE)
    ap.add_argument("--project-root", metavar="DIR", default=None,
                    help="folder projek: aset dibaca dari DIR/assets (default: folder skrip)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--size", default="720x1280")
    ap.add_argument("--dummy-tts", action="store_true", help="tes offline tanpa TTS nyata")
    ap.add_argument("--scene-cache", action="store_true",
                    help="pakai/isi cache frame per scene (lossless) di <projek>/cache/scenes: scene tak berubah tidak digambar ulang")
    ap.add_argument("--cache-scenes", default=None, metavar="N,N",
                    help="hanya render frame scene nomor N (mulai 1) ke cache scene lalu berhenti (tanpa audio/encode video)")
    ap.add_argument("--only-scene", type=int, default=None, metavar="N",
                    help="render hanya scene ke-N (mulai 1), tanpa intro/kartu judul global (untuk preview)")
    ap.add_argument("--preview-times", default=None, metavar="DETIK,DETIK",
                    help="simpan PNG frame scene (--only-scene) pada detik-detik ini ke <out>_<k>.png lalu berhenti, tanpa encode video")
    ap.add_argument("--intro-text", metavar="TEKS", help="teks judul yang dianimasikan 'menulis' sebelum cerita dimulai")
    ap.add_argument("--intro-duration", type=float, default=None,
                    help="durasi animasi KETIK dalam detik (default: otomatis dari panjang teks). "
                         "Lead/tail 2s ditambahkan otomatis di luar nilai ini.")
    ap.add_argument("--intro-font", metavar="FILE", help="nama file font di assets/fonts (default: otomatis)")
    ap.add_argument("--intro-quote", metavar="LIST", default=None,
                    help="gaya quote intro: gabungan bg-shade,left-border,italic-quote dipisah koma; "
                         "'none' = teks polos (default: ketiganya aktif)")
    ap.add_argument("--intro-bg", metavar="BENTUK", default=None,
                    choices=("bubble", "splash", "torn", "sticky", "brush", "comic", "glass", "fire", "blood"),
                    help="latar bentuk di belakang teks intro, hook, dan kartu quote scene: bubble | splash | torn | sticky | brush "
                         "| comic | glass | fire (bergerak) | blood (bergerak) (default: tanpa; menggantikan bg-shade dan left-border)")

    ap.add_argument("--intro-font-pct", type=float, default=None,
                    help="ukuran font intro dalam persen lebar video (default: otomatis sesuai jumlah karakter)")
    ap.add_argument("--scene-transition", metavar="KIND", default="fade",
                    choices=TRANSITIONS,
                    help="efek transisi antar scene (default fade)")
    ap.add_argument("--transition-duration", type=float, default=0.6,
                    help="durasi transisi antar scene (detik, default 0.6)")
    ap.add_argument("--transition-dir", metavar="DIR", default="left",
                    choices=("left","right","up","down"),
                    help="arah untuk slide/wipe (default left)")
    ap.add_argument("--intro-transition", metavar="KIND", default="fade",
                    choices=TRANSITIONS,
                    help="transisi dari judul global ke scene pertama (default fade)")
    ap.add_argument("--typing-sound", action="store_true",
                    help="tambahkan suara klik mesin ketik pada animasi typewriter intro")
    ap.add_argument("--typing-sound-volume", type=float, default=0.6,
                    help="volume klik typewriter (0..1, default 0.6)")
    ap.add_argument("--bgm", metavar="NAME", default=None,
                    help="nama file BGM di assets/bgm/ (tanpa ekstensi)")
    ap.add_argument("--bgm-volume", type=float, default=0.20,
                    help="volume BGM 0..1 (default 0.20)")
    ap.add_argument("--bgm-fade-in", type=float, default=1.0,
                    help="fade-in BGM (detik)")
    ap.add_argument("--bgm-fade-out", type=float, default=2.5,
                    help="fade-out BGM (detik)")
    ap.add_argument("--bgm-ducking", action="store_true",
                    help="aktifkan ducking (BGM turun saat narasi)")
    ap.add_argument("--bgm-duck-depth", type=float, default=audio.DUCK_DEFAULT_DEPTH_DB,
                    help="kedalaman ducking BGM dalam dB (default 12; suara latar/ambience memakai 70%% dari ini)")
    ap.add_argument("--bgm-duck-hold", type=float, default=audio.DUCK_DEFAULT_HOLD,
                    help="detik jeda antar bunyi yang masih dianggap sedang bicara, BGM tetap rendah (default 0.6)")
    ap.add_argument("--highlight-style", metavar="ID", default=None,
                    help="style highlight karaoke (lihat /api/highlight-styles)")
    ap.add_argument("--bg-source", choices=list(assets.BG_SOURCES), default=None,
                    help="sumber background GLOBAL untuk semua scene: file (aset) atau 2d (otomatis dari cerita); "
                         "tanpa opsi ini nilai bg_source di JSON cerita dipakai")
    ap.add_argument("--bg-mix", choices=list(assets.BG_MIX), default=None,
                    help="gabung bg gambar + papan 2D (hanya sumber file): off | card (foto jadi kartu di papan)")
    ap.add_argument("--bg2d-palette", metavar="PALET", default=None,
                    help="palet latar 2D global (auto = dari cerita / kata kunci)")
    ap.add_argument("--bg2d-style", choices=list(assets.BG2D_STYLES), default=None,
                    help="gaya latar 2D (hanya board = papan presentasi untuk video explainer)")
    ap.add_argument("--bg2d-board-theme", metavar="TEMA", default=None,
                    help="tema papan presentasi: " + ", ".join(assets.BOARD_THEMES))
    ap.add_argument("--intro-anim", metavar="GAYA", default="typewriter", choices=INTRO_ANIMS,
                    help="gaya animasi teks intro: " + ", ".join(INTRO_ANIMS) + " (default typewriter)")
    ap.add_argument("--hook-mode", choices=assets.HOOK_MODES, default="off",
                    help="hook pembuka: kalimat menarik diputar (suara + kartu quote) SEBELUM intro. off | auto (kalimat "
                         "hook di cerita, atau dipilih otomatis) | text (pakai --hook-text)")
    ap.add_argument("--hook-text", metavar="TEKS", default=None, help="kalimat hook (mode text; mode auto memakainya bila diisi)")
    ap.add_argument("--card-enter", metavar="EFEK", default="", choices=["", "pop", "flip", "fold", "blur", "none"],
                    help="efek kartu masuk untuk intro, hook, dan ringkasan (kosong = animasi bawaan gaya teks)")
    ap.add_argument("--hook-anim", metavar="GAYA", default="word", choices=INTRO_ANIMS,
                    help="gaya animasi teks hook: " + ", ".join(INTRO_ANIMS) + " (default word)")
    ap.add_argument("--hook-duration", type=float, default=None,
                    help="durasi total hook dalam detik (default: otomatis = panjang suara + jeda, 2,5-9 detik)")
    ap.add_argument("--cold-open", action="store_true",
                    help="cold open: scene langsung mulai (tanpa intro dan gambar judul pre-roll); judul scene jadi label kecil di "
                         "pojok (open-mode chip) kecuali --open-mode ditentukan")
    ap.add_argument("--recap-mode", choices=assets.RECAP_MODES, default="off",
                    help="kartu ringkasan poin di akhir video (dibacakan). off | auto (field 'recap' di cerita, atau satu poin "
                         "per scene) | text (pakai --recap-points)")
    ap.add_argument("--recap-points", metavar="LIST", default=None, help="poin ringkasan dipisah | (mode text)")
    ap.add_argument("--recap-title", metavar="TEKS", default=None, help="judul kartu ringkasan (default: Ringkasan)")
    ap.add_argument("--open-mode", choices=assets.OPEN_MODES, default=None,
                    help="pembuka scene (default untuk scene tanpa open_mode): title = banner judul | quote = kartu quote besar "
                         "(open_quote scene, atau otomatis dari narasi; judul scene tidak ditampilkan)")
    ap.add_argument("--open-anim", metavar="GAYA", default="fade", choices=INTRO_ANIMS,
                    help="gaya animasi kartu quote pembuka scene (default fade)")
    ap.add_argument("--concept", choices=assets.CONCEPT_MODES, default=None,
                    help="konsep video: off (bawaan) | masalah_solusi (tiap scene diberi label MASALAH atau SOLUSI; "
                         "peran dari field 'peran' di scene, atau otomatis: scene awal = masalah, sisanya = solusi)")
    ap.add_argument("--intro-style", metavar="ID", default=None,
                    help="style font typewriter (lihat /api/font-styles). default: elegant_white")
    ap.add_argument("--intro-font-size", type=int, default=None, help="ukuran font intro dalam px, menimpa otomatis (default: otomatis sesuai jumlah karakter)")
    ap.add_argument("--intro-typing-sound", action="store_true", help="tambahkan efek suara ketikan saat animasi judul")
    ap.add_argument("--title-effect", metavar="EFEK", default=None, choices=assets.TITLE_EFFECTS,
                    help="efek teks judul scene (default untuk scene tanpa title_effect): "
                         + " | ".join(assets.TITLE_EFFECTS))
    ap.add_argument("--title-style", metavar="ID", default=None,
                    help="style font teks judul scene (lihat /api/font-styles), default gold_luxury")
    ap.add_argument("--title-images", metavar="LIST", help="daftar file gambar judul (hanya gambar diam), dipisah koma (mis. title_a.png,title_b.png)")
    ap.add_argument("--intro-effects", metavar="JSON", default=None,
                    help="efek cinematic gambar intro / gambar judul pre-roll (JSON: kenburns, kb_amount, grade, grade_amount, "
                         "grain, letterbox, bloom, vignette)")
    ap.add_argument("--intro-area-effect", choices=("auto", "zoom", "none"), default="auto",
                    help="animasi area AI pada gambar intro: auto (AI memilih efek) | zoom | none")
    ap.add_argument("--title-duration", type=float, default=3.0,
                    help="durasi tiap gambar judul TAMBAHAN (ke-2 dst) dalam detik (default: 3.0). "
                         "Gambar pertama memakai lead+ketik+tail, BUKAN nilai ini.")
    ap.add_argument("-g", "--generate", metavar="TEMA", help="generate cerita AI dari tema")
    ap.add_argument("--api-key", metavar="KEY", help="API key untuk LLM")
    ap.add_argument("--base-url", metavar="URL", help="base URL untuk LLM API")
    ap.add_argument("--max-tokens", type=int, default=6000,
                    help="maksimum token output AI (default 6000)")
    ap.add_argument("--model", metavar="MODEL", help="model LLM yang digunakan")
    ap.add_argument("--gemini-key", metavar="KEY", help="API key Gemini (pemetaan area animasi zoom); default env GEMINI_API_KEY")
    ap.add_argument("--voice", metavar="VOICE", help="suara TTS")
    ap.add_argument("--narasi-font", metavar="FILE", help="nama file font di assets/fonts untuk teks narasi scene (default: otomatis)")
    ap.add_argument("--title-font", metavar="FILE", help="nama file font di assets/fonts untuk teks judul/intro (default: otomatis)")
    ap.add_argument("--quote-style", metavar="GAYA", default=None,
                    choices=["left-border", "bg-shade", "italic-quote"],
                    help="gaya tampilan teks kutipan: left-border | bg-shade | italic-quote (default: warna kutipan)")
    ap.add_argument("--emphasis-style", metavar="GAYA", default=None,
                    choices=["bold", "underline", "bg-highlight"],
                    help="gaya penegasan kata **bold**: bold | underline | bg-highlight (default: emas + tebal)")
    ap.add_argument("--emphasis-color", metavar="WARNA", default=None, choices=["gold", "rainbow"],
                    help="warna kata penegasan **bold**: gold (semua emas, bawaan) | rainbow (berputar per kata kunci, gaya Musafir Waktu)")
    ap.add_argument("--script-format", metavar="FORMAT", default=None,
                    help="format naskah untuk --generate: cerita | storyteller | drama | podcast | wawancara | edukasi | tutorial | explainer | vlog | "
                         "berita | dokumenter | motivasi | horor | review | komedi | promosi | fakta | dongeng | sejarah (kosong = otomatis dari tema)")
    ap.add_argument("--narasi-display", metavar="MODE", default=None,
                    choices=["full", "highlight", "summary", "keypop"],
                    help="tampilan teks narasi di layar: full (semua kata, default) | highlight (hanya kutipan & penegasan) | "
                         "summary (ringkasan: hanya kata kunci tiap kalimat) | "
                         "keypop (kata kunci BESAR muncul di tengah layar tepat saat diucapkan). "
                         "Suara TTS tetap membaca narasi penuh")
    ap.add_argument("--keypop-style", metavar="GAYA", default=None, choices=list(keypop.STYLES),
                    help="gaya kata kunci besar (hanya untuk --narasi-display keypop): " + " | ".join(keypop.STYLES)
                         + ". Kosong = AI memilih gaya, warna & kemiringan tiap kata kunci")
    ap.add_argument("--tts-preset", metavar="PRESET", default=None,
                    help="intonasi suara TTS: " + ", ".join(tts_presets.names()) + " (scene bisa menimpa lewat field 'tone')")
    ap.add_argument("--tts-engine", metavar="ENGINE", default="gtts",
                    help="engine TTS: gtts (default), edge, espeak, aistudio, dummy")
    ap.add_argument("--bg-files", metavar="LIST", help="daftar file background, dipisah koma")
    ap.add_argument("--stickers", metavar="JSON", default=None,
                    help="pengaturan Stiker hidup (JSON: mode off|auto|manual, kinds, density, style, enter, motion, scope, "
                         "mascot{on, variant, pos, size, skin, hair, color, talk}); kosong = mati")
    ap.add_argument("--sticker-mode", choices=stickers.MODES, default=None, help="pintasan mode stiker (menimpa --stickers)")
    ap.add_argument("--mascot", action="store_true", help="aktifkan maskot (karakter vektor di pojok layar)")
    ap.add_argument("--mascot-variant", choices=stickers.art.MASCOT_VARIANTS, default=None, help="varian maskot")

    args = ap.parse_args()
    a = args
    STK = _sticker_opts(a)
    assets.GLOBAL_FPS = a.fps   # background video memakai FPS global (tab Cerita), bukan bg_fps scene
    INTRO_LEAD = max(0.0, a.intro_pause_before)
    INTRO_TAIL = max(0.0, a.intro_pause_after)
    if a.project_root:
        PROJ = os.path.abspath(a.project_root)
    if not a.out:
        a.out = os.path.join(PROJ, "output", "hasil.mp4")

    W, H = map(int, a.size.lower().split("x"))

    # ----------------------------------------------------------------
    # Hitung durasi typewriter (murni ketik, TANPA lead/tail).
    # ----------------------------------------------------------------
    intro_typing_dur = 0.0
    if a.intro_text:
        if a.intro_duration is not None:
            intro_typing_dur = max(0.5, float(a.intro_duration))
        else:
            intro_typing_dur = max(
                INTRO_TYPEWRITER_MIN,
                min(25.0, len(a.intro_text) / INTRO_CPS),
            )
        print(f"[intro] typewriter {intro_typing_dur:.2f}s ({len(a.intro_text)} karakter)")

    # Durasi total BG title global (untuk pre-roll).
    global_title_dur = 0.0
    if a.intro_text:
        global_title_dur = INTRO_LEAD + intro_typing_dur + INTRO_TAIL
        print(f"[intro] total BG title global {global_title_dur:.2f}s "
              f"(lead {INTRO_LEAD:.1f}s + ketik {intro_typing_dur:.2f}s + tail {INTRO_TAIL:.1f}s)")

    # ----------------------------------------------------------------
    # (opsional) generate cerita
    # ----------------------------------------------------------------
    if a.generate:
        os.makedirs(BUILD, exist_ok=True)
        bg_names = _pick(a.bg_files, assets.list_bgs(PROJ))
        print(f"[generate] meminta cerita ke {a.model or story_gen.DEFAULT_MODEL} ... "
              f"(bg: {len(bg_names)})")
        bg_map = {n: assets.find_bg(PROJ, n) for n in bg_names if assets.find_bg(PROJ, n)}
        story = story_gen.generate_story(
            a.generate,
            max_tokens=a.max_tokens,
            api_key=a.api_key,
            base_url=a.base_url,
            model=a.model,
            bg_names=bg_names,
            bg_map=bg_map,
            gemini_api_key=a.gemini_key,
            script_format=getattr(a, "script_format", None),
        )
        story_path = os.path.join(BUILD, "story_generated.json")
        with open(story_path, "w", encoding="utf-8") as f:
            json.dump(story, f, ensure_ascii=False, indent=2)
        print(f"[generate] cerita disimpan ke {story_path}")
        a.story = story_path

    if not a.story:
        ap.error("butuh file cerita (story) atau gunakan -g / --generate untuk membuat cerita baru")

    with open(a.story, encoding="utf-8") as f:
        story = json.load(f)
    _src2d = (a.bg_source == "2d") or (not a.bg_source and any(
        isinstance(_s, dict) and str(_s.get("bg_source") or "").lower() == "2d" for _s in (story.get("scenes") or [])))
    if not _src2d:   # aturan baku nama: judul_scene_<n> terbaca otomatis bila title_image kosong
        _nf = assets.fill_scene_title_images(PROJ, story.get("scenes"))
        if _nf:
            print(f"[title] {_nf} gambar judul scene dibaca otomatis dari nama judul_scene_<n>", flush=True)
    if a.cold_open:                           # cold open: tanpa intro / judul pre-roll; judul scene jadi label pojok
        a.intro_text, a.title_images = None, None
        a.open_mode = a.open_mode or "chip"
    for _sc in story.get("scenes") or []:     # default pembuka scene dari CLI (scene yang menentukan sendiri tidak diubah)
        if isinstance(_sc, dict) and a.open_mode and not _sc.get("open_mode"):
            _sc["open_mode"] = a.open_mode
    story = assets.sanitize_story(story)
    _concept = a.concept if a.concept is not None else str(story.get("concept") or "off").strip().lower()
    if _concept == "masalah_solusi":      # konsep masalah -> pemecahan masalah: beri peran sebelum --only-scene mempersempit scene
        _nr = assets.apply_concept(story, _concept)
        print(f"[konsep] masalah & solusi: {_nr} scene diberi label" if _nr
              else "[konsep] masalah & solusi butuh minimal 2 scene, dilewati", flush=True)
    for _sc in story.get("scenes", []):  # default efek/style judul dari CLI untuk scene yang belum menentukan
        if a.title_effect and not _sc.get("title_effect"):
            _sc["title_effect"] = a.title_effect
        if a.title_style and not _sc.get("title_style"):
            _sc["title_style"] = a.title_style
        if _sc.get("open_mode") == "quote":     # kartu quote pembuka: tampilan mengikuti intro kecuali scene menentukan sendiri
            _sc.setdefault("open_anim", a.open_anim)
            if a.intro_style and not _sc.get("open_style"):
                _sc["open_style"] = a.intro_style
            if a.intro_quote and not _sc.get("open_quote_parts"):
                _sc["open_quote_parts"] = a.intro_quote
            if a.intro_bg and not _sc.get("open_bg"):
                _sc["open_bg"] = a.intro_bg
            if a.intro_font and not _sc.get("open_font"):
                _sc["open_font"] = a.intro_font
        # Sumber background global: berlaku sama untuk semua scene (tidak ada campuran 2D / non-2D).
        if a.bg_source:
            _sc["bg_source"] = a.bg_source
        if a.bg_mix:
            _sc["bg_mix"] = a.bg_mix
        if a.bg2d_palette:
            _sc["bg2d_palette"] = a.bg2d_palette if a.bg2d_palette in assets.BG2D_PALETTES else "auto"
        if a.bg2d_style:
            _sc["bg2d_style"] = a.bg2d_style
        if a.bg2d_board_theme:
            _sc["bg2d_board_theme"] = a.bg2d_board_theme if a.bg2d_board_theme in assets.BOARD_THEMES else ""
    try:
        _plan_story_cast(story, a.gemini_key)      # pemeran tetap cerita 2D: dari SEMUA scene, sebelum --only-scene mempersempit
    except Exception as e:  # noqa: BLE001
        print(f"[cerita] pemeran tetap gagal: {e}", flush=True)
    if a.only_scene:
        _all = story.get("scenes") or []
        if not 1 <= a.only_scene <= len(_all):
            ap.error(f"--only-scene {a.only_scene} di luar jangkauan (cerita punya {len(_all)} scene)")
        story["scenes"] = [_all[a.only_scene - 1]]
        a.intro_text, a.title_images = None, None
        a.hook_mode, a.recap_mode = "off", "off"
    shutil.rmtree(BUILD, ignore_errors=True)
    os.makedirs(BUILD)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)

    recap_pts = []
    if a.recap_mode != "off":
        if a.recap_mode == "text" and a.recap_points:
            recap_pts = assets.clean_recap_points(a.recap_points)
        recap_pts = recap_pts or list(story.get("recap") or [])
        if not recap_pts and a.recap_mode == "auto":
            recap_pts = assets.pick_recap(story)
        if len(recap_pts) < 2:
            if recap_pts or a.recap_mode != "off":
                print("[recap] butuh minimal 2 poin (isi 'recap' di cerita atau --recap-points), dilewati", flush=True)
            recap_pts = []
    scenes, wavs = [], []
    # Pemeran percakapan: suara tiap pembicara bernama ([Budi], [Sinta], ...) dihitung SEKALI untuk seluruh cerita,
    # jadi tokoh yang sama selalu bersuara sama di semua scene. Tanpa pilihan: [A] = suara scene/utama, [B] = pasangan otomatis.
    _dlg_engine = "dummy" if (a.dummy_tts or a.tts_engine == "dummy") else a.tts_engine
    _dlg_speakers = dialog.speakers_in([s.get("text", "") for s in story.get("scenes", [])])
    if story.get("voice_b") and not any(dialog.key(k) == "b" for k in (story.get("cast") or {})):
        # cerita lama: suara 2 dulu disimpan di 'voice_b'; sekarang diatur lewat pemeran dialog ([B])
        story["cast"] = {**(story.get("cast") or {}), "B": {"voice": story["voice_b"]}}
    _cast_plan = dialog.plan_cast(_dlg_speakers, _dlg_engine, (a.voice or story.get("voice") or DEFAULT_VOICE),
                                  story.get("cast"))
    if len(_dlg_speakers) > dialog.MAX_SPEAKERS:
        print(f"[percakapan] PERINGATAN: {len(_dlg_speakers)} pembicara (disarankan maksimal {dialog.MAX_SPEAKERS})", flush=True)
    if any(p["auto"] for p in _cast_plan.values()):
        print("[percakapan] suara otomatis: " + ", ".join(f"{k} -> {p['voice']}" for k, p in _cast_plan.items() if p["auto"])
              + " (ubah di Tab Audio > Pemeran dialog)", flush=True)
    cum = 0.0  # waktu kumulatif audio scene (detik); batas frame dihitung dari sini agar tidak drift
    for n, sc in enumerate(story.get("scenes", []), 1):
        # Mode percakapan: penanda [A]/[B] dilepas dari teks tampilan (giliran bicara disimpan untuk TTS dua suara).
        _turns = dialog.parse(sc["text"]) if dialog.has_dialog(sc["text"]) else None
        if _turns:
            sc["text_dialog"] = sc["text"]
            sc["text"] = dialog.display_text(_turns)
        _apply_bg_mix(sc, n)
        _apply_bg_backdrop(sc, n)
        _apply_collage(sc, n)
        _resolve_clip_chain(sc, n, W, H, a.fps)
        narr_off = _narration_off(sc)
        if narr_off:        # mode film: teks scene hanya catatan; tidak dibacakan dan tidak ditampilkan
            sc["text_note"], sc["text"] = sc.get("text", ""), ""
            sc["area_effect"] = "none"
            sc.pop("text_areas", None)
        _resolve_text_areas(sc, n)
        if _resolve_scene2d(sc, n, a.gemini_key):
            sc["anim_areas"] = []          # area animasi 2D disusun renderer dari elemen yang digambar
        else:
            _resolve_anim_areas(sc, n, a.gemini_key)
        _resolve_title_anim_area(sc, n, a.gemini_key)
        # prioritas suara: scene > --voice > suara cerita > default
        voice = (sc.get("voice") or a.voice or story.get("voice") or DEFAULT_VOICE)
        tone = _tone_of(sc, a, story)   # intonasi: scene > --tts-preset > cerita > netral
        engine = "dummy" if (a.dummy_tts or a.tts_engine == "dummy") else a.tts_engine
        if engine == "espeak" and "Neural" in voice:
            voice = "id"  # nama suara edge (mis. id-ID-ArdiNeural) tidak dikenal espeak
        # Token narasi: teks tampilan + penanda bold/kutipan. Sumber tunggal yang sejalan dengan
        # renderer (assets.sentence_ranges), jadi bold & kutipan tidak hilang di tengah jalan.
        tokens = assets.annotate_tokens(sc["text"])
        _text_for_tts = assets.strip_emphasis(sc["text"])  # TTS tidak membaca bintang
        wav = os.path.join(BUILD, f"s{n:02d}.wav")
        # Jeda akhir video: tambahan hening setelah narasi scene terakhir (frame terakhir ditahan).
        end_pad = max(0.0, a.end_pause) if n == len(story.get("scenes", [])) else 0.0
        if recap_pts and end_pad:
            end_pad = min(end_pad, 0.4)      # ada kartu ringkasan: jeda akhir singkat saja
        dialog_spans = None
        pause_spans = None
        if narr_off:
            _nd = _film_duration(sc)
            audio.silence(wav, _nd + end_pad)
            _vp = assets.find_bg_video(PROJ, sc.get("bg", ""))
            if not _vp and str(sc.get("bg_source") or "file").lower() == "file":
                print(f"[scene {n}] PERINGATAN mode film: tidak ada video latar, durasi dipaksa {_nd:.1f}s "
                      f"(pilih video latar agar durasi mengikuti video)", flush=True)
            _has_a = bool(_vp) and vidchain.has_audio(_vp)
            if _has_a:      # audio asli klip dipertahankan sebagai suara scene (hening bila lebih pendek dari scene)
                _awav = wav + ".src.wav"
                _r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", _vp, "-vn", "-ac", "1", "-ar", str(audio.SR),
                                     "-af", f"apad=whole_dur={_nd + end_pad:.3f}", "-t", f"{_nd + end_pad:.3f}",
                                     "-c:a", "pcm_s16le", _awav], capture_output=True, text=True)
                if _r.returncode == 0 and os.path.isfile(_awav):
                    os.replace(_awav, wav)
                else:
                    _has_a = False
            print(f"[scene {n}] mode film: voice over dimatikan, durasi {_nd:.1f}s (dari video latar), "
                  f"audio asli klip {'dipakai' if _has_a else 'tidak ada'}", flush=True)
        elif _turns:
            # Dua suara: tiap giliran disintesis dengan suaranya, timing kata dihitung per giliran lalu digeser ke waktu scene.
            voice_b = dialog.default_voice_b(voice, engine)      # pasangan otomatis bila B tidak dipilih di pemeran dialog
            if not voice_b:
                voice_b = voice
                if (_cast_plan.get("b") or {}).get("auto", True):
                    print(f"[scene {n}] suara B belum dipilih dan engine '{engine}' tidak punya pasangan otomatis: "
                          f"A dan B memakai suara yang sama (pilih suara B di Tab Audio > Pemeran dialog)", flush=True)
            _dyn_gap = getattr(a, "sentence_pause", "dynamic") == "dynamic"
            _gap_files = {}

            def _gap_for(g):       # satu file hening per durasi unik (dibulatkan 10 ms)
                cs = int(round(g * 100))
                if cs not in _gap_files:
                    _gap_files[cs] = os.path.join(BUILD, f"s{n:02d}_turngap_{cs}.wav")
                    audio.silence(_gap_files[cs], cs / 100.0)
                return _gap_files[cs], cs / 100.0

            def _voice_of(spk):    # (suara, intonasi) pembicara ini
                k = dialog.key(spk)
                pl = _cast_plan.get(k) or {}
                picked = "" if pl.get("auto", True) else pl.get("voice")     # pilihan pengguna di pemeran dialog
                if k == "a":
                    v = picked or voice
                elif k == "b":
                    v = picked or voice_b
                else:
                    v = pl.get("voice") or voice_b
                t_ = tts_presets.normalize(pl["preset"]) if pl.get("preset") else tone
                if engine == "espeak" and "Neural" in str(v):
                    v = "id"
                return v, t_

            # slot lipsync: hanya dua karakter gambar (A/B). [A]/[B] tetap di slotnya; nama lain mengisi slot kosong
            # menurut urutan muncul; pembicara ketiga dst. tidak menggerakkan mulut karakter mana pun ("").
            _slot = {}
            for _sp, _ in _turns:
                if dialog.key(_sp) in ("a", "b"):
                    _slot[dialog.key(_sp)] = dialog.key(_sp).upper()
            for _sp, _ in _turns:
                _k = dialog.key(_sp)
                if _k not in _slot:
                    _free = [x for x in ("A", "B") if x not in _slot.values()]
                    _slot[_k] = _free[0] if _free else ""
            parts, dialog_spans, t_off, k = [], [], 0.0, 0
            turn_spans = []   # (mulai, selesai, slot) relatif awal narasi; dipakai lipsync dua karakter
            for si, (spk, stext) in enumerate(_turns):
                _v_i, _t_i = _voice_of(spk)
                _txt_i = assets.strip_emphasis(stext)
                try:
                    src_i, bounds_i = tts.synth(_txt_i, _v_i, CACHE, dummy=(engine == "dummy"), engine=engine,
                                                gtts_lang="id", preset=_t_i)
                except Exception as _e:  # noqa: BLE001  suara otomatis tak tersedia di server -> pakai suara utama
                    if _v_i == voice:
                        raise
                    print(f"[scene {n}] suara '{_v_i}' untuk {spk} gagal ({type(_e).__name__}); memakai suara utama", flush=True)
                    src_i, bounds_i = tts.synth(_txt_i, voice, CACHE, dummy=(engine == "dummy"), engine=engine,
                                                gtts_lang="id", preset=_t_i)
                wav_i = os.path.join(BUILD, f"s{n:02d}_t{si:02d}.wav")
                audio.to_wav(src_i, wav_i, pad=0.0)
                toks_i = tokens[k:k + len(stext.split())]
                k += len(toks_i)
                sps, spe, gaps_i = audio.speech_analysis(wav_i)
                sp_i = tts.align_words([t["text"] for t in toks_i], assets.sentence_ranges(stext, len(toks_i)),
                                       sps, spe, gaps_i, bounds_i)
                dialog_spans.extend((s0 + t_off, e0 + t_off) for s0, e0 in sp_i)
                parts.append(wav_i)
                _d_i = audio.duration(wav_i)
                turn_spans.append((t_off, t_off + _d_i, _slot.get(dialog.key(spk), "")))
                t_off += _d_i
                if si < len(_turns) - 1:
                    _g = dialog.turn_gap(stext, _turns[si + 1][1], spk, _turns[si + 1][0], si,
                                         getattr(a, "pause_scale", 1.0), _dyn_gap)
                    _gw, _gd = _gap_for(_g)
                    parts.append(_gw)
                    t_off += audio.duration(_gw)
            tail_wav = os.path.join(BUILD, f"s{n:02d}_tail.wav")
            audio.silence(tail_wav, 0.5 + end_pad)
            audio.concat(parts + [tail_wav], wav, os.path.join(BUILD, f"list_d{n}.txt"))
            _who = {}
            for _sp, _ in _turns:
                _who.setdefault(dialog.key(_sp), f"{_sp}: {_voice_of(_sp)[0]}")
            print(f"[scene {n}] percakapan: {len(_turns)} giliran bicara, {len(_who)} pembicara ({'; '.join(_who.values())})", flush=True)
        else:
            bounds = []
            if getattr(a, "tts_unit", "scene") == "sentence":
                pause_spans = _narration_by_sentence(sc, n, tokens, voice, engine, tone, a, wav, end_pad)
            if not pause_spans:
                pause_spans = None
                src, bounds = tts.synth(_text_for_tts, voice, CACHE, dummy=(engine == "dummy"),
                                        engine=engine, gtts_lang="id", preset=tone)
                audio.to_wav(src, wav, pad=0.5 + end_pad)
                if getattr(a, "sentence_pause", "dynamic") == "dynamic":
                    pause_spans = _apply_sentence_pauses(sc, tokens, wav, bounds, getattr(a, "pause_scale", 1.0))
                    if pause_spans:
                        print(f"[scene {n}] jeda dinamis antar kalimat diterapkan", flush=True)
        dur_asli = audio.duration(wav)  # durasi narasi asli (tanpa silence title)
        if narr_off:
            sp_start, sp_end, gaps = 0.0, 0.0, []
        else:
            sp_start, sp_end, gaps = audio.speech_analysis(wav)  # batas suara + jeda antar kalimat
        # Kartu judul tampil dulu (gambar judul + teks judul) selama title_dur tanpa suara,
        # lalu narasi + bg. Aturan durasi SAMA dengan renderer (assets.scene_title_dur).
        title_dur = assets.scene_title_dur(sc)
        if title_dur > 0:
            # Sisipkan diam di awal audio supaya kartu judul tampil dulu tanpa suara
            silent_wav = os.path.join(BUILD, f"s{n:02d}_silent.wav")
            audio.silence(silent_wav, title_dur)
            combined_wav = os.path.join(BUILD, f"s{n:02d}_combined.wav")
            audio.concat([silent_wav, wav], combined_wav, os.path.join(BUILD, f"list_{n}.txt"))
            os.replace(combined_wav, wav)
            dur = audio.duration(wav)  # total = title_dur + dur_asli
        else:
            dur = dur_asli
        if dialog_spans is not None:   # siapa bicara kapan (detik absolut scene) -> frame lipsync per karakter
            sc["speaker_spans"] = [(s0 + title_dur, e0 + title_dur, spk) for s0, e0, spk in turn_spans]
        # Timing kata: WordBoundary asli (edge-tts) atau ditambatkan ke jeda hening antar kalimat.
        ranges = assets.sentence_ranges(sc["text"], len(tokens)) if not narr_off else []
        spans = [] if narr_off else dialog_spans if dialog_spans is not None else (pause_spans or
            tts.align_words([t["text"] for t in tokens], ranges, sp_start, sp_end, gaps, bounds))
        words = [dict(tok, start=st + title_dur, end=en + title_dur)
                 for tok, (st, en) in zip(tokens, spans)]
        # --- BGM per scene (jika scene punya 'bgm') ---
        scene_bgm = sc.get("bgm")
        if scene_bgm:
            scene_bgm_path = assets.find_bgm(PROJ, scene_bgm)
            if scene_bgm_path:
                try:
                    scene_bgm_wav = os.path.join(BUILD, f"s{n:02d}_bgm.wav")
                    mix_bgm(wav, scene_bgm_path, scene_bgm_wav,
                            total_duration=dur,
                            volume=float(getattr(a, "bgm_volume", 0.20)),
                            fade_in=0.3, fade_out=0.8, loop=True)
                    os.replace(scene_bgm_wav, wav)
                    print(f"[bgm] scene {n} pakai '{scene_bgm}'", flush=True)
                except Exception as e:
                    print(f"[bgm] scene {n} gagal: {e}", flush=True)
            else:
                print(f"[bgm] scene {n}: '{scene_bgm}' tidak ada di assets/bgm/", flush=True)

        sc.pop("video_hold", None)
        if not narr_off and _is_smart_video(sc) and not _plan_video_hold(sc, n, words, ranges, title_dur, dur - title_dur, a.gemini_key):
            _resolve_anim_areas(sc, n, a.gemini_key, force_end_hold=True)   # cadangan: tahan frame terakhir
        nframes = round((cum + dur) * a.fps) - round(cum * a.fps)
        cum += dur
        sc.pop("sticker_spec", None)
        if STK["mode"] != "off" and not narr_off and ranges and words:
            _sents = [" ".join(w["text"] for w in words[i0:i1 + 1]) for i0, i1 in ranges if i0 < len(words)]
            _spec = _plan_stickers(sc, n, _sents, STK, a.gemini_key)
            if _spec is not None:
                sc["sticker_spec"] = _spec
        if getattr(a, "keypop_style", None) and not sc.get("keypop_style"):
            sc["keypop_style"] = a.keypop_style           # gaya global dari UI; field per-scene (JSON) menang
        scenes.append(SceneRender(PROJ, W, H, a.fps, sc, words,
                                  audio.envelope(wav, a.fps), nframes,
                                  highlight_style=getattr(a, "highlight_style", None),
                                  narasi_font=sc.get("narasi_font") or getattr(a, "narasi_font", None),
                                  title_font=sc.get("title_font") or getattr(a, "title_font", None),
                                  quote_style=getattr(a, "quote_style", None),
                                  emphasis_style=getattr(a, "emphasis_style", None),
                                  emphasis_color=getattr(a, "emphasis_color", None),
                                  narasi_display=getattr(a, "narasi_display", None),
                                  stickers=STK if STK["mode"] != "off" else None))
        scenes[-1]._cache_styles = {
            "highlight_style": getattr(a, "highlight_style", None),
            "narasi_font": sc.get("narasi_font") or getattr(a, "narasi_font", None),
            "title_font": sc.get("title_font") or getattr(a, "title_font", None),
            "quote_style": getattr(a, "quote_style", None),
            "emphasis_style": getattr(a, "emphasis_style", None),
            "emphasis_color": getattr(a, "emphasis_color", None),
            "narasi_display": getattr(a, "narasi_display", None),
            "stickers": STK if STK["mode"] != "off" else None}
        if scenes[-1].keypop:
            _plan_keypop(sc, n, scenes[-1], a.gemini_key)
        wavs.append(wav)
        print(f"[scene {n}] {dur:.1f}s suara siap (judul {title_dur:.1f}s + narasi {dur_asli:.1f}s)")

    if not wavs:
        raise ValueError("Cerita tidak memiliki scene apa pun. Tidak ada audio untuk dirender.")

    if a.preview_times:      # mode preview frame: simpan PNG pada waktu yang diminta, tanpa pre-roll/encode/audio
        _s0 = scenes[0]
        print(f"[preview] durasi={_s0.n / float(a.fps):.2f}", flush=True)
        for _k, _tx in enumerate(x for x in a.preview_times.split(",") if x.strip()):
            try:      # "40%" = fraksi durasi scene; selain itu detik
                _sec = float(_tx.strip().rstrip("%")) / 100.0 * (_s0.n / float(a.fps)) if _tx.strip().endswith("%") else float(_tx)
                _i = max(0, min(_s0.n - 1, int(round(_sec * a.fps))))
            except ValueError:
                continue
            _s0.frame(_i).convert("RGB").save(f"{os.path.splitext(a.out)[0]}_{_k}.png")
            print(f"[preview] frame {_k} t={_i / float(a.fps):.2f}", flush=True)
        return

    if a.cache_scenes:       # render scene terpilih ke cache saja (jumlah frame persis seperti render penuh)
        from storyvid import scenecache
        wanted = []
        for _x in str(a.cache_scenes).split(","):
            if _x.strip().isdigit() and 1 <= int(_x) <= len(scenes):
                wanted.append(int(_x))
        if not wanted:
            raise ValueError("--cache-scenes: nomor scene tidak valid")
        for _n in wanted:
            _s = scenes[_n - 1]
            _key = scenecache.scene_key(_s, a, PROJ, ROOT)
            if not _key:
                raise RuntimeError("kunci cache scene tidak bisa dibuat")
            _p = scenecache.cache_path(PROJ, _key)
            _hit = scenecache.is_valid(_p, _s.W, _s.H, int(_s.n))
            print(f"[cache-scenes] scene {_n}: {'sudah ada di cache' if _hit else 'render ...'} ({_s.n} frame)", flush=True)
            _done = 0
            for _ in scenecache.frames_cached(_s, _key, PROJ, log=lambda m: None):
                _done += 1
                if _done % (a.fps * 2) == 0:
                    print(f"\r[cache-scenes] scene {_n}: {_done}/{_s.n} frame", end="", flush=True)
            print(f"\n[cache-scenes] scene {_n} OK key={_key} size={os.path.getsize(_p) if os.path.isfile(_p) else 0}", flush=True)
        scenecache.prune(PROJ, int(os.environ.get("SCENE_CACHE_MAX_MB", "3000")))
        return

    # ----------------------------------------------------------------
    # Pre-roll (BG title global + typewriter + title images).
    # ----------------------------------------------------------------
    # Frame per fase (dihitung sekali supaya pre_frames == jumlah frame yang ditulis).
    lead_frames = max(1, round(INTRO_LEAD * a.fps)) if a.intro_text else 0
    typing_frames = max(1, round(intro_typing_dur * a.fps)) if a.intro_text else 0
    tail_frames = max(1, round(INTRO_TAIL * a.fps)) if a.intro_text else 0
    title_first_frames = lead_frames + typing_frames + tail_frames  # blok pertama
    # title ke-2 dst tidak ditambahkan ke pre-roll jeda saat ada intro_text
    # (hanya image pertama yang jadi background LEAD + TYPEWRITER + TAIL)
    title_rest_frames = 0 if a.intro_text else max(1, round(a.title_duration * a.fps))

    title_list = [os.path.basename(t.strip()) for t in a.title_images.split(",") if t.strip()] if a.title_images else []
    if not title_list and a.intro_text and not _src2d:
        _ni = assets.auto_title_image(PROJ, None)   # aturan baku: judul_intro
        if _ni:
            title_list = [_ni]
            print(f"[title] gambar intro dibaca otomatis: {_ni}", flush=True)
    if a.bg_source == "2d":
        title_list = []   # sumber 2D global: background intro dibuat otomatis (lihat di bawah), bukan dari aset
    title_imgs = []  # (nama, path, bytes). Hanya GAMBAR DIAM: video / folder animasi tidak didukung untuk judul.
    for ti, tname in enumerate(title_list, 1):
        tpath = os.path.join(PROJ, "assets", "bg", tname)
        if not os.path.exists(tpath):
            print(f"[title {ti}] file tidak ditemukan: {tpath}, dilewati")
            continue
        if os.path.isdir(tpath) or os.path.splitext(tpath)[1].lower() not in assets.IMG_EXT:
            print(f"[title {ti}] '{tname}' bukan gambar diam (video / animasi tidak didukung untuk judul), dilewati")
            continue
        try:
            img = ImageOps.exif_transpose(Image.open(tpath)).convert("RGB")
        except Exception as e:
            print(f"[title {ti}] gagal buka gambar: {e}, dilewati")
            continue
        title_imgs.append((tname, tpath, ImageOps.fit(img, (W, H)).tobytes()))

    # Background intro otomatis: bila tidak ada title image pilihan pengguna dan scene 1 memakai latar 2D,
    # gambar 2D dibuat dari kata kunci tema teks intro (palet mengikuti scene 1 bila intro tak menyebut waktu/cuaca).
    _intro_board_theme = None     # tema papan bila background intro = papan presentasi (digambar bertahap)
    if a.intro_text and not title_imgs:
        _first = (story.get("scenes") or [None])[0]
        if isinstance(_first, dict) and isinstance(_first.get("scene2d"), dict):
            try:
                if _first["scene2d"].get("style") in ("story", "hybrid"):
                    _img = _story_backdrop(_first, W, H)           # intro cerita / hybrid: lokasi scene 1 tanpa tokoh
                else:
                    _intro_board_theme = str(_first.get("bg2d_board_theme") or _first["scene2d"].get("theme") or "")
                    _img = board2d.theme_image(W, H, _intro_board_theme, text=a.intro_text)
                _p = os.path.join(BUILD, "intro_bg2d.png")
                _img.save(_p)
                title_imgs.append(("intro_bg2d.png", _p, _img.tobytes()))
                print("[intro] background papan presentasi", flush=True)
            except Exception as e:
                print(f"[intro] background papan gagal: {e}", flush=True)

    # --- Efek gambar intro / gambar judul pre-roll: cinematic + animasi area AI (+ suara otomatis) ---
    try:
        _intro_fx_cfg = json.loads(a.intro_effects) if a.intro_effects else {}
        if not isinstance(_intro_fx_cfg, dict):
            _intro_fx_cfg = {}
    except ValueError:
        print("[intro] --intro-effects bukan JSON valid, efek cinematic intro dilewati", flush=True)
        _intro_fx_cfg = {}
    _intro_text_for_ai = (a.intro_text or "").strip() or str(story.get("title") or "").strip()
    intro_fxs = []      # satu TitleFx per gambar di title_imgs (nama gambar bawaan 2D otomatis: tanpa AI)
    for _ti, (_tn, _tp, _tb) in enumerate(title_imgs):
        _is_first_typed = bool(a.intro_text) and _ti == 0
        _total_s = ((title_first_frames if _is_first_typed else title_rest_frames) or 1) / float(a.fps)
        _area = None
        if a.intro_area_effect != "none" and _tn != "intro_bg2d.png":
            _area = _resolve_title_area(_tp, _intro_text_for_ai, "intro",
                                        "intro" if _ti == 0 else f"judul pre-roll {_ti + 1}", a.gemini_key)
        _fx = TitleFx(W, H, effects=_intro_fx_cfg, area=_area, area_mode=a.intro_area_effect,
                      t0=min(0.3, _total_s * 0.2), t1=_total_s, total=_total_s, seed=9000 + _ti)
        intro_fxs.append(_fx)
    if a.intro_text and not title_imgs:     # intro tanpa gambar (latar polos): cinematic saja, tanpa animasi area
        intro_fxs.append(TitleFx(W, H, effects=_intro_fx_cfg, area=None, area_mode="none",
                                 total=max(1, title_first_frames) / float(a.fps)))
    # --- Hook pembuka: kalimat menarik (suara + kartu quote) diputar SEBELUM intro ---
    hook_text, hook_frames, hook_seg_wav, hook_speech = "", 0, None, 0.0
    HOOK_LEAD = 0.30          # detik: jeda kartu sebelum suara hook mulai
    if a.hook_mode != "off":
        hook_text = (a.hook_text or "").strip() if a.hook_mode == "text" else ""
        hook_text = hook_text or str(story.get("hook") or "").strip()
        if not hook_text and a.hook_mode == "auto":
            hook_text = assets.pick_hook(story)
        hook_text = assets._trim_words(assets._plain(hook_text), assets.HOOK_MAX_CHARS)
        if not hook_text:
            print("[hook] tidak ada kalimat hook yang layak (isi --hook-text atau 'hook' di cerita), dilewati", flush=True)
    if hook_text:
        try:
            _first_sc = (story.get("scenes") or [{}])[0]
            _hv = (_first_sc.get("voice") or a.voice or story.get("voice") or DEFAULT_VOICE)
            _he = "dummy" if (a.dummy_tts or a.tts_engine == "dummy") else a.tts_engine
            if _he == "espeak" and "Neural" in _hv:
                _hv = "id"
            _hsrc, _hb = tts.synth(assets.strip_emphasis(hook_text), _hv, CACHE, dummy=(_he == "dummy"),
                                   engine=_he, gtts_lang="id", preset=_tone_of(_first_sc, a, story))
            _hwav = os.path.join(BUILD, "hook_speech.wav")
            audio.to_wav(_hsrc, _hwav, pad=0.0)
            hook_speech = audio.duration(_hwav)
            _total = (max(2.5, min(9.0, float(a.hook_duration))) if a.hook_duration
                      else max(2.5, min(9.0, HOOK_LEAD + hook_speech + 0.7)))
            hook_frames = max(1, round(_total * a.fps))
            _lead_w = os.path.join(BUILD, "hook_lead.wav")
            _tail_w = os.path.join(BUILD, "hook_tail.wav")
            audio.silence(_lead_w, HOOK_LEAD)
            audio.silence(_tail_w, max(0.05, hook_frames / a.fps - HOOK_LEAD - hook_speech))
            hook_seg_wav = os.path.join(BUILD, "hook_seg.wav")
            audio.concat([_lead_w, _hwav, _tail_w], hook_seg_wav, os.path.join(BUILD, "list_hook.txt"))
            print(f"[hook] '{hook_text}' ({hook_frames / a.fps:.1f}s, suara {hook_speech:.1f}s)", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[hook] gagal: {e} -> lanjut tanpa hook", flush=True)
            hook_text, hook_frames, hook_seg_wav = "", 0, None

    # --- Kartu ringkasan akhir: judul + poin dibacakan, poin muncul satu per satu mengikuti suara ---
    recap_frames, recap_seg_wav, recap_times, recap_title = 0, None, [], ""
    if recap_pts:
        try:
            recap_title = (a.recap_title or story.get("recap_title") or "Ringkasan").strip()
            _lastsc = (story.get("scenes") or [{}])[-1]
            _rv = (_lastsc.get("voice") or a.voice or story.get("voice") or DEFAULT_VOICE)
            _re = "dummy" if (a.dummy_tts or a.tts_engine == "dummy") else a.tts_engine
            if _re == "espeak" and "Neural" in _rv:
                _rv = "id"
            _rtext = recap_title + ". " + ". ".join(p.rstrip(".!?") for p in recap_pts) + "."
            _rsrc, _rb = tts.synth(_rtext, _rv, CACHE, dummy=(_re == "dummy"), engine=_re, gtts_lang="id",
                                   preset=_tone_of(_lastsc, a, story))
            _rwav = os.path.join(BUILD, "recap_speech.wav")
            audio.to_wav(_rsrc, _rwav, pad=0.0)
            _rsp = audio.duration(_rwav)
            RLEAD, RTAIL = 0.4, 2.0
            recap_frames = max(1, round((RLEAD + _rsp + RTAIL) * a.fps))
            _chars = [len(recap_title) + 2] + [len(p) + 2 for p in recap_pts]
            _tot, _acc = float(sum(_chars)), 0.0
            for _i, _c in enumerate(_chars):       # poin muncul sedikit sebelum suara membacakannya
                if _i > 0:
                    recap_times.append(max(0.0, RLEAD + _rsp * (_acc / _tot) - 0.15))
                _acc += _c
            _rl, _rt = os.path.join(BUILD, "recap_lead.wav"), os.path.join(BUILD, "recap_tail.wav")
            audio.silence(_rl, RLEAD)
            audio.silence(_rt, max(0.05, recap_frames / a.fps - RLEAD - _rsp))
            recap_seg_wav = os.path.join(BUILD, "recap_seg.wav")
            audio.concat([_rl, _rwav, _rt], recap_seg_wav, os.path.join(BUILD, "list_recap.txt"))
            print(f"[recap] {len(recap_pts)} poin ({recap_frames / a.fps:.1f}s)", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[recap] gagal: {e} -> lanjut tanpa ringkasan", flush=True)
            recap_frames, recap_seg_wav = 0, None

    if title_imgs:
        if a.intro_text:
            pre_frames = title_first_frames + (len(title_imgs) - 1) * title_rest_frames
        else:
            pre_frames = len(title_imgs) * title_rest_frames
    elif a.intro_text:
        pre_frames = title_first_frames
    else:
        pre_frames = 0

    base_pre_frames = pre_frames       # intro + judul pre-roll (tanpa hook)
    pre_frames += hook_frames          # hook diputar paling awal
    full = os.path.join(BUILD, "audio.wav")
    audio_parts = list(wavs)
    if base_pre_frames:
        lead = os.path.join(BUILD, "lead_silence.wav")
        audio.silence(lead, base_pre_frames / a.fps)
        audio_parts.insert(0, lead)
    if hook_frames and hook_seg_wav:
        audio_parts.insert(0, hook_seg_wav)
    if recap_frames and recap_seg_wav:
        audio_parts.append(recap_seg_wav)
    audio.concat(audio_parts, full, os.path.join(BUILD, "list.txt"))
    full_narr = full      # narasi MURNI (tanpa klik ketik/SFX/BGM): pemicu ducking supaya efek suara tidak ikut menurunkan musik

    # --- Suara klik mesin ketik untuk typewriter intro ---
    if (getattr(a, "typing_sound", False) and a.intro_text and intro_typing_dur > 0
            and (getattr(a, "intro_anim", None) or "typewriter") == "typewriter"):
        try:
            n_chars = len(a.intro_text)
            click_start = hook_frames / float(a.fps) + INTRO_LEAD  # klik mulai setelah hook + LEAD
            total_dur_intro = pre_frames / a.fps  # total pre-roll
            click_track = os.path.join(BUILD, "typing_clicks.wav")
            print(f"[typing-sound] {n_chars} klik, mulai {click_start:.1f}s, total {total_dur_intro:.1f}s", flush=True)
            typing_click_track(
                click_track,
                n_chars=n_chars,
                typing_duration=intro_typing_dur,
                fps=a.fps,
                total_duration=total_dur_intro,
                start_offset=click_start,
                click_volume=float(a.typing_sound_volume),
                click_variation=0.3,
            )
            # Mix: narasi + klik (narasi tetap 1.0, klik di volume yang sudah diterapkan)
            mixed = os.path.join(BUILD, "audio_clicks.wav")
            mix_audio([(full, 1.0), (click_track, 1.0)], mixed)
            full = mixed
            print(f"[typing-sound] OK -> {mixed}", flush=True)
        except Exception as e:
            print(f"[typing-sound] gagal: {e} -> lanjut tanpa klik", flush=True)


    # --- Efek suara transisi (pembuka, masuk scene, judul -> konten, antar kalimat) ---
    try:
        sfx_events = _plan_sfx_events(scenes, pre_frames, a)
        if sfx_events:
            with_sfx = os.path.join(BUILD, "audio_sfx.wav")
            audio.overlay_sfx(full, sfx_events, with_sfx, volume=max(0.0, a.sfx_volume))
            full = with_sfx
            print(f"[sfx] {len(sfx_events)} efek suara transisi: "
                  + ", ".join(f"{e[0]:.2f}s {os.path.basename(e[1])}" for e in sfx_events[:24]), flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[sfx] gagal: {e} -> lanjut tanpa efek suara", flush=True)

    # --- MIX BGM (opsional, jika --bgm diberikan) ---
    if getattr(a, "bgm", None):
        bgm_path = assets.find_bgm(PROJ, a.bgm)
        if not bgm_path:
            print(f"[bgm] file '{a.bgm}' tidak ditemukan di assets/bgm/, dilewati", flush=True)
        else:
            total_dur = pre_frames / a.fps + sum(s.n / a.fps for s in scenes) + recap_frames / a.fps
            full_bgm = os.path.join(BUILD, "audio_bgm.wav")
            print(f"[bgm] mix '{a.bgm}' (volume {a.bgm_volume:.2f}, total {total_dur:.1f}s) ...", flush=True)
            try:
                mix_bgm(
                    full, bgm_path, full_bgm,
                    total_duration=total_dur,
                    volume=float(a.bgm_volume),
                    fade_in=float(a.bgm_fade_in),
                    fade_out=float(a.bgm_fade_out),
                    loop=True,
                    ducking=bool(getattr(a, "bgm_ducking", False)),
                    duck_depth_db=float(getattr(a, "bgm_duck_depth", audio.DUCK_DEFAULT_DEPTH_DB)),
                    duck_hold=float(getattr(a, "bgm_duck_hold", audio.DUCK_DEFAULT_HOLD)),
                    sidechain_wav=full_narr,
                )
                full = full_bgm
                print(f"[bgm] OK -> {full_bgm}", flush=True)
            except Exception as e:
                print(f"[bgm] gagal mix: {e} -> pakai audio narasi saja", flush=True)


    # --- Layer ambience per scene (hujan, angin, serigala, ...) dari assets/bgm, di atas narasi + BGM ---
    try:
        amb_segments = _plan_ambience(story.get("scenes", []), scenes, pre_frames, a.fps)
        if amb_segments:
            full_amb = os.path.join(BUILD, "audio_ambience.wav")
            print("[ambience] " + ", ".join(f"{g['name']} {g['start']:.1f}-{g['end']:.1f}s (vol {g['volume']:.2f})"
                                            for g in amb_segments), flush=True)
            mix_ambience(full, amb_segments, full_amb, ducking=bool(getattr(a, "bgm_ducking", False)),
                         duck_depth_db=0.7 * float(getattr(a, "bgm_duck_depth", audio.DUCK_DEFAULT_DEPTH_DB)),
                         duck_hold=float(getattr(a, "bgm_duck_hold", audio.DUCK_DEFAULT_HOLD)), sidechain_wav=full_narr)
            full = full_amb
            print(f"[ambience] OK -> {full_amb}", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[ambience] gagal mix: {e} -> lanjut tanpa suara latar", flush=True)


    out = FFmpegWriter(a.out, W, H, a.fps, full)
    t0, total = time.time(), pre_frames + sum(s.n for s in scenes) + recap_frames
    done = 0
    last_frame = None  # frame terakhir yang ditulis (untuk transisi ke scene berikutnya)

    open_kind = a.open_transition if a.open_transition in TRANSITIONS else "none"
    open_frames = int(round(max(0.0, a.open_transition_duration) * a.fps)) if open_kind != "none" else 0
    black = Image.new("RGB", (W, H), (0, 0, 0))

    def emit(data):
        """Tulis satu frame. SEMUA frame lewat sini: jumlah frame video == jumlah detik audio,
        sehingga tidak ada drift (transisi MENIMPA frame, tidak menambah frame)."""
        nonlocal done, last_frame
        shown = data
        if done < open_frames:  # transisi pembuka: dari layar hitam ke frame pertama
            try:
                shown = apply_transition(black, Image.frombytes("RGB", (W, H), data),
                                         (done + 1) / (open_frames + 1), kind=open_kind,
                                         direction="left").tobytes()
            except Exception as e:  # noqa: BLE001
                print(f"\n[open] transisi pembuka gagal: {e}", flush=True)
        out.write(shown)
        last_frame = data
        done += 1
        if done % (a.fps * 2) == 0:
            print(f"\rrender {done}/{total} frame", end="", flush=True)

    # ----------------------------------------------------------------
    # Render pre-roll:
    #   [LEAD 2s BG saja] -> [TYPEWRITER] -> [TAIL 2s BG+teks lengkap] -> [title ke-2 dst]
    # ----------------------------------------------------------------
    def _emit_title_card(tbytes, fx, nframes):
        """Gambar judul diam selama nframes frame, dengan efek (animasi area AI + cinematic) bila ada."""
        if fx is None or not fx.on:
            for _ in range(nframes):
                emit(tbytes)
            return
        base = Image.frombytes("RGB", (W, H), tbytes)
        for fi in range(nframes):
            emit(fx.apply(base.copy(), fi / float(a.fps), fi).tobytes())

    if hook_frames:
        # Hook: kartu quote di atas latar: papan 2D / gambar judul scene asal kalimat hook / gambar intro / polos gelap (digelapkan kecuali papan 2D), zoom pelan.
        _hk_base = _hook_background(story, scenes, title_imgs, hook_text, W, H)
        _hk_card = QuoteCard(hook_text, W, H, style_id=a.intro_style, quote=a.intro_quote,
                             font_name=a.intro_font or a.title_font, font_size_pct=a.intro_font_pct,
                             backdrop=a.intro_bg)
        _hk_dur = hook_frames / float(a.fps)
        for _fi in range(hook_frames):
            _t = _fi / float(a.fps)
            _z = 1.0 + 0.05 * (_fi / float(max(1, hook_frames - 1)))      # zoom pelan 1.00 -> 1.05
            _zw, _zh = int(W * _z), int(H * _z)
            _bgz = _hk_base.resize((_zw, _zh), Image.BILINEAR).crop(((_zw - W) // 2, (_zh - H) // 2,
                                                                      (_zw - W) // 2 + W, (_zh - H) // 2 + H))
            _tt = max(0.0, _t - 0.15)
            emit(_hk_card.apply(_bgz, _tt, _hk_dur - 0.15, a.hook_anim,
                                reveal=max(0.4, hook_speech * 0.92), enter=a.card_enter or None).tobytes())
    remaining = list(enumerate(title_imgs))  # default: semua title dirender biasa (tanpa typewriter)
    if a.intro_text:
        intro_path = os.path.join(BUILD, "intro.mp4")
        print(f"[intro] render typewriter '{a.intro_text}' ({intro_typing_dur:.2f}s) ...")
        _ifx = intro_fxs[0] if intro_fxs else None
        _bg_cb = _ifx.apply if (_ifx is not None and _ifx.on) else None
        if _intro_board_theme is not None and title_imgs and title_imgs[0][0] == "intro_bg2d.png":
            # ilustrasi intro digambar bertahap (garis tepi menyapu, warna menyusul), lalu efek cinematic di atasnya
            try:
                _hero_anim = board2d.HeroAnim(_intro_board_theme, W, H, a.intro_text,
                                              min(4.0, max(1.0, 0.75 * title_first_frames / float(a.fps))))
                _bg_inner = _bg_cb

                def _bg_cb(img, t, i, _ha=_hero_anim, _f=_bg_inner):
                    img = _ha.frame(t)
                    return _f(img, t, i) if _f else img
            except Exception as e:
                print(f"[intro] animasi menggambar gagal, ilustrasi diam: {e}", flush=True)
        render_handwriting(
            a.intro_text, intro_path, W, H, a.fps,
            duration=intro_typing_dur,
            bg_image=title_imgs[0][1] if title_imgs else None,
            font_name=a.intro_font, font_size=a.intro_font_size,
            style_id=getattr(a, "intro_style", None),
            quote=getattr(a, "intro_quote", None), font_size_pct=getattr(a, "intro_font_pct", None),
            hold=0.0,  # tidak ada hold internal; lead/tail diatur eksplisit di sini
            lead_frames=lead_frames, tail_frames=tail_frames, typing_frames_n=typing_frames,
            bg_fx=_bg_cb, anim=getattr(a, "intro_anim", None), backdrop=getattr(a, "intro_bg", None),
            enter=getattr(a, "card_enter", None) or None,
        )

        # Video intro memuat SEMUA fase: [LEAD: latar saja] -> [TYPEWRITER] -> [TAIL: latar + teks lengkap],
        # dengan efek latar (animasi area AI + cinematic) berjalan terus. Frame kurang ditahan, kelebihan dibuang.
        written, last = 0, None
        for data in iter_video_frames(intro_path):
            if written >= title_first_frames:
                break
            emit(data)
            last = data
            written += 1
        if last is None:  # render intro gagal total: latar saja
            last = title_imgs[0][2] if title_imgs else Image.new("RGB", (W, H), (0, 0, 0)).tobytes()
        while written < title_first_frames:
            emit(last)
            written += 1

        os.remove(intro_path)
        remaining = list(enumerate(title_imgs))[1:]  # title ke-2 dst (tanpa typewriter)

    # Title images ke-2 dst (atau semua title jika tidak ada intro_text).
    for ti, (idx, (tname, tpath, tbytes)) in enumerate(remaining, 1):
        print(f"[title {ti}] render '{tname}' ({title_rest_frames / a.fps:.1f}s) ...")
        _emit_title_card(tbytes, intro_fxs[idx] if idx < len(intro_fxs) else None, title_rest_frames)

    # ----------------------------------------------------------------
    # Render scene (judul scene ditangani SceneRender). Transisi (fade/slide/zoom/wipe) dari
    # frame terakhir scene/pre-roll sebelumnya MENIMPA beberapa frame pertama scene ini:
    # tidak ada frame tambahan, jadi audio & teks karaoke tetap sinkron. Frame dialirkan satu per
    # satu (tidak ditumpuk di memori) supaya aman di Termux.
    # ----------------------------------------------------------------
    if getattr(a, "scene_cache", False):
        from storyvid import scenecache
        scenecache.prune(PROJ, int(os.environ.get("SCENE_CACHE_MAX_MB", "3000")))
    for n, s in enumerate(scenes, 1):
        sc_cfg = getattr(s, "scene", None) or {}
        kind, tdir, tdur = _scene_transition(sc_cfg, n, a)
        tf = 0
        if kind != "none" and last_frame is not None and tdur > 0:
            tf = min(max(1, int(round(tdur * a.fps))), s.n // 2)
        prev_img = Image.frombytes("RGB", (W, H), last_frame) if tf else None

        if getattr(a, "scene_cache", False):
            _ck = scenecache.scene_key(s, a, PROJ, ROOT)
            _src = scenecache.frames_cached(s, _ck, PROJ, log=lambda m, _n=n: print(f"[scene {_n}] " + m.replace("[cache] ", "cache: "), flush=True))
        else:
            _src = s.frames()
        for i, data in enumerate(_src):
            if prev_img is not None and i < tf:
                try:
                    cur_img = Image.frombytes("RGB", (W, H), data)
                    fr = apply_transition(prev_img, cur_img, (i + 1) / (tf + 1),
                                          kind=kind, direction=tdir)
                    emit(fr.tobytes())
                    continue
                except Exception as e:  # noqa: BLE001
                    print(f"\n[scene {n}] transisi gagal: {e}", flush=True)
                    prev_img = None
            emit(data)

    if recap_frames and last_frame is not None:
        # Kartu ringkasan: frame terakhir scene digelapkan + diburamkan, kartu poin muncul satu per satu.
        from PIL import ImageFilter
        _rb_img = Image.frombytes("RGB", (W, H), last_frame).filter(ImageFilter.GaussianBlur(max(2, W // 90)))
        _rb_img = Image.blend(_rb_img, Image.new("RGB", (W, H), (0, 0, 0)), 0.55)
        _rcard = RecapCard(recap_title, recap_pts, W, H, style_id=a.intro_style, font_name=a.intro_font or a.title_font)
        _rdur = recap_frames / float(a.fps)
        _rin = max(1, int(round(0.4 * a.fps)))
        _prev = Image.frombytes("RGB", (W, H), last_frame)
        for _fi in range(recap_frames):
            _fr = _rcard.apply(_rb_img, _fi / float(a.fps), _rdur, recap_times, enter=a.card_enter or None)
            if _fi < _rin:
                _fr = Image.blend(_prev, _fr, (_fi + 1) / float(_rin + 1))
            emit(_fr.tobytes())
    elif recap_frames:                      # tidak ada frame terakhir (tak mungkin): isi hitam supaya audio tetap sejajar
        for _fi in range(recap_frames):
            emit(black.tobytes())
    out.close()
    print(f"\nSelesai: {a.out} ({time.time() - t0:.0f} detik)")


if __name__ == "__main__":
    main()
