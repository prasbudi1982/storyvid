"""Preset intonasi suara TTS (formal, santai, horror, dst.).

Satu preset = parameter prosodi (kecepatan, nada, volume) + efek suara opsional.
Cara penerapannya per engine:
  - edge   : rate/pitch/volume dikirim ke server edge-tts (native; timestamp kata tetap akurat)
  - espeak : -s (kecepatan), -p (nada), -a (volume)
  - gtts   : tidak punya kontrol prosodi -> tempo/nada/volume diubah lewat ffmpeg setelah sintesis
  - fx     : efek yang TIDAK mengubah durasi (gema, bass, ...) dipasang lewat ffmpeg untuk semua engine
"""

import os

DEFAULT = "netral"

# rate/volume dalam persen relatif (+10 = 10% lebih cepat/keras), pitch dalam Hz relatif (edge-tts).
PRESETS = {
    "netral": {
        "label": "Netral", "desc": "Suara bawaan engine, tanpa perubahan.",
        "rate": 0, "pitch": 0, "volume": 0, "fx": "",
    },
    "formal": {
        "label": "Formal", "desc": "Tenang, jelas, sedikit lebih lambat dan rendah. Cocok presentasi dan edukasi.",
        "rate": -6, "pitch": -4, "volume": 0, "fx": "",
    },
    "santai": {
        "label": "Santai", "desc": "Akrab seperti ngobrol, tempo agak cepat, nada ringan.",
        "rate": 4, "pitch": 3, "volume": -5, "fx": "",
    },
    "ceria": {
        "label": "Ceria / Semangat", "desc": "Cepat, nada tinggi, energik. Cocok promosi dan motivasi.",
        "rate": 14, "pitch": 9, "volume": 8, "fx": "",
    },
    "berita": {
        "label": "Berita", "desc": "Tegas dan lugas seperti pembaca berita.",
        "rate": 7, "pitch": -2, "volume": 6, "fx": "",
    },
    "dongeng": {
        "label": "Dongeng", "desc": "Pelan dan hangat, nada sedikit naik seperti bercerita.",
        "rate": -10, "pitch": 4, "volume": 0, "fx": "",
    },
    "dramatis": {
        "label": "Dramatis", "desc": "Lambat, dalam, penuh tekanan. Cocok adegan emosional.",
        "rate": -12, "pitch": -7, "volume": 10, "fx": "aecho=0.8:0.4:45:0.12",
    },
    "sedih": {
        "label": "Sedih", "desc": "Pelan, nada turun, volume lembut.",
        "rate": -18, "pitch": -9, "volume": -10, "fx": "",
    },
    "tegang": {
        "label": "Tegang", "desc": "Cepat dan menekan, membangun suspense.",
        "rate": 13, "pitch": 2, "volume": 8, "fx": "",
    },
    "misterius": {
        "label": "Misterius", "desc": "Pelan, rendah, sedikit bergema.",
        "rate": -14, "pitch": -10, "volume": -8, "fx": "aecho=0.8:0.5:90:0.25",
    },
    "bisik": {
        "label": "Bisikan", "desc": "Lirih dan pelan, seperti berbisik.",
        "rate": -10, "pitch": -4, "volume": -35, "fx": "highpass=f=180",
    },
    "tenang": {
        "label": "Tenang / Meditasi", "desc": "Perlahan, halus, menenangkan seperti instruktur meditasi.",
        "rate": -14, "pitch": -4, "volume": -6, "fx": "",
    },
    "horror": {
        "label": "Horror", "desc": "Sangat lambat, sangat rendah, bas tebal dan gema seram.",
        "rate": -22, "pitch": -16, "volume": -5,
        "fx": "equalizer=f=150:width_type=h:width=200:g=4,aecho=0.8:0.6:70|140:0.35|0.2",
    },
}

# Intonasi untuk engine aistudio: deskripsi teks bebas (parameter `intonation`) + speed dari rate preset.
# Pitch/volume tidak dikirim (gateway tidak punya parameternya); efek fx tetap dipasang lewat ffmpeg.
AISTUDIO_INTONATION = {
    # nilai persis dari tabel "Preset Emosi" dokumen gateway
    "ceria": "Ceria, penuh semangat, dan antusias",
    "formal": "Formal, wibawa, dan profesional seperti pembaca berita",
    "berita": "Formal, wibawa, dan profesional seperti pembaca berita",
    "bisik": "Berbisik lembut, misterius, dan dramatis seperti cerita fantasi/ASMR",
    "santai": "Santai, hangat, ramah, dan bersahabat",
    "dramatis": "Ekspresif, dramatis, dengan intonasi emosi tinggi",
    "tenang": "Tenang, perlahan, halus, dan menenangkan seperti instruktur meditasi",
    # intonasi kustom (bebas deskripsi, gaya contoh dokumen)
    "dongeng": "Lembut mendongeng anak",
    "tegang": "Bicara cepat penuh ketegangan",
    "misterius": "Berbisik lembut, misterius, dan dramatis seperti cerita fantasi",
    "sedih": "Sedih, pelan, lirih, dan penuh perasaan",
    "horror": "Rendah, lambat, menyeramkan, dan dramatis seperti cerita horor",
}

_BASE_HZ = 200.0   # perkiraan nada dasar suara, untuk mengubah Hz relatif menjadi rasio (gTTS)


def names():
    return tuple(PRESETS)


def normalize(name):
    """Nama preset yang dikenal (huruf kecil), selain itu DEFAULT."""
    v = str(name or "").strip().lower()
    return v if v in PRESETS else DEFAULT


def is_neutral(name):
    return normalize(name) == DEFAULT


def listing():
    """Untuk dropdown frontend: [{id, label, desc}]."""
    return [{"id": k, "label": v["label"], "desc": v["desc"]} for k, v in PRESETS.items()]


def _sgn(n, unit):
    n = int(round(n))
    return f"{'+' if n >= 0 else '-'}{abs(n)}{unit}"


def edge_args(name):
    """Argumen edge_tts.Communicate: rate, volume, pitch (string bertanda, mis. '+10%', '-8Hz')."""
    p = PRESETS[normalize(name)]
    return {"rate": _sgn(p["rate"], "%"), "volume": _sgn(p["volume"], "%"), "pitch": _sgn(p["pitch"], "Hz")}


def espeak_args(name, base_wpm=175):
    """Argumen CLI espeak: ['-s', wpm, '-p', 0..99, '-a', 0..200]."""
    p = PRESETS[normalize(name)]
    wpm = max(80, min(450, round(base_wpm * (1 + p["rate"] / 100))))
    pit = max(0, min(99, round(50 + p["pitch"] * 1.5)))
    amp = max(10, min(200, round(100 * (1 + p["volume"] / 100))))
    return ["-s", str(wpm), "-p", str(pit), "-a", str(amp)]


def _atempo_chain(t):
    """atempo hanya menerima 0.5..2.0 per filter -> rantai bila perlu."""
    parts = []
    while t > 2.0:
        parts.append("atempo=2.0")
        t /= 2.0
    while t < 0.5:
        parts.append("atempo=0.5")
        t /= 0.5
    parts.append(f"atempo={t:.4f}")
    return parts


def prosody_filter(name):
    """Filter ffmpeg tempo + nada + volume untuk engine tanpa kontrol prosodi (gTTS). '' bila netral."""
    p = PRESETS[normalize(name)]
    if not (p["rate"] or p["pitch"] or p["volume"]):
        return ""
    tempo = 1 + p["rate"] / 100
    ratio = max(0.5, (_BASE_HZ + p["pitch"]) / _BASE_HZ)
    parts = []
    if p["pitch"]:
        # asetrate mengubah nada sekaligus tempo; atempo mengembalikan ke tempo yang diinginkan
        parts += ["aresample=44100", f"asetrate={44100 * ratio:.1f}", "aresample=44100"]
        parts += _atempo_chain(tempo / ratio)
    elif p["rate"]:
        parts += _atempo_chain(tempo)
    if p["volume"]:
        parts.append(f"volume={max(0.05, 1 + p['volume'] / 100):.3f}")
    return ",".join(parts)


def fx_filter(name):
    """Efek yang tidak mengubah durasi (aman untuk timestamp kata edge-tts). '' bila tidak ada."""
    return PRESETS[normalize(name)]["fx"]


def aistudio_args(name):
    """Argumen untuk aistudio_tts.synthesize: {'intonation': str|None, 'speed': float}."""
    n = normalize(name)
    if n == DEFAULT:
        return {"intonation": None, "speed": 1.0}
    speed = max(0.6, min(1.6, 1 + PRESETS[n]["rate"] / 100))
    # Teks intonasi dikirim ke gateway hanya bila AISTUDIO_INTONATION=1. Default MATI: pada tes nyata gateway
    # membacakan teks intonasi itu (bahkan hanya itu, narasi tidak terucap). Kecepatan dan efek tetap berlaku.
    use = os.environ.get("AISTUDIO_INTONATION", "").strip().lower() in ("1", "on", "true", "ya")
    return {"intonation": AISTUDIO_INTONATION.get(n) if use else None, "speed": round(speed, 2)}
