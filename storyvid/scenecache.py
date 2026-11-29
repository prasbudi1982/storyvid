"""Cache frame per scene (lossless).

Frame mentah sebuah scene (SceneRender.frames(), SEBELUM transisi antarscene) disimpan sebagai video FFV1
lossless di <projek>/cache/scenes/scene_<kunci>.mkv. Render penuh membaca file itu, bukan menggambar ulang.

Kunci cache = hash dari SEMUA yang memengaruhi gambar scene: isi scene, timing kata, envelope suara, jumlah
frame, ukuran/fps, gaya global, argumen render yang relevan, daftar file aset (nama+ukuran+waktu ubah) dan isi
kode program. Ubah satu hal saja -> kunci berbeda -> scene digambar ulang (tidak pernah memakai gambar basi).
"""
import glob
import hashlib
import json
import os
import subprocess

_HERE = os.path.dirname(os.path.abspath(__file__))

# Argumen CLI yang terbukti tidak memengaruhi gambar scene (audio, intro/hook/recap, kunci API, mode kerja).
_SKIP_PREFIX = ("intro", "hook", "title_images", "title_duration", "title_bg", "recap", "open_", "bgm", "sfx", "typing", "cold_open", "out",
                "only_scene", "cache_scenes", "scene_cache", "preview_times", "dummy_tts", "project_root")


def _tree_sig(path, skip_dirs=("cache_bg_video", "cache_chain")):
    out = []
    if not os.path.isdir(path):
        return out
    for dp, dns, fns in os.walk(path):
        dns[:] = sorted(d for d in dns if d not in skip_dirs)
        for fn in sorted(fns):
            fp = os.path.join(dp, fn)
            try:
                st = os.stat(fp)
            except OSError:
                continue
            out.append((os.path.relpath(fp, path), st.st_size, st.st_mtime_ns))
    return out


_code_sig_memo = None


def code_signature():
    """Hash isi main.py + storyvid/*.py: kode berubah -> semua cache lama tidak dipakai lagi."""
    global _code_sig_memo
    if _code_sig_memo is None:
        h = hashlib.sha256()
        files = sorted(glob.glob(os.path.join(_HERE, "*.py"))) + [os.path.join(_HERE, os.pardir, "main.py")]
        for f in files:
            try:
                with open(f, "rb") as fh:
                    h.update(os.path.basename(f).encode())
                    h.update(fh.read())
            except OSError:
                pass
        _code_sig_memo = h.hexdigest()
    return _code_sig_memo


def _args_for_key(a):
    d = {}
    for k, v in sorted(vars(a).items()):
        kl = k.lower()
        if "key" in kl or "token" in kl or kl.startswith(_SKIP_PREFIX):
            continue
        d[k] = v
    return d


def scene_key(s, args, root, code_root):
    """Kunci hex untuk sebuah SceneRender, atau None bila ada bagian yang tak bisa dipastikan (-> tanpa cache)."""
    try:
        env = list(getattr(s, "env", None) or [])
        parts = {
            "code": code_signature(),
            "wh_fps_n": [s.W, s.H, float(s.fps), int(s.n)],
            "scene": getattr(s, "scene", None),
            "words": getattr(s, "words", None),
            "env": hashlib.sha256(",".join("%.4f" % float(x) for x in env).encode()).hexdigest(),
            "styles": getattr(s, "_cache_styles", None),
            "args": _args_for_key(args),
            "assets_bg": _tree_sig(os.path.join(root, "assets", "bg")),
            "fonts": [_tree_sig(os.path.join(root, "assets", "fonts")),
                      _tree_sig(os.path.join(code_root, "assets", "fonts"))],
        }
        if parts["styles"] is None:
            return None
        blob = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:24]
    except Exception:   # noqa: BLE001  (kunci tak pasti -> jangan cache)
        return None


def cache_dir(root):
    d = os.path.join(root, "cache", "scenes")
    os.makedirs(d, exist_ok=True)
    return d


def cache_path(root, key):
    return os.path.join(cache_dir(root), f"scene_{key}.mkv")


def _read(path, W, H, n):
    """Baca frame RGB mentah dari cache; berhenti rapi bila file rusak/tak lengkap (dicek jumlahnya)."""
    fsize = W * H * 3
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=fsize * 2)
    try:
        for _ in range(n):
            data = p.stdout.read(fsize)
            if len(data) < fsize:
                raise RuntimeError("cache scene tidak lengkap")
            yield data
    finally:
        try:
            p.stdout.close()
        except Exception:   # noqa: BLE001
            pass
        p.kill()
        p.wait()


def is_valid(path, W, H, n):
    """Cache dianggap sah bila file ada dan jumlah frame-nya persis n."""
    if not os.path.isfile(path):
        return False
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                            "-show_entries", "stream=nb_read_frames,width,height", "-of", "json", path],
                           capture_output=True, text=True, timeout=120)
        st = json.loads(r.stdout)["streams"][0]
        return int(st["nb_read_frames"]) == n and int(st["width"]) == W and int(st["height"]) == H
    except Exception:   # noqa: BLE001
        return False


def frames_cached(s, key, root, log=print):
    """Generator frame (bytes RGB) scene s: dari cache bila ada & sah, kalau tidak digambar lalu disimpan."""
    W, H, n = s.W, s.H, int(s.n)
    path = cache_path(root, key) if key else None
    if path and os.path.isfile(path):
        if is_valid(path, W, H, n):
            touch(path)
            log(f"[cache] scene dipakai dari cache ({n} frame)")
            yield from _read(path, W, H, n)
            return
        try:
            os.remove(path)
        except OSError:
            pass
    if not path:
        yield from s.frames()
        return
    tmp = path + ".part.mkv"
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", f"{float(s.fps):g}", "-i", "-", "-an", "-c:v", "ffv1", "-level", "3", "-g", "1",
         "-pix_fmt", "bgr0", tmp],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    ok = True
    count = 0
    try:
        for data in s.frames():
            if ok:
                try:
                    enc.stdin.write(data)
                except (BrokenPipeError, OSError):
                    ok = False      # gagal menulis cache: render tetap lanjut tanpa cache
            count += 1
            yield data
    finally:
        try:
            enc.stdin.close()
        except Exception:   # noqa: BLE001
            pass
        enc.wait()
        if ok and enc.returncode == 0 and count == n:
            os.replace(tmp, path)
        else:
            try:
                os.remove(tmp)
            except OSError:
                pass


def prune(root, max_mb=3000, log=print):
    """Batasi total cache scene: hapus yang paling lama tak dipakai bila melebihi max_mb."""
    d = cache_dir(root)
    files = []
    for f in os.listdir(d):
        fp = os.path.join(d, f)
        if f.endswith(".part.mkv"):
            try:
                os.remove(fp)
            except OSError:
                pass
        elif f.startswith("scene_") and f.endswith(".mkv"):
            st = os.stat(fp)
            files.append((st.st_mtime, st.st_size, fp))
    total = sum(x[1] for x in files)
    limit = max_mb * 1024 * 1024
    for _mt, sz, fp in sorted(files):
        if total <= limit:
            break
        try:
            os.remove(fp)
            total -= sz
            log(f"[cache] hapus cache scene lama {os.path.basename(fp)}")
        except OSError:
            pass


def touch(path):
    try:
        os.utime(path, None)
    except OSError:
        pass
