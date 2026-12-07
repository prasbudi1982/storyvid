---
name: draft-cerita
description: Buat draft cerita (mis. horor) sebagai projek baru di storyvid, persis seperti perilaku UI, dengan menulis projects/<nama>/cerita.json. Pakai saat user minta "buat draft cerita ...". Juga membuat prompt gambar, frame animasi, image-to-video, dan text-to-video (field prompt_gambar_video) bila diminta. JANGAN membuat file kode baru.
---

# Draft cerita sebagai projek baru (tanpa file kode)

> PENTING: output use_skill dan read_file dipotong sekitar 5200 karakter, sehingga bagian akhir skill ini tidak terlihat. Sebelum menulis draft yang memuat prompt gambar/video, WAJIB baca file ini sampai baris terakhir dengan read_file (mis. start_line=1, lalu 40, 78, dst) dan cek bagian 4 (rumus prompt, termasuk judul scene dan intro), 6 (bentuk hasil: ok, warnings, intro, scenes) dan 8 (resep).
> Label item gambar diam persis "Gambar scene" (tanpa nomor); prompt judul memakai file `judul_scene_<n>` dan `judul_intro`.


## Aturan utama
- Jangan membuat skrip/CLI/file kode baru. Hasil akhir hanya satu file data: `projects/<nama>/cerita.json`.
- Perilaku UI: 1 projek = folder `projects/<nama>/`; cerita aktif projek disimpan di `projects/<nama>/cerita.json` (format "storyvid-cerita", dibaca `_parse_story` di app.py lewat `/api/project-story`).
- Subfolder (`assets/bg`, `output`, `stories`, `cache/thumbs`) dibuat otomatis oleh `ProjectDirs.ensure()` saat projek dibuka di UI. Cukup buat folder projek lewat penulisan `cerita.json` (write_file untuk file JSON baru diizinkan).
- Mode server aicode "edit" hanya mengizinkan perintah baca-saja (ls, dst). Bila perintah ditolak, minta user menjalankan server dengan `ACD_PERMISSION=full`. Jangan membuat file kode baru walaupun izin full; heredoc/redirect `>` juga ditolak.

## Langkah
1. Tentukan tema, jumlah scene (default 5), dan format naskah (`script_format`, mis. `horor`). Bila user tidak menyebut tema, pilih sendiri lalu sebut di laporan.
2. Nama projek: slug dari judul, regex `^[A-Za-z0-9_\-]{1,40}$`. Cek `list_files projects` agar tidak bentrok dengan projek yang ada.
3. Cek aset yang benar-benar ada sebelum memakai namanya: `ls assets/bgm assets/fonts assets/sfx`. BGM dan ambience ditulis tanpa ekstensi. Nama yang tidak ada akan dibuang.
4. Rujuk contoh format dengan `read_file projects/manfaat_kopi/cerita.json` (struktur lengkap pengaturan_video dan scene).
5. Tulis `projects/<nama>/cerita.json` dengan `write_file`. Bila user minta prompt gambar/video (atau "draft lengkap"), isi juga `prompt_gambar_video` mengikuti bagian "Prompt gambar / frame / image-to-video / text-to-video" di bawah; bila tidak diminta, biarkan null.
6. Laporkan: nama projek, ringkasan alur, pengaturan penting, dan catatan bahwa draft ditulis manual (bukan lewat tombol Generate draft / `story_gen`); kalau user mau hasil pipeline AI aplikasi, buka projek di UI lalu tekan Generate draft.

## Struktur cerita.json
- Root: `_format` "storyvid-cerita", `_versi` 1, `_disimpan` (ISO), `theme`, `intro_text`, `title_images` [], `aset_dipilih` {bg_files:[], bg_videos:[]}, `pengaturan_video`, `scenes` (array, tidak boleh kosong), `prompt_gambar_video` null (atau objek, lihat bagian prompt di bawah), `seri` {episode:1, ringkasan:[], karakter:"", gaya:""}.
- `pengaturan_video` (contoh yang dipakai): size "540x960", fps 15, narasi_font, intro_font, intro_style "gold_luxury", intro_anim "typewriter", intro_quote ["bg-shade","left-border","italic-quote"], quote_style, emphasis_style, narasi_display "full", intro_transition/open_transition "fade", sentence_pause "dynamic", tts_unit "scene", tts_engine "edge", tts_preset, bgm, bgm_volume ~0.12, bgm_ducking true, script_format, bg_source (global "2d" atau "file"), bg2d_style "board", intro_effects {kenburns, kb_amount, grade, grade_amount, grain, letterbox, bloom, vignette, glow}.
- Tiap scene: `bg` (mis. bg_scene_<n>), `text`, `title`, `title_image` "", `title_font`, `title_effect`, `title_style`, `title_pos` "top", `title_size` "auto", `bgm` "", `ambience`, `tone` "", `transition_in`, `transition_dir`, `transition_duration`, `title_transition`, `anim` "karaoke", `text_pos` "bottom-center", `area_effect` "auto", `effects` {...}, `bg_source` "file". Field lain yang tidak ditulis diisi default oleh UI.

## Nilai yang sudah terverifikasi valid
- grade: none, warm, cold, teal_orange (daftar penuh di `CINEMATIC_GRADES` assets.py); kenburns: none, zoom_in, zoom_out, pan_left, pan_right.
- transisi/efek judul yang dipakai contoh: fade, dip, wipe, zoom, slide, slide_up.
- ambience: maksimal 2 per scene, format `{"name": "<bgm tanpa ekstensi>", "volume": 0.03-0.35}`.
- `script_format` id: lihat `storyvid/script_formats.py` (mis. horor, cerita, drama, vlog, edukasi). `tts_preset`: nama di `tts_presets.names()` (mis. formal, santai, horror).
- Nama aset (BGM, font, SFX) harus dicek ulang tiap kali dengan `ls`, karena user bisa menambah atau menghapusnya.

## Gaya narasi
- 4-6 kalimat per scene. Pakai `**penegasan**` untuk kata kunci dan tanda kutip untuk dialog. Judul scene singkat.
- Cerita punya hook di scene 1 dan penutup yang kuat di scene terakhir. Untuk horor: bangun ketegangan bertahap, grade `cold`, vignette dan grain lebih tinggi, ambience sesuai suasana (angin, air menetes, dll).

## Prompt gambar / frame / image-to-video / text-to-video
Dibuat hanya bila diminta. Hasilnya mengisi field `prompt_gambar_video` di cerita.json, sama dengan tombol "Buat prompt" (`storyvid/prompt_gen.py`, fungsi `compose`). Scene latar 2D (`bg_source` "2d") digambar otomatis dari cerita: JANGAN dibuatkan prompt.

### 1. Tentukan jenis tiap scene
Jenis diturunkan dari `bg` scene (aset yang dipakai):
- Gambar diam (`image`): `bg` = `bg_scene_<n>`. Bawaan.
- Frame animasi (`frames`): `bg` = `anim_scene_<n>` (folder frame). `bg_frame_mode`: "fps" (jumlah frame ditentukan penulis, maks 8), "sentence" (1 kalimat = 1 frame, maks 8), "lipsync" (3 frame mulut; dialog 2 tokoh = 5 frame). `bg_fps` bawaan 8.
- Video (`video`): `bg` = file video (mis. `bg_scene_<n>.mp4`). Mode film: `narration` "off" (+ `film_clips` angka/"auto", `film_style` "cine"|"vlog", `film_dialog` "ai"|"off"); satu scene film = beberapa klip nyambung, maks 6.
Di hasil, tiap scene punya `index` (mulai 0), `kind`, `kind_label` ("gambar diam" | "video" | "frame animasi"; film: "film, N klip nyambung"), `mode` (= `bg_frame_mode` untuk frames, selain itu null), dan `items`.

### 2. Bahan yang ditulis sekali dan diulang persis di setiap prompt
- `style`: maks 45 kata, satu gaya visual untuk seluruh cerita (mis. "polished digital illustration, clean shapes, rich colors, detailed concept-art feel"). Jangan menulis "9:16" di style (akhiran tetap sudah memuatnya).
- `character`: maks 45 kata (mode film maks 150): usia, wajah/rambut, pakaian, warna. SAMA di setiap scene. Beberapa tokoh ditulis "Nama: deskripsi" per tokoh. Cerita tanpa tokoh (iklan/produk): isi deskripsi produknya.
- Lokasi yang muncul di 2 scene atau lebih ditulis sekali (maks 26 kata), lalu disalin kata per kata. Antar scene hanya cahaya/waktu (maks 10 kata) yang boleh berubah.
- Semua prompt berbahasa Inggris, vertikal 9:16.

### 3. Kontinuitas (wajib)
- Tiap scene punya `carry` (maks 16 kata: kondisi di akhir scene: pose, posisi, arah pandang) dan `cont` (true bila lanjut langsung dari scene sebelumnya). Scene dengan `cont` true memuat: "continues directly from the previous scene, same place, same light, same character, opening state: <carry scene sebelumnya>".
- Frame animasi: delta maks 12 kata, HANYA yang berubah dari frame sebelumnya (pose, ekspresi, posisi anggota badan/benda). Dilarang mengubah sudut kamera, latar, cahaya, warna, baju. Frame 1 = langkah kecil dari base.
- Video: prompt gerak diakhiri "ending on: <carry>" agar akhir klip = awal scene berikutnya. Pose awal klip k = pose akhir klip k-1.
- Dilarang antar frame/klip: ganti wajah, baju, cuaca, jumlah benda, arah cahaya; cut atau lompat lokasi. Tiap prompt harus berdiri sendiri (salin bahan lengkap), jangan menulis "sama seperti sebelumnya".

### 4. Rumus prompt per item
Gabungkan dengan ", " dan lewati bagian yang kosong. Akhiran tetap:
- IMAGE = "vertical 9:16, whole subject visible and not cropped, empty lower third for subtitles, no text, no letters, no watermark"
- FRAMES = "vertical 9:16, same camera angle, same background and same colors in every frame, whole subject visible and not cropped, empty lower third for subtitles, no text, no letters, no watermark"
- LIPSYNC = "same image in every frame except the mouth; vertical 9:16, all characters visible with clear faces, natural setting, empty lower third, no text, no watermark"
- TITLE = "vertical 9:16, large calm empty area in the middle for title text, no text, no letters, no watermark"

Item per jenis (file, label):
1. Gambar diam: `bg_scene_<n>`, "Gambar scene" = base (maks 45 kata: subjek, latar, waktu, mood, komposisi), lokasi+cahaya, [cont], tokoh, style, IMAGE.
2. Frame animasi non-lipsync: file `anim_scene_<n>/bg_<j>.png` (j mulai 0), label "Frame <i>/N" dengan i = j+1 (label mulai 1, BUKAN 0) = base, lokasi+cahaya, [cont], tokoh, style, "frame i of N of ONE continuous animation, identical to the other frames except: <delta>" (i mulai 1; frasa ini ada di SEMUA frame, termasuk frame pertama), FRAMES. Mode sentence: label ditambah "(kalimat i)".
3. Frame lipsync: frame 1 (`bg_0.png`) = base, tokoh, "the character's mouth closed, lips together, calm neutral expression", style, LIPSYNC. Frame 2 dst = "Edit the attached reference image (frame 1): change ONLY the mouth, <delta>", "keep everything else exactly identical: same characters, faces, seats, outfits, camera angle, background, lighting and colors", "reference scene: <base, tokoh>", "vertical 9:16, no text, no watermark". Delta mulut: "the character's mouth slightly open, speaking" lalu "the character's mouth wide open, speaking".
4. Scene video non-film: tiga item.
   - "Gambar awal (image-to-video)", file `bg_scene_<n>`: isi seperti gambar diam (foto diam, tanpa gerak kamera).
   - "Gerak (untuk image-to-video)", file `bg_scene_<n>.mp4` = motion (maks 26 kata, satu kalimat gerak kamera/objek), "ending on: <carry>", "smooth motion, no cuts, no text".
   - "Prompt video lengkap (text-to-video)", file `bg_scene_<n>.mp4` = base, lokasi+cahaya, [cont], motion, "ending on: <carry>", tokoh, style, "vertical 9:16, smooth motion, no cuts, no text, no watermark".
5. Mode film, tiap klip k (file dasar `bg_scene_<n>_k<k>`):
   - Klip 1: "Gambar awal klip 1 (image-to-video)" (file dasar, tanpa ekstensi) = lokasi, pose awal, tokoh, style, IMAGE (akhiran IMAGE, BUKAN TITLE); "Gerak klip 1 (untuk image-to-video)" (`.mp4`) = aksi (maks 34 kata), ucapan bila ada, "smooth motion, no cuts, no text".
   - Klip k>=2: "Gerak klip k (lanjut dari frame akhir klip k-1, image-to-video)", file `bg_scene_<n>_k<k>.mp4` (wajib berakhiran .mp4, tanpa gambar awal baru) = "continues directly from the last frame of the previous clip, same place, same light, same character with the exact same face and appearance (last frame: <akhir klip sebelumnya>)", aksi, ucapan, "same location and lighting, smooth motion, no cuts, no text".
   - Tiap klip juga punya "Prompt video klip k lengkap (text-to-video, berdiri sendiri)" = tokoh, lokasi, "opening frame: <pose awal>", aksi, ucapan, style, "vertical 9:16, smooth continuous motion, no cuts, no text, no watermark" (vlog: "vertical 9:16, handheld smartphone vlog look, natural light, ..."). Tanpa rujukan "klip sebelumnya".
   - Ucapan dialog: maks 3 baris per klip, maks 24 kata per baris. Jumlah klip = `film_clips` (atau 1 klip per 2 kalimat, 1 sampai 6).
6. Judul: bila scene punya `title`, tambah `judul_scene_<n>`, "Gambar judul scene" = suasana latar judul (maks 28 kata), style, TITLE. Intro memakai objek `intro` (`file` "judul_intro", `label` "Gambar judul intro").

### 5. Referensi otomatis (`ref_file`, opsional)
Item gambar boleh memuat `ref_file`: tombol "Buat gambar" melampirkan gambar itu ke Nawaku sebagai referensi (AI Studio hanya teks; bila referensi gagal atau belum dibuat, otomatis memakai teks saja).
- Frame non-lipsync i>=1: `anim_scene_<n>/bg_<i-1>.png`. Frame lipsync i>=1: `anim_scene_<n>/bg_0.png`.
- Gambar diam / gambar awal video pada scene `cont` true: gambar terakhir scene sebelumnya (`bg_scene_<n-1>` atau `anim_scene_<n-1>/bg_<terakhir>.png`).
- Tidak dipakai untuk film dan kartu.

### 6. Bentuk hasil di cerita.json
```
"prompt_gambar_video": {
  "ok": true, "style": "...", "character": "...", "warnings": [],
  "intro": {"file": "judul_intro", "label": "Gambar judul intro", "prompt": "..."},
  "scenes": [
    {"index": 0, "kind": "image", "kind_label": "gambar diam", "mode": null,
     "items": [{"file": "bg_scene_1", "label": "Gambar scene", "prompt": "...", "ref_file": "(opsional)"}]}
  ]
}
```
Isi `warnings` bila ada yang diasumsikan (mis. jumlah frame kurang dari yang diminta).

### 7. Cek sebelum menyimpan
- Batas: scene maks 12, frame maks 8 per scene, klip maks 6 per scene.
- Semua prompt Inggris, memuat tokoh dan style yang sama, tanpa "9:16" ganda, tanpa meminta teks/huruf di dalam gambar.
- Prompt gambar tidak boleh berisi gerak kamera; prompt gerak tidak mengulang deskripsi tokoh (kecuali text-to-video, yang wajib berdiri sendiri).
- Bila server aicode berizin full, validasi JSON dengan `python -c "import json; json.load(open('projects/<nama>/cerita.json'))"`; bila tidak, minta user menjalankannya.

### 8. Resep penyusunan dan kesalahan umum
Resep wajib:
- Untuk setiap prompt gambar dan text-to-video, SALIN string `style` dan `character` UTUH ke dalam prompt (substring persis). Jangan diparafrase atau diringkas jadi "young man". `base` hanya memuat adegan (subjek, aksi, latar, mood), tanpa mengulang tokoh.
- Urutan bagian: base, lokasi+cahaya, [frasa cont], `character` utuh, `style` utuh, [frasa frame i of N], akhiran tetap.
- Prompt gerak (image-to-video) tidak memuat tokoh/style. Prompt judul tidak memuat tokoh.
- `carry` dan `cont` hanya catatan kerja untuk menyusun prompt; tidak ditulis sebagai field scene di cerita.json.
- Contoh frame 2 dari 3 pada scene yang `cont` true: `<base>, <lokasi+cahaya>, continues directly from the previous scene, same place, same light, same character, opening state: <carry scene sebelumnya>, <character utuh>, <style utuh>, frame 2 of 3 of ONE continuous animation, identical to the other frames except: <delta>, <FRAMES>`.
- Frasa "continues directly ..." wajib ada di SEMUA prompt gambar, frame, dan text-to-video milik scene yang `cont` true.

Kesalahan yang pernah muncul saat tes (hindari): tokoh dan style diparafrase; label frame dimulai dari 0; frasa "frame i of N" hilang di frame pertama; akhiran TITLE dipakai pada gambar awal klip film; file prompt gerak klip k>=2 tanpa .mp4; frasa "continues directly ..." tidak ditulis padahal `cont` true.

Verifikasi wajib setelah menulis (hasil harus `[]`; item yang disebut melanggar resep; klip film yang sengaja hanya memuat tokoh yang tampil boleh muncul di daftar bila tokoh bukan satu-satunya):
`python -c "import json; d=json.load(open('projects/<nama>/cerita.json'))['prompt_gambar_video']; c,s=d['character'],d['style']; print([i['file'] for x in d['scenes'] for i in x['items'] if (i['label'].startswith(('Gambar scene','Gambar awal','Frame','Prompt video')) and (c not in i['prompt'] or s not in i['prompt'])) or (i['file'].endswith('.mp4')==False and i['label'].startswith('Gerak'))])"`

## Cerita 2D (siluet) per genre
- Bila user minta latar siluet, set `bg_source` "2d", `bg2d_style` "story", dan `pengaturan_video.story.genre`: `horror` | `noir` | `fairy` | `fantasy`. Contoh format ada di `templates/template_6_cerita_horor.json`, `template_7_cerita_noir.json`, `template_8_cerita_dongeng.json`, `template_9_cerita_fantasi.json`.
- `fairy` (dongeng / fabel): lokasi tale_forest | castle | kampung | meadow; waktu day | dawn | dusk | night; tokoh king, princess, farmer, child, man, woman, kancil, tiger, turtle; efek fireflies | sparkle | rain | fog. Nilai di luar daftar dibuang, tokoh asing diganti `man`.
- `scene2d` per scene opsional; bila kosong AI / kata kunci aplikasi menyusunnya dari narasi.
- `fantasy` (petualangan / fantasi): lokasi mountain | magic_forest | glow_cave | ruins; waktu day | dawn | dusk | night; tokoh wizard, knight, elf, dragon, man, woman, child; pose termasuk `cast` (pasang efek `sparkle` di kalimat yang sama); properti crystal, torch, sword, portal, mushroom, chest, bird; efek fireflies | sparkle | fog | rain | flash (flash maksimal 1-2 kali).
