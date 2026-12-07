"""Engine TTS 'aistudio': gateway AI Studio (POST /v1/audio/speech, 30 suara karakter, 24kHz).

Konfigurasi (env / file .env):
  AISTUDIO_API_KEY   wajib
  AISTUDIO_BASE_URL  opsional, default https://aistudio.id/v1
  AISTUDIO_TTS_MODEL opsional, default tts-1
Gateway tidak mengirim timestamp kata -> synth() mengembalikan boundaries kosong, penyelarasan
kata memakai jeda hening di audio (sama seperti gTTS).
"""
import base64
import os
import re
import time

DEFAULT_BASE_URL = "https://aistudio.id/v1"
DEFAULT_MODEL = "tts-1"
DEFAULT_VOICE = "Paijah"
SAMPLE_BASE = "https://aistudio.id/assets/suara/"
TIMEOUT = int(os.environ.get("AISTUDIO_TTS_TIMEOUT") or 300)   # TTS gateway lambat untuk teks panjang (±2x durasi audio + overhead)
CHUNK_CHARS = int(os.environ.get("AISTUDIO_TTS_CHUNK") or 450)  # teks lebih panjang dipecah per kalimat lalu digabung
RETRIES = max(1, int(os.environ.get("AISTUDIO_TTS_RETRIES") or 4))  # total percobaan per potongan teks

# (id, gender, gaya, nama file sampel). Gender mengikuti nama file sampel; di dokumen Tukiran tertulis
# "Perempuan" tapi sampelnya Laki-laki, jadi tes dengar dulu.
_RAW = [
    ("Paijah", "P", "Santai & Anggun", "Kartini_Kore_Perempuan.wav"),
    ("Sarah", "P", "Ceria & Energetik", "Sarah_Aoede_Perempuan.wav"),
    ("Ayu", "P", "Rapi & Formal", "Ayu_Autonoe_Perempuan.wav"),
    ("Sri", "P", "Keibuan & Adem", "Sri_Callirrhoe_Perempuan.wav"),
    ("Sumiati", "P", "Elegan & Jelas", "Sumiati_Despina_Perempuan.wav"),
    ("Nurhayati", "P", "Teratur & Informatif", "Nurhayati_Erinome_Perempuan.wav"),
    ("Sulastri", "P", "Lembut & Empatik", "Sulastri_Gacrux_Perempuan.wav"),
    ("Zainab", "P", "Ramah & Komunikatif", "Zainab_Achernar_Perempuan.wav"),
    ("Dewi", "P", "Imut & Ceria", "Dewi_Laomedeia_Perempuan.wav"),
    ("Fitri", "P", "Semangat & Cerah", "Fitri_Leda_Perempuan.wav"),
    ("Wulan", "P", "Halus & Puitis", "Wulan_Pulcherrima_Perempuan.wav"),
    ("Tukiran", "L", "Clear & Jelas", "Tukiran_Puck_Laki-laki.wav"),
    ("Laras", "P", "Tenang & Nyaman", "Laras_Sulafat_Perempuan.wav"),
    ("Intan", "P", "Lugas & PD", "Intan_Vindemiatrix_Perempuan.wav"),
    ("Siti", "P", "Segar & Asyik", "Siti_Zephyr_Perempuan.wav"),
    ("Rudi", "L", "Tegas & Wibawa", "Rudi_Achird_Laki-laki.wav"),
    ("Ahmad", "L", "Santai & Friendly", "Ahmad_Algenib_Laki-laki.wav"),
    ("Paimin", "L", "Kalem & Santai", "Paimin_Algieba_Laki-laki.wav"),
    ("Slamet", "L", "Bijak & Dalam", "Slamet_Alnilam_Laki-laki.wav"),
    ("Bambang", "L", "Pro & Mantap", "Bambang_Charon_Laki-laki.wav"),
    ("Paijo", "L", "Heboh & Seru", "Paijo_Enceladus_Laki-laki.wav"),
    ("Agus", "L", "Semangat & Muda", "Agus_Fenrir_Laki-laki.wav"),
    ("Joko", "L", "Berat & Maskulin", "Joko_Iapetus_Laki-laki.wav"),
    ("Herman", "L", "Nge-bass & Mantap", "Herman_Orus_Laki-laki.wav"),
    ("Supardi", "L", "Kebapakan & Adem", "Supardi_Rasalgethi_Laki-laki.wav"),
    ("Mulyadi", "L", "Lantang & Seru", "Mulyadi_Sadachbia_Laki-laki.wav"),
    ("Dimas", "L", "Gaul & Modern", "Dimas_Sadaltager_Laki-laki.wav"),
    ("Wahyu", "L", "Formal & Penyiar", "Wahyu_Schedar_Laki-laki.wav"),
    ("Gilang", "L", "Ramah & Asyik", "Gilang_Umbriel_Laki-laki.wav"),
    ("Budi", "L", "Natural & Jelas", "Budi_Zubenelgenubi_Laki-laki.wav"),
]
VOICES = {v[0]: {"gender": v[1], "style": v[2], "sample": SAMPLE_BASE + v[3]} for v in _RAW}
_BY_LOWER = {k.lower(): k for k in VOICES}

# Pasangan otomatis untuk mode percakapan [A]/[B]: lawan jenis dengan karakter mirip.
_PAIR = {"Paijah": "Rudi", "Sarah": "Agus", "Ayu": "Wahyu", "Sri": "Supardi", "Sumiati": "Slamet",
         "Nurhayati": "Budi", "Sulastri": "Paimin", "Zainab": "Gilang", "Dewi": "Dimas", "Fitri": "Paijo",
         "Wulan": "Slamet", "Tukiran": "Laras", "Laras": "Ahmad", "Intan": "Bambang", "Siti": "Ahmad"}
_PAIR.update({"Rudi": "Paijah", "Ahmad": "Siti", "Paimin": "Sulastri", "Slamet": "Wulan", "Bambang": "Intan",
              "Paijo": "Fitri", "Agus": "Sarah", "Joko": "Sri", "Herman": "Ayu", "Supardi": "Sri",
              "Mulyadi": "Zainab", "Dimas": "Dewi", "Wahyu": "Ayu", "Gilang": "Zainab", "Budi": "Nurhayati"})


class AiStudioError(RuntimeError):
    pass


def voice_list():
    """Untuk dropdown frontend: [{id, label, sample}]."""
    return [{"id": k, "label": f"{k} ({'Perempuan' if v['gender'] == 'P' else 'Laki-laki'} - {v['style']})",
             "sample": v["sample"]} for k, v in VOICES.items()]


def normalize_voice(voice):
    """Nama suara resmi; suara engine lain (mis. id-ID-GadisNeural, 'id') -> DEFAULT_VOICE."""
    return _BY_LOWER.get(str(voice or "").strip().lower(), DEFAULT_VOICE)


def default_voice_b(voice_a):
    return _PAIR.get(normalize_voice(voice_a), "Rudi")


def _load_key():
    if not os.environ.get("AISTUDIO_API_KEY"):
        try:
            from storyvid import story_gen
            story_gen._load_env()
        except Exception:  # noqa: BLE001
            pass
    return os.environ.get("AISTUDIO_API_KEY", "").strip()


def _b64(s):
    s = re.sub(r"\s+", "", s or "")
    if s.startswith("data:") and "," in s:
        s = s.split(",", 1)[1]
    s += "=" * (-len(s) % 4)
    return base64.b64decode(s)


def _looks_audio(b):
    return bool(b) and (b[:4] in (b"RIFF", b"OggS", b"fLaC") or b[:3] == b"ID3" or b[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"))


def _audio_from_json(data, requests):
    """Cari audio di JSON respons (base64 atau URL) dengan beberapa kemungkinan nama field."""
    if isinstance(data, dict):
        for key in ("audio", "audio_base64", "audio_content", "b64_json", "data", "content", "file", "result"):
            v = data.get(key)
            if isinstance(v, str) and v:
                if v.startswith(("http://", "https://")):
                    r = requests.get(v, timeout=TIMEOUT)
                    if r.status_code == 200 and r.content:
                        return r.content
                    raise AiStudioError(f"gagal mengunduh audio hasil (HTTP {r.status_code})")
                try:
                    b = _b64(v)
                    if _looks_audio(b) or len(b) > 1000:
                        return b
                except Exception:  # noqa: BLE001
                    pass
            elif isinstance(v, (dict, list)):
                b = _audio_from_json(v, requests)
                if b:
                    return b
        for key in ("url", "audio_url", "file_url"):
            v = data.get(key)
            if isinstance(v, str) and v.startswith(("http://", "https://")):
                r = requests.get(v, timeout=TIMEOUT)
                if r.status_code == 200 and r.content:
                    return r.content
    elif isinstance(data, list):
        for it in data:
            b = _audio_from_json(it, requests)
            if b:
                return b
    return None


def _err_text(r):
    try:
        j = r.json()
        e = j.get("error", j) if isinstance(j, dict) else j
        if isinstance(e, dict):
            e = e.get("message") or e
        return str(e)[:300]
    except Exception:  # noqa: BLE001
        return (r.text or "")[:300]


def synthesize(text, voice, path, intonation=None, speed=1.0, api_key=None, base_url=None, model=None):
    """Sintesis teks -> file audio di path. Teks panjang dipecah per kalimat (<= CHUNK_CHARS), disintesis paralel,
    lalu digabung jadi satu WAV; ini mencegah timeout karena gateway memproses lambat untuk teks panjang."""
    text = str(text or "").strip()
    parts = _split_text(text, CHUNK_CHARS)
    kw = dict(intonation=intonation, speed=speed, api_key=api_key, base_url=base_url, model=model)
    if len(parts) <= 1:
        return _synthesize_one(text, voice, path, **kw)

    from concurrent.futures import ThreadPoolExecutor
    tmp = [f"{path}.part{i}.wav" for i in range(len(parts))]
    try:
        with ThreadPoolExecutor(max_workers=min(3, len(parts))) as ex:
            futs = [ex.submit(_synthesize_one, p, voice, t, **kw) for p, t in zip(parts, tmp)]
            for f in futs:
                f.result()
        _concat_audio(tmp, path)
    finally:
        for t in tmp:
            try:
                os.remove(t)
            except OSError:
                pass


def _split_text(text, limit):
    """Pecah di batas kalimat menjadi potongan <= limit karakter (kalimat tunggal yang lebih panjang dipecah di koma/spasi)."""
    if len(text) <= limit:
        return [text] if text else []
    sents = re.split(r"(?<=[.!?…])\s+|\n+", text)
    out, cur = [], ""
    for s in sents:
        s = s.strip()
        if not s:
            continue
        while len(s) > limit:                       # kalimat sangat panjang
            cut = max(s.rfind(", ", 0, limit), s.rfind(" ", 0, limit))
            cut = cut if cut > limit // 3 else limit
            if cur:
                out.append(cur)
                cur = ""
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if cur and len(cur) + 1 + len(s) > limit:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def _concat_audio(files, out_path):
    """Gabung WAV berurutan. Pakai modul wave bila parameternya sama, kalau tidak ffmpeg."""
    import wave
    try:
        with wave.open(files[0], "rb") as w0:
            params = w0.getparams()
        with wave.open(out_path, "wb") as wo:
            wo.setparams(params)
            for fp in files:
                with wave.open(fp, "rb") as wi:
                    if wi.getparams()[:3] != params[:3] or wi.getframerate() != params.framerate:
                        raise ValueError("parameter WAV berbeda")
                    wo.writeframes(wi.readframes(wi.getnframes()))
        return
    except (wave.Error, ValueError, EOFError):
        pass
    import subprocess
    lst = out_path + ".list.txt"
    with open(lst, "w", encoding="utf-8") as f:
        for fp in files:
            f.write("file '" + os.path.abspath(fp).replace("'", "'\\''") + "'\n")
    try:
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                            "-c:a", "pcm_s16le", out_path], capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not os.path.isfile(out_path):
            raise AiStudioError("gagal menggabung potongan audio: " + (r.stderr or "")[-200:])
    finally:
        try:
            os.remove(lst)
        except OSError:
            pass


def _synthesize_one(text, voice, path, intonation=None, speed=1.0, api_key=None, base_url=None, model=None):
    """Sintesis satu teks -> file audio di path (isi apa adanya dari gateway; ffmpeg membaca dari isi, bukan ekstensi)."""
    from storyvid import aihttp as requests      # header browser + curl_cffi bila ada; menggantikan modul requests

    text = str(text or "").strip()
    if not text:
        raise AiStudioError("Teks TTS kosong")
    api_key = (api_key or _load_key())
    if not api_key:
        raise AiStudioError("AISTUDIO_API_KEY belum diatur. Tambahkan AISTUDIO_API_KEY=... ke file .env lalu restart server.")
    base = (base_url or os.environ.get("AISTUDIO_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    body = {"model": model or os.environ.get("AISTUDIO_TTS_MODEL") or DEFAULT_MODEL,
            "input": text, "voice": normalize_voice(voice),
            "speed": round(float(speed or 1.0), 2), "response_format": "json"}
    if intonation:
        body["intonation"] = intonation
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    r = None
    for attempt in range(RETRIES):   # ulang untuk 408/429/5xx sementara (termasuk 500 "Request Timeout" dari gateway) dan gangguan jaringan
        last = attempt == RETRIES - 1
        try:
            r = requests.post(f"{base}/audio/speech", headers=headers, json=body, timeout=TIMEOUT)
        except requests.RequestException as e:
            if not last:
                print(f"[aistudio_tts] {type(e).__name__}; ulangi ({attempt + 2}/{RETRIES})", flush=True)
                time.sleep(3 * (attempt + 1))
                continue
            raise AiStudioError(f"AI Studio tidak terjangkau: {type(e).__name__}: {e}") from e
        if r.status_code in (408, 429, 500, 502, 503, 504) and not last:
            print(f"[aistudio_tts] HTTP {r.status_code}; ulangi ({attempt + 2}/{RETRIES})", flush=True)
            time.sleep(3 * (attempt + 1))
            continue
        break
    if requests.challenge_message(r):
        raise AiStudioError(requests.challenge_message(r))
    if r.status_code in (401, 403):
        raise AiStudioError(f"API key AI Studio ditolak (HTTP {r.status_code}): {_err_text(r)}")
    if r.status_code == 402:
        raise AiStudioError(f"Saldo/kredit AI Studio tidak cukup: {_err_text(r)}")
    if r.status_code != 200:
        raise AiStudioError(f"AI Studio HTTP {r.status_code}: {_err_text(r)}")

    ctype = (r.headers.get("content-type") or "").lower()
    audio = None
    if ctype.startswith("audio/") or _looks_audio(r.content[:4]):
        audio = r.content
    else:
        try:
            data = r.json()
        except ValueError:
            data = None
        audio = _audio_from_json(data, requests)
        if not audio:
            keys = list(data) if isinstance(data, dict) else type(data).__name__
            raise AiStudioError(f"Respons AI Studio tanpa audio yang dikenali (field: {keys}, content-type: {ctype or '?'})")
    if not audio:
        raise AiStudioError("AI Studio mengembalikan audio kosong")
    with open(path, "wb") as f:
        f.write(audio)
