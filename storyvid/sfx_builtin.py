"""Efek suara transisi bawaan.

Disintesis dengan matematika murni (tanpa file/aset eksternal, tanpa numpy), mono 16-bit SR 24000 Hz.
File WAV dibuat sekali di <folder kode>/cache/sfx_builtin/ lalu dipakai ulang oleh semua projek.
Nama efek berawalan "bawaan-" supaya tidak bentrok dengan file unggahan pengguna.
"""
import math
import os
import random
import wave
from array import array

SR = 24000
CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "sfx_builtin")
PREFIX = "bawaan-"


def _n(dur):
    return max(1, int(SR * dur))


def _whoosh():
    """Desis angin: noise yang makin cerah lalu mereda. Cocok untuk slide / cover / wipe."""
    n, rng, lp, out = _n(0.8), random.Random(11), 0.0, []
    for i in range(n):
        t = i / n
        a = 0.03 + 0.55 * t ** 1.3
        lp += a * (rng.uniform(-1, 1) - lp)
        out.append(lp * (math.sin(math.pi * t) ** 1.4))
    return out


def _swipe():
    """Sapuan cepat dan tajam (band-pass naik). Cocok untuk perpindahan antar kalimat."""
    n, rng, f, s, out = _n(0.28), random.Random(7), 0.0, 0.0, []
    for i in range(n):
        t = i / n
        af = 0.12 + 0.7 * t
        x = rng.uniform(-1, 1)
        f += af * (x - f)
        s += 0.06 * (x - s)
        out.append((f - s) * min(1.0, t * 25) * (1 - t) ** 2)
    return out


def _pop():
    """Letupan kecil yang lembut. Cocok untuk fade / blur / pergantian frame."""
    n, ph, out = _n(0.16), 0.0, []
    for i in range(n):
        t = i / SR
        ph += 2 * math.pi * (160 + 560 * math.exp(-t * 28)) / SR
        out.append(math.sin(ph) * math.exp(-t * 20))
    return out


def _ding():
    """Lonceng pendek. Cocok untuk judul scene dan pembuka video."""
    n, out = _n(1.2), []
    parts = ((880.0, 1.0, 3.2), (1760.0, 0.45, 5.0), (2637.0, 0.22, 7.5))
    for i in range(n):
        t = i / SR
        v = sum(a * math.sin(2 * math.pi * f * t) * math.exp(-d * t) for f, a, d in parts)
        out.append(v * min(1.0, t * 400))
    return out


def _click():
    """Klik singkat. Cocok untuk transisi cepat atau 'none'."""
    n, rng, out = _n(0.06), random.Random(3), []
    for i in range(n):
        t = i / SR
        out.append(rng.uniform(-1, 1) * math.exp(-t * 260) * 0.6 + math.sin(2 * math.pi * 1800 * t) * math.exp(-t * 320))
    return out


def _thud():
    """Dentum rendah. Cocok untuk zoom / dip ke hitam / kesan berat."""
    n, rng, ph, lp, out = _n(0.55), random.Random(5), 0.0, 0.0, []
    for i in range(n):
        t = i / SR
        ph += 2 * math.pi * (38 + 90 * math.exp(-t * 6)) / SR
        lp += 0.08 * (rng.uniform(-1, 1) - lp)
        out.append(math.sin(ph) * math.exp(-t * 7) + lp * math.exp(-t * 60) * 1.5)
    return out


def _sparkle():
    """Kerlip nada tinggi berurutan. Cocok untuk flash / circle / efek ajaib."""
    n = _n(0.9)
    out = [0.0] * n
    for k, f in enumerate((2093.0, 2637.0, 3136.0, 3951.0, 3136.0, 4186.0)):
        s0 = int(k * 0.1 * SR)
        for i in range(s0, min(n, s0 + int(0.32 * SR))):
            t = (i - s0) / SR
            env = min(1.0, t * 300) * math.exp(-t * 13)
            out[i] += (math.sin(2 * math.pi * f * t) + 0.3 * math.sin(4 * math.pi * f * t)) * env
    return out


def _rise():
    """Nada naik menegang. Cocok sebelum judul muncul atau transisi zoom masuk."""
    n, ph, out = _n(0.9), 0.0, []
    for i in range(n):
        t = i / n
        ph += 2 * math.pi * 250 * (1400 / 250) ** t / SR
        out.append(math.sin(ph) * (t ** 1.6) * (1.0 if t < 0.9 else (1 - t) * 10))
    return out


# ---- Efek suara untuk animasi area AI (uap, hujan, angin, air, denyut cahaya) ----
# Suara latar (ambient) dibuat sebentar lalu diulang (loop) oleh audio.overlay_sfx selama efeknya tampil.

def _hiss():
    """Desis uap: noise halus bernada tinggi, volumenya naik turun pelan. Cocok untuk kopi panas / asap."""
    n, rng, lp, out = _n(2.5), random.Random(21), 0.0, []
    for i in range(n):
        t = i / SR
        x = rng.uniform(-1, 1)
        lp += 0.18 * (x - lp)
        out.append((x - lp) * (0.55 + 0.25 * math.sin(2 * math.pi * 0.8 * t)))
    return out


def _rain():
    """Hujan: gemericik noise rapat dan tetesan acak. Cocok untuk hujan di jendela."""
    n, rng, lp, out = _n(3.0), random.Random(22), 0.0, []
    for i in range(n):
        x = rng.uniform(-1, 1)
        lp += 0.35 * (x - lp)
        v = (x - lp) * 0.5
        if rng.random() < 0.0016:                      # tetesan tajam sesekali
            v += rng.uniform(0.5, 1.0) * rng.choice((-1, 1))
        out.append(v)
    return out


def _wind():
    """Angin lembut: noise rendah dengan naik turun lambat. Cocok untuk daun bergoyang / salju."""
    n, rng, lp1, lp2, out = _n(3.0), random.Random(23), 0.0, 0.0, []
    for i in range(n):
        t = i / SR
        x = rng.uniform(-1, 1)
        lp1 += 0.05 * (x - lp1)
        lp2 += 0.012 * (x - lp2)
        gust = 0.5 + 0.5 * math.sin(2 * math.pi * 0.33 * t) * math.sin(2 * math.pi * 0.2 * t + 1.0)
        out.append((lp1 * 1.4 + lp2 * 2.5) * (0.35 + 0.65 * gust))
    return out


def _water():
    """Riak air: gelembung kecil bernada naik di waktu acak. Cocok untuk laut / danau / kolam."""
    n, rng = _n(2.5), random.Random(24)
    out = [0.0] * n
    for _ in range(9):
        s0, f0 = rng.randrange(0, int(n * 0.9)), rng.uniform(380, 900)
        amp = rng.uniform(0.35, 0.8)
        for i in range(s0, min(n, s0 + int(0.22 * SR))):
            t = (i - s0) / SR
            out[i] += amp * math.sin(2 * math.pi * (f0 * t + 1400 * t * t)) * math.exp(-t * 22)
    lp = 0.0
    for i in range(n):
        lp += 0.03 * (rng.uniform(-1, 1) - lp)
        out[i] += lp * 0.9
    return out


def _hum():
    """Dengung berdenyut: nada rendah dengan denyut 4 kali per detik. Cocok untuk lampu / api / layar menyala."""
    n, out = _n(2.0), []
    for i in range(n):
        t = i / SR
        tone = math.sin(2 * math.pi * 110 * t) + 0.5 * math.sin(2 * math.pi * 220 * t) + 0.25 * math.sin(2 * math.pi * 330 * t)
        out.append(tone * (0.55 + 0.45 * math.sin(2 * math.pi * 4 * t)))
    return out


# ---- Pustaka tambahan: suara latar dan efek dampak untuk suasana cerita ----
def _thunder():
    """Guntur: gemuruh rendah yang menyusut perlahan."""
    n, rng, lp, out = _n(2.6), random.Random(31), 0.0, []
    for i in range(n):
        t = i / SR
        lp += 0.02 * (rng.uniform(-1, 1) - lp)
        out.append(lp * 4.0 * min(1.0, t * 8) * math.exp(-t * 1.3) * (0.7 + 0.3 * math.sin(2 * math.pi * 7 * t)))
    return out


def _birds():
    """Kicau burung: cicit nada tinggi naik-turun di waktu acak."""
    n, rng = _n(3.0), random.Random(32)
    out = [0.0] * n
    for _ in range(7):
        s0, f0 = rng.randrange(0, int(n * 0.85)), rng.uniform(2200, 4200)
        for k in range(rng.randint(2, 4)):
            b0 = s0 + int(k * 0.11 * SR)
            for i in range(b0, min(n, b0 + int(0.08 * SR))):
                t = (i - b0) / SR
                out[i] += math.sin(2 * math.pi * (f0 + 900 * math.sin(2 * math.pi * 18 * t)) * t) * math.sin(math.pi * t / 0.08) * 0.7
    return out


def _crickets():
    """Jangkrik malam: denyut nada ~4.5 kHz berirama cepat. Perulangan mulus."""
    n, out = _n(2.0), []
    for i in range(n):
        t = i / SR
        gate = 1.0 if (t * 12) % 1.0 < 0.55 else 0.0
        out.append(math.sin(2 * math.pi * 4500 * t) * gate * (0.5 + 0.5 * math.sin(2 * math.pi * 3 * t)) ** 0.5)
    return out


def _fire():
    """Api unggun: desis lembut dengan letupan kecil acak."""
    n, rng, lp, out = _n(3.0), random.Random(33), 0.0, []
    for i in range(n):
        x = rng.uniform(-1, 1)
        lp += 0.12 * (x - lp)
        v = (x - lp) * 0.35 + lp * 0.25
        if rng.random() < 0.0009:
            v += rng.uniform(0.6, 1.0) * rng.choice((-1, 1))
        out.append(v)
    return out


def _waves():
    """Ombak pantai: desir noise yang naik lalu surut tiap ~3 detik."""
    n, rng, lp, out = _n(3.0), random.Random(34), 0.0, []
    for i in range(n):
        t = i / SR
        lp += 0.06 * (rng.uniform(-1, 1) - lp)
        out.append(lp * 2.2 * (0.15 + 0.85 * math.sin(math.pi * t / 3.0) ** 2))
    return out


def _boom():
    """Dentuman dampak besar: bass jatuh dengan ledakan noise singkat. Cocok untuk kejutan / ledakan."""
    n, rng, ph, out = _n(1.4), random.Random(35), 0.0, []
    for i in range(n):
        t = i / SR
        ph += 2 * math.pi * (30 + 120 * math.exp(-t * 9)) / SR
        out.append(math.sin(ph) * math.exp(-t * 3.2) + rng.uniform(-1, 1) * math.exp(-t * 28) * 0.8)
    return out


def _glitch():
    """Gangguan digital: potongan noise dan nada patah-patah. Cocok untuk teknologi / peringatan."""
    n, rng, out = _n(0.5), random.Random(36), []
    f, hold = 800.0, 0
    for i in range(n):
        if hold <= 0:
            f, hold = rng.choice((300, 700, 1500, 2600, 4000)), rng.randint(300, 1800)
        hold -= 1
        t = i / SR
        out.append((math.copysign(1, math.sin(2 * math.pi * f * t)) * 0.4 + rng.uniform(-1, 1) * 0.3) * (1 - i / n))
    return out


def _shutter():
    """Rana kamera: dua klik mekanis cepat."""
    n, rng = _n(0.35), random.Random(37)
    out = [0.0] * n
    for s0 in (0.0, 0.12):
        for i in range(int(s0 * SR), min(n, int((s0 + 0.05) * SR))):
            t = (i / SR) - s0
            out[i] += (rng.uniform(-1, 1) * 0.7 + math.sin(2 * math.pi * 1200 * t)) * math.exp(-t * 90)
    return out


def _page():
    """Balik halaman: desir kertas singkat."""
    n, rng, lp, out = _n(0.5), random.Random(38), 0.0, []
    for i in range(n):
        t = i / n
        x = rng.uniform(-1, 1)
        lp += 0.4 * (x - lp)
        out.append((x - lp) * math.sin(math.pi * t) ** 1.5)
    return out


def _heartbeat():
    """Detak jantung dua kali (lub-dub), cocok untuk tegang / romantis."""
    n = _n(1.6)
    out = [0.0] * n
    for s0 in (0.0, 0.22, 0.8, 1.02):
        for i in range(int(s0 * SR), min(n, int((s0 + 0.16) * SR))):
            t = (i / SR) - s0
            out[i] += math.sin(2 * math.pi * 55 * t) * math.exp(-t * 22) * (1.0 if s0 in (0.0, 0.8) else 0.7)
    return out


def _bubble():
    """Gelembung: pop air tunggal bernada naik."""
    n, out = _n(0.25), []
    for i in range(n):
        t = i / SR
        out.append(math.sin(2 * math.pi * (500 * t + 3500 * t * t)) * math.exp(-t * 18))
    return out


def _chime():
    """Lonceng angin lembut: tiga nada pentatonik berurutan. Cocok untuk akhir scene, ketenangan, keajaiban lembut."""
    n = _n(1.8)
    out = [0.0] * n
    for k, f in enumerate((1318.5, 1568.0, 1975.5)):
        s0 = int(k * 0.22 * SR)
        for i in range(s0, n):
            t = (i - s0) / SR
            out[i] += math.sin(2 * math.pi * f * t) * math.exp(-t * 3.5) * min(1.0, t * 500)
    return out


def _fall():
    """Nada turun: kekecewaan / jatuh / akhir. Kebalikan 'rise'."""
    n, ph, out = _n(0.8), 0.0, []
    for i in range(n):
        t = i / n
        ph += 2 * math.pi * 900 * (120 / 900) ** t / SR
        out.append(math.sin(ph) * (1 - t) ** 1.2 * min(1.0, t * 30))
    return out


# ---- Pustaka tambahan 2: variasi suasana (rumah tua, langkah, ketukan, lonceng, malam hutan, tepuk tangan, ...) ----

def _drip():
    """Tetesan air: dua 'plop' bernada turun, jeda tak sama."""
    n = _n(1.4)
    out = [0.0] * n
    for s0, f0 in ((0.05, 1500.0), (0.72, 1250.0)):
        for i in range(int(s0 * SR), min(n, int((s0 + 0.22) * SR))):
            t = (i - int(s0 * SR)) / SR
            out[i] += math.sin(2 * math.pi * f0 * (t - 4.5 * t * t)) * math.exp(-t * 26) * min(1.0, t * 800)
    return out


def _footsteps():
    """Langkah kaki berurutan: dentum rendah + gesekan singkat, empat langkah."""
    n, rng, out = _n(2.4), random.Random(41), None
    out = [0.0] * n
    for k, s0 in enumerate((0.05, 0.62, 1.2, 1.78)):
        amp = 0.8 + 0.2 * (k % 2)
        lp = 0.0
        for i in range(int(s0 * SR), min(n, int((s0 + 0.22) * SR))):
            t = (i - int(s0 * SR)) / SR
            lp += 0.25 * (rng.uniform(-1, 1) - lp)
            out[i] += amp * (math.sin(2 * math.pi * 85 * t) * math.exp(-t * 28) + lp * 0.35 * math.exp(-t * 20))
    return out


def _knock():
    """Ketukan pintu: tiga ketukan kayu."""
    n = _n(1.3)
    out = [0.0] * n
    for s0 in (0.05, 0.38, 0.72):
        for i in range(int(s0 * SR), min(n, int((s0 + 0.14) * SR))):
            t = (i - int(s0 * SR)) / SR
            out[i] += (math.sin(2 * math.pi * 190 * t) + 0.5 * math.sin(2 * math.pi * 420 * t)) * math.exp(-t * 38)
    return out


def _creak():
    """Derit pintu / lantai kayu tua: gergaji bernada goyah, disaring lembut."""
    n, ph, lp, out = _n(1.8), 0.0, 0.0, []
    for i in range(n):
        t = i / SR
        f = 150 + 70 * math.sin(2 * math.pi * 3.1 * t) + 90 * t
        ph += f / SR
        saw = 2 * (ph % 1.0) - 1
        lp += 0.10 * (saw - lp)
        env = math.sin(math.pi * min(1.0, t / 1.8)) ** 0.8
        out.append(lp * env * (0.6 + 0.4 * math.sin(2 * math.pi * 7 * t)))
    return out


def _bell():
    """Lonceng / jam: nada logam dengan sisa dengung panjang."""
    n = _n(3.0)
    out = [0.0] * n
    for f, a, d in ((523.0, 1.0, 1.3), (1046.0, 0.5, 1.8), (1568.0, 0.3, 2.4), (1318.0, 0.25, 2.8)):
        for i in range(n):
            t = i / SR
            out[i] += a * math.sin(2 * math.pi * f * t) * math.exp(-t * d) * min(1.0, t * 900)
    return out


def _owl():
    """Burung hantu: dua 'hu-hu' bernada rendah."""
    n = _n(2.0)
    out = [0.0] * n
    for s0, dur, f in ((0.1, 0.45, 340.0), (0.85, 0.55, 300.0)):
        for i in range(int(s0 * SR), min(n, int((s0 + dur) * SR))):
            t = (i - int(s0 * SR)) / SR
            env = math.sin(math.pi * t / dur) ** 1.5
            out[i] += math.sin(2 * math.pi * (f - 40 * t) * t) * env
    return out


def _gust():
    """Hembusan angin kencang: desau naik-turun cepat (lebih tajam dari 'angin')."""
    n, rng, lp1, lp2, out = _n(2.6), random.Random(52), 0.0, 0.0, []
    for i in range(n):
        t = i / SR
        x = rng.uniform(-1, 1)
        lp1 += 0.16 * (x - lp1)
        lp2 += 0.03 * (x - lp2)
        swell = math.sin(math.pi * (t / 2.6)) ** 2
        out.append((lp1 * 1.0 + lp2 * 1.8) * (0.2 + 0.8 * swell))
    return out


def _eerie():
    """Dengung seram: dua nada rendah sedikit berselisih + getar lambat. Latar horor / misteri."""
    n, out = _n(3.0), []
    for i in range(n):
        t = i / SR
        wob = 1.0 + 0.012 * math.sin(2 * math.pi * 0.6 * t)
        v = (math.sin(2 * math.pi * 98.0 * wob * t) + 0.8 * math.sin(2 * math.pi * 103.5 * t)
             + 0.25 * math.sin(2 * math.pi * 311.0 * t) * math.sin(2 * math.pi * 0.4 * t) ** 2)
        out.append(v * (0.55 + 0.45 * math.sin(2 * math.pi * 0.33 * t)))
    return out


def _applause():
    """Tepuk tangan: banyak letupan kecil acak yang rapat."""
    n, rng, lp, out = _n(2.5), random.Random(61), 0.0, []
    for i in range(n):
        t = i / SR
        x = rng.uniform(-1, 1)
        lp += 0.35 * (x - lp)
        v = (x - lp) * 0.25
        if rng.random() < 0.012:
            v += rng.uniform(0.4, 1.0) * rng.choice((-1, 1))
        out.append(v * math.sin(math.pi * min(1.0, t / 2.5)) ** 0.5)
    return out


# nama -> (label, kegunaan, fungsi pembuat)
BUILTIN = {
    PREFIX + "whoosh": ("Whoosh", "slide, cover, wipe", _whoosh),
    PREFIX + "swipe": ("Swipe", "pergantian frame / kalimat", _swipe),
    PREFIX + "pop": ("Pop", "fade, blur, ringan", _pop),
    PREFIX + "ding": ("Ding", "judul scene, pembuka", _ding),
    PREFIX + "click": ("Klik", "transisi cepat", _click),
    PREFIX + "thud": ("Dentum", "zoom, dip, kesan berat", _thud),
    PREFIX + "sparkle": ("Kerlip", "flash, circle, ajaib", _sparkle),
    PREFIX + "rise": ("Naik", "sebelum judul, zoom masuk", _rise),
    PREFIX + "hiss": ("Desis uap", "animasi uap / asap (otomatis)", _hiss),
    PREFIX + "rain": ("Hujan", "animasi hujan (otomatis)", _rain),
    PREFIX + "wind": ("Angin", "animasi goyang / salju (otomatis)", _wind),
    PREFIX + "water": ("Riak air", "animasi riak air (otomatis)", _water),
    PREFIX + "hum": ("Dengung", "animasi cahaya berdenyut (otomatis)", _hum),
    PREFIX + "thunder": ("Guntur", "badai, petir (otomatis dari cerita)", _thunder),
    PREFIX + "birds": ("Burung", "pagi, hutan, taman (otomatis dari cerita)", _birds),
    PREFIX + "crickets": ("Jangkrik", "malam, desa (otomatis dari cerita)", _crickets),
    PREFIX + "fire": ("Api unggun", "api, perapian (otomatis dari cerita)", _fire),
    PREFIX + "waves": ("Ombak", "pantai, laut (otomatis dari cerita)", _waves),
    PREFIX + "boom": ("Dentuman", "ledakan, kejutan, dampak", _boom),
    PREFIX + "glitch": ("Glitch", "teknologi, peringatan, gangguan", _glitch),
    PREFIX + "shutter": ("Rana kamera", "foto, kenangan", _shutter),
    PREFIX + "page": ("Balik halaman", "buku, catatan, cerita", _page),
    PREFIX + "heartbeat": ("Detak jantung", "tegang, romantis", _heartbeat),
    PREFIX + "bubble": ("Gelembung", "air, ringan, lucu", _bubble),
    PREFIX + "chime": ("Lonceng angin", "tenang, penutup lembut", _chime),
    PREFIX + "fall": ("Nada turun", "kecewa, jatuh, akhir", _fall),
    PREFIX + "drip": ("Tetesan air", "gua, keran, rumah tua (otomatis dari cerita)", _drip),
    PREFIX + "footsteps": ("Langkah kaki", "berjalan, berlari, mendekat (otomatis dari cerita)", _footsteps),
    PREFIX + "knock": ("Ketukan pintu", "pintu, tamu, kejutan (otomatis dari cerita)", _knock),
    PREFIX + "creak": ("Derit kayu", "rumah tua, pintu, seram (otomatis dari cerita)", _creak),
    PREFIX + "bell": ("Lonceng", "jam, gereja, sejarah, penutup (otomatis dari cerita)", _bell),
    PREFIX + "owl": ("Burung hantu", "malam hutan, misteri (otomatis dari cerita)", _owl),
    PREFIX + "gust": ("Angin kencang", "badai, dingin, tegang (otomatis)", _gust),
    PREFIX + "eerie": ("Dengung seram", "latar horor / misteri (otomatis)", _eerie),
    PREFIX + "applause": ("Tepuk tangan", "menang, sukses, perayaan (otomatis dari cerita)", _applause),
}


def is_builtin(name):
    return str(name or "") in BUILTIN


def ensure(name):
    """Path WAV efek bawaan (dibuat jika belum ada). None jika nama bukan efek bawaan."""
    if name not in BUILTIN:
        return None
    path = os.path.join(CACHE_DIR, name + ".wav")
    if os.path.isfile(path):
        return path
    samples = BUILTIN[name][2]()
    peak = max(1e-9, max(abs(x) for x in samples))
    pcm = array("h", (int(max(-1.0, min(1.0, x / peak * 0.85)) * 32767) for x in samples))
    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    os.replace(tmp, path)
    return path
