# Parameter storyvid

Isi: 1 Format naskah, 2 Video & gaya, 3 Background, 4 Karakter, 5 Papan 2D, 6 Efek & transisi, 7 TTS, 8 Audio, 9 Semua flag main.py, 10 Environment.

Kunci `pengaturan_video` = nama flag dengan garis bawah (`--intro-style` -> `intro_style`), kecuali yang disebut khusus.

Dua penyaring nilai (rentang di tabel = rentang efektif runner bila keduanya berbeda):
- Runner (`render.py`): isi `pengaturan_video` dibaca apa adanya lalu divalidasi `_params_from` (app.py); nilai di luar rentang dijepit, pilihan tak dikenal jatuh ke bawaan.
- Impor UI (`_clean_video_settings`): hanya menyimpan kunci yang dikenal (mis. `intro_duration` tidak ikut saat JSON dimuat di UI, tetapi tetap bekerja di runner).

Opsi bersyarat (tidak dikirim ke `main.py` bila induknya mati):
- `intro_duration`, `intro_style`, `intro_anim`, `intro_quote`, `intro_bg`, `intro_font_pct`, `typing_sound*` hanya berlaku bila `intro_text` terisi.
- `hook_anim`, `hook_text`, `hook_duration` hanya bila `hook_mode` bukan off; `recap_points`, `recap_title` hanya bila `recap_mode` bukan off.
- `open_mode` hanya dikirim bila bukan `title` (`open_anim` ikut).
- `bgm_volume`, `bgm_fade_*`, `bgm_ducking` hanya bila `bgm` terisi; `bgm_duck_depth`/`bgm_duck_hold` hanya bila `bgm_ducking` true.
- `title_duration` hanya bila ada gambar judul yang benar-benar ada di folder `title`.
- `bg2d_enter` menjadi `--card-enter` hanya bila `open_transition` = none.
- `stickers` hanya dikirim bila `mode` bukan off. `concept` ditimpa otomatis oleh `script_format` bila formatnya punya konsep (masalah_solusi).

## 1. Format naskah

### JSON cerita
```json
{"_format": "storyvid-cerita", "_versi": 1, "theme": "Judul", "intro_text": "", "title_images": [],
 "aset_dipilih": {"bg_files": [], "bg_videos": []},
 "pengaturan_video": {"size": "720x1280", "fps": 24, "tts_engine": "edge", "tts_voice": "id-ID-ArdiNeural"},
 "scenes": [{"title": "Pembuka", "text": "Kalimat satu. **Kata penting** di sini.", "bg": "bg_scene_1"}]}
```
Field root yang juga dibaca: `voice`, `voice_b`, `cast` {"Budi": {"voice", "preset"}} (maks 8 entri), `tone`, `hook` (maks 120 karakter), `recap` [maks 6 poin, 90 karakter], `recap_title` (maks 40), `concept`, `description`, `title_duration` (bawaan 3 dtk; dipakai scene yang tidak mengisi `title_duration`), `entities` [{id, type: character|location|prop (selain itu jadi prop), name, desc, file}]. Kunci berawalan `_` diabaikan. `theme` (alias `video_theme`) = judul video; `intro_text` (alias `intro`) dibersihkan dari `**` dan baris baru.

### Teks narasi
- `**kata**` penegasan; tanda kutip = kutipan.
- Dialog: `[A] ... [B] ...` atau nama `[Budi] ...` (maks 6 pembicara disarankan). Penanda tidak diucapkan.

### Field scene
- Isi: `text` (wajib; scene tanpa teks dibuang), `title`, `narration` (on | off = mode film; off/false/0/no/mati dianggap off), `peran` (masalah | solusi; kosong = otomatis), `mood`, `entities` (daftar id entitas root yang tampil; id tak dikenal dibuang).
- Scene dengan `bg` kosong memakai bg scene sebelumnya; field lama `char`, `emotion`, `move`, `lipsync` dibuang.
- Suara: `voice`, `tone`, `bgm`, `ambience` (maks 2, nama unik: {"name", "volume" 0.03-0.35, bawaan 0.12}; nama harus ada di assets/bgm, yang tidak ada dibuang). Bisa juga daftar string nama saja.
- Teks: `anim` (karaoke | popin | typewriter; bawaan karaoke, nilai lain jadi karaoke), `text_pos` ({top|middle|bottom}-{left|center|right}, bawaan bottom-center), `narasi_display`, `narasi_font`, `quote_style`, `emphasis_style`, `emphasis_color`, `keypop_style`.
- Judul: `title_image` (kosong + `title` terisi = otomatis `judul_scene_<n>` bila ada; kosong lagi = bergilir dari `title_images` root), `title_font`, `title_style` (id gaya font, bawaan gold_luxury), `title_effect` (bawaan slide_up), `title_pos` (top | center | bottom; bawaan top), `title_size` (auto | small | medium | large | xlarge), `title_duration` (bawaan 3 dtk), `title_pause_before`, `title_pause_after` (>= 0), `title_transition` (bawaan none), `title_transition_duration` (0-3, bawaan 0.5), `title_transition_sfx`.
- Pembuka: `open_mode` (title | quote | chip; kosong = ikut global), `open_quote` (teks polos; disarankan maks 140 karakter), `open_anim`, `open_style`, `open_bg`, `open_font`, `open_quote_parts`.
- Transisi: `transition_in` (kosong = ikut global `--scene-transition`, bawaan fade; daftar di bagian 6), `transition_dir` (left | right | up | down; kosong = ikut global), `transition_duration` (0 = ikut global 0.6), `transition_sfx`. Isian SFX berupa nama file di assets/sfx (path dibuang).
- Background: lihat bagian 3. Kunci `bg_source`, `bg_mix`, `bg2d_*` per scene DITIMPA oleh nilai global (`pengaturan_video`, atau scene pertama bila global kosong). Efek: `effects`, `area_effect` (auto | zoom | none; bawaan auto).
- Stiker manual: `stickers` {"items": [{"kind": icon|emoji, "name", "sentence" (mulai 0), "word" (maks 40), "pos" (mis. left-top), "size", "enter", "motion", "exit": sentence|hold|scene (bawaan sentence), "color" hex}], "mascot": [{"sentence", "expr", "pose"}]}. Maks 3 item per kalimat (kelebihan bergeser ke kalimat berikutnya, di kalimat terakhir dibuang). Bisa juga berupa daftar item langsung.

### Jenis naskah (`script_format`)
film, cerita, storyteller, drama, podcast, wawancara, edukasi, tutorial, explainer, vlog, berita, dokumenter, motivasi, horor, review, komedi, promosi, bandingkan, masalah_solusi, fakta, dongeng, sejarah. Kosong = otomatis. `masalah_solusi` menyalakan konsep label; `bandingkan` membuat papan tabel A vs B.

Pasangan bawaan UI (runner TIDAK menerapkannya otomatis, tulis sendiri bila mau):

| Format | cold_open | hook_mode | open_mode | recap_mode |
|---|---|---|---|---|
| edukasi, masalah_solusi, fakta, bandingkan | false | auto | title | auto |
| cerita | false | auto | quote | off |
| drama, film | true | off | chip | off |
| vlog, promosi | true | auto | chip | off |
| tutorial | false | off | title | auto |

## 2. Video & gaya
| Kunci | Nilai |
|---|---|
| size | LxT (3-4 digit), mis. 540x960, 720x1280 (bawaan), 1080x1920 |
| fps | 5-60 (bawaan 24) |
| out_name | nama MP4; path dibuang, karakter selain huruf/angka/`_-.` jadi `_`, `.mp4` ditambah otomatis; bawaan `<projek>.mp4` di `projects/<projek>/output` |
| intro_text, intro_duration | teks pembuka; durasi ketik 0.5-30 dtk (kosong = otomatis) |
| intro_anim, hook_anim, open_anim | typewriter, word, fade, slide_up, zoom, blur_in (bawaan: intro typewriter, hook word, open fade) |
| intro_style | elegant_white (bawaan), gold_luxury, neon_cyan, sunset_gradient, soft_pastel, mono_bold, horor_blood. `title_style` (judul scene, bawaan gold_luxury) hanya per scene; tidak ada kunci global |
| intro_bg | bubble, splash, torn, sticky, brush, comic, glass, fire, blood |
| intro_quote | bg-shade, left-border, italic-quote (array; [] = polos) |
| intro_font, narasi_font | nama file di assets/fonts |
| intro_font_pct | 2-16 (% lebar); null/kosong = otomatis sesuai jumlah karakter (7.5 bila diisi tanpa angka valid) |
| intro_pause_before / after, end_pause | 0-15 dtk (1 / 3 / 0) |
| title_media, title_images, title_duration | gambar judul pre-roll (hanya gambar diam di folder `title`/`bg`; video dan folder animasi tidak didukung; `title_media` = pilihan gambar latar judul opening, alias `title_bg`); durasi 0.5-30 dtk (bawaan 3; impor UI mengizinkan 60 tetapi runner menjepit ke 30) |
| highlight_style | gold_on_black (bawaan), white_on_dark, neon_cyan, sunset |
| quote_style | left-border, bg-shade, italic-quote |
| emphasis_style / emphasis_color | bold, underline, bg-highlight / gold, rainbow |
| narasi_display | full, highlight, summary, keypop |
| keypop_style | plain, board, stamp, sticker, ribbon, marker, neon (kosong = AI) |
| hook_mode, hook_text, hook_duration | off (bawaan), auto, text; teks maks 300 karakter (hasil hook maks 120); durasi 2.5-9 dtk (kosong = otomatis) |
| cold_open | true/false |
| open_mode | title, quote, chip |
| recap_mode, recap_title, recap_points | off (bawaan), auto, text; judul maks 40 karakter; poin dipisah `\|` (maks 6 poin, 90 karakter per poin) |
| concept | off, masalah_solusi |

Font: AbrilFatface, AnonymousPro-Bold, Anton, Bangers, BebasNeue, Bungee, Cardo-Bold, ComicRelief-Bold, Creepster, CrimsonText-Bold, DejaVuSans-Bold, FiraSans-Bold/Medium, Lobster, Monoton, Pacifico, PermanentMarker, Poppins-Bold/Medium, Righteous, Satisfy, Shrikhand, SpecialElite, font.ttf (nama file lengkap, umumnya `-Regular.ttf`; format .ttf/.otf; path dibuang, nama yang tidak ada = font otomatis).

## 3. Background
| Jenis | Pengaturan |
|---|---|
| Gambar diam | bg_source=file, `bg`=bg_scene_<n> (png/jpg/jpeg/webp) |
| Video | `bg`=file mp4/mov/mkv/webm; `video_end` (video lebih pendek dari narasi): loop, hold, smart (bawaan smart = AI memilih frame tahan di tengah video, gagal otomatis jadi hold; `VIDEO_HOLD_SMART=false` di .env mengubah bawaan jadi hold) |
| Frame animasi | `bg`=folder anim_scene_<n> (frame png/jpg); `bg_frame_mode`: fps (bawaan), sentence, lipsync (`bg_lipsync` lama dipetakan ke lipsync); `bg_fps` (bawaan 24); `frame_transition` (bawaan fade), `frame_transition_duration` (0.05-2, bawaan 0.3), `frame_sfx` |
| Multi klip | `bg_clips` [..] (urut), `clip_xfade` (crossfade, bawaan 0.3); atau nama _k1, _k2 (klip lanjutan _k2.._k9 dikumpulkan otomatis dari `bg`=..._k1). Klip pertama (`bg`) WAJIB video, bila bukan `bg_clips` diabaikan; hanya untuk bg_source=file |
| Film | `narration`=off, `film_auto` (true = klip diambil otomatis dari aset bg_scene_<n>_k1.._k9 atau bg_scene_<n>, mengalahkan pilihan manual; tanpa aset jatuh ke pilihan manual dengan PERINGATAN), `film_duration` (dtk, bawaan 6, rentang 1-600; hanya dipakai bila tanpa video/latar 2D, bila ada video durasinya = panjang video); `film_clips` (angka | auto), `film_style` (cine | vlog), `film_dialog` (ai | off) hanya memengaruhi pembuatan prompt |
| Kartu foto | bg_mix=card; bg_scene_<n>_s1..s4 |
| Latar papan | bg_mix=backdrop; `bg2d_dim` 0-0.85 (0.4) |
| Kolase objek | bg_mix=collage; obj_scene_<n>_<k> PNG transparan |
| Papan 2D | bg_source=2d, bg2d_style=board |
| Cerita 2D | bg_source=2d, bg2d_style=story |
| Hybrid | bg_source=2d, bg2d_style=hybrid (cerita + papan) |

Aset projek: `projects/<nama>/assets/bg/`. Sumber background global menimpa isian scene (tidak bisa dicampur dalam satu video). Ekstensi dikenal: gambar .png .jpg .jpeg .webp; video .mp4 .mov .mkv .webm; frame animasi .png .jpg; BGM dan SFX .mp3 .wav .ogg .m4a .flac. Nama `bg` di JSON boleh tanpa ekstensi dan huruf besar/kecil bebas (dicocokkan ke aset yang ada); aset yang tidak ditemukan dilaporkan `[peringatan]`. File berpola obj_scene_<n>_<k> adalah objek kolase, bukan latar scene.

`bg2d_palette`: auto, day, sunset, night, dawn, overcast, snow, indoor_warm, indoor_cool.

**Kolase** (`collage`): enter = pop, fade, slide_left, slide_right, slide_up, slide_down, drop, flip, fold, blur, none (kosong = otomatis); motion = still, float, wobble, pulse (kosong = otomatis); bg = paper (bawaan), color (+`color` hex 6 digit), image (+`image` nama file); text = on (bawaan), off. Maks 4 objek per kalimat; exit = sentence | scene.
Manual: `scene2d` {"style":"collage","objects":[{"name","sentence","word","pos":"left-top","size":"small|medium|large","enter","motion","exit":"sentence|scene"}]}.

## 4. Karakter
Field lama `char`, `emotion`, `move` sudah dihapus. Karakter ada di empat tempat.

**Cerita 2D** (`story`): genre = horror (bawaan), noir, fairy, fantasy, education; setting (kosong = otomatis); time = night, dusk, blood_moon, storm, dawn, day (kosong = otomatis); intensity = low, mid (bawaan), high; camera = on (bawaan), off; look = silhouette (bawaan), color (hanya berlaku untuk fairy/fantasy; education selalu berwarna); dim 0-0.85 (hybrid, bawaan 0.4); planner = ai (bawaan), keyword.
- setting: forest, house, graveyard, corridor, bedroom, road, village, cave, alley, office, street, rooftop, tale_forest, castle, kampung, meadow, mountain, magic_forest, glow_cave, ruins, cliff, classroom, library, lab, campus, parliament, assembly (dibatasi per genre).
- kind: child, man, woman, tall, ghost, detective, femme, thug, king, princess, official, farmer, kancil, tiger, turtle, wolf, dragon, wizard, knight, elf.
- pose: stand, walk, run, crouch, reach, point, cover, tremble, smoke, lean, cheer, bow, cast, howl.
- props (maks 10): window, lantern, door, tombstone, crow, eyes, hand, candle, bat, streetlamp, neon, blinds, smoke, car, bird, flower, chest, crystal, torch, sword, portal, mushroom.
- fx (maks 10): flash, flicker, shake, glitch, blackout, blood, heartbeat, zoom, rain, fog, fireflies, sparkle.
- enter_fx: fade, walk, pop, rise; facing: left, right; size: small, medium, large; maks 4 tokoh per scene, 6 pemeran tetap.

Nilai yang diterima per genre (di luar daftar dibuang; tokoh asing diganti `man`). Tanda `(x)` di kolom setting/time = nilai bawaan genre itu:

| Genre | setting (bawaan) | time (bawaan) | kind | props | pose | fx |
|---|---|---|---|---|---|---|
| horror | forest (forest), house, graveyard, corridor, bedroom, road, village, cave, cliff | night (night), dusk, blood_moon, storm | child, man, woman, tall, ghost, wolf | window, lantern, door, tombstone, crow, eyes, hand, candle, bat | stand, walk, run, crouch, reach, point, cover, tremble, howl | flash, flicker, shake, glitch, blackout, blood, heartbeat, zoom, rain, fog |
| noir | street (street), alley, office, rooftop | night (night), dusk, storm | detective, femme, thug, man, woman | streetlamp, neon, blinds, smoke, car, window, door | stand, walk, run, point, smoke, lean, reach | sama dengan horror |
| fairy | tale_forest (tale_forest), castle, kampung, meadow | day, dawn, dusk (dusk), night | king, princess, farmer, child, man, woman, kancil, tiger, turtle, wolf | lantern, candle, bird, flower, chest, window | stand, walk, run, point, reach, cheer, bow, howl | fireflies, sparkle, rain, fog |
| fantasy | mountain, magic_forest (magic_forest), glow_cave, ruins, cliff | day, dawn, dusk (dusk), night | wizard, knight, elf, dragon, man, woman, child, wolf | crystal, torch, sword, portal, mushroom, chest, bird | stand, walk, run, point, reach, cast, cheer, howl | fireflies, sparkle, fog, rain, flash |
| education | meadow (meadow), house, bedroom, office, corridor, street, alley, road, rooftop, village, kampung, forest, mountain, cave, cliff, castle, ruins, graveyard, classroom, library, lab, campus, parliament, assembly | day (day), dawn, dusk, night | man, woman, child, official, farmer, kancil, tiger, turtle, wolf | window, door, flower, bird, car, streetlamp, lantern, candle | stand, walk, run, crouch, point, reach, cheer, bow | sparkle |

Objek kustom cerita 2D (digambar AI, di luar properti bawaan): maks 8 per scene; `place` = held (dipegang), worn (dipakai tokoh), on (di atas benda lain), beside (di samping tokoh), ground (bawaan), high (melayang/tinggi); `slot` (untuk worn, bawaan torso) = head, eyes, torso, feet, back.

Manual: `scene2d` {"style":"story","genre","setting","time","intensity","characters":[{"id","kind","x","to","facing","size","enter","exit","enter_fx","approach","acts":[{"sentence","pose"}]}],"props":[{"kind","sentence","x"}],"fx":[{"kind","sentence","word"}]}. Indeks `sentence` mulai 0. Hybrid: {"style":"hybrid","dim":0.4,"story":{...},"board":{...}}.

**Maskot & stiker** (`stickers`, objek):
- mode off (bawaan), auto, manual; kinds [emoji, icon] (bawaan keduanya); density low, mid (bawaan), high; style sticker (bawaan), flat; scope file (bawaan), all; enter/motion kosong = otomatis.
- enter pop, bounce, fade, slide_left/right/up/down, spin, zoom, draw; motion still, float, bounce, wobble, pulse, swing, spin, heartbeat.
- mascot: on (bawaan false), variant (man bawaan, woman, child, elder, worker, farmer, merchant, doctor, robot), pos left/right (bawaan right), size small/medium (bawaan)/large, skin light (bawaan)/tan/brown/dark, hair (hex), color (hex), talk (bawaan true). Flag `--sticker-mode` menimpa `--stickers`; `--mascot` mengaktifkan maskot; `--mascot-variant` memilih varian.
- Ikon: check, cross, question, alert, bulb, magnifier, clock, chart_up, chart_down, lock, key, shield, target, star, bell, mail, flag, rocket, trophy, arrow_*, chat, pin, sparkle, flame, bolt, eye, hourglass, calendar, cart, plus, wifi. Ekspresi: happy, neutral, surprised, sad, thinking, angry, excited, scared. Pose: idle, wave, cheer, point, think, shrug, hands_up.

**Lipsync gambar**: frame bg_0..bg_2 (satu tokoh) atau bg_0..bg_4 (dua tokoh: 0 diam, 1-2 A, 3-4 B).

## 5. Papan 2D
| Kunci | Nilai |
|---|---|
| bg2d_board_theme | chalk (bawaan), paper, slide, dark, whiteboard, blueprint, sticky, comic, notebook, modern |
| bg2d_text_anim | type, word, fade, slide, pop, none |
| bg2d_counter, bg2d_steps | on, off (kosong = ikut AI) |
| bg2d_slide | on (kosong = satu papan) |
| bg2d_frame | off, phone, tablet, window, card |
| bg2d_enter | pop, flip, fold, blur, none |
| bg2d_post | film, cinema, vintage, warm, soft, musafir (alias `musafir_waktu`, `musafirwaktu`, `mw`); kosong = tanpa efek |

Manual: `scene2d` {"style":"board","theme","elements":[...]} (maks 24; x,y,w,h 0-1; `sentence` mulai 0; `slide` opsional).
- Kunci tingkat atas papan: `camera` off | soft | normal (bawaan) | strong (zoom maks 1.0 / 1.16 / 1.32 / 1.5); `text_anim` (alias `anim`, bawaan type); `counter`, `cursor`, `pop` (bool, bawaan true); `enter` (alias `masuk`); `post` (alias `efek_gambar`, `look`); `icons` (ikon otomatis).
- Batas: list maks 6 butir (70 karakter), tabel maks 5 kolom x 7 baris (22 karakter per sel), label arrow 24, judul frame 40, nomor step 4 karakter. Elemen yang berada di wadah memakai `in` (id frame); satu frame memuat maks 6 elemen. `box` boleh punya `icon` (nama elemen vektor, mis. sun, moon, cloud, tree, house, lamp, book, laptop, phone, gear, heart); `list`/`table` boleh `icons`. `photo` butuh `src` file yang ada (jika tidak, elemen dibuang); `highlight` butuh `target`; `arrow` butuh `from`+`to` atau x1,y1,x2,y2. Frame: phone, tablet, window, card (alias hp, ponsel, jendela, browser, kartu, dst. dipetakan).
- Badge `step` otomatis dibuat bila ada >= 2 layar (`slide`) atau >= 2 kalimat yang punya elemen isi; matikan dengan bg2d_steps=off.
- type: title{text}, text{text}, box{id,text,color}, list{items}, table{cols,rows}, arrow{from,to,label}, highlight{target,shape: circle|underline|rect|mark}, chart, diagram, photo{src}, frame, step.
- warna: blue, red, green, yellow, purple, orange, teal, pink, gray.
- chart `kind`: bar, hbar, histogram, line, area, pie, donut, scatter, gauge, function{funcs,xmin,xmax,marks}, morph{from,to}.
- diagram `kind`: venn, cycle, pyramid, funnel, timeline, tree, mindmap, stat, versus, numberline, geometry{figure}, flowchart{nodes,edges}, shapemorph{items}.
- Contoh: `templates/template_4_papan_presentasi.json`.

## 6. Efek & transisi
- Transisi: fade, slide, cover, wipe, zoom, blur, flash, dip, circle, none. Arah: left, right, up, down. Dipakai untuk intro_transition, open_transition (+duration 0.1-5, open_sfx), scene, judul, frame.
- `effects` (scene) / `intro_effects`: kenburns (none, zoom_in, zoom_out, pan_left, pan_right), kb_amount 0.02-0.4, grade (none, warm, cold, teal_orange, sepia, bw, vintage, silhouette), grade_amount 0-1, grain 0-1, letterbox 0-0.25, bloom 0-1, vignette 0-0.9, glow bool.
- title_effect: none, fade, slide_up, zoom, blur_in, typewriter, glow_pulse.
- area_effect / intro_area_effect: auto, zoom, none. Pada auto AI memilih: zoom, sway, ripple, pulse, steam, rain, snow, sparkle, fire, smoke, fog, leaves, petals, bubbles, lightning, embers, dust, confetti, flutter, shake, glitch, shine, blink, spotlight.
- SFX file: camera-click, creaking-door, door-close, glass-breaking, notification, opening-door, paper-tearing, splashing-water, swipe, whoosh. Bawaan: awalan `bawaan-` (whoosh, swipe, pop, ding, click, thud, sparkle, rise). sfx_volume 0-2 (bawaan 0.8). Nama SFX = nama file di assets/sfx (path dibuang); `open_transition` bawaan none, `open_transition_duration` bawaan 0.8, `intro_transition` bawaan fade, `transition_duration` global bawaan 0.6, `transition_dir` global bawaan left.

## 7. TTS
`tts_engine`: gtts (bawaan), edge, espeak, aistudio, dummy.

| Engine | tts_voice | Catatan |
|---|---|---|
| gtts | id, en | tanpa pilihan suara; dialog terdengar sama |
| edge | id-ID-ArdiNeural, id-ID-GadisNeural, suara *Multilingual* | timing kata asli (paling akurat) |
| espeak | id, en+m1, en+f1 | offline, perlu espeak terpasang |
| aistudio | lihat di bawah | berbayar kredit |
| dummy | - | nada tes, tanpa internet |

Suara aistudio perempuan: Paijah (bawaan), Sarah, Ayu, Sri, Sumiati, Nurhayati, Sulastri, Zainab, Dewi, Fitri, Wulan, Laras, Intan, Siti. Laki-laki: Tukiran, Rudi, Ahmad, Paimin, Slamet, Bambang, Paijo, Agus, Joko, Herman, Supardi, Mulyadi, Dimas, Wahyu, Gilang, Budi.

`tts_preset` / `tone`: netral, formal, santai, ceria, berita, dongeng, dramatis, sedih, tegang, misterius, bisik, tenang, horror.
`tts_unit`: scene, sentence. `sentence_pause`: dynamic, off. `pause_scale`: 0.3-2.
`tts_cast`: {"Budi": {"voice": "...", "preset": "..."}} (maks 8 pemeran, suara maks 80 karakter; nama harus valid sebagai penanda `[Nama]`). Dialog: maks 6 pembicara, jeda antar giliran 0.25 dtk.
`aistudio` (bawaan): base URL https://aistudio.id/v1, model tts-1, suara Paijah, teks dipecah per 450 karakter, timeout 300 dtk, 4 kali coba ulang (ubah lewat env AISTUDIO_TTS_TIMEOUT / CHUNK / RETRIES). `tts_preset` di JSON harus salah satu nama preset (bagian ini); yang tak dikenal dibuang. Di runner `tts_voice` bawaan = kosong (tidak menghapus suara per scene) dan `tts_engine` bawaan gtts.
Prioritas suara: scene.voice > --voice > root voice. Mengisi `tts_voice` di runner menghapus suara per scene (sama dengan UI). Intonasi: scene.tone > --tts-preset > root tone.

## 8. Audio
- bgm (nama di assets/bgm tanpa ekstensi; ekstensi .mp3 .wav .ogg .m4a .flac), bgm_volume 0-1 (0.2; impor UI mengizinkan 1.5 tetapi runner menjepit ke 1), bgm_fade_in 0-10 (1), bgm_fade_out 0-10 (2.5), bgm_ducking (bool, bawaan false), bgm_duck_depth 3-30 dB (12), bgm_duck_hold 0-2 dtk (0.6).
- BGM tersedia: bird-chirping-bgm, cave-water-dripping-bgm, cold_iron_against_bone, cozy-midnight-rain-bgm, cricket-chirping-in-mountain-bgm, ejah_music-taco-bell-bong-sfx-460818, gentle-rain-bgm, love-scene-romeo-amp-juliet-bgm, Scary_Wind, soundreality-wrong-place, under_the_floorboards, Water_Drips_2, Wave_Tunnel, winter-wind, wolf-howl-bgm.
- typing_sound (bool, bawaan false; hanya bila `intro_text` terisi), typing_sound_volume 0-1 (0.6; runner menjepit ke 1).

## 9. Semua flag main.py
- Dasar: `story` (posisi), `-o/--out`, `--project-root`, `--size`, `--fps`.
- Preview/cache: `--dummy-tts`, `--only-scene N`, `--preview-times "2,50%"`, `--scene-cache`, `--cache-scenes N,N`.
- AI cerita: `-g/--generate TEMA`, `--script-format`, `--api-key`, `--base-url`, `--model`, `--max-tokens` (6000), `--gemini-key`, `--bg-files`.
- Intro: `--intro-text`, `--intro-duration`, `--intro-anim`, `--intro-style`, `--intro-font`, `--intro-font-pct`, `--intro-font-size`, `--intro-bg`, `--intro-quote`, `--intro-pause-before`, `--intro-pause-after`, `--intro-transition`, `--intro-effects JSON`, `--intro-area-effect`, `--intro-typing-sound`, `--typing-sound`, `--typing-sound-volume`.
- Hook/pembuka/ringkasan: `--hook-mode`, `--hook-text`, `--hook-anim`, `--hook-duration`, `--cold-open`, `--open-mode`, `--open-anim`, `--card-enter` (pop, flip, fold, blur, none), `--recap-mode`, `--recap-points`, `--recap-title`, `--concept`.
- Judul scene: `--title-images`, `--title-duration`, `--title-effect`, `--title-style`, `--title-font`.
- Teks: `--narasi-font`, `--narasi-display`, `--keypop-style`, `--highlight-style`, `--quote-style`, `--emphasis-style`, `--emphasis-color`.
- Background: `--bg-source`, `--bg-mix`, `--bg2d-style`, `--bg2d-palette`, `--bg2d-board-theme`.
- Transisi: `--scene-transition`, `--transition-duration` (0.6), `--transition-dir`, `--open-transition`, `--open-transition-duration`, `--open-sfx`, `--sfx-volume`, `--end-pause`.
- Suara: `--tts-engine`, `--voice`, `--tts-preset`, `--tts-unit`, `--sentence-pause`, `--pause-scale`.
- BGM: `--bgm`, `--bgm-volume`, `--bgm-fade-in`, `--bgm-fade-out`, `--bgm-ducking`, `--bgm-duck-depth`, `--bgm-duck-hold`.
- Stiker: `--stickers JSON`, `--sticker-mode`, `--mascot`, `--mascot-variant`.

Tanpa flag tersendiri (lewat JSON scene; runner mengisinya dari `pengaturan_video`): bg2d_text_anim, bg2d_counter, bg2d_slide, bg2d_frame, bg2d_steps, bg2d_enter, bg2d_post, bg2d_dim, story, collage, tts_cast.

Flag yang TIDAK diisi runner dari JSON (isi lewat `-- <flag>` atau per scene): `--scene-transition` (bawaan fade), `--transition-duration` (0.6), `--transition-dir` (left), `--title-effect`, `--title-style`, `--title-font`, `--intro-font-size`, `--intro-typing-sound`, `--sticker-mode`, `--mascot`, `--mascot-variant`, `--bg-files`, serta kelompok AI cerita (`-g`, `--api-key`, `--base-url`, `--model`, `--max-tokens`, `--gemini-key`). Runner menambahkan `--scene-cache` sendiri (matikan dengan `--no-cache`).

Bawaan `main.py` bila flag tidak diberikan: `--fps` 24, `--size` 720x1280, `--tts-engine` gtts, `--hook-mode` off, `--recap-mode` off, `--intro-anim` typewriter, `--hook-anim` word, `--open-anim` fade, `--intro-transition` fade, `--open-transition` none, `--title-duration` 3.0, `--sfx-volume` 0.8, `--bgm-volume` 0.20, `--typing-sound-volume` 0.6, `--end-pause` 0, `--sentence-pause` dynamic, `--tts-unit` scene, `--pause-scale` 1.0, `--max-tokens` 6000. `--intro-quote` menerima daftar dipisah koma (bg-shade, left-border, italic-quote) atau `none` untuk teks polos; `--card-enter` menerima pop, flip, fold, blur, none. `--preview-times` berisi detik atau persen (mis. `2,50%`), maks 24 titik pada preview UI.

## 10. Environment (.env)
GEMINI_API_KEY, GROQ_API_KEY, NVIDIA_API_KEY, AISTUDIO_API_KEY, CLARIO_API_KEY, NAWAKU_API_KEY.
Opsional: STORYVID_BUILD, STORYVID_CV=0 (tanpa OpenCV), STORYVID_EDGE_LANG (id-ID), VIDEO_HOLD_SMART, AISTUDIO_TTS_TIMEOUT / CHUNK / RETRIES.
