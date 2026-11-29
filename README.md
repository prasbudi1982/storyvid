# storyvid

Cerita JSON -> TTS (edge-tts) -> frame Pillow -> ffmpeg pipe -> MP4 9:16.

## Termux
    bash setup.sh
    python main.py stories/contoh.json --dummy-tts   # tes tanpa internet
    python main.py stories/contoh.json               # suara asli
    python main.py stories/contoh.json --size 540x960 --fps 20   # lebih cepat

## Struktur
- `stories/*.json` cerita: scenes (bg, char, emotion, text, anim), characters (color, voice)
- `assets/characters/<nama>/body.png` sprite opsional (tanpa ini karakter digambar otomatis)
- `assets/bg/<nama>.png` background opsional, `assets/fonts/font.ttf` font opsional
- `storyvid/` tts, audio (lip-sync), character, renderer (karaoke), video (ffmpeg pipe)

Emosi: netral, senang, sedih, kaget, marah. Anim: karaoke, popin, typewriter.

## Aset & nama gambar (penting)
Nama file yang Anda upload = nama yang dipakai AI. Beri nama yang menggambarkan isi gambar
(mis. `hutan_malam`, `kancil`), karena AI hanya "melihat" namanya.

- Upload lewat dashboard (background, karakter, gambar judul) atau `POST /api/upload` (`type`=bg|char|title, `name`, `file`).
- Server memvalidasi gambar, memperbaiki rotasi foto HP, dan menyimpannya sebagai PNG:
  `assets/bg/<nama>.png`, `assets/characters/<nama>/body.png`, `assets/titles/title_<nama>.png`.
- `GET /api/assets` = daftar aset yang benar-benar ada. Aset yang dicentang di dashboard dikirim ke AI
  sebagai satu-satunya pilihan `bg` dan `char`; hasil AI lalu disinkronkan lagi (`storyvid/assets.py`)
  sehingga nama selalu cocok dengan file.
- Scene manual (jika ada) dipakai langsung tanpa AI.
- Intro/gambar judul memberi jeda hening di audio supaya suara cerita tetap sinkron dengan scene.
