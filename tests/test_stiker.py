"""Uji Stiker hidup (tanpa jaringan, tanpa AI): seni vektor, rencana kata kunci, lapisan stiker, opsi, endpoint Flask.

Jalankan dari root proyek:  python tests/test_stiker.py"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PIL import Image, ImageChops  # noqa: E402

from storyvid import sticker_art as art, stickers  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "GAGAL ") + msg, flush=True)
    if not cond:
        FAILS.append(msg)


# --- seni vektor: semua ikon + maskot terender tanpa error dan tidak kosong
bad = []
for n in art.icon_names():
    try:
        if art.render_icon(n, 64).getchannel("A").getbbox() is None:
            bad.append(n)
    except Exception as e:      # noqa: BLE001
        bad.append(f"{n}: {e}")
check(not bad, f"{len(art.icon_names())} ikon terender ({bad[:3]})")
bad = []
for v in art.MASCOT_VARIANTS:
    for ex in art.EXPRESSIONS:
        for po in art.POSES:
            try:
                if art.render_mascot(v, ex, pose=po, height=120).getchannel("A").getbbox() is None:
                    bad.append((v, ex, po))
            except Exception as e:      # noqa: BLE001
                bad.append((v, ex, po, str(e)))
check(not bad, f"{len(art.MASCOT_VARIANTS)} maskot x {len(art.EXPRESSIONS)} ekspresi x {len(art.POSES)} pose terender ({bad[:2]})")

# --- opsi
o = stickers.normalize_opts(None)
check(o["mode"] == "off" and not o["mascot"]["on"], "bawaan: mati")
o = stickers.normalize_opts({"mode": "AUTO", "mascot": {"on": True, "variant": "robot", "pos": "kiri"}})
check(o["mode"] == "auto" and o["mascot"]["variant"] == "robot" and o["mascot"]["pos"] == "left", "normalize_opts: mode, varian, posisi (kiri -> left)")
check(stickers.normalize_opts({"mascot": {"variant": "xyz"}})["mascot"]["variant"] == "man", "varian tak dikenal -> man")

# --- rencana kata kunci + lapisan
sents = ["Selamat datang, hari ini kita bahas uang.", "Ternyata banyak orang gagal!", "Tapi kamu pasti berhasil."]
opts = stickers.normalize_opts({"mode": "auto", "kinds": ["emoji", "icon"], "density": "high", "mascot": {"on": True, "variant": "woman"}})
spec = stickers.heuristic_plan(sents, opts)
check(len(spec["mascot"]) >= 1, f"rencana kata kunci memberi ekspresi maskot ({len(spec['mascot'])} kalimat)")
W, H = 360, 640
starts = [0.5, 3.0, 6.0]
layer = stickers.StickerLayer(spec, opts, W, H, starts, text_pos="bottom-center", base_t=0.0, end_t=9.0)
blank = Image.new("RGB", (W, H), (240, 240, 240))
before = layer.draw(blank.copy(), 0.0, 0.0)
check(ImageChops.difference(before, blank).getbbox() is None, "t=0: belum ada yang tampil")
img = layer.draw(blank.copy(), 7.0, 0.8)
bb = ImageChops.difference(img, blank).getbbox()
check(bb is not None, "t=7: maskot/stiker tergambar")
check(bb is not None and bb[3] <= H * 0.64, "stiker di luar area teks narasi (bawah)")
quiet = layer.draw(blank.copy(), 7.0, 0.0)
check(ImageChops.difference(img, quiet).getbbox() is not None, "mulut maskot bergerak mengikuti level suara")

# --- mode manual: hanya dari spesifikasi scene
man = stickers.normalize_spec({"items": [{"kind": "icon", "name": "rocket", "sentence": 0}], "mascot": []}, 3, opts)
check(len(man["items"]) == 1 and man["items"][0]["name"] == "rocket", "normalize_spec: item manual dipertahankan")

# --- endpoint Flask
try:
    import app as app_mod
    c = app_mod.app.test_client()
    j = c.get("/api/stickers/catalog").get_json()
    check(len(j["variants"]) == 9 and "rocket" in j["icons"], "/api/stickers/catalog")
    r = c.get("/api/stickers/preview?kind=mascot&name=doctor&px=96")
    check(r.status_code == 200 and Image.open(io.BytesIO(r.data)).size[1] == 96, "/api/stickers/preview maskot = PNG 96px")
    check(c.get("/api/stickers/preview?kind=icon&name=tidak-ada").status_code == 404, "ikon tak dikenal -> 404")
    saved = app_mod._clean_video_settings({"stickers": {"mode": "auto", "mascot": {"on": True, "variant": "elder"}}})
    check(saved.get("stickers", {}).get("mascot", {}).get("variant") == "elder", "pengaturan stiker ikut tersimpan di cerita")
    with app_mod.app.test_request_context(headers={"X-Project": "default"}):
        pd = app_mod._pd()
        on = {"stickers": {"mode": "auto", "mascot": {"on": True}}, "scenes": []}
        cmd = app_mod._build_cmd(app_mod._params_from(on, pd, "", [{"text": "x"}], "360x640"), "s.json", "o.mp4", [])
        check("--stickers" in cmd, "_build_cmd meneruskan --stickers ke main.py")
        cmd = app_mod._build_cmd(app_mod._params_from({"scenes": []}, pd, "", [{"text": "x"}], "360x640"), "s.json", "o.mp4", [])
        check("--stickers" not in cmd, "mode mati: tidak ada --stickers")
except Exception as e:      # noqa: BLE001
    check(False, f"uji endpoint: {type(e).__name__}: {e}")

print()
print("SEMUA LULUS" if not FAILS else f"{len(FAILS)} GAGAL")
sys.exit(1 if FAILS else 0)
