"""Uji latar backdrop (storyvid/backdrop2d.py): python tests/test_backdrop.py  (tanpa jaringan)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402
from storyvid import backdrop2d, board2d  # noqa: E402

fails = []
def check(ok, msg):
    print(("OK   " if ok else "GAGAL"), msg)
    if not ok:
        fails.append(msg)

W, H = 270, 480
sents = ["Kalimat pertama tentang kopi.", "Kalimat kedua tentang harga."]
starts = [1.0, 4.0]
spec = board2d.heuristic_board_spec(sents, title="Judul")
photo = Image.new("RGB", (W, H), (200, 40, 40))          # merah polos agar redup mudah terlihat
corner = (2, H - 3)

# pembersihan opsi redup
check(backdrop2d.clean_dim(40) == 0.4 and backdrop2d.clean_dim(0.25) == 0.25 and backdrop2d.clean_dim("x") == backdrop2d.DIM_DEFAULT
      and backdrop2d.clean_dim(-3) == 0.0 and backdrop2d.clean_dim(0.99) == backdrop2d.DIM_MAX, "clean_dim: persen / pecahan / batas / tidak valid")

# gambar diam
bb = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0.5, base_image=photo)
bb.fit_title_timeline(1.0)
early, late, title = bb.frame(0.0), bb.frame(6.0), bb.title_frame(0.2)
check(all(f.size == (W, H) and f.mode == "RGB" for f in (early, late, title)), "frame, kartu judul: RGB ukuran benar")
check(early.getpixel(corner) == (200, 40, 40), "sebelum papan muncul: dasar belum diredupkan")
check(late.getpixel(corner) != early.getpixel(corner), "setelah papan muncul: dasar diredupkan")
check(title.getpixel(corner) == late.getpixel(corner), "kartu judul = dasar diredupkan penuh")
check(bb._dim_at(0.1) == 0.0 and abs(bb._dim_at(6.0) - 0.5) < 1e-6, "redup naik bertahap saat papan muncul")
d_late = np.abs(np.array(late).astype(int) - np.array(bb.scrim)).mean()
d_photo = np.abs(np.array(photo).astype(int) - np.array(bb.scrim)).mean()
check(d_late < d_photo, "dasar bergeser ke warna tema papan (bukan hitam)")
check(bb.anim_areas(["x"]) == [] and bb.title_scene is bb and bb._title_end == 1.0, "antarmuka renderer: anim_areas, title_scene, _title_end")

# redup 0: dasar tidak berubah
b0 = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0, base_image=photo)
check(b0.frame(6.0).getpixel(corner) == (200, 40, 40), "dim 0: dasar apa adanya")

# base_fn (video/frame): dipanggil tiap frame; ukuran salah diskalakan; kegagalan memakai cadangan
calls = []
def fn(t):
    calls.append(t)
    return Image.new("RGB", (W // 2, H // 2), (0, 0, 200))
bf = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0, base_fn=fn)
out = bf.frame(2.0)
check(len(calls) == 1 and out.size == (W, H) and out.getpixel(corner) == (0, 0, 200), "base_fn dipanggil dan diskalakan ke ukuran video")
bad = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0, base_image=photo, base_fn=lambda t: 1 / 0)
check(bad.frame(2.0).getpixel(corner) == (200, 40, 40), "base_fn gagal: pakai gambar diam cadangan")

# tanpa dasar: warna tema papan
bn = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0)
check(bn.frame(0.0).getpixel(corner) == bn.scrim, "tanpa dasar: warna tema papan")

# gambar berukuran lain / berkas rusak
bi = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0, base_image=Image.new("RGB", (640, 360), (10, 200, 10)))
check(bi.frame(0.0).size == (W, H), "gambar lanskap dipotong ke ukuran video")
check(backdrop2d.load_still("tidak_ada.png", W, H) is None, "berkas tidak ada -> None")

# letterbox lewat base_post: bar hitam tetap hitam (dipasang SETELAH redup), papan tetap di atasnya
import storyvid.renderer as renderer  # noqa: E402
lb = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0.8, base_image=photo,
                              base_post=lambda im: renderer.apply_letterbox(im, 0.1))
check(lb.title_frame(0.2).getpixel((W // 2, 3)) == (0, 0, 0) and lb.frame(6.0).getpixel((W // 2, H - 2)) == (0, 0, 0),
      "base_post (letterbox): bar tetap hitam meski latar diredupkan")
bp = backdrop2d.BackdropBoard(spec, W, H, starts, base_t=1.0, dim=0, base_image=photo, base_post=lambda im: 1 / 0)
check(bp.frame(0.0).getpixel(corner) == (200, 40, 40), "base_post gagal: dasar tampil apa adanya")

# ---------------------------------------------------------------- terhubung ke SceneRender (renderer)
import shutil, tempfile  # noqa: E402
from storyvid import assets  # noqa: E402

root = tempfile.mkdtemp(prefix="bdtest_")
try:
    os.makedirs(os.path.join(root, "assets", "bg"))
    grad = Image.linear_gradient("L").resize((320, 180)).rotate(90, expand=True).convert("RGB")      # gradasi agar zoom terlihat
    grad.save(os.path.join(root, "assets", "bg", "bgtest.png"))
    FPS, RW, RH = 10, 180, 320
    scene = {"text": "Kalimat satu. Kalimat dua.", "bg": "bgtest", "bg_source": "2d", "_backdrop": True, "scene2d": spec,
             "bg2d_dim": 0.5, "title": "", "effects": {"kenburns": "zoom_in", "kb_amount": 0.2, "letterbox": 0.1}}
    td = assets.scene_title_dur(scene)
    words = [{"text": w, "start": td + k * 0.5, "end": td + k * 0.5 + 0.4} for k, w in enumerate(["Kalimat", "satu.", "Kalimat", "dua."])]
    nfr = int(round((td + 4.0) * FPS))
    sr = renderer.SceneRender(root, RW, RH, FPS, scene, words, [0.0] * nfr, nfr)
    check(sr._bk and isinstance(sr.scene2d, backdrop2d.BackdropBoard) and sr.bg_kind == "image", "SceneRender: backdrop aktif, jenis bg asli (image)")
    f_a, f_b = sr.frame(int(td * FPS) + 1), sr.frame(nfr - 1)
    check(f_a.size == (RW, RH) and f_b.size == (RW, RH), "SceneRender: frame konten ukuran benar")
    check(sr.frame(0).size == (RW, RH), "SceneRender: frame kartu judul ukuran benar")
    b_a, b_b = sr._backdrop_base(td + 0.1), sr._backdrop_base(td + 3.9)
    check(b_a.tobytes() != b_b.tobytes(), "Ken Burns bergerak pada lapisan dasar (awal != akhir)")
    check(sr._backdrop_post(b_a.copy()).getpixel((RW // 2, 2)) == (0, 0, 0), "letterbox hanya pada lapisan dasar")
    check(sr.cine["letterbox"] == 0 and sr.cine["kenburns"] == "none", "hasil gabungan tanpa Ken Burns / letterbox (teks papan aman)")
    sc2 = dict(scene, _backdrop=False)
    check(not isinstance(renderer.SceneRender(root, RW, RH, FPS, sc2, words, [0.0] * nfr, nfr).scene2d, backdrop2d.BackdropBoard),
          "tanpa penanda _backdrop: papan biasa (tidak berubah)")

    # main._apply_bg_backdrop
    import main as mainmod
    mainmod.PROJ = root
    ok = dict(bg_mix="backdrop", bg_source="file", bg="bgtest", text="a. b.")
    r1 = mainmod._apply_bg_backdrop(ok, 1)
    check(r1 and ok["_backdrop"] and ok["bg_source"] == "2d", "_apply_bg_backdrop: bg ada -> backdrop, sumber jadi 2d")
    for label, sc_ in (("bg_mix off", dict(ok, bg_mix="off", bg_source="file")),
                       ("bg tidak ada", dict(ok, bg="tidak-ada", bg_source="file")),
                       ("gaya story", dict(ok, bg2d_style="story", bg_source="file")),
                       ("sumber 2d", dict(ok, bg_source="2d"))):
        sc_.pop("_backdrop", None)
        check(not mainmod._apply_bg_backdrop(sc_, 1) and not sc_.get("_backdrop"), f"_apply_bg_backdrop dilewati: {label}")
finally:
    shutil.rmtree(root, ignore_errors=True)

# ---------------------------------------------------------------- video & kumpulan frame sebagai dasar (tanpa ffmpeg)
root = tempfile.mkdtemp(prefix="bdvid_")
try:
    FPS, RW, RH = 10, 180, 320
    os.makedirs(os.path.join(root, "assets", "bg"))
    with open(os.path.join(root, "assets", "bg", "bgvid.mp4"), "wb") as fh:      # penanda saja: frame sudah ada di cache (tanpa ffmpeg)
        fh.write(b"x")
    cdir = os.path.join(root, "assets", "cache_bg_video", f"bgvid_fps{FPS}")
    os.makedirs(cdir)
    for k in range(20):                                                          # klip 2 detik, warna berubah tiap frame
        ImageOps.colorize(Image.linear_gradient("L").resize((RW, RH)), (10 + k * 12, 20, 30), (255 - k * 8, 200, 60 + k * 8)).save(
            os.path.join(cdir, f"frame_{k + 1:04d}.jpg"), quality=95)      # gradasi (bukan warna polos) agar zoom terlihat
    scene = {"text": "Kalimat satu. Kalimat dua.", "bg": "bgvid", "bg_source": "2d", "_backdrop": True, "scene2d": spec,
             "bg2d_dim": 0.0, "title": "", "video_end": "hold", "effects": {"kenburns": "zoom_in", "kb_amount": 0.2}}
    td = assets.scene_title_dur(scene)
    words = [{"text": w, "start": td + k * 0.9, "end": td + k * 0.9 + 0.8} for k, w in enumerate(["Kalimat", "satu.", "Kalimat", "dua."])]
    nfr = int(round((td + 4.0) * FPS))
    sr = renderer.SceneRender(root, RW, RH, FPS, scene, words, [0.0] * nfr, nfr)
    check(sr._bk and sr.bg_kind == "video" and len(sr.bg_frames) == 20, "video: backdrop aktif, 20 frame terbaca, bg_frames tidak dikosongkan")
    check(sr._bk_cine["kenburns"] == "zoom_in", "video: Ken Burns tetap boleh (aturan lama 'video = tanpa Ken Burns' tidak berlaku)")
    check(sr.cine["kenburns"] == "none", "video: hasil gabungan tetap tanpa Ken Burns")
    v_a, v_b = sr._backdrop_base(td + 0.1), sr._backdrop_base(td + 1.5)
    check(v_a.tobytes() != v_b.tobytes(), "video: dasar berganti mengikuti waktu")
    check(sr.vid_hold is not None and abs(sr.vid_hold - (td + 2.0)) < 0.11, "video lebih pendek dari narasi: frame terakhir ditahan setelah klip selesai")
    sh = renderer.SceneRender(root, RW, RH, FPS, dict(scene, effects={}), words, [0.0] * nfr, nfr)      # tanpa Ken Burns: hanya tahan-frame yang menggerakkan dasar
    h_a, h_b = sh._backdrop_base(sh.vid_hold + 0.5), sh._backdrop_base(sh.vid_hold + 1.5)
    check(h_a.tobytes() != h_b.tobytes(), "tahan-frame: zoom pelan hanya pada dasar")
    f_v = sr.frame(int(round((td + 1.0) * FPS)))
    check(f_v.size == (RW, RH) and f_v.mode == "RGB", "video: frame gabungan RGB ukuran benar")
    # mode kumpulan frame (folder assets/bg/<nama>/bg_0.png ...)
    fdir = os.path.join(root, "assets", "bg", "bgfr")
    os.makedirs(fdir)
    for k in range(3):
        Image.new("RGB", (RW, RH), (40 + k * 80, 30, 30)).save(os.path.join(fdir, f"bg_{k}.png"))
    sf = renderer.SceneRender(root, RW, RH, FPS, dict(scene, bg="bgfr", video_end="loop", effects={}), words, [0.0] * nfr, nfr)
    check(sf._bk and sf.bg_kind == "frames" and len(sf.bg_frames) == 3, "frames: backdrop aktif, 3 frame")
    check(sf._backdrop_base(td + 0.1).tobytes() != sf._backdrop_base(td + 1.0).tobytes(), "frames: dasar ganti frame mengikuti waktu / kalimat")
finally:
    shutil.rmtree(root, ignore_errors=True)

# ---------------------------------------------------------------- app.py: parameter backend
try:
    import app as app_mod
    check(app_mod._clean_video_settings({"bg_mix": "backdrop", "bg2d_dim": 0.3}).get("bg_mix") == "backdrop", "settings: bg_mix=backdrop tersimpan")
    check(app_mod._clean_video_settings({"bg2d_dim": 0.3}).get("bg2d_dim") == 0.3, "settings: bg2d_dim tersimpan")
    check("bg2d_dim" not in app_mod._clean_video_settings({"bg2d_dim": 5}) or app_mod._clean_video_settings({"bg2d_dim": 5})["bg2d_dim"] <= 0.85,
          "settings: bg2d_dim dibatasi <= 0.85")
    with app_mod.app.test_request_context(headers={"X-Project": "default"}):
        pd = app_mod._pd()
        p = app_mod._params_from({"bg_mix": "backdrop", "bg2d_dim": 0.6, "scenes": []}, pd, "", [{"text": "x"}], "360x640")
        check(p["bg_mix"] == "backdrop" and abs(p["bg2d_dim"] - 0.6) < 1e-9, "_params_from: bg_mix dan bg2d_dim terbaca")
        cmd = app_mod._build_cmd(p, "s.json", "o.mp4", [])
        check(cmd[cmd.index("--bg-mix") + 1] == "backdrop", "_build_cmd meneruskan --bg-mix backdrop")
    # video diganti dengan nama sama: cache frame lama (semua fps) harus terhapus
    tp = app_mod.ProjectDirs("zz_uji_purge").ensure()
    try:
        cdir = tp.assets / "cache_bg_video"
        for sub in ("klip", "klip_fps10", "klip2"):
            (cdir / sub).mkdir(parents=True, exist_ok=True)
        with app_mod.app.test_request_context(headers={"X-Project": "zz_uji_purge"}):
            app_mod._purge_video_cache(tp.bg / "klip.mp4")
        check(sorted(d.name for d in cdir.iterdir()) == ["klip2"], "ganti video: cache frame lama terhapus, video lain tetap")
    finally:
        app_mod.shutil.rmtree(tp.root, ignore_errors=True)
except Exception as e:      # noqa: BLE001
    check(False, f"uji app: {type(e).__name__}: {e}")

print("\nSEMUA LOLOS" if not fails else f"\n{len(fails)} GAGAL")
sys.exit(1 if fails else 0)
