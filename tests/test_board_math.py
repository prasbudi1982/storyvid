"""Uji objek papan 2D tambahan (tanpa jaringan, tanpa AI): morph.py, board_math.py (lewat Board2D), efek film fx_cv.

Jalankan dari root proyek:  python tests/test_board_math.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from storyvid import board2d, fx_cv, morph  # noqa: E402

FAILS = []
W, H = 960, 540


def check(cond, msg):
    print(("ok   " if cond else "GAGAL ") + msg, flush=True)
    if not cond:
        FAILS.append(msg)


def diff(a, b):
    return float(np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).mean())


# ---------------------------------------------------------------- morph.py
for name in ("kotak", "lingkaran", "bintang", "hati", "segitiga", "plus", "panah"):
    p = morph.shape_points(morph.shape_name(name))
    check(len(p) >= 3, "bentuk %s punya titik" % name)
m = morph.Morpher([morph.shape_points("kotak"), morph.shape_points("lingkaran"), morph.shape_points("bintang")])
check(hasattr(m, "__class__"), "Morpher dibuat dari 3 bentuk")
r = morph.resample([(0, 0), (1, 0), (1, 1), (0, 1)], 60)
check(len(r) == 60, "resample ke 60 titik")
ys = morph.resample_series([0, 0.5, 1], [0, 10, 4], 7)
check(len(ys) == 7 and abs(ys[0]) < 1e-6 and abs(ys[-1] - 4) < 1e-6, "resample_series ujung tepat")

# ---------------------------------------------------------------- objek papan lewat Board2D
ELEMS = [
    {"type": "diagram", "kind": "shapemorph", "items": ["kotak", "lingkaran", "bintang"], "caption": "Bentuk berubah"},
    {"type": "chart", "kind": "morph", "from": [1, 3, 2, 5], "to": {"A": 4, "B": 1, "C": 6, "D": 2, "E": 3}, "caption": "Grafik berubah"},
    {"type": "chart", "kind": "morph", "style": "bar", "from": [2, 4, 3], "to": [5, 1, 4, 2]},
    {"type": "chart", "kind": "function", "funcs": ["x^2 - 4", {"expr": "sin(x)", "label": "sinus"}], "xmin": -4, "xmax": 4},
    {"type": "diagram", "kind": "geometry", "figure": "triangle", "angles": [60, 60, 60]},
    {"type": "diagram", "kind": "geometry", "figure": "angle", "angle": 40},
    {"type": "diagram", "kind": "geometry", "figure": "circle", "radius": 5, "sector": 90},
    {"type": "diagram", "kind": "numberline", "min": -5, "max": 5, "points": [3, {"value": -2, "label": "A"}],
     "ranges": [{"from": 1, "to": 4, "open_from": True}], "jumps": [{"from": 0, "to": 3, "label": "+3"}]},
    {"type": "diagram", "kind": "flowchart", "nodes": [
        {"id": "a", "text": "Mulai", "shape": "start"}, {"id": "b", "text": "Cek", "shape": "decision"},
        {"id": "c", "text": "Proses", "shape": "process"}, {"id": "d", "text": "Selesai", "shape": "end"}],
     "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c", "label": "Ya"}, {"from": "b", "to": "d", "label": "Tidak"},
               {"from": "c", "to": "d"}]},
    {"type": "diagram", "kind": "timeline", "items": ["2020: Mulai", "2022: Tumbuh", "2024: Besar"]},
    {"type": "diagram", "kind": "mindmap", "center": "Ide", "items": ["A", "B", "C", "D"]},
]
for i, el in enumerate(ELEMS):
    label = "%s/%s" % (el["type"], el.get("kind"))
    try:
        b = board2d.Board2D({"theme": "chalkboard", "elements": [dict(el, sentence=0)]}, W, H, sent_starts=[0.0])
        b.fit_title_timeline(2.0)
        early, late = b.frame(0.2), b.frame(9.0)               # gambar bertahap selesai sekitar detik ke-2
        frames = [early, b.frame(1.0), late]
        ok = all(isinstance(f, Image.Image) and f.size == (W, H) for f in frames)
        check(ok, "render %s" % label)
        check(diff(early, late) > 0.3, "%s beranimasi (awal != akhir)" % label)
    except Exception as ex:                                            # noqa: BLE001
        check(False, "render %s -> %s: %s" % (label, type(ex).__name__, ex))

# ---------------------------------------------------------------- efek film
base = Image.new("RGB", (640, 360), (150, 130, 110))
cfg = fx_cv.norm_post("musafir")
a, b2 = fx_cv.post(base, cfg, 0.0), fx_cv.post(base, cfg, 1 / 24)
check(cfg and cfg["grain_size"] > 1.0, "preset musafir dibaca")
check(diff(a, b2) > 0.1, "grain berganti antar frame")
check(np.asarray(a)[2, 2].sum() < np.asarray(a)[180, 320].sum(), "vignette: sudut lebih gelap dari tengah")
check(fx_cv.norm_post("off") is None, "preset off -> None")
check(fx_cv.canon_preset("Musafir Waktu") == "musafir" and fx_cv.canon_preset("mw") == "musafir", "alias preset dikenali")
check(fx_cv.canon_preset("film") == "film" and fx_cv.canon_preset("ngawur") == "" and fx_cv.canon_preset(None) == "",
      "canon_preset: nama asli tetap, nama asing/kosong -> ''")

# ---------------------------------------------------------------- warna kata penegasan (renderer)
from storyvid import renderer  # noqa: E402

_ws = renderer.SceneRender._prepare_words([
    {"text": "Ini", "start": 0, "end": 1}, {"text": "kata", "bold": True, "start": 1, "end": 2},
    {"text": "kunci", "bold": True, "start": 2, "end": 3}, {"text": "dan", "start": 3, "end": 4},
    {"text": "angka", "bold": True, "start": 4, "end": 5}])
check([w["bidx"] for w in _ws if w["bold"]] == [0, 0, 1], "frasa **bold** berurutan memakai indeks warna yang sama")
_sr = renderer.SceneRender.__new__(renderer.SceneRender)
_sr.emphasis_color = "gold"
check(all(_sr._word_color(w) == renderer.GOLD for w in _ws if w["bold"]), "emphasis_color=gold: semua emas")
_sr.emphasis_color = "rainbow"
_cols = [_sr._word_color(w) for w in _ws if w["bold"]]
check(_cols[0] == _cols[1] and _cols[0] != _cols[2], "rainbow: satu frasa satu warna, frasa berikutnya beda")
check(_sr._word_color(_ws[0]) == renderer.WHITE, "rainbow: kata biasa tetap putih")

print()
print("SEMUA LULUS" if not FAILS else "GAGAL: %d -> %s" % (len(FAILS), "; ".join(FAILS)))
sys.exit(1 if FAILS else 0)
