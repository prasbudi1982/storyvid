"""Uji kolase objek (tanpa jaringan, tanpa AI): cutout, render CollageBoard dengan PNG buatan, endpoint Flask.

Jalankan dari root proyek:  python tests/test_kolase.py
Membuat projek sementara `tkolase_tmp` di projects/ dan menghapusnya di akhir."""
import io
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from storyvid import collage, cutout  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "GAGAL ") + msg, flush=True)
    if not cond:
        FAILS.append(msg)


def png_bytes(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    b.seek(0)
    return b


def obj_rgba(color, shape="circle", size=300):
    """Objek buatan: bentuk berwarna di kanvas RGBA transparan."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = (size // 6, size // 6, size - size // 6, size - size // 6)
    if shape == "circle":
        d.ellipse(box, fill=color + (255,))
    else:
        d.rectangle(box, fill=color + (255,))
    return im


def obj_on_white(color, size=300):
    """Objek berlatar putih polos, dengan lubang putih di dalamnya (harus tetap utuh)."""
    im = Image.new("RGB", (size, size), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse((40, 40, size - 40, size - 40), fill=color)
    d.ellipse((size // 2 - 20, size // 2 - 20, size // 2 + 20, size // 2 + 20), fill=(255, 255, 255))
    return im


# ---------------------------------------------------------------- 1. cutout
def test_cutout():
    print("== cutout")
    im = obj_on_white((200, 40, 40))
    check(not cutout.has_alpha(im), "gambar RGB berlatar putih: belum punya alpha")
    out = cutout.cutout(im)
    a = np.asarray(out.getchannel("A"))
    check(out.mode == "RGBA", "hasil RGBA")
    check(a[0, 0] == 0 and a[-1, -1] == 0 and a[0, -1] == 0 and a[-1, 0] == 0, "keempat sudut transparan")
    check(a[60, 150] == 255, "badan objek tetap buram")
    check(a[150, 150] == 255, "lubang putih di dalam objek tetap utuh (tidak ikut dibuang)")
    check(0.45 < float((a == 0).mean()) < 0.70, "porsi latar yang dibuang masuk akal (~58%)")

    tr = obj_rgba((30, 120, 200))
    check(cutout.has_alpha(tr), "PNG transparan terdeteksi punya alpha")
    kept = cutout.ensure_alpha(tr)
    check(np.array_equal(np.asarray(kept), np.asarray(tr)), "PNG transparan dipakai apa adanya")

    rng = np.random.default_rng(1)
    noise = Image.fromarray(rng.integers(0, 255, (200, 200, 3), dtype=np.uint8), "RGB")
    nout = cutout.cutout(noise)
    check(int(np.asarray(nout.getchannel("A")).min()) == 255, "gambar tanpa latar polos tidak dipotong")

    solid = Image.new("RGB", (200, 200), (255, 255, 255))
    sout = cutout.cutout(solid)
    check(int(np.asarray(sout.getchannel("A")).min()) == 255, "gambar putih polos penuh (tanpa objek) tidak dipotong")


# ---------------------------------------------------------------- 2. render
def test_render():
    print("== render CollageBoard")
    root = tempfile.mkdtemp(prefix="kolase_")
    try:
        bg = os.path.join(root, "assets", "bg")
        os.makedirs(bg)
        obj_rgba((220, 60, 60), "circle").save(os.path.join(bg, "obj_scene_1_1.png"))
        obj_rgba((60, 160, 90), "rect").save(os.path.join(bg, "obj_scene_1_2.png"))
        obj_rgba((60, 90, 220), "circle").save(os.path.join(bg, "obj_scene_1_3.png"))
        found = collage.find_objects(root, 1)
        check([n for n, _ in found] == ["obj_scene_1_1", "obj_scene_1_2", "obj_scene_1_3"], "find_objects urut 1..3")
        check(not collage.find_objects(root, 2), "scene tanpa aset -> kosong")

        spec = collage.normalize_spec({"objects": [
            {"name": "obj_scene_1_1", "sentence": 0, "word": "laptop", "pos": "center", "size": "large", "enter": "pop", "motion": "float"},
            {"name": "obj_scene_1_2", "sentence": 1, "word": "kopi", "pos": "kiri atas", "enter": "drop"},
            {"name": "obj_scene_1_3", "sentence": 1, "pos": "right-top", "enter": "slide_right", "exit": "scene"},
            {"name": "obj_scene_1_9", "sentence": 5},      # aset tidak ada + kalimat di luar rentang
        ]}, 2)
        check(len(spec["objects"]) == 4 and spec["objects"][3]["sentence"] == 1, "normalize_spec: kalimat dijepit ke rentang")
        check(spec["objects"][1]["pos"] == "left-top", "alias 'kiri atas' -> left-top")
        spec = collage.attach_paths(spec, root)
        check([o["name"] for o in spec["objects"]] == ["obj_scene_1_1", "obj_scene_1_2", "obj_scene_1_3"], "attach_paths membuang aset yang tidak ada")
        spec = collage.apply_options(spec, {"enter": "", "motion": "wobble", "bg": "color", "color": "#223344"}, root, 1, manual=True)
        check(spec["bg_mode"] == "color" and spec["bg_color"] == "#223344", "apply_options: latar warna")

        W, H = 540, 960
        words = [{"text": "Pagi", "start": 0.2, "end": 0.5}, {"text": "laptop", "start": 1.0, "end": 1.5},
                 {"text": "Lalu", "start": 3.0, "end": 3.3}, {"text": "kopi", "start": 3.6, "end": 4.0}, {"text": "jam", "start": 4.4, "end": 4.8}]
        board = collage.CollageBoard(spec, W, H, [0.0, 3.0], base_t=0.0, palette="paper", words=words, ranges=[(0, 1), (2, 4)])
        t0s = [o["t0"] for o in board.objs]
        check(abs(t0s[0] - 0.92) < 0.01, "objek 1 muncul tepat sebelum kata pemicu 'laptop' (1.0 dtk)")
        check(abs(t0s[1] - 3.52) < 0.01, "objek 2 muncul tepat sebelum kata pemicu 'kopi' (3.6 dtk)")
        check(t0s[2] >= 3.0, "objek 3 (tanpa kata pemicu) muncul di dalam kalimatnya")
        base = np.asarray(board.title_frame()).astype(int)
        f0 = board.frame(0.05)
        check(f0.size == (W, H) and f0.mode == "RGB", "frame ukuran + mode benar")
        check(np.abs(np.asarray(f0).astype(int) - base).sum() == 0, "t=0.05: belum ada objek (hanya kertas)")
        f1 = np.asarray(board.frame(2.0)).astype(int)
        check(np.abs(np.asarray(board.frame(0.5)).astype(int) - base).sum() == 0, "t=0.5: objek belum muncul sebelum kata pemicunya")
        diff1 = np.abs(f1 - base).sum(axis=2) > 30
        check(diff1.any(), "t=2.0: objek pertama sudah tampil")
        ys, xs = np.where(diff1)
        check(ys.max() < 0.70 * H, "objek tidak turun ke zona teks narasi (sepertiga bawah)")
        f2 = np.asarray(board.frame(5.5)).astype(int)
        diff2 = np.abs(f2 - base).sum(axis=2) > 30
        check(diff2.sum() > 0 and (diff2 != diff1).any(), "t=5.5: objek kalimat kedua tampil (objek kalimat pertama sudah pergi)")
        # objek exit=scene tetap sampai akhir, exit=sentence (kalimat terakhir) boleh tetap juga; frame jauh di depan tetap valid
        check(board.frame(30.0).size == (W, H), "t=30: frame tetap valid")

        # semua gaya masuk + gerak jalan tanpa error
        for en in collage.ENTERS + collage.CV_ENTERS + ("none",):
            s2 = collage.normalize_spec({"objects": [{"name": "obj_scene_1_1", "sentence": 0, "enter": en, "motion": "pulse"}]}, 1)
            s2 = collage.attach_paths(s2, root)
            b2 = collage.CollageBoard(s2, 270, 480, [0.0], palette="chalk")
            for t in (0.0, 0.2, 0.4, 1.5):
                b2.frame(t)
        check(True, f"{len(collage.ENTERS) + len(collage.CV_ENTERS) + 1} gaya masuk x 4 waktu tanpa error")

        # latar gambar + tampilan film
        Image.new("RGB", (400, 700), (240, 200, 120)).save(os.path.join(bg, "bg_scene_1.png"))
        s3 = collage.apply_options(collage.attach_paths(collage.normalize_spec({"objects": [{"name": "obj_scene_1_1", "sentence": 0}]}, 1), root),
                                   {"bg": "image"}, root, 1)
        check(s3["bg_mode"] == "image" and s3["bg_path"].endswith("bg_scene_1.png"), "latar gambar mengambil bg_scene_<n>")
        b3 = collage.CollageBoard(s3, 270, 480, [0.0], palette="paper", fx={"post": "film"})
        check(b3.frame(1.0).size == (270, 480), "latar gambar + post film: frame valid")
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------- 3. endpoint
def test_endpoints():
    print("== endpoint Flask")
    import app as appmod
    name = "tkolase_tmp"
    target = appmod.PROJECTS / name
    if target.exists():
        shutil.rmtree(target)
    c = appmod.app.test_client()
    H = {"X-Project": name}
    orig_ai = collage.ai_plan
    collage.ai_plan = lambda *a, **k: None          # tanpa jaringan: paksa cadangan sebar rata
    try:
        r = c.post("/api/projects", json={"name": name})
        check(r.status_code == 200, "buat projek sementara")

        # unggah objek: PNG transparan, JPG berlatar putih (harus dipotong), dan gambar biasa (bukan objek, tetap RGB)
        r = c.post("/api/upload", headers=H, data={"type": "bg", "name": "obj_scene_1_1", "file": (png_bytes(obj_rgba((220, 60, 60))), "a.png")},
                   content_type="multipart/form-data")
        check(r.status_code == 200 and r.get_json().get("ok"), "upload obj_scene_1_1 (PNG transparan)")
        r = c.post("/api/upload", headers=H, data={"type": "bg", "name": "obj_scene_1_2", "file": (png_bytes(obj_on_white((40, 120, 200))), "b.png")},
                   content_type="multipart/form-data")
        check(r.status_code == 200 and r.get_json().get("ok"), "upload obj_scene_1_2 (berlatar putih)")
        r = c.post("/api/upload", headers=H, data={"type": "bg", "name": "foto_biasa", "file": (png_bytes(obj_on_white((40, 120, 200))), "c.png")},
                   content_type="multipart/form-data")
        check(r.status_code == 200, "upload gambar biasa")

        d1 = Image.open(target / "assets" / "bg" / "obj_scene_1_1.png")
        d2 = Image.open(target / "assets" / "bg" / "obj_scene_1_2.png")
        d3 = Image.open(target / "assets" / "bg" / "foto_biasa.png")
        check(d1.mode == "RGBA" and np.asarray(d1.getchannel("A"))[0, 0] == 0, "objek transparan: alpha dipertahankan")
        check(d2.mode == "RGBA" and np.asarray(d2.getchannel("A"))[0, 0] == 0, "objek berlatar putih: latar dipotong otomatis")
        check(d3.mode == "RGB", "gambar non-objek tetap RGB (tidak dipotong)")

        text = "Pagi hari kamu membuka laptop. Lalu kopi menemani kerja."
        r = c.post("/api/collage-assets", headers=H, json={"scene": 1, "text": text})
        j = r.get_json()
        check(r.status_code == 200 and [o["name"] for o in j["objects"]] == ["obj_scene_1_1", "obj_scene_1_2"], "collage-assets: 2 objek urut")
        check(len(j["sentences"]) == 2, "collage-assets: 2 kalimat")
        r = c.post("/api/collage-assets", headers=H, json={"scene": 2, "text": text})
        check(r.get_json()["objects"] == [], "collage-assets: scene 2 tanpa aset")

        r = c.post("/api/collage-plan", headers=H, json={"scene": 1, "text": text})
        j = r.get_json()
        check(r.status_code == 200 and len(j["objects"]) == 2, "collage-plan: 2 objek (cadangan sebar rata)")
        check([o["sentence"] for o in j["objects"]] == [0, 1], "collage-plan: objek menyebar mengikuti kalimat")
        check("AI tidak tersedia" in j.get("note", ""), "collage-plan: catatan cadangan")
        check(all(k in j["objects"][0] for k in ("name", "sentence", "word", "pos", "size", "enter", "motion", "exit")), "collage-plan: field lengkap untuk UI")
        r = c.post("/api/collage-plan", headers=H, json={"scene": 1, "text": ""})
        check(r.status_code == 400, "collage-plan: teks kosong -> 400")
        r = c.post("/api/collage-plan", headers=H, json={"scene": 7, "text": text})
        check(r.status_code == 400, "collage-plan: tanpa aset -> 400")
        r = c.post("/api/collage-plan", headers=H, json={"scene": 1, "text": text, "names": ["obj_scene_1_2", "obj_scene_1_1"]})
        check([o["name"] for o in r.get_json()["objects"]] == ["obj_scene_1_2", "obj_scene_1_1"], "collage-plan: urutan names dihormati")

        # pengaturan global: dibersihkan
        co = appmod._clean_collage_opts({"enter": "bukan_efek", "motion": "float", "bg": "color", "color": "ABCDEF", "image": "../x/y.png"})
        check(co["enter"] == "" and co["motion"] == "float" and co["color"] == "#abcdef" and co["image"] == "y.png", "_clean_collage_opts membersihkan nilai")
        co = appmod._clean_collage_opts(None)
        check(co["bg"] == "paper", "_clean_collage_opts: bawaan latar kertas")

        # asersi thumbnail
        r = c.get("/api/asset/bg/obj_scene_1_1", headers=H)
        check(r.status_code == 200 and r.mimetype.startswith("image/"), "thumbnail objek dilayani")
    finally:
        collage.ai_plan = orig_ai
        c.delete(f"/api/projects/{name}")
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
    check(not target.exists(), "projek sementara dihapus")


if __name__ == "__main__":
    test_cutout()
    test_render()
    test_endpoints()
    print()
    if FAILS:
        print(f"{len(FAILS)} GAGAL:")
        for f in FAILS:
            print(" -", f)
        sys.exit(1)
    print("semua uji lulus")
