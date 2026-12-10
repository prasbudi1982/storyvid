"""Aset (background & karakter): satu sumber kebenaran untuk nama gambar.

Dipakai oleh upload (app.py), prompt AI (story_gen.py) dan renderer, supaya
nama yang diketahui AI SAMA dengan nama file yang benar-benar ada di disk.
"""
import difflib
import os
import random
import re
import shutil
import subprocess

IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
from . import scene2d as _scene2d  # noqa: E402  (palet latar 2D)
from . import board2d as _board2d  # noqa: E402  (tema papan presentasi)
from . import fx_cv  # noqa: E402  (efek masuk kartu + tampilan film papan)
from .transitions import TRANSITIONS  # noqa: E402  (daftar efek transisi yang valid)
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm")
ANIMS = ("karaoke", "popin", "typewriter")
# Efek teks judul scene (kartu judul): lihat renderer.SceneRender._title_draw
# Efek cinematic scene (dipakai renderer.py & app.py)
CINEMATIC_KENBURNS = ("none", "zoom_in", "zoom_out", "pan_left", "pan_right")
CINEMATIC_GRADES = ("none", "warm", "cold", "teal_orange", "sepia", "bw", "vintage", "silhouette")

TITLE_EFFECTS = ("none", "fade", "slide_up", "zoom", "blur_in", "typewriter", "glow_pulse")
DEFAULT_TITLE_EFFECT = "slide_up"



def split_into_sentences(text):
    """Pecah teks menjadi kalimat pada tanda baca akhir kalimat (. ! ? \u2026 ;).

    Singkatan (dll, dr, dst.) dan angka desimal tidak memecah kalimat. Penutup **bold**
    tepat setelah tanda baca ("**kata.** Lalu") tetap memecah; kutipan penutup memecah hanya
    jika kata berikutnya berawal huruf kapital ("Pergi." Lalu pergi), bukan penanda dialog
    huruf kecil ("Kenapa?" tanyanya).
    Satu-satunya sumber pemecahan kalimat: dipakai story_gen (anim_areas) dan
    renderer/main (pemetaan kata ke kalimat), supaya keduanya selalu sejalan.
    """
    if not text:
        return []
    raw = _SENT_SPLIT_RE.split(str(text).strip())
    sentences = []
    for s in raw:
        s = (s or "").strip()
        if not s:
            continue
        if sentences and re.search(r"\b(dll|dsb|dr|ir|prof|etc|vs|no)\.(\*\*)?$", sentences[-1], re.IGNORECASE):
            sentences[-1] += " " + s
            continue
        if sentences and re.search(r"\d\.$", sentences[-1]) and re.match(r"^\d", s):
            sentences[-1] += " " + s
            continue
        sentences.append(s)
    return sentences


_SENT_SPLIT_RE = re.compile(
    r"(?<=[.!?\u2026;]\*\*)\s+"
    r"|(?<=[.!?\u2026;])\s+"
    r"|(?<=[.!?\u2026;]\")\s+(?=[A-Z0-9\"\u201c])"
)


def sentence_ranges(text, n_tokens):
    """Petakan token (text.split()) ke kalimat -> list (awal, akhir) inklusif.

    Selalu menutup semua token: sisa digabung ke kalimat terakhir, kalimat kosong dibuang.
    Dipakai main.py (timing TTS) dan renderer (tata letak) agar identik.
    """
    n = int(n_tokens)
    if n <= 0:
        return []
    ranges, i = [], 0
    for sent in split_into_sentences(text):
        if i >= n:
            break
        j = min(n, i + max(1, len(sent.split())))
        ranges.append((i, j - 1))
        i = j
    if i < n:
        if ranges:
            ranges[-1] = (ranges[-1][0], n - 1)
        else:
            ranges.append((0, n - 1))
    return ranges


# ---------------------------------------------------------------- jeda dinamis antar kalimat
PAUSE_MODES = ("off", "dynamic")
PAUSE_SCALE_RANGE = (0.3, 2.0)


def _pause_clean(sent):
    """Kalimat tanpa penanda **bold** dan kutip penutup/pembuka, untuk menilai tanda baca dan panjangnya."""
    t = strip_emphasis(str(sent or "")).strip()
    return t.strip("\"\u201c\u201d\u2018\u2019'()[] ").strip()


def sentence_pause(prev, nxt, index=0, scale=1.0):
    """Jeda TOTAL (detik) yang diinginkan antara kalimat `prev` dan `nxt` supaya narasi mengalir dan hidup.

    Aturan (semua rule-based, tanpa AI):
      - dasar menurut tanda baca penutup: . 0.35 | ! 0.45 | ? 0.55 | ; 0.30 | : 0.50 | ... atau ellipsis 0.80
      - kalimat pendek (<=4 kata) = hentakan dramatis: +0.25; kalimat panjang (>=22 kata) = tarik napas: +0.20
      - kalimat berpenekanan **bold** atau berakhir kutipan: +0.10 (beri waktu kata kunci/ucapan mendarat)
      - kalimat berikutnya pendek (<=3 kata) atau dialog (diawali kutip): +0.10 (antisipasi)
      - variasi kecil deterministik (+-0.05, berdasar isi teks) supaya ritme tidak terdengar mekanis
    Hasil dikali `scale` dan dibatasi 0.12-1.3 detik."""
    raw_prev = str(prev or "").strip()
    body = strip_emphasis(raw_prev).rstrip()
    core = _pause_clean(raw_prev)
    n_words = len(core.split())
    tail = body.rstrip("\"\u201d\u2019') ]")
    if tail.endswith("...") or tail.endswith("\u2026"):
        base = 0.80
    elif tail.endswith("?"):
        base = 0.55
    elif tail.endswith("!"):
        base = 0.45
    elif tail.endswith(":"):
        base = 0.50
    elif tail.endswith(";"):
        base = 0.30
    else:
        base = 0.35
    if n_words <= 4:
        base += 0.25
    elif n_words >= 22:
        base += 0.20
    if "**" in raw_prev or body.endswith(("\"", "\u201d")):
        base += 0.10
    nx = _pause_clean(nxt)
    if nx and (len(nx.split()) <= 3 or str(nxt or "").lstrip().startswith(("\"", "\u201c"))):
        base += 0.10
    seed = sum(ord(c) for c in (core + "|" + nx)) + int(index)
    base += ((seed % 11) - 5) * 0.01
    lo, hi = PAUSE_SCALE_RANGE
    try:
        sc = max(lo, min(hi, float(scale)))
    except (TypeError, ValueError):
        sc = 1.0
    return round(max(0.12, min(1.3, base * sc)), 3)


def pause_plan(text, spans, n_tokens, scale=1.0):
    """Rencana jeda tambahan antar kalimat dari timing kata `spans` [(mulai, akhir)] (relatif awal narasi).

    Return list (titik_sisip_detik, tambahan_detik, indeks_kalimat_setelah_titik). Titik sisip = tengah jeda alami
    antar dua kalimat; tambahan = jeda yang diinginkan dikurangi hening alami yang sudah ada (tidak ditumpuk)."""
    ranges = sentence_ranges(text, n_tokens)
    sents = split_into_sentences(text)
    plan = []
    if len(ranges) < 2 or len(spans) < n_tokens:
        return plan
    for k in range(len(ranges) - 1):
        a_end = spans[ranges[k][1]][1]
        b_start = spans[ranges[k + 1][0]][0]
        natural = max(0.0, b_start - a_end)
        want = sentence_pause(sents[k] if k < len(sents) else "", sents[k + 1] if k + 1 < len(sents) else "", k, scale)
        extra = round(max(0.0, want - natural), 3)
        if extra >= 0.03:
            plan.append((a_end + natural / 2.0, extra, k + 1))
    return plan


def safe_name(name, default="aset"):
    """Nama aman untuk file/folder: tanpa path, tanpa ekstensi gambar, tanpa spasi."""
    name = os.path.basename(str(name or "")).strip()
    stem, ext = os.path.splitext(name)
    if ext.lower() in IMG_EXT:
        name = stem
    name = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return name or default


def list_bgs(root):
    """Nama background (tanpa ekstensi) yang ada di assets/bg.

    Termasuk gambar statis, folder animasi (bg_0.png), dan file video.
    Gambar judul (title_*) tidak ikut dianggap background.
    """
    d = os.path.join(root, "assets", "bg")
    if not os.path.isdir(d):
        return []
    names = {os.path.splitext(f)[0] for f in os.listdir(d)
             if os.path.splitext(f)[1].lower() in IMG_EXT and not f.startswith("title_")}
    # folder animasi bg: assets/bg/<nama>/bg_0.png
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "bg_0.png")):
            names.add(f)
    # file video bg
    names.update(os.path.splitext(f)[0] for f in os.listdir(d)
                 if os.path.splitext(f)[1].lower() in VIDEO_EXT)
    return sorted(names)


def list_bg_anim(root):
    """Nama folder animasi bg yang ada di assets/bg/<nama>/bg_0.png."""
    d = os.path.join(root, "assets", "bg")
    if not os.path.isdir(d):
        return []
    out = []
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "bg_0.png")):
            out.append(f)
    return sorted(out)


def list_refs(root):
    """Nama gambar referensi video (tanpa ekstensi) di assets/ref/: gambar awal image-to-video + frame hasil ekstrak.
    Sengaja TERPISAH dari assets/bg supaya gambar awal bernama sama dengan videonya tidak berebut nama dengan video itu."""
    d = os.path.join(root, "assets", "ref")
    if not os.path.isdir(d):
        return []
    return sorted({os.path.splitext(f)[0] for f in os.listdir(d) if os.path.splitext(f)[1].lower() in IMG_EXT})


def find_ref(root, name):
    """Path gambar referensi (assets/ref) untuk sebuah nama, dengan/tanpa ekstensi. None jika tak ada."""
    d = os.path.join(root, "assets", "ref")
    name = os.path.basename(str(name or ""))
    if not name or not os.path.isdir(d):
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in IMG_EXT else name
    for cand in [name] + [stem + e for e in IMG_EXT] + [stem + e.upper() for e in IMG_EXT]:
        p = os.path.join(d, cand)
        if os.path.isfile(p):
            return p
    return None


def list_entities(root):
    """Nama gambar entitas (karakter, lokasi, properti) (tanpa ekstensi) di assets/entities/.

    Terpisah dari assets/bg (background) dan assets/ref (referensi video)."""
    d = os.path.join(root, "assets", "entities")
    if not os.path.isdir(d):
        return []
    return sorted({os.path.splitext(f)[0] for f in os.listdir(d) if os.path.splitext(f)[1].lower() in IMG_EXT})


def find_entity(root, name):
    """Path gambar entitas (assets/entities) untuk sebuah nama, dengan/tanpa ekstensi. None jika tak ada."""
    d = os.path.join(root, "assets", "entities")
    name = os.path.basename(str(name or ""))
    if not name or not os.path.isdir(d):
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in IMG_EXT else name
    for cand in [name] + [stem + e for e in IMG_EXT] + [stem + e.upper() for e in IMG_EXT]:
        p = os.path.join(d, cand)
        if os.path.isfile(p):
            return p
    return None


def migrate_refs(root):
    """Pindahkan gambar di assets/bg yang punya VIDEO bernama sama (gambar awal lama) ke assets/ref. Return jumlah dipindah.
    Tidak menimpa file yang sudah ada di ref (dibiarkan di bg)."""
    d = os.path.join(root, "assets", "bg")
    if not os.path.isdir(d):
        return 0
    files = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f))]
    vids = {os.path.splitext(f)[0] for f in files if os.path.splitext(f)[1].lower() in VIDEO_EXT}
    if not vids:
        return 0
    rd, moved = os.path.join(root, "assets", "ref"), 0
    for f in files:
        stem, ext = os.path.splitext(f)
        if ext.lower() in IMG_EXT and stem in vids and not f.startswith("title_"):
            os.makedirs(rd, exist_ok=True)
            dst = os.path.join(rd, f)
            if not os.path.exists(dst):
                os.replace(os.path.join(d, f), dst)
                moved += 1
    return moved


def list_bg_videos(root):
    """Nama background video (tanpa ekstensi) yang ada di assets/bg/."""
    d = os.path.join(root, "assets", "bg")
    if not os.path.isdir(d):
        return []
    names = {os.path.splitext(f)[0] for f in os.listdir(d)
             if os.path.splitext(f)[1].lower() in VIDEO_EXT}
    return sorted(names)


GLOBAL_FPS = None   # diisi main.py dari --fps (tab Cerita). Background VIDEO selalu memakai FPS global ini.


def bg_video_fps(sc=None):
    """FPS ekstraksi/pemutaran background video: FPS global (tab Cerita). Bila tak diset (mis. dipanggil di luar
    render), pakai bg_fps scene lama, lalu 24."""
    if GLOBAL_FPS:
        return float(GLOBAL_FPS)
    try:
        return float((sc or {}).get("bg_fps") or 24)
    except (TypeError, ValueError):
        return 24.0


def video_end_mode(sc):
    """Perilaku video latar yang lebih pendek dari narasi: loop | hold (tahan frame terakhir) |
    smart (AI memilih kalimat yang cocok dengan frame video, tahan frame itu di tengah video, lalu video lanjut).
    Bawaan: smart (VIDEO_HOLD_SMART=false di .env -> hold). Smart yang gagal otomatis jatuh ke hold."""
    m = str((sc or {}).get("video_end") or "").strip().lower()
    if m in ("loop", "hold", "smart"):
        return m
    off = str(os.environ.get("VIDEO_HOLD_SMART", "true")).strip().lower() in ("0", "false", "no", "off")
    return "hold" if off else "smart"


def find_bg_video(root, name):
    """Path file background video untuk sebuah nama (dengan/tanpa ekstensi). None jika tak ada."""
    d = os.path.join(root, "assets", "bg")
    name = os.path.basename(str(name or ""))
    if name.startswith("chain_"):       # video hasil sambungan multi klip (storyvid/vidchain.py), bukan aset unggahan
        cp = os.path.join(root, "assets", "cache_chain", os.path.splitext(name)[0] + ".mp4")
        if os.path.isfile(cp):
            return cp
    if not name or not os.path.isdir(d):
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in VIDEO_EXT else name
    for cand in [name] + [stem + e for e in VIDEO_EXT] + [stem + e.upper() for e in VIDEO_EXT]:
        p = os.path.join(d, cand)
        if os.path.isfile(p):
            return p
    return None


FRAME_CACHE_EXT = (".png", ".jpg")   # PNG = cache lama, JPG = cache baru


def list_bg_video_frames(root, name, fps=None, cache_dir=None):
    """Ekstrak frame video background ke cache sebagai PNG, return list path frame.

    Frame diekstrak sekali ke cache_dir (default assets/cache_bg_video/<nama>/)
    dan di-cache selamanya. Jika ffmpeg tidak ada atau gagal, return [].
    """
    p = find_bg_video(root, name)
    if not p:
        return []
    if cache_dir is None:
        # Cache dipisah per fps: frame diekstrak pada fps tertentu dan diputar ulang dengan
        # asumsi fps yang sama, jadi video yang sama dengan fps beda TIDAK boleh berbagi cache.
        # fps 24 (default) tetap memakai folder lama supaya cache yang sudah ada terpakai.
        try:
            fv = float(fps) if fps else 24.0
        except (TypeError, ValueError):
            fv = 24.0
        sub = safe_name(name) if fv == 24.0 else f"{safe_name(name)}_fps{fv:g}"
        cache_dir = os.path.join(root, "assets", "cache_bg_video", sub)
    # Cache lama berisi PNG, cache baru JPEG: keduanya dikenali (cache PNG lama tetap terpakai).
    def _listed(d):
        if not os.path.isdir(d):
            return []
        return sorted(os.path.join(d, f) for f in os.listdir(d)
                      if f.startswith("frame_") and f.lower().endswith(FRAME_CACHE_EXT))
    existing = _listed(cache_dir)
    if existing:
        return existing
    # Ekstrak pakai ffmpeg pada fps render (default 24) ke folder sementara lalu di-rename,
    # supaya ekstraksi yang terputus tidak meninggalkan cache setengah jadi yang dianggap lengkap.
    r = f"{fps:g}" if fps and fps > 0 else "24"
    tmp_dir = cache_dir + ".tmp"
    shutil.rmtree(tmp_dir, ignore_errors=True)
    os.makedirs(tmp_dir, exist_ok=True)
    out_pat = os.path.join(tmp_dir, "frame_%04d.jpg")
    try:
        # JPEG kualitas tinggi (q:v 2): ukuran jauh lebih kecil dari PNG, perbedaan visual tak kasat mata.
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", p,
             "-vf", f"fps={r}", "-pix_fmt", "yuvj420p", "-q:v", "2", out_pat],
            check=True, capture_output=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return []
    if not _listed(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return []
    shutil.rmtree(cache_dir, ignore_errors=True)
    try:
        os.replace(tmp_dir, cache_dir)
    except OSError:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return []
    return _listed(cache_dir)


def find_bg(root, name):
    """Path file background untuk sebuah nama (dengan/tanpa ekstensi, ekstensi apa pun). None jika tak ada."""
    d = os.path.join(root, "assets", "bg")
    name = os.path.basename(str(name or ""))
    if not name or not os.path.isdir(d):
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in IMG_EXT else name
    for cand in [name] + [stem + e for e in IMG_EXT] + [stem + e.upper() for e in IMG_EXT]:
        p = os.path.join(d, cand)
        if os.path.isfile(p):
            return p
    return None


def list_bg_frames(root, name):
    """Daftar path frame animasi background: bg_0.png, bg_1.png, ... di assets/bg/<nama>/.

    Jika folder tidak ada atau kosong, coba file tunggal assets/bg/<nama>.png (fallback statis).
    Return list path (kosong jika tidak ada sama sekali)."""
    d = os.path.join(root, "assets", "bg", name)
    frames = []
    if os.path.isdir(d):
        i = 0
        while True:
            p = os.path.join(d, f"bg_{i}.png")
            if not os.path.exists(p):
                break
            frames.append(p)
            i += 1
    if not frames:
        p = find_bg(root, name)
        if p:
            frames = [p]
    return frames


def bg_kind(root, name):
    """Jenis background file: 'frames' (folder frame animasi), 'video', 'image' (gambar diam), atau 'none'."""
    name = os.path.basename(str(name or ""))
    if not name:
        return "none"
    stem = os.path.splitext(name)[0]
    if os.path.isdir(os.path.join(root, "assets", "bg", stem)):
        return "frames"
    if find_bg_video(root, name):
        return "video"
    p = find_bg(root, name)
    return "image" if p and os.path.splitext(p)[1].lower() in IMG_EXT else "none"


def bg_is_static_image(root, name):
    """True hanya bila background berupa SATU file gambar diam (png/jpg/jpeg/webp).

    False untuk background frame animasi (folder assets/bg/<nama>/bg_0.png), video, atau
    latar 2D otomatis. Dipakai untuk memutuskan apakah deteksi objek / animasi area layak
    dijalankan: pada frame animasi, video, dan gambar 2D, area yang dianimasikan akan
    bertabrakan dengan gerakan background itu sendiri."""
    name = os.path.basename(str(name or ""))
    if not name:
        return False
    stem = os.path.splitext(name)[0]
    if os.path.isdir(os.path.join(root, "assets", "bg", stem)):   # folder frame animasi
        return False
    if find_bg_video(root, name):                                  # video
        return False
    p = find_bg(root, name)
    return bool(p) and os.path.splitext(p)[1].lower() in IMG_EXT


def find_title(root, name):
    """Path file gambar judul untuk sebuah nama (dengan/tanpa ekstensi, ekstensi apa pun). None jika tak ada.

    Dicari di assets/titles lalu assets/bg (title image juga disimpan di assets/bg),
    sama seperti list_titles().
    """
    name = os.path.basename(str(name or ""))
    if not name:
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in IMG_EXT else name
    # Upload gambar judul disimpan sebagai title_<nama>.png: "judul_scene_1" juga harus menemukan title_judul_scene_1.png
    stems = [stem] + ([] if stem.startswith("title_") else ["title_" + stem])
    for sub in ("titles", "bg"):
        d = os.path.join(root, "assets", sub)
        if not os.path.isdir(d):
            continue
        for cand in [name] + [st + e for st in stems for e in IMG_EXT] + [st + e.upper() for st in stems for e in IMG_EXT]:
            p = os.path.join(d, cand)
            if os.path.isfile(p):
                return p
    return None


# Aturan baku nama gambar judul (dibaca otomatis, tanpa perlu diisi di JSON/UI):
#   judul_scene_<nomor>  -> kartu judul scene ke-<nomor> (mulai 1, urutan scene di daftar)
#   judul_intro          -> gambar judul/background intro
# Ekstensi bebas (png/jpg/webp); awalan "title_" dari upload UI juga dikenali (title_judul_scene_1.png).
TITLE_SCENE_PREFIX = "judul_scene_"
TITLE_INTRO_NAME = "judul_intro"


def auto_title_image(root, n=None):
    """Nama file gambar judul menurut aturan baku: scene ke-n (n=None -> intro). "" jika file tidak ada."""
    p = find_title(root, TITLE_INTRO_NAME if n is None else f"{TITLE_SCENE_PREFIX}{int(n)}")
    return os.path.basename(p) if p else ""


def fill_scene_title_images(root, scenes):
    """Isi title_image scene yang kosong dari aturan baku judul_scene_<n> (hanya scene yang punya title).
    Nomor n = urutan scene yang bernarasi (sama dengan nomor di nama file). Return jumlah scene yang terisi."""
    filled, n = 0, 0
    for sc in scenes or []:
        if not isinstance(sc, dict) or not str(sc.get("text") or "").strip():
            continue
        n += 1
        if str(sc.get("bg_source") or "").strip().lower() == "2d":
            continue   # latar 2D: kartu judul digambar otomatis, bukan dari aset
        if str(sc.get("title") or "").strip() and not str(sc.get("title_image") or "").strip():
            nm = auto_title_image(root, n)
            if nm:
                sc["title_image"] = nm
                filled += 1
    return filled


def list_titles(root):
    d = os.path.join(root, "assets", "titles")
    found = set()
    if os.path.isdir(d):
        found.update(f for f in os.listdir(d) if os.path.splitext(f)[1].lower() in IMG_EXT)
    # title images juga disimpan di assets/bg (TITLE_DIR = BG_DIR di app.py)
    bg = os.path.join(root, "assets", "bg")
    if os.path.isdir(bg):
        found.update(f for f in os.listdir(bg)
                     if f.startswith("title_") and os.path.splitext(f)[1].lower() in IMG_EXT)
    return sorted(found)


def match_name(name, options):
    """Cocokkan nama dari AI/pengguna ke salah satu nama aset. None jika tidak ada yang cocok."""
    if not name or not options:
        return None
    name = str(name)
    if name in options:
        return name
    norm = safe_name(name, "").lower()
    by_norm = {safe_name(o, "").lower(): o for o in options}
    if norm in by_norm:
        return by_norm[norm]
    if norm:
        for k, o in by_norm.items():  # "hutan" cocok dengan "hutan_malam" dan sebaliknya
            if len(k) >= 3 and len(norm) >= 3 and (norm in k or k in norm):
                return o
        close = difflib.get_close_matches(norm, list(by_norm), n=1, cutoff=0.6)
        if close:
            return by_norm[close[0]]
    return None


class _Assigner:
    """Petakan nama asing (dari AI) ke nama aset: cocok dulu, kalau tidak, round-robin konsisten."""

    def __init__(self, options):
        self.options, self.map, self.next = list(options), {}, 0

    def __call__(self, name):
        if name in self.map:
            return self.map[name]
        hit = match_name(name, self.options)
        if hit is None:
            hit = self.options[self.next % len(self.options)]
            self.next += 1
        self.map[name] = hit
        return hit


OBJ_ASSET_RE = re.compile(r"obj_scene_\d+_\d+")      # aset objek kolase (storyvid/collage.py)


def sanitize_story(story, bg_names=()):
    """Rapikan cerita hasil AI/UI agar sinkron dengan aset & renderer.

    - bg dipaksa memakai nama aset yang benar-benar ada (jika aset tersedia)
    - anim dinormalisasi ke nilai yang dikenal renderer; field karakter lama (char/emotion/move) dibuang
    - scene tanpa teks dibuang
    """
    if not isinstance(story, dict):
        raise ValueError("Cerita harus berupa objek JSON.")
    bg_names = [b for b in (bg_names or ()) if not OBJ_ASSET_RE.fullmatch(os.path.splitext(str(b))[0])]      # objek kolase bukan latar scene
    pick_bg = _Assigner(bg_names) if bg_names else None
    scenes = []
    last_bg = None

    root_title_images = story.get("title_images") or []
    root_title = str(story.get("title") or "").strip()
    try:
        root_title_duration = float(story.get("title_duration") or 3.0)
    except (TypeError, ValueError):
        root_title_duration = 3.0

    # --- Entitas cerita (karakter/lokasi/properti) di level root ---
    root_entities = story.get("entities")
    if not isinstance(root_entities, list):
        root_entities = []
    valid_ids = set()
    clean_entities = []
    for ent in root_entities:
        if not isinstance(ent, dict):
            continue
        eid = str(ent.get("id") or "").strip()
        if not eid:
            eid = str(ent.get("name") or "").strip()
        eid = re.sub(r"[^a-z0-9_]", "", eid.lower())
        if not eid:
            continue
        if eid in valid_ids:
            base = eid
            n = 2
            while f"{base}_{n}" in valid_ids:
                n += 1
            eid = f"{base}_{n}"
        valid_ids.add(eid)
        etype = str(ent.get("type") or "").strip().lower()
        if etype not in ("character", "location", "prop"):
            etype = "prop"
        clean_entities.append({
            "id": eid,
            "type": etype,
            "name": str(ent.get("name") or "").strip(),
            "desc": str(ent.get("desc") or "").strip(),
            "file": str(ent.get("file") or "").strip(),
        })
    story["entities"] = clean_entities

    for sc in story.get("scenes") or []:
        if not isinstance(sc, dict) or not str(sc.get("text") or "").strip():
            continue
        sc = dict(sc)
        sc["text"] = clean_markup(sc["text"])
        if not sc["text"]:
            continue
        sc["ambience"] = clean_ambience(sc.get("ambience"))

        # Entitas yang tampil di scene ini: list id aset yang valid & unik
        sc_entities = sc.get("entities")
        if not isinstance(sc_entities, list):
            sc_entities = []
        seen_sc = set()
        sc_entities_clean = []
        for eid in sc_entities:
            eid = str(eid or "").strip()
            if not eid or eid not in valid_ids or eid in seen_sc:
                continue
            seen_sc.add(eid)
            sc_entities_clean.append(eid)
        sc["entities"] = sc_entities_clean

        bg = str(sc.get("bg") or "").strip()
        if pick_bg:
            # bg kosong -> lanjutkan bg scene sebelumnya (kontinuitas visual)
            sc["bg"] = pick_bg(bg) if bg or last_bg is None else last_bg
        else:
            sc["bg"] = bg or "default"
        last_bg = sc["bg"]

        for _legacy in ("char", "emotion", "move", "lipsync"):  # fitur karakter sudah dihapus
            sc.pop(_legacy, None)
        anim = str(sc.get("anim") or "karaoke").strip().lower()
        sc["anim"] = anim if anim in ANIMS else "karaoke"
        sc["title"] = str(sc.get("title") or "").replace("**", "").strip()
        sc["title_image"] = str(sc.get("title_image") or "").strip()
        eff = str(sc.get("title_effect") or "").strip().lower()
        sc["title_effect"] = eff if eff in TITLE_EFFECTS else ""
        sc["title_style"] = str(sc.get("title_style") or "").strip()
        sc_effects = sc.get("effects")
        if isinstance(sc_effects, dict) and sc_effects:
            sc["effects"] = sc_effects
        # Transisi per-scene (opsional)
        sc["transition_in"] = str(sc.get("transition_in") or "").strip().lower()
        if sc["transition_in"] not in TRANSITIONS + ("",):
            sc["transition_in"] = ""
        sc["transition_dir"] = str(sc.get("transition_dir") or "").strip().lower()
        if sc["transition_dir"] not in ("left", "right", "up", "down", ""):
            sc["transition_dir"] = ""
        try:
            sc["transition_duration"] = float(sc.get("transition_duration") or 0)
        except (TypeError, ValueError):
            sc["transition_duration"] = 0
        try:
            sc_title_duration = float(sc.get("title_duration") or 3.0)
        except (TypeError, ValueError):
            sc_title_duration = 3.0
        # Mode animasi background: fps | sentence | lipsync (bg_lipsync lama dipetakan ke lipsync)
        mode = str(sc.get("bg_frame_mode") or "").strip().lower()
        if mode not in ("fps", "sentence", "lipsync"):
            mode = "lipsync" if sc.get("bg_lipsync") else "fps"
        sc["bg_frame_mode"] = mode
        sc["bg_lipsync"] = mode == "lipsync"
        # Transisi antar frame (mode sentence) dan transisi kartu judul -> konten
        fk = str(sc.get("frame_transition") or "fade").strip().lower()
        sc["frame_transition"] = fk if fk in TRANSITIONS else "fade"
        sc["frame_transition_duration"] = min(2.0, max(0.05, _nonneg(sc.get("frame_transition_duration"), 0.3)))
        tk = str(sc.get("title_transition") or "none").strip().lower()
        sc["title_transition"] = tk if tk in TRANSITIONS else "none"
        sc["title_transition_duration"] = min(3.0, _nonneg(sc.get("title_transition_duration"), 0.5))
        # Posisi teks selalu statis (preset 3x3, bawaan bawah tengah); kunci mode lama dibuang.
        sc.pop("text_area_mode", None)
        tp = str(sc.get("text_pos") or DEFAULT_TEXT_POS).strip().lower()
        sc["text_pos"] = tp if tp in TEXT_POSITIONS else DEFAULT_TEXT_POS
        # Letak judul scene: top (bawaan) | center | bottom
        tpos = str(sc.get("title_pos") or "top").strip().lower()
        sc["title_pos"] = tpos if tpos in ("top", "center", "bottom") else "top"
        # Pembuka scene: title (bawaan) | quote | chip. Scene yang tidak menentukan sendiri DIBIARKAN kosong supaya
        # pengaturan global (--open-mode dari UI) masih bisa mengisinya; assets.open_mode() memberi 'title' bila tetap kosong.
        _om = str(sc.get("open_mode") or "").strip().lower()
        if _om in OPEN_MODES:
            sc["open_mode"] = _om
        else:
            sc.pop("open_mode", None)
        sc["open_quote"] = _plain(sc.get("open_quote"))
        # Peran scene (konsep masalah_solusi): masalah | solusi; kosong = ditentukan otomatis oleh apply_concept
        _pr = str(sc.get("peran") or "").strip().lower()
        if _pr in SCENE_ROLES:
            sc["peran"] = _pr
        else:
            sc.pop("peran", None)
        tsz = str(sc.get("title_size") or "auto").strip().lower()
        sc["title_size"] = tsz if tsz in ("auto", "small", "medium", "large", "xlarge") else "auto"
        # Animasi area per kalimat (AI): efek lokal pada bagian gambar yang dibahas kalimat (auto | zoom | none)
        ae = str(sc.get("area_effect") or "auto").strip().lower()
        sc["area_effect"] = ae if ae in AREA_EFFECTS else "auto"
        # Sumber latar: file aset atau 2D otomatis dari cerita (+ palet pilihan; auto = dari cerita)
        bsrc = str(sc.get("bg_source") or "file").strip().lower()
        sc["bg_source"] = bsrc if bsrc in BG_SOURCES else "file"
        bmix = str(sc.get("bg_mix") or "off").strip().lower()
        sc["bg_mix"] = bmix if bmix in BG_MIX else "off"
        bpal = str(sc.get("bg2d_palette") or "auto").strip().lower()
        sc["bg2d_palette"] = bpal if bpal in BG2D_PALETTES else "auto"
        _bst = str(sc.get("bg2d_style") or "board").strip().lower()
        sc["bg2d_style"] = _bst if _bst in BG2D_STYLES else "board"     # board (papan presentasi) | story (cerita) | hybrid (papan + cerita)
        bth = str(sc.get("bg2d_board_theme") or "").strip().lower()
        sc["bg2d_board_theme"] = bth if bth in BOARD_THEMES else ""
        bta = str(sc.get("bg2d_text_anim") or "").strip().lower()
        sc["bg2d_text_anim"] = bta if bta in BOARD_TEXT_ANIMS else ""       # kosong = ikut spesifikasi (bawaan typewriter)
        bct = str(sc.get("bg2d_counter") or "").strip().lower()
        sc["bg2d_counter"] = bct if bct in ("on", "off") else ""            # kosong = ikut spesifikasi (bawaan hidup)
        bsl = str(sc.get("bg2d_slide") or "").strip().lower()
        sc["bg2d_slide"] = "on" if bsl == "on" else ""                      # slide papan: kosong = mati (semua elemen di satu papan)
        bfr = str(sc.get("bg2d_frame") or "").strip().lower()
        sc["bg2d_frame"] = bfr if bfr in ("off", "phone", "tablet", "window", "card") else ""   # wadah: kosong = ikut AI
        bst = str(sc.get("bg2d_steps") or "").strip().lower()
        sc["bg2d_steps"] = bst if bst in ("on", "off") else ""   # badge langkah: kosong = ikut AI
        sc["bg2d_enter"] = fx_cv.norm_enter(sc.get("bg2d_enter")) or ""     # cara kartu masuk: kosong = ikut spesifikasi
        sc["bg2d_post"] = fx_cv.canon_preset(sc.get("bg2d_post"))           # tampilan film papan: film | cinema | vintage | warm | soft | musafir
        try:                                                                  # redup latar gambar/video di bawah papan (bg_mix=backdrop): 0..0.85
            _dv = float(sc.get("bg2d_dim"))
            _dv = _dv / 100.0 if _dv > 1.0 else _dv
            sc["bg2d_dim"] = round(max(0.0, min(0.85, _dv)), 3)
        except (TypeError, ValueError):
            sc["bg2d_dim"] = 0.4
        # Efek suara (nama file di assets/sfx); kosong = tanpa suara
        for _k in ("transition_sfx", "title_transition_sfx", "frame_sfx"):
            sc[_k] = os.path.basename(str(sc.get(_k) or "").strip())
        sc["title_pause_before"] = _nonneg(sc.get("title_pause_before"))
        sc["title_pause_after"] = _nonneg(sc.get("title_pause_after"))
        # Isi title_image dari level root jika scene tidak punya (siklus jika lebih sedikit dari scene)
        if not sc["title_image"] and root_title_images:
            sc["title_image"] = str(root_title_images[len(scenes) % len(root_title_images)])
        # Isi title_duration dari level root jika scene tidak punya / bernilai default
        sc["title_duration"] = root_title_duration if sc_title_duration == 3.0 else sc_title_duration
        # Pastikan text_areas adalah list (jika ada) agar renderer tidak gagal
        ta = sc.get("text_areas")
        if not isinstance(ta, list):
            sc["text_areas"] = []
        if not isinstance(sc.get("anim_areas"), list):   # area animasi per kalimat (dipetakan saat render)
            sc["anim_areas"] = []
        scenes.append(sc)

    story["scenes"] = scenes
    story.pop("characters", None)
    story.setdefault("title", "Cerita")
    # Teks intro (opening typewriter) & deskripsi tema: bersihkan penanda gaya yang tidak didukung intro.
    for _k in ("intro_text", "description"):
        _v = str(story.get(_k) or "").replace("**", "").replace("\n", " ").strip().strip('"').strip()
        story[_k] = _v
    story["recap"] = clean_recap_points(story.get("recap"))                  # poin ringkasan akhir (opsional)
    story["recap_title"] = _trim_words(_plain(story.get("recap_title")), 40)
    story["hook"] = _trim_words(_plain(story.get("hook")), HOOK_MAX_CHARS)   # kalimat hook pembuka (opsional)
    return story


# ============================================================
# BGM (Background Music): GLOBAL, satu folder untuk semua projek: <root aplikasi>/assets/bgm/
# ============================================================
BGM_EXT = (".mp3", ".wav", ".ogg", ".m4a", ".flac")
# Folder BGM global (di samping app.py/main.py), bukan di dalam folder projek.
GLOBAL_BGM_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "bgm")


def bgm_dir():
    """Folder BGM global (dibuat bila belum ada)."""
    os.makedirs(GLOBAL_BGM_DIR, exist_ok=True)
    return GLOBAL_BGM_DIR


def list_bgms(root=None):
    """Nama BGM global (tanpa ekstensi). Parameter `root` dipertahankan demi kompatibilitas, tidak dipakai."""
    d = GLOBAL_BGM_DIR
    if not os.path.isdir(d):
        return []
    names = {os.path.splitext(f)[0] for f in os.listdir(d)
             if os.path.splitext(f)[1].lower() in BGM_EXT}
    return sorted(names)


# Layer ambience per scene (suara latar: hujan, angin, serigala, ...): file diambil dari folder BGM global.
AMBIENCE_MAX = 2
AMBIENCE_VOLUME = (0.03, 0.35)
AMBIENCE_VOLUME_DEFAULT = 0.12


def clean_ambience(raw, names=None):
    """Rapikan daftar ambience satu scene -> [{"name", "volume"}] (maks AMBIENCE_MAX, nama unik, volume dijepit).

    raw: daftar string atau dict {name, volume}. names: nama BGM yang valid (None = tanpa pemeriksaan nama;
    selain itu nama tak dikenal dibuang dan huruf besar/kecil disamakan dengan nama file)."""
    canon = {str(n).lower(): str(n) for n in names} if names is not None else None
    out, seen = [], set()
    for it in (raw if isinstance(raw, (list, tuple)) else []):
        if isinstance(it, str):
            it = {"name": it}
        if not isinstance(it, dict):
            continue
        nm = os.path.basename(str(it.get("name") or "").strip())
        if os.path.splitext(nm)[1].lower() in BGM_EXT:
            nm = os.path.splitext(nm)[0]
        if not nm:
            continue
        if canon is not None:
            nm = canon.get(nm.lower())
            if not nm:
                continue
        if nm.lower() in seen:
            continue
        try:
            vol = float(it.get("volume"))
        except (TypeError, ValueError):
            vol = AMBIENCE_VOLUME_DEFAULT
        vol = round(max(AMBIENCE_VOLUME[0], min(AMBIENCE_VOLUME[1], vol)), 3)
        seen.add(nm.lower())
        out.append({"name": nm, "volume": vol})
        if len(out) >= AMBIENCE_MAX:
            break
    return out


def find_bgm(root, name):
    """Path file BGM global berdasarkan nama (dengan/tanpa ekstensi). None jika tidak ada.
    Parameter `root` dipertahankan demi kompatibilitas, tidak dipakai."""
    d = GLOBAL_BGM_DIR
    name = os.path.basename(str(name or "")).strip()
    if not name or not os.path.isdir(d):
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in BGM_EXT else name
    for cand in [name] + [stem + e for e in BGM_EXT] + [stem + e.upper() for e in BGM_EXT]:
        p = os.path.join(d, cand)
        if os.path.isfile(p):
            return p
    return None


def migrate_project_bgms(projects_dir):
    """Pindahkan BGM lama per-projek (projects/<nama>/assets/bgm/) ke folder global.

    Nama bentrok dengan isi berbeda diberi akhiran _<projek>. Mengembalikan jumlah file yang dipindah."""
    import shutil
    moved = 0
    if not os.path.isdir(projects_dir):
        return 0
    gdir = bgm_dir()
    for proj in sorted(os.listdir(projects_dir)):
        src_dir = os.path.join(projects_dir, proj, "assets", "bgm")
        if not os.path.isdir(src_dir):
            continue
        for f in sorted(os.listdir(src_dir)):
            src = os.path.join(src_dir, f)
            stem, ext = os.path.splitext(f)
            if not os.path.isfile(src) or ext.lower() not in BGM_EXT:
                continue
            dst = os.path.join(gdir, f)
            if os.path.exists(dst):
                try:
                    if os.path.getsize(dst) == os.path.getsize(src):
                        os.remove(src)          # file sama: cukup hapus salinan projek
                        continue
                except OSError:
                    pass
                dst = os.path.join(gdir, f"{stem}_{safe_name(proj)}{ext}")
                n = 2
                while os.path.exists(dst):
                    dst = os.path.join(gdir, f"{stem}_{safe_name(proj)}{n}{ext}")
                    n += 1
            try:
                shutil.move(src, dst)
                moved += 1
            except OSError as e:
                print(f"[bgm] gagal memindah {src}: {e}", flush=True)
        try:
            os.rmdir(src_dir)                   # hapus folder lama bila sudah kosong
        except OSError:
            pass
    return moved


# Posisi teks statis: nama -> (x, y, align) pada skala 0-1000.
# x = sisi kiri / tengah / kanan blok teks sesuai align; y = sisi atas blok.
TEXT_POSITIONS = {
    "top-left": (100, 120, "left"), "top-center": (500, 120, "center"), "top-right": (900, 120, "right"),
    "middle-left": (100, 400, "left"), "middle-center": (500, 400, "center"), "middle-right": (900, 400, "right"),
    "bottom-left": (100, 640, "left"), "bottom-center": (500, 640, "center"), "bottom-right": (900, 640, "right"),
}
DEFAULT_TEXT_POS = "bottom-center"
# Animasi area per kalimat (mode per scene): "auto" = AI memilih efek yang cocok dengan isi kalimat,
# "zoom" = semua area di-zoom, "none" = mati.
AREA_EFFECTS = ("auto", "zoom", "none")
# Sumber latar scene: "file" = gambar/video dari aset; "2d" = digambar otomatis dari isi cerita (scene2d).
BG_SOURCES = ("file", "2d")
BG_MIX = ("off", "card", "collage", "backdrop")   # gabung bg gambar + 2D: off | card (foto jadi kartu di papan) | collage (kolase objek obj_scene_<n>_<k>) | backdrop (gambar/video jadi latar papan)
BG2D_PALETTES = ("auto",) + tuple(_scene2d.PALETTES)
BG2D_STYLES = ("board", "story", "hybrid")         # gaya latar 2D: board = papan presentasi | story = cerita | hybrid = papan transparan di atas cerita
STORY_GENRES = ("horror", "noir", "fairy", "fantasy", "education")
BOARD_TEXT_ANIMS = tuple(_board2d.board_fx.TEXT_ANIMS)      # animasi teks papan: type | word | fade | slide | pop | none
BOARD_THEMES = tuple(_board2d.THEMES)     # tema papan: chalk | paper | slide | dark
# Jenis efek yang bisa dipilih AI per kalimat (dan digambar renderer). Efek baru: tambahkan di sini,
# beri deskripsi untuk AI, lalu tambahkan fungsi gambarnya di renderer.
ANIM_EFFECTS = ("zoom", "sway", "ripple", "pulse", "steam", "rain", "snow", "sparkle",
                "fire", "smoke", "fog", "leaves", "petals", "bubbles", "lightning", "embers", "dust",
                "confetti", "flutter", "shake", "glitch", "shine", "blink", "spotlight")
ANIM_EFFECT_HELP = {
    "zoom": "zoom penuh layar: seluruh gambar mendekat ke arah bagian itu (laptop, wajah, benda penting), tanpa memotong. Efek bawaan bila tidak ada yang lebih cocok",
    "sway": "bergoyang tertiup angin: daun, pohon, rumput, bunga, bendera, rambut, tirai",
    "ripple": "permukaan air beriak: laut, danau, sungai, kolam, genangan, pantulan air",
    "pulse": "cahaya berdenyut: lampu, api, lilin, layar menyala, bintang, neon",
    "steam": "uap atau asap naik dari benda itu: kopi atau teh panas, makanan hangat, cerobong, kereta uap",
    "rain": "hujan turun di area itu: jendela saat hujan, langit mendung",
    "snow": "salju turun di area itu",
    "sparkle": "percikan atau kerlip cahaya: kunang-kunang, bintang, api unggun, sihir, debu bercahaya",
    "fire": "api berkobar dan berkedip: lilin, obor, api unggun, kompor, perapian, lampu minyak (kotak = benda yang menyala)",
    "smoke": "asap kelabu pekat naik pelan: cerobong pabrik, knalpot, kebakaran, rokok, puing, kereta uap hitam",
    "fog": "kabut atau awan tipis bergeser pelan: pagi berkabut, hutan misterius, pegunungan, suasana seram",
    "leaves": "daun berguguran: musim gugur, pohon, hutan, taman, angin kencang",
    "petals": "kelopak bunga berguguran: taman bunga, sakura, pernikahan, suasana romantis",
    "bubbles": "gelembung naik: bawah air, akuarium, busa sabun, minuman bersoda, laut dalam",
    "lightning": "kilat dan petir menyambar: badai, langit gelap, suasana tegang atau menakutkan",
    "embers": "bara dan percikan api beterbangan naik: api unggun, bengkel las, kebakaran, ledakan kecil",
    "dust": "debu halus melayang tertimpa cahaya: ruang tua, gudang, perpustakaan, sinar matahari masuk, gurun",
    "confetti": "konfeti berjatuhan: perayaan, kemenangan, ulang tahun, pesta, pencapaian",
    "flutter": "berkibar: bendera, spanduk, kain, jemuran, jubah, layar perahu (tiang/pangkal di sisi kiri kotak)",
    "shake": "bergetar: gempa, mesin menyala, ledakan, kendaraan melaju kencang, benda berat jatuh",
    "glitch": "gangguan digital: layar komputer, peretas, TV rusak, sinyal buruk, robot, teknologi canggih",
    "shine": "kilau cahaya menyapu benda: emas, pedang, kaca, perhiasan, mobil baru, harta karun",
    "blink": "berkedip tidak stabil: lampu neon rusak, lampu darurat, layar rusak, senter, suasana horor",
    "spotlight": "sorotan: sekitar objek menggelap supaya objek jadi pusat perhatian (orang, benda penting, momen dramatis)",
}


def static_text_area(pos, sentence=""):
    """Satu text_area statis dari nama posisi (nama tak dikenal -> bawah tengah)."""
    x, y, align = TEXT_POSITIONS.get(str(pos or ""), TEXT_POSITIONS[DEFAULT_TEXT_POS])
    return {"x": x, "y": y, "align": align, "sentence": sentence}


# ============================================================
# SFX (efek suara): GLOBAL, satu folder untuk semua projek: <root aplikasi>/assets/sfx/
# ============================================================
SFX_EXT = BGM_EXT
GLOBAL_SFX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sfx")


def sfx_dir():
    """Folder SFX global (dibuat bila belum ada)."""
    os.makedirs(GLOBAL_SFX_DIR, exist_ok=True)
    return GLOBAL_SFX_DIR


def list_sfx(root=None):
    """Nama efek suara global (tanpa ekstensi). Parameter `root` dipertahankan demi kompatibilitas, tidak dipakai."""
    d = GLOBAL_SFX_DIR
    if not os.path.isdir(d):
        return []
    return sorted({os.path.splitext(f)[0] for f in os.listdir(d)
                   if os.path.splitext(f)[1].lower() in SFX_EXT})


def find_sfx(root, name):
    """Path efek suara global berdasarkan nama (dengan/tanpa ekstensi). None jika tidak ada.
    Parameter `root` dipertahankan demi kompatibilitas, tidak dipakai."""
    name = os.path.basename(str(name or "")).strip()
    d = GLOBAL_SFX_DIR
    if not name or not os.path.isdir(d):
        return None
    stem = os.path.splitext(name)[0] if os.path.splitext(name)[1].lower() in SFX_EXT else name
    for cand in [name] + [stem + e for e in SFX_EXT] + [stem + e.upper() for e in SFX_EXT]:
        p = os.path.join(d, cand)
        if os.path.isfile(p):
            return p
    return None


def migrate_project_sfx(projects_dir):
    """Pindahkan SFX lama per-projek (projects/<nama>/assets/sfx/) ke folder global.

    Nama bentrok dengan isi berbeda diberi akhiran _<projek>. Mengembalikan jumlah file yang dipindah."""
    import shutil
    moved = 0
    if not os.path.isdir(projects_dir):
        return 0
    gdir = sfx_dir()
    for proj in sorted(os.listdir(projects_dir)):
        src_dir = os.path.join(projects_dir, proj, "assets", "sfx")
        if not os.path.isdir(src_dir):
            continue
        for f in sorted(os.listdir(src_dir)):
            src = os.path.join(src_dir, f)
            stem, ext = os.path.splitext(f)
            if not os.path.isfile(src) or ext.lower() not in SFX_EXT:
                continue
            dst = os.path.join(gdir, f)
            if os.path.exists(dst):
                try:
                    if os.path.getsize(dst) == os.path.getsize(src):
                        os.remove(src)          # file sama: cukup hapus salinan projek
                        continue
                except OSError:
                    pass
                dst = os.path.join(gdir, f"{stem}_{safe_name(proj)}{ext}")
                n = 2
                while os.path.exists(dst):
                    dst = os.path.join(gdir, f"{stem}_{safe_name(proj)}{n}{ext}")
                    n += 1
            try:
                shutil.move(src, dst)
                moved += 1
            except OSError as e:
                print(f"[sfx] gagal memindah {src}: {e}", flush=True)
        try:
            os.rmdir(src_dir)                   # hapus folder lama bila sudah kosong
        except OSError:
            pass
    return moved


# ============================================================
# Penanda narasi: **bold** -> teks emas, "kutipan" -> warna kutipan
# ============================================================

_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_QUOTE_CHARS = "\u201c\u201d\u201e\u201f\u00ab\u00bb"
OPEN_Q, CLOSE_Q = "\u201c", "\u201d"


def clean_markup(text):
    """Rapikan teks narasi dari AI/UI: hanya **bold** dan "kutipan" yang dipertahankan.

    - spasi di dalam penanda dirapikan (** kata ** -> **kata**), ** tak berpasangan dibuang
    - markdown lain (*italic*, _x_, # heading, `kode`) dibuang
    - kutipan melengkung/miring dinormalkan ke " lurus; jumlah " ganjil -> yang terakhir dibuang
    """
    t = str(text or "")
    t = re.sub(r"[" + _QUOTE_CHARS + "]", '"', t)
    t = re.sub(r"`+", "", t)
    t = re.sub(r"(?m)^\s*#{1,6}\s*", "", t)
    t = re.sub(r"\*\*\s*(.+?)\s*\*\*", r"**\1**", t)
    t = re.sub(r"(?<![\*\w])_+(\S.*?\S|\S)_+(?![\*\w])", r"\1", t)
    if t.count("**") % 2 == 1:  # ** tak berpasangan
        k = t.rfind("**")
        t = t[:k] + t[k + 2:]
    t = re.sub(r"(?<!\*)\*(?!\*)", "", t)  # * tunggal
    t = t.replace("****", "")
    if t.count('"') % 2 == 1:
        k = t.rfind('"')
        t = t[:k] + t[k + 1:]
    return re.sub(r"\s+", " ", t).strip()


def annotate_tokens(text):
    """Satu dict per token `text.split()`: {"text", "bold", "quote", "qidx"}.

    - text : teks tampilan (tanpa **, tanda kutip lurus -> melengkung buka/tutup)
    - bold : token berada di dalam **...** (termasuk frasa multi-kata & lintas token)
    - quote: token berada di dalam "..."
    - qidx : nomor kutipan ke-n dalam teks (untuk variasi warna antar kutipan)
    Jumlah & urutan token SAMA dengan text.split(), sehingga sejalan dengan sentence_ranges().
    """
    out = []
    in_bold = False
    in_quote = False
    qn = -1
    for tok in str(text or "").split():
        bold_before = in_bold
        nb = tok.count("**")
        if nb % 2 == 1:
            in_bold = not in_bold
        is_bold = bold_before or nb > 0
        clean = tok.replace("**", "")
        quote_before = in_quote
        shown, toggled = [], False
        for ch in clean:
            if ch == '"':
                toggled = True
                if not in_quote:
                    in_quote = True
                    qn += 1
                    shown.append(OPEN_Q)
                else:
                    in_quote = False
                    shown.append(CLOSE_Q)
            else:
                shown.append(ch)
        is_quote = quote_before or toggled
        out.append({"text": "".join(shown), "bold": is_bold,
                    "quote": is_quote, "qidx": max(qn, 0)})
    return out


def parse_emphasis(text):
    """Pisahkan teks menjadi list (kata, is_bold) -- kompatibel dengan kode lama."""
    return [(t["text"], t["bold"]) for t in annotate_tokens(text)]


def strip_emphasis(text):
    """Hapus **bold** dari teks (untuk dikirim ke TTS)."""
    return _BOLD_RE.sub(r"\1", text or "").replace("**", "")


def _nonneg(v, default=0.0):
    """Angka detik >= 0; nilai kosong/tidak valid -> default."""
    try:
        return max(0.0, float(v))
    except (TypeError, ValueError):
        return default


OPEN_MODES = ("title", "quote", "chip")  # pembuka scene: kartu judul (bawaan) | kartu quote besar | label judul kecil di pojok (tanpa kartu)
RECAP_MODES = ("off", "auto", "text")    # kartu ringkasan poin di akhir video
RECAP_MAX_POINTS = 6
RECAP_POINT_CHARS = 90
QUOTE_OPEN_MAX_CHARS = 140               # quote pembuka otomatis dipotong sampai sepanjang ini
HOOK_MODES = ("off", "auto", "text")     # hook pembuka video: mati | kalimat dipilih otomatis | teks sendiri
HOOK_MAX_CHARS = 120
CONCEPT_MODES = ("off", "masalah_solusi")   # konsep video: bawaan | masalah lalu pemecahan masalah
SCENE_ROLES = ("masalah", "solusi")          # peran scene pada konsep masalah_solusi
ROLE_LABELS = {"masalah": "MASALAH", "solusi": "SOLUSI"}
PROBLEM_SHARE = 0.4                          # porsi scene awal yang otomatis jadi 'masalah' (sisanya 'solusi')


def scene_role(sc):
    """'masalah' | 'solusi' | '' (tanpa peran) untuk satu scene."""
    r = str((sc or {}).get("peran") or "").strip().lower()
    return r if r in SCENE_ROLES else ""


def apply_concept(story, mode):
    """Konsep 'masalah_solusi': beri tiap scene peran (field 'peran'). Peran yang sudah diisi di scene dipakai apa adanya;
    scene tanpa peran mengikuti scene sebelumnya (scene paling awal = masalah). Bila tidak ada satu pun peran, scene awal
    (PROBLEM_SHARE, minimal 1) jadi 'masalah' dan sisanya 'solusi'. Cerita 1 scene tidak diberi peran. Mengembalikan jumlah
    scene yang diberi peran."""
    if mode != "masalah_solusi":
        return 0
    scenes = [s for s in (story.get("scenes") or []) if isinstance(s, dict)]
    if len(scenes) < 2:
        return 0
    if not any(scene_role(s) for s in scenes):
        split = min(len(scenes) - 1, max(1, int(round(len(scenes) * PROBLEM_SHARE))))
        for i, s in enumerate(scenes):
            s["peran"] = "masalah" if i < split else "solusi"
        return len(scenes)
    prev = "masalah"
    for s in scenes:
        r = scene_role(s) or prev
        s["peran"] = r
        prev = r
    return len(scenes)


def _plain(text):
    """Teks tanpa penanda **bold**, tanda kutip, dan spasi berlebih (untuk kartu quote/hook)."""
    t = strip_emphasis(str(text or "")).replace('"', "")
    t = re.sub(r"[" + _QUOTE_CHARS + "]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _trim_words(text, limit):
    """Potong di batas kata bila melebihi `limit` karakter (diakhiri elipsis)."""
    t = str(text or "").strip()
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "\u2026"


def open_mode(sc):
    """'quote' atau 'title' untuk satu scene."""
    m = str((sc or {}).get("open_mode") or "").strip().lower()
    return m if m in OPEN_MODES else "title"


def scene_open_quote(sc):
    """Teks quote pembuka scene. Prioritas: `open_quote` buatan pengguna/AI > kutipan "..." di narasi
    (>= 3 kata) > kalimat ber-**bold** (3-24 kata) > kalimat pertama. Kosong bila scene tanpa teks."""
    sc = sc or {}
    q = _plain(sc.get("open_quote"))
    if q:
        return _trim_words(q, QUOTE_OPEN_MAX_CHARS)
    text = str(sc.get("text") or "")
    for m in re.findall(r'"([^"]{8,})"', text):
        if len(m.split()) >= 3:
            return _trim_words(_plain(m), QUOTE_OPEN_MAX_CHARS)
    sents = split_into_sentences(text)
    for s_ in sents:
        if "**" in s_ and 3 <= len(_plain(s_).split()) <= 24:
            return _trim_words(_plain(s_), QUOTE_OPEN_MAX_CHARS)
    return _trim_words(_plain(sents[0]), QUOTE_OPEN_MAX_CHARS) if sents else ""


def quote_text_dur(q):
    """Lama kartu quote tampil (detik) menurut panjang teks: cukup waktu untuk membaca, 2,5 - 7 detik."""
    return max(2.5, min(7.0, 1.2 + len(str(q or "")) / 18.0))


def scene_title_parts(sc):
    """(jeda_sebelum, lama_judul_tampil, jeda_sesudah) dalam detik; semuanya 0 jika scene tanpa judul.

    Saat jeda, kartu judul memperlihatkan background saja (tanpa teks judul).
    Mode pembuka `quote`: kartu tetap ada walau scene tanpa judul, dan lama tampil diperpanjang
    mengikuti panjang quote (tidak pernah lebih pendek dari title_duration)."""
    sc = sc or {}
    d = sc.get("title_duration")
    base = _nonneg(d if d not in (None, "") else 3.0, 3.0)
    if open_mode(sc) == "chip":      # label pojok: scene langsung mulai, tanpa kartu judul
        return 0.0, 0.0, 0.0
    if open_mode(sc) == "quote":
        q = scene_open_quote(sc)
        if q:
            return (_nonneg(sc.get("title_pause_before")), max(base, quote_text_dur(q)),
                    _nonneg(sc.get("title_pause_after")))
    if not str(sc.get("title") or "").strip():
        return 0.0, 0.0, 0.0
    return (_nonneg(sc.get("title_pause_before")), base, _nonneg(sc.get("title_pause_after")))


def scene_key_point(sc):
    """Satu poin ringkasan dari scene: frasa **bold** (>= 3 kata) > kalimat pertama. Teks polos, dipotong."""
    text = str((sc or {}).get("text") or "")
    for m in _BOLD_RE.findall(text):
        if len(m.split()) >= 3:
            return _trim_words(_plain(m).rstrip(".!?,;:"), RECAP_POINT_CHARS)
    sents = split_into_sentences(text)
    return _trim_words(_plain(sents[0]).rstrip(".!?,;:"), RECAP_POINT_CHARS) if sents else ""


def clean_recap_points(points):
    """List poin ringkasan bersih (string, tanpa markup, terpotong, maks RECAP_MAX_POINTS)."""
    if isinstance(points, str):
        points = [p for p in re.split(r"[|\n]", points)]
    out = []
    for p in points or []:
        t = _trim_words(_plain(p), RECAP_POINT_CHARS)
        if t:
            out.append(t[0].upper() + t[1:])
    return out[:RECAP_MAX_POINTS]


def pick_recap(story):
    """Poin ringkasan otomatis: satu per scene (diambil merata bila scene > RECAP_MAX_POINTS)."""
    scs = [s_ for s_ in (story or {}).get("scenes") or [] if isinstance(s_, dict)]
    if len(scs) > RECAP_MAX_POINTS:
        step = len(scs) / float(RECAP_MAX_POINTS)
        scs = [scs[int(i * step)] for i in range(RECAP_MAX_POINTS)]
    return clean_recap_points([scene_key_point(s_) for s_ in scs])


_HOOK_CUES = ("rahasia", "ternyata", "jangan", "kenapa", "mengapa", "bagaimana", "tahukah", "bayangkan",
              "satu", "hanya", "tidak ada", "bukan", "pernah", "gratis", "mudah", "salah", "berhenti")


def pick_hook(story):
    """Kalimat hook otomatis dari cerita (tanpa AI): kalimat ber-skor tertinggi dari semua scene.

    Skor: tanda tanya/seru, kutipan, **bold**, angka, kata pemicu rasa penasaran; panjang ideal 6-18 kata;
    kalimat pertama scene pertama mendapat sedikit bonus. Kalimat 5-24 kata saja yang dipertimbangkan.
    Mengembalikan teks polos (maks HOOK_MAX_CHARS) atau '' bila tidak ada yang layak."""
    best, best_score, order = "", 0.0, 0
    for si, sc in enumerate((story or {}).get("scenes") or []):
        for k, sent in enumerate(split_into_sentences(str((sc or {}).get("text") or ""))):
            plain = _plain(sent)
            _inner = [m for m in re.findall(r'"([^"]{8,})"', sent) if len(m.split()) >= 4]
            if _inner:
                plain = _plain(_inner[0])      # kalimat berkutip: yang dipakai isi kutipannya saja
            nw = len(plain.split())
            if not 5 <= nw <= 24:
                continue
            score = 0.0
            if "?" in plain:
                score += 2.0
            if "!" in plain:
                score += 1.0
            if '"' in sent:
                score += 3.0
            if "**" in sent:
                score += 3.0
            if re.match(r"(?i)(itu|ini|karena|lalu|jadi|namun|tapi|dan|maka|sebab|tetapi)\b", plain):
                score -= 3.0           # kalimat yang bergantung pada kalimat sebelumnya: lemah sebagai hook
            if re.search(r"\d", plain):
                score += 1.5
            low = plain.lower()
            score += 1.2 * sum(1 for c in _HOOK_CUES if c in low)
            score += 1.0 if 6 <= nw <= 18 else 0.0
            if si == 0 and k == 0:
                score += 0.5
            score -= 0.01 * order          # seri: yang lebih awal menang
            order += 1
            if score > best_score:
                best, best_score = plain, score
    return _trim_words(best, HOOK_MAX_CHARS)


def locate_sentence(story, text):
    """Cari kalimat naskah asal sebuah teks hook -> (indeks scene, indeks kalimat) dari 0.

    Hook bisa kalimat penuh, isi kutipan, versi terpotong, atau teks karangan sendiri: kalimat dengan irisan kata terbanyak
    (minimal 60% kata hook) yang dipakai, seri = yang lebih awal. Tidak ketemu -> (0, 0)."""
    def _w(s):
        return set(re.findall(r"\w+", _plain(s).lower()))
    hw = _w(text)
    best, best_sc = (0, 0), 0.0
    if hw:
        for si, sc in enumerate((story or {}).get("scenes") or []):
            for k, sent in enumerate(split_into_sentences(str((sc or {}).get("text") or ""))):
                ov = len(hw & _w(sent)) / float(len(hw))
                if ov > best_sc + 1e-9:
                    best, best_sc = (si, k), ov
    return best if best_sc >= 0.6 else (0, 0)


def scene_title_dur(sc):
    """Total durasi kartu judul scene (detik) = jeda sebelum + judul tampil + jeda sesudah.

    Satu sumber untuk main.py (sisipan hening audio) dan renderer (fase kartu),
    supaya audio dan frame selalu sama panjang."""
    return sum(scene_title_parts(sc))
