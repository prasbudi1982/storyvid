#!/usr/bin/env python3
"""Cetak semua nilai parameter yang sah, langsung dari kode dan folder aset (tanpa UI)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

import importlib

MODULES = ("assets", "transitions", "anim", "tts_presets", "tts", "aistudio_tts", "keypop", "stickers", "sticker_art",
           "story2d", "scene2d", "board2d", "board_charts", "board_fx", "fx_cv", "collage", "script_formats",
           "font_styles", "renderer", "hybrid2d", "dialog")


def short(v):
    if isinstance(v, dict):
        return "keys: " + ", ".join(map(str, v))
    if isinstance(v, (set, frozenset)):
        v = sorted(map(str, v))
    return repr(v)


only = sys.argv[1:] or MODULES
for name in only:
    try:
        m = importlib.import_module("storyvid." + name)
    except Exception as e:  # noqa: BLE001
        print(f"## {name}: gagal diimpor: {e}")
        continue
    print(f"\n## {name}")
    for k in sorted(vars(m)):
        v = getattr(m, k)
        if k.isupper() and not k.startswith("_") and isinstance(v, (tuple, list, dict, set, frozenset, str, int, float)):
            print(f"{k} = {short(v)[:1500]}")

if not sys.argv[1:]:
    print("\n## aset")
    for d in ("bgm", "sfx", "fonts"):
        p = os.path.join(ROOT, "assets", d)
        print(f"{d}: {', '.join(sorted(os.listdir(p))) if os.path.isdir(p) else '-'}")
