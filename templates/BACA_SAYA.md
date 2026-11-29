# Template cerita (3 jenis)

Upload lewat tab **Cerita → upload JSON cerita**. Semua pengaturan terisi otomatis (font, style, transisi, audio, BGM, sinematik); teks scene tinggal diganti.

| File | Sumber background | Catatan |
|---|---|---|
| template_1_bg_2d.json | 2D otomatis (`bg_source: 2d`) | papan presentasi digambar dari isi cerita (kotak, tabel, panah, sorotan); gambar/video background tidak perlu |
| template_2_bg_gambar_video.json | gambar/video aset (`bg_source: file`) | isi `bg` tiap scene; gambar judul lewat `title_image` (mis. `judul_scene_1`) |
| template_3_frame_animasi.json | frame animasi (`bg_source: file`) | isi `bg` dengan nama folder animasi; `bg_frame_mode`: fps / sentence / lipsync |

## Font (salin folder `assets/fonts` ke proyek)
Poppins (Bold/Medium/Regular), FiraSans (Bold/Medium), Anton, Archivo Black, Crimson Text Bold, Cardo Bold, Comic Relief Bold, Anonymous Pro Bold. Semua berlisensi SIL OFL.
Dipakai lewat `narasi_font`, `intro_font` (global) dan `title_font` (per scene).

## Style
- Judul scene (`title_style`): elegant_white, gold_luxury, neon_cyan, sunset_gradient, soft_pastel, mono_bold, horor_blood
- Highlight karaoke (`highlight_style`): gold_on_black, white_on_dark, neon_cyan, sunset
- Quote intro (`intro_quote`): bg-shade, left-border, italic-quote; `quote_style`: left-border | bg-shade | italic-quote; `emphasis_style`: bold | underline | bg-highlight
- Tampilan teks narasi (`narasi_display`): `full` (semua kata, bawaan) | `highlight` (hanya kata kutipan & **penegasan**); suara TTS tetap narasi penuh; boleh juga diisi per scene
- Efek judul (`title_effect`): none, fade, slide_up, zoom, blur_in, typewriter, glow_pulse

## Transisi & audio
- Transisi: fade, slide, cover, wipe, zoom, blur, flash, dip, circle, none (`transition_in`, `title_transition`, `frame_transition`, `open_transition`, `intro_transition`)
- SFX bawaan: bawaan-whoosh, swipe, pop, ding, click, thud, sparkle, rise
- TTS: `tts_engine` + `tts_voice`; BGM: `bgm` (kosong = pilih sendiri), `bgm_volume`, `bgm_fade_in/out`, `bgm_ducking`

## Sinematik (per scene, di `effects`)
kenburns (none/zoom_in/zoom_out/pan_left/pan_right), grade (warm/cold/teal_orange/sepia/bw/vintage), grain, letterbox, bloom, vignette, glow.

## Petunjuk untuk Meta AI (blok `_petunjuk` di tiap template)
Tiap file JSON template memuat blok `_petunjuk` berisi: cara pakai, tugas AI, aturan output (JSON saja), aturan naskah, `daftar_efek`
(title_effect, title_style, highlight, transisi + arah, SFX, anim teks, text_pos, area_effect + 24 efek area AI, sinematik, bg_frame_mode, TTS),
panduan memilih efek per mood, aturan makhluk hidup/video, dan panduan sumber background khusus template itu (objek 2D, atau prompt gambar/frame).
Blok ini diabaikan aplikasi (kunci berawalan `_`), jadi file tetap bisa diupload apa adanya.

Cara pakai: tempel seluruh isi salah satu template ke Meta AI, tulis tema ceritamu di bawahnya, simpan balasan JSON-nya, upload di tab Cerita.
Template 2 dan 3 juga punya `_prompt_gambar` per scene (contoh prompt gambar/frame bahasa Inggris, 9:16): Meta AI diminta membuat yang serupa
untuk tema barumu, lalu gambar yang dihasilkan disimpan di assets/bg dengan nama sama seperti isi `bg`.

## Nama gambar title intro, title scene, dan background scene
Setiap template punya `_petunjuk.petunjuk_nama_gambar` (dan `_nama_gambar` per scene di template 2 dan 3) yang memberi tahu Meta AI cara mengisi nama gambar.
- **Title intro**: `pengaturan_video.title_media` = satu gambar diam di assets/bg (mis. `judul_intro`). Gambar tambahan: `title_images`.
- **Title scene**: `title_image` = `judul_scene_<nomor>` (gambar diam). Kosong = pakai gambar/frame pertama background scene.
- **Aturan nama baku (dibaca otomatis)**: simpan gambar judul di aset judul dengan nama `judul_scene_1`, `judul_scene_2`, ... (nomor = urutan scene) dan `judul_intro` untuk intro; ekstensi bebas (png/jpg/webp), awalan `title_` dari upload UI tetap dikenali. `title_image` / `title_media` tak perlu diisi: saat draft, impor JSON, dan render, scene yang punya `title` dan `title_image` kosong otomatis memakai `judul_scene_<nomor>` bila filenya ada. Isian manual tetap menang; mode 2D tidak memakai gambar judul.
- **Background scene**: `bg` = `bg_scene_<nomor>` (template 2) atau nama folder animasi `anim_scene_<nomor>` (template 3). Template 1 (2D) mengosongkan semuanya.
- Nama tanpa folder, boleh tanpa ekstensi; awalan `title_`, huruf besar/kecil, dan ekstensi disamakan otomatis. Judul hanya gambar diam (video / frame animasi tidak didukung).
- Intro: `intro_effects` (cinematic), `intro_area_effect` (animasi area AI), `area_sfx` (suara otomatis animasi AI) ada di `pengaturan_video`.

## Efek animasi area (24 efek, dipilih AI otomatis)
`area_effect` per scene tetap `auto` | `zoom` | `none`. Pada `auto`, AI aplikasi memilih satu efek per kalimat dari daftar di
`_petunjuk.daftar_efek["efek area yang dipilih AI (otomatis, jangan ditulis di JSON)"]` (efek tidak ditulis di JSON).
- Dasar: zoom, sway (goyang), ripple (riak air), pulse (denyut), steam (uap), rain (hujan), snow (salju), sparkle (kerlip)
- Baru: fire (api), smoke (asap), fog (kabut), leaves (daun gugur), petals (kelopak), bubbles (gelembung), lightning (kilat),
  embers (bara), dust (debu), confetti (konfeti), flutter (berkibar), shake (getar), glitch, shine (kilau), blink (berkedip), spotlight (sorotan)
- Agar efek yang cocok terpilih, sebut bendanya/suasananya secara eksplisit di `text`; panduan lengkapnya ada di `_petunjuk.panduan_memilih_efek`.
- Orang/hewan: efek yang menekuk/menimpa tubuh dimatikan; overlay (hujan, salju, daun, konfeti, kabut, spotlight) tetap boleh.
- Suara otomatis tiap efek diatur `pengaturan_video.area_sfx` (debu tanpa suara).

## Mode percakapan / podcast (dua suara)
- Di teks scene, awali tiap giliran bicara dengan `[A]` atau `[B]`, mis. `[A] Halo semua. [B] Halo juga!` (teks sebelum penanda pertama dibaca suara A).
- Penanda tidak tampil di layar dan tidak diucapkan; tiap giliran dibaca suaranya sendiri dengan jeda singkat. Scene tanpa penanda tetap satu suara.
- Suara A = `tts_voice`; suara B = `tts_voice_b` (di `pengaturan_video`, boleh juga `voice_b` per scene). Kosong = pasangan otomatis (edge: Ardi↔Gadis, Guy↔Jenny; espeak: varian +f3). gTTS tidak punya pilihan suara, jadi A dan B terdengar sama.
- Draft AI menulis dialog dengan penanda ini bila tema meminta percakapan, podcast, dialog, atau wawancara.
- **Lipsync dua karakter**: bg frame animasi dengan mode `lipsync` dan minimal 5 frame (`bg_0.png`..`bg_4.png`): 0 = kedua karakter diam, 1-2 = A bicara (setengah, lebar), 3-4 = B bicara (setengah, lebar). Frame dipilih dari siapa yang bicara dan level suaranya. Folder 3 frame (satu karakter) tetap bekerja seperti biasa. Tombol "Buat prompt" otomatis membuat 5 frame ini untuk scene percakapan bermode lipsync.

## Catatan latar 2D (template 1 dan 4)
- Gaya 2D hanya papan presentasi. Latar 2D tanpa zoom: `area_effect` dan `kenburns` diisi `none` di template ini.
- Ilustrasi kartu judul scene dan intro dipilih dari kata kunci judul/teks intro lalu digambar bertahap; daftar kata kunci ada di `_petunjuk.ilustrasi_judul_dinamis` pada template 1 dan 4.
- Template 2 dan 3 (bg gambar/video, frame animasi) tidak memakai latar 2D; pengaturan zoom dan Ken Burns di sana tetap berlaku.

## Grafik dan diagram di papan 2D
Selain box, daftar, tabel, panah, dan sorotan, papan 2D punya elemen edukasi (`type: "chart"` atau `"diagram"`; `kind` boleh juga langsung jadi `type`).
- **Grafik**: `bar`, `hbar`, `histogram` (data mentah + rata-rata otomatis), `line`, `area`, `pie`, `donut`, `scatter` (garis tren + r), `gauge`.
- **Diagram**: `venn`, `cycle`, `pyramid`, `funnel`, `timeline`, `tree`, `mindmap`, `stat` (angka besar menghitung naik), `versus`.
- Contoh: `{"type":"chart","kind":"bar","caption":"Penjualan","labels":["Jan","Feb"],"values":[12,19],"unit":" jt","sentence":1}`; `{"type":"diagram","kind":"cycle","items":["A","B","C"],"center":"Inti","sentence":2}`.
- `highlight` boleh menyorot satu bagian lewat labelnya (mis. target "Feb"). AI memilih jenis sesuai isi narasi.
