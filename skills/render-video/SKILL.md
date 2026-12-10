---
name: render-video
description: Render video storyvid tanpa UI lewat flag main.py. Pakai saat user minta "render video", "buat video dari cerita/projek", "preview scene", atau mengubah gaya video, background, karakter, papan, efek, suara/TTS, BGM lalu merender.
---

# Render video tanpa UI

Semua perintah dijalankan dari root projek storyvid dengan Python venv (`.venv\Scripts\python` di Windows).

Daftar lengkap parameter ada di `references/parameter.md`. Baca bagian yang relevan sebelum menulis atau mengubah nilai (file panjang: bila output terpotong, baca per rentang baris sampai habis). Nama aset dan nilai terbaru dari kode: `python skills/render-video/scripts/list_params.py`.

## Alur
1. Tentukan sumber: projek yang ada (`projects/<nama>/cerita.json`) atau file JSON (mis. `templates/*.json` + `--project <nama>`). Cerita baru: tulis JSON dengan format di `references/parameter.md` bagian 1.
2. Cek perintah: `python skills/render-video/scripts/render.py <nama> --print`
3. Preview cepat (tanpa suara asli): tambahkan `-- --dummy-tts --only-scene 1 --preview-times 20%,70%` lalu periksa PNG hasilnya.
4. Render penuh: `python skills/render-video/scripts/render.py <nama>`
5. Laporkan path MP4, durasi, dan baris `PERINGATAN` / `dilewati` / `[peringatan]` dari log. Aset yang hilang diganti diam-diam oleh latar biasa, jadi log harus dibaca.

## Dua cara menjalankan
**Runner (disarankan).** `render.py` membaca `pengaturan_video` di JSON, mengubahnya menjadi flag memakai fungsi `app.py` yang sama dengan UI, lalu menjalankan `main.py`.

```
python skills/render-video/scripts/render.py <projek|file.json> [--project P] [--out v.mp4]
       [--set kunci=nilai ...] [--print] [--no-cache] [-- <flag main.py>]
```
- `--set` menimpa kunci `pengaturan_video`, mis. `--set bg2d_board_theme=modern --set tts_engine=edge`. Nilai objek berupa JSON.
- Flag setelah `--` diteruskan ke `main.py` dan menang atas flag sebelumnya.

**main.py langsung.** `python main.py cerita.json --project-root projects/<nama> -o hasil.mp4 [flag]`. `main.py` TIDAK membaca `pengaturan_video`; semua pengaturan video harus jadi flag. Cerita AI dari tema: `python main.py -g "tema" --script-format edukasi --bg-source 2d`.

## Hal yang perlu dijaga
- Render lebih dari 300 detik akan terputus di alat dengan batas waktu. Jalankan di terminal biasa, atau pecah: `-- --cache-scenes 1` per scene, lalu render penuh (frame diambil dari cache).
- `main.py` menghapus folder build saat mulai. Runner memakai `build_cli/`. Bila memanggil `main.py` langsung saat UI sedang render, set `STORYVID_BUILD` ke folder lain.
- Engine `edge`, `gtts`, `aistudio` butuh internet; `aistudio` memakai kredit berbayar. Fitur AI (papan, cerita 2D, kolase, area animasi, stiker, keypop) memakai API key di `.env`. Jangan menampilkan isi `.env`.
- `--only-scene` mematikan intro, hook, dan ringkasan.
- Banyak kunci `pengaturan_video` bersyarat (mis. `intro_*` butuh `intro_text`, `bgm_*` butuh `bgm`); lihat bagian awal `references/parameter.md` sebelum menyimpulkan sebuah kunci "tidak bekerja".
- Butuh `ffmpeg` di PATH.
