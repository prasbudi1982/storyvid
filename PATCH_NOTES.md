# Patch: Gambar/video jadi latar papan 2D (bg_mix=backdrop)

- Tab Cerita -> Background: Sumber = Gambar/video, Gabung 2D = **Gambar/video jadi latar papan**; slider **Redup latar** (0-85%, bawaan 40%).
- Ken Burns, zoom tahan-frame, dan letterbox hanya pada lapisan latar (teks papan tidak ikut bergerak); grade, bloom, grain, vignette, dan efek film papan pada hasil gabungan.
- Hanya gaya papan presentasi; tidak untuk mode film. Tahan frame pintar (smart) belum berlaku: video yang lebih pendek ditahan di frame terakhir.
- Perbaikan bug: mengganti video dengan nama yang sama kini menghapus cache frame lama (`_purge_video_cache`). Bila pernah mengganti video sebelum perbaikan ini, hapus `assets/cache_bg_video` dan `cache/scenes` di folder projek.
- Berkas: `storyvid/backdrop2d.py` (baru), `main.py`, `storyvid/renderer.py`, `storyvid/board2d.py`, `storyvid/assets.py`, `app.py`, `frontend/src`; uji: `python tests/test_backdrop.py`.

# Patch: Cerita 2D genre kedua, detektif noir

Kartu Cerita 2D (tab Cerita) kini punya pilihan **Genre**: Horor | Detektif noir. Mengganti genre mengosongkan lokasi / waktu supaya daftarnya sesuai.

- Lokasi noir: street (jalan kota + gedung + genangan), alley (gang bata, tangga darurat, tong sampah), office (kantor detektif: jendela berkerai, meja, lampu meja), rooftop (atap + tangki air + bulan).
- Waktu noir: night | dusk | storm (blood_moon otomatis jadi night). Palet `PAL_NOIR`; tampilan otomatis hampir hitam-putih, kontras tinggi (lampu hangat tersisa sedikit).
- Tokoh baru: detective (topi fedora + mantel panjang), femme (topi lebar + gaun), thug (bertubuh besar + topi pet). Pose baru: smoke (merokok), lean (bersandar).
- Properti baru: streetlamp (kerucut cahaya + genangan, berkedip saat hujan), neon (papan neon berkedip), blinds (garis cahaya tirai di atas tokoh), smoke (asap rokok + bara), car (sedan siluet + lampu depan).
- Efek memakai set yang sama (rain, flash, flicker, shake, blackout, zoom, fog, ...).
- Perencana: AI (prompt per genre, `_GENRE_BRIEF`) -> kata kunci noir (`_heuristic_noir`: gang, kantor, atap, detektif, preman, wanita misterius, rokok, mobil, neon, tembakan, hujan, ...). Cache AI terpisah per genre.
- Genre ikut dalam spesifikasi (`scene2d.genre`) dan `pengaturan_video.story.genre`; per scene tanpa UI: `"story_opts": {"genre": "noir"}`.
- Berkas: storyvid/story2d.py, storyvid/assets.py (`STORY_GENRES`), main.py (genre ke AI / kata kunci / cache), app.py (`/api/story2d/options` memuat `by_genre`), frontend (constants.js, CeritaTab.jsx; sudah di-build), templates/template_7_cerita_noir.json, tests/test_cerita.py.
- Teruji: `python tests/test_cerita.py` (termasuk noir: 4 lokasi x 3 waktu x semua tokoh/properti/efek), render offline template 7 dan cerita noir otomatis (kata kunci). Tampilan belum dilihat langsung.
- Belum: AI noir belum diuji dengan key asli; tokoh noir belum punya pose duduk (mis. di meja kantor); tidak ada senjata sengaja (tembakan hanya lewat efek kilat / guncang).

---

# Patch: Cerita 2D (siluet), genre pertama horor

Latar 2D kini punya dua gaya: **Papan presentasi** (explainer, tetap) dan **Cerita** (video bercerita). Pilih di tab Cerita > Background > Sumber = "2D otomatis" > Gaya 2D.

- Mesin baru `storyvid/story2d.py` (Pillow, tanpa aset gambar): langit + bulan, siluet berlapis (hutan, rumah tua, kuburan, lorong, kamar, jalan, desa, gua), kabut bergeser, parallax, kamera pelan mendekat, vignette + grain.
- Tokoh siluet (anak, pria, wanita, sosok tinggi, hantu) dengan pose: stand, walk, run, crouch, reach, point, cover, tremble; masuk fade / jalan / pop / rise; `approach` (makin dekat).
- Properti: jendela menyala, lentera, pintu berderit, nisan, gagak, mata di kegelapan, tangan merayap, lilin, kelelawar.
- Efek horor dipicu kalimat atau kata (`word`): flash (kilat), flicker, shake, glitch, blackout, blood, heartbeat, zoom kaget, rain, fog.
- Rencana adegan: spesifikasi JSON manual (`scene2d.style = "story"`) > cache `cache/scene2d/story-*.json` > AI (`story2d.ai_spec`) > kata kunci Indonesia (`heuristic_spec`). Lokasi/waktu yang tak disebut mengikuti scene sebelumnya.
- Kartu **Cerita 2D** (tab Cerita): genre, lokasi/waktu tetap, intensitas, kamera, perencana (AI / kata kunci saja), tampilan film. Disimpan di `pengaturan_video.story`.
- Berkas: storyvid/story2d.py (baru), renderer.py (cabang `StoryBoard`), assets.py (`BG2D_STYLES`, `STORY_GENRES`), main.py (`_resolve_story`, latar intro/hook), app.py (`_clean_story_opts`, `story_opts`, `/api/story2d/options`), frontend (constants.js, CeritaTab.jsx, GenerateForm.jsx, storyExport.js; `npm run build` sudah dijalankan), templates/template_6_cerita_horor.json, tests/test_cerita.py.
- Teruji: `python tests/test_cerita.py`; render offline (`--dummy-tts`) cerita dari kata kunci dan dari template 6; durasi video sama dengan suara; frontend build lulus. ~30 ms/frame pada 360x640.
- Belum: tampilan hasil belum dilihat langsung (hanya diperiksa lewat bentuk piksel); AI penyusun adegan belum diuji dengan key asli; belum ada editor adegan per scene di tab Scene; genre lain (selain horor) belum ada.

---

# Patch: kolase objek (gaya Vox) - frontend, template, uji

Sumber background = Gambar/video + **Gabung 2D = Kolase objek** (`bg_mix: collage`). Satu objek = satu PNG transparan `obj_scene_<n>_<k>`; objek muncul di atas kertas saat kata pemicunya diucapkan. Backend (`storyvid/collage.py`, `storyvid/cutout.py`, `main.py`, `app.py`, `prompt_gen.generate_collage`) sudah ada; patch ini menambah sisi pemakai.

- Tab Cerita: kartu **Kolase objek** (gaya masuk, gerak bawaan, latar kertas / warna / gambar, tema kertas, tampilan film). Disimpan di `pengaturan_video.collage`.
- Tab Scene: daftar objek yang bisa diedit (`CollageObjects.jsx`): thumbnail, kalimat, kata pemicu, posisi, ukuran, hilang, gaya masuk, gerak; urutkan / hapus; **Muat dari aset**, **Susun dengan AI** (`/api/collage-plan`), **Otomatis** (kosongkan daftar). Hasilnya jadi `scene2d` `{"style":"collage","objects":[...]}` di scene.
- `GenerateForm.jsx`: state `collage`, payload, impor JSON; `scene2d` kolase hanya dikirim bila mode kolase aktif. `SceneTab` menerima `bgMix`; `PromptPanel` mengirim `collage` ke `/api/scene-prompts`. `storyExport.js` menyimpan `collage`.
- Template baru `templates/template_5_kolase_objek.json`; `BACA_SAYA.md` diperbarui (tabel template + bagian "Kolase objek").
- **Perlu `npm run build`** (sudah dijalankan: lulus; `frontend/dist` terbarui).
- Teruji (`python tests/test_kolase.py`, tanpa jaringan): cutout (latar putih dibuang, lubang di dalam objek utuh, PNG transparan dan gambar tanpa latar polos tidak diubah); render `CollageBoard` dengan PNG buatan (waktu muncul sesuai kata pemicu, objek tidak masuk zona teks, 11 gaya masuk, latar gambar + post film); endpoint upload, `collage-assets`, `collage-plan` (cadangan sebar rata), `_clean_collage_opts`.
- Render penuh offline (`main.py --dummy-tts --bg-mix collage`, 2 scene): objek muncul setelah kartu judul 3 dtk, berurutan sesuai scene dan kalimat. Tanpa API key AI, scene tanpa `scene2d` jatuh ke sebar rata.
- Belum: tampilan UI di browser dan hasil render belum dilihat langsung; AI penata (`ai_plan`) belum diuji dengan key asli.

---

# Patch: objek matematika, morphing, dan efek OpenCV di papan 2D

- Objek baru (`storyvid/board_math.py`, didaftarkan lewat titik sambung `NORM`/`SIZE`/`PARTS` di `board_charts.py`): chart `function` (ekspresi aman via AST, numpy bila ada) dan `morph`; diagram `shapemorph`, `numberline`, `geometry`, `flowchart` (konektor lengkung). Jenis terdeteksi otomatis dari field (`funcs`, `from`+`to`, `edges`).
- Morphing (`storyvid/morph.py`): kontur di-resample sama banyak, disejajarkan, diinterpolasi per frame (numpy; Python murni bila tidak ada).
- Efek (`storyvid/fx_cv.py`): `warpPerspective` untuk kartu `flip` / `fold`, blur masuk, lalu vignette, grain, blur, blend mode (multiply, screen, overlay, soft_light, add, darken, lighten) dan preset film/cinema/vintage/warm/soft. Kunci baru: `enter` (elemen / `scene2d`), `post` (`scene2d`), scene `bg2d_enter`, `bg2d_post`. Cadangan Pillow bila OpenCV tidak ada.
- Berkas diubah: board_charts.py, board2d.py, renderer.py, assets.py, story_gen.py (prompt), requirements.txt (numpy), BACA_SAYA.md. Frontend tidak berubah.
- Teruji: 17 contoh x 4 tema, normalisasi ulang lewat JSON, ekspresi berbahaya ditolak, semua mode enter x preset post, jalur Pillow (`STORYVID_CV=0`). Tampilan belum dilihat langsung.

---

# Patch: preview scene sebelum render penuh

Di tab Scene, tiap scene punya tombol **Preview**. Modal menawarkan dua mode dan dua jenis suara.

- **Frame**: 9 gambar merata sepanjang scene (geser slider) atau satu detik tertentu; beberapa detik saja.
- **Video kecil**: klip scene itu saja, lebar 360 px, 12 fps, tanpa intro dan BGM (sekitar 2 detik untuk scene pendek).
- **Suara cepat** (bawaan): TTS tiruan, offline, timing kira-kira. **Suara asli**: TTS sebenarnya, hasil cache dipakai ulang.

Teknis:
- `main.py`: `--only-scene N`, `--preview-times 1.5,40%` (simpan PNG lalu berhenti, tanpa audio/encode), `STORYVID_BUILD` (folder build terpisah, tidak bentrok dengan render).
- `app.py`: `POST /api/preview`, `GET /api/preview/file/<nama>`; ditolak (409) bila render sedang berjalan. Refactor tanpa mengubah perilaku: `_params_from`, `_make_story`, `_build_cmd` dipakai bersama oleh render penuh dan preview.
- Frontend: `ScenePreviewModal.jsx` (baru), `SceneTab.jsx`, `SceneList.jsx`, `GenerateForm.jsx` (`buildPayload`). **Perlu `npm run build`** (tidak bisa dijalankan di sini: tanpa node_modules/jaringan; sintaks JSX ditinjau manual).
- Teruji: endpoint lewat Flask test client (9 frame, klip mp4, detik/persen, indeks tidak valid) dan CLI.

---

# Patch: grafik dan diagram edukasi di papan 2D

Elemen baru `chart` (bar, hbar, histogram, line, area, pie, donut, scatter, gauge) dan `diagram` (venn, cycle, pyramid, funnel, timeline, tree, mindmap, stat, versus), digambar bertahap (sumbu, batang tumbuh, garis menyapu, irisan berputar, kotak muncul berurutan). Hanya Pillow.

- Berkas baru: `storyvid/board_charts.py`. Diubah: `storyvid/board2d.py` (normalisasi idempoten untuk cache, tata letak, jadwal, `render_item`, sorotan bagian seperti batang "Feb"), `storyvid/story_gen.py` (prompt AI memilih objek visual dan contoh), template 1 dan 4 (`_petunjuk.objek_grafik_diagram`), `BACA_SAYA.md`.
- Data rusak dari AI dilewati tanpa menghentikan render; gagal gambar hanya mengosongkan elemen itu.
- Teruji: 23 contoh x tema chalk/paper/slide/dark, animasi parsial, normalisasi ulang lewat JSON, sorotan bagian, ~40 ms/frame.
- Frontend tidak berubah; `npm run build` tidak diperlukan.

---

# Patch: rapikan template untuk latar 2D papan presentasi

- Template 1 dan 4: `area_effect`, `kenburns`, dan `intro_area_effect` = `none` (latar 2D tanpa zoom); ditambah `_petunjuk.ilustrasi_judul_dinamis` (kata kunci ilustrasi judul + animasi menggambar) dan `_petunjuk.zoom_latar_2d`.
- Template 2 dan 3: sisa `bg2d_palette` dihapus; zoom/Ken Burns untuk gambar dan video tidak diubah.
- `BACA_SAYA.md`: catatan latar 2D ditambahkan.

---

# Patch: animasi menggambar ilustrasi intro dan judul scene 2D

Ilustrasi tengah (grafik, bola lampu, target, roda gigi, daftar centang, dua panel, balon obrolan, alur) kini digambar bertahap: tiap bagian dimulai dengan garis tepi yang menyapu (kiri-kanan, atas-bawah, atau diagonal), lalu warnanya menyusul. Bagian dimulai berurutan; gambar akhir sama dengan kartu judul lengkap.

- Judul scene: selesai sekitar 80% durasi fase judul (maks 4 detik); setelah itu kartu diam, efek cinematic dan teks judul tetap di atasnya.
- Intro: selesai sekitar 75% durasi intro (maks 4 detik), berjalan di bawah efek ketik; efek cinematic intro tetap diterapkan di atasnya.
- Berkas: `storyvid/board2d.py` (`HeroAnim`, `_hero_pack`, `_hero` terbagi per bagian), `main.py` (bg_fx intro). Renderer tidak berubah.
- Hanya Pillow (tanpa numpy). Render 90 frame 720x1280 sekitar 1,3 detik. Bila animasi gagal, kartu kembali ke gambar diam.

Teruji: kompilasi, 8 ilustrasi x 4 tema, kerangka frame animasi, jadwal kartu judul.

---

# Patch: background intro dan judul scene 2D dinamis (menyesuaikan tema)

Kartu judul scene dan background intro 2D tidak lagi selalu memakai ilustrasi alur yang sama. Ilustrasi tengah dipilih dari kata kunci tema teks: `flow` (alur), `growth` (grafik naik: uang, bisnis, penjualan), `idea` (bola lampu: ide, belajar, tips), `target` (tujuan, strategi, sukses), `process` (roda gigi: teknologi, sistem, digital), `steps` (daftar centang: langkah, cara, panduan), `compare` (dua panel: perbedaan, vs), `chat` (balon obrolan: percakapan, podcast).

- Judul scene: teks dari judul scene + teks elemen papan kalimat pertama. Intro: teks intro (`board2d.theme_image(..., text=...)`).
- Tanpa kata kunci, jenis dipilih stabil dari hash teks (judul berbeda -> ilustrasi bervariasi; judul sama -> selalu sama). Teks kosong -> `flow`.
- Warna mengikuti tema papan (chalk, paper, slide, dark). Berkas: `storyvid/board2d.py` (`pick_hero`, `_hero`), `renderer.py`, `main.py`.

Teruji: kompilasi, render 8 jenis di tema paper dan dark, pemilihan kata kunci.

---

# Patch: gaya 2D hanya untuk video explainer / presentasi

Gaya 2D "Pemandangan" (langit, gunung, pohon, rumah, dll.) tidak dipakai lagi. Latar 2D kini hanya **papan presentasi** (judul, kotak, daftar, tabel, panah alur, sorotan).

- Backend: `assets.BG2D_STYLES = ("board",)`; nilai lama `scene` otomatis jadi `board`. `main._resolve_scene2d` selalu memakai papan; cabang pemandangan, kartu judul pemandangan (`_ai_theme_spec`), dan background intro pemandangan dihapus. `renderer.py` selalu memakai `Board2D`. Default `bg2d_style` di `app.py` = `board`.
- Frontend (src): pilihan Gaya 2D dan Suasana dihapus dari tab Cerita; tersisa Tema papan. Perlu `npm run build` agar `frontend/dist` ikut diperbarui.
- Template: template 1 (bg 2D) kini berisi panduan papan presentasi; template 4 disesuaikan.
- Modul `storyvid/scene2d.py` tetap ada karena `board2d.py` memakai fungsi gambarnya; kode pemandangan di dalamnya tidak lagi dipanggil.

- Latar 2D tanpa zoom: `Board2D.anim_areas` kosong (tanpa zoom area) dan Ken Burns dilewati saat latar 2D aktif (`renderer._kenburns`).

Teruji: kompilasi semua berkas Python, JSON template valid, render Board2D offline tanpa AI.

---

# Patch: lipsync dua karakter untuk mode percakapan

Scene percakapan ([A]/[B]) dengan bg frame animasi mode `lipsync` kini memilih frame menurut SIAPA yang bicara, bukan hanya level suara.

- Konvensi 5 frame: `bg_0` kedua diam; `bg_1..bg_2` A bicara (setengah, lebar); `bg_3..bg_4` B bicara. Umum: m = (n-1)//2, A = 1..m, B = m+1..2m.
- Di jeda antar giliran dan setelah selesai bicara, frame kembali ke 0. Folder < 5 frame atau scene tanpa penanda: perilaku lama (satu karakter).
- "Buat prompt": scene percakapan + lipsync menghasilkan 5 prompt frame (kedua karakter tampil di tiap frame; deskripsikan keduanya di tokoh).
- main.py mengisi `speaker_spans` (detik absolut) per scene; renderer.py `_lip_frame`.

Berkas: main.py, storyvid/renderer.py, storyvid/prompt_gen.py. Tanpa perubahan frontend.
Teruji: render offline dengan 5 frame warna berbeda; urutan frame: A -> diam (jeda) -> B -> diam. Dummy TTS bernada konstan sehingga hanya frame "lebar" yang muncul; tingkat setengah/lebar mengikuti volume suara asli.

---

# Patch: mode percakapan / podcast (dua suara dalam satu scene)

Teks scene boleh memakai penanda giliran bicara `[A]` dan `[B]`. Tiap giliran disintesis dengan suaranya sendiri, disambung jeda 0,25 dtk, dan timing kata
(karaoke, sorotan kutipan/penegasan) dihitung per giliran lalu digeser ke waktu scene. Penanda tidak tampil dan tidak diucapkan.

- Suara A = suara utama; suara B = "Suara 2" di tab Audio (`tts_voice_b`, CLI `--voice-b`, per scene `voice_b`). Kosong = pasangan otomatis
  (edge: Ardi<->Gadis, Guy<->Jenny; espeak: +f3). gTTS tidak punya pilihan suara: A dan B sama (ada peringatan di log).
- Scene tanpa penanda tidak berubah (satu suara). Teks sebelum penanda pertama dibaca suara A.
- Draft AI diminta menulis dialog dengan penanda ini bila tema meminta percakapan/podcast/dialog/wawancara (story_gen.py).
- Suara 2 ikut tersimpan/terimpor di JSON cerita (`pengaturan_video.tts_voice_b`).

Berkas: storyvid/dialog.py (baru), main.py (`--voice-b`, sintesis per giliran), app.py (`tts_voice_b`: payload, impor, perintah render), storyvid/story_gen.py (prompt),
frontend: useTts.js, AudioTab.jsx, GenerateForm.jsx, storyExport.js. Perlu `npm run build`.
Teruji: render offline (`--dummy-tts`) 1 scene 4 giliran + 1 scene biasa; penanda tidak tampil, timing kata berurutan. Belum diuji dengan suara edge asli (butuh internet).
Belum ada: label/warna pembicara di layar, tes suara untuk Suara 2.

---

# Patch: aturan nama baku gambar judul (terbaca otomatis)

`judul_scene_<nomor>` (nomor = urutan scene, mulai 1) dan `judul_intro` terbaca otomatis tanpa mengisi `title_image` / `title_media`. Nama ini sama dengan
yang dibuat tombol "Buat prompt"; ekstensi bebas, awalan `title_` dari upload UI dikenali.

- Scene yang punya `title` dan `title_image` kosong diisi otomatis bila filenya ada: saat draft AI, impor JSON, dan saat render (main.py, jadi JSON lewat CLI juga).
- Intro: bila tidak ada gambar judul intro pilihan dan ada teks intro, `judul_intro` dipakai.
- Isian manual tidak ditimpa; scene dengan latar 2D dilewati. Scene tanpa `title` tidak mendapat kartu judul baru.

Berkas: storyvid/assets.py (`auto_title_image`, `fill_scene_title_images`), main.py, app.py (`_resolve_scene_assets`, `_merge_scene_hints`), templates/BACA_SAYA.md.
Tanpa perubahan frontend (tidak perlu build ulang untuk patch ini).

---

# Patch: opsi tampilan teks narasi (penuh / hanya quote & emphasis)

Tab Tampilan > "Tampilan teks narasi": **Narasi penuh** (bawaan) atau **Hanya quote & emphasis**. Suara TTS dan timing kata tetap narasi penuh;
yang berubah hanya teks di layar.

- Mode `highlight`: hanya kata di dalam "kutipan" dan **penegasan** yang digambar. Kata lain disembunyikan, sisanya ditata ulang rapat
  (font otomatis lebih besar karena kata lebih sedikit). Kalimat tanpa kutipan/penegasan tidak menampilkan teks. Gaya quote/emphasis tetap berlaku.
- Kunci JSON: `narasi_display` = `full` | `highlight` (global di `pengaturan_video`, boleh juga per scene untuk menimpa global). CLI: `--narasi-display`.
- Ikut tersimpan/terimpor di JSON cerita; template JSON + BACA_SAYA.md diperbarui.

Berkas: storyvid/renderer.py (`NARASI_DISPLAYS`, `_is_shown`, `_fit_sentence`, `_text`), main.py (`--narasi-display`), app.py (payload, impor, perintah render),
frontend: GenerateForm.jsx, TampilanTab.jsx, storyExport.js. Perlu `npm run build` (`frontend/dist` tidak ikut ditambal).
Teruji: render offline (`--dummy-tts`) kedua mode, durasi video sama. `frontend/main.py` dan `frontend/app.py` (salinan lama) tidak diubah.

---

# Patch: 2D gaya PAPAN PRESENTASI, tahap 1 (judul, kotak, daftar, tabel, panah, sorotan)

Latar 2D kini punya dua gaya: **Pemandangan** (lama) dan **Papan presentasi** (baru). Pilih di tab Cerita > Sumber background = "2D otomatis" > Gaya 2D.

- Elemen: `title`, `box` (kotak teks), `text`, `list` (poin), `table` (header + baris), `arrow` (panah alur antar kotak, label opsional),
  `highlight` (sorotan: circle | underline | rect | mark). Tiap elemen "ditulis" bertahap saat kalimatnya dibacakan
  (garis kotak berjalan lalu terisi, teks diketik, tabel muncul per baris, panah memanjang, sorotan digambar).
- Layar (`slide`): cerita panjang dibagi ke beberapa layar papan; layar baru menghapus papan sebelumnya (memudar 0,35 dtk).
- Posisi x, y, w, h opsional (0-1); tanpa posisi elemen ditumpuk otomatis (judul di atas; jarak lebih lebar bila ada panah).
- Tema: chalk (papan tulis), paper (kertas kotak-kotak), slide (bersih), dark. Kosong = pilihan AI.
- Zona narasi di bawah (sepertiga layar) dibiarkan kosong; efek area `zoom` mengarah ke elemen yang sedang dijelaskan (bisa dimatikan di kartu Animasi Area).
- AI: `story_gen.board_spec_for_scene` (Gemini lalu Groq, di-cache di projects/<p>/cache/scene2d/board-*.json). Tanpa AI: cadangan alur kotak dari kalimat.
- JSON: scene boleh membawa `scene2d` = {"style":"board", "theme", "elements"} untuk papan buatan sendiri; lihat templates/template_4_papan_presentasi.json.

Berkas: storyvid/board2d.py (baru), story_gen.py (`board_spec_for_scene`), assets.py (`BG2D_STYLES`, `BOARD_THEMES`), renderer.py (memilih `Board2D`),
main.py (`_resolve_board`, opsi `--bg2d-style`, `--bg2d-board-theme`, latar intro papan), app.py (`bg2d_style`, `bg2d_board_theme` di payload/impor),
frontend: constants.js, GenerateForm.jsx, CeritaTab.jsx, storyExport.js. Perlu `npm run build`.
Teruji: render penuh offline (`--dummy-tts`) 2 scene papan, uji 4 tema, dan uji spesifikasi rusak.

Belum ada (tahap berikutnya): rumus (pangkat, pecahan, akar) di dalam kotak.

---

# Patch: simpan cerita sebagai JSON + teks kartu Animasi Area dipersingkat

- Tab Cerita > kartu "Simpan / Impor JSON Cerita" > tombol "Simpan cerita sebagai JSON" (unduh di perangkat). Isi file:
  `theme`, `intro_text`, `title_images`, `aset_dipilih` (bg_files, bg_videos), `pengaturan_video` (semua pengaturan tingkat video,
  kunci sama dengan template), `scenes` (semua parameter tiap scene apa adanya), dan `prompt_gambar_video` (hasil tombol "Buat prompt":
  style, character, intro, scenes[].items[] berisi label, file, prompt) bila sudah dibuat.
- File itu bisa diimpor lagi lewat "Impor JSON Cerita": pengaturan dan scene dipulihkan, prompt gambar/video muncul lagi di tab Scene.
- Berkas: frontend/src/storyExport.js (baru); GenerateForm.jsx (state `promptResult` diangkat dari PromptPanel, `onSaveStory`);
  PromptPanel.jsx dan SceneTab.jsx (menerima state dari atas); CeritaTab.jsx (tombol); app.py `/api/upload-story` mengembalikan `prompts`.
- Kartu "Animasi Area (AI)" di SceneForm.jsx dan kartu Efek Gambar Intro di TampilanTab.jsx: keterangan panjang (daftar efek, daftar suara,
  catatan cache/API key) dihapus, tinggal 1-2 kalimat.
- Perlu build ulang frontend (`npm run build`); `frontend/dist` tidak ikut ditambal.

---

# Patch: tombol "Buat prompt" gambar/video/frame animasi (tab Scene, bukan 2D)

AI menulis prompt bahasa Inggris (9:16) untuk membuat background di generator gambar/video lain. Satu panggilan AI untuk semua scene,
dipicu tombol (bukan otomatis saat draft), jadi tidak menambah token draft. Latar 2D: fitur dimatikan (tidak ada yang perlu dibuat).

- Jenis per scene: gambar diam, video, frame animasi. "Otomatis" mengikuti aset bg scene (folder animasi = frame, video = video, lainnya = gambar diam);
  bisa dipaksa satu jenis untuk semua scene.
- Hemat token + konsisten: gaya visual dan tokoh ditulis SEKALI; tiap scene hanya `base`; frame hanya `deltas` pendek; video hanya `motion`.
  Aplikasi yang menyusun prompt final (base + perubahan + tokoh + gaya + akhiran tetap: 9:16, sepertiga bawah kosong, tanpa teks).
- Frame animasi mengikuti `bg_frame_mode`: sentence = 1 frame per kalimat; lipsync = 3 frame mulut (diisi aplikasi, 0 token); fps = 2-6 frame loop.
- Ikut dibuat: gambar judul scene (`judul_scene_<n>`) bila scene punya judul, dan gambar judul intro (`judul_intro`) bila ada teks intro.
- Nama file tujuan ditampilkan (bg_scene_<n>, anim_scene_<n>/bg_<i>.png, ...). Tombol Salin per prompt dan Salin semua (ada cadangan untuk http non-aman).

Berkas:
- storyvid/prompt_gen.py (baru): prepare_scenes, build_ai_prompt, compose, generate. Memakai story_gen._ai_json (Gemini lalu Groq).
- app.py: endpoint POST /api/scene-prompts (400 untuk 2D / tanpa scene, 502 bila AI gagal).
- frontend/src/components/generate/PromptPanel.jsx (baru, tanpa JSX agar bisa diuji di Node) dan SceneTab.jsx (menampilkan panel).
- Perlu build ulang frontend (`npm run build`) / jalankan dev server; `frontend/dist` di zip ini lebih tua dari `src` dan tidak dilayani Flask.

---

# Patch: template JSON disesuaikan dengan 24 efek area

- templates/template_1_bg_2d.json, template_2_bg_gambar_video.json, template_3_frame_animasi.json: blok `_petunjuk` diperbarui
  - `daftar_efek` > "efek area yang dipilih AI": 8 -> 24 efek (+ deskripsi), disamakan dengan `assets.ANIM_EFFECT_HELP`
  - aturan makhluk hidup: daftar efek yang dimatikan untuk orang/hewan diperluas; overlay tetap boleh
  - keterangan suara otomatis (`area_sfx`) mencakup efek baru
  - `panduan_memilih_efek`: baris baru, kata kunci benda/suasana -> efek (agar AI penulis naskah menyebutnya di `text`)
- templates/BACA_SAYA.md: bagian baru "Efek animasi area (24 efek)".
- Parameter JSON tidak berubah (`area_effect` tetap auto | zoom | none); efek dipilih otomatis oleh AI aplikasi, tidak ditulis di JSON.

---

# Patch: variasi efek animasi area dilengkapi (8 -> 24 efek)

Efek area yang bisa dipilih AI per kalimat (scene, kartu judul scene, intro) ditambah 16 efek baru. Semuanya otomatis ikut
dipilih AI karena daftar + deskripsinya masuk prompt (`assets.ANIM_EFFECT_HELP`), dan punya suara otomatis.

| Efek | Tampilan | Kotak yang diminta dari AI |
|---|---|---|
| fire | lidah api berkedip + cahaya hangat | benda yang menyala (lilin, obor, api unggun) |
| smoke | asap kelabu pekat naik, terbawa angin | benda sumber asap |
| fog | kabut/awan tipis bergeser pelan | area (boleh luas) |
| leaves | daun berguguran sambil berputar | area |
| petals | kelopak bunga berguguran | area |
| bubbles | gelembung naik sambil meliuk | area |
| lightning | layar menyala kebiruan + petir bergerigi, berulang ~2,6 dtk | area langit |
| embers | bara/percikan api beterbangan naik | sumber api |
| dust | debu halus melayang berkilau | area |
| confetti | konfeti warna-warni berjatuhan | area |
| flutter | bendera/kain berkibar (pangkal di kiri kotak) | rapat di objek |
| shake | bergetar (gempa, mesin, ledakan) | rapat di objek |
| glitch | pecah warna RGB + irisan bergeser | rapat di objek |
| kilau (shine) | pita cahaya miring menyapu benda | rapat di objek |
| blink | lampu berkedip tidak stabil | rapat di objek |
| spotlight | sekitar objek menggelap, objek jadi sorotan | rapat di objek |

## storyvid/renderer.py
- Fungsi baru: `draw_fire`, `draw_smoke` (+ `_plume`), `draw_fog`, `draw_leaves`, `draw_petals` (+ `_draw_falling`), `draw_bubbles`,
  `draw_lightning`, `draw_embers`, `draw_dust`, `draw_confetti`, `apply_flutter` (+ `_col_warp`), `apply_shake`, `apply_glitch`,
  `apply_shine`, `apply_blink`, `apply_spotlight`. Dipanggil dari `render_area_key`. Semua deterministik per (seed, waktu), tanpa numpy.

## storyvid/assets.py
- `ANIM_EFFECTS`, `ANIM_EFFECT_HELP` (deskripsi untuk AI), `ANIM_EFFECT_SFX` (suara otomatis; `dust` sengaja tanpa suara).

## storyvid/story_gen.py
- Prompt AI: aturan ukuran kotak per kelompok efek, anjuran memvariasikan efek antar kalimat, `spotlight` boleh untuk menyorot orang/hewan.

## storyvid/scene2d.py
- `zoom_blocked`: untuk orang/hewan juga dilarang flutter, shake, glitch, blink, shine, fire, embers, lightning (efek overlay seperti
  daun, konfeti, kabut, spotlight tetap boleh).
- Elemen latar 2D `campfire` kini memakai efek `fire` (sebelumnya `pulse`).

## frontend
- `constants.js`: `AREA_EFFECT_LIST` dan `AREA_SFX_HINT` diperbarui; teks di `frontend/dist` sudah ikut ditambal. Untuk build bersih jalankan `npm run build`.

---

# Patch: zoom crop dimatikan, diganti zoom penuh layar

- storyvid/renderer.py `make_area_key`: efek area `zoom` TIDAK lagi memotong lalu menempel area (apply_local_zoom tidak dipakai lagi).
  Semua zoom (mode auto maupun "zoom saja", scene, kartu judul, intro) memakai zoom penuh seluruh frame ke arah objek;
  jendela potong dijaga agar objek tidak terpotong. Skala maks: benda/pemandangan 1.30 (`FZOOM_MAX_OBJ`), makhluk hidup 1.16 (`FZOOM_MAX`).
  Makhluk hidup pada latar 2D tetap tanpa zoom (seperti sebelumnya).
- storyvid/assets.py: deskripsi efek zoom untuk AI diperbarui (zoom penuh layar).
- frontend constants.js: label "Zoom penuh layar saja". Jalankan `npm run build`.

---

# Patch: draf AI ikut mengatur gaya video (transisi, efek suara, cinematic, font, dll.)

Sebelumnya draf AI hanya menulis narasi/judul; semua gaya scene berisi nilai bawaan UI. Sekarang AI juga memilih semuanya.

## storyvid/style_ai.py (BARU)
- `style_catalog()` / `style_prompt()`: daftar nilai valid (font di assets/fonts, gaya font, highlight, efek suara bawaan + unggahan
  projek, transisi, efek judul, kenburns, grade, posisi teks) + panduan memilih sesuai suasana cerita, dikirim ke AI.
- `apply_ai_style()`: validasi SEMUA field gaya dari AI (nilai tak dikenal dibuang, angka dijepit ke rentang aman) dan melengkapi
  yang kosong dengan cadangan berbasis suasana cerita (horor, sejarah, sains, sedih, hangat, netral). Kunci efek suara yang
  sengaja dikosongkan AI (`""`) tetap senyap. Dipanggil sebelum `sanitize_story`.
- Field per scene: title_font, title_style, title_effect, title_duration, title_pause_before/after, title_transition (+duration, +sfx),
  transition_in/dir/duration/sfx, frame_transition (+duration), frame_sfx, text_pos, effects (kenburns, kb_amount, grade,
  grade_amount, grain, letterbox, bloom, vignette, glow).
- Blok `settings` (tingkat video): narasi_font, intro_font, intro_style, intro_quote, highlight_style, quote_style, emphasis_style,
  intro_effects (cinematic intro), serta intro_transition, open_transition(+duration), open_sfx, typing_sound, intro_pause_before/after,
  end_pause. Gaya tampilan selalu terisi; pengaturan waktu/suara hanya disertakan bila AI memilihnya (tidak menimpa isian pengguna).

## storyvid/story_gen.py
- `generate_story(..., style_catalog=None)` dan `build_system_prompt(..., style_catalog)`: skema gaya masuk ke system prompt (juga pada retry),
  ditambah pengingat di pesan user. Hasil divalidasi `style_ai.apply_ai_style`.

## app.py
- `/api/story-draft` menerima `ai_style` (bawaan true) dan mengembalikan `settings` (divalidasi `_clean_video_settings`).
- `_merge_scene_hints(..., ai_style=True)`: gaya dari UI tidak lagi menimpa pilihan AI (semua field gaya di UI selalu berisi nilai
  bawaan sehingga dulu selalu menang). Teks/judul/bg/bgm dan pengaturan animasi background (bg_fps, bg_frame_mode) dari UI tetap dipakai.
  Scene tambahan buatan AI tidak lagi mewarisi gaya scene terakhir pengguna.

## frontend
- `GenerateForm.jsx`: state `aiStyle`, kirim `ai_style`, lalu `applyVideoSettings(data.settings)` setelah draf.
- `CeritaTab.jsx`: kotak centang "AI juga mengatur gaya video" (matikan untuk perilaku lama: gaya dari form dipakai).
- PENTING: jalankan `npm run build` di folder frontend agar `frontend/dist` diperbarui.

---

# Patch latar 2D (storyvid)

## storyvid/scene2d.py
- Perbaiki crash `TypeError: 'NoneType' object is not callable` pada elemen `custom` tanpa x/y (add() ganda di layout).
- Perbaiki elemen tergambar ganda (tree, tree, house, house, ...) dan `at_desk` pada orang di meja.
- Skala koordinat `shapes` ditentukan sekali per elemen (0..1 / 0..100 / 0..1000), bukan per angka.
- `custom` tanpa bentuk valid dibuang di normalize_spec.
- `person` punya 8 varian: man, woman, child, soldier, farmer, merchant, worker, elder (+ `skin`, `hair`).
- Cadangan kata kunci memetakan prajurit/petani/pedagang/pekerja/kakek/anak/ibu dll ke varian (maks 3 tokoh).
- Kotak elemen `custom` mengikuti rasio bentuk (aspect 0.35..2.4); rumus idempoten.
- Bentuk `curve` tidak lagi terpotong saat normalisasi ulang (MAX_CUSTOM_PTS 512, iterasi haluskan adaptif).

## storyvid/story_gen.py
- Prompt: wajib `variant` untuk person, panduan + contoh figur `custom` (astronaut).
- Batas bentuk 16/elemen, 40 titik/bentuk. Token keluaran: Gemini 8192, Groq 6144.

## main.py
- Versi cache scene2d `s2d-v3` -> `s2d-v4` (spesifikasi lama tanpa varian dibuat ulang).

## frontend/src/components/generate/GenerateForm.jsx, CeritaTab.jsx
- (diganti, lihat bagian "Sumber background global" di bawah)
- PENTING: jalankan `npm run build` di folder frontend agar `frontend/dist` (build lama) diperbarui.

## Perbaikan: objek 2D tertutup teks narasi
- storyvid/scene2d.py: `layout()` menata semua objek di "panggung" atas (`STAGE_RATIO = 0.64` dari tinggi layar); ukuran elemen ikut diskala. Hanya tanah/lantai yang tetap memanjang sampai dasar layar. Ubah `STAGE_RATIO` bila zona teks perlu lebih luas/sempit.
- storyvid/renderer.py: untuk latar 2D, anchor y teks narasi (dari text_areas) tidak boleh di atas 0.66 tinggi layar.

## Latar 2D otomatis dari kata kunci tema (judul scene + intro)
- storyvid/scene2d.py: fungsi baru `palette_from_text`, `has_theme_keywords`, `theme_spec`, `theme_image`.
  Palet: pilihan eksplisit (`bg2d_palette`) > kata kunci teks (malam, pagi, hujan, kantor, ...) > palet scene.
  Tanpa kata kunci benda sama sekali -> pemandangan umum (awan, bukit, pohon).
- Kartu judul scene (bg_source=2d): bila judul memuat kata kunci, latar dibuat dari kata kunci judul
  (benda, tokoh, waktu/cuaca), termasuk benda yang tidak ada di spesifikasi scene. Tanpa kata kunci -> cara lama.
- main.py: background intro otomatis. Bila `--intro-text` ada, pengguna tidak memilih title image, dan scene 1
  memakai latar 2D, gambar 2D dibuat dari kata kunci teks intro (file build/intro_bg2d.png).
  Title image pilihan pengguna tetap diprioritaskan.

## Sumber background GLOBAL (bukan per scene)
- Sebelumnya `bg_source` / `bg2d_palette` dipilih per scene sehingga satu video bisa campur scene 2D dan non-2D.
  Sekarang satu setelan untuk seluruh video: kartu "Sumber Background (Global)" di tab Cerita.
- frontend: `GenerateForm.jsx` (state + payload `bg_source`, `bg2d_palette`), `CeritaTab.jsx` (kartu global),
  `SceneForm.jsx` / `SceneTab.jsx` (pilihan per scene dihapus; bila global = 2D, form scene hanya menampilkan
  keterangan dan menyembunyikan pemilih background file), `constants.js` (dihapus dari EMPTY_SCENE dan grup "Terapkan ke semua").
- app.py: `bg_source` / `bg2d_palette` dibaca dari payload, menimpa isian tiap scene sebelum story ditulis, dan diteruskan ke
  main.py lewat `--bg-source` / `--bg2d-palette`. Bila global = 2D, daftar gambar background boleh kosong.
- main.py: opsi baru `--bg-source {file,2d}` dan `--bg2d-palette`; bila diberikan, menimpa nilai per scene di JSON cerita.
  Tanpa opsi, nilai `bg_source` di JSON cerita tetap dipakai (kompatibel dengan CLI lama).
- Kartu judul scene dan background intro otomatis ikut 2D karena semua scene sekarang seragam.
- PENTING: jalankan `npm run build` di folder frontend agar `frontend/dist` (build lama) diperbarui.

## Perbaikan: judul scene tidak berubah ke 2D walau sumber background 2D
- Penyebab: `storyvid/renderer.py` di zip adalah versi lama; kartu judul masih memakai gambar file bg scene
  (title_bg jatuh balik ke bg scene) sehingga menutup latar 2D. Perbaikan title_bg untuk 2D hanya ada di renderer.py
  yang diunggah terpisah dan sempat tidak ikut terbawa.
- Sekarang `storyvid/renderer.py` memuat perbaikan itu: kartu judul 2D memakai gambar 2D dari kata kunci judul
  (title_frame) kecuali pengguna memilih gambar judul (title_image) atau title_bg sendiri.
- Diuji: scene dengan bg file merah + bg_source 2d -> kartu judul berwarna langit/tanah 2D (sebelumnya merah).

## UI: field media judul/intro dari aset disembunyikan saat sumber 2D
- SceneForm.jsx: kotak "Background Judul Scene" (pilih/upload gambar judul scene) diganti keterangan bila sumber global = 2D.
- TampilanTab.jsx: bagian gambar/background/video judul opening, "Gambar judul (pre-roll)", FPS media judul, dan slider
  durasi pre-roll disembunyikan bila 2D (diganti keterangan background intro otomatis).
- app.py: bila global = 2D, title_images/title_bg/scene_title_images diabaikan dan `title_image`/`title_bg` tiap scene
  dikosongkan (pilihan lama yang tersisa di form tidak menimpa latar 2D).
- main.py: bila `--bg-source 2d`, daftar title image diabaikan; background intro dibuat otomatis dari kata kunci teks intro.
- PENTING: jalankan `npm run build` di folder frontend agar `frontend/dist` diperbarui.

## Perbaikan: kartu judul scene 2D kosong / aset minim
- Penyebab 1: kartu judul hanya memakai latar tema bila judul memuat kata kunci. Judul tanpa kata kunci (mis. "Bab 1: Awal Mula")
  hanya berupa gradasi langit polos tanpa objek. Sekarang selalu ada gambar: AI > kata kunci > pemandangan umum.
- Penyebab 2: jalur judul scene dan intro tidak memanggil Gemini/Qwen, hanya ~31 elemen pustaka lewat kata kunci.
- main.py: fungsi baru `_ai_theme_spec` (Gemini -> Qwen, di-cache `cache/scene2d/theme-*.json`) menyusun spesifikasi untuk judul
  scene (judul + kalimat pertama sebagai konteks) dan teks intro, termasuk bentuk `custom` berkoordinat. Disimpan di `scene["title_scene2d"]`.
- storyvid/scene2d.py: `Scene2D(..., title_spec=)` dan `theme_image(..., spec=)`; `_static_spec` menyeragamkan elemen ke kalimat 0.
- storyvid/renderer.py: meneruskan `title_scene2d` ke Scene2D.
- Tanpa API key / AI gagal: otomatis memakai kata kunci, lalu pemandangan umum (tidak pernah kosong).
- Catatan: kartu judul masih gambar jadi (tanpa animasi menggambar garis).

## Animasi menggambar di kartu judul scene 2D
- storyvid/scene2d.py: `fit_title_timeline(total)` memadatkan jadwal menggambar agar selesai di ~85% durasi kartu judul;
  `title_frame(t)` menggambar objek bertahap (garis tepi berjalan, warna menyusul). `title_frame()` tanpa t = gambar jadi.
- storyvid/renderer.py: fase judul memakai `title_frame(t)` selama animasi, lalu gambar jadi. Tidak berlaku bila pengguna
  memakai title_image / title_bg sendiri.
- Teks judul tampil seperti biasa di atas gambar; objek mulai digambar sejak awal kartu (termasuk saat jeda sebelum judul).

## Template (3 jenis) + perbaikan gambar judul scene tidak termuat saat edit
- templates/: template_1_bg_2d.json, template_2_bg_gambar_video.json, template_3_frame_animasi.json (+ BACA_SAYA.md).
  Memuat font (narasi/intro/judul), style (judul, highlight, quote, emphasis), transisi, SFX, TTS, BGM, dan sinematik.
- assets/fonts/: 11 file font berlisensi OFL untuk dipakai template.
- Penyebab judul tidak termuat: (1) form scene tidak punya field `title_image` sama sekali (hanya `title_bg`), padahal render memakainya;
  (2) nama dari JSON ("judul_scene_1") tak sama dengan nama file ("title_judul_scene_1.png") sehingga <select> kosong.
- Perbaikan: field baru "Gambar Judul Scene" di SceneForm.jsx (pilih/upload); nama aset disamakan otomatis (tanpa/dengan ekstensi,
  awalan title_, huruf besar/kecil) di frontend (`canonAsset`) dan backend (`_resolve_scene_assets` saat upload JSON);
  nama yang tetap tak ditemukan tampil sebagai opsi "⚠ nama (file tidak ditemukan)". `assets.find_title` kini juga menemukan title_<nama>.
- Backend/Frontend: pengaturan global `bg_source` dan `bg2d_palette` kini ikut dimuat dari `pengaturan_video` (sebelumnya terbuang).
- PENTING: jalankan `npm run build` di folder frontend.

## Tanpa zoom-crop pada makhluk hidup + objek 2D yang terlewat AI
- Penyebab 1 (terpotong aneh): efek area `zoom` memotong kotak objek lalu memperbesarnya. Pada orang/hewan tubuh ikut terpotong.
- storyvid/scene2d.py: `living_kind()`, `zoom_blocked()`. Zoom dilarang untuk SEMUA makhluk hidup (orang, hewan, tumbuhan);
  goyang/riak/denyut/kerlip juga dilarang untuk orang & hewan (menekuk tubuh). Tumbuhan tetap boleh `sway`.
  `person` kini tanpa efek; elemen `custom` makhluk hidup (field `living`/`name`) otomatis tanpa efek; `anim_areas` melewati elemen tsb.
- storyvid/renderer.py `_build_zoom_keys`: penjaga terakhir. Area (dari AI vision maupun cache lama) berlabel makhluk hidup
  tidak dianimasikan walau mode scene `area_effect = zoom`. Ken Burns satu layar tidak berubah.
- storyvid/story_gen.py: prompt vision melarang zoom pada makhluk hidup dan meminta field `living`; item AI berlabel hidup dibuang boxnya.
- Penyebab 2 (gambar tidak sesuai teks): AI jarang membuat `custom` + `shapes` untuk objek di luar pustaka (kucing, ikan, pesawat, ...).
  Pipeline baru `_fill_missing_objects` (setelah spec utama): (1) AI mendaftar objek konkret per kalimat, (2) objek yang belum
  tercakup elemen mana pun digambar satu per satu dengan prompt kecil khusus `shapes` (2 percobaan, Gemini lalu Qwen),
  (3) gagal -> bentuk bawaan hewan (`scene2d.fallback_figure`: kucing, anjing, sapi, kuda, kambing, domba, babi, kelinci, singa,
  harimau, rusa, ikan) -> kalau tidak ada, dilewati. Maks 5 objek/scene.
- Prompt utama: aturan WAJIB `custom` + `name` + `living`, plus contoh hewan. Figur hidup dengan < 4 bentuk dibuang (kotak polos).
- `heuristic_spec` (tanpa AI/API key) kini juga menggambar hewan yang disebut narasi memakai bentuk bawaan.
- main.py: cache `s2d-v4` -> `s2d-v5` dan `s2d-theme-v1` -> `s2d-theme-v2` agar spesifikasi lama (tanpa objek terlewat) dibuat ulang.
- Biaya: +1 panggilan kecil per scene (daftar objek) dan +1-2 per objek yang terlewat. Semua di-cache.

## Anti zoom-crop makhluk hidup per sumber background + video tanpa efek animasi
- Sumber GAMBAR diam dan FRAME ANIMASI: deteksi area AI kini jalan untuk keduanya (frame pertama jadi acuan; sebelumnya hanya gambar diam).
  Area makhluk hidup (orang/hewan/tumbuhan) yang minta `zoom` tidak lagi di-crop: renderer memakai ZOOM PENUH seluruh frame
  (`apply_full_zoom`, maks `FZOOM_MAX = 1.16`) ke arah objek; jendela digeser/diperkecil agar objek tidak terpotong.
  Efek lain (goyang/riak/denyut/kerlip) pada orang/hewan tetap mati; pohon boleh `sway`. Benda mati tetap zoom-crop biasa.
- Sumber VIDEO: semua efek animasi mati: area effect (zoom/sway/riak/uap/hujan/dst) dan Ken Burns. Deteksi AI juga dilewati (hemat API).
  Color grade/bloom/grain/letterbox/vignette tetap mengikuti pengaturan (bukan efek animasi objek).
- Latar 2D: makhluk hidup tetap tanpa efek (tidak ada zoom penuh).
- assets.py: `bg_kind(root, nama)` -> frames | video | image | none. renderer.py: `self.bg_kind`. main.py: `_resolve_anim_areas` memakai bg_kind.
- Prompt vision: makhluk hidup -> `living: true`, box rapat seluruh tubuh, effect zoom (diubah jadi zoom penuh oleh renderer).
- Cache area lama tetap valid (label hewan dikenali lewat kata kunci). Hapus <projek>/cache/anim_areas bila ingin AI membaca ulang.

## Petunjuk efek untuk Meta AI di template JSON
- templates/template_1/2/3: blok baru `_petunjuk` (setelah `_catatan`): cara pakai, aturan output/naskah, daftar semua efek beserta kapan memakainya,
  panduan mood -> efek, aturan makhluk hidup/video, dan petunjuk sumber background per template (2D: daftar objek; gambar/video & frame animasi: panduan `_prompt_gambar`).
- Template 2 dan 3: tiap scene punya contoh `_prompt_gambar` (T3 berupa daftar prompt per frame). Kunci berawalan `_` diabaikan; field scene lain
  tetap diteruskan backend sehingga upload tidak terpengaruh.
- templates/BACA_SAYA.md: bagian "Petunjuk untuk Meta AI".

## Judul hanya gambar diam + cinematic/animasi AI pada judul + suara otomatis
- Dihapus: dukungan video dan frame animasi pada title intro dan title scene (`title_bg`, `title_bg_fps`, `--title-bg-fps`, `bg_frames` di `render_handwriting`). Background scene berupa frame/video -> kartu judul memakai frame pertamanya.
- renderer.py: fungsi bersama `make_area_key`, `window_env`, `render_area_key`, `area_sfx_events` dan kelas `TitleFx` (animasi area AI + Ken Burns, grade, bloom, grain, letterbox, vignette). Dipakai kartu judul scene (efek scene) dan intro (`--intro-effects`, `--intro-area-effect`).
- story_gen.py: `anim_area_for_title` + prompt khusus judul/intro. main.py: `_resolve_title_area` (cache `title-*.json`), `_cached_anim_areas`.
- anim.py: `render_handwriting` merender lead + ketik + tail sekaligus dengan `bg_fx` per frame (CRF 18).
- Frame animasi mode "sentence": animasi area AI aktif lagi; area kalimat ke-N dibaca dari frame ke-N (1 panggilan AI kecil per kalimat, di-cache). Mode fps/lipsync tetap tanpa animasi area. UI SceneForm mengikuti aturan ini.
- Suara otomatis (`assets.ANIM_EFFECT_SFX`, `--no-area-sfx`, `area_sfx` di UI Audio): zoom -> rise, goyang/salju -> angin, riak -> air, denyut -> dengung, uap -> desis, hujan -> gemericik, kerlip -> kerlip. SFX bawaan baru di sfx_builtin.py; `audio.overlay_sfx` mendukung (detik, path, gain, durasi) dengan loop.
- Frontend: TampilanTab (kartu "Efek Gambar Intro", pemilih gambar diam saja), SceneForm, GenerateForm, AudioTab, CineControls(showGlow).
- Template: `title_bg*` dihapus; ditambah `intro_effects`, `intro_area_effect`, `area_sfx`, `_petunjuk.petunjuk_nama_gambar`, `_nama_gambar` per scene.
- PENTING: jalankan `npm install && npm run build` di folder frontend agar `frontend/dist` diperbarui.

## Pustaka efek suara diperluas
- sfx_builtin.py: +13 suara bawaan (thunder, birds, crickets, fire, waves, boom, glitch, shutter, page, heartbeat, bubble, chime, fall); total 26 (muncul otomatis di semua dropdown SFX).
- assets.STORY_SFX_KEYWORDS + `story_sfx_event`: suara suasana otomatis dari kata kunci kalimat (satu per kalimat, dengan batas kata; ambient diulang selama kalimat). SceneRender.area_sfx_events memakainya; mengikuti toggle `area_sfx`. Dilewati bila file suara yang sama sudah dipakai efek AI kalimat itu.

## Papan presentasi 2D: tata letak rapi + latar menarik (board2d.py)
- Panah tidak lagi menembus teks/kotak: ujung panah dihitung dari kotak isi yang TEPAT (`_ink_rect`, teks/daftar lebih sempit dari kotak tata letaknya).
  Panah lurus dipakai bila jalurnya bebas; bila terhalang, dirutekan siku-siku (grid + Dijkstra, `_route_orth`) mengitari elemen lain dengan sudut membulat.
  Panah kedua tidak memakai saluran yang sama dengan panah sebelumnya (penalti saluran berimpit/persilangan).
- Label panah (`label`) diletakkan di tempat kosong: di garis bila segmen cukup panjang, di SAMPING garis bila pendek; tidak menimpa kotak/teks/label lain.
- Elemen yang bertumpuk (posisi x/y dari AI saling menimpa, atau campuran elemen berposisi dan tanpa posisi) dipisahkan otomatis (`_separate`), jarak antar elemen yang
  dihubungkan panah dilebarkan; bila tetap gagal, ditumpuk ulang vertikal.
- Panah/sorotan dicari di layar (slide) yang sama dulu; panah lintas layar dibuang; panah/sorotan baru muncul sesudah elemen yang dituju (kalimat dinaikkan otomatis).
- Sorotan kini bisa menarget isi sel tabel (satu baris) dan butir daftar; sorotan default pada kotak = bingkai (rect), bukan elips besar.
- Latar baru (`_build_base`, hanya Pillow, di-cache): papan tulis (debu kapur, bekas hapusan, serat kayu), kertas kotak-kotak (margin, lubang binder, selotip),
  slide (cahaya gradien, petak titik) dan gelap (cahaya neon, rasi titik). Latar scene hanya dekorasi halus di tepi; kartu judul + intro (`theme_image`)
  ditambah ilustrasi alur mini di tengah (kotak, panah, grafik batang, bola lampu).

---

# Patch: gaya animasi teks intro, font judul scene lebih kecil, letak judul scene

Berlaku untuk semua mode latar (2D, gambar/video, frame animasi).

- Intro: opsi baru `intro_anim` (`--intro-anim`): `typewriter` (bawaan, klik mesin ketik), `word` (kata demi kata), `fade`, `slide_up`, `zoom`, `blur_in`. Kursor hanya untuk typewriter. Bila "suara" intro aktif: typewriter = klik mesin ketik; `word` = pop per kata; lainnya = satu bunyi pendamping (chime/whoosh/rise/sparkle). Berkas: `storyvid/anim.py`, `storyvid/audio.py` (`cue_track`), `main.py`, `app.py`.
- Judul scene: font awal 6,6% lebar (sebelumnya 10%), banner 15% tinggi (sebelumnya 22%), teks di tengah banner dan otomatis mengecil bila panjang.
- Letak judul scene: `title_pos` = `top` (bawaan) | `center` | `bottom`, per scene atau lewat "Terapkan ke semua scene" (kelompok judul). Berkas: `storyvid/renderer.py`, `storyvid/assets.py`, `app.py`.
- UI: sumber React diubah (`CeritaTab.jsx`, `SceneForm.jsx`, `GenerateForm.jsx`, `constants.js`, `storyExport.js`). `frontend/dist` perlu dibangun ulang (`npm install && npm run build` di folder `frontend`).

---

# Patch: font judul scene lebih besar + ukuran otomatis dari jumlah karakter

- Bawaan `title_size` = `auto`: font judul scene dihitung dari jumlah karakter (12,5% lebar untuk judul sangat pendek, turun bertahap sampai 6% untuk judul panjang), lalu otomatis mengecil lagi bila tidak muat. Pilihan manual tetap ada: `small` (6%), `medium` (8,5%), `large` (10,5%), `xlarge` (12,5%). Per scene atau lewat "Terapkan ke semua scene" (kelompok judul).
- Banner mengikuti jumlah baris dan ukuran font (maks 26% tinggi layar).
- Berkas: `storyvid/renderer.py`, `storyvid/assets.py`, `app.py`, `templates/*.json`, `frontend/src` (`constants.js`, `SceneForm.jsx`; perlu build ulang frontend).


---

# Patch: variasi konsep video (hook-first + pembuka quote)

- Hook pembuka: `--hook-mode off|auto|text`, `--hook-text`, `--hook-anim`, `--hook-duration`. Kalimat hook dibacakan (TTS suara scene 1) dan tampil sebagai kartu quote di atas latar intro yang digelapkan, SEBELUM intro. auto = field `hook` di cerita, atau dipilih otomatis (`assets.pick_hook`). Durasi otomatis 2,5-9 dtk. Gaya (style/font/quote) mengikuti intro.
- Pembuka scene bergaya quote: `--open-mode title|quote`, `--open-anim`; per scene `open_mode`, `open_quote`, `open_anim`. Kartu quote menggantikan banner judul, judul scene jadi label kecil; teks otomatis dari narasi bila `open_quote` kosong; durasi mengikuti panjang quote (`assets.quote_text_dur`, 2,5-7 dtk, tidak kurang dari title_duration). Kartu senyap seperti kartu judul.
- Berkas: `main.py`, `storyvid/anim.py` (kelas `QuoteCard`), `storyvid/assets.py`, `storyvid/renderer.py`, `app.py`, `templates/*.json`, `frontend/src` (`constants.js`, `GenerateForm.jsx`, `CeritaTab.jsx`, `SceneForm.jsx`, `storyExport.js`).
- UI: kartu "Variasi Konsep Video" di tab Cerita; "Pembuka scene" + "Teks quote" di form scene. PENTING: jalankan `npm install && npm run build` di folder frontend agar `frontend/dist` diperbarui.


---

# Patch: cold open + ringkasan akhir (recap)

- Cold open: `--cold-open` menghilangkan intro dan gambar judul pre-roll; judul scene tampil sebagai label kecil di pojok kiri atas (open-mode baru `chip`, bisa juga dipilih per scene) selama ±3 dtk pertama narasi. Scene `chip` tidak punya kartu judul (durasi judul 0).
- Ringkasan akhir: `--recap-mode off|auto|text`, `--recap-points "a|b|c"`, `--recap-title`. auto = field `recap` di cerita, atau satu poin per scene (`assets.pick_recap`: frasa **bold** >= 3 kata, atau kalimat pertama). Minimal 2, maksimal 6 poin. Judul + poin dibacakan (suara scene terakhir); poin bernomor muncul satu per satu mengikuti suara di atas frame terakhir yang digelapkan/diburamkan. Jeda akhir scene terakhir dipersingkat (maks 0,4 dtk) saat ada ringkasan.
- Berkas: `main.py`, `storyvid/anim.py` (`RecapCard`), `storyvid/assets.py`, `storyvid/renderer.py` (`_chip_draw`), `app.py`, `templates/*.json`, `frontend/src` (`constants.js`, `GenerateForm.jsx`, `CeritaTab.jsx`, `storyExport.js`).
- UI: kartu "Variasi Konsep Video" di tab Cerita (cold open, ringkasan akhir); opsi pembuka scene bertambah "Label judul kecil di pojok". Jalankan `npm install && npm run build` di folder frontend.
