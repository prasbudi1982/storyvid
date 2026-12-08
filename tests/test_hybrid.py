"""Uji latar hybrid (storyvid/hybrid2d.py): python tests/test_hybrid.py  (tanpa jaringan)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from storyvid import board2d, hybrid2d, story2d  # noqa: E402

fails = []
def check(ok, msg):
    print(("OK   " if ok else "GAGAL"), msg)
    if not ok:
        fails.append(msg)

W, H = 270, 480
sents = ["Guru menjelaskan fotosintesis di kelas.", "Daun mengubah cahaya matahari menjadi energi.", "Murid mencatat tiga langkah penting."]
starts = [1.0, 4.0, 7.0]
st = story2d.apply_options(story2d.heuristic_spec(sents, theme="x", genre="education"), {"genre": "education"})
bd = board2d.heuristic_board_spec(sents, title="Fotosintesis")

# genre edukasi: semua lokasi x waktu tergambar
for s_ in story2d.GENRE_SETTINGS["education"]:
    for tm in story2d.GENRE_TIMES["education"]:
        im = story2d.StoryBoard({"genre": "education", "setting": s_, "time": tm, "characters": [{"kind": "woman", "enter": 0}]}, W, H, starts, base_t=1.0).frame(5.0)
        check(im.size == (W, H) and im.mode == "RGB", f"edukasi {s_}/{tm} tergambar")

# pembersihan opsi redup
check(hybrid2d.clean_dim(40) == 0.4 and hybrid2d.clean_dim(0.25) == 0.25 and hybrid2d.clean_dim("x") == hybrid2d.DIM_DEFAULT
      and hybrid2d.clean_dim(-3) == 0.0 and hybrid2d.clean_dim(0.99) == hybrid2d.DIM_MAX, "clean_dim: persen / pecahan / batas / tidak valid")
check(hybrid2d.normalize_spec({"style": "hybrid", "story": st}, 3) is None, "spesifikasi tanpa board ditolak")

hb = hybrid2d.HybridBoard(hybrid2d.make_spec(st, bd, 0.5), W, H, starts, base_t=1.0)
ov = hb.board.frame(9.0)
check(ov.mode == "RGBA" and ov.getchannel("A").getextrema()[0] == 0, "papan overlay: RGBA dengan area transparan")
full, story = hb.frame(9.0), hb.story.frame(9.0).convert("RGB")
check(full.mode == "RGB" and full.size == (W, H), "frame hybrid RGB ukuran benar")
free = np.array(ov.getchannel("A")) == 0
d_full = np.abs(np.array(full)[free].astype(int) - np.array(hb.scrim)).mean()
d_story = np.abs(np.array(story)[free].astype(int) - np.array(hb.scrim)).mean()
check(d_full < d_story, "latar cerita diredupkan ke warna tema papan")
check(hb._dim_at(0.1) == 0.0 and abs(hb._dim_at(9.0) - 0.5) < 1e-6, "redup naik bertahap saat papan muncul")
check(hybrid2d.HybridBoard(hybrid2d.make_spec(st, bd, 0.0), W, H, starts, base_t=1.0).frame(9.0).size == (W, H), "redup 0 jalan")
hb.fit_title_timeline(1.0)
check(hb.title_frame(0.3).size == (W, H) and hb.title_scene is hb, "kartu judul hybrid")
hs = hybrid2d.HybridBoard(hybrid2d.make_spec(st, bd, 0.4), W, H, starts, base_t=1.0, fx={"post": "film"}, board_fx={"slide": True})
check(hs.frame(8.0).mode == "RGB", "post film + mode slide pada hybrid")
check(hybrid2d.backdrop(hybrid2d.make_spec(st, bd, 0.4), W, H, theme="paper").size == (W, H), "backdrop intro / hook")

print("\nSEMUA LULUS" if not fails else f"\n{len(fails)} GAGAL")
sys.exit(1 if fails else 0)
