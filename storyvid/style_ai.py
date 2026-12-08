"""style_ai: gaya video yang dipilih AI saat membuat DRAF scene.

Isi modul:
- style_catalog():   daftar nilai yang valid (font, gaya font, efek suara, ...) untuk prompt AI.
- style_prompt():    teks aturan/skema yang ditambahkan ke prompt AI.
- apply_ai_style():  validasi semua field gaya dari AI (nilai tak dikenal dibuang) dan LENGKAPI yang kosong
                     dengan cadangan berbasis suasana teks, supaya setiap scene selalu punya parameter lengkap
                     walau model mengabaikan sebagian skema.

Field per scene : title_font, title_style, title_effect, title_duration, title_pause_before/after,
                  title_transition(+_duration, +_sfx), transition_in/_dir/_duration/_sfx,
                  frame_transition(+_duration), frame_sfx, text_pos, ambience[{name,volume}], effects{cinematic}.
Blok "settings" : narasi_font, intro_font, intro_style, intro_quote, highlight_style, quote_style,
                  emphasis_style, narasi_display, intro_transition, intro_anim, intro_area_effect, title_duration,
                  open_transition(+_duration, +_sfx), open_mode, open_anim, typing_sound(+_volume), sfx_volume,
                  intro_pause_before/after, end_pause, hook_mode/_text/_anim/_duration, cold_open,
                  recap_mode/_title/_points, tts_preset, sentence_pause/pause_scale, bgm(+_volume, _fade_in/_out, _ducking), intro_effects{cinematic}.
Efek suara HANYA dari unggahan pengguna (assets/sfx, global untuk semua projek); tidak ada efek bawaan.
"""
import os
import re

from . import assets, font_styles, tts_presets
from .anim import INTRO_ANIMS, INTRO_ANIM_LABEL

QUOTE_STYLES = ("left-border", "bg-shade", "italic-quote")
EMPHASIS_STYLES = ("bold", "underline", "bg-highlight")
INTRO_QUOTE_PARTS = ("bg-shade", "left-border", "italic-quote")
DIRECTIONS = ("left", "right", "up", "down")

TRANSITION_HELP = {
    "fade": "pudar halus (netral, aman untuk semua suasana)",
    "slide": "gambar baru mendorong gambar lama (butuh transition_dir)",
    "cover": "gambar baru meluncur menutupi yang lama (butuh transition_dir)",
    "wipe": "tirai menyapu dari satu sisi (butuh transition_dir)",
    "zoom": "gambar baru membesar dari tengah (kesan masuk lebih dalam)",
    "blur": "memburam lalu jernih (mimpi, kilas balik, misteri)",
    "flash": "kilatan putih (kejutan, ledakan, momen dramatis)",
    "dip": "gelap sesaat lalu terang (pergantian bab, jeda waktu, penutup)",
    "circle": "lingkaran membuka dari tengah (ringan, playful, fokus)",
    "none": "potong langsung tanpa efek",
}
TITLE_EFFECT_HELP = {
    "none": "judul muncul langsung",
    "fade": "memudar masuk (tenang, sejarah, sedih)",
    "slide_up": "naik dari bawah (netral, modern)",
    "zoom": "membesar masuk (tegas, dramatis)",
    "blur_in": "dari buram menjadi jelas (misteri, horor)",
    "typewriter": "diketik huruf demi huruf (teknologi, catatan, surat)",
    "glow_pulse": "bercahaya berdenyut (sains, fantasi, neon)",
}
GRADE_HELP = {
    "none": "warna asli",
    "warm": "hangat (motivasi, keluarga, harapan)",
    "cold": "dingin kebiruan (misteri, sains, kesepian)",
    "teal_orange": "sinematik biru-oranye (aksi, petualangan, umum)",
    "sepia": "cokelat tua (sejarah, nostalgia)",
    "bw": "hitam putih (duka, dramatis ala film noir)",
    "vintage": "pudar jadul (kenangan, masa lalu)",
}
KENBURNS_HELP = {
    "none": "diam",
    "zoom_in": "mendekat pelan (fokus, tegang, intim)",
    "zoom_out": "menjauh pelan (membuka suasana, lega, kesepian)",
    "pan_left": "geser ke kiri (lanskap, perjalanan)",
    "pan_right": "geser ke kanan (lanskap, perjalanan)",
}
PAUSE_HELP = {
    "dynamic": "jeda menyesuaikan tanda baca, panjang kalimat, penekanan dan dialog agar narasi mengalir dan hidup (bawaan)",
    "off": "hanya jeda alami suara TTS, tanpa tambahan",
}
HOOK_HELP = {
    "off": "tanpa hook",
    "auto": "sistem memilih kalimat pembuka paling menarik dari narasi",
    "text": "teks hook karangan sendiri (isi hook_text, 3-12 kata, tanpa tanda kutip)",
}
RECAP_HELP = {
    "off": "tanpa kartu ringkasan di akhir",
    "auto": "sistem menyusun poin ringkasan dari cerita",
    "text": "poin ringkasan karangan sendiri (isi recap_points, 3-5 poin pendek)",
}
OPEN_MODE_HELP = {
    "title": "kartu judul tiap scene (bawaan, aman untuk semua suasana)",
    "quote": "kartu kutipan besar di awal scene (dramatis, reflektif, motivasi)",
    "chip": "label judul kecil di pojok tanpa kartu (ringan, cepat, explainer)",
}
AREA_EFFECT_HELP = {
    "auto": "sistem memilih sendiri animasi area gambar intro",
    "zoom": "zoom pada bagian penting gambar intro",
    "none": "tanpa animasi area",
}
NARASI_DISPLAY_HELP = {
    "full": "semua kata narasi tampil (bawaan)",
    "highlight": "hanya kutipan dan kata tebal yang tampil, suara tetap penuh (minimalis, kuat untuk quote)",
    "summary": "ringkasan: tiap kalimat hanya menampilkan kata kunci (angka, nama, penegasan, kata isi), suara tetap penuh (cocok explainer cepat)",
    "keypop": "kata kunci BESAR muncul di tengah layar tepat saat diucapkan (gaya kinetic typography; gaya tiap kata dipilih sistem AI terpisah). "
              "Cocok video pendek yang cepat, bertenaga, penuh poin: motivasi, tips, fakta, explainer, promosi",
}
TEXT_POS_HELP = "salah satu dari: " + ", ".join(assets.TEXT_POSITIONS)

# ---- cadangan berbasis suasana ----
_MOODS = (
    ("horor", r"hantu|seram|mencekam|kuburan|darah|teror|mistis|angker|bayangan|kegelapan|misteri|pembunuh|kutukan"),
    ("sejarah", r"kerajaan|sejarah|perang|kuno|abad|raja|penjajah|kemerdekaan|zaman|candi|dinasti|peradaban"),
    ("sains", r"teknologi|sains|ilmuwan|robot|komputer|digital|data|penelitian|luar angkasa|planet|galaksi|atom|energi|internet|\bai\b"),
    ("sedih", r"sedih|kehilangan|duka|air mata|kesepian|menangis|perpisahan|merindukan"),
    ("hangat", r"keluarga|cinta|harapan|semangat|bangkit|sukses|mimpi|\bibu\b|\bayah\b|syukur|bahagia|persahabatan|kasih"),
)
# suasana -> (title_style, title_effect, font, grade, grade_amount, kenburns, vignette, grain, letterbox, bloom, highlight)
_PROFILE = {
    "horor":   dict(style="horor_blood", effect="blur_in", font="Anton-Regular.ttf", grade="cold", ga=0.8,
                    kb="zoom_in", vig=0.45, grain=0.25, lb=0.08, bloom=0.10, hl="sunset"),
    "sejarah": dict(style="gold_luxury", effect="fade", font="CrimsonText-Bold.ttf", grade="sepia", ga=0.8,
                    kb="pan_left", vig=0.35, grain=0.20, lb=0.06, bloom=0.10, hl="gold_on_black"),
    "sains":   dict(style="neon_cyan", effect="glow_pulse", font="AnonymousPro-Bold.ttf", grade="cold", ga=0.6,
                    kb="zoom_in", vig=0.20, grain=0.0, lb=0.0, bloom=0.25, hl="neon_cyan"),
    "sedih":   dict(style="soft_pastel", effect="fade", font="Cardo-Bold.ttf", grade="cold", ga=0.5,
                    kb="zoom_out", vig=0.35, grain=0.10, lb=0.05, bloom=0.15, hl="white_on_dark"),
    "hangat":  dict(style="sunset_gradient", effect="slide_up", font="Poppins-Bold.ttf", grade="warm", ga=0.7,
                    kb="zoom_in", vig=0.25, grain=0.05, lb=0.0, bloom=0.25, hl="sunset"),
    "netral":  dict(style="elegant_white", effect="slide_up", font="Poppins-Bold.ttf", grade="teal_orange", ga=0.5,
                    kb="zoom_in", vig=0.20, grain=0.10, lb=0.0, bloom=0.10, hl="gold_on_black"),
}
# urutan transisi cadangan antar scene (scene pertama fade, terakhir dip)
_TRANS_SEQ = (("slide", "left"), ("cover", "up"), ("wipe", "right"), ("zoom", "left"), ("blur", "left"), ("circle", "left"))
_TRANS_DUR = {"fade": 0.6, "slide": 0.6, "cover": 0.6, "wipe": 0.6, "zoom": 0.7, "blur": 0.7,
              "flash": 0.4, "dip": 0.9, "circle": 0.7, "none": 0.0}


def mood_of(text):
    """Suasana dominan teks: kata kunci terbanyak menang (seri -> urutan _MOODS); tanpa kata kunci = netral."""
    t = str(text or "").lower()
    best, best_n = "netral", 0
    for name, rx in _MOODS:
        n = len(re.findall(rx, t))
        if n > best_n:
            best, best_n = name, n
    return best


# ------------------------------------------------------------------ katalog & prompt

def style_catalog(fonts=(), project_sfx=(), bgms=()):
    """Nilai valid untuk dipilih AI. fonts = nama file di assets/fonts; project_sfx = nama sfx global unggahan pengguna
    (satu-satunya sumber efek suara; tidak ada efek bawaan); bgms = nama BGM global di assets/bgm."""
    sfx = [{"name": n, "desc": "unggahan pengguna (nilai dari arti nama file)"} for n in project_sfx]
    return {
        "fonts": [str(f) for f in fonts],
        "font_styles": [(s["id"], s["description"]) for s in font_styles.FONT_STYLES.values()],
        "highlight_styles": list(font_styles.HIGHLIGHT_STYLES),
        "sfx": sfx,
        "bgm": [str(b) for b in bgms],
        "tts_presets": [(x["id"], x["desc"]) for x in tts_presets.listing()],
    }


def _lines(d):
    return "\n".join(f"    - {k}: {v}" for k, v in d.items())


def style_prompt(cat):
    """Aturan + skema gaya yang ditambahkan ke system prompt (AI memilih gaya, bukan sekadar menulis narasi)."""
    fonts = ", ".join(cat["fonts"]) or "(tidak ada file font; kosongkan title_font/narasi_font/intro_font)"
    fstyles = "\n".join(f"    - {i}: {d}" for i, d in cat["font_styles"])
    sfx = "\n".join(f"    - {x['name']}: {x['desc']}" for x in cat["sfx"]) or "    (tidak ada efek suara; kosongkan semua field sfx)"
    tts = "\n".join(f"    - {i}: {d}" for i, d in cat.get("tts_presets", ()))
    bgm = ", ".join(cat.get("bgm") or []) or "(tidak ada file BGM; kosongkan bgm dan jangan isi bgm_volume/fade/ducking)"
    return f"""PENGATURAN GAYA VIDEO (WAJIB — Anda juga sutradara visual & audio):
Selain narasi, pilih SEMUA parameter gaya di bawah ini supaya cocok dengan suasana cerita. Pakai nilai PERSIS dari daftar (jangan mengarang nama baru). Gaya harus KONSISTEN satu keluarga, tetapi tidak membosankan: ganti transisi/arah/efek antar scene mengikuti emosi scene.

Tambahan field di SETIAP scene (semua diisi):
  "title_font": "<file font>",            // font kartu judul
  "title_style": "<id gaya font>",        // gaya tampilan huruf (warna, gradient, glow)
  "title_effect": "<efek judul>",
  "title_duration": 2.5-4,                // detik kartu judul tampil
  "title_pause_before": 0-0.6, "title_pause_after": 0-0.6,
  "title_transition": "<transisi>", "title_transition_duration": 0.3-0.8, "title_transition_sfx": "<sfx atau kosong>",   // kartu judul -> narasi
  "transition_in": "<transisi>", "transition_dir": "left|right|up|down", "transition_duration": 0.4-1.2, "transition_sfx": "<sfx atau kosong>",   // masuk ke scene ini dari scene sebelumnya
  "frame_transition": "<transisi>", "frame_transition_duration": 0.2-0.6, "frame_sfx": "<sfx atau kosong>",   // pergantian frame/kalimat pada background animasi
  "text_pos": "<posisi teks>",
  "ambience": [{{"name": "<nama dari daftar bgm>", "volume": 0.05-0.2}}],   // suara latar scene (hujan, angin, serigala, ...): 0-2 item, [] bila tidak perlu
  "effects": {{"kenburns": "...", "kb_amount": 0.05-0.15, "grade": "...", "grade_amount": 0.3-0.9, "grain": 0-0.4, "letterbox": 0-0.12, "bloom": 0-0.4, "vignette": 0-0.5, "glow": true|false}}

Field tingkat-atas "settings" (satu objek untuk seluruh video; semua diisi, kecuali yang ditandai opsional):
  "settings": {{
    "narasi_font": "<file font>", "intro_font": "<file font>", "intro_style": "<id gaya font>", "intro_quote": ["bg-shade","left-border","italic-quote"],
    "highlight_style": "<id highlight>", "quote_style": "left-border|bg-shade|italic-quote", "emphasis_style": "bold|underline|bg-highlight",
    "narasi_display": "<mode tampil narasi>",
    "intro_transition": "<transisi>", "intro_anim": "<animasi teks>", "intro_area_effect": "<efek area intro>", "title_duration": 3-12,
    "open_transition": "<transisi>", "open_transition_duration": 0.4-1.2, "open_sfx": "<sfx atau kosong>",
    "open_mode": "<mode pembuka scene>", "open_anim": "<animasi teks>",
    "typing_sound": true|false, "typing_sound_volume": 0.3-1.0, "sfx_volume": 0.4-1.2,
    "intro_pause_before": 0.5-1.5, "intro_pause_after": 1.5-3.5, "end_pause": 1-3,
    "hook_mode": "<mode hook>", "hook_text": "<teks hook, hanya bila hook_mode=text>", "hook_anim": "<animasi teks>", "hook_duration": 2.5-6,
    "cold_open": true|false,
    "recap_mode": "<mode recap>", "recap_title": "<judul kartu ringkasan, hanya bila recap_mode=text>", "recap_points": ["poin 1", "poin 2", "..."],
    "tts_preset": "<preset suara>", "sentence_pause": "<mode jeda antar kalimat>", "pause_scale": 0.6-1.6,
    "bgm": "<nama bgm atau kosong>", "bgm_volume": 0.08-0.3, "bgm_fade_in": 0.5-3, "bgm_fade_out": 1-5, "bgm_ducking": true|false,
    "intro_effects": {{ ...objek cinematic yang sama seperti "effects" di scene... }}}}

DAFTAR NILAI VALID:
- Transisi (transition_in, title_transition, frame_transition, intro_transition, open_transition):
{_lines(TRANSITION_HELP)}
- Efek judul (title_effect):
{_lines(TITLE_EFFECT_HELP)}
- Animasi teks (intro_anim, open_anim, hook_anim):
{_lines(INTRO_ANIM_LABEL)}
- Mode pembuka scene (open_mode):
{_lines(OPEN_MODE_HELP)}
- Mode hook video (hook_mode):
{_lines(HOOK_HELP)}
- Mode ringkasan akhir (recap_mode):
{_lines(RECAP_HELP)}
- Efek area gambar intro (intro_area_effect):
{_lines(AREA_EFFECT_HELP)}
- Tampilan narasi (narasi_display):
{_lines(NARASI_DISPLAY_HELP)}
- Jeda antar kalimat narasi (sentence_pause):
{_lines(PAUSE_HELP)}
- Preset suara narator (tts_preset):
{tts}
- Musik latar (bgm): {bgm}
- Gaya font (title_style, intro_style):
{fstyles}
- Highlight narasi (highlight_style): {", ".join(cat["highlight_styles"])}
- File font (title_font, narasi_font, intro_font): {fonts}
- Efek suara (…_sfx; kosongkan "" bila tidak perlu suara):
{sfx}
- Cinematic kenburns:
{_lines(KENBURNS_HELP)}
- Cinematic grade (warna):
{_lines(GRADE_HELP)}
- Posisi teks (text_pos): {TEXT_POS_HELP}. Bawaan "bottom-center"; ubah hanya bila ada alasan visual kuat.

PANDUAN MEMILIH:
- Scene 1: transition_in "fade" (pembuka lembut). Scene terakhir: "dip" atau "fade" (penutup). Scene tengah: variasikan jenis dan arah (left/right/up/down) mengikuti emosi.
- Efek suara HANYA dari daftar efek suara di atas (semuanya unggahan pengguna, tidak ada efek bawaan); pilih berdasarkan arti nama file. Bila daftar kosong, biarkan semua field sfx dan open_sfx kosong. Jangan memberi suara di SETIAP transisi sekaligus: sisakan sebagian kosong supaya tidak bising.
- BGM: pilih SATU nama persis dari daftar bgm yang cocok dengan suasana (nama file jadi petunjuk), atau kosongkan bila tak ada yang cocok/daftar kosong. Volume kecil (0.1-0.2) supaya narasi jelas; bgm_ducking true bila narasi padat. Jangan mengisi bgm_volume/fade/ducking bila bgm kosong.
- Ambience (field "ambience" per scene): lapisan suara latar yang menempel pada tempat/cuaca/suasana scene, diambil dari daftar bgm yang SAMA (pilih dari arti nama file: mis. hujan, angin, serigala, ombak, kota, hutan). Isi hanya bila isi teks scene benar-benar menyebut/menyiratkan suara itu (hujan turun, malam di hutan, badai laut); selain itu []. Maksimal 2 item per scene, volume kecil 0.05-0.2 supaya narasi tetap jelas, dan JANGAN memakai nama yang sama dengan bgm utama. Scene berurutan dengan suara latar yang sama akan disambung tanpa putus, jadi pakai nama persis yang sama selama suasananya berlanjut. Daftar bgm kosong -> selalu [].
- Hook & recap: hook_mode "text" hanya bila Anda menulis hook_text yang kuat (pertanyaan/fakta mengejutkan); jika ragu pakai "auto". recap_mode "text" untuk cerita edukasi/motivasi dengan 3-5 poin pendek (maks 90 karakter per poin); untuk cerita fiksi/horor biasanya "off". cold_open true hanya bila scene pertama sangat kuat.
- Jeda: sentence_pause "dynamic" hampir selalu tepat. pause_scale 1.0 normal; 1.2-1.5 untuk horor/sedih/refleksi/dongeng (lebih lega); 0.7-0.9 untuk aksi/berita/ceria (lebih rapat).
- tts_preset mengikuti suasana: horor/misteri -> horror/misterius, sedih -> sedih, anak/dongeng -> dongeng, edukasi/sains -> formal atau berita, motivasi -> ceria, selain itu netral.
- open_mode "quote" cocok untuk cerita reflektif/motivasi; "chip" untuk explainer yang cepat; selain itu "title". narasi_display "full" untuk cerita bernarasi panjang; "keypop" untuk video pendek yang cepat dan bertenaga (motivasi, tips, fakta, explainer, promosi) agar kata kunci tampil besar tepat saat diucapkan; "highlight" / "summary" hanya bila gaya minimalis jelas cocok.
- Suasana -> gaya: horor/misteri: grade cold, vignette 0.4-0.5, grain 0.2, title_style horor_blood, title_effect blur_in; sejarah/nostalgia: sepia atau vintage, gold_luxury, fade; sains/teknologi: cold atau teal_orange, neon_cyan, glow_pulse; motivasi/keluarga: warm, sunset_gradient atau gold_luxury, slide_up; sedih: cold/bw, soft_pastel, zoom_out; petualangan/aksi: teal_orange, zoom_in, cover/wipe.
- Maksimal 2 font berbeda di seluruh video. title_font dan intro_font boleh sama; narasi_font pilih yang paling mudah dibaca.
- Nilai cinematic jangan berlebihan: letterbox 0 kecuali nuansa film; glow true hanya untuk fantasi/sains/neon.
- title_style/intro_style memakai id dari daftar Gaya font; highlight_style dari daftar Highlight."""


# ------------------------------------------------------------------ validasi

def _f(v, lo, hi, default):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, x))


def _canon(v, allowed):
    v = str(v or "").strip().lower()
    return v if v in allowed else ""


def _canon_font(v, fonts):
    nm = os.path.basename(str(v or "").strip())
    if not nm:
        return ""
    low = nm.lower()
    for f in fonts:
        if f.lower() == low or os.path.splitext(f)[0].lower() == os.path.splitext(low)[0]:
            return f
    return ""


def _canon_sfx(v, cat):
    nm = os.path.splitext(os.path.basename(str(v or "").strip()))[0] if str(v or "").strip() else ""
    if not nm:
        return ""
    names = {x["name"].lower(): x["name"] for x in cat["sfx"]}
    return names.get(nm.lower(), "")


def _sfx_field(src, key, cat):
    """Nama sfx unggahan yang dikenal dipakai; kunci kosong / hilang / nama tak dikenal = tanpa suara."""
    return _canon_sfx(src.get(key), cat)


def _has_font(font, cat):
    return font if font in cat["fonts"] else ""


def norm_effects(raw, fallback=None):
    """Cinematic satu scene/intro: nilai valid + rentang aman (sama dengan app._norm_effects). Kunci kosong -> fallback."""
    raw = raw if isinstance(raw, dict) else {}
    fb = fallback or {}

    def pick(k):
        return raw[k] if k in raw and raw[k] not in (None, "") else fb.get(k)

    out = {}
    kb = str(pick("kenburns") or "none").strip().lower()
    out["kenburns"] = kb if kb in assets.CINEMATIC_KENBURNS else "none"
    gr = str(pick("grade") or "none").strip().lower()
    out["grade"] = gr if gr in assets.CINEMATIC_GRADES else "none"
    # Rentang pilihan AI sengaja lebih sempit dari batas aplikasi agar hasil tidak rusak bila model salah angka.
    out["kb_amount"] = round(_f(pick("kb_amount"), 0.02, 0.2, 0.08), 3)
    out["grade_amount"] = round(_f(pick("grade_amount"), 0.0, 1.0, 0.7), 3)
    out["grain"] = round(_f(pick("grain"), 0.0, 0.5, 0.0), 3)
    out["letterbox"] = round(_f(pick("letterbox"), 0.0, 0.15, 0.0), 3)
    out["bloom"] = round(_f(pick("bloom"), 0.0, 0.6, 0.0), 3)
    out["vignette"] = round(_f(pick("vignette"), 0.0, 0.7, 0.0), 3)
    g = pick("glow")
    out["glow"] = g if isinstance(g, bool) else str(g).strip().lower() in ("true", "1", "ya")
    return out


def _profile_effects(prof, i=0):
    kb = prof["kb"]
    if kb in ("pan_left", "pan_right"):          # panning bergantian arah antar scene
        kb = "pan_left" if i % 2 == 0 else "pan_right"
    return {"kenburns": kb, "kb_amount": 0.08, "grade": prof["grade"], "grade_amount": prof["ga"],
            "grain": prof["grain"], "letterbox": prof["lb"], "bloom": prof["bloom"],
            "vignette": prof["vig"], "glow": prof is _PROFILE["sains"]}


def _default_transition(i, n, mood):
    if i == 0:
        return "fade", "left"
    if n > 1 and i == n - 1:
        return "dip", "left"
    if mood in ("horor", "sedih"):                # suasana berat: transisi lembut
        return ("blur", "left") if i % 2 else ("fade", "left")
    return _TRANS_SEQ[(i - 1) % len(_TRANS_SEQ)]


def _scene_style(sc, i, n, cat, story_mood):
    """Validasi field gaya satu scene; yang kosong/tidak valid diisi cadangan.
    Cadangan memakai suasana SELURUH cerita (bukan per kalimat) supaya font/gaya/warna tetap satu keluarga."""
    mood = story_mood
    prof = _PROFILE[mood]
    # --- ambience (suara latar) dari daftar BGM; nama tak dikenal dibuang, volume AI dibatasi agar tidak menutup narasi
    sc["ambience"] = [dict(x, volume=min(x["volume"], 0.25))
                      for x in assets.clean_ambience(sc.get("ambience"), cat.get("bgm") or [])]

    # --- font & gaya judul
    sc["title_font"] = _canon_font(sc.get("title_font"), cat["fonts"]) or _has_font(prof["font"], cat) \
        or _has_font("Poppins-Bold.ttf", cat)
    sid = str(sc.get("title_style") or "").strip().lower()
    sc["title_style"] = sid if sid in font_styles.FONT_STYLES else prof["style"]
    te = _canon(sc.get("title_effect"), assets.TITLE_EFFECTS)
    sc["title_effect"] = te or prof["effect"]
    sc["title_duration"] = round(_f(sc.get("title_duration"), 1.5, 6.0, 3.0), 2)
    sc["title_pause_before"] = round(_f(sc.get("title_pause_before"), 0.0, 1.5, 0.3), 2)
    sc["title_pause_after"] = round(_f(sc.get("title_pause_after"), 0.0, 1.5, 0.3), 2)

    # --- transisi masuk scene
    tr = _canon(sc.get("transition_in"), assets.TRANSITIONS)
    d0 = _default_transition(i, n, mood)
    if not tr:
        tr = d0[0]
    td = _canon(sc.get("transition_dir"), DIRECTIONS) or d0[1]
    sc["transition_in"], sc["transition_dir"] = tr, td
    sc["transition_duration"] = round(_f(sc.get("transition_duration"), 0.0 if tr == "none" else 0.2, 2.5,
                                         _TRANS_DUR.get(tr, 0.6)), 2)
    sc["transition_sfx"] = _sfx_field(sc, "transition_sfx", cat)

    # --- kartu judul -> narasi
    ttr = _canon(sc.get("title_transition"), assets.TRANSITIONS) or "fade"
    sc["title_transition"] = ttr
    sc["title_transition_duration"] = round(_f(sc.get("title_transition_duration"), 0.1, 2.0, 0.5), 2)
    sc["title_transition_sfx"] = _sfx_field(sc, "title_transition_sfx", cat)

    # --- pergantian frame / kalimat (background animasi)
    ftr = _canon(sc.get("frame_transition"), assets.TRANSITIONS) or "fade"
    sc["frame_transition"] = ftr
    sc["frame_transition_duration"] = round(_f(sc.get("frame_transition_duration"), 0.05, 1.5, 0.3), 2)
    sc["frame_sfx"] = _sfx_field(sc, "frame_sfx", cat)

    # --- posisi teks & cinematic
    tp = _canon(sc.get("text_pos"), assets.TEXT_POSITIONS)
    sc["text_pos"] = tp or assets.DEFAULT_TEXT_POS
    sc["effects"] = norm_effects(sc.get("effects"), _profile_effects(prof, i))
    return sc


def _settings_style(raw, cat, mood):
    """Pengaturan tingkat video dari AI -> dict valid.
    Gaya tampilan (font, gaya font, highlight, quote, emphasis, cinematic intro) selalu terisi (cadangan = suasana cerita).
    Pengaturan waktu/suara (transisi pembuka, sfx pembuka, suara ketik, jeda) HANYA disertakan bila AI memilihnya,
    supaya pilihan pengguna di tab Cerita tidak tertimpa nilai karangan sistem."""
    raw = raw if isinstance(raw, dict) else {}
    prof = _PROFILE[mood]
    out = {}
    font = _has_font(prof["font"], cat) or _has_font("Poppins-Bold.ttf", cat)
    out["narasi_font"] = _canon_font(raw.get("narasi_font"), cat["fonts"]) or _has_font("Poppins-Bold.ttf", cat) or font
    out["intro_font"] = _canon_font(raw.get("intro_font"), cat["fonts"]) or font
    sid = str(raw.get("intro_style") or "").strip().lower()
    out["intro_style"] = sid if sid in font_styles.FONT_STYLES else prof["style"]
    hl = str(raw.get("highlight_style") or "").strip().lower()
    out["highlight_style"] = hl if hl in font_styles.HIGHLIGHT_STYLES else prof["hl"]
    out["quote_style"] = _canon(raw.get("quote_style"), QUOTE_STYLES) or "left-border"
    out["emphasis_style"] = _canon(raw.get("emphasis_style"), EMPHASIS_STYLES) or "bg-highlight"
    out["intro_effects"] = norm_effects(raw.get("intro_effects"), _profile_effects(prof, 0))

    # --- hanya bila dipilih AI
    iq = raw.get("intro_quote")
    if isinstance(iq, str):
        iq = iq.split(",")
    if isinstance(iq, (list, tuple)):
        got = {str(x).strip().lower() for x in iq}
        out["intro_quote"] = [x for x in INTRO_QUOTE_PARTS if x in got]
    for k in ("intro_transition", "open_transition"):
        v = _canon(raw.get(k), assets.TRANSITIONS)
        if v:
            out[k] = v
    if "open_transition_duration" in raw:
        out["open_transition_duration"] = round(_f(raw.get("open_transition_duration"), 0.1, 3.0, 0.8), 2)
    if "open_sfx" in raw:
        out["open_sfx"] = _sfx_field(raw, "open_sfx", cat)
    if isinstance(raw.get("typing_sound"), bool):
        out["typing_sound"] = raw["typing_sound"]
    for k, hi in (("intro_pause_before", 5.0), ("intro_pause_after", 6.0), ("end_pause", 5.0)):
        if k in raw:
            try:
                out[k] = round(_f(raw[k], 0.0, hi, 0.0), 2)
            except Exception:  # noqa: BLE001
                pass
    _settings_extra(raw, cat, out)
    return out


def _settings_extra(raw, cat, out):
    """Pengaturan video tambahan pilihan AI (animasi, hook, recap, mode pembuka, suara narator, BGM, volume).
    Seperti pengaturan waktu/suara lain: HANYA disertakan bila AI memberi nilai yang valid, jadi tidak menimpa
    pilihan pengguna dengan nilai karangan sistem."""
    for k in ("intro_anim", "open_anim", "hook_anim"):
        v = _canon(raw.get(k), INTRO_ANIMS)
        if v:
            out[k] = v
    for k, allowed in (("open_mode", assets.OPEN_MODES), ("hook_mode", assets.HOOK_MODES),
                       ("recap_mode", assets.RECAP_MODES), ("intro_area_effect", assets.AREA_EFFECTS),
                       ("narasi_display", ("full", "highlight", "summary", "keypop"))):
        v = _canon(raw.get(k), allowed)
        if v:
            out[k] = v
    sp = _canon(raw.get("sentence_pause"), assets.PAUSE_MODES)
    if sp:
        out["sentence_pause"] = sp
        if sp == "dynamic" and raw.get("pause_scale") not in (None, ""):
            try:
                out["pause_scale"] = round(_f(raw["pause_scale"], 0.4, 1.8, 1.0), 2)
            except Exception:  # noqa: BLE001
                pass
    if isinstance(raw.get("cold_open"), bool):
        out["cold_open"] = raw["cold_open"]
    for k, lo, hi in (("title_duration", 2.0, 15.0), ("hook_duration", 2.5, 9.0),
                      ("typing_sound_volume", 0.0, 1.5), ("sfx_volume", 0.0, 1.5)):
        if raw.get(k) not in (None, ""):
            try:
                out[k] = round(_f(raw[k], lo, hi, lo), 2)
            except Exception:  # noqa: BLE001
                pass

    # hook: mode "text" butuh teks; tanpa teks jatuh ke "auto"
    ht = " ".join(str(raw.get("hook_text") or "").replace('"', "").split())[:assets.HOOK_MAX_CHARS].strip()
    if out.get("hook_mode") == "text":
        if ht:
            out["hook_text"] = ht
        else:
            out["hook_mode"] = "auto"
    # recap: mode "text" butuh poin; tanpa poin jatuh ke "auto". recap_points disimpan sebagai "a|b|c".
    pts = raw.get("recap_points")
    if isinstance(pts, str):
        pts = pts.replace("\n", "|").split("|")
    pts = [" ".join(str(x).split())[:assets.RECAP_POINT_CHARS] for x in (pts if isinstance(pts, (list, tuple)) else [])]
    pts = [x for x in pts if x][:assets.RECAP_MAX_POINTS]
    if out.get("recap_mode") == "text":
        if pts:
            out["recap_points"] = "|".join(pts)
            rt = " ".join(str(raw.get("recap_title") or "").split())[:60]
            if rt:
                out["recap_title"] = rt
        else:
            out["recap_mode"] = "auto"

    # suara narator
    tp = _canon(raw.get("tts_preset"), tuple(i for i, _ in cat.get("tts_presets", ())))
    if tp:
        out["tts_preset"] = tp

    # BGM: hanya nama yang ada di assets/bgm; tanpa BGM valid, semua parameternya ikut dibuang
    names = {b.lower(): b for b in cat.get("bgm", ())}
    stem = os.path.splitext(os.path.basename(str(raw.get("bgm") or "").strip()))[0].lower()
    if stem in names:
        out["bgm"] = names[stem]
        for k, lo, hi in (("bgm_volume", 0.02, 0.6), ("bgm_fade_in", 0.0, 8.0), ("bgm_fade_out", 0.0, 10.0)):
            if raw.get(k) not in (None, ""):
                try:
                    out[k] = round(_f(raw[k], lo, hi, lo), 2)
                except Exception:  # noqa: BLE001
                    pass
        if isinstance(raw.get("bgm_ducking"), bool):
            out["bgm_ducking"] = raw["bgm_ducking"]


def apply_ai_style(story, cat, preset=None):
    """Validasi + lengkapi gaya semua scene dan blok settings. Panggil SEBELUM assets.sanitize_story
    (agar kunci yang sengaja dikosongkan AI masih bisa dibedakan dari kunci yang tidak diisi)."""
    scenes = [s for s in (story.get("scenes") or []) if isinstance(s, dict)]
    n = len(scenes)
    story_mood = mood_of(" ".join(str(s.get("text") or "") for s in scenes) + " " + str(story.get("title") or ""))
    for i, sc in enumerate(scenes):
        _scene_style(sc, i, n, cat, story_mood)
    story["settings"] = _settings_style(story.get("settings"), cat, story_mood)
    main_bgm = str(story["settings"].get("bgm") or "").lower()
    if main_bgm:                                 # ambience tidak boleh sama dengan BGM utama (akan menumpuk)
        for sc in scenes:
            sc["ambience"] = [x for x in sc.get("ambience") or [] if x["name"].lower() != main_bgm]
    if preset:                                   # preset pilihan pengguna menggantikan pilihan/cadangan AI
        from . import style_presets
        story = style_presets.apply_to_story(story, preset, cat)
    return story
