# storyvid

Cerita JSON -> TTS (edge-tts) -> frame Pillow -> ffmpeg pipe -> MP4 9:16.

## Instalasi
    bash setup.sh && ./start.sh     # Linux / Termux
    setup.bat  lalu  start.bat      # Windows CMD

## Pemakaian lewat terminal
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

## Stiker hidup (emoji, ikon vektor, maskot)
Emoji dan ikon vektor muncul saat kata pemicunya diucapkan; maskot (9 karakter vektor) berdiri di pojok layar, berekspresi
per kalimat, dan mulutnya mengikuti suara. Mati secara bawaan.
- UI: tab **Tampilan** -> kartu "Stiker hidup" (ikut tersimpan di JSON cerita; Preview scene ikut menampilkannya).
- CLI: `python main.py cerita.json --sticker-mode auto --mascot --mascot-variant robot`
  atau `--stickers '{"mode":"auto","density":"mid","mascot":{"on":true,"variant":"woman","pos":"left"}}'`.
- Manual per scene: isi `"stickers": {"items": [{"kind":"icon","name":"rocket","sentence":0}], "mascot": [{"sentence":0,"expr":"happy","pose":"wave"}]}`
  di scene JSON (mode `manual` hanya memakai ini).
- Rencana otomatis: AI bila tersedia, kalau tidak kata kunci; hasilnya di-cache di `cache/stickers/`.
- Uji: `python tests/test_stiker.py`; lembar contoh semua ikon + maskot: `python -m storyvid.stickers sheet out.png`.

## Cerita 2D (siluet; genre: horor, detektif noir)
Latar 2D gaya **cerita**: tokoh siluet, kabut, efek horor yang dipicu kalimat/kata.
- UI: tab **Cerita** -> Background: Sumber = 2D otomatis -> Gaya 2D = Cerita -> kartu "Cerita 2D".
- CLI: `python main.py templates/template_6_cerita_horor.json --dummy-tts`  atau `--bg-source 2d --bg2d-style story`.
- Per scene: `"scene2d": {"style":"story","setting":"forest","characters":[...],"props":[...],"fx":[...]}` (lihat template 6).
- Lembar contoh: `python -m storyvid.story2d sheet out.png`; uji: `python tests/test_cerita.py`.
- Genre noir: pilih di kartu Cerita 2D, atau `"story_opts": {"genre": "noir"}` per scene; contoh: `templates/template_7_cerita_noir.json`.

## Gambar/video sebagai latar papan 2D
- UI: tab **Cerita** -> Background: Sumber = Gambar/video -> Gabung 2D = "Gambar/video jadi latar papan"; atur "Redup latar".
- CLI: `--bg-source file --bg-mix backdrop`; redup per scene lewat `"bg2d_dim"` di JSON. Uji: `python tests/test_backdrop.py`.
