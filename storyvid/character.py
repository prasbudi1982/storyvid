"""Karakter: memakai assets/characters/<nama>/body_0.png, body_1.png, ... (animasi) atau body.png (statis).
Tanpa file itu karakter tidak digambar.
Wajah gambar-kode (mata, kedip, mulut, ekspresi) hanya aktif jika cfg {"draw_face": true}."""
import hashlib
import math
import os

from PIL import Image, ImageOps

DARK = (40, 30, 25)
LIP_CLOSED = 0.12  # di bawah ambang ini mulut dianggap tertutup (sama dengan ambang wajah gambar-kode)


def lip_index(level, n):
    """Pilih indeks frame dari level suara 0..1 untuk n frame yang diurutkan tertutup -> terbuka lebar.

    Frame 0 = diam/mulut tertutup, frame terakhir = mulut paling terbuka. n=1 selalu 0."""
    if n <= 1 or level < LIP_CLOSED:
        return 0
    frac = (min(1.0, level) - LIP_CLOSED) / (1.0 - LIP_CLOSED)
    return min(n - 1, 1 + int(frac * (n - 1)))


def smooth_env(env):
    """Haluskan envelope suara (rata-rata 3 titik) supaya frame lipsync tidak berkedip."""
    if len(env) < 3:
        return list(env)
    out = [env[0] * 0.75 + env[1] * 0.25]
    for i in range(1, len(env) - 1):
        out.append(env[i - 1] * 0.25 + env[i] * 0.5 + env[i + 1] * 0.25)
    out.append(env[-1] * 0.75 + env[-2] * 0.25)
    return out


class Character:
    def __init__(self, name, cfg, root, size=420):
        self.name = name
        self.size = size
        self.color = cfg.get("color", "#e0a050")
        self.draw_face = bool(cfg.get("draw_face", False))
        self.phase = hashlib.md5(name.encode()).digest()[0] / 255 * 3
        self.sprites = []      # daftar frame animasi (RGBA)
        self.sprites_flip = [] # versi flipped (cache)
        self.anim_fps = float(cfg.get("anim_fps", 8))  # frame per detik animasi
        self.lipsync = bool(cfg.get("lipsync", False))  # frame mengikuti suara (urut tertutup -> terbuka)
        self._load_sprites(root, name, size)

    def _load_sprites(self, root, name, size):
        """Muat frame animasi dari assets/characters/<nama>/.

        Urutan prioritas:
          1. body_0.png, body_1.png, ... (animasi multi-frame)
          2. body.png (statis, satu frame)
        Jika tidak ada sama sekali, karakter tidak digambar.

        Semua frame diskalakan dengan faktor yang sama (muat dalam size x size) lalu
        diletakkan di kanvas seragam, rata bawah-tengah, supaya kaki karakter tidak
        melompat saat frame berganti walau ukuran gambar tiap frame berbeda."""
        char_dir = os.path.join(root, "assets", "characters", name)
        paths = []
        i = 0
        while True:
            p = os.path.join(char_dir, f"body_{i}.png")
            if not os.path.isfile(p):
                break
            paths.append(p)
            i += 1
        if not paths:
            single = os.path.join(char_dir, "body.png")
            if os.path.isfile(single):
                paths = [single]
        if not paths:
            return  # tidak ada karakter yang diupload -> kosong (tanpa emoji/sprite fallback)

        frames = []
        for p in paths:
            try:
                frames.append(Image.open(p).convert("RGBA"))
            except Exception as e:  # noqa: BLE001
                print(f"[peringatan] frame karakter '{p}' gagal dibaca: {e}")
        if not frames:
            return

        cw = max(f.width for f in frames)
        ch = max(f.height for f in frames)
        scale = size / max(cw, ch)
        cw2, ch2 = max(1, round(cw * scale)), max(1, round(ch * scale))
        for f in frames:
            w, h = max(1, round(f.width * scale)), max(1, round(f.height * scale))
            f = f.resize((w, h), Image.LANCZOS)
            canvas = Image.new("RGBA", (cw2, ch2), (0, 0, 0, 0))
            canvas.paste(f, ((cw2 - w) // 2, ch2 - h))
            self.sprites.append(canvas)
            self.sprites_flip.append(ImageOps.mirror(canvas))

    def draw(self, img, d, cx, base_y, t, mouth, emotion, move="idle", progress=0.0, lipsync=None, lip=None):
        """Gambar karakter di img. (cx, base_y) = titik tengah-kaki; t = detik sejak scene mulai.

        lipsync (None = ikut cfg karakter): pilih frame dari level suara `lip` (default = mouth),
        bukan dari waktu. Urutan frame body_0..N = tertutup -> terbuka lebar."""
        s = self.size
        # Gerakan karakter
        if move == "walk_left":
            px = cx + (1.0 - progress) * s * 1.6  # masuk dari kanan ke tengah
            flip = True
        elif move == "walk_right":
            px = cx - (1.0 - progress) * s * 1.6  # masuk dari kiri ke tengah
            flip = False
        else:
            px = cx
            flip = False

        # Bobbing: lebih cepat saat jalan, lebih lambat saat diam
        bob_speed = 2.2 if move.startswith("walk") else 1.6
        bob_amp = 10 if move.startswith("walk") else 8
        py = base_y + math.sin(t * math.pi * bob_speed) * bob_amp

        if not self.sprites:
            return  # tidak ada karakter yang diupload -> kosong (tanpa emoji/sprite fallback)

        # Pilih frame: lipsync = dari level suara; selain itu berdasarkan waktu (loop).
        # Satu frame = karakter statis.
        if (self.lipsync if lipsync is None else lipsync):
            idx = lip_index(mouth if lip is None else lip, len(self.sprites))
        else:
            idx = int((t * self.anim_fps) % len(self.sprites))
        sprite = self.sprites_flip[idx] if flip else self.sprites[idx]

        # Lip-sync ringan: amplitudo suara dipakai sebagai hentakan kecil
        py -= mouth * 6

        img.paste(sprite, (int(px - sprite.width / 2), int(py - sprite.height)), sprite)
        if self.draw_face:
            self._draw_face(d, px, py, t, mouth, emotion)

    def _draw_face(self, d, px, py, t, mouth, emotion):
        s = self.size
        fy = py - s * 0.62
        ex, er = s * 0.19, s * 0.075
        if emotion == "kaget":
            er *= 1.5
        blink = ((t + self.phase) % 3.4) < 0.14
        for sx in (-1, 1):
            fx = px + sx * ex
            if blink:
                d.line([fx - er, fy, fx + er, fy], fill=DARK, width=6)
            else:
                d.ellipse([fx - er, fy - er, fx + er, fy + er], fill="white",
                          outline=DARK, width=4)
                pr = er * 0.45
                d.ellipse([fx - pr, fy - pr, fx + pr, fy + pr], fill=DARK)
            if emotion in ("sedih", "marah"):
                tilt = er * 0.9 if emotion == "sedih" else -er * 0.9
                by = fy - er * 2.2
                d.line([fx + sx * er * 1.3, by + tilt, fx - sx * er * 1.3, by - tilt],
                       fill=DARK, width=7)

        my, mw = fy + s * 0.20, s * 0.13
        m = max(mouth, 0.7) if emotion == "kaget" else mouth
        if m > 0.12:
            h = s * 0.04 + s * 0.11 * m
            d.ellipse([px - mw * 0.8, my - h / 2, px + mw * 0.8, my + h / 2],
                      fill=(120, 30, 40), outline=DARK, width=3)
        elif emotion == "senang":
            d.arc([px - mw, my - mw * 0.8, px + mw, my + mw * 0.8], 20, 160, fill=DARK, width=6)
        elif emotion == "sedih":
            d.arc([px - mw, my, px + mw, my + mw * 1.6], 200, 340, fill=DARK, width=6)
        else:
            d.line([px - mw * 0.7, my, px + mw * 0.7, my], fill=DARK, width=6)
