"""TTS via gTTS (Google Translate), edge-tts (dengan timestamp kata asli), espeak, atau dummy.

Timing kata (untuk karaoke) dihitung di align_words():
  1. edge-tts      -> pakai WordBoundary asli dari server (paling akurat)
  2. engine lain   -> tambatkan awal tiap kalimat ke jeda hening di audio, lalu bagi waktu
                      kata di dalam kalimat menurut panjang kata & tanda baca.
"""
import asyncio
import hashlib
import json
import os
import re
import subprocess
import threading

from storyvid import aistudio_tts, tts_presets


def _key(text, voice):
    return hashlib.md5(f"{voice}|{text}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------- bobot kata
def _weight(tok, last_in_sentence=False):
    core = tok.strip(".,;:!?\"'()-\u2026\u201c\u201d")
    n = len(core) + 2  # +2: napas antar kata
    if not last_in_sentence:  # jeda akhir kalimat sudah dikeluarkan dari segmen
        if tok.rstrip("\"\u201d)").endswith((".", "!", "?", "\u2026")):
            n += 6
        elif tok.rstrip("\"\u201d)").endswith((",", ";", ":")):
            n += 3
    return n


def _spread(tokens, t0, t1, last_is_sentence_end=True):
    """Bagi [t0, t1] ke token menurut bobot -> list (start, end)."""
    if not tokens:
        return []
    t1 = max(t1, t0 + 0.05 * len(tokens))
    ws = [_weight(t, last_in_sentence=(last_is_sentence_end and k == len(tokens) - 1))
          for k, t in enumerate(tokens)]
    step = (t1 - t0) / sum(ws)
    out, t = [], t0
    for w in ws:
        out.append((t, t + w * step))
        t += w * step
    return out


def even_words(text, total_dur):
    """Perkiraan waktu kata merata menurut bobot (dipakai tes & fallback)."""
    ws = text.split()
    return [{"text": w, "start": a, "end": b}
            for w, (a, b) in zip(ws, _spread(ws, 0.0, max(total_dur, 0.1)))]


# ---------------------------------------------------------------- penyelarasan
def words_from_boundaries(tokens, boundaries):
    """Petakan WordBoundary asli (edge-tts) ke token kita, per huruf/angka.

    Tahan terhadap perbedaan pemecahan kata (mis. "ini?" vs "ini", "3,5" vs "3" "5").
    None jika boundary kosong / tidak cocok."""
    if not boundaries:
        return None
    letters = []  # (waktu_awal, waktu_akhir) per huruf/angka dari server
    for b in boundaries:
        n = sum(1 for ch in str(b.get("text", "")) if ch.isalnum())
        if n == 0:
            continue
        st, en = float(b["start"]), float(b["end"])
        step = (en - st) / n
        letters.extend((st + k * step, st + (k + 1) * step) for k in range(n))
    counts = [sum(1 for ch in t if ch.isalnum()) for t in tokens]
    total = sum(counts)
    if not letters or total == 0:
        return None
    if abs(len(letters) - total) > max(3, 0.25 * total):  # teks server beda jauh dari teks kita
        return None
    out, pos = [], 0
    for c in counts:
        if c == 0:
            out.append(None)
            continue
        a = min(pos, len(letters) - 1)
        b = min(pos + c - 1, len(letters) - 1)
        out.append((letters[a][0], letters[b][1]))
        pos += c
    # token tanpa huruf (mis. "—"): ikut waktu tetangga
    for i, v in enumerate(out):
        if v is None:
            prev = next((out[j] for j in range(i - 1, -1, -1) if out[j]), None)
            nxt = next((out[j] for j in range(i + 1, len(out)) if out[j]), None)
            t = prev[1] if prev else (nxt[0] if nxt else 0.0)
            out[i] = (t, t)
    return out


def _pick_sentence_gaps(ranges, tokens, gaps, sp_start, sp_end):
    """Pilih (k-1) jeda hening sebagai batas kalimat (DP: durasi kalimat ~ bobot teks,
    jeda lebih panjang lebih disukai). Return list (awal_jeda, akhir_jeda) berurut, atau None."""
    k = len(ranges)
    if k <= 1:
        return []
    if len(gaps) < k - 1:
        return None
    total = max(sp_end - sp_start, 0.1)
    sw = [sum(_weight(t) for t in tokens[s:e + 1]) for s, e in ranges]
    exp = [w / sum(sw) * total for w in sw]
    g = len(gaps)
    mid = [(a + b) / 2 for a, b in gaps]
    INF = float("inf")
    # dp[j][i]: biaya terbaik bila batas ke-j memakai jeda i
    dp = [[INF] * g for _ in range(k - 1)]
    prv = [[-1] * g for _ in range(k - 1)]
    for i in range(g):
        d = mid[i] - sp_start
        dp[0][i] = (d - exp[0]) ** 2 / max(exp[0], 0.3) - 3.0 * (gaps[i][1] - gaps[i][0])
    for j in range(1, k - 1):
        for i in range(g):
            for p in range(i):
                if dp[j - 1][p] == INF:
                    continue
                d = mid[i] - mid[p]
                c = dp[j - 1][p] + (d - exp[j]) ** 2 / max(exp[j], 0.3) - 3.0 * (gaps[i][1] - gaps[i][0])
                if c < dp[j][i]:
                    dp[j][i], prv[j][i] = c, p
    best, bi = INF, -1
    for i in range(g):
        if dp[k - 2][i] == INF:
            continue
        d = sp_end - mid[i]
        c = dp[k - 2][i] + (d - exp[k - 1]) ** 2 / max(exp[k - 1], 0.3)
        if c < best:
            best, bi = c, i
    if bi < 0:
        return None
    chosen, j, i = [], k - 2, bi
    while j >= 0 and i >= 0:
        chosen.append(gaps[i])
        i = prv[j][i]
        j -= 1
    return chosen[::-1]


def _spread_sentence(toks, t0, t1, gaps, last_is_sentence_end=True):
    """Bagi waktu satu kalimat; jeda koma di dalam kalimat dipakai sebagai tambatan tambahan."""
    commas = [k for k, t in enumerate(toks[:-1])
              if t.rstrip("\"\u201d)").endswith((",", ";", ":"))]
    inner = [g for g in gaps if g[0] > t0 + 0.05 and g[1] < t1 - 0.05]
    if commas and len(inner) >= len(commas):
        inner = sorted(sorted(inner, key=lambda g: g[1] - g[0], reverse=True)[:len(commas)])
        out, a, ts = [], 0, t0
        for k, g in zip(commas, inner):
            out += _spread(toks[a:k + 1], ts, g[0], last_is_sentence_end=True)
            a, ts = k + 1, g[1]
        out += _spread(toks[a:], ts, t1, last_is_sentence_end=last_is_sentence_end)
        return out
    return _spread(toks, t0, t1, last_is_sentence_end=last_is_sentence_end)


def align_words(tokens, ranges, sp_start, sp_end, gaps=None, boundaries=None):
    """Waktu (start, end) tiap token, relatif ke awal file audio (belum digeser kartu judul).

    tokens: teks tampilan per token; ranges: [(awal, akhir)] kalimat (assets.sentence_ranges).
    """
    n = len(tokens)
    if n == 0:
        return []
    real = words_from_boundaries(tokens, boundaries)
    if real:
        return real
    sp_end = max(sp_end, sp_start + 0.1)
    ranges = ranges or [(0, n - 1)]
    cuts = _pick_sentence_gaps(ranges, tokens, gaps or [], sp_start, sp_end)
    out = [None] * n
    for si, (s, e) in enumerate(ranges):
        t0 = sp_start if si == 0 or not cuts else cuts[si - 1][1]
        t1 = sp_end if si == len(ranges) - 1 or not cuts else cuts[si][0]
        if not cuts and len(ranges) > 1:
            # tanpa jeda yang bisa dipakai: bagi merata menurut bobot kalimat
            sw = [sum(_weight(t) for t in tokens[a:b + 1]) for a, b in ranges]
            tot, acc = sum(sw), sum(sw[:si])
            t0 = sp_start + (sp_end - sp_start) * acc / tot
            t1 = sp_start + (sp_end - sp_start) * (acc + sw[si]) / tot
        seg = _spread_sentence(tokens[s:e + 1], t0, t1, gaps or [],
                               last_is_sentence_end=(si < len(ranges) - 1))
        out[s:e + 1] = seg
    return out


# ---------------------------------------------------------------- engine
def _dummy(text, path):
    dur = max(1.0, 0.32 * len(text.split()))
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", f"sine=frequency=220:duration={dur}", path],
        check=True)
    return []


def _gtts(text, lang, path):
    """TTS via Google Translate (gTTS). Tidak ada timestamp per kata."""
    from gtts import gTTS
    gTTS(text=text, lang=lang).save(path)
    return []


# ---------------------------------------------------------------- kunci bahasa (suara Multilingual)
# Suara Multilingual menebak bahasa dari teks, jadi kalimat pendek / kata asing bisa membuat kalimat
# Indonesia dibaca berlogat Inggris. Solusi: bungkus teks dengan <lang xml:lang="id-ID"> di SSML.
# Atur lewat env STORYVID_EDGE_LANG (kosong = nonaktif, perilaku lama).
_EDGE_LANG = os.environ.get("STORYVID_EDGE_LANG", "id-ID").strip()
_LANG_RE = re.compile(r"[a-z]{2,3}-[A-Za-z]{2,4}")
_tl = threading.local()
_lang_patch = {"done": False, "ok": False}


def edge_lang_for(voice):
    """Kode bahasa yang dikunci untuk suara ini, atau '' (bukan Multilingual / dinonaktifkan)."""
    if "Multilingual" in str(voice or "") and _LANG_RE.fullmatch(_EDGE_LANG):
        return _EDGE_LANG
    return ""


def _lock_lang(ssml, lang):
    """Sisipkan xml:lang=lang pada <speak> dan bungkus isi <voice> dengan <lang>."""
    if not lang or "<lang " in ssml:
        return ssml
    ssml = re.sub(r"(<speak\b[^>]*?xml:lang=)(['\"])[^'\"]*\2",
                  lambda m: f"{m.group(1)}{m.group(2)}{lang}{m.group(2)}", ssml, count=1)
    ssml = re.sub(r"<voice\b[^>]*>", lambda m: f"{m.group(0)}<lang xml:lang='{lang}'>", ssml, count=1)
    i = ssml.rfind("</voice>")
    if i >= 0:
        ssml = ssml[:i] + "</lang>" + ssml[i:]
    return ssml


def _install_lang_patch():
    """Bungkus edge_tts.communicate.mkssml (sekali). Tidak bergantung pada signature mkssml
    antar versi: hanya mengubah string SSML hasilnya. False bila fungsi tidak ditemukan."""
    if _lang_patch["done"]:
        return _lang_patch["ok"]
    _lang_patch["done"] = True
    try:
        from edge_tts import communicate as _c
        orig = _c.mkssml
    except Exception:  # noqa: BLE001
        print("[tts] peringatan: edge_tts.communicate.mkssml tidak ditemukan, kunci bahasa tidak aktif", flush=True)
        return False

    def mk(*a, **k):
        out = orig(*a, **k)
        lang = getattr(_tl, "lang", "")
        if lang and isinstance(out, str):
            return _lock_lang(out, lang)
        return out

    _c.mkssml = mk
    _lang_patch["ok"] = True
    return True


def _edge_tts(text, voice, path, preset="netral"):
    """TTS via edge-tts (online, gratis). Mengembalikan WordBoundary asli:
    [{"text", "start", "end"}] dalam detik, relatif ke awal audio.
    preset: intonasi (rate/pitch/volume) dikirim ke server, jadi timestamp kata tetap akurat."""
    import edge_tts

    bounds = []
    pro = {} if tts_presets.is_neutral(preset) else tts_presets.edge_args(preset)

    async def _run():
        try:
            comm = edge_tts.Communicate(text, voice, boundary="WordBoundary", **pro)
        except TypeError:  # edge-tts lama: WordBoundary sudah default
            comm = edge_tts.Communicate(text, voice, **pro)
        with open(path, "wb") as f:
            async for chunk in comm.stream():
                typ = chunk.get("type")
                if typ == "audio":
                    f.write(chunk["data"])
                elif typ == "WordBoundary":
                    off, dur = chunk["offset"] / 1e7, chunk["duration"] / 1e7
                    bounds.append({"text": chunk.get("text", ""), "start": off, "end": off + dur})

    lang = edge_lang_for(voice)
    if lang and _install_lang_patch():
        _tl.lang = lang
        try:
            asyncio.run(_run())
            return bounds
        except Exception as e:  # noqa: BLE001  server menolak SSML berlang -> ulangi tanpa kunci
            print(f"[tts] kunci bahasa {lang} gagal ({type(e).__name__}: {e}); ulangi tanpa kunci", flush=True)
            bounds.clear()
        finally:
            _tl.lang = ""
    asyncio.run(_run())
    return bounds


def _espeak(text, voice, path, preset="netral"):
    """TTS via eSpeak (offline). voice contoh: 'id', 'en+m1'."""
    pro = [] if tts_presets.is_neutral(preset) else tts_presets.espeak_args(preset)
    subprocess.run(["espeak", "-v", voice, *pro, "-w", path, text], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return []


def _aistudio(text, voice, path, preset="netral"):
    """TTS via gateway AI Studio (online, berbayar kredit). Tanpa timestamp kata -> boundaries kosong."""
    aistudio_tts.synthesize(text, voice, path, **tts_presets.aistudio_args(preset))
    return []


def _postprocess(path, afilter):
    """Jalankan filter audio ffmpeg pada file hasil TTS (ditimpa di tempat)."""
    if not afilter:
        return
    base, ext = os.path.splitext(path)
    tmp = base + ".fx" + ext
    codec = ["-c:a", "libmp3lame", "-q:a", "2"] if ext == ".mp3" else ["-c:a", "pcm_s16le"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-af", afilter, *codec, tmp],
                   check=True)
    os.replace(tmp, path)


def _paths(text, voice, cache_dir, dummy, engine, gtts_lang, preset):
    """Satu sumber kunci cache TTS: (voice, gtts_lang, dummy, preset, path_audio, path_boundaries)."""
    dummy = dummy or engine == "dummy"
    preset = tts_presets.normalize(preset)
    if dummy:
        preset = tts_presets.DEFAULT
    if engine == "aistudio" and not dummy:
        voice = aistudio_tts.normalize_voice(voice)   # suara engine lain (edge/gTTS) -> suara bawaan aistudio
    if engine == "gtts" and not dummy:
        # gTTS tidak punya "suara", hanya bahasa: pakai kode bahasa dari pilihan suara UI (id/en),
        # sama persis untuk tombol tes suara dan generate video.
        if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", str(voice or "")):
            gtts_lang = voice
        tag = f"gtts|{gtts_lang}"
    else:
        tag = f"{engine}|{voice}" if not dummy else "dummy"
        if engine == "aistudio" and not dummy:
            tag += "|v4"      # buang cache lama yang audionya ikut membacakan teks intonasi
    if engine == "edge" and not dummy and edge_lang_for(voice):
        tag += f"|lang:{edge_lang_for(voice)}"   # suara Multilingual: audio lama (tanpa kunci bahasa) tidak dipakai lagi
    if not tts_presets.is_neutral(preset):
        tag += f"|tone:{preset}"      # preset netral memakai kunci lama -> cache lama tetap terpakai
    k = _key(text, tag)
    ext = ".wav" if dummy or engine in ("espeak", "aistudio") else ".mp3"
    apath = os.path.join(cache_dir, k + ext)
    jpath = os.path.join(cache_dir, k + ".bnd.json")
    return voice, gtts_lang, dummy, preset, apath, jpath


def is_cached(text, voice, cache_dir, dummy=False, engine="gtts", gtts_lang="id", preset="netral"):
    """True bila synth() dengan argumen yang sama akan memakai cache (tanpa memanggil engine)."""
    _v, _l, dummy, _p, apath, jpath = _paths(text, voice, cache_dir, dummy, engine, gtts_lang, preset)
    if not (os.path.exists(apath) and os.path.getsize(apath) > 0):
        return False
    return os.path.exists(jpath) or engine != "edge" or dummy


def synth(text, voice, cache_dir, dummy=False, engine="gtts", gtts_lang="id", preset="netral"):
    """Return (path_audio, boundaries). boundaries = WordBoundary asli (edge) atau [].

    preset: intonasi suara (lihat tts_presets: formal, santai, horror, ...). Netral = perilaku lama.
    Hasil di-cache menurut teks+suara+engine+preset. Timing kata TIDAK disimpan di cache
    (dihitung ulang oleh align_words dari teks & audio), jadi aman jika teks/penanda berubah.
    """
    os.makedirs(cache_dir, exist_ok=True)
    voice, gtts_lang, dummy, preset, apath, jpath = _paths(text, voice, cache_dir, dummy, engine, gtts_lang, preset)
    if os.path.exists(apath) and os.path.getsize(apath) > 0:
        if os.path.exists(jpath):
            try:
                with open(jpath, encoding="utf-8") as f:
                    return apath, json.load(f)
            except (OSError, ValueError):
                pass
        elif engine != "edge" or dummy:
            return apath, []
    if dummy:
        bounds = _dummy(text, apath)
    elif engine == "espeak":
        bounds = _espeak(text, voice, apath, preset)
    elif engine == "gtts":
        bounds = _gtts(text, gtts_lang, apath)
    elif engine == "edge":
        bounds = _edge_tts(text, voice, apath, preset)
    elif engine == "aistudio":
        bounds = _aistudio(text, voice, apath, preset)
    else:
        raise ValueError(f"Engine TTS tidak dikenal: {engine}")
    if not os.path.exists(apath) or os.path.getsize(apath) == 0:
        raise RuntimeError(f"TTS ({engine}) tidak menghasilkan audio.")
    if not dummy and not tts_presets.is_neutral(preset):
        parts = []
        if engine == "gtts":      # gTTS tidak punya prosodi: tempo/nada/volume lewat ffmpeg
            parts.append(tts_presets.prosody_filter(preset))
        parts.append(tts_presets.fx_filter(preset))   # efek tanpa ubah durasi (gema, bass, ...)
        _postprocess(apath, ",".join(x for x in parts if x))
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(bounds, f)
    return apath, bounds
