"""Generator video lewat gateway AI Studio: POST {base}/video/generations (text-to-video).

Konfigurasi (env / .env): AISTUDIO_API_KEY (wajib), AISTUDIO_BASE_URL (default https://aistudio.id/v1),
AISTUDIO_VIDEO_MODEL (default google-omni), AISTUDIO_VIDEO_RATIO (default 1, nilai persis seperti contoh dokumen).

Mode (dokumen gateway): t2v (teks saja), sfv (1 gambar awal di media[0]), i2v (1-3 foto acuan di media[]).
Format isi media[] belum diketahui: default data URI base64 ("data:image/jpeg;base64,..."); ubah dengan
AISTUDIO_VIDEO_MEDIA_FORMAT=base64 (base64 polos) bila gateway menolak.

Bentuk respons gateway belum didokumentasikan ke kita, jadi dibaca longgar:
  - respons langsung berisi video (content-type video/*, URL, atau base64) -> dipakai;
  - respons berisi id tugas (id / task_id / job_id / request_id) -> polling GET {base}/video/generations/{id}
    (atau status_url / poll_url bila ada) sampai ada video, gagal, atau waktu habis.
"""
import base64
import os
import re
import time
from urllib.parse import urlparse

from storyvid import aistudio_tts

DEFAULT_MODEL = "google-omni"
DEFAULT_RATIO = "1"
HTTP_TIMEOUT = 120
POLL_EVERY = 5
POLL_MAX = 900          # detik; generate video bisa memakan beberapa menit

_URL_KEYS = ("video_url", "url", "output_url", "download_url", "file_url", "video", "output", "result", "data")
_B64_KEYS = ("video_base64", "base64", "b64_json")
_ID_KEYS = ("id", "task_id", "job_id", "request_id", "generation_id")
_FAIL = {"failed", "error", "cancelled", "canceled", "rejected"}
_DONE = {"completed", "complete", "succeeded", "success", "done", "finished"}


class VideoGenError(RuntimeError):
    pass


def _origin(base):
    u = urlparse(base)
    return f"{u.scheme}://{u.netloc}"


def _abs(url, base):
    return url if url.startswith(("http://", "https://")) else _origin(base) + "/" + url.lstrip("/")


def _b64(s):
    s = re.sub(r"\s+", "", s or "")
    if s.startswith("data:") and "," in s:
        s = s.split(",", 1)[1]
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _find(data):
    """Cari ('b64', str) atau ('url', str) di JSON; None bila belum ada."""
    if isinstance(data, dict):
        for k in _B64_KEYS:
            if isinstance(data.get(k), str) and data[k]:
                return ("b64", data[k])
        for k in _URL_KEYS:
            v = data.get(k)
            if isinstance(v, str) and (v.startswith(("http://", "https://", "/")) or v.startswith("data:video")):
                return ("b64", v) if v.startswith("data:") else ("url", v)
            if isinstance(v, (dict, list)):
                r = _find(v)
                if r:
                    return r
    elif isinstance(data, list):
        for it in data:
            r = _find(it)
            if r:
                return r
    return None


def _status(data):
    if isinstance(data, dict):
        v = data.get("status") or data.get("state")
        if isinstance(v, str):
            return v.lower()
    return ""


def _err(data, r):
    try:
        e = data.get("error", data) if isinstance(data, dict) else data
        if isinstance(e, dict):
            e = e.get("message") or e
        return str(e)[:300]
    except Exception:  # noqa: BLE001
        return (r.text or "")[:300]


def _fetch(kind, val, base, headers, requests):
    if kind == "b64":
        return _b64(val)
    r = requests.get(_abs(val, base), headers=headers, timeout=HTTP_TIMEOUT * 2)
    if r.status_code != 200 or not r.content:
        raise VideoGenError(f"gagal mengunduh video hasil (HTTP {r.status_code})")
    return r.content


def encode_media(path, max_side=1280):
    """File gambar -> string untuk media[] (JPEG, sisi terpanjang <= max_side)."""
    import io
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
    b64 = base64.b64encode(buf.getvalue()).decode()
    if os.environ.get("AISTUDIO_VIDEO_MEDIA_FORMAT", "datauri").strip().lower() == "base64":
        return b64
    return "data:image/jpeg;base64," + b64


def generate_video(prompt, mode="t2v", media=None, ratio=None, model=None, api_key=None, base_url=None, on_status=None):
    """Buat satu video dari prompt. Mengembalikan bytes video (mp4)."""
    from storyvid import aihttp as requests      # header browser + curl_cffi bila ada (hindari verifikasi bot gateway)

    prompt = str(prompt or "").strip()
    if not prompt:
        raise VideoGenError("Prompt video kosong")
    key = api_key or aistudio_tts._load_key()
    if not key:
        raise VideoGenError("AISTUDIO_API_KEY belum diatur. Tambahkan AISTUDIO_API_KEY=... ke file .env lalu restart server.")
    base = (base_url or os.environ.get("AISTUDIO_BASE_URL") or aistudio_tts.DEFAULT_BASE_URL).rstrip("/")
    rt = str(ratio if ratio is not None else os.environ.get("AISTUDIO_VIDEO_RATIO") or DEFAULT_RATIO).strip()
    body = {"model": model or os.environ.get("AISTUDIO_VIDEO_MODEL") or DEFAULT_MODEL,
            "mode": mode, "prompt": prompt, "ratio": int(rt) if rt.isdigit() else rt}
    if mode in ("sfv", "i2v"):
        if not media:
            raise VideoGenError(f"Mode {mode} butuh gambar (media)")
        body["media"] = list(media)[: (1 if mode == "sfv" else 3)]
    headers = requests.headers(key)

    def _check(r):
        if requests.challenge_message(r):
            raise VideoGenError(requests.challenge_message(r))
        if r.status_code in (401, 403):
            raise VideoGenError(f"API key AI Studio ditolak (HTTP {r.status_code}): {_err(_json(r), r)}")
        if r.status_code == 402:
            raise VideoGenError(f"Saldo/kredit AI Studio tidak cukup: {_err(_json(r), r)}")
        if r.status_code >= 400:
            raise VideoGenError(f"AI Studio HTTP {r.status_code}: {_err(_json(r), r)}")

    def _json(r):
        try:
            return r.json()
        except ValueError:
            return None

    try:
        r = requests.post(f"{base}/video/generations", headers=headers, json=body, timeout=HTTP_TIMEOUT)
    except requests.RequestException as e:
        raise VideoGenError(f"AI Studio tidak terjangkau: {type(e).__name__}: {e}") from e
    _check(r)
    if (r.headers.get("content-type") or "").lower().startswith("video/"):
        return r.content
    data = _json(r)
    found = _find(data)
    if found and _status(data) not in _FAIL:
        return _fetch(*found, base, headers, requests)
    if _status(data) in _FAIL:
        raise VideoGenError(f"Generate video gagal: {_err(data, r)}")

    # --- tugas asinkron: polling
    tid = next((str(data[k]) for k in _ID_KEYS if isinstance(data, dict) and data.get(k)), "")
    poll = _abs(data.get("status_url") or data.get("poll_url"), base) if isinstance(data, dict) and (data.get("status_url") or data.get("poll_url")) else ""
    if not poll and tid:
        poll = f"{base}/video/generations/{tid}"
    if not poll:
        keys = list(data) if isinstance(data, dict) else type(data).__name__
        raise VideoGenError(f"Respons AI Studio tanpa video atau id tugas yang dikenali (field: {keys})")
    t0 = time.time()
    while time.time() - t0 < POLL_MAX:
        time.sleep(POLL_EVERY)
        if on_status:
            on_status(f"Menunggu AI Studio... {int(time.time() - t0)} dtk")
        try:
            pr = requests.get(poll, headers=headers, timeout=HTTP_TIMEOUT)
        except requests.RequestException:
            continue
        if pr.status_code in (401, 402, 403) or requests.is_challenge(pr):
            _check(pr)
        if pr.status_code == 404:
            raise VideoGenError(f"Endpoint status tugas tidak ditemukan ({poll}). Kirim dokumentasi cek status video AI Studio.")
        if pr.status_code >= 400:
            continue
        if (pr.headers.get("content-type") or "").lower().startswith("video/"):
            return pr.content
        pd_ = _json(pr)
        st = _status(pd_)
        if st in _FAIL:
            raise VideoGenError(f"Generate video gagal: {_err(pd_, pr)}")
        f2 = _find(pd_)
        if f2 and (st in _DONE or not st):
            return _fetch(*f2, base, headers, requests)
    raise VideoGenError(f"Waktu habis menunggu video ({POLL_MAX // 60} menit). Tugas: {tid or poll}")


def last_frame(video_path, out_path):
    """Simpan frame terakhir video sebagai JPEG (gambar awal klip lanjutan agar potongan klip nyambung). Return out_path."""
    import subprocess
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.15", "-i", str(video_path),
                        "-frames:v", "1", "-q:v", "2", out_path], capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not os.path.isfile(out_path):
        # cadangan: pemutar yang tak bisa seek dari akhir -> ambil semua lalu simpan yang terakhir
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_path), "-update", "1", "-q:v", "2", out_path],
                           capture_output=True, text=True, timeout=300)
    if not os.path.isfile(out_path):
        raise RuntimeError("frame terakhir klip sebelumnya tidak bisa diambil: " + (r.stderr or "")[-200:])
    return out_path


def face_frame_ai(video_path, out_path, api_key, ref_path=None, model=None, tail_sec=3.0, fps=2.5, tag="wajah"):
    """Gemini Vision memilih frame TERAKHIR (dari `tail_sec` detik terakhir video) yang wajah tokoh utamanya jelas,
    lalu menyimpannya sebagai JPEG di out_path. ref_path = gambar acuan tokoh (opsional). Tanpa opencv: hanya butuh
    ffmpeg + Pillow + API key Gemini. Mengembalikan out_path, atau None bila tak ada frame berwajah / AI gagal."""
    if not api_key:
        return None
    import glob
    import shutil
    import subprocess
    import tempfile

    import requests

    from storyvid import story_gen
    tmp = tempfile.mkdtemp(prefix="faceframe_")
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", f"-{tail_sec}", "-i", str(video_path),
                        "-vf", f"fps={fps}", "-q:v", "2", os.path.join(tmp, "f_%02d.jpg")],
                       capture_output=True, text=True, timeout=180)
        files = sorted(glob.glob(os.path.join(tmp, "f_*.jpg")))[-8:]
        if not files:
            return None
        parts = [{"text": (
            "Frame-frame berikut berasal dari beberapa detik terakhir sebuah klip video, urut waktu (Frame 1 paling awal). "
            + ("Gambar pertama adalah acuan tokoh utama. " if ref_path else "")
            + "Pilih frame TERBARU (nomor terbesar) yang wajah tokoh utamanya terlihat jelas: mata, hidung, dan mulut tampak, "
              "menghadap kamera atau 3/4, tidak blur dan tidak terpotong. Bila tidak ada frame yang memenuhi, jawab 0. "
              'Balas HANYA JSON: {"choice": <nomor frame mulai 1, atau 0>, "reason": "<alasan singkat>"}.')}]
        if ref_path:
            try:
                parts.append({"text": "Acuan tokoh:"})
                parts.append({"inline_data": {"mime_type": "image/jpeg", "data": story_gen._jpeg_b64(ref_path, max_side=512)}})
            except Exception:  # noqa: BLE001
                parts = parts[:1]
        for i, f in enumerate(files, 1):
            parts.append({"text": f"Frame {i}:"})
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": story_gen._jpeg_b64(f, max_side=640)}})
        for attempt in range(2):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model or story_gen.GEMINI_DEFAULT_MODEL}:generateContent?key={api_key}",
                    headers={"Content-Type": "application/json"},
                    json={"contents": [{"parts": parts}],
                          "generationConfig": {"temperature": 0.1, "maxOutputTokens": 256, "responseMimeType": "application/json"}},
                    timeout=90)
                r.raise_for_status()
                cand = (r.json().get("candidates") or [{}])[0]
                text = "".join(str(pt.get("text") or "") for pt in (cand.get("content", {}).get("parts") or [])).strip()
                obj = story_gen._extract_json(text)
                ch = int(obj.get("choice")) if isinstance(obj, dict) else int(obj)
                if 1 <= ch <= len(files):
                    os.makedirs(os.path.dirname(out_path), exist_ok=True)
                    shutil.copy(files[ch - 1], out_path)
                    print(f"[face_frame] {tag}: AI memilih frame {ch}/{len(files)}", flush=True)
                    return out_path
                return None          # 0 / di luar rentang: tidak ada frame berwajah
            except Exception as e:  # noqa: BLE001
                print(f"[face_frame] {tag}: Gemini gagal (percobaan {attempt + 1}): {e}", flush=True)
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

