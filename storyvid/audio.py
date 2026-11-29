import array
import math
import os
import subprocess

SR = 24000


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def to_wav(src, dst, pad=0.5):
    """Konversi ke wav mono dan tambah jeda hening di akhir scene."""
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", src,
          "-af", f"apad=pad_dur={pad}", "-ar", str(SR), "-ac", "1", dst])


def silence(dst, seconds):
    """File wav hening mono (dipakai sebagai jeda saat intro/gambar judul tampil)."""
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
          "-i", f"anullsrc=r={SR}:cl=mono", "-t", f"{seconds:.4f}",
          "-ar", str(SR), "-ac", "1", dst])


def insert_silences(src, dst, points):
    """Salin wav mono 16-bit `src` ke `dst` dengan hening tambahan disisipkan pada titik waktu tertentu.

    points: [(detik_pada_src, durasi_hening_detik), ...]. Dipakai untuk jeda dinamis antar kalimat:
    audio asli tidak diubah (tanpa sintesis ulang), hanya dipotong di tengah jeda alami lalu diberi hening.
    Mengembalikan daftar durasi yang benar-benar disisipkan. Format tak terduga -> src disalin apa adanya ([])."""
    import shutil
    import wave
    pts = sorted((max(0.0, float(t)), max(0.0, float(d))) for t, d in (points or []) if float(d) > 0.005)
    if not pts:
        if src != dst:
            shutil.copyfile(src, dst)
        return []
    try:
        with wave.open(src, "rb") as r:
            ch, sw, sr, n = r.getnchannels(), r.getsampwidth(), r.getframerate(), r.getnframes()
            data = r.readframes(n)
    except (wave.Error, EOFError):
        shutil.copyfile(src, dst)
        return []
    fsz = ch * sw
    out, prev, done = [], 0, []
    for t, d in pts:
        cut = min(n, max(prev, int(round(t * sr))))
        out.append(data[prev * fsz:cut * fsz])
        k = int(round(d * sr))
        out.append(b"\x00" * (k * fsz))
        done.append(k / float(sr))
        prev = cut
    out.append(data[prev * fsz:])
    with wave.open(dst, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(sw)
        w.setframerate(sr)
        w.writeframes(b"".join(out))
    return done


def duration(path):
    """Durasi file audio dalam detik via ffprobe."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path])
    return float(out.strip())


def envelope(wav, fps):
    """Amplitudo 0..1 per frame, dipakai untuk lip-sync."""
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", wav, "-f", "s16le",
         "-ac", "1", "-ar", str(SR), "-"],
        check=True, capture_output=True).stdout
    s = array.array("h")
    s.frombytes(raw[: len(raw) // 2 * 2])
    per = max(1, int(SR / fps))
    env = []
    for i in range(0, len(s), per):
        c = s[i:i + per]
        if c:
            env.append(math.sqrt(sum(x * x for x in c) / len(c)))
    peak = max(env) if env and max(env) > 0 else 1
    return [min(1.0, e / peak * 1.4) for e in env]


def _rms_windows(wav, win):
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", wav, "-f", "s16le",
         "-ac", "1", "-ar", str(SR), "-"],
        check=True, capture_output=True).stdout
    s = array.array("h")
    s.frombytes(raw[: len(raw) // 2 * 2])
    per = max(1, int(SR * win))
    rms = []
    for i in range(0, len(s), per):
        c = s[i:i + per]
        rms.append(math.sqrt(sum(x * x for x in c) / len(c)) if c else 0.0)
    return rms


def speech_analysis(wav, win=0.01, rel=0.04, min_gap=0.14):
    """(mulai, akhir, gaps): batas suara sebenarnya + jeda (hening) DI DALAM suara.

    gaps = [(awal_jeda, akhir_jeda), ...] dalam detik, panjang >= min_gap. Jeda antar kalimat
    dipakai tts.align_words untuk menambatkan awal tiap kalimat ke suara asli, sehingga
    sorotan karaoke tidak melenceng (drift) di kalimat-kalimat akhir.
    """
    total = duration(wav)
    rms = _rms_windows(wav, win)
    peak = max(rms) if rms else 0.0
    if peak <= 0:
        return 0.0, total, []
    thr = max(peak * rel, 30.0)
    loud = [e >= thr for e in rms]
    idx = [i for i, v in enumerate(loud) if v]
    start = idx[0] * win
    end = min(total, (idx[-1] + 1) * win)
    if end - start < 0.1:
        return 0.0, total, []
    gaps, run = [], None
    for i in range(idx[0], idx[-1] + 1):
        if not loud[i]:
            if run is None:
                run = i
        elif run is not None:
            if (i - run) * win >= min_gap:
                gaps.append((run * win, i * win))
            run = None
    return start, end, gaps


def speech_span(wav, win=0.01, rel=0.04):
    """(mulai, akhir) suara sebenarnya dalam detik (kompatibel dengan kode lama)."""
    st, en, _ = speech_analysis(wav, win=win, rel=rel)
    return st, en


def concat(wavs, out, listfile):
    if not wavs:
        raise ValueError("Tidak ada file WAV untuk digabungkan. Pastikan cerita memiliki minimal 1 scene dengan teks.")
    with open(listfile, "w") as f:
        for w in wavs:
            path = os.path.abspath(w).replace("'", "'\\''")  # escape kutip untuk concat demuxer
            f.write(f"file '{path}'\n")
    # Re-encode (tanpa -c copy) agar semua input WAV dinormalisasi ke format
    # yang sama, menghindari gagal saat codec/sample rate/channel bervariasi.
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
          "-i", listfile, "-ar", str(SR), "-ac", "1", out])


# ============================================================
# Background Music (BGM) — mix dengan narasi via FFmpeg
# ============================================================

# ============================================================
# Ducking berbasis envelope suara (BGM / ambience turun saat narasi berbicara)
# ============================================================

DUCK_DEFAULT_DEPTH_DB = 12.0     # seberapa dalam BGM turun saat narasi (dB)
DUCK_DEFAULT_HOLD = 0.6          # detik: jeda lebih pendek dari ini (antar kata/kalimat) tidak membuat BGM naik
_DUCK_LEAD = 0.15                # detik: BGM mulai turun SEBELUM suara mulai (pre-duck)
_DUCK_ATTACK = 0.10              # detik: waktu turun
_DUCK_RELEASE = 0.45             # detik: waktu naik kembali (lembut)
_DUCK_HOP = 0.01                 # resolusi envelope (10 ms)


def voice_levels(wav_path, hop=_DUCK_HOP):
    """Level RMS (dBFS) tiap `hop` detik dari wav, lewat ffmpeg astats (tanpa numpy). Hening = -120."""
    n = max(1, int(round(SR * hop)))
    cmd = ["ffmpeg", "-v", "error", "-i", wav_path, "-af",
           f"aresample={SR},aformat=channel_layouts=mono,asetnsamples=n={n}:p=0,astats=metadata=1:reset=1,"
           "ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=-",
           "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg astats gagal: " + (r.stderr or "")[-200:])
    out = []
    for line in r.stdout.splitlines():
        if "RMS_level=" not in line:
            continue
        v = line.split("RMS_level=", 1)[1].strip()
        try:
            out.append(max(-120.0, float(v)))
        except ValueError:
            out.append(-120.0)      # "-inf" dan sejenisnya
    if not out:
        raise RuntimeError("astats tidak menghasilkan level")
    return out


def duck_gains(levels, total_duration, depth_db=DUCK_DEFAULT_DEPTH_DB, hold=DUCK_DEFAULT_HOLD,
               lead=_DUCK_LEAD, attack=_DUCK_ATTACK, release=_DUCK_RELEASE, hop=_DUCK_HOP):
    """Kurva gain linear (1.0 = tanpa ducking) per `hop` detik sepanjang total_duration.

    - ambang suara ADAPTIF: 30 dB di bawah puncak (persentil 95) narasi, minimal -55 dBFS, jadi tidak bergantung
      pada keras-pelannya suara TTS (compressor lama memakai ambang tetap sehingga sering nyaris tidak menurunkan BGM)
    - hening yang lebih pendek dari `hold` di antara dua bunyi ditutup: BGM tetap rendah selama obrolan, tidak "memompa"
    - `lead`: BGM sudah turun sebelum kata pertama berbunyi
    - turun cepat (attack), naik pelan (release); kedalaman tetap `depth_db` (bukan bergantung level narasi)."""
    n = max(1, int(math.ceil(float(total_duration) / hop)))
    lv = list(levels[:n]) + [-120.0] * max(0, n - len(levels))
    voiced = sorted(v for v in lv if v > -90.0)
    thr = -55.0
    if voiced:
        thr = max(-55.0, voiced[int(0.95 * (len(voiced) - 1))] - 30.0)
    act = [v > thr for v in lv]
    # tutup hening pendek di antara bunyi
    hold_n = int(round(max(0.0, hold) / hop))
    if hold_n > 0:
        i = 0
        while i < n:
            if act[i]:
                i += 1
                continue
            j = i
            while j < n and not act[j]:
                j += 1
            if 0 < i and j < n and (j - i) <= hold_n:
                for k in range(i, j):
                    act[k] = True
            i = j
    # pre-duck: majukan awal tiap bagian bersuara
    lead_n = int(round(max(0.0, lead) / hop))
    if lead_n > 0:
        ahead = act[:]
        for i in range(n):
            if act[i] and (i == 0 or not act[i - 1]):
                for k in range(max(0, i - lead_n), i):
                    ahead[k] = True
        act = ahead
    depth = max(0.0, float(depth_db))
    g_low = 10.0 ** (-depth / 20.0)
    a_att = 1.0 - math.exp(-hop / max(hop, attack))
    a_rel = 1.0 - math.exp(-hop / max(hop, release))
    g, out = 1.0, []
    for i in range(n):
        tgt = g_low if act[i] else 1.0
        g += (tgt - g) * (a_att if tgt < g else a_rel)
        out.append(g)
    return out


def write_gain_wav(path, gains, hop=_DUCK_HOP, rate=1000):
    """Tulis kurva gain sebagai wav mono 16-bit berlaju `rate` Hz (interpolasi linier antar titik).
    Nilai 1.0 = 32767; dipakai ffmpeg amultiply setelah di-resample ke SR."""
    import wave
    per = max(1, int(round(rate * hop)))
    buf = array.array("h")
    for i, g in enumerate(gains):
        nxt = gains[i + 1] if i + 1 < len(gains) else g
        for k in range(per):
            v = g + (nxt - g) * (k / float(per))
            buf.append(int(round(max(0.0, min(1.0, v)) * 32767)))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(buf.tobytes() if hasattr(buf, "tobytes") else buf.tostring())
    return path


def make_duck_track(sidechain_wav, out_wav, total_duration, depth_db=DUCK_DEFAULT_DEPTH_DB, hold=DUCK_DEFAULT_HOLD):
    """Wav kurva gain ducking dari audio narasi (`sidechain_wav`). Mengembalikan out_wav."""
    gains = duck_gains(voice_levels(sidechain_wav), total_duration, depth_db=depth_db, hold=hold)
    return write_gain_wav(out_wav, gains)


def mix_bgm(narration_wav, bgm_path, out_path, total_duration=None,
            volume=0.20, fade_in=1.0, fade_out=2.5, loop=True,
            ducking=False, duck_threshold=0.08, duck_ratio=4.0,
            duck_depth_db=DUCK_DEFAULT_DEPTH_DB, duck_hold=DUCK_DEFAULT_HOLD, sidechain_wav=None):
    """Mix BGM dengan narasi.

    narration_wav : path WAV narasi (sudah termasuk lead silence + TTS)
    bgm_path      : path file BGM (mp3/wav/ogg/m4a/flac)
    out_path      : path output WAV
    total_duration: durasi total video (detik). None = ikut durasi narasi.
    volume        : volume BGM (0..1, default 0.20)
    fade_in       : fade-in BGM di awal (detik)
    fade_out      : fade-out BGM di akhir (detik)
    loop          : loop BGM sampai total_duration
    ducking       : jika True, BGM otomatis turun saat narasi berbunyi
    duck_depth_db : kedalaman ducking (dB) yang konsisten, tidak bergantung keras-pelannya narasi
    duck_hold     : jeda (detik) di antara bunyi yang masih dianggap "sedang bicara" (BGM tidak naik)
    sidechain_wav : audio yang memicu ducking (default narration_wav; main.py mengirim narasi MURNI tanpa efek suara,
                    jadi SFX transisi dan klik ketik tidak ikut menurunkan musik)
    duck_threshold, duck_ratio: hanya dipakai jalur cadangan (sidechaincompress) bila jalur envelope gagal
    """
    if not os.path.exists(bgm_path):
        raise FileNotFoundError(f"BGM tidak ditemukan: {bgm_path}")

    if total_duration is None:
        total_duration = duration(narration_wav)

    total_duration = max(0.1, float(total_duration))
    fade_out_start = max(0.0, total_duration - float(fade_out))

    # Filter BGM: loop, atrim, volume, fade
    bgm_chain = []
    if loop:
        bgm_chain.append("aloop=loop=-1:size=2e+09")
    bgm_chain.append(f"atrim=0:{total_duration:.4f}")
    bgm_chain.append(f"volume={float(volume):.4f}")
    bgm_chain.append(f"afade=t=in:st=0:d={float(fade_in):.4f}")
    if fade_out > 0:
        bgm_chain.append(f"afade=t=out:st={fade_out_start:.4f}:d={float(fade_out):.4f}")
    bgm_filter = ",".join(bgm_chain)

    legacy_fc = (
        f"[0:a]aformat=channel_layouts=mono[nar];"
        f"[1:a]{bgm_filter},aformat=channel_layouts=mono[bgm];"
        f"[bgm][nar]sidechaincompress="
        f"threshold={float(duck_threshold):.3f}:"
        f"ratio={float(duck_ratio):.2f}:"
        f"attack=20:release=400:makeup=1[bgm_ducked];"
        f"[nar][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=0[out]"
    )
    plain_fc = (
        f"[0:a]aformat=channel_layouts=mono[nar];"
        f"[1:a]{bgm_filter},aformat=channel_layouts=mono[bgm];"
        f"[nar][bgm]amix=inputs=2:duration=first:dropout_transition=0[out]"
    )
    duck_track = None
    if ducking:
        try:
            duck_track = make_duck_track(sidechain_wav or narration_wav, out_path + ".duck.wav", total_duration,
                                         depth_db=duck_depth_db, hold=duck_hold)
        except Exception as e:  # noqa: BLE001  jalur cadangan di bawah
            print(f"[bgm] ducking envelope gagal ({e}); memakai sidechaincompress", flush=True)
            duck_track = None

    def _ffmpeg(fc, extra_in=None):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", narration_wav, "-i", bgm_path]
        if extra_in:
            cmd += ["-i", extra_in]
        cmd += ["-filter_complex", fc, "-map", "[out]", "-ar", str(SR), "-ac", "1", out_path]
        _run(cmd)

    try:
        if ducking and duck_track:
            # BGM dikalikan kurva gain (sample-akurat); level akhir sama dengan jalur lama: (narasi + BGM) / 2
            env_fc = (
                f"[0:a]aformat=channel_layouts=mono[nar];"
                f"[1:a]{bgm_filter},aformat=channel_layouts=mono[bgm];"
                f"[2:a]aresample={SR}:filter_size=64,aformat=sample_fmts=fltp:channel_layouts=mono,"
                f"apad=whole_dur={total_duration:.4f}[g];"
                f"[bgm][g]amultiply[bgm_ducked];"
                f"[nar][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=0[out]"
            )
            try:
                _ffmpeg(env_fc, duck_track)
            except subprocess.CalledProcessError as e:     # mis. ffmpeg lama tanpa amultiply
                print("[bgm] ducking envelope ditolak ffmpeg; memakai sidechaincompress: "
                      + (e.stderr or b"").decode("utf-8", "replace")[-160:], flush=True)
                _ffmpeg(legacy_fc)
        elif ducking:
            _ffmpeg(legacy_fc)
        else:
            _ffmpeg(plain_fc)
    finally:
        if duck_track:
            try:
                os.remove(duck_track)
            except OSError:
                pass
    return out_path


# ============================================================
# Suara mesin ketik (klik) untuk animasi typewriter
# ============================================================

def mix_ambience(base_wav, segments, out_path, ducking=False, fade=0.8,
                 duck_threshold=0.08, duck_ratio=4.0,
                 duck_depth_db=DUCK_DEFAULT_DEPTH_DB * 0.7, duck_hold=DUCK_DEFAULT_HOLD, sidechain_wav=None):
    """Tambahkan layer suara latar (ambience) ke audio yang sudah jadi.

    segments: daftar {"path", "start", "end", "volume"} (detik pada timeline video). Tiap segmen di-loop sepanjang
              start..end, diberi fade in/out `fade` detik (dibentangkan setengah ke luar batas supaya antar segmen
              berbeda terjadi crossfade), lalu dijumlahkan ke audio dasar. Level audio dasar TIDAK berubah.
    ducking : ambience otomatis turun saat narasi berbunyi (kurva envelope yang sama dengan BGM, lebih ringan).
              `sidechain_wav` = narasi murni (tanpa BGM/SFX) pemicu ducking; tanpa itu `base_wav` dipakai (jalur lama
              yang ikut terpicu BGM). Gagal -> sidechaincompress.

    Dua tahap: (1) tiap segmen dirender ke WAV mono bersih (loop + potong + volume + fade; menghindari offset timestamp
    mp3 yang merusak adelay), (2) semua WAV ditunda ke posisinya, disamakan panjangnya, dijumlahkan, lalu di-mix."""
    total = max(0.1, duration(base_wav))
    stem = os.path.splitext(out_path)[0]
    temps, delays = [], []
    try:
        for k, sg in enumerate(segments, 1):
            if not os.path.exists(sg["path"]):
                continue
            s0 = max(0.0, float(sg["start"]) - fade / 2.0)
            e0 = min(total, float(sg["end"]) + fade / 2.0)
            d = e0 - s0
            if d < 0.1:
                continue
            f = min(float(fade), d / 2.0)
            seg = f"{stem}_seg{k}.wav"
            _run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", sg["path"],
                  "-af", (f"aresample={SR},aformat=channel_layouts=mono,atrim=0:{d:.4f},asetpts=PTS-STARTPTS,"
                          f"volume={float(sg['volume']):.4f},afade=t=in:st=0:d={f:.4f},afade=t=out:st={d - f:.4f}:d={f:.4f}"),
                  "-t", f"{d:.4f}", "-ar", str(SR), "-ac", "1", seg])
            temps.append(seg)
            delays.append(int(round(s0 * 1000)))
        if not temps:
            raise ValueError("tidak ada segmen ambience yang valid")
        def _build(duck_in):
            """duck_in: path kurva gain (jalur envelope) atau None (sidechaincompress / tanpa ducking)."""
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", base_wav]
            chains, labels = [], []
            for i, (seg, ms) in enumerate(zip(temps, delays), 1):
                cmd += ["-i", seg]
                chains.append(f"[{i}:a]adelay={ms},apad=whole_dur={total:.4f},atrim=0:{total:.4f}[a{i}]")
                labels.append(f"[a{i}]")
            n = len(labels)
            # Semua trek sama panjang (apad) -> amix membagi 1/n konstan; dikompensasi agar jumlahnya persis.
            if n == 1:
                chains.append(f"{labels[0]}anull[amb]")
            else:
                chains.append("".join(labels) + f"amix=inputs={n}:duration=first:dropout_transition=0,volume={n}[amb]")
            chains.append(f"[0:a]aresample={SR},aformat=channel_layouts=mono[nar0]")
            if duck_in:
                cmd += ["-i", duck_in]
                chains.append("[nar0]anull[nar]")
                chains.append(f"[{n + 1}:a]aresample={SR}:filter_size=64,aformat=sample_fmts=fltp:channel_layouts=mono,"
                              f"apad=whole_dur={total:.4f}[g]")
                chains.append("[amb][g]amultiply[ambd]")
            elif ducking:
                chains.append("[nar0]asplit=2[nar][nsc]")
                chains.append(f"[amb][nsc]sidechaincompress=threshold={float(duck_threshold):.3f}:ratio={float(duck_ratio):.2f}:"
                              f"attack=20:release=400:makeup=1[ambd]")
            else:
                chains.append("[nar0]anull[nar]")
                chains.append("[amb]anull[ambd]")
            chains.append("[nar][ambd]amix=inputs=2:duration=first:dropout_transition=0,volume=2,alimiter=limit=0.95:level=0[out]")
            return cmd + ["-filter_complex", ";".join(chains), "-map", "[out]", "-t", f"{total:.4f}",
                          "-ar", str(SR), "-ac", "1", out_path]

        duck_track = None
        if ducking:
            try:
                duck_track = make_duck_track(sidechain_wav or base_wav, stem + "_duck.wav", total,
                                             depth_db=duck_depth_db, hold=duck_hold)
                temps.append(duck_track)       # ikut dibersihkan di finally
            except Exception as e:  # noqa: BLE001
                print(f"[ambience] ducking envelope gagal ({e}); memakai sidechaincompress", flush=True)
        if duck_track:
            try:
                _run(_build(duck_track))
            except subprocess.CalledProcessError:
                _run(_build(None))
        else:
            _run(_build(None))
    finally:
        for t in temps:
            try:
                os.remove(t)
            except OSError:
                pass
    return out_path


def _make_click_wav(out_path, sr=SR, duration=0.025, volume=0.35):
    """Sintesis satu klik mesin ketik: noise pendek + envelope tajam.

    duration: 40 ms (pendek, seperti tombol mesin ketik).
    volume  : 0..1
    """
    import math
    import random
    import struct

    random.seed(42)
    n = int(sr * duration)
    samples = []
    for i in range(n):
        t = i / sr
        # Envelope: decay eksponensial cepat (klik tajam)
        env = math.exp(-t * 200.0)
        # Noise putih + sedikit sinus frekuensi rendah (bunyi mekanis)
        noise = random.uniform(-1, 1)
        tone = math.sin(2 * math.pi * 180 * t) * 0.3
        v = (noise * 0.7 + tone) * env * volume
        # Clamp
        v = max(-1.0, min(1.0, v))
        samples.append(int(v * 32767))

    with open(out_path, "wb") as f:
        # WAV header mono 16-bit
        f.write(b"RIFF")
        f.write(struct.pack("<I", 36 + len(samples) * 2))
        f.write(b"WAVEfmt ")
        f.write(struct.pack("<IHHIIHH", 16, 1, 1, sr, sr * 2, 2, 16))
        f.write(b"data")
        f.write(struct.pack("<I", len(samples) * 2))
        for s in samples:
            f.write(struct.pack("<h", s))
    return out_path


def typing_click_track(out_path, n_chars, typing_duration, fps,
                       total_duration, start_offset=0.0,
                       click_volume=0.35, click_variation=0.4):
    """Bangun track audio klik mesin ketik sepanjang total_duration.

    n_chars         : jumlah karakter yang akan diketik
    typing_duration : durasi total animasi ketik (detik) — sama dengan intro_typing_dur
    start_offset    : waktu (detik) kapan typewriter mulai (mis. setelah lead 2s)
    fps             : frame rate video (untuk sinkronisasi)
    total_duration  : durasi total track (detik) — supaya track pas dengan video
    click_volume    : volume klik 0..1
    click_variation : variasi volume acak 0..1 (agar tidak monoton)

    Hasil: WAV mono dengan klik di timing yang sama dengan animasi typewriter.
    """
    import random
    from .easing import out_cubic

    if n_chars <= 0 or typing_duration <= 0:
        # Track kosong
        silence(out_path, total_duration)
        return out_path

    # Satu klik dasar (template)
    import tempfile
    tmpdir = os.path.dirname(out_path) or "."
    base_click = os.path.join(tmpdir, "_click_base.wav")
    _make_click_wav(base_click, volume=1.0)

    # Hitung waktu tiap karakter muncul (mengikuti easing out_cubic di animasi)
    # di render_handwriting: typed_f = out_cubic(t) * n_chars, k = int(typed_f)
    # karakter ke-k muncul saat out_cubic(t) >= (k+1)/n_chars
    # jadi t_k = inverse_out_cubic((k+1)/n_chars) * typing_duration
    def inverse_out_cubic(y):
        # out_cubic(t) = 1 - (1-t)^3 = y  ->  (1-t)^3 = 1-y  ->  1-t = (1-y)^(1/3)
        return 1 - (1 - y) ** (1.0 / 3.0)

    # Klik hanya setiap 1-3 karakter (bukan setiap karakter)
    # agar tempo terasa seperti mesin ketik, bukan tembakan.
    import random as _rnd
    _rnd.seed(7)
    click_times = []
    k = 0
    while k < n_chars:
        y = (k + 1) / n_chars
        t = inverse_out_cubic(y) * typing_duration
        # Jitter ±15ms agar tidak terlalu presisi (lebih natural)
        jitter = _rnd.uniform(-0.015, 0.015)
        click_times.append(max(0.0, start_offset + t + jitter))
        # Lompat 1-3 karakter
        k += _rnd.choice([1, 2, 2, 3, 3, 3])

    # Bangun track: baca base click, salin ke posisi waktu dengan volume variasi
    import array
    import wave

    with wave.open(base_click, "rb") as wf:
        nframes = wf.getnframes()
        click_raw = wf.readframes(nframes)
        click_samples = array.array("h")
        click_samples.frombytes(click_raw)

    total_samples = int(total_duration * SR)
    track = array.array("h", [0] * total_samples)

    random.seed(1234)
    for t in click_times:
        sample_start = int(t * SR)
        if sample_start < 0 or sample_start >= total_samples:
            continue
        vol = click_volume * (1.0 - click_variation * random.random())
        for i, cs in enumerate(click_samples):
            idx = sample_start + i
            if idx >= total_samples:
                break
            # Mix (clamp)
            v = track[idx] + int(cs * vol)
            track[idx] = max(-32767, min(32767, v))

    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(track.tobytes())

    try:
        os.remove(base_click)
    except OSError:
        pass
    return out_path


def mix_audio(parts, out_path, listfile=None):
    """Mix beberapa track audio (narasi + BGM + klik) menjadi satu WAV.

    parts: list of (path, volume) — volume 0..1, narasi biasanya 1.0, BGM 0.2, klik 0.6
    """
    if not parts:
        raise ValueError("Tidak ada track untuk dimix")
    if len(parts) == 1:
        # Cukup salin
        import shutil
        shutil.copyfile(parts[0][0], out_path)
        return out_path

    # Bangun filter amix
    inputs = []
    for p, _ in parts:
        inputs.extend(["-i", p])

    filter_parts = []
    for i, (_, vol) in enumerate(parts):
        filter_parts.append(f"[{i}:a]volume={vol}[a{i}]")
    mix_inputs = "".join(f"[a{i}]" for i in range(len(parts)))
    filter_complex = (
        ";".join(filter_parts) +
        f";{mix_inputs}amix=inputs={len(parts)}:duration=longest:dropout_transition=0[out]"
    )

    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + [
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-ar", str(SR), "-ac", "1",
        out_path,
    ]
    _run(cmd)
    return out_path


def overlay_sfx(base_wav, events, out_wav, volume=1.0, max_len=4.0):
    """Tumpuk efek suara ke narasi pada waktu tertentu (narasi tidak dikecilkan).

    events: [(detik, path_audio)] atau [(detik, path_audio, gain, durasi)] atau [(..., durasi, kecepatan)].
    - gain (opsional, default 1): pengali volume khusus peristiwa itu (dikali `volume`).
    - kecepatan (opsional, default 1.0): mengubah nada sekaligus tempo klip (0.93-1.07 = variasi halus agar suara
      yang sama tidak terdengar identik tiap kali diputar).
    - durasi (opsional, detik): suara latar. Klip diulang (loop, sambungan dihaluskan) sampai durasi itu lalu
      dipudarkan di ujungnya. Tanpa durasi: klip diputar sekali, dipotong max_len detik.
    Hasil ditulis ke out_wav (mono, SR). Efek di luar durasi narasi dipotong."""
    import wave
    from array import array

    tmp = out_wav + ".base.wav"
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", base_wav, "-ac", "1", "-ar", str(SR),
          "-c:a", "pcm_s16le", tmp])
    with wave.open(tmp, "rb") as wf:
        samples = array("h")
        samples.frombytes(wf.readframes(wf.getnframes()))
    os.remove(tmp)

    cache = {}
    xf = int(0.04 * SR)          # sambungan loop: tumpang tindih 40 ms
    for ev in events:
        t, path = ev[0], ev[1]
        gain = float(ev[2]) if len(ev) > 2 and ev[2] is not None else 1.0
        dur = float(ev[3]) if len(ev) > 3 and ev[3] else None
        rate = float(ev[4]) if len(ev) > 4 and ev[4] else 1.0
        rate = max(0.5, min(2.0, rate))
        ckey = (path, round(rate, 3))
        if ckey not in cache:
            af = [] if abs(rate - 1.0) < 0.005 else ["-af", f"aresample={SR},asetrate={int(SR * rate)},aresample={SR}"]
            raw = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", path, *af, "-t", str(max(max_len, 8.0)), "-f", "s16le",
                 "-ac", "1", "-ar", str(SR), "-"],
                capture_output=True, check=True).stdout
            a = array("h")
            a.frombytes(raw[: len(raw) // 2 * 2])
            cache[ckey] = a
        clip = cache[ckey]
        if dur:
            want = int(dur * SR)
            buf = array("h")
            if len(clip) <= 2 * xf:
                buf = clip[:want]
            else:
                buf.extend(clip[:min(len(clip), want)])
                while len(buf) < want:                     # ulang klip dengan crossfade pendek
                    nxt = clip
                    for k in range(xf):
                        a_ = k / xf
                        base_i = len(buf) - xf + k
                        buf[base_i] = int(buf[base_i] * (1 - a_) + nxt[k] * a_)
                    buf.extend(nxt[xf:])
                buf = buf[:want]
            fade = min(len(buf) // 2, int(0.25 * SR))
            clip = array("h", buf)
            for k in range(fade):                          # pudar di ujung supaya tidak terpotong kasar
                clip[len(clip) - 1 - k] = int(clip[len(clip) - 1 - k] * (k / max(1, fade)))
        else:
            clip = clip[: int(max_len * SR)]
        start = max(0, int(round(t * SR)))
        n = min(len(clip), len(samples) - start)
        g = volume * gain
        for k in range(n):
            v = samples[start + k] + int(clip[k] * g)
            samples[start + k] = 32767 if v > 32767 else -32768 if v < -32768 else v

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(samples.tobytes())
    return out_wav
