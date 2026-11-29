"""Mode percakapan / podcast: banyak pembicara dalam satu scene (2 sampai MAX_SPEAKERS).

Penanda giliran bicara ditulis inline di teks scene:
  `[A] Halo semua. [B] Halo juga!`                     (dua suara, gaya lama)
  `[Budi] Halo. [Sinta] Hai! [Pak Joko] Selamat siang.` (pembicara bernama, bebas nama)
- teks sebelum penanda pertama dibaca suara A
- penanda TIDAK tampil di layar dan tidak dibaca TTS (teks tampilan = gabungan semua giliran)
- tiap giliran disintesis dengan suara pembicaranya, lalu disambung dengan jeda antar giliran
- Semua pembicara ([A], [B], dan nama lain) diatur lewat "pemeran" (cast, Tab Audio > Pemeran Dialog): suara dan intonasi
  pilihan pengguna per pembicara. Tanpa pilihan: [A] memakai suara utama, [B] pasangan otomatis dari suara utama, nama lain
  suara otomatis yang berbeda dari suara lain (deterministik menurut urutan muncul, tetap sama di semua scene).
Penanda bernama hanya dikenali bila teks scene DIAWALI penanda itu (atau memakai [A]/[B]), supaya tanda kurung biasa
seperti "[sumber]" di narasi tidak dianggap pembicara.
"""
import re

# Nama pembicara: diawali huruf, lalu huruf/angka/spasi/titik/apostrof/strip, maksimal 24 karakter.
MARK_RE = re.compile(r"\[\s*([^\W\d_][\w .'\-]{0,23}?)\s*\]\s*:?")
_LEGACY_RE = re.compile(r"\[\s*([AaBb])\s*\]")
TURN_GAP = 0.25   # detik hening antar giliran bicara (mode jeda "off")
MAX_SPEAKERS = 6

# Pasangan suara bila suara B tidak dipilih: suara lawan jenis dari keluarga yang sama (edge).
_EDGE_PAIR = {
    "ArdiNeural": "GadisNeural", "GadisNeural": "ArdiNeural",
    "GuyNeural": "JennyNeural", "JennyNeural": "GuyNeural", "AriaNeural": "GuyNeural",
    "ChristopherNeural": "AriaNeural", "EricNeural": "JennyNeural",
}
# Cadangan suara otomatis untuk pembicara ke-3 dst. Suara yang tidak ada di server dilewati render
# (main.py mencoba lagi dengan suara utama), jadi daftar ini aman walau sebagian tidak tersedia.
_EDGE_POOL = ("id-ID-ArdiNeural", "id-ID-GadisNeural",
              "en-US-AndrewMultilingualNeural", "en-US-AvaMultilingualNeural",
              "en-US-BrianMultilingualNeural", "en-US-EmmaMultilingualNeural")
_ESPEAK_POOL = ("id", "id+f3", "id+m3", "id+f2", "id+m5", "id+f4", "id+m7")


def canon(name):
    """Bentuk baku nama pembicara: 'a'/'b' -> 'A'/'B'; selain itu spasi dirapikan, huruf asli dipertahankan."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    return n.upper() if n.lower() in ("a", "b") else n


def key(name):
    """Kunci pencocokan nama (tak peka huruf besar/kecil): 'budi' == 'Budi'."""
    return canon(name).casefold()


def has_dialog(text):
    text = str(text or "")
    if _LEGACY_RE.search(text):
        return True
    return bool(MARK_RE.match(text.lstrip()))


def parse(text):
    """[(pembicara, teks giliran)]. Giliran kosong dibuang; giliran berurutan dari pembicara yang sama tetap dipisah
    (jeda singkat tetap wajar). Ejaan nama mengikuti kemunculan pertama ('budi' lalu 'Budi' -> keduanya 'budi')."""
    text = str(text or "")
    if not has_dialog(text):
        t = text.strip()
        return [("A", t)] if t else []
    out, pos, spk, seen = [], 0, "A", {"a": "A"}
    for m in MARK_RE.finditer(text):
        seg = text[pos:m.start()].strip()
        if seg:
            out.append((spk, seg))
        nm = canon(m.group(1))
        spk, pos = seen.setdefault(nm.casefold(), nm), m.end()
    seg = text[pos:].strip()
    if seg:
        out.append((spk, seg))
    return out


def display_text(segs):
    """Teks tampilan: semua giliran digabung tanpa penanda (jumlah token = jumlah token semua giliran)."""
    return " ".join(t for _s, t in segs)


def speakers_in(texts):
    """Daftar pembicara unik (urutan muncul pertama) dari kumpulan teks scene yang bermode percakapan."""
    out, seen = [], set()
    for t in texts:
        if not has_dialog(t):
            continue
        for spk, _ in parse(t):
            k = key(spk)
            if k not in seen:
                seen.add(k)
                out.append(spk)
    return out


def default_voice_b(voice_a, engine):
    """Suara B otomatis dari suara A. None bila tidak ada pasangan yang masuk akal (mis. gTTS)."""
    v = str(voice_a or "")
    if engine == "edge":
        head, _, tail = v.rpartition("-")
        if tail in _EDGE_PAIR:
            return f"{head}-{_EDGE_PAIR[tail]}"
    elif engine == "espeak":
        return v if "+" in v else v + "+f3"
    elif engine == "aistudio":
        from storyvid import aistudio_tts
        return aistudio_tts.default_voice_b(v)
    return None


def _pool(engine):
    if engine == "edge":
        return list(_EDGE_POOL)
    if engine == "espeak":
        return list(_ESPEAK_POOL)
    if engine == "aistudio":
        from storyvid import aistudio_tts
        # selang-seling perempuan/laki-laki supaya pembicara berurutan terdengar berbeda
        p = [k for k, v in aistudio_tts.VOICES.items() if v["gender"] == "P"]
        l = [k for k, v in aistudio_tts.VOICES.items() if v["gender"] == "L"]
        out = []
        for i in range(max(len(p), len(l))):
            out += [x[i] for x in (p, l) if i < len(x)]
        return out
    return []


def plan_cast(speakers, engine, voice_a, cast=None):
    """Suara tiap pembicara: {kunci: {"voice", "preset", "auto": bool}}.

    cast: {nama: {"voice": ..., "preset": ...}} pilihan pengguna (kunci tak peka huruf besar/kecil), termasuk A dan B.
    auto=True berarti suara bukan pilihan pengguna: A = suara utama, B = pasangan otomatis dari suara utama, nama lain =
    suara dari kolam engine yang belum dipakai pembicara lain. Kolam habis atau engine hanya punya satu suara (gTTS)
    -> memakai suara A (peringatan dicetak pemanggil)."""
    cast = {key(k): (v if isinstance(v, dict) else {}) for k, v in (cast or {}).items()}

    def chosen(k):
        return str((cast.get(k) or {}).get("voice") or "").strip()

    va = chosen("a") or str(voice_a)
    vb = chosen("b") or default_voice_b(voice_a, engine) or str(voice_a)
    used = {va, vb}
    named = [s for s in speakers if key(s) not in ("a", "b")]
    for s in named:      # pilihan pengguna dihitung dulu agar suara otomatis tidak menabraknya
        if chosen(key(s)):
            used.add(chosen(key(s)))
    pool = [v for v in _pool(engine) if v not in used]
    plan = {}
    for s in speakers:
        k = key(s)
        c = cast.get(k) or {}
        v = chosen(k)
        auto = not v
        if auto:
            if k == "a":
                v = va
            elif k == "b":
                v = vb
            else:
                v = pool.pop(0) if pool else str(voice_a)
        plan[k] = {"voice": v, "preset": str(c.get("preset") or "").strip(), "auto": auto}
    return plan


def turn_gap(prev_text, next_text, prev_spk, next_spk, index=0, scale=1.0, dynamic=True):
    """Jeda (detik) antara dua giliran bicara. Dinamis: pakai aturan jeda antar kalimat (tanda baca, panjang, dst.);
    ganti pembicara dipersingkat (balasan lebih cepat, terdengar seperti obrolan), pembicara sama memakai jeda penuh."""
    if not dynamic:
        return TURN_GAP
    from storyvid import assets
    g = assets.sentence_pause(prev_text, next_text, index, scale)
    if key(prev_spk) != key(next_spk):
        g *= 0.6
    return round(max(0.12, min(0.9, g)), 3)
