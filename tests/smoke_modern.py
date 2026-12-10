import os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
sys.path.insert(0, ROOT)
from storyvid import board2d as b

fails = []


def check(ok, msg):
    print(("OK   " if ok else "GAGAL"), msg)
    if not ok:
        fails.append(msg)


spec = {'theme': 'modern', 'elements': [
    {'type': 'title', 'text': 'Cara Pakai Aplikasi', 'sentence': 0},
    {'type': 'frame', 'kind': 'phone', 'id': 'hp', 'sentence': 1},
    {'type': 'box', 'text': 'Buka aplikasi', 'in': 'hp', 'sentence': 1},
    {'type': 'box', 'text': 'Pilih menu', 'in': 'hp', 'sentence': 2},
    {'type': 'step', 'sentence': 1}, {'type': 'step', 'sentence': 2, 'target': 'Pilih menu'},
    {'type': 'list', 'items': ['a', 'b', 'c'], 'sentence': 3},
    {'type': 'table', 'cols': ['A', 'B'], 'rows': [['1', '2']], 'sentence': 3}]}
W, H = 540, 960
out = os.path.join(ROOT, 'cache')
os.makedirs(out, exist_ok=True)


def inside(a, r, tol=2):
    return a[0] >= r[0] - tol and a[1] >= r[1] - tol and a[2] <= r[2] + tol and a[3] <= r[3] + tol


cases = (('biasa', {}, 'phone'), ('slide', {'slide': True, 'steps': 'on', 'frame': 'window'}, 'window'))
for i, (name, fx, kind) in enumerate(cases):
    bd = b.Board2D(spec, W, H, [0, 2, 4, 6], fx=fx)
    bd.fit_title_timeline(2)
    by = {}
    for it in bd.items:
        by.setdefault(it['type'], []).append(it)
    check(all(k in by for k in ('title', 'frame', 'box', 'step', 'list', 'table')), name + ': semua jenis elemen ada')
    fr = by.get('frame', [{}])[0]
    check(fr.get('kind') == kind, name + ': bentuk wadah ' + kind)
    kids = [it for it in by.get('box', []) if it.get('_in') is fr]
    check(len(kids) == 2 and all(inside(k['rect'], fr['rect']) for k in kids), name + ': 2 kotak berada di dalam wadah')
    check(len(by.get('step', [])) == 2, name + ': 2 badge langkah (tidak digandakan)')
    check(all(inside(it['rect'], (0, 0, W, H)) for it in bd.items if it.get('rect') and it['type'] != 'arrow'),
          name + ': tidak ada elemen keluar layar')
    shots = []
    for t in (0.5, 3, 5, 7):
        im = bd.frame(t)
        check(im.size == (W, H), '%s: ukuran frame t=%s' % (name, t))
        im = im.convert('RGB')
        im.save(os.path.join(out, 'smoke_modern_%d_%s.png' % (i, t)))
        shots.append(im.tobytes())
    check(len(set(shots)) == len(shots), name + ': tampilan berubah mengikuti waktu')

import app as app_mod
got = app_mod._clean_video_settings({'bg2d_board_theme': 'modern', 'bg2d_frame': 'window', 'bg2d_steps': 'on'})
check((got.get('bg2d_board_theme'), got.get('bg2d_frame'), got.get('bg2d_steps')) == ('modern', 'window', 'on'), 'app: setelan modern, wadah, langkah tersimpan')
off = b.Board2D(spec, W, H, [0, 2, 4, 6], fx={'frame': 'off', 'steps': 'off'})
check(not any(it['type'] in ('frame', 'step') for it in off.items), 'wadah dan langkah bisa dimatikan')

print("\nSEMUA LOLOS" if not fails else "\n%d GAGAL" % len(fails))
sys.exit(1 if fails else 0)
