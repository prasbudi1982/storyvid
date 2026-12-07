"""Uji Cerita 2D (storyvid/story2d.py): python tests/test_cerita.py  (tanpa jaringan)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from storyvid import story2d as s  # noqa: E402

fails = []
def check(ok, msg):
    print(("OK   " if ok else "GAGAL"), msg)
    if not ok:
        fails.append(msg)

W, H = 270, 480
for st in s.SETTINGS:
    for tm in s.TIMES:
        spec = {"setting": st, "time": tm, "characters": [{"kind": k, "enter": 0, "pose": "walk"} for k in s.KINDS[:4]],
                "props": [{"kind": k, "sentence": 0} for k in s.PROPS], "fx": [{"kind": k, "sentence": 0} for k in s.FX]}
        b = s.StoryBoard(spec, W, H, [0.0, 3.0], base_t=0.0)
        for t in (0.2, 1.5, 4.0):
            im = b.frame(t)
            assert im.size == (W, H) and im.mode == "RGB"
check(True, "8 lokasi x 4 waktu x semua tokoh/properti/efek ter-render")

n = s.normalize_spec({"setting": "hutan", "time": "bulan merah", "characters": [{"kind": "hantu", "x": "kanan", "enter": 99}] * 9,
                      "props": [{"kind": "pintu", "sentence": -3}, {"kind": "bukan_properti"}], "fx": [{"kind": "petir", "sentence": 7}]}, 3)
check(n["setting"] == "forest" and n["time"] == "blood_moon", "alias Indonesia dikenali")
check(len(n["characters"]) == s.MAX_CHARS and n["characters"][0]["enter"] == 2, "jumlah tokoh dibatasi, kalimat dalam rentang")
check(len(n["props"]) == 1 and n["props"][0]["sentence"] == 0 and n["fx"][0]["kind"] == "flash", "properti/efek tak valid dibuang")

h = s.heuristic_spec(["Aku berjalan di kuburan saat hujan.", "Sosok tinggi hitam muncul.", "Aku berlari! Lampu padam."])
check(h["setting"] == "graveyard" and h["time"] == "storm", "kata kunci: lokasi + cuaca")
check({c["kind"] for c in h["characters"]} >= {"man", "tall"}, "kata kunci: tokoh")
check(any(f["kind"] == "blackout" for f in h["fx"]) and any(p["kind"] for p in h["props"]) is not None, "kata kunci: efek padam")

b = s.StoryBoard(h, W, H, [0.0, 2.0, 4.0], base_t=0.0)
check(b.title_frame(1.0).size == (W, H) and b.anim_areas([]) == [], "antarmuka renderer (title_frame, anim_areas)")
a, c = b.frame(0.3), b.frame(3.0)
check(a.tobytes() != c.tobytes(), "frame berubah menurut waktu")
# --- noir
for st in s.GENRE_SETTINGS["noir"]:
    for tm in s.GENRE_TIMES["noir"]:
        spec = {"genre": "noir", "setting": st, "time": tm,
                "characters": [{"kind": k, "enter": 0, "pose": "smoke"} for k in s.GENRE_KINDS["noir"][:4]],
                "props": [{"kind": k, "sentence": 0} for k in s.GENRE_PROPS["noir"]], "fx": [{"kind": k, "sentence": 0} for k in s.FX]}
        b = s.StoryBoard(spec, W, H, [0.0, 3.0], base_t=0.0)
        for t in (0.2, 1.5, 4.0):
            assert b.frame(t).size == (W, H)
check(True, "noir: 4 lokasi x 3 waktu x tokoh/properti/efek ter-render")
h = s.heuristic_spec(["Aku berdiri di gang sempit saat hujan, menyalakan rokok.", "Wanita misterius menunggu dekat mobil.", "Tiba-tiba terdengar tembakan!"], genre="noir")
check(h["genre"] == "noir" and h["setting"] == "alley" and h["time"] == "storm", "noir kata kunci: gang + hujan")
check([c["kind"] for c in h["characters"]][:2] == ["detective", "femme"], "noir kata kunci: detektif + femme")
check({"smoke", "car"} <= {p["kind"] for p in h["props"]}, "noir kata kunci: properti rokok + mobil")
o = s.apply_options({"genre": "", "setting": "", "time": "blood_moon"}, {"genre": "noir"})
check(o["genre"] == "noir" and o["setting"] == "street" and o["time"] == "night", "apply_options: default noir")
# --- fairy (dongeng / fabel)
for st in s.GENRE_SETTINGS["fairy"]:
    for tm in s.GENRE_TIMES["fairy"]:
        for kinds in (s.GENRE_KINDS["fairy"][:5], s.GENRE_KINDS["fairy"][5:]):
            spec = {"genre": "fairy", "setting": st, "time": tm,
                    "characters": [{"kind": k, "enter": 0, "pose": "walk"} for k in kinds[:4]],
                    "props": [{"kind": k, "sentence": 0} for k in s.GENRE_PROPS["fairy"]],
                    "fx": [{"kind": k, "sentence": 0} for k in s.GENRE_FX["fairy"]]}
            b = s.StoryBoard(spec, W, H, [0.0, 3.0], base_t=0.0)
            for t in (0.2, 1.5, 4.0):
                assert b.frame(t).size == (W, H)
check(True, "fairy: 4 lokasi x 4 waktu x semua tokoh/properti/efek ter-render")
n = s.normalize_spec({"genre": "fairy", "setting": "hutan", "time": "malam",
                      "characters": [{"kind": "ghost"}, {"kind": "kancil"}], "props": [{"kind": "tombstone"}, {"kind": "bird"}],
                      "fx": [{"kind": "blood"}, {"kind": "fireflies"}]}, 3)
check(n["genre"] == "fairy" and n["setting"] == "tale_forest" and n["time"] == "night", "fairy: alias lokasi + waktu")
check([c["kind"] for c in n["characters"]] == ["man", "kancil"] and [p["kind"] for p in n["props"]] == ["bird"]
      and [f["kind"] for f in n["fx"]] == ["fireflies"], "fairy: tokoh asing jadi man, properti / efek di luar genre dibuang")
h = s.heuristic_spec(["Kancil berjalan di hutan saat malam.", "Harimau mengaum di dekat sungai.", "Putri melihat kunang-kunang."], genre="fairy")
check(h["genre"] == "fairy" and h["time"] == "night", "fairy kata kunci: genre + waktu")
check({"kancil", "tiger", "princess"} <= {c["kind"] for c in h["characters"]}, "fairy kata kunci: tokoh hewan + putri")
check(any(f["kind"] == "fireflies" for f in h["fx"]), "fairy kata kunci: kunang-kunang")
o = s.apply_options({"genre": "", "setting": "", "time": "blood_moon"}, {"genre": "fairy"})
check(o["genre"] == "fairy" and o["setting"] == "tale_forest" and o["time"] in s.GENRE_TIMES["fairy"], "apply_options: default fairy")
# --- fantasy (petualangan / fantasi)
import time as _time  # noqa: E402
for st in s.GENRE_SETTINGS["fantasy"]:
    for tm in s.GENRE_TIMES["fantasy"]:
        for kinds in (s.GENRE_KINDS["fantasy"][:4], s.GENRE_KINDS["fantasy"][4:]):
            spec = {"genre": "fantasy", "setting": st, "time": tm,
                    "characters": [{"kind": k, "enter": 0, "pose": "cast"} for k in kinds],
                    "props": [{"kind": k, "sentence": 0} for k in s.GENRE_PROPS["fantasy"]],
                    "fx": [{"kind": k, "sentence": 0} for k in s.GENRE_FX["fantasy"]]}
            b = s.StoryBoard(spec, W, H, [0.0, 3.0], base_t=0.0)
            for t in (0.2, 1.5, 4.0):
                assert b.frame(t).size == (W, H)
check(True, "fantasy: 4 lokasi x 4 waktu x semua tokoh/properti/efek ter-render")
for k in s.GENRE_KINDS["fantasy"]:
    for pose in s.GENRE_POSES["fantasy"]:
        sp = s.StoryBoard({"genre": "fantasy", "setting": "mountain", "time": "day", "characters": [{"kind": k, "enter": 0, "pose": pose}]}, W, H, [0.0, 3.0], base_t=0.0)
        sp.frame(1.0)
        sp.frame(3.4)
check(True, "fantasy: setiap tokoh x setiap pose ter-render")
import numpy as _np  # noqa: E402
bw = s.BODY["dragon"]["H"]
hpx = int(s.CHAR_H["medium"] * 960 * bw * 0.25) * 4
al = _np.asarray(s._figure("dragon", "walk", 0.25, hpx, "right", "", 1, (255, 255, 255), (10, 10, 20))[0].getchannel("A"))
check(al[0, :].max() < 20 and al[:, 0].max() < 20 and al[:, -1].max() < 20, "fantasy: sprite naga (sayap, ekor, kepala) tidak terpotong")
n = s.normalize_spec({"genre": "fantasy", "setting": "hutan ajaib", "time": "malam",
                      "characters": [{"kind": "ghost"}, {"kind": "naga"}, {"kind": "penyihir"}], "props": [{"kind": "tombstone"}, {"kind": "kristal"}],
                      "fx": [{"kind": "blood"}, {"kind": "sihir"}]}, 3)
check(n["genre"] == "fantasy" and n["setting"] == "magic_forest" and n["time"] == "night", "fantasy: alias lokasi + waktu")
check([c["kind"] for c in n["characters"]] == ["man", "dragon", "wizard"] and [p["kind"] for p in n["props"]] == ["crystal"]
      and [f["kind"] for f in n["fx"]] == ["sparkle"], "fantasy: alias tokoh, properti / efek di luar genre dibuang")
h = s.heuristic_spec(["Penyihir muda mendaki gunung saat senja.", "Seekor naga mengaum, dan ia merapal mantra."], genre="fantasy")
check(h["genre"] == "fantasy" and h["setting"] == "mountain" and h["time"] == "dusk", "fantasy kata kunci: gunung + senja")
check({"wizard", "dragon"} <= {c["kind"] for c in h["characters"]}, "fantasy kata kunci: penyihir + naga")
check(any(f["kind"] == "sparkle" for f in h["fx"]) and any(a["pose"] == "cast" for c in h["characters"] for a in c.get("acts", [])), "fantasy kata kunci: mantra -> pose cast + sparkle")
o = s.apply_options({"genre": "", "setting": "castle", "time": "storm"}, {"genre": "fantasy"})
check(o["setting"] == "ruins" and o["time"] == "dusk", "apply_options: lokasi / waktu genre lain dipetakan ke fantasy")
o = s.apply_options({"genre": "horror", "setting": "mountain", "time": "night"}, {}, manual=True)
check(o["setting"] == "forest", "apply_options: lokasi fantasy tidak terbawa ke horor")
# ---- mode berwarna (hanya fairy / fantasy)
o = s.apply_options({"genre": "fairy", "setting": "meadow", "time": "day"}, {"look": "color"})
check(o["look"] == "color", "warna: fairy + look=color aktif")
o = s.apply_options({"genre": "horror", "setting": "forest", "time": "night"}, {"look": "color"})
check(o["look"] == "silhouette", "warna: horor tetap siluet")
check(s.normalize_spec({"genre": "noir", "look": "color"}, 1)["look"] == "silhouette", "warna: noir ditolak di normalize_spec")
check(s.normalize_spec({"genre": "fantasy", "look": "warna", "characters": [{"kind": "wizard", "color": "merah"}]}, 1)["characters"][0]["color"] == (196, 54, 60), "warna: nama warna tokoh -> RGB")
for g, kinds in (("fairy", s.GENRE_KINDS["fairy"]), ("fantasy", s.GENRE_KINDS["fantasy"])):
    for k in kinds:
        for pose in s.GENRE_POSES[g]:
            sp = s.StoryBoard({"genre": g, "look": "color", "setting": s.GENRE_SETTINGS[g][0], "time": "day",
                               "characters": [{"kind": k, "enter": 0, "pose": pose, "facing": "left"}]}, W, H, [0.0, 3.0], base_t=0.0)
            im1 = sp.frame(1.0)
            sp.frame(3.4)
    sl = s.StoryBoard({"genre": g, "look": "silhouette", "setting": s.GENRE_SETTINGS[g][0], "time": "day", "characters": [{"kind": "man", "enter": 0}]}, W, H, [0.0, 3.0], base_t=0.0)
    cl = s.StoryBoard({"genre": g, "look": "color", "setting": s.GENRE_SETTINGS[g][0], "time": "day", "characters": [{"kind": "man", "enter": 0}]}, W, H, [0.0, 3.0], base_t=0.0)
    check(_np.abs(_np.asarray(sl.frame(2.5), dtype=int) - _np.asarray(cl.frame(2.5), dtype=int)).sum() > 0, f"warna: {g} berbeda dari siluet")
check(True, "warna: fairy + fantasy, semua tokoh x pose ter-render")
bs = s.StoryBoard({"genre": "fairy", "look": "color", "setting": "meadow", "time": "day", "characters": [{"kind": "king", "enter": 0}],
                   "props": [{"kind": "bird", "sentence": 0}, {"kind": "bird", "sentence": 0, "x": 0.5}]}, W, H, [0.0, 3.0], base_t=0.0)
bs.frame(1.5)
check('"color"' in s._plan_prompt(["Raja berjubah merah."], genre="fairy") and '"color"' not in s._plan_prompt(["x"], genre="horror"), "warna: prompt AI memuat color hanya fairy / fantasy")
# ---- properti custom buatan AI (bentuk poligon)
_cup = [{"pts": [[0.1, 0.2], [0.9, 0.2], [0.8, 0.95], [0.2, 0.95]], "fill": "#d85a3c"},
        {"pts": [[0.9, 0.3], [1.0, 0.35], [1.0, 0.6], [0.9, 0.65]], "line": "#d85a3c", "lw": 0.06}]
nsp = s.normalize_spec({"genre": "fairy", "props": [{"kind": "custom", "name": "cangkir", "shapes": _cup, "sentence": 0},
                                                      {"kind": "custom", "name": "rusak", "shapes": [{"pts": [[1]]}], "sentence": 0}]}, 1)
check(len(nsp["props"]) == 1 and nsp["props"][0]["kind"] == "custom", "custom: bentuk valid dipertahankan, rusak dibuang")
for lk in ("color", "silhouette"):
    cb = s.StoryBoard({"genre": "fairy", "look": lk, "setting": "meadow", "time": "day", "characters": [{"kind": "man", "enter": 0}],
                       "props": [{"kind": "custom", "name": "cangkir", "shapes": _cup, "sentence": 0, "x": 0.8}]}, W, H, [0.0, 3.0], base_t=0.0)
    ca = _np.asarray(cb.frame(2.5), dtype=int)
    cb0 = s.StoryBoard({"genre": "fairy", "look": lk, "setting": "meadow", "time": "day", "characters": [{"kind": "man", "enter": 0}]}, W, H, [0.0, 3.0], base_t=0.0)
    check(_np.abs(ca - _np.asarray(cb0.frame(2.5), dtype=int)).sum() > 0, f"custom: objek AI tergambar ({lk})")
import tempfile as _tf, json as _js
from storyvid import story_gen as _sg
with _tf.TemporaryDirectory() as _td:       # hasil ter-cache -> tanpa jaringan
    _sents = ["Nelayan membawa cangkir."]
    import hashlib as _hl
    _ck = _hl.sha1(_js.dumps(["custom-v2", "fairy", _sents, []], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]
    _js.dump([{"kind": "custom", "name": "cangkir", "sentence": 0, "shapes": _cup, "x": 0.84, "size": "medium"}], open(f"{_td}/custom-{_ck}.json", "w"))
    _o = _sg.story_custom_props({"genre": "fairy", "props": []}, _sents, None, cache_dir=_td)
    check(len(_o["props"]) == 1 and _o["props"][0]["name"] == "cangkir", "custom: story_custom_props memakai cache")
    check(_sg.story_custom_props({"genre": "horror", "props": []}, _sents, None, cache_dir=_td)["props"] == [], "custom: horor tidak disentuh")
check("istana" in s.covered_words("fairy") and "portal" in s.covered_words("fantasy"), "custom: covered_words memuat kata bawaan")
# ---- posisi mengikuti cerita: dipegang tokoh (menempel di tangan, ikut bergerak)
_jar = [{"pts": [[0.2, 0.3], [0.8, 0.3], [0.9, 0.7], [0.7, 1.0], [0.3, 1.0], [0.1, 0.7]], "fill": "#ff00ff"},
        {"pts": [[0.3, 0.15], [0.7, 0.15], [0.7, 0.3], [0.3, 0.3]], "fill": "#00ffff"}]
_base = {"genre": "fantasy", "look": "color", "setting": "magic_forest", "time": "day",
         "characters": [{"id": "elera", "kind": "elf", "enter": 0, "x": 0.3, "enter_fx": "pop", "acts": [{"sentence": 0, "pose": "walk"}]}]}
hb = s.StoryBoard(dict(_base, props=[{"kind": "custom", "name": "guci tanah liat", "shapes": _jar, "sentence": 0, "place": "held", "holder": "elera", "rel_h": 0.22}]),
                  W, H, [0.0, 3.0], base_t=0.0)
check(hb.props[0]["place"] == "held" and hb.props[0]["holder"] == "elera", "held: place + holder terbaca")
st_a, st_b = hb._char_state(hb.chars[0], 1.0), hb._char_state(hb.chars[0], 2.6)
check(len(st_a["hands"]) == 2, "held: tangan tokoh terlacak")
def _mag(im, st):          # jumlah piksel magenta (warna guci) di sekitar tangan depan
    hx, hy = st["hands"][0]
    a_ = _np.asarray(im, dtype=int)[max(0, int(hy) - 90):int(hy) + 40, max(0, int(hx) - 70):int(hx) + 70]
    return int(((a_[..., 0] > 200) & (a_[..., 1] < 90) & (a_[..., 2] > 200)).sum())
check(_mag(hb.frame(1.0), st_a) > 30 and _mag(hb.frame(2.6), st_b) > 30, "held: guci menempel di tangan dan ikut bergerak")
check(abs(st_a["hands"][0][0] - st_b["hands"][0][0]) > 2, "held: tangan benar-benar berpindah saat tokoh berjalan")
hb2 = s.StoryBoard(dict(_base, props=[{"kind": "custom", "name": "guci", "shapes": _jar, "sentence": 0, "place": "held", "holder": "tidak-ada"}]), W, H, [0.0, 3.0], base_t=0.0)
hb2.frame(1.0)
for pl in ("beside", "high", "ground"):
    bb = s.StoryBoard(dict(_base, props=[{"kind": "custom", "name": "guci", "shapes": _jar, "sentence": 0, "place": pl, "holder": "elera"}]), W, H, [0.0, 3.0], base_t=0.0)
    bb.frame(1.0)
    bb.frame(2.6)
check(True, "held: holder tak dikenal + beside / high / ground ter-render")
check(s._canon("dipegang", s.PLACES, s._A_PLACE) == "held", "held: alias place")
import json, glob  # noqa: E402
for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "template_[6789]_cerita_*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    for sc in d["scenes"]:
        sp = s.normalize_spec(sc["scene2d"], 3)
        g = sc["scene2d"].get("genre") or d["pengaturan_video"]["story"]["genre"]
        check((sp["genre"] or "horror") == g and len(sp["characters"]) == len(sc["scene2d"]["characters"]), f"template {os.path.basename(f)}: scene2d valid")
print("\nSEMUA LULUS" if not fails else f"\n{len(fails)} GAGAL")
sys.exit(1 if fails else 0)
