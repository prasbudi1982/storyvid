"""story_gen: generate cerita JSON menggunakan model OpenAI-compatible (default: openai/gpt-oss-120b)."""
import json
import os
import re
from pathlib import Path

from . import assets, scene2d

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None

DEFAULT_MODEL = "openai/gpt-oss-120b"
NVIDIA_DEFAULT_MODEL = "mistralai/mistral-large-4-1t-a52b"
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(ROOT, ".env")


def _load_env():
    """Baca variabel dari file .env di root proyek (jika ada), tanpa menimpa env yang sudah ada."""
    if not os.path.exists(ENV_PATH):
        return
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


SYSTEM_PROMPT = """Anda adalah seorang Story Teller profesional yang handal dalam merangkai berbagai macam topik (sejarah, misteri, motivasi, sains, fiksi, horor, edukasi, maupun cerita umum) menjadi narasi video yang menarik dan koheren.

Buat cerita/narasi dalam format JSON yang valid, tanpa teks di luar JSON.

Skema JSON:
{
  "title": "Judul narasi/cerita",
  "intro_text": "Teks pembuka singkat yang dianimasikan menulis (typewriter) sebelum cerita dimulai. 3-8 kata, menarik, TANPA tanda kutip dan TANPA **bold**.",
  "description": "Deskripsi tema 1-2 kalimat (maks 200 karakter) yang merangkum isi cerita.",
  "voice": "id-ID-ArdiNeural",
  "scenes": [
    {
      "bg": "nama_bg",
      "text": "Teks narasi atau dialog yang mengalir secara kronologis dan logis menyambung dari scene sebelumnya.",
      "title": "Judul singkat tampilan awal scene (opsional, boleh kosong). Teks ini HANYA ditampilkan di layar, JANGAN diucapkan oleh AI/TTS.",
      "anim": "karaoke"
    }
  ]
}

Aturan umum:
- WAJIB isi "intro_text": teks pembuka 3-8 kata yang memancing rasa ingin tahu (judul gaya hook), TANPA tanda kutip, TANPA **bold**, TANPA titik di akhir.
- WAJIB isi "description": 1-2 kalimat ringkas tentang tema/isi cerita (maks 200 karakter).
- Topik bebas sesuai permintaan user (bisa fiksi, non-fiksi, sejarah, sains, horor, motivasi, edukasi, dll.).
- Alur narasi WAJIB koheren, mengalir, runtut, dan tidak loncat-loncat dari scene awal hingga akhir. Setiap scene harus menyambung logis dengan scene sebelumnya.
- Teks menggunakan bahasa Indonesia yang baik, menarik, dan sesuai dengan target audiens topik tersebut.
- Setiap kalimat dalam field "text" MAKSIMAL 120 karakter. Jika kalimat lebih panjang, pecah menjadi dua kalimat atau lebih.
- BATAS SCENE: MAKSIMAL 5 SCENE. Lebih sedikit lebih baik daripada JSON terpotong.
  Setiap scene maksimal 3 kalimat (total ~300 karakter).
- Output HANYA JSON valid murni, tidak ada markdown code block (tanpa ```json ... ```).
- JANGAN mengisi field "text_areas" atau "anim_areas" di scene mana pun. Posisi teks ditentukan sistem, dan area animasi dipetakan oleh sistem vision terpisah (Gemini) dari isi tiap kalimat. Cukup isi field "text" dengan narasi; kedua field itu akan diabaikan.


- GAYA NARASI VARIATIF (WAJIB): Setiap scene HARUS kaya gaya, bukan teks datar. Terapkan aturan berikut:
  1. **Kutipan dramatis**: Gunakan tanda kutip ganda ("...") untuk dialog, monolog, atau quote tokoh. Contoh: "Aku tidak akan menyerah," kata Budi.
  2. **Penekanan kata**: Bungkus kata/frasa penting dengan **dua bintang** (**kata**). Ini akan ditampilkan sebagai teks emas/berkilau di video. Gunakan maksimal 1-2 kali per scene. Contoh: Ini adalah **momen paling berharga** dalam hidupnya.
  3. **Retoris**: Sisipkan pertanyaan retoris yang membuat penonton berpikir. Contoh: "Apakah kita pernah benar-benar menghargai waktu?"
  4. **Kontras tempo**: Campur kalimat pendek (2-5 kata) untuk penekanan dramatis, dan kalimat panjang (20-40 kata) untuk penjelasan/refleksi.
  5. **Metafora/analogi**: Gunakan perbandingan yang hidup, terutama untuk topik non-fiksi. Contoh: "Seperti sungai yang mengalir, waktu tidak pernah menunggu."
  6. **Angka konkret**: Jika topik non-fiksi, sebutkan angka/fakta spesifik (bukan "banyak" tapi "lebih dari 3 juta").
  7. **Variasi pembuka**: Jangan setiap scene dimulai dengan "Pada suatu hari" atau "Di sebuah tempat". Gunakan pembuka berbeda: deskripsi, pertanyaan, quote, aksi, atau data.
  8. **Kata kerja aktif**: Hindari "adalah", "merupakan" bila bisa diganti kata kerja aktif. "Budi membangun desa" lebih baik dari "Budi adalah pembangun desa".
- TANDA PENANDA KHUSUS (dipakai renderer):
  - **teks** (dua bintang) → ditampilkan sebagai teks emas + glow. Maksimal 2 frasa per scene.
  - "teks" (kutipan ganda) → ditampilkan dengan tanda kutip natural (TTS tetap membacanya).
  - JANGAN memakai markdown lain seperti _italic_, __bold__, atau # heading — tidak didukung.
- NARASI HARUS BERAGAM ANTAR SCENE:
  - Scene 1: pembuka yang memukau (hook) — quote, pertanyaan, atau fakta mengejutkan.
  - Scene 2-3: pengembangan cerita/argumen.
  - Scene terakhir: refleksi/kesimpulan dengan penekanan pada takeaway.
- Setiap scene boleh memiliki field "title": DESKRIPSI singkat isi scene itu (satu kalimat, maksimal 80 karakter), ditampilkan sebagai kartu judul sebelum narasi dimulai. JANGAN diucapkan dalam narasi/TTS dan jangan hanya mengulang kalimat pertama narasi. Kosongkan "" jika tidak perlu.

Jika topik adalah NON-FIKSI (sejarah, sains, teknologi, politik, research, edukasi, motivasi, dll.):
- JANGAN memaksa nama pemain/karakter fiktif.
- Struktur narasi: Pendahuluan (mengapa topik ini penting) → Isi inti (fakta, penjelasan, argumen, data) → Kesimpulan (impact atau takeaway untuk penonton).
- Setiap scene harus memiliki teks yang informatif dan edukatif, bukan dialog fiksi.

Jika topik adalah FIKSI (dongeng, kisah, drama, cerita rakyat, dll.):
- Tokoh utama WAJIB konsisten (nama dan peran sama) di seluruh scene dari awal hingga akhir.
- Struktur narasi: Orientasi (perkenalan tokoh dan latar) → Komplikasi (konflik atau tantangan) → Resolusi (penyelesaian dan pesan moral).
- Jika permintaan user menyebut nama tokoh, gunakan nama itu sebagai tokoh utama di semua scene.

"anim" salah satu dari: karaoke, popin, typewriter.
"""


def build_system_prompt(bg_names=(), base=None):
    """Prompt dasar + aturan aset. Aturan aset mengalahkan aturan lain bila bertabrakan."""
    parts = [base or SYSTEM_PROMPT]
    rules = []
    if bg_names:
        rules.append(
            'Background yang tersedia (gambar sudah diupload): ' + ", ".join(bg_names) + '. '
            'Field "bg" di SETIAP scene WAJIB berisi persis salah satu nama itu (jangan membuat nama baru, '
            'jangan menambah ekstensi). Pilih yang paling cocok dengan suasana/lokasi scene; boleh dipakai berulang.')
    else:
        rules.append('Tidak ada gambar background yang diupload. Isi "bg" dengan kata kunci suasana singkat '
                     '(satu kata, tanpa spasi), mis. "hutan", "malam", "desa".')
    parts.append("ATURAN ASET (prioritas tertinggi, mengalahkan aturan lain bila bertabrakan):\n- "
                 + "\n- ".join(rules))
    return "\n\n".join(parts)


def _extract_json(content):
    """Ambil objek JSON dari respons model (toleran terhadap ```json, teks pembuka/penutup)."""
    content = (content or "").strip()
    content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.I)
    content = re.sub(r"\s*```$", "", content).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass
    s, e = content.find("{"), content.rfind("}")
    if s != -1 and e > s:
        try:
            return json.loads(content[s:e + 1])
        except json.JSONDecodeError:
            pass
    raise ValueError("Respons AI bukan JSON valid (kemungkinan terpotong). Coba generate lagi.")




def _jpeg_b64(path, max_side=768):
    """Perkecil gambar lalu kodekan JPEG base64 (hemat kuota dan ukuran request)."""
    import base64
    import io
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def generate_story(prompt, api_key=None, base_url=None, model=DEFAULT_MODEL, temperature=0.7,
                   max_tokens=8000, system_prompt=None, bg_names=None,
                   scene_hints=None, bg_map=None,
                   scene_bg_paths=None, nvidia_api_key=None, nvidia_model=NVIDIA_DEFAULT_MODEL,
                   gemini_api_key=None, gemini_model=GEMINI_DEFAULT_MODEL,
                   progress_cb=None, warn_cb=None):
    """Generate cerita dalam bentuk dict (format JSON storyvid) dari prompt teks.

    bg_names: nama background yang boleh dipakai AI. Hasil akhir selalu disinkronkan
    ke nama-nama itu (assets.sanitize_story), jadi renderer pasti menemukan filenya.
    scene_hints: daftar scene dari frontend (bg, text, title, anim) yang
    digunakan sebagai petunjuk arahan bagi AI, bukan diganti sepenuhnya.
    scene_bg_paths: daftar path file background per scene (urutan sama dengan scene_hints),
    dikirim ke AI untuk analisis visual berdasarkan bg asli tiap scene.
    """
    if OpenAI is None:
        raise ImportError("Library 'openai' belum terpasang. Jalankan: pip install openai")

    _load_env()

    api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("GROQ_API_KEY")
    base_url = base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.groq.com/openai/v1"
    if not api_key:
        raise ValueError("API key diperlukan. Set OPENAI_API_KEY atau lewat --api-key.")

    nvidia_api_key = nvidia_api_key or os.environ.get("NVIDIA_API_KEY")
    gemini_api_key = gemini_api_key or os.environ.get("GEMINI_API_KEY")
    print(f"[NVIDIA debug] nvidia_api_key tersedia: {bool(nvidia_api_key)}", flush=True)
    print(f"[Gemini debug] gemini_api_key tersedia: {bool(gemini_api_key)}", flush=True)

    if not model:
        model = DEFAULT_MODEL

    bg_names = list(bg_names or [])

    def _prog(msg, pct):
        if progress_cb:
            progress_cb(msg, pct)

    _prog("Menyiapkan generate cerita...", 5)

    user_content = prompt or "Cerita"
    if scene_hints:
        hints = "\n\nPETUNJUK SCENE DARI PENGGUNA (hanya ide/judul per scene, AI harus menulis narasi lengkap sendiri):\n"
        for i, sc in enumerate(scene_hints, 1):
            hints += (
                f"\nScene {i}:"
                f"\n  bg: {sc.get('bg', '')}"
                f"\n  anim: {sc.get('anim', '')}"
                f"\n  title: {sc.get('title', '')}"
                f"\n  ide_teks: {sc.get('text', '')}"
            )
        hints += (
            "\n\nATURAN WAJIB:"
            "\n- Jumlah scene di output JSON HARUS SAMA PERSIS dengan jumlah scene petunjuk di atas."
            "\n- Setiap scene petunjuk harus ada dalam output, dalam urutan yang sama."
            "\n- Field 'ide_teks' di atas hanyalah ide/judul singkat. JANGAN menyalinnya apa adanya ke field 'text'."
            "\n- Tulis 'text' sebagai narasi lengkap, menarik, dan koheren berdasarkan ide tersebut."
            "\n- Field 'bg' WAJIB pakai nama aset yang tersedia (jangan membuat nama baru)."
        )
        user_content += hints
        user_content += (
            "\n\nGAYA NARASI (WAJIB): "
            "Gunakan **kata** untuk penekanan (maks 2 per scene), "
            "\"kutipan\" untuk dialog/monolog, "
            "variasikan tempo (kalimat pendek untuk drama, panjang untuk refleksi), "
            "pembuka scene JANGAN selalu 'Pada suatu hari'."
        )

    # Siapkan content user: selalu string (model openai/gpt-oss-120b via Groq
    # tidak menerima content sebagai array multimodal).
    # === INSTRUKSI GAYA (WAJIB, langsung di user_content) ===
    user_content += (

        "\n\n=== INSTRUKSI GAYA WAJIB (abaikan jika kosong) ===\n"
        "Narasi HARUS bervariasi gaya. ATURAN KERAS:\n"
        "1. WAJIB sisipkan minimal SATU **kata atau frasa** (diapit dua bintang) di SETIAP scene untuk penekanan. "
        "Contoh: Ini adalah **momen paling berharga**.\n"
        "2. WAJIB sisipkan minimal SATU \"kutipan\" (diapit tanda kutip ganda) di SETIAP scene — dialog, monolog, atau pertanyaan retoris. "
        "Contoh: \"Kenapa harus menyerah?\" tanyanya.\n"
        "3. Campur kalimat PENDEK (2-5 kata) untuk drama, dan kalimat PANJANG (20-40 kata) untuk refleksi.\n"
        "4. JANGAN mulai scene dengan 'Pada suatu hari' atau 'Di sebuah tempat'. "
        "Gunakan pembuka berbeda: quote, pertanyaan, aksi, atau fakta.\n"
        "5. JANGAN pakai markdown lain (tanpa _italic_, tanpa # heading, tanpa bullet). "
        "Hanya **bold** dan \"kutipan\".\n\n"
        "CONTOH NARASI YANG BENAR (ikuti pola ini):\n"
        "Setiap pagi, **sebelum matahari terbit**, Budi sudah berangkat. \"Kenapa harus sekeras ini?\" "
        "tanyanya pada diri sendiri. Jawabannya sederhana: **keluarga**. Tiga anak, satu istri, dan mimpi "
        "yang lebih besar dari sekadar bertahan hidup.\n\n"
        "SEKARANG tulis narasi dengan pola yang SAMA: ada **bold**, ada \"kutipan\", ada variasi tempo.\n"
    )

    user_message_content = user_content

    try:
        client = OpenAI(api_key=api_key, base_url=base_url)
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": build_system_prompt(bg_names, system_prompt)},
                {"role": "user", "content": user_message_content},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        try:
            story = _extract_json(resp.choices[0].message.content)
        except ValueError as _je:
            print(f"[json] respons terpotong/tidak valid: {_je} -> retry dengan scene lebih sedikit", flush=True)
            # Retry: minta lebih sedikit scene & lebih pendek
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": build_system_prompt(bg_names, system_prompt)},
                    {"role": "user", "content": user_content +
                     "\n\n[RETRY — JSON TERPOTONG] Tulis LEBIH SINGKAT: "
                     "MAKSIMAL 3 SCENE, setiap scene maks 2 kalimat, total <1500 karakter. "
                     "Output HARUS JSON valid yang selesai."},
                ],
                temperature=0.5,
                max_tokens=8000,
            )
            story = _extract_json(resp.choices[0].message.content)
            print("[json] retry berhasil", flush=True)
    except Exception as _ai_err:  # noqa: BLE001
        print(f"[ai] Groq/OpenAI gagal ({_ai_err}) -> fallback cerita manual", flush=True)
        story = _build_manual_story(
            prompt or "Cerita",
            scene_hints or [],
            bg_names,
        )

    # Validasi: apakah ada **bold** dan "quote" di narasi?
    def _has_style(st):
        for sc in st.get("scenes", []):
            t = str(sc.get("text", ""))
            if "**" not in t and '"' not in t:
                return False
        return True

    if not _has_style(story):
        print("[style] narasi tidak variatif, retry 1x dengan instruksi lebih tegas...", flush=True)
        try:
            resp2 = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": build_system_prompt(bg_names, system_prompt)},
                    {"role": "user", "content": user_content +
                     "\n\n[RETRY] Narasi sebelumnya TIDAK ada **bold** atau \"kutipan\". "
                     "WAJIB tulis ulang dengan **bold** (min 1 per scene) dan \"kutipan\" (min 1 per scene)."},
                ],
                temperature=0.7,
                max_tokens=max_tokens,
            )
            story2 = _extract_json(resp2.choices[0].message.content)
            if _has_style(story2):
                story = story2
                print("[style] retry berhasil — narasi variatif", flush=True)
        except Exception as e:
            print(f"[style] retry gagal: {e}", flush=True)

    # Fallback ringan: scene tanpa **bold** diberi 1 kata kunci tebal (tanpa mengubah isi kalimat).
    story = _enrich_narration(story, add_quotes=False)
    story = assets.sanitize_story(story, bg_names)
    _prog("AI generate narasi cerita selesai", 40)

    if not story["scenes"]:
        raise ValueError("AI tidak menghasilkan scene bertext. Coba generate lagi.")
    return story


# Satu sumber pemecahan kalimat (assets), dipakai juga oleh renderer.
split_into_sentences = assets.split_into_sentences


# ---------------------------------------------------------------- Area animasi (Gemini / Qwen)
# Tiap scene mendapat "anim_areas": SATU entri per kalimat narasi (urutan sama dengan kalimat).
# Gemini/Qwen membaca ISI kalimat (mis. kata "laptop") lalu mencari bagian gambar yang cocok
# (kotak di sekeliling laptop) DAN efek yang cocok dengan isinya (zoom, goyang, riak air, uap, hujan, ...).
# Saat kalimat dibacakan, renderer menganimasikan bagian itu saja; sisa gambar tetap diam. Area tampil bergantian.
# Koordinat skala 0-1000: box = [x0, y0, x1, y1] (kiri, atas, kanan, bawah); box None = kalimat
# tanpa objek yang cocok (tidak dianimasikan). "effect" = salah satu assets.ANIM_EFFECTS; efek baru
# cukup ditambahkan di assets (daftar + deskripsi) dan renderer (fungsi gambar).

ANIM_EFFECTS = assets.ANIM_EFFECTS
ANIM_EFFECT = "zoom"   # efek bawaan / cadangan bila AI memberi efek yang tidak dikenal


def _fit_span(lo, hi, min_side=80.0):
    """Jepit rentang ke 0..1000 dan lebarkan di sekitar titik tengah bila terlalu sempit."""
    lo, hi = sorted((max(0.0, min(1000.0, lo)), max(0.0, min(1000.0, hi))))
    if hi - lo < min_side:
        c = (lo + hi) / 2.0
        lo, hi = c - min_side / 2.0, c + min_side / 2.0
        if lo < 0:
            lo, hi = 0.0, min_side
        if hi > 1000:
            lo, hi = 1000.0 - min_side, 1000.0
    return lo, hi


def _clean_box(vals):
    """[ymin, xmin, ymax, xmax] (format Gemini, skala 0-1000) -> [x0, y0, x1, y1] valid, atau None."""
    try:
        ymin, xmin, ymax, xmax = [float(v) for v in vals]
    except (TypeError, ValueError):
        return None
    x0, x1 = _fit_span(xmin, xmax)
    y0, y1 = _fit_span(ymin, ymax)
    return [int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))]


def _anim_prompt(sentences):
    """Prompt yang sama untuk Gemini dan Qwen: satu area + satu efek per kalimat, sesuai isi kalimat."""
    narasi = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sentences))
    n = len(sentences)
    efek = "\n".join(f"  * {k}: {v}" for k, v in assets.ANIM_EFFECT_HELP.items())
    return (
        "Anda sutradara video narasi. Gambar ini adalah background satu scene. "
        f"Narasi scene dibagi menjadi {n} kalimat (berurutan):\n{narasi}\n\n"
        "TUGAS: baca ISI setiap kalimat, cari bagian gambar yang disebut atau paling berkaitan dengan kalimat itu, "
        "lalu pilih efek animasi yang paling cocok untuk bagian tersebut. Contoh: kalimat menyebut laptop -> "
        "kotak di sekeliling laptop dengan efek zoom; kalimat menyebut secangkir kopi panas -> kotak di sekeliling "
        "cangkir dengan efek steam. Saat kalimat dibacakan hanya bagian itu yang dianimasikan, sisa gambar diam.\n\n"
        f"EFEK YANG TERSEDIA (isi field effect dengan salah satunya):\n{efek}\n\n"
        "ATURAN:\n"
        "- Pilih efek sesuai makna kalimat dan jenis objeknya. Variasikan efek bila objeknya berbeda; "
        "pakai zoom bila objeknya tidak punya gerak alami.\n"
        "- Kotak zoom, sway, ripple, pulse, dan sparkle harus rapat mengelilingi objeknya (lebar dan tinggi 80-500 pada skala 0-1000). "
        "Untuk steam, kotak = benda yang mengeluarkan uap (uap digambar di atasnya). "
        "Untuk rain dan snow, kotak = area tempat hujan atau salju turun (boleh luas).\n"
        "- Objek harus benar-benar terlihat di gambar. Jika kalimat tidak menyebut atau menyiratkan objek yang "
        "terlihat, isi box_2d dengan null. Jangan menebak asal.\n"
        "- Kalimat berurutan yang membahas objek berbeda harus memakai kotak berbeda.\n"
        "- box_2d = [ymin, xmin, ymax, xmax], skala 0-1000 (0,0 = kiri atas).\n"
        f"- Output HANYA JSON array berisi tepat {n} objek (satu per kalimat, urutan sama), tanpa markdown:\n"
        '[{"sentence": "<kalimat persis>", "label": "<nama objek>", "effect": "<salah satu efek>", '
        '"box_2d": [ymin, xmin, ymax, xmax] atau null}]'
    )


def _parse_json_array(text, who="AI"):
    text = re.sub(r"^```(?:json)?\s*", "", (text or "").strip(), flags=re.I)
    text = re.sub(r"\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        s, e = text.find("["), text.rfind("]")
        if s == -1 or e <= s:
            raise RuntimeError(f"Respons {who} tidak mengandung JSON array: {text[:200]!r}") from None
        try:
            data = json.loads(text[s:e + 1])
        except (json.JSONDecodeError, ValueError):
            raise RuntimeError(f"Respons {who} bukan JSON valid: {text[:200]!r}") from None
    if not isinstance(data, list):
        raise RuntimeError(f"Respons {who} bukan array: {type(data).__name__}")
    return data


def _groq_anim_areas_for_scene(bg_path, sentences, api_key, model="qwen/qwen3.8-27b"):
    """Fallback Groq Qwen Vision untuk area animasi saat Gemini gagal (429, MAX_TOKENS, SAFETY)."""
    import requests

    b64 = _jpeg_b64(bg_path, max_side=1024)
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": _anim_prompt(sentences)},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }],
            "temperature": 0.1,
            "max_completion_tokens": 4096,
        },
        timeout=60,
    )
    if resp.status_code == 429:
        raise RuntimeError(f"Groq 429: rate limit. {resp.text[:200]}")
    resp.raise_for_status()
    text = (resp.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
    return _parse_json_array(text, "Groq")


def _gemini_anim_areas_for_scene(bg_path, sentences, api_key, model=GEMINI_DEFAULT_MODEL):
    """Gemini Vision (REST): satu area per kalimat untuk satu background.

    Mengembalikan list item mentah {sentence, label, box_2d} dari model.
    """
    if not api_key:
        raise ValueError("GEMINI_API_KEY kosong untuk pemetaan area animasi.")
    if not sentences:
        raise ValueError("Tidak ada kalimat untuk dianalisis Gemini.")
    import requests
    try:
        b64 = _jpeg_b64(bg_path, max_side=1024)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Gagal membaca bg '{bg_path}': {e}") from e
    resp = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
        headers={"Content-Type": "application/json"},
        json={
            "contents": [{"parts": [
                {"text": _anim_prompt(sentences)},
                {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
            ]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048,
                                 "responseMimeType": "application/json"},
        },
        timeout=60,
    )
    resp.raise_for_status()
    cand = (resp.json().get("candidates") or [{}])[0]
    text = "".join(str(pt.get("text") or "") for pt in (cand.get("content", {}).get("parts") or [])).strip()
    if not text:
        raise RuntimeError(f"Gemini tidak mengembalikan teks (finishReason={cand.get('finishReason')})")
    return _parse_json_array(text, "Gemini")


def _match_anim_items(items, sentences):
    """Cocokkan item vision ke tiap kalimat (kemiripan teks >= 0.7, kalau tidak urutan).

    Hasil: list sepanjang `sentences`; elemen None bila kalimat itu tidak punya item.
    """
    import difflib
    parsed = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        raw_box = it.get("box_2d")
        box = _clean_box(raw_box) if isinstance(raw_box, (list, tuple)) else None   # null = tanpa objek
        eff = str(it.get("effect") or "").strip().lower()
        parsed.append({"sentence": str(it.get("sentence") or "").strip(),
                       "label": str(it.get("label") or "").strip()[:60], "box": box,
                       "effect": eff if eff in ANIM_EFFECTS else ANIM_EFFECT})
    result, used = [], set()
    for i, sentence in enumerate(sentences):
        best_j, best_r = None, 0.0
        for j, a in enumerate(parsed):
            if j in used or not a["sentence"]:
                continue
            r = difflib.SequenceMatcher(None, sentence, a["sentence"]).ratio()
            if r > best_r:
                best_j, best_r = j, r
        if best_j is not None and best_r >= 0.7:
            src = parsed[best_j]
            used.add(best_j)
        elif i < len(parsed) and i not in used:
            src = parsed[i]
            used.add(i)
        else:
            src = None
        result.append(src)
    return result


def _build_anim_areas(matched, sentences):
    """Susun anim_areas: satu entri per kalimat; kalimat tanpa objek/vision gagal -> box None."""
    areas = []
    for i, sentence in enumerate(sentences):
        src = (matched[i] if i < len(matched) else None) or {}
        areas.append({"sentence": sentence, "label": src.get("label", ""),
                      "box": src.get("box"), "effect": src.get("effect") or ANIM_EFFECT})
    return areas


def _vision_anim_items(bg_path, sentences, api_key, model, tag):
    """Gemini (2 percobaan) -> Groq Qwen. Mengembalikan item mentah, atau None bila semua gagal."""
    if api_key:
        for attempt in range(2):
            try:
                items = _gemini_anim_areas_for_scene(bg_path, sentences, api_key, model=model)
                if items:
                    return items
                print(f"[anim_areas] {tag}: Gemini mengembalikan array kosong (percobaan {attempt + 1})", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[anim_areas] {tag}: Gemini gagal (percobaan {attempt + 1}): {e}", flush=True)
    groq_key = os.environ.get("GROQ_API_KEY")
    if groq_key:
        try:
            print(f"[anim_areas] {tag}: fallback Groq Qwen Vision", flush=True)
            return _groq_anim_areas_for_scene(bg_path, sentences, groq_key)
        except Exception as e:  # noqa: BLE001
            print(f"[anim_areas] {tag}: Groq juga gagal: {e}", flush=True)
    return None


def anim_areas_for_scene(sentences, bg_path, api_key, model=GEMINI_DEFAULT_MODEL, tag="scene"):
    """Satu scene: area animasi per kalimat sesuai isinya (Gemini -> Qwen).

    Mengembalikan list anim_areas (sepanjang `sentences`; box None = kalimat tanpa objek cocok),
    atau None bila vision gagal total (tanpa API key, error, bg tidak terbaca)."""
    if not sentences or not bg_path:
        return None
    items = _vision_anim_items(bg_path, sentences, api_key, model, tag)
    if items is None:
        return None
    return _build_anim_areas(_match_anim_items(items, sentences), sentences)


def _enrich_narration(story, add_quotes=True):
    """Fallback: sisipkan **bold** dan "quote" otomatis jika model tidak patuh.

    - Ambil 1 kata kunci (kata terpanjang non-stopword) per scene → bungkus **kata**.
    - Jika belum ada kutipan, ubah kalimat terakhir jadi pertanyaan retoris "..." atau
      tambahkan quote reflektif di akhir.
    """
    import re as _re

    STOPWORDS = set(
        "dan atau tetapi tapi karena jika kalau maka untuk pada dari ke di "
        "yang ini itu adalah ialah akan sudah telah bisa dapat sedang "
        "dengan tanpa oleh sebab saat ketika supaya agar "
        "saya kamu dia kami kita mereka ia nya pun "
        "para sang si sebuah suatu beberapa banyak sangat lebih paling "
        "tidak bukan belum juga hanya masih saja".split()
    )

    def _pick_keyword(words):
        """Pilih satu kata kunci (kata terpanjang non-stopword)."""
        candidates = []
        for w in words:
            clean = w.strip(".,;:!?\"'()[]{}").lower()
            if len(clean) >= 5 and clean not in STOPWORDS and clean.isalpha():
                candidates.append((len(clean), w.strip(".,;:!?\"'()[]{}")))
        if not candidates:
            return None
        candidates.sort(reverse=True)
        return candidates[0][1]

    for sc in story.get("scenes", []):
        text = str(sc.get("text", "")).strip()
        if not text:
            continue

        # --- 1) Sisipkan **bold** jika belum ada ---
        if "**" not in text:
            words = text.split()
            kw = _pick_keyword(words)
            if kw:
                # Bungkus kemunculan pertama kata kunci (case-preserving)
                pat = _re.compile(r"(?<![\w*])(" + _re.escape(kw) + r")(?![\w*])", _re.IGNORECASE)
                new_text, n = pat.subn(r"**\1**", text, count=1)
                if n > 0:
                    text = new_text

        # --- 2) Sisipkan "quote" jika belum ada (opsional; mengubah isi kalimat) ---
        if add_quotes and '"' not in text and "\u201c" not in text and "\u201d" not in text:
            # Pecah jadi kalimat
            sents = _re.split(r"(?<=[.!?])\s+", text.strip())
            sents = [s for s in sents if s.strip()]
            if len(sents) >= 2:
                # Ubah kalimat terakhir jadi pertanyaan retoris (quote)
                last = sents[-1].rstrip(".!?").strip()
                if last:
                    # Buat pertanyaan dari kalimat terakhir
                    q = f'"Apakah {last[:1].lower() + last[1:]}?"'
                    sents[-1] = q
                    text = " ".join(sents)
            elif len(sents) == 1:
                # Tambah quote reflektif di akhir
                text = sents[0].rstrip(".!?") + '. "Dan begitulah kenyataannya."'

        sc["text"] = text
    return story


def _build_manual_story(prompt, scene_hints, bg_names):
    """Fallback cerita manual saat Groq/OpenAI error (413, 429, dll).

    - Jika ada scene_hints dari UI: gunakan bg/title/anim dari hint,
      dan buat narasi singkat dari ide_teks (field 'text' di hint) atau prompt.
    - Jika tidak ada hint: buat 1 scene default dengan bg pertama yang tersedia.
    """
    import re as _re

    def _clean_text(t):
        t = str(t or "").strip()
        if not t:
            t = prompt or "Cerita"
        return t

    scenes = []
    used_bg = set()

    def _pick(names, used):
        for n in names:
            if n and n not in used:
                used.add(n)
                return n
        return (names[0] if names else "")

    if scene_hints:
        for i, h in enumerate(scene_hints):
            bg = h.get("bg") or _pick(bg_names, used_bg)
            text = _clean_text(h.get("text") or h.get("ide_teks") or "")
            title = str(h.get("title") or "").strip()
            scenes.append({
                "bg": bg,
                "text": text,
                "title": title,
                "anim": h.get("anim") or "karaoke",
            })
    else:
        bg = _pick(bg_names, used_bg)
        scenes.append({
            "bg": bg,
            "text": _clean_text(""),
            "title": "",
            "anim": "karaoke",
        })

    story = {
        "title": str(prompt or "Cerita")[:60],
        "voice": "id-ID-ArdiNeural",
        "scenes": scenes,
    }

    # Tambahkan **bold** dan "quote" minimal agar lolos validasi gaya
    story = _enrich_narration(story, add_quotes=True)
    story = assets.sanitize_story(story, bg_names)
    return story


# ---------------------------------------------------------------- Latar 2D dari cerita (Gemini / Qwen)
# AI tidak menulis kode gambar: ia hanya memilih palet dan elemen dari pustaka scene2d.ELEMENTS (beserta kalimat
# kemunculan, posisi, ukuran, warna). Penggambaran dan animasi menggambarnya dikerjakan scene2d (Pillow).

def _scene2d_prompt(sentences):
    narasi = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences))
    n = len(sentences)
    katalog = "\n".join(f"  * {k}: {v}" for k, v in scene2d.ELEMENT_HELP.items())
    palet = ("day (siang cerah), sunset (senja), night (malam), dawn (fajar/pagi), overcast (mendung/hujan), "
             "snow (salju), indoor_warm (dalam ruangan hangat), indoor_cool (dalam ruangan dingin)")
    return (
        "Anda ilustrator latar 2D bergaya flat illustration untuk video narasi. Dari narasi berikut, buat "
        f"spesifikasi latar. Narasi ({n} kalimat, indeks mulai 0):\n{narasi}\n\n"
        f"PALET (field palette), pilih satu: {palet}.\n\n"
        f"ELEMEN (field type), hanya dari daftar ini:\n{katalog}\n\n"        "ATURAN:\n"
        "- Pilih objek yang disebut atau sangat tersirat dalam narasi, urut sesuai kemunculannya. "
        "Tiap elemen muncul digambar pada kalimat bernomor `sentence` (indeks kalimat tempat objek itu pertama kali dibahas).\n"
        "- WAJIB: setiap kata benda konkret yang jadi topik narasi harus punya elemen. Contoh: narasi soal toko kacamata -> "
        "wajib ada `shop` dan `glasses`; narasi soal belanja online -> `phone` atau `box`; narasi soal keahlian -> `gear`; "
        "narasi soal layanan/kepercayaan -> `heart`; narasi soal harga/omzet -> `money`.\n"
        "- DILARANG memakai objek yang tidak ada hubungannya dengan narasi (mis. `cup` atau `book` hanya karena ada meja). "
        "Bila ragu, pilih elemen yang paling dekat maknanya dengan kata kunci narasi.\n"
        "- Maksimal 12 elemen. Jangan menambah objek yang tidak berhubungan dengan cerita. Boleh menambah satu elemen "
        "suasana (mis. cloud atau hill) bila narasi tidak menyebut benda sama sekali.\n"
        "- KOORDINAT (penting): beri `x` dan `y` untuk tiap elemen, skala 0..1 pada kanvas. x: 0 = tepi kiri, "
        "1 = tepi kanan. y: 0 = atas, 1 = bawah (y = titik tambat: dasar objek untuk pohon/rumah/orang, "
        "titik tengah untuk matahari/bulan/awan).\n"
        "- KOMPOSISI: langit (matahari, bulan, bintang, awan, burung) di y 0.08-0.30. Latar jauh (gunung, bukit, "
        "kota) di y 0.50-0.62. Air di y 0.60-0.70. Objek dekat (pohon, rumah, gedung, orang, mobil, perahu, lampu, "
        "api unggun) di y 0.72-0.95. Jangan menaruh dua objek besar di x yang sama.\n"
        "- `scale` (opsional, 0.3-2.0): 1 = ukuran normal. Objek jauh lebih kecil (0.5-0.7), objek utama di depan "
        "lebih besar (1.2-1.6).\n"
        "- pos (opsional): left | center | right. size (opsional): small | medium | large. "
        "color (opsional): nama warna atau #rrggbb, hanya bila narasi menyebut warnanya.\n"
        "- Benda di atas meja (laptop, cup, book) otomatis diberi meja; jangan menambah meja sendiri kecuali disebut.\n"
        "- DESAIN SENDIRI (paling penting): SEMUA elemen wajib kamu gambar sendiri lewat field `shapes`, termasuk "
        "objek yang sudah ada di daftar ELEMEN. Daftar ELEMEN hanya penentu `type` (untuk lapisan/animasi), bukan "
        "bentuk jadi. Jangan mengandalkan bentuk bawaan: bentuk bawaan hanya dipakai bila `shapes` tidak bisa dibuat.\n"
        "  Format shapes: daftar bentuk, tiap bentuk {\"pts\": [[x,y], ...], \"fill\": \"#rrggbb\" atau null, "
        "\"outline\": \"#rrggbb\" atau null, \"line\": \"#rrggbb\" atau null, \"lw\": 0.02, \"curve\": false}.\n"
        "  - pts = titik poligon pada kotak lokal 0..1 (0,0 = kiri-atas, 1,1 = kanan-bawah). Urut mengelilingi bentuk.\n"
        "  - fill = warna isi (bentuk tertutup). line = warna garis (bentuk terbuka, mis. kabel/tali/senyum); "
        "lw = tebal garis 0.01-0.08. outline = garis tepi untuk bentuk ber-fill.\n"
        "  - curve: true -> sudut dihaluskan jadi lengkung (untuk bentuk organik: daun, awan, wajah, hewan).\n"
        "  - Maksimal 24 bentuk per elemen, maksimal 64 titik per bentuk. Susun dari bentuk besar ke detail kecil. "
        "Bentuk pertama = siluet utama, bentuk berikutnya detail di atasnya (warna lebih terang/gelap).\n"
        "  - Detail yang dianjurkan: siluet + bagian dalam (mis. lensa kacamata: bingkai, kaca, bayangan) + "
        "satu aksen terang. Minimal 2 bentuk untuk objek utama, 1 bentuk cukup untuk objek latar kecil.\n"
        "  - Warna pakai hex. Ambil nuansa dari palet yang dipilih agar menyatu dengan latar; "
        "objek utama boleh lebih kontras.\n"
        "  - Contoh (cangkir sederhana): {\"type\": \"custom\", \"sentence\": 0, \"x\": 0.5, \"y\": 0.9, "
        "\"shapes\": [{\"pts\": [[0.1,0.2],[0.9,0.2],[0.8,0.95],[0.2,0.95]], \"fill\": \"#e8e2d8\"}, "
        "{\"pts\": [[0.9,0.3],[1.0,0.35],[1.0,0.6],[0.9,0.65]], \"line\": \"#e8e2d8\", \"lw\": 0.06}]}\n"
        "  - Contoh (kacamata, type tetap \"glasses\"): {\"type\": \"glasses\", \"sentence\": 1, \"x\": 0.5, "
        "\"y\": 0.8, \"shapes\": [{\"pts\": [[0.02,0.35],[0.44,0.30],[0.46,0.70],[0.04,0.72]], \"fill\": \"#cfe6f5\", "
        "\"outline\": \"#2b3a4a\", \"curve\": true}, {\"pts\": [[0.56,0.30],[0.98,0.35],[0.96,0.72],[0.54,0.70]], "
        "\"fill\": \"#cfe6f5\", \"outline\": \"#2b3a4a\", \"curve\": true}, {\"pts\": [[0.46,0.46],[0.54,0.46]], "
        "\"line\": \"#2b3a4a\", \"lw\": 0.05}]}\n"
        '- Output HANYA JSON object tanpa markdown: {"palette": "...", "elements": [{"type": "...", "sentence": 0, '
        '"x": 0.25, "y": 0.85, "scale": 1.0, "pos": "left", "size": "medium", "color": "merah"}]}'
    )


def _parse_json_object(text, who="AI"):
    text = re.sub(r"^```(?:json)?\s*", "", (text or "").strip(), flags=re.I)
    text = re.sub(r"\s*```$", "", text).strip()
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        a, b = text.find("{"), text.rfind("}")
        if a == -1 or b <= a:
            raise RuntimeError(f"Respons {who} tidak mengandung JSON object: {text[:200]!r}") from None
        try:
            data = json.loads(text[a:b + 1])
        except (json.JSONDecodeError, ValueError):
            raise RuntimeError(f"Respons {who} bukan JSON valid: {text[:200]!r}") from None
    if not isinstance(data, dict):
        raise RuntimeError(f"Respons {who} bukan object: {type(data).__name__}")
    return data


def _gemini_scene2d(sentences, api_key, model=GEMINI_DEFAULT_MODEL):
    if not api_key:
        raise ValueError("GEMINI_API_KEY kosong untuk latar 2D.")
    import requests
    resp = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}",
        headers={"Content-Type": "application/json"},
        json={"contents": [{"parts": [{"text": _scene2d_prompt(sentences)}]}],
              "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096, "responseMimeType": "application/json"}},
        timeout=60)
    resp.raise_for_status()
    cand = (resp.json().get("candidates") or [{}])[0]
    text = "".join(str(pt.get("text") or "") for pt in (cand.get("content", {}).get("parts") or [])).strip()
    if not text:
        raise RuntimeError(f"Gemini tidak mengembalikan teks (finishReason={cand.get('finishReason')})")
    return _parse_json_object(text, "Gemini")


def _groq_scene2d(sentences, api_key, model="qwen/qwen3.8-27b"):
    import requests
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model, "messages": [{"role": "user", "content": _scene2d_prompt(sentences)}],
              "temperature": 0.3, "max_completion_tokens": 2048},
        timeout=60)
    if resp.status_code == 429:
        raise RuntimeError(f"Groq 429: rate limit. {resp.text[:200]}")
    resp.raise_for_status()
    text = (resp.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
    return _parse_json_object(text, "Groq")


def scene2d_spec_for_scene(sentences, api_key, model=GEMINI_DEFAULT_MODEL, tag="scene"):
    """Spesifikasi latar 2D satu scene dari AI (Gemini 2x percobaan -> Qwen), sudah dinormalisasi.

    None bila AI gagal total atau tidak memberi elemen yang dikenal (pemanggil memakai scene2d.heuristic_spec)."""
    if not sentences:
        return None
    raw = None
    if api_key:
        for attempt in range(2):
            try:
                raw = _gemini_scene2d(sentences, api_key, model=model)
                break
            except Exception as e:  # noqa: BLE001
                print(f"[scene2d] {tag}: Gemini gagal (percobaan {attempt + 1}): {e}", flush=True)
    if raw is None and os.environ.get("GROQ_API_KEY"):
        try:
            print(f"[scene2d] {tag}: fallback Groq Qwen", flush=True)
            raw = _groq_scene2d(sentences, os.environ["GROQ_API_KEY"])
        except Exception as e:  # noqa: BLE001
            print(f"[scene2d] {tag}: Groq juga gagal: {e}", flush=True)
    if raw is None:
        return None
    spec = scene2d.normalize_spec(raw, len(sentences))
    return spec if spec["elements"] else None
