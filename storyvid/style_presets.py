"""style_presets: preset GAYA VIDEO = paket nilai dari opsi yang sudah ada (tanpa efek renderer baru).

Satu preset mengisi: font & gaya judul, efek judul, urutan transisi antar scene, cinematic (Ken Burns, grade,
grain, letterbox, bloom, vignette), highlight/kutipan/penekanan narasi, serta beberapa pengaturan tingkat video.

Dipakai dua cara (keduanya aksi sekali jalan, bukan pengaturan global yang menimpa scene):
- draft AI : style_ai.apply_ai_style(..., preset=id) -> gaya preset menggantikan pilihan/cadangan AI.
- tombol "Terapkan ke semua scene" di UI -> POST /api/style-presets/apply -> nilai per scene disalin ke daftar scene.

Semua nilai divalidasi terhadap katalog (font yang benar-benar ada, transisi, sfx, gaya font) lewat style_ai.
"""
from . import style_ai

# Kunci tiap preset:
#   label, desc, ai_hint (arahan suasana untuk AI)
#   style/effect/font/hl : gaya & efek judul, font judul, highlight
#   grade/ga/kb/kb_amount/vig/grain/lb/bloom/glow : cinematic
#   trans   : urutan (transisi, arah) antar scene; scene pertama pakai trans_first, terakhir trans_last
#   trans_dur, trans_sfx, title_tr (transisi judul -> narasi), frame_tr (pergantian frame/kalimat)
#   title_dur, pause_before/after : kartu judul scene
#   narasi_font, intro_style, quote, emphasis, typing_sound, intro_quote
PRESETS = {
    "dokumenter_sejarah": dict(
        img_style="vintage documentary photograph look, aged sepia tones, soft film grain, muted earthy palette, historical atmosphere",
        label="Dokumenter sejarah",
        desc="Sepia, pan pelan, judul memudar, vignette dan grain, letterbox, font serif.",
        ai_hint="dokumenter sejarah: nada tenang, berwibawa, naratif, kronologis",
        style="gold_luxury", effect="fade", font="CrimsonText-Bold.ttf", hl="gold_on_black",
        grade="sepia", ga=0.85, kb="pan_left", kb_amount=0.07, vig=0.40, grain=0.28, lb=0.07, bloom=0.08, glow=False,
        trans=[("wipe", "right"), ("fade", "left"), ("slide", "left")], trans_first=("fade", "left"), trans_last=("dip", "left"),
        trans_dur=0.9, trans_sfx="", title_tr="fade", frame_tr="fade",
        title_dur=3.2, pause_before=0.4, pause_after=0.4,
        narasi_font="CrimsonText-Bold.ttf", intro_style="gold_luxury", quote="left-border", emphasis="underline",
        typing_sound=True, intro_quote=["left-border", "italic-quote"],
    ),
    "horor_misteri": dict(
        img_style="dark eerie atmosphere, cold blue-green palette, heavy shadows, fog, low light, unsettling mood",
        label="Horor / misteri",
        desc="Dingin dan gelap, judul blur ke fokus, grain, transisi lembut, font tebal merah darah.",
        ai_hint="horor/misteri: mencekam, perlahan, penuh suspens, detail sunyi",
        style="horor_blood", effect="blur_in", font="Anton-Regular.ttf", hl="sunset",
        grade="cold", ga=0.85, kb="zoom_in", kb_amount=0.10, vig=0.50, grain=0.30, lb=0.08, bloom=0.08, glow=False,
        trans=[("blur", "left"), ("fade", "left"), ("dip", "left"), ("blur", "left")], trans_first=("fade", "left"),
        trans_last=("dip", "left"), trans_dur=0.9, trans_sfx="", title_tr="blur", frame_tr="blur",
        title_dur=3.0, pause_before=0.5, pause_after=0.5,
        narasi_font="Cardo-Bold.ttf", intro_style="horor_blood", quote="bg-shade", emphasis="bg-highlight",
        typing_sound=False, intro_quote=["bg-shade"],
    ),
    "dongeng_anak": dict(
        img_style="soft storybook illustration, warm pastel colors, rounded friendly shapes, cozy magical mood",
        label="Dongeng anak",
        desc="Warna hangat lembut, transisi geser dan lingkaran, judul naik, tanpa grain.",
        ai_hint="dongeng anak: ceria, sederhana, kalimat pendek, penuh keajaiban",
        style="soft_pastel", effect="slide_up", font="ComicRelief-Bold.ttf", hl="sunset",
        grade="warm", ga=0.5, kb="zoom_in", kb_amount=0.06, vig=0.10, grain=0.0, lb=0.0, bloom=0.25, glow=False,
        trans=[("slide", "left"), ("circle", "left"), ("cover", "up"), ("slide", "right")], trans_first=("circle", "left"),
        trans_last=("circle", "left"), trans_dur=0.7, trans_sfx="", title_tr="slide", frame_tr="circle",
        title_dur=2.6, pause_before=0.2, pause_after=0.3,
        narasi_font="ComicRelief-Bold.ttf", intro_style="soft_pastel", quote="bg-shade", emphasis="bg-highlight",
        typing_sound=False, intro_quote=["bg-shade"],
    ),
    "edukasi_papan": dict(
        img_style="clean flat educational illustration, simple shapes, bright neutral colors, uncluttered background",
        label="Edukasi papan tulis",
        desc="Netral dan bersih, judul diketik, transisi sapu, penekanan garis bawah. Cocok untuk latar 2D papan.",
        ai_hint="edukasi: jelas, bertahap, ada contoh dan istilah kunci, nada pengajar",
        style="mono_bold", effect="typewriter", font="Poppins-Bold.ttf", hl="gold_on_black",
        grade="none", ga=0.0, kb="none", kb_amount=0.05, vig=0.10, grain=0.0, lb=0.0, bloom=0.0, glow=False,
        trans=[("wipe", "left"), ("slide", "left"), ("wipe", "right")], trans_first=("fade", "left"),
        trans_last=("dip", "left"), trans_dur=0.5, trans_sfx="", title_tr="fade", frame_tr="fade",
        title_dur=2.5, pause_before=0.2, pause_after=0.2,
        narasi_font="Poppins-Bold.ttf", intro_style="mono_bold", quote="left-border", emphasis="underline",
        typing_sound=True, intro_quote=["left-border"],
    ),
    "motivasi_sinematik": dict(
        img_style="cinematic wide shot, teal and orange color grade, golden-hour light, dramatic depth, inspiring mood",
        label="Motivasi sinematik",
        desc="Biru-oranye, bloom, letterbox, judul zoom tegas, transisi zoom dan flash.",
        ai_hint="motivasi: membangun semangat, klimaks di akhir, kalimat tegas dan ritmis",
        style="sunset_gradient", effect="zoom", font="Poppins-Bold.ttf", hl="sunset",
        grade="teal_orange", ga=0.75, kb="zoom_in", kb_amount=0.10, vig=0.28, grain=0.08, lb=0.08, bloom=0.28, glow=False,
        trans=[("zoom", "left"), ("slide", "left"), ("flash", "left"), ("cover", "up")], trans_first=("fade", "left"),
        trans_last=("dip", "left"), trans_dur=0.6, trans_sfx="", title_tr="zoom", frame_tr="fade",
        title_dur=2.8, pause_before=0.2, pause_after=0.3,
        narasi_font="Poppins-Bold.ttf", intro_style="sunset_gradient", quote="left-border", emphasis="bg-highlight",
        typing_sound=False, intro_quote=["bg-shade", "left-border"],
    ),
    "noir_duka": dict(
        img_style="black and white film noir, high contrast, deep shadows, rain, melancholic quiet mood",
        label="Noir / duka",
        desc="Hitam putih kontras, zoom keluar pelan, judul memudar lambat, jeda panjang.",
        ai_hint="noir/duka: murung, reflektif, kalimat lirih, banyak jeda dan kesunyian",
        style="elegant_white", effect="fade", font="Cardo-Bold.ttf", hl="white_on_dark",
        grade="bw", ga=0.95, kb="zoom_out", kb_amount=0.08, vig=0.50, grain=0.30, lb=0.08, bloom=0.10, glow=False,
        trans=[("blur", "left"), ("fade", "left"), ("dip", "left")], trans_first=("fade", "left"),
        trans_last=("dip", "left"), trans_dur=1.1, trans_sfx="", title_tr="fade", frame_tr="fade",
        title_dur=3.6, pause_before=0.6, pause_after=0.6,
        narasi_font="Cardo-Bold.ttf", intro_style="elegant_white", quote="italic-quote", emphasis="underline",
        typing_sound=False, intro_quote=["italic-quote"],
    ),
    "neon_sains": dict(
        img_style="futuristic sci-fi look, dark background with cyan neon glow, clean high-tech details",
        label="Neon sains / teknologi",
        desc="Dingin kebiruan, bloom dan glow, judul berdenyut, font mono, transisi cepat.",
        ai_hint="sains/teknologi: faktual, futuristik, istilah teknis dijelaskan sederhana",
        style="neon_cyan", effect="glow_pulse", font="AnonymousPro-Bold.ttf", hl="neon_cyan",
        grade="cold", ga=0.65, kb="zoom_in", kb_amount=0.08, vig=0.22, grain=0.0, lb=0.0, bloom=0.30, glow=True,
        trans=[("wipe", "right"), ("zoom", "left"), ("cover", "up"), ("flash", "left")], trans_first=("fade", "left"),
        trans_last=("dip", "left"), trans_dur=0.5, trans_sfx="", title_tr="fade", frame_tr="wipe",
        title_dur=2.6, pause_before=0.2, pause_after=0.2,
        narasi_font="AnonymousPro-Bold.ttf", intro_style="neon_cyan", quote="left-border", emphasis="bg-highlight",
        typing_sound=True, intro_quote=["left-border"],
    ),
    "siluet_wayang": dict(
        img_style=("shadow puppet silhouette art, solid flat black figures and objects with no inner detail and no faces, "
                   "backlit against a glowing warm amber-to-orange sky, cut-paper wayang kulit look, high contrast, simple shapes"),
        label="Siluet / wayang bayangan",
        desc=("Figur hitam pekat di depan layar bercahaya hangat (grade siluet), pan pelan, judul memudar, grain tipis. "
              "Paling bagus dengan gambar/video kontras: subjek gelap, langit terang. Pakai tombol prompt gambar agar gambarnya ikut bergaya siluet."),
        ai_hint="dongeng siluet / wayang bayangan: puitis, simbolik, tokoh digambarkan lewat gerak dan bentuk, suasana senja yang tenang",
        style="gold_luxury", effect="fade", font="CrimsonText-Bold.ttf", hl="gold_on_black",
        grade="silhouette", ga=1.0, kb="pan_left", kb_amount=0.06, vig=0.30, grain=0.15, lb=0.0, bloom=0.12, glow=False,
        trans=[("slide", "left"), ("wipe", "right"), ("slide", "right")], trans_first=("fade", "left"),
        trans_last=("dip", "left"), trans_dur=0.8, trans_sfx="", title_tr="fade", frame_tr="fade",
        title_dur=3.0, pause_before=0.3, pause_after=0.4,
        narasi_font="CrimsonText-Bold.ttf", intro_style="gold_luxury", quote="left-border", emphasis="underline",
        typing_sound=False, intro_quote=["left-border"],
    ),
}


def list_presets():
    """Ringkasan untuk UI: [{id, label, desc}]."""
    return [{"id": k, "label": v["label"], "desc": v["desc"]} for k, v in PRESETS.items()]


def get(preset_id):
    """Preset valid atau None (id kosong / 'auto' / tidak dikenal = tanpa preset)."""
    return PRESETS.get(str(preset_id or "").strip().lower())


def image_style(preset_id):
    """Gaya visual (bahasa Inggris) untuk prompt gambar/video sebuah preset; kosong bila tanpa preset."""
    p = get(preset_id)
    return p.get("img_style", "") if p else ""


def ai_hint(preset_id):
    p = get(preset_id)
    return p["ai_hint"] if p else ""


def _pick_font(name, cat):
    return style_ai._has_font(name, cat) or style_ai._has_font("Poppins-Bold.ttf", cat)


def _trans(p, i, n):
    if i == 0:
        return p["trans_first"]
    if n > 1 and i == n - 1:
        return p["trans_last"]
    return p["trans"][(i - 1) % len(p["trans"])]


def scene_style(preset_id, i, n, cat):
    """Field gaya satu scene (urutan ke-i dari n) dari preset. Nilai divalidasi terhadap katalog; {} bila preset tak dikenal."""
    p = get(preset_id)
    if not p:
        return {}
    tr, direction = _trans(p, i, n)
    dur = 0.0 if tr == "none" else p["trans_dur"]
    prof = dict(grade=p["grade"], ga=p["ga"], kb=p["kb"], grain=p["grain"], lb=p["lb"], bloom=p["bloom"], vig=p["vig"])
    fx = style_ai._profile_effects(prof, i)           # pan_left/pan_right bergantian antar scene
    fx["kb_amount"] = p["kb_amount"]
    fx["glow"] = bool(p["glow"])
    sc = {
        "title_font": _pick_font(p["font"], cat),
        "title_style": p["style"],
        "title_effect": p["effect"],
        "title_duration": p["title_dur"],
        "title_pause_before": p["pause_before"],
        "title_pause_after": p["pause_after"],
        "transition_in": tr,
        "transition_dir": direction,
        "transition_duration": dur,
        "transition_sfx": style_ai._canon_sfx(p["trans_sfx"], cat) if p["trans_sfx"] else "",
        "title_transition": p["title_tr"],
        "title_transition_duration": 0.5,
        "frame_transition": p["frame_tr"],
        "frame_transition_duration": 0.3,
        "effects": style_ai.norm_effects(fx),
    }
    return sc


def video_settings(preset_id, cat):
    """Pengaturan tingkat video dari preset (font narasi/intro, highlight, kutipan, penekanan, suara ketik, cinematic intro)."""
    p = get(preset_id)
    if not p:
        return {}
    prof = dict(grade=p["grade"], ga=p["ga"], kb=p["kb"], grain=p["grain"], lb=p["lb"], bloom=p["bloom"], vig=p["vig"])
    fx = style_ai._profile_effects(prof, 0)
    fx["kb_amount"] = p["kb_amount"]
    fx["glow"] = bool(p["glow"])
    return {
        "narasi_font": _pick_font(p["narasi_font"], cat),
        "intro_font": _pick_font(p["font"], cat),
        "intro_style": p["intro_style"],
        "highlight_style": p["hl"],
        "quote_style": p["quote"],
        "emphasis_style": p["emphasis"],
        "typing_sound": bool(p["typing_sound"]),
        "intro_quote": [x for x in style_ai.INTRO_QUOTE_PARTS if x in p["intro_quote"]],
        "intro_effects": style_ai.norm_effects(fx),
    }


def apply_to_story(story, preset_id, cat):
    """Timpa gaya semua scene + blok settings dengan preset (untuk draft AI). Teks/judul/bg tidak disentuh."""
    p = get(preset_id)
    if not p:
        return story
    scenes = [s for s in (story.get("scenes") or []) if isinstance(s, dict)]
    n = len(scenes)
    for i, sc in enumerate(scenes):
        sc.update(scene_style(preset_id, i, n, cat))
    st = story.get("settings") if isinstance(story.get("settings"), dict) else {}
    story["settings"] = {**st, **video_settings(preset_id, cat)}
    return story
