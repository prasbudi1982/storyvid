"""vidchain: sambung beberapa klip video menjadi SATU video latar scene (mode multi klip).

Scene memakai `bg` (klip pertama) + `bg_clips` (klip berikutnya, urut). Hasilnya satu berkas mp4 di
assets/cache_chain/chain_<hash>.mp4; nama `chain_<hash>` lalu dipasang sebagai `bg` scene, sehingga seluruh alur video
yang sudah ada (ekstrak frame, tahan frame bila kurang dari narasi, kartu judul) bekerja tanpa perubahan.

Tiap klip: nama (string) atau dict {name, start, end, speed}. Semua klip disamakan ukuran (W x H, crop tengah),
FPS, dan disambung dengan crossfade (xfade_dur detik; 0 = potong langsung). Hasil di-cache menurut isi + parameter.
"""
import hashlib
import json
import os
import subprocess

from . import assets

MAX_CLIPS = 12
SPEED_MIN, SPEED_MAX = 0.5, 2.0


def _probe_duration(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path], capture_output=True, text=True, timeout=60)
        return max(0.0, float(r.stdout.strip()))
    except Exception:
        return 0.0


def has_audio(path):
    """True bila file video punya jalur audio."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                            "-of", "csv=p=0", path], capture_output=True, text=True, timeout=60)
        return bool(r.stdout.strip())
    except Exception:
        return False


def normalize_clips(root, names, extra=None):
    """names: daftar nama/dict klip (urut). Return list dict {name, path, start, dur, speed} untuk klip yang ada."""
    out = []
    for it in list(names or [])[:MAX_CLIPS]:
        spec = it if isinstance(it, dict) else {"name": it}
        name = str(spec.get("name") or "").strip()
        p = assets.find_bg_video(root, name) if name else None
        if not p:
            print(f"[chain] klip '{name}' tidak ditemukan, dilewati", flush=True)
            continue
        total = _probe_duration(p)
        try:
            start = max(0.0, float(spec.get("start") or 0.0))
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(spec.get("end") or 0.0)
        except (TypeError, ValueError):
            end = 0.0
        if end <= start or (total and end > total):
            end = total
        try:
            speed = min(SPEED_MAX, max(SPEED_MIN, float(spec.get("speed") or 1.0)))
        except (TypeError, ValueError):
            speed = 1.0
        if end - start < 0.3:
            print(f"[chain] klip '{name}' terlalu pendek setelah trim, dilewati", flush=True)
            continue
        out.append({"name": name, "path": p, "start": start, "dur": end - start, "speed": speed})
    return out


def build_chain(root, names, W, H, fps, xfade_dur=0.3, with_audio=False):
    """Sambung klip (with_audio: bawa audio asli klip, mode film; klip tanpa audio diisi hening). Return nama 'chain_<hash>' (siap jadi bg scene) atau None bila gagal / hanya <2 klip."""
    clips = normalize_clips(root, names)
    if len(clips) < 2:
        return None
    fps = float(fps or 24)
    # xfade tak boleh lebih dari separuh klip terpendek (setelah speed)
    shortest = min(c["dur"] / c["speed"] for c in clips)
    xf = max(0.0, min(float(xfade_dur or 0.0), shortest / 2.0 - 0.05))
    sig = []
    for c in clips:
        st = os.stat(c["path"])
        sig.append([c["path"], st.st_mtime_ns, st.st_size, round(c["start"], 3), round(c["dur"], 3), c["speed"]])
    key = hashlib.sha1(json.dumps([sig, int(W), int(H), fps, round(xf, 3), "v2", bool(with_audio)]).encode()).hexdigest()[:12]
    name = f"chain_{key}"
    outdir = os.path.join(root, "assets", "cache_chain")
    outp = os.path.join(outdir, name + ".mp4")
    if os.path.isfile(outp) and os.path.getsize(outp) > 0:
        return name
    os.makedirs(outdir, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    flt = []
    for i, c in enumerate(clips):
        cmd += ["-i", c["path"]]
        flt.append(f"[{i}:v]trim=start={c['start']:.3f}:duration={c['dur']:.3f},setpts=(PTS-STARTPTS)/{c['speed']:.4f},"
                   f"fps={fps:g},scale={int(W)}:{int(H)}:force_original_aspect_ratio=increase,crop={int(W)}:{int(H)},"
                   f"setsar=1,format=yuv420p[v{i}]")
    if with_audio:
        for i, c in enumerate(clips):
            d = c["dur"] / c["speed"]
            if has_audio(c["path"]):
                at = f"atempo={c['speed']:.4f}," if abs(c["speed"] - 1.0) > 1e-3 else ""
                flt.append(f"[{i}:a]atrim=start={c['start']:.3f}:duration={c['dur']:.3f},asetpts=PTS-STARTPTS,{at}"
                           f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]")
            else:
                flt.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={d:.3f},asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp[a{i}]")
        if xf > 0:
            al, acc_a = "a0", clips[0]["dur"] / clips[0]["speed"]
            for i in range(1, len(clips)):
                flt.append(f"[{al}][a{i}]acrossfade=d={xf:.3f}:c1=tri:c2=tri[ax{i}]")
                al = f"ax{i}"
        else:
            flt.append("".join(f"[a{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=0:a=1[axx]")
            al = "axx"
    if xf > 0:
        acc, label = clips[0]["dur"] / clips[0]["speed"], "v0"
        for i in range(1, len(clips)):
            nxt = f"x{i}"
            flt.append(f"[{label}][v{i}]xfade=transition=fade:duration={xf:.3f}:offset={acc - xf:.3f}[{nxt}]")
            acc += clips[i]["dur"] / clips[i]["speed"] - xf
            label = nxt
    else:
        flt.append("".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=0[x]")
        label = "x"
    amap = ["-map", f"[{al}]", "-c:a", "aac", "-b:a", "128k"] if with_audio else ["-an"]
    cmd += ["-filter_complex", ";".join(flt), "-map", f"[{label}]"] + amap + [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", outp]
    tmp = outp + ".part.mp4"
    cmd[-1] = tmp
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if r.returncode != 0 or not os.path.isfile(tmp):
            print(f"[chain] ffmpeg gagal: {(r.stderr or '')[-300:]}", flush=True)
            return None
        os.replace(tmp, outp)
    except Exception as e:
        print(f"[chain] gagal menyambung klip: {e}", flush=True)
        return None
    total = sum(c["dur"] / c["speed"] for c in clips) - xf * (len(clips) - 1)
    print(f"[chain] {len(clips)} klip disambung -> {name} ({total:.1f}s)", flush=True)
    return name
