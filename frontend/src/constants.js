export const CINE_KB_OPTS = [
  ["none", "Tanpa"],
  ["zoom_in", "Zoom In pelan"],
  ["zoom_out", "Zoom Out pelan"],
  ["pan_left", "Pan ke kiri"],
  ["pan_right", "Pan ke kanan"],
];

export const CINE_GRADE_OPTS = [
  ["none", "Tanpa"],
  ["warm", "Warm (hangat)"],
  ["cold", "Cold (dingin)"],
  ["teal_orange", "Teal & Orange"],
  ["sepia", "Sepia"],
  ["bw", "Hitam putih"],
  ["vintage", "Vintage (pudar)"],
  ["silhouette", "Siluet / wayang (figur hitam, layar bercahaya)"],
];

export const CINE_DEFAULT = {
  kenburns: "none", kb_amount: 0.12,
  grade: "none", grade_amount: 0.8,
  grain: 0, letterbox: 0, bloom: 0,
  vignette: 0, glow: false,
};

export const CINE_PRESET = {
  kenburns: "zoom_in", kb_amount: 0.10,
  grade: "teal_orange", grade_amount: 0.7,
  grain: 0.25, letterbox: 0.08, bloom: 0.25,
};

export const AMBIENCE_MAX = 2;
export const AMBIENCE_VOLUME_DEFAULT = 0.12;

export const EMPTY_SCENE = {
  bg: "", text: "",
  title: "", title_image: "", title_font: "", title_effect: "", title_style: "", title_pos: "top", title_size: "auto",
  open_mode: "", open_quote: "",
  title_duration: 3, title_pause_before: 0, title_pause_after: 0,
  bgm: "",
  ambience: [],
  tone: "",
  transition_in: "fade", transition_dir: "left", transition_duration: 0.6, transition_sfx: "",
  title_transition: "none", title_transition_duration: 0.5, title_transition_sfx: "",
  anim: "karaoke", text_pos: "bottom-center", area_effect: "auto",
  effects: { ...CINE_DEFAULT },
  bg_fps: 8, bg_frame_mode: "fps",
  frame_transition: "fade", frame_transition_duration: 0.3, frame_sfx: "",
  entities: [],
};

export const TRANSITION_OPTIONS = [
  ["fade", "Fade"], ["slide", "Slide (dorong)"], ["cover", "Cover (tutup)"],
  ["wipe", "Wipe / Swipe"], ["zoom", "Zoom"], ["blur", "Blur"],
  ["flash", "Flash putih"], ["dip", "Dip ke hitam"], ["circle", "Circle"], ["none", "Tanpa transisi"],
];

// Kata kunci besar (narasi_display = keypop): "auto" = AI memilih gaya, warna & kemiringan tiap kata kunci
export const KEYPOP_STYLE_OPTIONS = [
  ["auto", "Otomatis (AI memilih)"],
  ["plain", "Polos tebal"],
  ["board", "Papan teks miring"],
  ["stamp", "Stempel"],
  ["sticker", "Stiker"],
  ["ribbon", "Pita"],
  ["marker", "Stabilo"],
  ["neon", "Neon"],
];
export const KEYPOP_STYLE_IDS = KEYPOP_STYLE_OPTIONS.map(([id]) => id);

export const BG_MIX_OPTIONS = [
  ["off", "Tidak (gambar/video penuh)"],
  ["card", "Kartu foto di papan 2D"],
  ["backdrop", "Gambar/video jadi latar papan"],
  ["collage", "Kolase objek (obj_scene)"],
];
export const BG_SOURCE_OPTIONS = [
  ["file", "Gambar/video (aset)"],
  ["2d", "2D otomatis dari cerita"],
];
export const BOARD_THEME_OPTIONS = [
  ["", "Otomatis dari cerita"],
  ["chalk", "Papan tulis hijau"], ["paper", "Kertas kotak-kotak"], ["slide", "Slide bersih"], ["dark", "Gelap"],
  ["whiteboard", "Papan putih (spidol)"], ["blueprint", "Cetak biru (blueprint)"], ["sticky", "Mading (kertas tempel)"],
  ["comic", "Komik (panel)"], ["notebook", "Buku catatan (bergaris)"], ["modern", "Modern (datar)"], ["soft", "Modern halus (lembut)"],
];

export const SCRIPT_FORMAT_FALLBACK = [
  {
    "id": "film",
    "label": "Film pendek (adegan visual)",
    "desc": "Naskah untuk mode film: tiap kalimat satu adegan yang terlihat, dialog bernama, satu tempat per scene.",
    "style": "plain",
    "film": "good",
    "film_note": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan."
  },
  {
    "id": "cerita",
    "label": "Cerita (naratif)",
    "desc": "Narasi orang ketiga dengan tokoh, konflik, dan penutup: orientasi, komplikasi, resolusi.",
    "style": "rich",
    "film": "good",
    "film_note": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan."
  },
  {
    "id": "storyteller",
    "label": "Story teller (pendongeng)",
    "desc": "Narator hangat bercerita langsung ke penonton, dengan jeda dramatis dan ajakan membayangkan.",
    "style": "rich",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "drama",
    "label": "Drama (naskah dialog)",
    "desc": "Hanya dialog antar tokoh bertanda [Nama]. Lokasi dan suasana ada di judul scene, tanpa narasi.",
    "style": "dialog",
    "film": "good",
    "film_note": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan."
  },
  {
    "id": "podcast",
    "label": "Podcast / obrolan 2 orang",
    "desc": "Dua pembicara [A] dan [B] ngobrol santai: sapaan, pembahasan, tanggapan, penutup.",
    "style": "dialog",
    "film": "ok",
    "film_note": "Bisa untuk mode film dengan syarat: gambar harus menampilkan isinya (obrolan, atau langkah yang diperagakan)."
  },
  {
    "id": "wawancara",
    "label": "Wawancara",
    "desc": "[Host] mewawancarai [Tamu] dengan pertanyaan yang menggali dan jawaban berisi cerita.",
    "style": "dialog",
    "film": "ok",
    "film_note": "Bisa untuk mode film dengan syarat: gambar harus menampilkan isinya (obrolan, atau langkah yang diperagakan)."
  },
  {
    "id": "edukasi",
    "label": "Edukasi (menjelaskan)",
    "desc": "Menjelaskan topik dengan alur bebas sesuai naskah: contoh nyata dan inti pelajaran.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "tutorial",
    "label": "Tutorial / cara melakukan",
    "desc": "Panduan langkah demi langkah: kebutuhan, urutan langkah, tips, kesalahan umum, hasil akhir.",
    "style": "plain",
    "film": "ok",
    "film_note": "Bisa untuk mode film dengan syarat: gambar harus menampilkan isinya (obrolan, atau langkah yang diperagakan)."
  },
  {
    "id": "explainer",
    "label": "Explainer (jelaskan konsep)",
    "desc": "Penjelasan ringkas: pertanyaan pemantik, kenapa penting, inti dengan analogi, contoh, salah kaprah.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "vlog",
    "label": "Vlog (bercerita ala vlogger)",
    "desc": "Orang pertama, santai, bicara ke kamera: sapaan, kejadian hari ini, reaksi spontan, penutup.",
    "style": "plain",
    "film": "good",
    "film_note": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan."
  },
  {
    "id": "berita",
    "label": "Berita (reportase)",
    "desc": "Gaya presenter berita: kepala berita 5W1H, kronologi, keterangan narasumber, penutup.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "dokumenter",
    "label": "Dokumenter",
    "desc": "Narator tenang dan berwibawa: pengamatan, fakta, suasana, tanpa menyapa penonton.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "motivasi",
    "label": "Motivasi / pidato inspiratif",
    "desc": "Menyapa 'kamu', retoris, pengulangan berirama, kisah singkat, ajakan bertindak.",
    "style": "rich",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "horor",
    "label": "Horor / misteri",
    "desc": "Ketegangan perlahan, detail indera, kalimat pendek di puncak, akhir yang mengganggu.",
    "style": "rich",
    "film": "good",
    "film_note": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan."
  },
  {
    "id": "review",
    "label": "Review / ulasan",
    "desc": "Kesan pertama, fitur utama, kelebihan, kekurangan, cocok untuk siapa, vonis akhir.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "komedi",
    "label": "Komedi / stand-up",
    "desc": "Humor observasional: setup dan punchline, plesetan, callback, tanpa menyerang kelompok.",
    "style": "plain",
    "film": "ok",
    "film_note": "Bisa untuk mode film dengan syarat: gambar harus menampilkan isinya (obrolan, atau langkah yang diperagakan)."
  },
  {
    "id": "promosi",
    "label": "Iklan / promosi",
    "desc": "Hook masalah, solusi, manfaat, bukti sosial, penawaran, ajakan bertindak (jujur).",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "bandingkan",
    "label": "Bandingkan produk (A vs B)",
    "desc": "Adu dua produk: kenalan keduanya, dibandingkan per kriteria (satu kriteria per scene), vonis cocok untuk siapa.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "fakta",
    "label": "Fakta unik / daftar",
    "desc": "Daftar fakta atau hitung mundur: satu fakta mengejutkan per scene dengan angka dan 'jadi kenapa'.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  },
  {
    "id": "dongeng",
    "label": "Dongeng anak",
    "desc": "Kata sederhana, pengulangan, tokoh hewan atau ajaib, bunyi lucu, pesan moral lembut.",
    "style": "rich",
    "film": "good",
    "film_note": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan."
  },
  {
    "id": "sejarah",
    "label": "Kisah sejarah",
    "desc": "Kronologis dengan tokoh, tanggal, sebab-akibat, dan makna bagi masa kini.",
    "style": "plain",
    "film": "poor",
    "film_note": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif."
  }
];

export const BOARD_TEXT_ANIM_OPTIONS = [
  ["", "Otomatis (typewriter + kursor)"],
  ["type", "Typewriter (ketik huruf + kursor)"], ["word", "Kata demi kata"], ["fade", "Fade (memudar)"],
  ["slide", "Naik + memudar"], ["pop", "Naik memantul"], ["none", "Langsung tampil"],
];
export const BOARD_COUNTER_OPTIONS = [
  ["", "Otomatis (hidup)"], ["on", "Hidup: angka berhitung naik"], ["off", "Mati: angka langsung tampil"],
];

export const BOARD_ENTER_OPTIONS = [
  ["", "Otomatis (bawaan tiap kartu)"], ["pop", "Membesar memantul"], ["flip", "Kartu berputar"],
  ["fold", "Kartu membuka (engsel kiri)"], ["blur", "Dari buram ke fokus"], ["none", "Langsung tampil"],
];
// Kolase objek (bg_mix = collage): nilai sama dengan storyvid/collage.py
export const COLLAGE_DEFAULT = { enter: "", motion: "", bg: "paper", color: "#f4efe4", image: "", text: "on" };
export const COLLAGE_ENTER_OPTIONS = [
  ["", "Otomatis (AI / bawaan)"], ["pop", "Membesar memantul"], ["fade", "Memudar masuk"], ["drop", "Jatuh memantul"],
  ["slide_left", "Geser dari kiri"], ["slide_right", "Geser dari kanan"], ["slide_up", "Geser dari bawah"], ["slide_down", "Geser dari atas"],
  ["flip", "Kartu berputar"], ["fold", "Kartu membuka"], ["blur", "Dari buram ke fokus"], ["none", "Langsung tampil"],
];
export const COLLAGE_MOTION_OPTIONS = [
  ["", "Otomatis (bergantian)"], ["still", "Diam"], ["float", "Melayang"], ["wobble", "Goyang"], ["pulse", "Denyut"],
];
export const COLLAGE_BG_OPTIONS = [
  ["paper", "Kertas (ikut tema)"], ["color", "Warna polos"], ["image", "Gambar (bg_scene_<n> / bg scene)"],
];
export const COLLAGE_SIZE_OPTIONS = [
  ["", "Sedang (otomatis)"], ["small", "Kecil"], ["medium", "Sedang"], ["large", "Besar"],
];
export const COLLAGE_EXIT_OPTIONS = [
  ["sentence", "Hilang di akhir kalimat"], ["scene", "Bertahan sampai scene selesai"],
];
export const COLLAGE_POS_OPTIONS = [
  ["", "Otomatis"],
  ["left-top", "Kiri atas"], ["center-top", "Tengah atas"], ["right-top", "Kanan atas"],
  ["left-middle", "Kiri tengah"], ["center-middle", "Tengah"], ["right-middle", "Kanan tengah"],
  ["left-bottom", "Kiri bawah"], ["center-bottom", "Tengah bawah"], ["right-bottom", "Kanan bawah"],
];

export const BOARD_POST_OPTIONS = [
  ["", "Mati: papan bersih"], ["film", "Film (vignette + grain hangat)"], ["cinema", "Sinema (biru-teal)"],
  ["vintage", "Vintage (sepia + grain)"], ["warm", "Hangat lembut"], ["soft", "Vignette halus"],
  ["musafir", "Musafir Waktu (vignette gelap + grain lembut)"],
];

export const BOARD_SLIDE_OPTIONS = [
  ["", "Mati: semua elemen di satu papan"], ["on", "Hidup: slide bergantian + efek panah"],
];

export const BOARD_FRAME_OPTIONS = [
  ["", "Otomatis dari cerita"], ["off", "Tanpa wadah"], ["phone", "Ponsel"], ["tablet", "Tablet"], ["window", "Jendela aplikasi"], ["card", "Kartu"],
];

export const BOARD_STEPS_OPTIONS = [
  ["", "Otomatis dari cerita"], ["on", "Selalu tampilkan"], ["off", "Sembunyikan"],
];

export const INTRO_QUOTE_OPTIONS = [
  ["bg-shade", "BG shade"],
  ["left-border", "Left border"],
  ["italic-quote", "Italic quote"],
];

export const AREA_EFFECT_OPTIONS = [
  ["auto", "Otomatis (AI memilih efek per kalimat)"],
  ["zoom", "Zoom penuh layar saja"],
  ["none", "Tidak ada"],
];
export const AREA_EFFECT_LIST = "zoom, goyang, riak air, cahaya berdenyut, uap, hujan, salju, kerlip, api, asap, kabut, "
  + "daun gugur, kelopak, gelembung, kilat, bara, debu, konfeti, berkibar, getar, glitch, kilau, lampu berkedip, sorotan";
export const TEXT_POS_GRID = [
  ["top-left", "↖", "Atas kiri"], ["top-center", "↑", "Atas tengah"], ["top-right", "↗", "Atas kanan"],
  ["middle-left", "←", "Tengah kiri"], ["middle-center", "•", "Tengah"], ["middle-right", "→", "Tengah kanan"],
  ["bottom-left", "↙", "Bawah kiri"], ["bottom-center", "↓", "Bawah tengah"], ["bottom-right", "↘", "Bawah kanan"],
];

export const BG_MODE_OPTIONS = [
  ["fps", "Berdasarkan waktu (FPS)"],
  ["sentence", "Berdasarkan kalimat"],
  ["lipsync", "Lipsync (ikut suara)"],
];

export const INTRO_ANIM_OPTIONS = [
  ["typewriter", "Typewriter (ketik huruf, suara mesin ketik)"], ["word", "Kata demi kata (pop)"],
  ["fade", "Fade (memudar)"], ["slide_up", "Slide naik"], ["zoom", "Zoom masuk"], ["blur_in", "Blur ke fokus"],
];
export const INTRO_BG_OPTIONS = [
  ["", "Polos (bawaan)"], ["bubble", "Bubble chat"], ["splash", "Percikan air"],
  ["torn", "Kertas sobek"], ["sticky", "Sticky note"], ["brush", "Sapuan kuas"],
  ["comic", "Ledakan komik"], ["glass", "Kaca buram"], ["fire", "Api (bergerak)"], ["blood", "Darah (bergerak)"],
];
export const HOOK_MODE_OPTIONS = [["off", "Mati"], ["auto", "Otomatis (kalimat terbaik dari cerita)"], ["text", "Tulis sendiri"]];
export const OPEN_MODE_OPTIONS = [["title", "Banner judul (bawaan)"], ["quote", "Kartu quote besar"], ["chip", "Label judul kecil di pojok (tanpa kartu)"]];
export const RECAP_MODE_OPTIONS = [["off", "Mati"], ["auto", "Otomatis (satu poin per scene)"], ["text", "Tulis sendiri"]];
export const CONCEPT_OPTIONS = [["off", "Bawaan (tanpa konsep)"], ["masalah_solusi", "Masalah lalu solusi (label MASALAH / SOLUSI per scene)"]];
export const TITLE_SIZE_OPTIONS = [["auto", "Otomatis (sesuai jumlah karakter)"], ["small", "Kecil"], ["medium", "Sedang"], ["large", "Besar"], ["xlarge", "Sangat besar"]];
export const TITLE_POS_OPTIONS = [["top", "Atas tengah"], ["center", "Tengah"], ["bottom", "Bawah"]];

export const SCENE_STYLE_GROUPS = {
  judul: ["title_font", "title_effect", "title_style", "title_pos", "title_size", "title_duration", "title_pause_before", "title_pause_after", "open_mode"],
  transisi: ["transition_in", "transition_dir", "transition_duration", "transition_sfx"],
  judul_konten: ["title_transition", "title_transition_duration", "title_transition_sfx"],
  teks: ["text_pos"],
  area: ["area_effect"],
  animasi: ["bg_frame_mode", "bg_fps", "frame_transition", "frame_transition_duration", "frame_sfx"],
  cinematic: ["effects"],
  voiceover: ["narration", "film_auto", "clip_xfade", "film_duration"],
};
const STYLE_KEYS = Object.entries(SCENE_STYLE_GROUPS).filter(([g]) => g !== "voiceover").flatMap(([, keys]) => keys);

export const pickSceneStyle = (scene) => {
  const out = {};
  STYLE_KEYS.forEach((k) => { out[k] = k === "effects" ? { ...(scene.effects || {}) } : scene[k]; });
  return out;
};

export function normalizeScene(s) {
  const src = s && typeof s === "object" ? s : {};
  const base = { ...EMPTY_SCENE, ...src };
  if (!base.transition_in) base.transition_in = EMPTY_SCENE.transition_in;
  if (!base.transition_dir) base.transition_dir = EMPTY_SCENE.transition_dir;
  if (!(Number(base.transition_duration) > 0)) base.transition_duration = EMPTY_SCENE.transition_duration;
  if (!src.bg_frame_mode && src.bg_lipsync) base.bg_frame_mode = "lipsync";
  base.ambience = Array.isArray(src.ambience) ? src.ambience.filter((x) => x && typeof x === "object" && x.name).slice(0, AMBIENCE_MAX) : [];
  base.effects = { ...CINE_DEFAULT, ...(src.effects && typeof src.effects === "object" ? src.effects : {}) };
  return base;
}

export const TITLE_EFFECT_FALLBACK = [
  "none", "fade", "slide_up", "zoom", "blur_in", "typewriter", "glow_pulse",
];

export const TITLE_EFFECT_LABEL = {
  none: "Tanpa efek",
  fade: "Fade",
  slide_up: "Slide Up",
  zoom: "Zoom",
  blur_in: "Blur In",
  typewriter: "Typewriter",
  glow_pulse: "Glow Pulse",
};

export const GEN_SUBTABS = [
  { key: "cerita", icon: "📖", label: "Cerita" },
  { key: "scene", icon: "🎬", label: "Scene" },
  { key: "prompt", icon: "✍️", label: "Prompt" },
  { key: "tampilan", icon: "🎨", label: "Tampilan" },
  { key: "audio", icon: "🔊", label: "Audio" },
];

export const baseName = (f) =>
  f.replace(/\.[^/.]+$/, "")
    .replace(/[^\w-]+/g, "_")
    .replace(/^_+|_+$/g, "") || "gambar";

const _ASSET_EXT = /\.(png|jpe?g|webp|mp4|mov|mkv|webm|mp3|wav|ogg|m4a|flac)$/i;
const _assetKey = (x) => String(x || "").replace(_ASSET_EXT, "").toLowerCase();
export function canonAsset(value, options = [], prefix = "") {
  const v = String(value || "").trim();
  if (!v) return null;
  if (options.includes(v)) return v;
  const k = _assetKey(v);
  const hit = options.find((o) => _assetKey(o) === k) || (prefix && options.find((o) => _assetKey(o) === prefix.toLowerCase() + k));
  return hit || null;
}

// Stiker hidup (emoji, ikon vektor, maskot): nilai sama dengan storyvid/stickers.py (normalize_opts)
export const STICKER_DEFAULT = {
  mode: "off", kinds: ["emoji", "icon"], density: "mid", enter: "", motion: "", style: "sticker",
  mascot: { on: false, variant: "man", pos: "right", size: "medium", skin: "light", talk: true },
};
export const STICKER_MODE_OPTIONS = [
  ["off", "Mati"], ["auto", "Otomatis (dari isi narasi)"], ["manual", "Manual (hanya yang ditulis di JSON scene)"],
];
export const STICKER_DENSITY_OPTIONS = [["low", "Sedikit"], ["mid", "Sedang"], ["high", "Banyak"]];
export const STICKER_STYLE_OPTIONS = [["sticker", "Stiker (tepi putih + bayangan)"], ["flat", "Datar (tanpa tepi)"]];
export const STICKER_ENTER_OPTIONS = [
  ["", "Otomatis (AI / bawaan)"], ["pop", "Membesar memantul"], ["bounce", "Memantul"], ["fade", "Memudar masuk"],
  ["slide_left", "Geser dari kiri"], ["slide_right", "Geser dari kanan"], ["slide_up", "Geser dari bawah"],
  ["slide_down", "Geser dari atas"], ["spin", "Berputar"], ["zoom", "Zoom"], ["draw", "Digambar (ikon)"],
];
export const STICKER_MOTION_OPTIONS = [
  ["", "Otomatis (bergantian)"], ["still", "Diam"], ["float", "Melayang"], ["bounce", "Memantul"], ["wobble", "Goyang"],
  ["pulse", "Denyut"], ["swing", "Berayun"], ["spin", "Berputar"], ["heartbeat", "Detak jantung"],
];
export const MASCOT_VARIANT_OPTIONS = [
  ["man", "Pria"], ["woman", "Wanita"], ["child", "Anak"], ["elder", "Lansia"], ["worker", "Pekerja"],
  ["farmer", "Petani"], ["merchant", "Pedagang"], ["doctor", "Dokter"], ["robot", "Robot"],
];
export const MASCOT_SKIN_OPTIONS = [["light", "Terang"], ["tan", "Sawo muda"], ["brown", "Cokelat"], ["dark", "Gelap"]];
export const MASCOT_SIZE_OPTIONS = [["small", "Kecil"], ["medium", "Sedang"], ["large", "Besar"]];

// Cerita 2D (bg2d_style = story | hybrid): nilai sama dengan storyvid/story2d.py dan storyvid/hybrid2d.py
export const BG2D_STYLE_OPTIONS = [["board", "Papan presentasi (explainer)"], ["story", "Cerita (siluet)"], ["hybrid", "Hybrid (presentasi + cerita)"]];
// dim = seberapa redup adegan cerita di belakang papan (hanya mode hybrid; 0 - 0,85)
export const STORY_DEFAULT = { genre: "horror", setting: "", time: "", intensity: "mid", camera: "on", look: "silhouette", planner: "ai", dim: 0.4 };
export const STORY_GENRE_OPTIONS = [["horror", "Horor"], ["noir", "Detektif noir"], ["fairy", "Dongeng / fabel"], ["fantasy", "Petualangan / fantasi"], ["education", "Edukasi"]];
export const STORY_SETTING_OPTIONS = [["", "Otomatis dari cerita"], ["forest", "Hutan"], ["house", "Rumah tua"], ["graveyard", "Kuburan"], ["corridor", "Lorong"], ["bedroom", "Kamar"], ["road", "Jalan sepi"], ["village", "Desa"], ["cave", "Gua"]];
export const STORY_TIME_OPTIONS = [["", "Otomatis dari cerita"], ["night", "Malam"], ["dusk", "Senja"], ["blood_moon", "Bulan merah"], ["storm", "Badai / hujan"]];
export const STORY_INTENSITY_OPTIONS = [["low", "Pelan"], ["mid", "Sedang"], ["high", "Mencekam"]];
// daftar lokasi / waktu menurut genre (sama dengan story2d.GENRE_SETTINGS / GENRE_TIMES)
export const STORY_SETTING_BY_GENRE = {
  horror: STORY_SETTING_OPTIONS,
  noir: [["", "Otomatis dari cerita"], ["street", "Jalan kota"], ["alley", "Gang sempit"], ["office", "Kantor detektif"], ["rooftop", "Atap gedung"]],
  fairy: [["", "Otomatis dari cerita"], ["tale_forest", "Hutan dongeng"], ["castle", "Istana"], ["kampung", "Kampung"], ["meadow", "Padang rumput"]],
  fantasy: [["", "Otomatis dari cerita"], ["mountain", "Pegunungan"], ["magic_forest", "Hutan ajaib"], ["glow_cave", "Gua bercahaya"], ["ruins", "Reruntuhan kuno"]],
  education: [["", "Otomatis dari cerita"], ["classroom", "Ruang kelas (papan tulis, jendela)"], ["library", "Perpustakaan (rak buku)"], ["lab", "Laboratorium (meja, tabung)"], ["campus", "Kampus (gedung, pohon)"], ["house", "Rumah"], ["office", "Kantor"], ["street", "Kota / jalan"], ["village", "Desa"], ["forest", "Hutan"], ["meadow", "Padang / taman"], ["mountain", "Gunung"]],
};
export const STORY_TIME_BY_GENRE = {
  horror: STORY_TIME_OPTIONS,
  noir: [["", "Otomatis dari cerita"], ["night", "Malam"], ["dusk", "Senja"], ["storm", "Hujan"]],
  fairy: [["", "Otomatis dari cerita"], ["day", "Siang"], ["dawn", "Pagi"], ["dusk", "Senja"], ["night", "Malam berbulan"]],
  fantasy: [["", "Otomatis dari cerita"], ["day", "Siang"], ["dawn", "Fajar"], ["dusk", "Senja"], ["night", "Malam bercahaya"]],
  education: [["", "Otomatis dari cerita"], ["day", "Siang"], ["dawn", "Pagi"], ["dusk", "Sore"], ["night", "Malam"]],
};
