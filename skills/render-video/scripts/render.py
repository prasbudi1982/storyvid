#!/usr/bin/env python3
"""Render video tanpa UI: cerita.json -> flag main.py (memakai fungsi app.py yang sama dengan UI).

  python skills/render-video/scripts/render.py <projek | file.json> [opsi] [-- flag main.py tambahan]
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

# Kunci global yang diwarisi dari scene pertama bila pengaturan_video tidak mengisinya
INHERIT = ("bg_source", "bg_mix", "bg2d_style", "bg2d_palette", "bg2d_board_theme", "bg2d_text_anim", "bg2d_counter",
           "bg2d_slide", "bg2d_frame", "bg2d_steps", "bg2d_enter", "bg2d_post", "bg2d_dim", "script_format")
# Field root cerita yang dibaca main.py
ROOT_KEYS = ("voice", "voice_b", "cast", "hook", "recap", "recap_title", "tone", "concept", "entities")


def _value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def main():
    argv = sys.argv[1:]
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="nama projek di projects/ atau path file JSON cerita")
    ap.add_argument("--project", help="projek sumber aset bila target berupa file JSON (default: default)")
    ap.add_argument("--out", help="nama file MP4 di projects/<projek>/output")
    ap.add_argument("--set", action="append", default=[], metavar="KUNCI=NILAI",
                    help="timpa kunci pengaturan_video (nilai boleh JSON), bisa diulang")
    ap.add_argument("--print", dest="only_print", action="store_true", help="tampilkan perintah main.py tanpa render")
    ap.add_argument("--no-cache", action="store_true", help="jangan pakai --scene-cache")
    a = ap.parse_args(argv)

    target = Path(a.target)
    if target.suffix.lower() == ".json":
        story_file, project = target.resolve(), a.project or "default"
    else:
        project = a.target
        story_file = ROOT / "projects" / project / "cerita.json"
    if not story_file.is_file():
        ap.error(f"file cerita tidak ditemukan: {story_file}")

    import app as ui

    if not ui._PROJ_RE.match(project):
        ap.error(f"nama projek tidak valid: {project}")
    pd = ui.ProjectDirs(project).ensure()
    raw = json.loads(story_file.read_text(encoding="utf-8-sig"))
    with ui.app.test_request_context(headers={"X-Project": project}):
        parsed = ui._parse_story(raw)

    data = dict(raw.get("pengaturan_video") or raw.get("settings") or {})
    data.update(parsed["settings"])
    first = parsed["scenes"][0]
    for k in INHERIT:
        if data.get(k) in (None, "") and first.get(k) not in (None, ""):
            data[k] = first[k]
    for item in a.set:
        key, sep, val = item.partition("=")
        if not sep:
            ap.error(f"--set harus KUNCI=NILAI: {item}")
        data[key.strip()] = _value(val)

    selected = parsed["selected_assets"] or {}
    data.setdefault("intro_text", parsed["intro_text"])
    data["title_images"] = parsed["title_images"]
    data["title_bg"] = data.get("title_bg") or data.get("title_media") or ""
    data["bg_files"] = selected.get("bg_files") or []
    data["bg_videos"] = selected.get("bg_videos")
    data["out_name"] = a.out or data.get("out_name") or f"{project}.mp4"
    size = str(data.get("size") or "720x1280")
    theme = parsed["theme"] or parsed["title"]

    p = ui._params_from(data, pd, theme, parsed["scenes"], size)
    # Tanpa pilihan eksplisit, jangan menimpa suara / intonasi yang tertulis di cerita
    if not data.get("tts_voice"):
        p["tts_voice"] = ""
    if not data.get("tts_preset"):
        p["tts_preset"] = ""

    titles = [t for t in (os.path.basename(str(x)) for x in p["title_images"]) if (pd.title / t).is_file()]
    if p["title_bg"]:
        found = ui.assets.find_bg(pd.root, os.path.basename(p["title_bg"]))
        if found:
            name = os.path.basename(found)
            titles = [name] + [t for t in titles if t != name]
    if p["bg_source"] == "2d":
        titles = []

    _videos, bg_names = ui._prepare_names(p, pd)
    story = ui._make_story(p, bg_names, [])
    for k in ROOT_KEYS:
        if raw.get(k) and not story.get(k):
            story[k] = raw[k]

    for miss in parsed["missing_assets"]:
        print(f"[peringatan] scene {miss['scene']}: {miss['kind']} '{miss['name']}' tidak ada", flush=True)

    out_path = pd.output / p["out_name"]
    story_path = pd.stories / f"{out_path.stem}.cli.json"
    story_path.write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")

    cmd = ui._build_cmd(p, story_path, out_path, titles)
    if not a.no_cache:
        cmd.append("--scene-cache")
    cmd += extra   # argparse: flag yang ditulis belakangan menang
    print("[perintah] " + subprocess.list2cmdline(cmd), flush=True)
    if a.only_print:
        return 0
    # main.py menghapus folder build saat mulai: pakai folder sendiri agar tidak bentrok dengan render UI
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONUTF8="1")
    env.setdefault("STORYVID_BUILD", str(ROOT / "build_cli"))
    code = subprocess.run(cmd, cwd=str(ROOT), env=env).returncode
    if code == 0 and "--preview-times" not in extra and "--cache-scenes" not in extra:
        final = Path(extra[extra.index("--out") + 1]) if "--out" in extra else out_path
        print(f"[selesai] {final}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
