"""Cerita 2D bergaya siluet (genre pertama: horor). Latar 2D "cerita" = pilihan selain papan presentasi.

Seluruh adegan digambar dengan kode (Pillow, numpy tidak wajib): langit + bulan, lapisan siluet (hutan, rumah, kuburan, lorong,
kamar, jalan, desa, gua), kabut yang bergeser, karakter siluet yang bergerak (anak, pria, wanita, sosok tinggi, hantu), properti
(jendela menyala, lentera, pintu berderit, nisan, gagak, mata di kegelapan, tangan merayap, lilin, kelelawar), dan efek horor
(kilat, lampu berkedip, guncangan, glitch, padam, merah darah, detak jantung, zoom kaget, hujan) yang dipicu kalimat / kata.

Spesifikasi di scene["scene2d"]:
  {"style": "story", "genre": "horror", "setting": "forest", "time": "night", "intensity": "mid",
   "characters": [{"id": "anak", "kind": "child", "x": "left", "to": 0.45, "facing": "right", "size": "medium", "enter": 0,
                   "exit": null, "enter_fx": "fade", "acts": [{"sentence": 0, "pose": "walk"}, {"sentence": 2, "pose": "cover"}]},
                  {"id": "sosok", "kind": "tall", "x": "right", "enter": 1, "approach": true}],
   "props": [{"kind": "door", "sentence": 1, "x": 0.3}, {"kind": "eyes", "sentence": 2}],
   "fx": [{"kind": "flash", "sentence": 1, "word": "petir"}, {"kind": "blood", "sentence": 3}]}
Semua field selain style boleh kosong. StoryBoard memakai antarmuka yang sama dengan board2d.Board2D / collage.CollageBoard
(frame, title_frame, fit_title_timeline, anim_areas), jadi renderer tidak perlu cabang khusus selain memilih kelas."""
import math
import random
import re

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from . import bggen, fx_cv, scene2d, story2d_papua as papua, tokoh
from .collage import _canon, _clamp, _find_word

GENRES = ("horror", "noir", "fairy", "fantasy", "education")
SETTINGS = ("forest", "house", "graveyard", "corridor", "bedroom", "road", "village", "cave",
            "alley", "office", "street", "rooftop",
            "tale_forest", "castle", "kampung", "meadow",
            "mountain", "magic_forest", "glow_cave", "ruins", "cliff",
            "classroom", "library", "lab", "campus", "parliament", "assembly")
TIMES = ("night", "dusk", "blood_moon", "storm", "dawn", "day")
KINDS = ("child", "man", "woman", "tall", "ghost", "detective", "femme", "thug",
         "king", "princess", "farmer", "kancil", "tiger", "turtle",
         "wizard", "knight", "elf", "dragon", "wolf", "official")
POSES = ("stand", "walk", "run", "crouch", "reach", "point", "cover", "tremble", "smoke", "lean", "cheer", "bow", "cast", "howl")
PROPS = ("window", "lantern", "door", "tombstone", "crow", "eyes", "hand", "candle", "bat",
         "streetlamp", "neon", "blinds", "smoke", "car", "bird", "flower", "chest",
         "crystal", "torch", "sword", "portal", "mushroom")
SETTINGS += papua.SETTINGS
KINDS += papua.KINDS
PROPS += papua.PROPS
ANIMALS = ("kancil", "tiger", "turtle", "dragon", "wolf")          # tokoh berkaki empat: digambar _animal(), bukan _figure() manusia
# daftar per genre (UI, prompt AI, kata kunci); validasi spesifikasi memakai gabungan di atas
GENRE_SETTINGS = {"horror": ("forest", "house", "graveyard", "corridor", "bedroom", "road", "village", "cave", "cliff"),
                  "noir": ("street", "alley", "office", "rooftop"),
                  "fairy": ("tale_forest", "castle", "kampung", "meadow"),
                  "fantasy": ("mountain", "magic_forest", "glow_cave", "ruins", "cliff"),
                  "education": ("meadow", "house", "bedroom", "office", "corridor", "street", "alley", "road", "rooftop", "village", "kampung",
                                "forest", "mountain", "cave", "cliff", "castle", "ruins", "graveyard", "classroom", "library", "lab", "campus", "parliament", "assembly")}
GENRE_TIMES = {"horror": ("night", "dusk", "blood_moon", "storm"), "noir": ("night", "dusk", "storm"),
               "fairy": ("day", "dawn", "dusk", "night"), "fantasy": ("day", "dawn", "dusk", "night"),
               "education": ("day", "dawn", "dusk", "night")}
GENRE_KINDS = {"horror": ("child", "man", "woman", "tall", "ghost", "wolf"), "noir": ("detective", "femme", "thug", "man", "woman"),
               "fairy": ("king", "princess", "farmer", "child", "man", "woman", "kancil", "tiger", "turtle", "wolf"),
               "fantasy": ("wizard", "knight", "elf", "dragon", "man", "woman", "child", "wolf"),
               "education": ("man", "woman", "child", "official", "farmer", "kancil", "tiger", "turtle", "wolf")}
GENRE_PROPS = {"horror": ("window", "lantern", "door", "tombstone", "crow", "eyes", "hand", "candle", "bat"),
               "noir": ("streetlamp", "neon", "blinds", "smoke", "car", "window", "door"),
               "fairy": ("lantern", "candle", "bird", "flower", "chest", "window"),
               "fantasy": ("crystal", "torch", "sword", "portal", "mushroom", "chest", "bird"),
               "education": ("window", "door", "flower", "bird", "car", "streetlamp", "lantern", "candle")}
GENRE_POSES = {"horror": ("stand", "walk", "run", "crouch", "reach", "point", "cover", "tremble", "howl"),
               "noir": ("stand", "walk", "run", "point", "smoke", "lean", "reach"),
               "fairy": ("stand", "walk", "run", "point", "reach", "cheer", "bow", "howl"),
               "fantasy": ("stand", "walk", "run", "point", "reach", "cast", "cheer", "howl"),
               "education": ("stand", "walk", "run", "crouch", "point", "reach", "cheer", "bow")}
DEFAULT_SETTING = {"horror": "forest", "noir": "street", "fairy": "tale_forest", "fantasy": "magic_forest", "education": "meadow"}
DEFAULT_TIME = {"horror": "night", "noir": "night", "fairy": "dusk", "fantasy": "dusk", "education": "day"}
FX = ("flash", "flicker", "shake", "glitch", "blackout", "blood", "heartbeat", "zoom", "rain", "fog", "fireflies", "sparkle")
GENRE_FX = {"horror": FX[:10], "noir": FX[:10], "fairy": ("fireflies", "sparkle", "rain", "fog"),
            "fantasy": ("fireflies", "sparkle", "fog", "rain", "flash"), "education": ("sparkle",)}
FX += papua.FX
for _tbl, _add in ((GENRE_SETTINGS, papua.SETTINGS), (GENRE_KINDS, papua.KINDS), (GENRE_PROPS, papua.PROPS), (GENRE_FX, papua.FX + ("rain",))):
    _tbl["education"] = _tbl["education"] + _add
_FILTERED_GENRES = ("fairy", "fantasy", "education")     # genre baru: tokoh / properti / efek di luar daftar genre dibuang (horor & noir tetap longgar seperti semula)
ENTERS = ("fade", "walk", "pop", "rise")
PLACES = ("held", "worn", "on", "beside", "ground", "high")   # relasi properti custom: dipegang / dipakai tokoh / di atas benda lain / di samping tokoh / di tanah / tinggi (melayang, tergantung)
SLOTS = ("head", "eyes", "torso", "feet", "back")              # bagian tubuh tempat benda `worn` menempel
_A_PLACE = {"pegang": "held", "dipegang": "held", "memegang": "held", "hand": "held", "tangan": "held", "samping": "beside", "dekat": "beside",
            "tanah": "ground", "lantai": "ground", "atas": "high", "udara": "high", "langit": "high", "sky": "high", "air": "high",
            "di_atas": "on", "diatas": "on", "atas_benda": "on", "on_top": "on", "meja": "on",
            "pakai": "worn", "dipakai": "worn", "memakai": "worn", "mengenakan": "worn", "dikenakan": "worn", "wear": "worn", "wearing": "worn"}
_A_SLOT = {"kepala": "head", "topi": "head", "mata": "eyes", "wajah": "eyes", "badan": "torso", "dada": "torso", "kaki": "feet",
           "punggung": "back", "belakang": "back"}
MAX_CUSTOM = 8                                                   # objek custom (digambar AI) per scene, di luar MAX_PROPS properti bawaan
SIZES = ("small", "medium", "large")
INTENSITIES = ("low", "mid", "high")
FACINGS = ("left", "right")
MAX_CHARS, MAX_PROPS, MAX_FX = 4, 10, 10
LOOKS = ("silhouette", "shadow", "color", "modern", "stickman")      # silhouette = otomatis menurut genre, shadow = paksa siluet
COLOR_GENRES = ("fairy", "fantasy", "education")         # pilihan "berwarna" hanya untuk genre ini; horor & noir selalu siluet
ALWAYS_COLOR = ("education",)                            # genre edukasi selalu berwarna (tokoh jelas, bukan siluet)
_COLOR_NAMES = {"merah": (196, 54, 60), "red": (196, 54, 60), "biru": (58, 106, 196), "blue": (58, 106, 196),
                "hijau": (60, 144, 88), "green": (60, 144, 88), "kuning": (232, 188, 54), "yellow": (232, 188, 54),
                "oranye": (226, 130, 48), "orange": (226, 130, 48), "ungu": (126, 78, 186), "purple": (126, 78, 186),
                "merah muda": (226, 120, 164), "pink": (226, 120, 164), "putih": (236, 232, 222), "white": (236, 232, 222),
                "hitam": (34, 30, 38), "black": (34, 30, 38), "cokelat": (122, 82, 52), "coklat": (122, 82, 52), "brown": (122, 82, 52),
                "toska": (48, 164, 168), "teal": (48, 164, 168), "abu": (130, 134, 146), "gray": (130, 134, 146), "grey": (130, 134, 146)}
_OUTFIT = {"official": (34, 48, 86), "king": (160, 38, 62), "princess": (216, 96, 152), "farmer": (178, 140, 72), "child": (72, 132, 204),
           "man": (62, 102, 152), "woman": (154, 72, 122), "wizard": (88, 62, 166), "knight": (124, 136, 156), "elf": (52, 146, 94),
           "kancil": (178, 126, 74), "tiger": (224, 136, 42), "turtle": (82, 130, 86), "dragon": (140, 62, 152), "wolf": (118, 122, 136)}
_HAIR = {"woman": (66, 40, 28), "princess": (224, 172, 72), "elf": (232, 216, 152), "king": (226, 226, 232), "wizard": (226, 226, 232),
         "man": (50, 34, 28), "child": (50, 34, 28), "farmer": (50, 34, 28), "knight": (50, 34, 28)}
_SKINS = ((238, 196, 156), (212, 160, 118), (160, 110, 76))


def _parse_color(v):
    """'merah' / '#c83c3c' / [200, 60, 60] -> (r, g, b) atau None."""
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        try:
            return tuple(int(_clamp(float(x), 0, 255)) for x in v[:3])
        except (TypeError, ValueError):
            return None
    s = str(v or "").strip().lower()
    if not s:
        return None
    m = re.fullmatch(r"#?([0-9a-f]{6})", s)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return _COLOR_NAMES.get(s)

_A_SETTING = {"gang": "alley", "kantor": "office", "kota": "street", "atap": "rooftop", "hutan": "forest", "rumah": "house", "kuburan": "graveyard", "makam": "graveyard", "lorong": "corridor",
              "koridor": "corridor", "kamar": "bedroom", "jalan": "road", "desa": "village", "kampung": "village", "gua": "cave",
              "goa": "cave", "hutan_dongeng": "tale_forest", "hutan_ajaib": "tale_forest", "istana": "castle", "kastil": "castle", "kerajaan": "castle",
              "kampung_dongeng": "kampung", "sawah": "kampung", "padang": "meadow", "padang_rumput": "meadow", "ladang": "meadow", "bukit": "meadow",
              "gunung": "mountain", "pegunungan": "mountain", "puncak": "mountain", "tebing": "cliff", "tebing_berbatu": "cliff", "jurang": "cliff",
              "bukit_berbatu": "cliff", "hutan_sihir": "magic_forest",
              "gua_bercahaya": "glow_cave", "gua_kristal": "glow_cave", "gua_ajaib": "glow_cave", "reruntuhan": "ruins", "candi": "ruins",
              "kuil": "ruins", "puing": "ruins",
              "kelas": "classroom", "ruang_kelas": "classroom", "sekolah": "classroom", "perpustakaan": "library",
              "laboratorium": "lab", "lab": "lab", "kampus": "campus", "halaman_sekolah": "campus", "lapangan": "campus", "parlemen": "parliament", "gedung_parlemen": "parliament", "ruang_sidang": "assembly", "sidang": "assembly"}
_A_TIME = {"malam": "night", "senja": "dusk", "bulan_merah": "blood_moon", "badai": "storm", "hujan": "storm",
           "pagi": "dawn", "fajar": "dawn", "siang": "day", "sore": "dusk"}
_A_KIND = {"detektif": "detective", "penyelidik": "detective", "preman": "thug", "penjahat": "thug", "wanita_misterius": "femme", "anak": "child", "bocah": "child", "pria": "man", "laki": "man", "lelaki": "man", "wanita": "woman", "perempuan": "woman",
           "ibu": "woman", "sosok": "tall", "sosok_tinggi": "tall", "hantu": "ghost", "arwah": "ghost", "setan": "ghost",
           "raja": "king", "sultan": "king", "putri": "princess", "tuan_putri": "princess", "ratu": "princess", "petani": "farmer",
           "harimau": "tiger", "macan": "tiger", "kura": "turtle", "kura_kura": "turtle", "serigala": "wolf", "srigala": "wolf",
           "penyihir": "wizard", "tukang_sihir": "wizard", "ahli_sihir": "wizard", "ksatria": "knight", "kesatria": "knight",
           "prajurit": "knight", "peri": "elf", "naga": "dragon",
           "guru": "man", "dosen": "man", "profesor": "man", "mahasiswa": "man", "murid": "child", "siswa": "child", "pelajar": "child"}
_A_POSE = {"merokok": "smoke", "bersandar": "lean", "diam": "stand", "berdiri": "stand", "jalan": "walk", "berjalan": "walk", "lari": "run", "berlari": "run",
           "jongkok": "crouch", "meraih": "reach", "menunjuk": "point", "tutup_wajah": "cover", "gemetar": "tremble",
           "bersorak": "cheer", "gembira": "cheer", "menari": "cheer", "membungkuk": "bow", "hormat": "bow",
           "merapal": "cast", "bersihir": "cast", "mantra": "cast", "menyihir": "cast",
           "melolong": "howl", "lolong": "howl", "meraung": "howl", "menyalak": "howl",
           "menjelaskan": "point", "mengajar": "point", "menerangkan": "point"}
_A_PROP = {"lampu_jalan": "streetlamp", "tiang_lampu": "streetlamp", "neon": "neon", "tirai": "blinds", "kerai": "blinds",
          "rokok": "smoke", "asap": "smoke", "mobil": "car", "jendela": "window", "lentera": "lantern", "pintu": "door", "nisan": "tombstone", "gagak": "crow", "mata": "eyes",
           "tangan": "hand", "lilin": "candle", "kelelawar": "bat", "burung": "bird", "bunga": "flower", "peti": "chest", "peti_harta": "chest", "harta": "chest",
          "kristal": "crystal", "permata": "crystal", "obor": "torch", "pedang": "sword", "gerbang_ajaib": "portal",
          "gerbang_sihir": "portal", "jamur": "mushroom"}
_A_FX = {"kilat": "flash", "petir": "flash", "kedip": "flicker", "guncang": "shake", "gangguan": "glitch", "padam": "blackout",
         "gelap": "blackout", "darah": "blood", "jantung": "heartbeat", "kaget": "zoom", "hujan": "rain", "kabut": "fog",
         "kunang": "fireflies", "kunang_kunang": "fireflies", "sihir": "sparkle", "ajaib": "sparkle", "bintang": "sparkle",
         "ide": "sparkle", "paham": "sparkle", "aha": "sparkle"}
_A_ENTER = {"muncul": "fade", "jalan": "walk", "langsung": "pop", "naik": "rise"}
_A_SIZE = {"kecil": "small", "sedang": "medium", "besar": "large", "s": "small", "m": "medium", "l": "large"}
_A_INT = {"rendah": "low", "sedang": "mid", "tinggi": "high"}
_A_FACE = {"kiri": "left", "kanan": "right"}
_XS = {"left": 0.26, "center": 0.5, "right": 0.74, "kiri": 0.26, "tengah": 0.5, "kanan": 0.74}

# palet menurut waktu: langit atas/bawah, siluet jauh/dekat, bulan, cahaya, kabut
PAL = {
    "night": dict(sky=((5, 8, 20), (24, 36, 62)), far=(9, 14, 26), near=(3, 4, 7), ground=(5, 7, 11), moon=(214, 224, 240),
                  glow=(120, 150, 205), fog=(72, 92, 124), stars=True),
    "dusk": dict(sky=((22, 10, 34), (112, 48, 50)), far=(30, 14, 28), near=(6, 3, 8), ground=(10, 5, 10), moon=(250, 196, 150),
                 glow=(214, 118, 84), fog=(130, 76, 84), stars=False),
    "blood_moon": dict(sky=((16, 2, 5), (78, 10, 14)), far=(24, 4, 7), near=(6, 1, 2), ground=(10, 2, 4), moon=(206, 32, 32),
                       glow=(200, 34, 34), fog=(116, 30, 30), stars=True),
    "storm": dict(sky=((8, 10, 16), (38, 44, 58)), far=(13, 15, 21), near=(4, 5, 8), ground=(6, 8, 11), moon=(150, 160, 176),
                  glow=(110, 126, 152), fog=(84, 96, 114), stars=False),
}
PAL_NOIR = {
    "night": dict(sky=((4, 6, 12), (26, 32, 44)), far=(12, 15, 22), near=(3, 4, 6), ground=(7, 8, 11), moon=(206, 214, 226),
                  glow=(140, 160, 190), fog=(66, 74, 88), stars=False),
    "dusk": dict(sky=((16, 12, 24), (120, 70, 60)), far=(24, 16, 22), near=(5, 4, 6), ground=(9, 7, 9), moon=(240, 190, 150),
                 glow=(220, 140, 100), fog=(110, 80, 80), stars=False),
    "storm": dict(sky=((6, 8, 12), (30, 36, 46)), far=(10, 12, 18), near=(3, 4, 6), ground=(6, 7, 10), moon=(140, 150, 165),
                  glow=(110, 125, 150), fog=(70, 80, 95), stars=False),
}
PAL_FAIRY = {       # palet hangat bergaya kertas / wayang; body = warna siluet tokoh (cokelat gelap, bukan hitam murni)
    "day": dict(sky=((118, 186, 228), (252, 232, 186)), far=(84, 140, 112), near=(36, 82, 64), ground=(62, 108, 78), moon=(255, 238, 160),
                glow=(255, 226, 150), fog=(238, 240, 228), stars=False, sun=True, body=(34, 24, 28)),
    "dawn": dict(sky=((122, 108, 176), (255, 204, 154)), far=(128, 98, 136), near=(56, 42, 76), ground=(76, 58, 90), moon=(255, 230, 176),
                 glow=(255, 192, 132), fog=(252, 216, 200), stars=False, sun=True, body=(38, 24, 36)),
    "dusk": dict(sky=((64, 36, 94), (252, 146, 84)), far=(104, 56, 88), near=(38, 22, 52), ground=(50, 30, 62), moon=(255, 218, 156),
                 glow=(255, 164, 94), fog=(220, 146, 134), stars=False, sun=False, body=(24, 14, 28)),
    "night": dict(sky=((12, 16, 46), (58, 64, 124)), far=(30, 38, 88), near=(10, 14, 36), ground=(18, 24, 52), moon=(252, 246, 208),
                  glow=(172, 192, 255), fog=(96, 112, 174), stars=True, sun=False, body=(8, 10, 24)),
}
PAL_FANTASY = {     # palet jenuh: langit biru-ungu, siluet gunung kebiruan, cahaya sihir toska / merah muda
    "day": dict(sky=((70, 130, 226), (206, 236, 255)), far=(98, 118, 196), near=(30, 54, 92), ground=(44, 96, 98), moon=(255, 250, 222),
                glow=(255, 240, 190), fog=(228, 238, 255), stars=False, sun=True, body=(22, 24, 46)),
    "dawn": dict(sky=((92, 74, 172), (255, 176, 170)), far=(124, 88, 164), near=(46, 40, 94), ground=(66, 62, 112), moon=(255, 228, 204),
                 glow=(255, 190, 166), fog=(250, 208, 216), stars=False, sun=True, body=(30, 22, 54)),
    "dusk": dict(sky=((38, 22, 104), (255, 118, 142)), far=(88, 48, 132), near=(26, 18, 72), ground=(36, 26, 88), moon=(255, 208, 192),
                 glow=(255, 150, 176), fog=(222, 132, 184), stars=False, sun=False, body=(16, 10, 42)),
    "night": dict(sky=((6, 10, 42), (42, 58, 132)), far=(22, 38, 96), near=(6, 14, 46), ground=(10, 30, 64), moon=(222, 246, 255),
                  glow=(120, 232, 232), fog=(70, 132, 194), stars=True, sun=False, body=(4, 8, 26)),
}
PAL_EDU = {         # edukasi: far = dinding / gedung, near = kayu / perabot, ground = lantai / halaman, sky = langit atau kaca jendela
    "day": dict(sky=((126, 196, 238), (232, 246, 255)), far=(244, 236, 214), near=(150, 104, 66), ground=(204, 164, 118), moon=(255, 244, 190),
                glow=(255, 240, 200), fog=(240, 244, 250), stars=False, sun=True, body=(40, 52, 86)),
    "dawn": dict(sky=((150, 140, 206), (255, 214, 168)), far=(248, 226, 204), near=(144, 98, 66), ground=(204, 160, 120), moon=(255, 236, 190),
                 glow=(255, 214, 160), fog=(252, 228, 214), stars=False, sun=True, body=(44, 46, 84)),
    "dusk": dict(sky=((92, 66, 132), (255, 170, 108)), far=(236, 206, 184), near=(124, 84, 60), ground=(186, 140, 108), moon=(255, 226, 172),
                 glow=(255, 190, 120), fog=(236, 176, 150), stars=False, sun=False, body=(36, 30, 62)),
    "night": dict(sky=((16, 22, 62), (64, 76, 138)), far=(88, 98, 150), near=(78, 56, 62), ground=(104, 96, 124), moon=(252, 246, 214),
                  glow=(255, 214, 140), fog=(120, 136, 190), stars=True, sun=False, body=(14, 16, 40)),
}
PALS = {"horror": PAL, "noir": PAL_NOIR, "fairy": PAL_FAIRY, "fantasy": PAL_FANTASY, "education": PAL_EDU}
VIGNETTE = {"horror": 0.88, "noir": 0.88, "fairy": 0.42, "fantasy": 0.50, "education": 0.30}
GROUND_Y = {"alley": 0.64, "office": 0.66, "street": 0.62, "rooftop": 0.64, "forest": 0.62, "house": 0.62, "graveyard": 0.62, "corridor": 0.66, "bedroom": 0.64, "road": 0.62, "village": 0.62, "cave": 0.64,
            "tale_forest": 0.64, "castle": 0.66, "kampung": 0.64, "meadow": 0.66,
            "mountain": 0.66, "magic_forest": 0.64, "glow_cave": 0.66, "ruins": 0.64, "cliff": 0.66,
            "parliament": 0.66, "assembly": 0.68, "classroom": 0.68, "library": 0.68, "lab": 0.68, "campus": 0.66}
FOG_AMOUNT = {"alley": 0.35, "office": 0.0, "street": 0.25, "rooftop": 0.30, "forest": 0.55, "house": 0.45, "graveyard": 0.70, "corridor": 0.14, "bedroom": 0.0, "road": 0.50, "village": 0.40, "cave": 0.32,
              "tale_forest": 0.24, "castle": 0.12, "kampung": 0.20, "meadow": 0.12,
              "mountain": 0.26, "magic_forest": 0.30, "glow_cave": 0.20, "ruins": 0.22, "cliff": 0.42,
              "classroom": 0.0, "library": 0.0, "lab": 0.0, "campus": 0.04, "parliament": 0.0, "assembly": 0.0}
INDOOR = ("corridor", "bedroom", "cave", "office", "glow_cave", "classroom", "library", "lab", "assembly")
HAZE = {"alley": 0.45, "office": 0.0, "street": 0.50, "rooftop": 0.45, "forest": 0.60, "house": 0.55, "graveyard": 0.65, "road": 0.55, "village": 0.55, "cave": 0.28, "corridor": 0.0, "bedroom": 0.0,
        "tale_forest": 0.20, "castle": 0.14, "kampung": 0.18, "meadow": 0.10,
        "mountain": 0.22, "magic_forest": 0.22, "glow_cave": 0.15, "ruins": 0.18, "cliff": 0.30,
        "classroom": 0.0, "library": 0.0, "lab": 0.0, "campus": 0.06, "parliament": 0.04, "assembly": 0.0}
GROUND_Y.update(papua.GROUND)
FOG_AMOUNT.update({k: 0.0 for k in papua.SETTINGS})
HAZE.update({k: 0.0 for k in papua.SETTINGS})
INDOOR += papua.INDOOR
CHAR_H = {"small": 0.26, "medium": 0.33, "large": 0.42}      # tinggi dewasa (pecahan tinggi layar)
FX_DUR = {"flash": 1.2, "flicker": 2.6, "shake": 0.8, "glitch": 0.55, "blackout": 1.3, "blood": None, "heartbeat": 4.0, "zoom": 1.8,
          "rain": None, "fog": None, "fireflies": None, "sparkle": 2.8,
          "asap": None, "bara": None, "notif": None}
ENTER_T = 1.3
EXIT_T = 0.6
FADE_IN = 0.7


_BEHIND_PROPS = ("eyes", "door", "tombstone", "window", "streetlamp", "neon", "car", "chest", "flower", "portal", "crystal", "custom", "barikade")      # digambar sebelum tokoh; sisanya di depan
# jangkar bawaan objek custom bila AI tidak memberinya (pecahan kotak luar gambar)
_ANCHOR_DEFAULT = {"base": (0.5, 1.0), "grip": (0.5, 0.7), "fit": (0.5, 0.5), "top": (0.0, 1.0, 0.0)}
_FIT_DEFAULT = {"head": (0.5, 0.9), "eyes": (0.5, 0.5), "torso": (0.5, 0.3), "back": (0.5, 0.35), "feet": (0.5, 0.85)}      # titik benda `worn` yang ditempel ke tubuh
_WORN_REL = {"torso": 0.40, "back": 0.30}                       # tinggi bawaan (pecahan tinggi tubuh) benda yang dipakai di badan / punggung


# ================================================================ alat gambar
class _SD:
    """Kanvas gambar supersample: koordinat logis dikali S, hasil diperkecil sekali (tepi halus)."""

    def __init__(self, w, h, S=2, mode="RGBA"):
        self.S, self.size = S, (max(1, int(w)), max(1, int(h)))
        self.im = Image.new(mode, (self.size[0] * S, self.size[1] * S), (0, 0, 0, 0) if mode == "RGBA" else 0)
        self.d = ImageDraw.Draw(self.im)
        self.cut = []           # kanvas "L" lain yang dihapus di area yang sama (mode berwarna: lapisan kulit / celana tertutup gambar berikutnya)
        self.tags = {}          # nama -> kanvas "L" tambahan (mis. "hair"); poly(..., tag=) menggambar juga ke sana

    def _p(self, pts):
        return [(x * self.S, y * self.S) for x, y in pts]

    def poly(self, pts, fill, tag=None):
        self.d.polygon(self._p(pts), fill=fill)
        for c in self.cut:
            c.poly(pts, 0)
        if tag in self.tags:
            self.tags[tag].poly(pts, 255)

    def rect(self, x0, y0, x1, y1, fill):
        S = self.S
        self.d.rectangle([x0 * S, y0 * S, x1 * S, y1 * S], fill=fill)
        for c in self.cut:
            c.rect(x0, y0, x1, y1, 0)

    def ell(self, x0, y0, x1, y1, fill):
        S = self.S
        self.d.ellipse([x0 * S, y0 * S, x1 * S, y1 * S], fill=fill)
        for c in self.cut:
            c.ell(x0, y0, x1, y1, 0)

    def dot(self, x, y, r, fill):
        self.ell(x - r, y - r, x + r, y + r, fill)

    def line(self, pts, fill, width):
        w = max(1.0, float(width))
        self.d.line(self._p(pts), fill=fill, width=int(w * self.S), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.dot(x, y, w / 2.0, fill)
        for c in self.cut:
            c.line(pts, 0, width)

    def out(self):
        return self.im.resize(self.size, Image.LANCZOS) if self.S != 1 else self.im


def _alpha(spr, a):
    if a >= 0.996:
        return spr
    s = spr.copy()
    s.putalpha(s.getchannel("A").point(lambda v: int(v * a)))
    return s


def _paste(img, spr, cx, cy, alpha=1.0):
    if alpha <= 0.004 or spr is None:
        return
    spr = _alpha(spr, alpha)
    img.paste(spr, (int(round(cx - spr.width / 2.0)), int(round(cy - spr.height / 2.0))), spr)


_GLOW = {}


def _glow(rad, color, a=0.6):
    """Bola cahaya lembut (RGBA) berjari-jari rad."""
    rad = max(4, int(rad))
    key = (rad, tuple(color), round(a, 2))
    if key not in _GLOW:
        g = Image.radial_gradient("L").resize((rad * 2, rad * 2), Image.BILINEAR)
        al = g.point(lambda v: int(a * 255 * (1.0 - v / 255.0) ** 2.2))
        spr = Image.new("RGBA", (rad * 2, rad * 2), tuple(color) + (255,))
        spr.putalpha(al)
        _GLOW[key] = spr
    return _GLOW[key]


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vivid(c, sat=1.3, bri=1.0):
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)
    r, g, b = colorsys.hsv_to_rgb(h, min(1.0, s * sat), min(1.0, v * bri))
    return (int(r * 255), int(g * 255), int(b * 255))


def _color_pal(pal, tm):
    """Palet mode warna: lapisan pohon / tanah dibuat lebih terang dan jenuh agar tidak terbaca sebagai siluet gelap."""
    bn = {"day": 1.7, "dawn": 1.9, "dusk": 2.3, "night": 2.6}.get(tm, 2.0)
    p = dict(pal)
    p["far"] = _vivid(pal["far"], 1.25, 1.15)
    p["near"] = _vivid(pal["near"], 1.4, bn)
    p["ground"] = _vivid(pal["ground"], 1.35, bn * 0.9)
    return p


def _hash01(*vals):
    import zlib
    return random.Random(zlib.crc32(repr(vals).encode("utf-8"))).random()


# ================================================================ tubuh siluet
BODY = {
    "man": dict(H=1.0, head=0.062, sh=0.100, hip=0.052, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.052, neck=0.03),
    "woman": dict(H=0.94, head=0.060, sh=0.082, hip=0.060, arm=(0.16, 0.15), leg=(0.23, 0.23), w=0.044, neck=0.03),
    "child": dict(H=0.62, head=0.085, sh=0.075, hip=0.055, arm=(0.115, 0.105), leg=(0.15, 0.15), w=0.048, neck=0.015),
    "tall": dict(H=1.32, head=0.046, sh=0.060, hip=0.034, arm=(0.30, 0.30), leg=(0.34, 0.34), w=0.026, neck=0.04),
    "detective": dict(H=1.0, head=0.058, sh=0.105, hip=0.056, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.052, neck=0.03),
    "femme": dict(H=0.96, head=0.056, sh=0.078, hip=0.058, arm=(0.16, 0.15), leg=(0.24, 0.24), w=0.042, neck=0.03),
    "thug": dict(H=1.04, head=0.064, sh=0.135, hip=0.075, arm=(0.17, 0.16), leg=(0.26, 0.26), w=0.068, neck=0.035),
    "ghost": dict(H=1.0, head=0.07, sh=0.08, hip=0.08, arm=(0.15, 0.14), leg=(0.2, 0.2), w=0.04, neck=0.0),
    "king": dict(H=1.0, head=0.062, sh=0.112, hip=0.066, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.052, neck=0.03),
    "princess": dict(H=0.95, head=0.058, sh=0.078, hip=0.060, arm=(0.16, 0.15), leg=(0.23, 0.23), w=0.042, neck=0.03),
    "official": dict(H=1.0, head=0.061, sh=0.104, hip=0.052, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.053, neck=0.03),
    "farmer": dict(H=0.98, head=0.060, sh=0.095, hip=0.054, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.050, neck=0.03),
    "kancil": dict(H=0.46),       # hewan: H = tinggi punggung relatif manusia (tinggi tokoh dihitung dari ini)
    "tiger": dict(H=0.54),
    "wolf": dict(H=0.56),
    "turtle": dict(H=0.27),
    "dragon": dict(H=0.34),
    "wizard": dict(H=1.02, head=0.062, sh=0.105, hip=0.058, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.050, neck=0.03),
    "knight": dict(H=1.05, head=0.060, sh=0.125, hip=0.070, arm=(0.17, 0.16), leg=(0.26, 0.26), w=0.062, neck=0.025),
    "elf": dict(H=0.97, head=0.056, sh=0.080, hip=0.052, arm=(0.17, 0.16), leg=(0.25, 0.25), w=0.040, neck=0.032),
}


def _pose_params(pose, ph):
    s, c = math.sin(2 * math.pi * ph), math.cos(2 * math.pi * ph)
    P = dict(lean=0.0, dx=0.0, tw=1.0, armF=(6 + 3 * s, 8), armB=(-6 - 3 * s, 8), legF=(3, 0), legB=(-3, 0))
    if pose == "walk":
        P.update(lean=3, tw=0.6, armF=(-24 * s, 14), armB=(24 * s, 14),
                 legF=(28 * s, -22 * max(0, -s) - 4), legB=(-28 * s, -22 * max(0, s) - 4))
    elif pose == "run":
        P.update(lean=14, tw=0.6, armF=(-65 * s, 75), armB=(65 * s, 75),
                 legF=(55 * s, -(35 + 35 * max(0, -s))), legB=(-55 * s, -(35 + 35 * max(0, s))))
    elif pose == "crouch":
        P.update(lean=22, tw=0.8, armF=(35, 45), armB=(25, 40), legF=(70, -100), legB=(55, -95))
    elif pose == "reach":
        P.update(lean=6, armF=(100, 5), armB=(8, 10), legF=(10, 0), legB=(-8, 0))
    elif pose == "point":
        P.update(lean=2, armF=(88, 0), armB=(5, 8))
    elif pose == "cover":
        P.update(lean=8, armF=(40, 135), armB=(30, 140))
    elif pose == "smoke":
        P.update(lean=2, armF=(50, 125), armB=(8, 10), legF=(5, 0), legB=(-5, 0))
    elif pose == "lean":
        P.update(lean=-7, armF=(18, 62), armB=(-4, 12), legF=(4, 0), legB=(26, -26))
    elif pose == "tremble":
        P.update(lean=6, dx=0.008 * (1 if int(ph * 12) % 2 else -1), armF=(25, 70), armB=(18, 75))
    elif pose == "cheer":                       # kedua tangan terangkat, sedikit melompat-lompat kecil
        P.update(lean=-2, armF=(150 + 12 * s, 8), armB=(-150 - 12 * s, 8), legF=(4, 0), legB=(-4, 0))
    elif pose == "cast":                        # tangan depan terangkat merapal sihir, tangan belakang melayang
        P.update(lean=-4, armF=(128 + 6 * s, 6), armB=(-24 + 8 * c, 12), legF=(5, 0), legB=(-5, 0))
    elif pose == "bow":                         # membungkuk memberi hormat
        P.update(lean=30, tw=0.9, armF=(18, 20), armB=(10, 24), legF=(3, 0), legB=(-3, 0))
    return P


def _limb(p0, a1, a2, L1, L2):
    r1, r2 = math.radians(a1), math.radians(a1 + a2)
    k = (p0[0] + L1 * math.sin(r1), p0[1] - L1 * math.cos(r1))
    return [p0, k, (k[0] + L2 * math.sin(r2), k[1] - L2 * math.cos(r2))]


def _cr(pts, n=5):
    """Spline Catmull-Rom: titik kontrol -> poligon tertutup yang halus (badan hewan)."""
    out, m = [], len(pts)
    for i in range(m):
        p0, p1, p2, p3 = pts[(i - 1) % m], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        for k in range(n):
            t = k / float(n)
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return out


def _bez(p0, p1, p2, t):
    """Titik pada kurva Bezier kuadrat (leher melengkung)."""
    a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
    return (a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1])

BODY.update({k: BODY[papua.BASE_KIND[k]] for k in papua.KINDS})
_OUTFIT.update(papua.OUTFIT)


_FIG = {}


def _modern(kind, pose, ph, hpx, facing, look, talk=False):
    """Tokoh gaya flat modern: kepala besar, anggota badan membulat, wajah. Format hasil sama dengan _figure()."""
    outfit, skin, hair = look[:3]
    r = dict(look[4]) if len(look) > 4 else None             # resep tampilan per projek (tokoh.py)
    if r:
        outfit, skin, hair = tokoh.rgb(r["warna_atasan"]), tokoh.rgb(r["kulit"]), tokoh.rgb(r["warna_rambut"])
    B, S = BODY[kind], 3
    unit = hpx / B["H"]
    cw, chh = int(1.5 * hpx), int(1.6 * hpx)
    base_y = chh - int(0.05 * hpx)
    img = Image.new("RGBA", (cw * S, chh * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    X = lambda x: (cw / 2.0 + x * unit) * S        # noqa: E731
    Y = lambda y: (base_y - y * unit) * S          # noqa: E731
    dark = lambda c: tuple(int(v * 0.72) for v in c)      # noqa: E731

    def cap(pts, col, w):
        q = [(X(x), Y(y)) for x, y in pts]
        r = w * unit * S / 2.0
        d.line(q, fill=col, width=int(2 * r))
        for x, y in q:
            d.ellipse((x - r, y - r, x + r, y + r), fill=col)

    def ell(c, rx, ry, col):
        d.ellipse((X(c[0] - rx), Y(c[1] + ry), X(c[0] + rx), Y(c[1] - ry)), fill=col)

    P = _pose_params(pose, ph)
    hr = 0.105 if kind not in ("child", "eli") else 0.125
    l1, l2 = B["leg"][0] * 0.82, B["leg"][1] * 0.82
    lean = math.radians(P["lean"])
    u = (math.sin(lean), math.cos(lean))
    tl = max(0.2, B["H"] - l1 - l2 - 2 * hr - 0.015)
    hip = (P["dx"], l1 + l2)
    sh = (hip[0] + u[0] * tl, hip[1] + u[1] * tl)
    shw = B["sh"] * 0.82 * P["tw"]
    legs = [_limb((hip[0] + o, hip[1]), *P[k], l1, l2) for o, k in ((-0.032, "legB"), (0.032, "legF"))]
    arms = [_limb((sh[0] + o, sh[1] - 0.03), *P[k], *B["arm"]) for o, k in ((-shw * 0.8, "armB"), (shw * 0.8, "armF"))]
    dy = 0.03 - min(lg[2][1] for lg in legs)
    mv = lambda p: (p[0], p[1] + dy)               # noqa: E731
    hip, sh = mv(hip), mv(sh)
    legs, arms = [[mv(p) for p in g] for g in legs], [[mv(p) for p in g] for g in arms]
    head = (sh[0] + u[0] * (hr + 0.015), sh[1] + u[1] * (hr + 0.015))
    longhair = kind in ("woman", "princess", "femme", "elf")
    skirt = kind in ("woman", "princess", "femme", "king", "wizard", "mama")
    if r:
        longhair = r["rambut"] == "panjang" and r["kepala"] != "hijab"
        skirt = r["bawahan"] in ("rok", "rok_panjang") or r["atasan"] == "gamis"
    if longhair:
        cap([(head[0] - 0.025, head[1]), (head[0] - 0.045, head[1] - hr * 1.35)], hair, hr * 1.7)
    pants = skin if skirt else dark(outfit) if kind != "man" else (45, 55, 80)

    def limbs(i):
        cap(arms[i], dark(outfit) if i == 0 else outfit, 0.058)
        ell(arms[i][2], 0.028, 0.028, skin)

    if r:
        pants = skin if skirt or r["bawahan"] == "celana_pendek" else tokoh.rgb(r["warna_bawahan"])
    limbs(0)
    for i, lg in enumerate(legs):
        cap(lg, dark(pants) if i == 0 else pants, 0.068)
        if r and not skirt and r["bawahan"] == "celana_pendek":
            cap(lg[:2], tokoh.rgb(r["warna_bawahan"]), 0.078)
        cap([(lg[2][0], lg[2][1]), (lg[2][0] + 0.045, lg[2][1])], (38, 36, 46), 0.052)
    if skirt:
        hem = 0.07 if kind == "mama" else max(0.06, hip[1] - (0.19 if kind != "woman" else 0.13))
        skirt_col = (44, 52, 90) if kind == "mama" else outfit
        if r:
            long_ = r["bawahan"] == "rok_panjang" or r["atasan"] == "gamis"
            hem = 0.07 if long_ else max(0.06, hip[1] - 0.15)
            skirt_col = outfit if r["atasan"] == "gamis" else tokoh.rgb(r["warna_bawahan"])
        d.polygon([(X(a), Y(b)) for a, b in ((sh[0] - shw, sh[1] - 0.02), (sh[0] + shw, sh[1] - 0.02),
                                             (hip[0] + 0.14, hem), (hip[0] - 0.14, hem))], fill=skirt_col)
    cap([(sh[0], sh[1] - 0.045), (hip[0], hip[1] + 0.02)], outfit, max(0.12, shw * 2.1))
    cap([sh, head], dark(skin), 0.05)
    papua.decorate_back(d, X, Y, kind, head, hr, hair, outfit)
    if r:
        tokoh.back(d, X, Y, r, head, hr)
    ell(head, hr * 0.94, hr, skin)
    if not (r and (r["rambut"] == "botak" or r["kepala"] == "hijab")):
        d.chord((X(head[0] - hr * 1.02), Y(head[1] + hr * 1.12), X(head[0] + hr * 1.0), Y(head[1] - hr * 0.7)), 160, 335, fill=hair)
    ey = head[1] - hr * 0.08
    eyes_u = [(head[0] + hr * 0.12, ey), (head[0] + hr * 0.62, ey)]
    for e in eyes_u:
        ell(e, hr * 0.09, hr * 0.13, (35, 28, 34))
    ell((head[0] - hr * 0.05, ey - hr * 0.33), hr * 0.16, hr * 0.09, (236, 140, 130))
    if talk:
        ell((head[0] + hr * 0.4, ey - hr * 0.42), hr * 0.17, hr * 0.2, (120, 45, 55))
    else:
        d.arc((X(head[0] + hr * 0.15), Y(ey - hr * 0.22), X(head[0] + hr * 0.65), Y(ey - hr * 0.55)), 15, 165,
              fill=(120, 55, 55), width=max(2, int(hr * unit * S * 0.07)))
    top = head[1] + hr * 0.82
    if r:
        pass                                  # kepala diatur resep
    elif kind in ("king", "princess"):
        d.polygon([(X(head[0] + hr * a), Y(top + hr * b)) for a, b in ((-0.7, 0), (-0.7, 0.7), (-0.3, 0.35), (0, 0.85),
                                                                      (0.3, 0.35), (0.7, 0.7), (0.7, 0))], fill=(245, 190, 50))
    elif kind == "wizard":
        d.polygon([(X(head[0] - hr * 1.3), Y(top - hr * 0.15)), (X(head[0] - hr * 0.2), Y(top + hr * 1.5)),
                   (X(head[0] + hr * 1.3), Y(top - hr * 0.15))], fill=dark(outfit))
    elif kind in ("detective", "farmer", "femme"):
        ell((head[0], top - hr * 0.05), hr * 1.5, hr * 0.2, dark(outfit))
        ell((head[0], top + hr * 0.2), hr * 0.8, hr * 0.42, dark(outfit))
    papua.decorate_front(d, X, Y, kind, head, hr, ey, sh, hip, hair, unit, S)
    if r:
        tokoh.front(d, X, Y, r, head, hr, ey, sh, hip, unit, S)
    limbs(1)
    img = img.resize((cw, chh), Image.LANCZOS)
    pt = lambda p, r: (cw / 2.0 + p[0] * unit, base_y - p[1] * unit, r * unit)      # noqa: E731
    mid = ((sh[0] + hip[0]) / 2.0, (sh[1] + hip[1]) / 2.0)
    anch = {"head": pt(head, hr), "eyes": pt((head[0] + hr * 0.4, ey), hr), "torso": pt(mid, 2 * shw),
            "back": pt((mid[0] - shw, mid[1]), 1.6 * shw), "feet": pt((hip[0], 0.03), 0.12)}
    hands = [pt(a[2], 0)[:2] for a in (arms[1], arms[0])]
    eye_px = [pt(e, 0)[:2] for e in eyes_u]
    if facing == "left":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
        anch = {k: (cw - v[0], v[1], v[2]) for k, v in anch.items()}
        hands = [(cw - x, y) for x, y in hands]
        eye_px = [(cw - x, y) for x, y in eye_px]
    img.info["hands"] = hands
    img.info["pts"] = anch
    return img, base_y, eye_px


def _stickman(kind, pose, ph, hpx, facing, look, talk=False):
    """Stickman: garis gelap bertepi putih (terbaca di latar terang maupun gelap). Format hasil sama dengan _figure()."""
    accent, B, S = look[0], BODY[kind], 3
    unit = hpx / B["H"]
    cw, chh = int(1.5 * hpx), int(1.6 * hpx)
    base_y = chh - int(0.05 * hpx)
    img = Image.new("RGBA", (cw * S, chh * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P2 = lambda p: ((cw / 2.0 + p[0] * unit) * S, (base_y - p[1] * unit) * S)      # noqa: E731
    P = _pose_params(pose, ph)
    hr = 0.11 if kind != "child" else 0.13
    l1, l2 = B["leg"][0] * 0.85, B["leg"][1] * 0.85
    lean = math.radians(P["lean"])
    u = (math.sin(lean), math.cos(lean))
    tl = max(0.2, B["H"] - l1 - l2 - 2 * hr)
    hip = (P["dx"], l1 + l2)
    sh = (hip[0] + u[0] * tl, hip[1] + u[1] * tl)
    legs = [_limb(hip, *P[k], l1, l2) for k in ("legB", "legF")]
    arms = [_limb((sh[0], sh[1] - 0.04), *P[k], *B["arm"]) for k in ("armB", "armF")]
    dy = 0.03 - min(lg[2][1] for lg in legs)
    mv = lambda p: (p[0], p[1] + dy)       # noqa: E731
    hip, sh = mv(hip), mv(sh)
    legs, arms = [[mv(p) for p in g] for g in legs], [[mv(p) for p in g] for g in arms]
    head = (sh[0] + u[0] * hr, sh[1] + u[1] * hr)
    ink, white, lw = (28, 26, 34), (255, 255, 255), 0.032
    strokes = legs + arms + [[hip, sh]]
    for col, w in ((white, lw + 0.022), (ink, lw)):
        r = w * unit * S / 2.0
        for pts in strokes:
            q = [P2(p) for p in pts]
            d.line(q, fill=col, width=int(2 * r))
            for x, y in q:
                d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    if kind in ("woman", "princess", "femme", "elf"):          # rok kecil sebagai pembeda
        d.polygon([P2((hip[0], hip[1] + 0.10)), P2((hip[0] + 0.10, hip[1] - 0.07)), P2((hip[0] - 0.10, hip[1] - 0.07))], fill=accent)
    d.line([P2((sh[0] - 0.045, sh[1] - 0.01)), P2((sh[0] + 0.045, sh[1] - 0.01))], fill=accent, width=int(0.04 * unit * S))      # syal
    cx, cy = P2(head)
    R = hr * unit * S
    d.ellipse((cx - R * 1.1, cy - R * 1.1, cx + R * 1.1, cy + R * 1.1), fill=white)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=white, outline=ink, width=max(2, int(R * 0.16)))
    eyes_u = [(head[0] + hr * a, head[1] + hr * 0.05) for a in (0.1, 0.55)]
    for e in eyes_u:
        x, y = P2(e)
        d.ellipse((x - R * 0.08, y - R * 0.12, x + R * 0.08, y + R * 0.12), fill=ink)
    if talk:
        d.ellipse((cx + R * 0.2, cy + R * 0.18, cx + R * 0.54, cy + R * 0.58), fill=ink)
    else:
        d.arc((cx + R * 0.1, cy + R * 0.05, cx + R * 0.65, cy + R * 0.45), 15, 165, fill=ink, width=max(2, int(R * 0.08)))
    img = img.resize((cw, chh), Image.LANCZOS)
    pt = lambda p, r: (cw / 2.0 + p[0] * unit, base_y - p[1] * unit, r * unit)      # noqa: E731
    mid = ((sh[0] + hip[0]) / 2.0, (sh[1] + hip[1]) / 2.0)
    anch = {"head": pt(head, hr), "eyes": pt((head[0] + hr * 0.35, head[1]), hr), "torso": pt(mid, 0.14),
            "back": pt((mid[0] - 0.07, mid[1]), 0.12), "feet": pt((hip[0], 0.03), 0.12)}
    hands = [pt(a[2], 0)[:2] for a in (arms[1], arms[0])]
    eye_px = [pt(e, 0)[:2] for e in eyes_u]
    if facing == "left":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
        anch = {k: (cw - v[0], v[1], v[2]) for k, v in anch.items()}
        hands = [(cw - x, y) for x, y in hands]
        eye_px = [(cw - x, y) for x, y in eye_px]
    img.info["hands"] = hands
    img.info["pts"] = anch
    return img, base_y, eye_px


def _figure(kind, pose, ph, hpx, facing, eyes, rim_dir, glow, body_col=(6, 7, 10), look=None, talk=False):
    """Sprite RGBA siluet (kaki di dasar tengah, hadap kanan lalu dicerminkan). Di-cache per fase gerak.
    look = (baju, kulit, rambut) -> mode berwarna (hanya fairy / fantasy); None = siluet satu warna."""
    key = (kind, pose, int(ph * 12) % 12, hpx, facing, eyes, rim_dir, tuple(glow), tuple(body_col), look, talk)
    if key in _FIG:
        return _FIG[key]
    if kind in papua.KINDS:            # tokoh baru: berwarna selalu digambar gaya flat modern; siluet memakai bentuk dasarnya
        if look and not (len(look) == 4 and look[3] == "stickman"):
            _FIG[key] = _modern(kind, pose, ph, hpx, facing, look, talk)
            return _FIG[key]
        if not look:
            kind = papua.BASE_KIND[kind]
    if kind in ANIMALS:
        _FIG[key] = _animal(kind, pose, ph, hpx, facing, rim_dir, glow, look[0] if look else body_col)
        return _FIG[key]
    if look and len(look) >= 4:            # ("modern" di elemen ke-4, resep di ke-5)
        if kind != "ghost":
            _FIG[key] = (_stickman if look[3] == "stickman" else _modern)(kind, pose, ph, hpx, facing, look, talk)
            return _FIG[key]
        look = None
    B = BODY[kind]
    unit = hpx / B["H"]
    cw, chh = int(1.5 * hpx), int((1.8 if kind in ("wizard", "knight", "elf") else 1.4) * hpx)      # tokoh bertongkat / berpedang butuh ruang atas
    base_y = chh - int(0.05 * hpx)
    S = 2
    sd = _SD(cw, chh, S, "L")
    colored = look is not None and kind != "ghost"
    ld = hd = hm = None
    if colored:            # lapisan tambahan mode berwarna: celana (kaki), kulit, rambut
        ld, hd, hm = _SD(cw, chh, S, "L"), _SD(cw, chh, S, "L"), _SD(cw, chh, S, "L")
        sd.tags = {"hair": hm, "skin": hd}
    X = lambda x: cw / 2.0 + x * unit          # noqa: E731
    Y = lambda y: base_y - y * unit            # noqa: E731
    W255 = 255
    eye_pts = []
    hand_pts = []
    anch = {}
    if kind == "ghost":
        bob = 0.03 * math.sin(2 * math.pi * ph)
        top = B["H"] + 0.10 + bob
        hr = B["head"]
        sd.ell(X(-hr * 1.05), Y(top), X(hr * 1.05), Y(top - 2 * hr * 1.1), W255)
        pts = [(X(-0.075), Y(top - 1.6 * hr)), (X(0.075), Y(top - 1.6 * hr))]
        hem = 0.10 + bob
        n = 9
        for i in range(n + 1):
            xx = 0.19 - 0.38 * i / n
            pts.append((X(xx), Y(hem + 0.045 * math.sin(i * 1.9 + ph * 6.28) + (0.03 if i % 2 else 0))))
        sd.poly(pts, W255)
        sway = 0.04 * math.sin(2 * math.pi * ph + 1)
        for sgn in (-1, 1):                    # lengan menjuntai
            sd.line([(X(sgn * 0.09), Y(top - 0.19)), (X(sgn * (0.16 + sway)), Y(top - 0.42)), (X(sgn * (0.17 + sway)), Y(top - 0.56))],
                    W255, 0.045 * unit)
        eye_pts = [(X(-0.028), Y(top - hr * 1.05)), (X(0.028), Y(top - hr * 1.05))]
    else:
        P = _pose_params(pose, ph)
        l1, l2 = B["leg"]
        hip_y = l1 + l2
        hipc = (P["dx"], hip_y)
        lean = math.radians(P["lean"])
        u, v = (math.sin(lean), math.cos(lean)), (math.cos(lean), -math.sin(lean))
        tl = B["H"] - hip_y - B["neck"] - 2 * B["head"]
        shc = (hipc[0] + u[0] * tl, hipc[1] + u[1] * tl)
        head = (shc[0] + u[0] * (B["neck"] + B["head"]), shc[1] + u[1] * (B["neck"] + B["head"]))
        shw, hpw = B["sh"] * P["tw"], B["hip"] * P["tw"]
        ab = lambda base, off: (base[0] + v[0] * off, base[1] + v[1] * off)   # noqa: E731
        legs = [_limb(ab(hipc, hpw * 0.6), *P["legF"], l1, l2), _limb(ab(hipc, -hpw * 0.6), *P["legB"], l1, l2)]
        arms = [_limb(ab(shc, shw * 0.85), *P["armF"], *B["arm"]), _limb(ab(shc, -shw * 0.85), *P["armB"], *B["arm"])]
        shift = -min(lg[2][1] for lg in legs)
        sh_ = lambda p: (p[0], p[1] + shift)   # noqa: E731
        hipc, shc, head = sh_(hipc), sh_(shc), sh_(head)
        legs = [[sh_(p) for p in lg] for lg in legs]
        arms = [[sh_(p) for p in ar] for ar in arms]
        hand_pts = [(X(ar[2][0]), Y(ar[2][1])) for ar in arms]          # ujung lengan (tangan depan dulu): tempat benda dipegang
        lw = B["w"] * unit
        for lg in legs:
            sd.line([(X(p[0]), Y(p[1])) for p in lg], W255, lw)
            if colored:
                ld.line([(X(p[0]), Y(p[1])) for p in lg], 255, lw)
        if colored:
            sd.cut = [ld]
        for ar in arms:
            sd.line([(X(p[0]), Y(p[1])) for p in ar], W255, lw * 0.9)
            if colored:
                hd.dot(X(ar[2][0]), Y(ar[2][1]), lw * 0.9 * 0.62, 255)           # tangan = kulit
        loc = lambda b, a_, c_: (b[0] + v[0] * a_ + u[0] * c_, b[1] + v[1] * a_ + u[1] * c_)   # noqa: E731
        torso = [loc(shc, shw, 0), loc(shc, -shw, 0), loc(hipc, -hpw, 0), loc(hipc, hpw, 0)]
        sd.poly([(X(p[0]), Y(p[1])) for p in torso], W255)
        sd.line([(X(shc[0]), Y(shc[1])), (X(head[0]), Y(head[1]))], W255, 0.045 * unit)
        hr = B["head"]
        mid = ((shc[0] + hipc[0]) / 2.0, (shc[1] + hipc[1]) / 2.0)
        anch = {"head": (X(head[0]), Y(head[1]), hr * unit),                             # pusat kepala + jari-jari (px)
                "eyes": (X(head[0] + hr * 0.42), Y(head[1] + hr * 0.08), hr * unit),         # sedikit ke depan (arah hadap)
                "torso": (X(mid[0]), Y(mid[1]), 2.0 * shw * unit),                          # pusat badan + lebar bahu
                "back": (X(mid[0] - shw * 0.9), Y(shc[1] * 0.62 + hipc[1] * 0.38), 1.6 * shw * unit),
                "feet": (X(hipc[0]), Y(0.03), 2.0 * hpw * unit)}
        sd.ell(X(head[0] - hr * 0.96), Y(head[1] + hr * 1.08), X(head[0] + hr * 0.96), Y(head[1] - hr * 1.08), W255)
        if colored:
            hd.line([(X(shc[0]), Y(shc[1])), (X(head[0]), Y(head[1]))], 255, 0.045 * unit)          # leher + kepala = kulit
            hd.ell(X(head[0] - hr * 0.96), Y(head[1] + hr * 1.08), X(head[0] + hr * 0.96), Y(head[1] - hr * 1.08), 255)
            hm.ell(X(head[0] - hr * 0.96), Y(head[1] + hr * 1.08), X(head[0] + hr * 0.96), Y(head[1] - hr * 1.08), 255)
            hm.rect(X(head[0] - hr * 0.25), Y(head[1] + hr * 0.15), X(head[0] + hr * 1.2), Y(head[1] - hr * 1.3), 0)      # rambut: atas + belakang kepala
            hd.ell(X(head[0] - hr * 0.96), Y(head[1] + hr * 1.08), X(head[0] + hr * 0.96), Y(head[1] - hr * 1.08), 255)
            sd.cut = [ld, hd, hm]
        if kind == "woman":
            hem = max(0.02, hipc[1] - 0.14)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 0.9, 0), loc(shc, -shw * 0.9, 0),
                                                  (hipc[0] - 0.15, hem), (hipc[0] + 0.15, hem))], W255)
            hair = [loc(head, -0.075, 0.04), loc(head, 0.0, 0.085), loc(head, 0.06, 0.02), loc(head, 0.02, -0.10),
                    loc(head, -0.04, -0.24), loc(head, -0.13, -0.17)]
            sd.poly([(X(p[0]), Y(p[1])) for p in hair], W255, tag="hair")
        elif kind == "detective":
            hem = max(0.03, hipc[1] - 0.20)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 1.05, 0.01), loc(shc, -shw * 1.05, 0.01),
                                                  (hipc[0] - 0.14, hem), (hipc[0] + 0.14, hem))], W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 0.9, 0.0), loc(shc, 0.0, 0.07), loc(shc, -shw * 0.9, 0.0))], W255)
            hat_c = loc(head, 0.0, hr * 0.78)
            sd.ell(X(hat_c[0] - hr * 1.75), Y(hat_c[1] + hr * 0.22), X(hat_c[0] + hr * 1.75), Y(hat_c[1] - hr * 0.22), W255)
            sd.ell(X(hat_c[0] - hr * 0.95), Y(hat_c[1] + hr * 0.95), X(hat_c[0] + hr * 0.95), Y(hat_c[1] - hr * 0.2), W255)
        elif kind == "femme":
            hem = 0.07
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 0.95, 0), loc(shc, -shw * 0.95, 0), loc(hipc, -hpw * 1.5, -0.02),
                                                  (hipc[0] - 0.085, hem), (hipc[0] + 0.12, hem), loc(hipc, hpw * 1.5, -0.02))], W255)
            hair = [loc(head, -0.06, 0.05), loc(head, 0.04, 0.07), loc(head, 0.03, -0.08), loc(head, -0.02, -0.22), loc(head, -0.13, -0.12)]
            sd.poly([(X(p[0]), Y(p[1])) for p in hair], W255, tag="hair")
            hat_c = loc(head, 0.01, hr * 0.8)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(hat_c, -hr * 2.0, -0.01), loc(hat_c, -hr * 0.4, hr * 0.32), loc(hat_c, hr * 2.0, 0.0),
                                                  loc(hat_c, hr * 0.4, -hr * 0.28))], W255)
            sd.ell(X(hat_c[0] - hr * 0.8), Y(hat_c[1] + hr * 0.75), X(hat_c[0] + hr * 0.8), Y(hat_c[1] - hr * 0.15), W255)
        elif kind == "thug":
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 1.0, 0.01), loc(shc, -shw * 1.0, 0.01), loc(hipc, -hpw * 1.25, -0.06), loc(hipc, hpw * 1.25, -0.06))], W255)
            cap_c = loc(head, 0.0, hr * 0.7)
            sd.ell(X(cap_c[0] - hr * 1.0), Y(cap_c[1] + hr * 0.7), X(cap_c[0] + hr * 1.0), Y(cap_c[1] - hr * 0.25), W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(cap_c, hr * 0.2, 0.0), loc(cap_c, hr * 1.5, -hr * 0.1), loc(cap_c, hr * 0.2, -hr * 0.3))], W255)
        elif kind == "tall":
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw, 0), loc(shc, -shw, 0), loc(hipc, -hpw * 1.3, -0.08), loc(hipc, hpw * 1.3, -0.08))], W255)
        elif kind == "king":                   # jubah panjang melebar + mahkota bergerigi + jenggot
            hem = max(0.03, hipc[1] - 0.22)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 1.15, 0.01), loc(shc, -shw * 1.15, 0.01),
                                                  (hipc[0] - 0.19, hem), (hipc[0] + 0.19, hem))], W255)
            crown = loc(head, 0.0, hr * 1.0)
            pts = [loc(crown, -hr * 0.95, 0.0), loc(crown, -hr * 0.95, hr * 0.9), loc(crown, -hr * 0.5, hr * 0.45), loc(crown, 0.0, hr * 1.1),
                   loc(crown, hr * 0.5, hr * 0.45), loc(crown, hr * 0.95, hr * 0.9), loc(crown, hr * 0.95, 0.0)]
            sd.poly([(X(p[0]), Y(p[1])) for p in pts], W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(head, hr * 0.9, -hr * 0.2), loc(head, hr * 0.2, -hr * 1.9), loc(head, -hr * 0.7, -hr * 0.4))], W255, tag="hair")
        elif kind == "princess":               # gaun mengembang + mahkota kecil + rambut panjang
            hem = 0.025
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 0.9, 0), loc(shc, -shw * 0.9, 0), loc(hipc, -hpw * 1.2, -0.03),
                                                  (hipc[0] - 0.21, hem), (hipc[0] + 0.21, hem), loc(hipc, hpw * 1.2, -0.03))], W255)
            hair = [loc(head, -0.075, 0.04), loc(head, 0.0, 0.085), loc(head, 0.06, 0.02), loc(head, 0.03, -0.12),
                    loc(head, -0.05, -0.30), loc(head, -0.14, -0.20)]
            sd.poly([(X(p[0]), Y(p[1])) for p in hair], W255, tag="hair")
            crown = loc(head, 0.0, hr * 1.0)
            pts = [loc(crown, -hr * 0.7, 0.0), loc(crown, -hr * 0.7, hr * 0.6), loc(crown, -hr * 0.25, hr * 0.3), loc(crown, 0.0, hr * 0.8),
                   loc(crown, hr * 0.25, hr * 0.3), loc(crown, hr * 0.7, hr * 0.6), loc(crown, hr * 0.7, 0.0)]
            sd.poly([(X(p[0]), Y(p[1])) for p in pts], W255)
        elif kind == "official":               # peci
            cap_c = loc(head, 0.0, hr * 0.85)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(cap_c, -hr * 0.95, -hr * 0.1), loc(cap_c, -hr * 0.8, hr * 0.65), loc(cap_c, hr * 0.8, hr * 0.65), loc(cap_c, hr * 0.95, -hr * 0.1))], W255)
        elif kind == "farmer":                 # caping (topi kerucut lebar) + bahu bidang
            cap_c = loc(head, 0.0, hr * 0.95)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(cap_c, -hr * 2.3, -hr * 0.15), loc(cap_c, 0.0, hr * 1.35), loc(cap_c, hr * 2.3, -hr * 0.15))], W255)
        elif kind == "wizard":                 # jubah panjang, topi kerucut bengkok, jenggot, tongkat berbola
            hem = max(0.03, hipc[1] - 0.22)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 1.1, 0.01), loc(shc, -shw * 1.1, 0.01),
                                                  (hipc[0] - 0.17, hem), (hipc[0] + 0.17, hem))], W255)
            brim = loc(head, 0.0, hr * 0.85)
            sd.ell(X(brim[0] - hr * 1.9), Y(brim[1] + hr * 0.22), X(brim[0] + hr * 1.9), Y(brim[1] - hr * 0.22), W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(brim, -hr * 1.0, 0.0), loc(brim, hr * 1.0, 0.0), loc(brim, -hr * 0.1, hr * 2.3),
                                                  loc(brim, -hr * 1.3, hr * 3.5), loc(brim, -hr * 1.0, hr * 2.2))], W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(head, hr * 0.9, -hr * 0.2), loc(head, hr * 0.2, -hr * 2.3), loc(head, -hr * 0.7, -hr * 0.4))], W255, tag="hair")
            tip = arms[0][2]
            if pose in ("cast", "reach", "point"):
                top_ = (tip[0] + 0.03, tip[1] + 0.38)
                sd.line([(X(tip[0] - 0.02), Y(tip[1] - 0.30)), (X(top_[0]), Y(top_[1]))], W255, 0.022 * unit)
            else:
                top_ = (tip[0], tip[1] + 0.40)
                sd.line([(X(tip[0]), Y(0.0)), (X(top_[0]), Y(top_[1]))], W255, 0.022 * unit)
            sd.dot(X(top_[0]), Y(top_[1] + 0.02), 0.038 * unit, W255)
        elif kind == "knight":                 # zirah: bahu bulat, helm berjambul, pedang dan perisai
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 1.2, 0.01), loc(shc, -shw * 1.2, 0.01),
                                                  loc(hipc, -hpw * 1.6, -0.09), loc(hipc, hpw * 1.6, -0.09))], W255)
            for sg in (-1, 1):
                sh_p = loc(shc, sg * shw * 1.15, 0.0)
                sd.dot(X(sh_p[0]), Y(sh_p[1]), 0.05 * unit, W255)
            sd.ell(X(head[0] - hr * 1.15), Y(head[1] + hr * 1.3), X(head[0] + hr * 1.15), Y(head[1] - hr * 1.1), W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(head, -hr * 0.2, hr * 1.1), loc(head, -hr * 1.4, hr * 1.9), loc(head, -hr * 2.5, hr * 0.8),
                                                  loc(head, -hr * 1.2, hr * 0.8))], W255)
            tip = arms[0][2]
            sd.line([(X(tip[0]), Y(tip[1] - 0.10)), (X(tip[0] + 0.03), Y(tip[1] + 0.44))], W255, 0.024 * unit)
            sd.line([(X(tip[0] - 0.06), Y(tip[1] + 0.02)), (X(tip[0] + 0.06), Y(tip[1] + 0.02))], W255, 0.02 * unit)
            tb = arms[1][2]
            sd.ell(X(tb[0] - 0.085), Y(tb[1] + 0.13), X(tb[0] + 0.085), Y(tb[1] - 0.15), W255)
        elif kind == "elf":                    # ramping: rambut panjang tertiup, telinga runcing, tunik pendek, busur
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(shc, shw * 0.95, 0), loc(shc, -shw * 0.95, 0),
                                                  (hipc[0] - 0.12, hipc[1] - 0.10), (hipc[0] + 0.12, hipc[1] - 0.10))], W255)
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(head, 0.0, hr * 1.05), loc(head, hr * 0.95, hr * 0.2), loc(head, hr * 0.5, -hr * 0.6),
                                                  loc(head, -hr * 0.6, -hr * 3.2), loc(head, -hr * 1.7, -hr * 2.4), loc(head, -hr * 1.3, hr * 0.2))], W255, tag="hair")
            sd.poly([(X(p[0]), Y(p[1])) for p in (loc(head, -hr * 0.8, hr * 0.2), loc(head, -hr * 2.3, hr * 1.0), loc(head, -hr * 0.9, -hr * 0.3))], W255, tag="skin")
            tip = arms[0][2]
            bow = [(X(tip[0] + 0.02), Y(tip[1] - 0.30)), (X(tip[0] + 0.08), Y(tip[1] - 0.15)), (X(tip[0] + 0.10), Y(tip[1])),
                   (X(tip[0] + 0.08), Y(tip[1] + 0.15)), (X(tip[0] + 0.02), Y(tip[1] + 0.30))]
            sd.line(bow, W255, 0.016 * unit)
            sd.line([bow[0], bow[-1]], W255, 0.007 * unit)
    mask = sd.out()
    layers = [ld.out(), hd.out(), hm.out()] if colored else []
    if facing == "left":
        mask = ImageOps.mirror(mask)
        layers = [ImageOps.mirror(m) for m in layers]
        eye_pts = [(cw - x, y) for x, y in eye_pts]
        hand_pts = [(cw - x, y) for x, y in hand_pts]
        anch = {k: (cw - v[0], v[1], v[2]) for k, v in anch.items()}
    if colored:
        outfit, skin, hair = look
        body = Image.new("RGBA", (cw, chh), tuple(outfit) + (255,))
        body.putalpha(mask)
        for col, m in zip((_mix(outfit, (0, 0, 0), 0.38), skin, hair), layers):          # celana, kulit, rambut
            lay = Image.new("RGBA", (cw, chh), tuple(col) + (255,))
            lay.putalpha(ImageChops.multiply(m, mask))
            body.alpha_composite(lay)
        g = Image.linear_gradient("L").resize((cw, chh), Image.BILINEAR).point(lambda v: 255 - int(v * 0.30))      # atas terang, bawah gelap
        rgb = ImageChops.multiply(body.convert("RGB"), Image.merge("RGB", (g, g, g)))
        rgb.putalpha(mask)
        body = rgb
        edge = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(3)))          # garis tepi tipis agar bentuk terbaca
        ec = Image.new("RGBA", (cw, chh), tuple(_mix(outfit, (0, 0, 0), 0.7)) + (255,))
        ec.putalpha(edge.point(lambda v: int(v * 0.6)))
        body.alpha_composite(ec)
    else:
        body = Image.new("RGBA", (cw, chh), tuple(body_col) + (255,))
        body.putalpha(mask)
    k = max(1, int(round(0.012 * hpx)))
    rim = ImageChops.subtract(mask, ImageChops.offset(mask, -k * rim_dir, 0))
    rimc = Image.new("RGBA", (cw, chh), tuple(glow) + (255,))
    rimc.putalpha(rim.point(lambda v: int(v * 0.55)))
    body.alpha_composite(rimc)
    if eyes and eye_pts:
        col = (255, 245, 225) if eyes == "white" else (255, 40, 30)
        er = max(2, int(0.012 * hpx))
        ed = ImageDraw.Draw(body)
        for ex, ey in eye_pts:
            ed.ellipse([ex - er * 1.3, ey - er * 0.7, ex + er * 1.3, ey + er * 0.7], fill=col + (255,))
    spr = body
    spr.info["hands"] = [(float(x), float(y)) for x, y in hand_pts]
    spr.info["pts"] = {k: (float(v[0]), float(v[1]), float(v[2])) for k, v in anch.items()}
    _FIG[key] = (spr, base_y, [(x, y) for x, y in eye_pts])
    return _FIG[key]


def _animal(kind, pose, ph, hpx, facing, rim_dir, glow, body_col):
    """Hewan berkaki empat siluet (kancil, harimau, kura-kura). Satuan gambar = tinggi punggung (hpx); hadap kanan lalu dicerminkan.
    Diam: napas pelan; walk / run: kaki diagonal bergantian + tubuh naik turun."""
    u = float(hpx)
    cw, chh = (int(4.0 * u), int(3.0 * u)) if kind == "dragon" else (int(3.4 * u), int(2.5 * u)) if kind == "wolf" else (int(3.2 * u), int(1.9 * u))
    base_y = chh - int((0.11 if kind == "dragon" else 0.06) * u)
    sd = _SD(cw, chh, 2, "L")
    X = lambda x: cw / 2.0 + x * u          # noqa: E731
    Y = lambda y: base_y - y * u            # noqa: E731
    P = lambda pts: [(X(x), Y(y)) for x, y in pts]       # noqa: E731
    F = 255
    moving = pose in ("walk", "run")
    amp = 0.0 if not moving else (0.16 if pose == "walk" else 0.27)
    ang = 2 * math.pi * ph
    bob = (0.022 * abs(math.cos(ang)) if moving else 0.010 * math.sin(ang))
    sway = math.sin(ang * 0.5)

    def leg(rx, ry, off, w, length_scale=1.0):
        swing = amp * math.sin(ang + off)
        lift = (0.10 if pose == "walk" else 0.18) * max(0.0, math.cos(ang + off)) if moving else 0.0
        foot = (rx + swing, lift)
        knee = (rx + swing * 0.5 + 0.05, (ry + lift) * 0.5)
        sd.line([(X(rx), Y(ry + bob)), (X(knee[0]), Y(knee[1])), (X(foot[0]), Y(foot[1]))], F, w * u)
        sd.ell(X(foot[0]) / 1.0 - w * u * 0.9, Y(foot[1]) - w * u * 0.45, X(foot[0]) + w * u * 1.1, Y(foot[1]) + w * u * 0.45, F)

    if kind == "kancil":                    # rusa kecil cerdik: tubuh ramping, kaki panjang kurus, telinga besar
        for rx, off in ((0.22, math.pi), (-0.24, 0.0)):
            leg(rx, 0.60, off, 0.045)
        sd.ell(X(-0.46), Y(0.99 + bob), X(0.46), Y(0.56 + bob), F)
        sd.ell(X(-0.52), Y(1.02 + bob), X(-0.06), Y(0.60 + bob), F)
        for rx, off in ((0.30, 0.0), (-0.32, math.pi)):
            leg(rx, 0.62, off, 0.05)
        sd.line([(X(0.30), Y(0.86 + bob)), (X(0.50), Y(1.18 + bob))], F, 0.15 * u)
        sd.ell(X(0.47), Y(1.31 + bob), X(0.73), Y(1.14 + bob), F)
        sd.poly(P([(0.64, 1.28 + bob), (0.88, 1.16 + bob), (0.85, 1.10 + bob), (0.62, 1.16 + bob)]), F)
        ear = 0.04 * math.sin(ang * 0.7)
        sd.poly(P([(0.50, 1.28 + bob), (0.44 + ear, 1.56 + bob), (0.60, 1.34 + bob)]), F)
        sd.poly(P([(0.56, 1.29 + bob), (0.58 + ear, 1.58 + bob), (0.66, 1.31 + bob)]), F)
        sd.poly(P([(-0.46, 0.92 + bob), (-0.62, 1.04 + bob), (-0.47, 0.82 + bob)]), F)
    elif kind == "tiger":                   # harimau: tubuh panjang berotot, kaki tebal, ekor panjang berayun
        for rx, off in ((0.36, math.pi), (-0.40, 0.0)):
            leg(rx, 0.50, off, 0.12)
        sd.ell(X(-0.64), Y(0.99 + bob), X(0.62), Y(0.46 + bob), F)
        sd.ell(X(-0.72), Y(1.00 + bob), X(-0.10), Y(0.46 + bob), F)
        for rx, off in ((0.46, 0.0), (-0.50, math.pi)):
            leg(rx, 0.50, off, 0.13)
        sd.poly(P([(0.40, 0.98 + bob), (0.62, 0.92 + bob), (0.66, 0.60 + bob), (0.40, 0.50 + bob)]), F)
        sd.ell(X(0.52), Y(1.06 + bob), X(0.92), Y(0.68 + bob), F)
        sd.ell(X(0.80), Y(0.88 + bob), X(1.06), Y(0.66 + bob), F)
        sd.dot(X(0.60), Y(1.08 + bob), 0.06 * u, F)
        sd.dot(X(0.84), Y(1.07 + bob), 0.06 * u, F)
        tail = [(-0.66, 0.80 + bob), (-0.88, 0.70 + 0.05 * sway + bob), (-1.06, 0.88 + 0.06 * sway), (-1.12, 1.12 + 0.08 * sway)]
        sd.line(P(tail), F, 0.075 * u)
    elif kind == "dragon":                  # naga: badan panjang, leher melengkung, sayap mengepak, ekor menirus berujung tombak
        flap = math.sin(ang * (1.7 if moving else 1.0))
        for rx, off in ((0.30, math.pi), (-0.50, 0.0)):
            leg(rx, 0.55, off, 0.16)
        tail = [(-0.60, 0.80 + bob), (-0.95, 0.62 + 0.05 * sway), (-1.35, 0.58 + 0.10 * sway), (-1.65, 0.78 + 0.18 * sway)]
        for k_ in range(26):
            f_ = k_ / 25.0
            seg = min(len(tail) - 1.0001, f_ * (len(tail) - 1))
            i0 = int(seg)
            fr = seg - i0
            px_ = tail[i0][0] + (tail[i0 + 1][0] - tail[i0][0]) * fr
            py_ = tail[i0][1] + (tail[i0 + 1][1] - tail[i0][1]) * fr
            sd.dot(X(px_), Y(py_), (0.17 - 0.14 * f_) * u, F)
        tx_, ty_ = tail[-1]
        sd.poly(P([(tx_ + 0.04, ty_ + 0.10), (tx_ - 0.20, ty_ + 0.30), (tx_ - 0.14, ty_ - 0.08)]), F)
        sd.ell(X(-0.78), Y(1.22 + bob), X(0.62), Y(0.46 + bob), F)
        for rx, off in ((0.46, 0.0), (-0.34, math.pi)):
            leg(rx, 0.55, off, 0.17)
        neck = [(0.40, 1.00 + bob), (0.70, 1.35 + bob), (0.88, 1.70 + 0.03 * sway + bob)]
        for k_ in range(16):
            f_ = k_ / 15.0
            seg = min(len(neck) - 1.0001, f_ * (len(neck) - 1))
            i0 = int(seg)
            fr = seg - i0
            sd.dot(X(neck[i0][0] + (neck[i0 + 1][0] - neck[i0][0]) * fr), Y(neck[i0][1] + (neck[i0 + 1][1] - neck[i0][1]) * fr), (0.20 - 0.09 * f_) * u, F)
        hy = 1.70 + 0.03 * sway + bob
        sd.ell(X(0.78), Y(hy + 0.26), X(1.22), Y(hy - 0.04), F)
        sd.poly(P([(1.15, hy + 0.20), (1.54, hy + 0.10), (1.52, hy), (1.15, hy - 0.02)]), F)
        sd.poly(P([(0.88, hy + 0.24), (0.62, hy + 0.50), (0.98, hy + 0.30)]), F)
        sd.poly(P([(0.98, hy + 0.26), (0.80, hy + 0.58), (1.08, hy + 0.28)]), F)
        for i_ in range(6):
            sx_ = 0.40 - i_ * 0.20
            sy_ = 0.84 + 0.38 * math.sqrt(max(0.0, 1.0 - ((sx_ + 0.08) / 0.70) ** 2)) + bob
            sd.poly(P([(sx_ - 0.07, sy_ - 0.02), (sx_ - 0.02, sy_ + 0.16), (sx_ + 0.07, sy_ - 0.02)]), F)
        wing = [(0.10, 1.12), (-0.18, 1.78 + 0.45 * flap), (-0.62, 2.28 + 0.55 * flap), (-0.86, 1.86 + 0.38 * flap), (-1.18, 1.82 + 0.30 * flap),
                (-1.02, 1.46 + 0.20 * flap), (-1.30, 1.34 + 0.14 * flap), (-0.80, 1.14 + 0.06 * flap), (-0.40, 1.06)]
        sd.poly(P([(wx_, wy_ + bob) for wx_, wy_ in wing]), F)
    elif kind == "wolf":                    # serigala: badan ramping, kaki panjang, bulu leher lebat, ekor lebat menjuntai; pose howl = leher menengadah, mulut terbuka
        howl = pose == "howl"

        def paw(x, w=0.06):
            sd.ell(X(x - w), Y(0.055), X(x + w * 1.9), Y(-0.005), F)

        def hind(dx):                       # kaki belakang diam: paha tebal -> lutut -> tumit menekuk ke belakang -> telapak
            hip, kn, hk, pw = (-0.64 + dx, 0.80 + bob), (-0.46 + dx, 0.52), (-0.68 + dx, 0.28), (-0.62 + dx, 0.04)
            sd.line(P([hip, kn]), F, 0.17 * u)
            sd.line(P([kn, hk]), F, 0.10 * u)
            sd.line(P([hk, pw]), F, 0.072 * u)
            paw(pw[0])

        def front(dx):
            sd.line(P([(0.44 + dx, 0.74 + bob), (0.45 + dx, 0.40)]), F, 0.14 * u)
            sd.line(P([(0.45 + dx, 0.40), (0.43 + dx, 0.05)]), F, 0.085 * u)
            paw(0.42 + dx)

        def head(cx, cy, th_deg, jaw_deg, ears_back):
            th = math.radians(th_deg)
            ux, uy = (math.cos(th), math.sin(th)), (-math.sin(th), math.cos(th))
            s_ = 1.28
            L_ = lambda a, b: (X(cx + s_ * (a * ux[0] + b * uy[0])), Y(cy + s_ * (a * ux[1] + b * uy[1])))      # noqa: E731
            sd.poly([L_(0.14 * math.cos(2 * math.pi * i_ / 20) - 0.01, 0.12 * math.sin(2 * math.pi * i_ / 20)) for i_ in range(20)], F)
            if ears_back:                   # telinga rebah ke belakang saat melolong
                sd.poly([L_(0.03, 0.10), L_(-0.12, 0.19), L_(0.08, 0.05)], F)
                sd.poly([L_(-0.03, 0.10), L_(-0.15, 0.11), L_(-0.01, 0.01)], F)
            else:
                sd.poly([L_(-0.07, 0.07), L_(-0.09, 0.24), L_(0.04, 0.115)], F)
                sd.poly([L_(0.00, 0.11), L_(0.07, 0.25), L_(0.12, 0.09)], F)
            up_ = [(0.02, 0.120), (0.16, 0.098), (0.30, 0.082), (0.42, 0.074), (0.47, 0.045), (0.46, 0.005)]
            if jaw_deg < 1.0:               # mulut tertutup
                sd.poly([L_(*p_) for p_ in up_] + [L_(0.38, -0.045), L_(0.20, -0.070), L_(0.02, -0.105)], F)
            else:                           # mulut terbuka: rahang bawah diputar ke bawah dari engselnya
                sd.poly([L_(*p_) for p_ in up_] + [L_(0.30, 0.012), L_(0.10, -0.005), L_(0.0, -0.02)], F)
                ha, hb = 0.04, -0.05
                phi = -math.radians(jaw_deg)
                jaw_ = [(0.02, -0.02), (0.20, -0.010), (0.36, -0.016), (0.385, -0.060), (0.22, -0.090), (0.02, -0.115)]
                rot = [(ha + (a - ha) * math.cos(phi) - (b - hb) * math.sin(phi), hb + (a - ha) * math.sin(phi) + (b - hb) * math.cos(phi)) for a, b in jaw_]
                sd.poly([L_(a, b) for a, b in rot], F)
                sd.poly([L_(-0.08, -0.02), L_(0.06, -0.09), L_(0.05, -0.17), L_(-0.13, -0.18)], F)

        if moving:
            for rx, off in ((0.34, math.pi), (-0.50, 0.0)):
                leg(rx, 0.60, off, 0.075)
        else:
            hind(0.12)
            front(-0.14)
        tail = [(-0.74, 0.92 + bob), (-0.98, 0.84 + 0.02 * sway), (-1.10, 0.64 + 0.04 * sway), (-1.10, 0.40 + 0.07 * sway)]
        for k_ in range(28):                # ekor lebat: tebal di tengah, ujung meruncing
            f_ = k_ / 27.0
            seg = min(len(tail) - 1.0001, f_ * (len(tail) - 1))
            i0 = int(seg)
            fr = seg - i0
            px_ = tail[i0][0] + (tail[i0 + 1][0] - tail[i0][0]) * fr
            py_ = tail[i0][1] + (tail[i0 + 1][1] - tail[i0][1]) * fr
            sd.dot(X(px_), Y(py_), (0.035 + 0.085 * math.sin(math.pi * min(1.0, f_ * 0.85 + 0.12)) ** 0.8) * u, F)
        body_ = [(0.46, 1.02), (0.20, 1.04), (-0.20, 1.00), (-0.56, 0.98), (-0.80, 0.90), (-0.84, 0.74), (-0.60, 0.66),
                 (-0.28, 0.64), (-0.02, 0.54), (0.22, 0.46), (0.46, 0.48), (0.64, 0.62), (0.66, 0.84)]
        sd.poly(P([(x_, y_ + bob) for x_, y_ in _cr(body_, 5)]), F)
        if moving:
            for rx, off in ((0.50, 0.0), (-0.38, math.pi)):
                leg(rx, 0.60, off, 0.082)
        else:
            hind(0.0)
            front(0.14)
        if howl:
            hw = 0.018 * math.sin(ang)      # kepala naik turun pelan
            c0, c1, c2 = (0.44, 1.00 + bob), (0.54, 1.20), (0.66, 1.38 + hw)
            for k_ in range(24):            # leher melengkung ke atas
                f_ = k_ / 23.0
                x_, y_ = _bez(c0, c1, c2, f_)
                sd.dot(X(x_), Y(y_), (0.200 - 0.095 * f_) * u, F)
            jaw_open = 26 + 6 * (0.5 + 0.5 * math.sin(ang * 0.5))
            head(c2[0] + 0.06, c2[1] + 0.08, 56 + 3 * math.sin(ang), jaw_open, True)
            for i_ in range(6):             # jumbai bulu di bawah leher
                x_, y_ = _bez((0.58, 0.64), (0.68, 0.92), (0.76, 1.20), i_ / 5.0)
                sd.poly(P([(x_ - 0.04, y_ + 0.05), (x_ + 0.085, y_ - 0.05 - 0.02 * (i_ % 2)), (x_ + 0.03, y_ + 0.09)]), F)
        else:
            sd.line(P([(0.40, 1.04 + bob), (0.70, 1.08 + bob), (0.90, 1.04 + bob)]), F, 0.27 * u)
            head(1.02, 1.04 + bob, -8, 0.0, False)
            for i_ in range(5):
                bx_, by_ = 0.52 + 0.07 * i_, 0.72 - 0.01 * i_
                sd.poly(P([(bx_, by_ + 0.07), (bx_ + 0.10, by_ - 0.06), (bx_ + 0.09, by_ + 0.11)]), F)
    else:                                   # kura-kura: tempurung kubah, kepala menjulur, kaki pendek
        for rx, off in ((0.58, 0.0), (-0.52, math.pi)):
            leg(rx, 0.18, off, 0.10)
        pts = [(0.86 * math.cos(math.pi * i / 36), 0.28 + 0.72 * math.sin(math.pi * i / 36) + bob) for i in range(37)]
        sd.poly(P(pts), F)
        sd.ell(X(-0.84), Y(0.36), X(0.84), Y(0.10), F)
        for rx, off in ((0.34, math.pi), (-0.30, 0.0)):
            leg(rx, 0.18, off, 0.10)
        nod = 0.04 * math.sin(ang)
        sd.line(P([(0.74, 0.34), (0.96 + nod, 0.50)]), F, 0.20 * u)
        sd.ell(X(0.92 + nod), Y(0.66), X(1.28 + nod), Y(0.38), F)
        sd.poly(P([(-0.82, 0.32), (-1.12, 0.20), (-0.82, 0.18)]), F)
    mask = sd.out()
    if facing == "left":
        mask = ImageOps.mirror(mask)
    body = Image.new("RGBA", (cw, chh), tuple(body_col) + (255,))
    body.putalpha(mask)
    if kind == "turtle":                    # garis tempurung sedikit lebih terang (potongan kertas)
        ed = ImageDraw.Draw(body)
        lc = tuple(min(255, c + 34) for c in body_col) + (255,)
        sx = -1 if facing == "left" else 1
        for fx_ in (-0.5, -0.17, 0.17, 0.5):
            ed.line([(X(sx * fx_ * 0.6), Y(0.34)), (X(sx * fx_), Y(0.88 - abs(fx_) * 0.5 + bob))], fill=lc, width=max(1, int(0.014 * u)))
        ed.arc([X(-0.55), Y(0.78 + bob), X(0.55), Y(0.18)], 200, 340, fill=lc, width=max(1, int(0.014 * u)))
    k = max(1, int(round(0.012 * u)))
    rim = ImageChops.subtract(mask, ImageChops.offset(mask, -k * rim_dir, 0))
    rimc = Image.new("RGBA", (cw, chh), tuple(glow) + (255,))
    rimc.putalpha(rim.point(lambda v: int(v * 0.55)))
    body.alpha_composite(rimc)
    return body, base_y, []


# ================================================================ latar (siluet berlapis)
def _branch(sd, x, y, ang, length, width, col, depth, rnd):
    if depth <= 0 or length < 4:
        return
    x2, y2 = x + math.sin(ang) * length, y - math.cos(ang) * length
    sd.line([(x, y), (x2, y2)], col, width)
    for s in (-1, 1):
        if rnd.random() < 0.88:
            _branch(sd, x2, y2, ang + s * rnd.uniform(0.35, 0.85), length * rnd.uniform(0.62, 0.8), max(1.0, width * 0.68), col, depth - 1, rnd)


def _dead_tree(sd, x, base, h, col, rnd, depth=6):
    w = max(3.0, h * 0.045)
    sd.poly([(x - w, base), (x + w, base), (x + w * 0.5, base - h * 0.35), (x - w * 0.5, base - h * 0.35)], col)
    _branch(sd, x, base - h * 0.3, rnd.uniform(-0.15, 0.15), h * 0.42, w * 0.8, col, depth, rnd)


def _conifer(sd, x, base, h, col, rnd, trunk=None):
    w = h * 0.30
    sd.rect(x - h * 0.018, base - h * 0.12, x + h * 0.018, base, trunk or col)
    for i in range(4):
        y0 = base - h * (0.08 + 0.2 * i)
        sd.poly([(x - w * (1 - i * 0.2), y0), (x + w * (1 - i * 0.2), y0), (x + rnd.uniform(-2, 2), y0 - h * 0.32)], col)


def _ground_band(sd, Wp, H, y, col, rnd, rough=0.012):
    pts, x = [(0, H)], 0
    while x <= Wp + 30:
        pts.append((x, y + rnd.uniform(-rough, rough) * H))
        x += rnd.uniform(14, 40)
    pts.append((Wp, H))
    sd.poly(pts, col)


def _house(sd, x, base, w, h, col, win_col, rnd):
    sd.rect(x, base - h, x + w, base, col)
    sd.poly([(x - w * 0.06, base - h), (x + w * 0.5, base - h * 1.55), (x + w * 1.06, base - h)], col)
    tw = w * 0.26
    sd.rect(x + w * 0.70, base - h * 1.75, x + w * 0.70 + tw, base - h * 0.9, col)
    sd.poly([(x + w * 0.68, base - h * 1.75), (x + w * 0.70 + tw * 0.5, base - h * 2.25), (x + w * 0.72 + tw, base - h * 1.75)], col)
    sd.rect(x + w * 0.12, base - h * 1.55, x + w * 0.17, base - h * 1.25, col)
    for (fx, fy) in ((0.18, 0.62), (0.5, 0.62), (0.18, 0.25), (0.78, 1.38)):
        if rnd.random() < 0.7:
            ww = w * 0.1
            sd.rect(x + w * fx, base - h * fy - ww * 1.3, x + w * fx + ww, base - h * fy, win_col)


def _tombstone(sd, x, base, w, h, col, cross=False):
    if cross:
        sd.rect(x - w * 0.09, base - h, x + w * 0.09, base, col)
        sd.rect(x - w * 0.34, base - h * 0.75, x + w * 0.34, base - h * 0.6, col)
    else:
        sd.rect(x - w / 2, base - h * 0.78, x + w / 2, base, col)
        sd.ell(x - w / 2, base - h, x + w / 2, base - h * 0.56, col)


def _skyline(sd, x0, x1, base, hmin, hmax, col, win, rnd, lit=0.22, antenna=True):
    """Deretan gedung kota: persegi panjang acak, jendela menyala jarang, antena."""
    x = x0
    while x < x1:
        w = rnd.uniform(0.05, 0.11) * (x1 - x0) / 1.12
        h = rnd.uniform(hmin, hmax)
        sd.rect(x, base - h, x + w, base + 2, col)
        if antenna and rnd.random() < 0.25:
            sd.rect(x + w * 0.45, base - h - 0.04 * h - 8, x + w * 0.5, base - h, col)
        ys = base - h + 10
        while ys < base - 12:
            xs = x + 6
            while xs < x + w - 8:
                if rnd.random() < lit:
                    sd.rect(xs, ys, xs + 4, ys + 6, win)
                xs += 11
            ys += 15
        x += w + rnd.uniform(0, 5)


def _leaf_tree(sd, x, base, h, col, rnd, rich=True, trunk=None, hi=None):
    """Pohon dongeng: batang meruncing + tajuk gumpalan bulat (gaya potongan kertas). trunk / hi (mode warna): warna batang dan sorot tajuk."""
    w = max(3.0, h * 0.07)
    sd.poly([(x - w, base), (x + w, base), (x + w * 0.55, base - h * 0.55), (x - w * 0.55, base - h * 0.55)], trunk or col)
    n = 6 if rich else 4
    dots = []
    for i in range(n):
        ang = i * 2 * math.pi / n + rnd.uniform(-0.3, 0.3)
        cx_ = x + math.cos(ang) * h * 0.20 * rnd.uniform(0.7, 1.2)
        cy_ = base - h * 0.72 + math.sin(ang) * h * 0.16
        dots.append((cx_, cy_, h * rnd.uniform(0.16, 0.24)))
    dots.append((x, base - h * 0.76, h * 0.26))
    for cx_, cy_, r_ in dots:
        sd.dot(cx_, cy_, r_, col)
    if hi:                                                   # sorot terang di sisi atas-kiri tiap gumpalan
        for cx_, cy_, r_ in dots:
            sd.dot(cx_ - r_ * 0.22, cy_ - r_ * 0.26, r_ * 0.58, hi)


def _palm(sd, x, base, h, col, rnd, trunk=None):
    """Pohon kelapa: batang melengkung + pelepah melengkung ke bawah."""
    lean = rnd.uniform(-0.12, 0.12) * h
    pts = [(x, base), (x + lean * 0.5, base - h * 0.5), (x + lean, base - h)]
    sd.line(pts, trunk or col, max(3.0, h * 0.035))
    top = pts[-1]
    for k in range(7):
        a = -math.pi * 0.92 + k * math.pi * 0.84 / 6
        ln = h * 0.32
        mid = (top[0] + math.cos(a) * ln * 0.55, top[1] + math.sin(a) * ln * 0.55 - ln * 0.28)
        end = (top[0] + math.cos(a) * ln, top[1] + math.sin(a) * ln * 0.6 + ln * 0.18)
        sd.line([top, mid, end], col, max(2.0, h * 0.02))
    sd.dot(top[0], top[1] + 4, h * 0.03, col)


def _stilt_house(sd, x, base, w, h, col, win, rnd):
    """Rumah panggung Nusantara: tiang, lantai, dinding, atap pelana curam, tangga, jendela menyala."""
    leg = h * 0.45
    for fx in (0.08, 0.35, 0.65, 0.92):
        sd.rect(x + w * fx - 2, base - leg, x + w * fx + 2, base, col)
    fl = base - leg
    sd.rect(x - w * 0.04, fl - 4, x + w * 1.04, fl, col)
    sd.rect(x, fl - h * 0.55, x + w, fl - 4, col)
    sd.poly([(x - w * 0.14, fl - h * 0.55 + 3), (x + w * 0.5, fl - h * 1.2), (x + w * 1.14, fl - h * 0.55 + 3)], col)
    sd.line([(x + w * 0.22, fl), (x + w * 0.02, base)], col, 3)
    for fx in (0.18, 0.62):
        if rnd.random() < 0.85:
            sd.rect(x + w * fx, fl - h * 0.42, x + w * (fx + 0.2), fl - h * 0.18, win)


def _castle(sd, x, base, w, h, col, win):
    """Istana siluet: tembok bergerigi, menara beratap kerucut berbendera, gerbang menyala."""
    wall_h = h * 0.42
    sd.rect(x, base - wall_h, x + w, base + 2, col)
    n = 11
    cw = w / n
    for i in range(0, n, 2):
        sd.rect(x + i * cw, base - wall_h - cw * 0.9, x + (i + 1) * cw, base - wall_h, col)

    def tower(cx, tw, th):
        sd.rect(cx - tw / 2, base - th, cx + tw / 2, base + 2, col)
        sd.rect(cx - tw * 0.62, base - th, cx + tw * 0.62, base - th + tw * 0.26, col)
        sd.poly([(cx - tw * 0.72, base - th), (cx, base - th - tw * 1.6), (cx + tw * 0.72, base - th)], col)
        sd.line([(cx, base - th - tw * 1.6), (cx, base - th - tw * 2.2)], col, 2)
        sd.poly([(cx, base - th - tw * 2.2), (cx + tw * 0.6, base - th - tw * 2.05), (cx, base - th - tw * 1.9)], col)
        sd.rect(cx - tw * 0.08, base - th * 0.72, cx + tw * 0.08, base - th * 0.72 + tw * 0.34, win)

    tower(x + w * 0.07, w * 0.12, h * 0.78)
    tower(x + w * 0.93, w * 0.12, h * 0.78)
    tower(x + w * 0.27, w * 0.09, h * 0.60)
    tower(x + w * 0.73, w * 0.09, h * 0.60)
    tower(x + w * 0.50, w * 0.20, h)
    sd.rect(x + w * 0.45, base - wall_h * 0.62, x + w * 0.55, base, win)
    sd.ell(x + w * 0.45, base - wall_h * 0.62 - w * 0.05, x + w * 0.55, base - wall_h * 0.62 + w * 0.05, win)


def _grass(sd, Wp, base, col, rnd, hmin, hmax, step=9):
    x = 0.0
    while x < Wp:
        h = rnd.uniform(hmin, hmax)
        sd.poly([(x, base + 2), (x + 4, base + 2), (x + 2 + rnd.uniform(-5, 5), base - h)], col)
        x += rnd.uniform(step * 0.5, step)


def _hills(sd, Wp, H, y, amp, col, rnd):
    """Bukit bergelombang halus (dua gelombang sinus), diisi sampai dasar."""
    p1, p2 = rnd.uniform(0, 6.28), rnd.uniform(0, 6.28)
    pts = [(0, H)]
    for i in range(0, int(Wp) + 20, 14):
        pts.append((i, y - amp * (0.55 + 0.30 * math.sin(i / Wp * 6.283 * 1.3 + p1) + 0.15 * math.sin(i / Wp * 6.283 * 3.1 + p2))))
    pts.append((Wp + 20, H))
    sd.poly(pts, col)


def _mountain(sd, x, base, w, h, col, snow, rnd):
    """Gunung bergerigi bersalju (potongan kertas): sisi kiri-kanan bergelombang, puncak berselimut salju."""
    n = 8
    pts = [(x - w, base)]
    for i in range(1, n):
        prof = 1.0 - abs(2.0 * i / n - 1.0)
        pts.append((x - w + 2 * w * i / n, base - h * prof * (1.0 if i == n // 2 else rnd.uniform(0.80, 0.98))))
    pts.append((x + w, base))
    sd.poly(pts, col)
    tx, ty = pts[n // 2]
    sd.poly([(tx, ty), (tx + w * 0.24, ty + h * 0.24), (tx + w * 0.13, ty + h * 0.21), (tx + w * 0.04, ty + h * 0.31),
             (tx - w * 0.06, ty + h * 0.21), (tx - w * 0.15, ty + h * 0.29), (tx - w * 0.24, ty + h * 0.24)], snow)


def _mushroom(sd, x, base, h, col):
    """Jamur ajaib: batang pucat + tudung bulat berbintik terang."""
    sd.rect(x - h * 0.12, base - h * 0.75, x + h * 0.12, base, _mix(col, (255, 255, 255), 0.7) + (255,))
    sd.ell(x - h * 0.85, base - h * 1.45, x + h * 0.85, base - h * 0.55, col + (255,))
    sd.rect(x - h * 0.85, base - h * 0.95, x + h * 0.85, base - h * 0.78, col + (255,))
    for dx, dy in ((-0.35, 1.05), (0.1, 1.28), (0.42, 1.0)):
        sd.dot(x + dx * h, base - dy * h, h * 0.10, _mix(col, (255, 255, 255), 0.75) + (255,))


def _crystal(sd, x, base, h, col, light, rnd):
    """Gugus kristal: tiga prisma lancip (sisi gelap + sisi terang)."""
    for dx, hs, ws, lean in ((0.0, 1.0, 0.16, 0.02), (-0.20, 0.66, 0.12, -0.10), (0.21, 0.74, 0.13, 0.12)):
        cx = x + dx * h * 0.9
        w = ws * h
        top = (cx + lean * h, base - h * hs)
        sd.poly([(cx - w, base), (cx - w * 0.85, top[1] + h * hs * 0.30), top, (cx + w * 0.85, top[1] + h * hs * 0.30), (cx + w, base)], col)
        sd.poly([top, (cx + w * 0.85, top[1] + h * hs * 0.30), (cx + w, base), (cx + w * 0.15, base)], light)


def _pillar(sd, x, base, w, h, col, broken, rnd):
    """Tiang kuno: alas, batang, dan kepala tiang (atau puncak patah bergerigi)."""
    sd.rect(x - w * 1.15, base - h * 0.06, x + w * 1.15, base + 2, col)
    sd.rect(x - w * 0.5, base - h, x + w * 0.5, base - h * 0.04, col)
    if broken:
        sd.poly([(x - w * 0.5, base - h), (x - w * 0.12, base - h * 1.07), (x + w * 0.12, base - h * 0.98), (x + w * 0.5, base - h * 1.05),
                 (x + w * 0.5, base - h)], col)
    else:
        sd.rect(x - w * 0.9, base - h * 1.05, x + w * 0.9, base - h, col)


def _arch(sd, x, base, w, h, col):
    """Gerbang batu kuno: dua tiang dan lengkung setengah lingkaran."""
    ph = h * 0.70
    _pillar(sd, x - w * 0.5, base, w * 0.07, ph, col, False, None)
    _pillar(sd, x + w * 0.5, base, w * 0.07, ph, col, False, None)
    cy, r = base - ph, w * 0.5
    pts = [(x + math.cos(math.pi * (1 - i / 20.0)) * r, cy - 0.36 * h * math.sin(math.pi * (1 - i / 20.0)) * (r / (w * 0.5))) for i in range(21)]
    sd.line(pts, col, w * 0.10)
    sd.poly([(x - w * 0.07, cy - 0.36 * h), (x + w * 0.07, cy - 0.36 * h), (x + w * 0.05, cy - 0.36 * h - w * 0.07), (x - w * 0.05, cy - 0.36 * h - w * 0.07)], col)


def _apply_glows(layer, items):
    """Cahaya lembut di atas lapisan latar (kristal, jamur, gerbang): items = [(lapisan, x, y, jari-jari, warna, kekuatan)]."""
    for _, gx, gy, gr, gc, ga in items:
        spr = _glow(gr, gc, ga)
        tmp = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        tmp.paste(spr, (int(gx - spr.width / 2.0), int(gy - spr.height / 2.0)))
        layer = Image.alpha_composite(layer, tmp)
    return layer


def _build_layers(setting, tm, W, H, gy, pal, seed, colorful=False):
    """-> (langit RGB, lapisan jauh RGBA, lapisan dekat RGBA, (moon_x, moon_y) | None). Lapisan selebar 1,12 W (parallax).
    colorful (mode warna fairy / fantasy): batang cokelat + sorot tajuk pada pohon."""
    rnd = random.Random(seed)
    Wp, g = int(W * 1.12), int(gy * H)
    far = _SD(Wp, H, 2)
    near = _SD(Wp, H, 2)
    farc, nearc, grc = pal["far"] + (255,), pal["near"] + (255,), pal["ground"] + (255,)
    kf = dict(trunk=_mix((126, 86, 54), pal["far"], 0.28) + (255,), hi=_mix(pal["far"], (255, 250, 190), 0.30) + (255,)) if colorful else {}
    kn = dict(trunk=_mix((100, 64, 40), pal["near"], 0.22) + (255,), hi=_mix(pal["near"], (255, 250, 190), 0.28) + (255,)) if colorful else {}
    win = (255, 205, 110, 255) if tm != "blood_moon" else (255, 120, 60, 255)
    moon = None
    glows = []
    if setting in papua.SETTINGS:
        wall = papua.backdrop(setting, far, near, W, Wp, H, g, rnd)
        return wall, far.out(), near.out(), None
    indoor = setting in INDOOR
    if not indoor:
        sky = ImageOps.colorize(Image.linear_gradient("L").resize((W, H), Image.BILINEAR), pal["sky"][0], pal["sky"][1])
        sd = ImageDraw.Draw(sky)
        if pal["stars"]:
            for _ in range(int(W * H / 5200)):
                x, y = rnd.randint(0, W - 1), rnd.randint(0, int(H * 0.5))
                b = rnd.randint(110, 230)
                sd.point((x, y), fill=(b, b, min(255, b + 15)))
        mx, my = rnd.choice((0.74, 0.26)) * W, 0.17 * H
        r = int(0.075 * W)
        if setting == "cliff":                                   # bulan purnama besar di atas tebing, tempat serigala menengadah melolong
            mx, my, r = 0.70 * W, 0.25 * H, int(0.15 * W)
        moon = (mx / W, my / H)
        sky.paste(_glow(r * 5, pal["glow"], 0.55), (int(mx - r * 5), int(my - r * 5)), _glow(r * 5, pal["glow"], 0.55))
        disc = _SD(r * 2 + 8, r * 2 + 8, 3)
        disc.dot(r + 4, r + 4, r, pal["moon"] + (255,))
        for _ in range(0 if pal.get("sun") else 7):
            cx, cy, cr = rnd.uniform(0.3, 1.7) * r, rnd.uniform(0.3, 1.7) * r, rnd.uniform(0.08, 0.2) * r
            if (cx - r) ** 2 + (cy - r) ** 2 < (r * 0.8) ** 2:
                disc.dot(cx + 4, cy + 4, cr, _mix(pal["moon"], pal["sky"][1], 0.22) + (255,))
        d = disc.out()
        sky.paste(d, (int(mx - r - 4), int(my - r - 4)), d)
        if tm in ("day", "dawn") or (tm == "dusk" and setting in GENRE_SETTINGS["fairy"]):       # awan kertas: gumpalan bulat datar
            cl = Image.new("L", (W, H), 0)
            cd = ImageDraw.Draw(cl)
            for _ in range(5):
                cx, cy, cw_ = rnd.randint(-60, W), rnd.randint(int(H * 0.08), int(H * 0.34)), rnd.randint(int(W * 0.18), int(W * 0.34))
                for j in range(4):
                    rr = cw_ * (0.22 + 0.1 * (j % 2))
                    cd.ellipse([cx + j * cw_ * 0.27 - rr, cy - rr * 0.6, cx + j * cw_ * 0.27 + rr, cy + rr * 0.6], fill=170)
                cd.rectangle([cx - cw_ * 0.1, cy, cx + cw_ * 1.0, cy + cw_ * 0.12], fill=170)
            cl = cl.filter(ImageFilter.GaussianBlur(2))
            sky = Image.composite(Image.new("RGB", (W, H), _mix(pal["sky"][1], (255, 255, 255), 0.55)), sky, cl)
        if tm == "storm":
            cl = Image.new("L", (W, H), 0)
            cd = ImageDraw.Draw(cl)
            for _ in range(9):
                cx, cy = rnd.randint(-100, W), rnd.randint(0, int(H * 0.38))
                cd.ellipse([cx, cy, cx + rnd.randint(300, 700), cy + rnd.randint(60, 150)], fill=rnd.randint(70, 130))
            cl = cl.filter(ImageFilter.GaussianBlur(40))
            sky = Image.composite(Image.new("RGB", (W, H), _mix(pal["sky"][0], pal["sky"][1], 0.9)), sky, cl)
    else:
        sky = Image.new("RGB", (W, H), (4, 5, 7))

    if setting == "forest":
        for i in range(26):
            _conifer(far, rnd.uniform(0, Wp), g + 0.01 * H, rnd.uniform(0.15, 0.27) * H, farc, rnd)
        _ground_band(far, Wp, H, g, grc, rnd)
        for x in (0.02, 0.17, 0.90, 1.04):
            _dead_tree(near, x * Wp, H * 0.80, rnd.uniform(0.62, 0.80) * H, nearc, rnd)
        _ground_band(near, Wp, H, g + 0.045 * H, nearc, rnd, 0.02)
    elif setting == "house":
        _ground_band(far, Wp, H, g - 0.02 * H, farc, rnd, 0.01)
        _house(far, 0.52 * Wp, g, 0.30 * Wp, 0.17 * H, farc, win, rnd)
        _dead_tree(far, 0.22 * Wp, g, 0.34 * H, farc, rnd, 5)
        for i in range(18):
            x = 0.0 + i * Wp / 18.0
            far.rect(x, g - 0.045 * H, x + 5, g + 0.005 * H, nearc)
            far.poly([(x - 1, g - 0.045 * H), (x + 2.5, g - 0.06 * H), (x + 6, g - 0.045 * H)], nearc)
        far.rect(0, g - 0.03 * H, Wp, g - 0.02 * H, nearc)
        _dead_tree(near, 0.05 * Wp, H * 0.80, 0.7 * H, nearc, rnd)
        _ground_band(near, Wp, H, g + 0.045 * H, nearc, rnd, 0.015)
    elif setting == "graveyard":
        for i in range(22):
            _tombstone(far, rnd.uniform(0, Wp), g + 0.005 * H, rnd.uniform(0.03, 0.06) * W, rnd.uniform(0.04, 0.085) * H, farc, rnd.random() < 0.3)
        far.rect(0.62 * Wp, g - 0.13 * H, 0.74 * Wp, g, farc)
        far.poly([(0.61 * Wp, g - 0.13 * H), (0.68 * Wp, g - 0.22 * H), (0.75 * Wp, g - 0.13 * H)], farc)
        _dead_tree(far, 0.25 * Wp, g, 0.36 * H, farc, rnd, 5)
        _ground_band(far, Wp, H, g + 0.005 * H, grc, rnd, 0.008)
        for x, w_, h_, c_ in ((0.08, 0.13, 0.20, True), (0.9, 0.12, 0.17, False), (0.4, 0.09, 0.10, False)):
            _tombstone(near, x * Wp, g + 0.07 * H, w_ * W, h_ * H, nearc, c_)
        _ground_band(near, Wp, H, g + 0.065 * H, nearc, rnd, 0.015)
        for i in range(10):                                         # pagar besi
            x = 0.5 * Wp + i * 0.045 * Wp
            near.rect(x, g + 0.0 * H, x + 4, g + 0.075 * H, nearc)
            near.poly([(x - 2, g), (x + 2, g - 0.02 * H), (x + 6, g)], nearc)
    elif setting == "village":
        _ground_band(far, Wp, H, g, grc, rnd, 0.006)
        for i in range(6):
            x = (0.03 + i * 0.17) * Wp
            w_, h_ = rnd.uniform(0.10, 0.14) * W, rnd.uniform(0.07, 0.10) * H
            far.rect(x, g - h_, x + w_, g + 0.005 * H, farc)
            far.poly([(x - w_ * 0.08, g - h_), (x + w_ / 2, g - h_ * 1.7), (x + w_ * 1.08, g - h_)], farc)
            if rnd.random() < 0.7:
                far.rect(x + w_ * 0.4, g - h_ * 0.7, x + w_ * 0.6, g - h_ * 0.35, win)
        for x in (0.02, 0.93):
            h_ = 0.6 * H
            near.line([(x * Wp, H * 0.8), (x * Wp + 14, H * 0.8 - h_ * 0.55), (x * Wp + 6, H * 0.8 - h_)], nearc, 0.012 * W)
            for a in range(-3, 4):
                near.line([(x * Wp + 6, H * 0.8 - h_), (x * Wp + 6 + a * 0.05 * W, H * 0.8 - h_ - (0.04 - abs(a) * 0.01) * H + 0.04 * H)], nearc, 0.008 * W)
        _ground_band(near, Wp, H, g + 0.045 * H, nearc, rnd, 0.015)
    elif setting == "road":
        _ground_band(far, Wp, H, g - 0.01 * H, farc, rnd, 0.012)
        for i in range(16):
            _conifer(far, rnd.uniform(0, Wp), g, rnd.uniform(0.12, 0.2) * H, farc, rnd)
        for x, sc_ in ((0.12, 1.0), (0.74, 0.85)):
            px = x * Wp
            far.rect(px - 3, g - 0.40 * H * sc_, px + 3, g, nearc)
            far.rect(px - 0.04 * W, g - 0.38 * H * sc_, px + 0.04 * W, g - 0.372 * H * sc_, nearc)
        road_c = _mix(pal["ground"], pal["far"], 0.5) + (255,)
        near.poly([(0.30 * Wp, g), (0.62 * Wp, g), (Wp * 1.05, H), (0.0, H)], road_c)
        for i in range(6):
            t0, t1 = i / 6.0, (i + 0.55) / 6.0
            y0, y1 = g + (H - g) * t0 ** 1.6, g + (H - g) * t1 ** 1.6
            w0, w1 = 0.004 + 0.02 * t0, 0.004 + 0.02 * t1
            near.poly([(0.46 * Wp - w0 * Wp, y0), (0.46 * Wp + w0 * Wp, y0), (0.46 * Wp + w1 * Wp, y1), (0.46 * Wp - w1 * Wp, y1)],
                      _mix(pal["glow"], pal["ground"], 0.6) + (255,))
    elif setting == "tale_forest":
        _hills(far, Wp, H, g - 0.02 * H, 0.07 * H, _mix(pal["far"], pal["sky"][1], 0.45) + (255,), rnd)
        for i in range(13):
            _leaf_tree(far, rnd.uniform(0, Wp), g + 0.008 * H, rnd.uniform(0.20, 0.34) * H, farc, rnd, **kf)
        _ground_band(far, Wp, H, g, grc, rnd, 0.006)
        for x in (0.04, 0.20, 0.88, 1.03):
            _leaf_tree(near, x * Wp, H * 0.84, rnd.uniform(0.62, 0.84) * H, nearc, rnd, **kn)
        _ground_band(near, Wp, H, g + 0.05 * H, nearc, rnd, 0.015)
        _grass(near, Wp, g + 0.05 * H, nearc, rnd, 0.012 * H, 0.03 * H)
    elif setting == "castle":
        _hills(far, Wp, H, g - 0.01 * H, 0.10 * H, _mix(pal["far"], pal["sky"][1], 0.5) + (255,), rnd)
        _castle(far, 0.44 * Wp, g, 0.36 * Wp, 0.50 * H, farc, win)
        for i in range(7):
            _leaf_tree(far, rnd.choice((rnd.uniform(0.0, 0.34), rnd.uniform(0.82, 1.0))) * Wp, g + 0.006 * H, rnd.uniform(0.16, 0.26) * H, farc, rnd, False, **kf)
        _ground_band(far, Wp, H, g, grc, rnd, 0.004)
        far.poly([(0.585 * Wp, g), (0.635 * Wp, g), (0.84 * Wp, H), (0.36 * Wp, H)], _mix(pal["ground"], pal["glow"], 0.22) + (255,))      # jalan menuju gerbang
        _ground_band(near, Wp, H, H * 0.935, nearc, rnd, 0.006)
        _grass(near, Wp, H * 0.935, nearc, rnd, 0.015 * H, 0.04 * H, 8)
    elif setting == "kampung":
        for i in range(5):                                                       # gunung di kejauhan
            xm, hh, ww = (0.08 + i * 0.22 + rnd.uniform(-0.05, 0.05)) * Wp, rnd.uniform(0.16, 0.28) * H, rnd.uniform(0.14, 0.22) * Wp
            far.poly([(xm - ww, g), (xm, g - hh), (xm + ww, g)], _mix(pal["far"], pal["sky"][1], 0.5) + (255,))
        _hills(far, Wp, H, g - 0.012 * H, 0.03 * H, farc, rnd)
        for i in range(3):
            _stilt_house(far, (0.10 + i * 0.30 + rnd.uniform(-0.03, 0.03)) * Wp, g, rnd.uniform(0.11, 0.15) * W, rnd.uniform(0.10, 0.14) * H, farc, win, rnd)
        for x in (0.30, 0.62, 0.88):
            _palm(far, x * Wp, g, rnd.uniform(0.22, 0.32) * H, farc, rnd, trunk=kf.get("trunk"))
        _ground_band(far, Wp, H, g, grc, rnd, 0.005)
        for x in (0.03, 0.93):
            _palm(near, x * Wp, H * 0.84, 0.66 * H, nearc, rnd, trunk=kn.get("trunk"))
        _ground_band(near, Wp, H, g + 0.05 * H, nearc, rnd, 0.012)
        _grass(near, Wp, g + 0.05 * H, nearc, rnd, 0.012 * H, 0.03 * H)
    elif setting == "meadow":
        _hills(far, Wp, H, g - 0.06 * H, 0.10 * H, _mix(pal["far"], pal["sky"][1], 0.55) + (255,), rnd)
        _hills(far, Wp, H, g - 0.02 * H, 0.07 * H, farc, rnd)
        for i in range(4):
            _leaf_tree(far, rnd.uniform(0, Wp), g, rnd.uniform(0.12, 0.20) * H, farc, rnd, False, **kf)
        _ground_band(far, Wp, H, g, grc, rnd, 0.005)
        _ground_band(near, Wp, H, g + 0.07 * H, nearc, rnd, 0.01)
        _grass(near, Wp, g + 0.07 * H, nearc, rnd, 0.015 * H, 0.045 * H, 8)
        for i in range(30):
            near.dot(rnd.uniform(0, Wp), rnd.uniform(g + 0.10 * H, 0.96 * H), rnd.uniform(2.0, 4.5),
                     rnd.choice(((255, 130, 160, 255), (255, 226, 120, 255), (255, 255, 255, 255))))
    elif setting == "mountain":
        snow = _mix(pal["fog"], (255, 255, 255), 0.6) + (255,)
        back = _mix(pal["far"], pal["sky"][1], 0.55) + (255,)
        for i in range(4):
            _mountain(far, (0.12 + i * 0.28 + rnd.uniform(-0.04, 0.04)) * Wp, g, rnd.uniform(0.22, 0.30) * Wp, rnd.uniform(0.36, 0.52) * H, back, snow, rnd)
        for i in range(3):
            _mountain(far, (0.18 + i * 0.36 + rnd.uniform(-0.05, 0.05)) * Wp, g + 0.01 * H, rnd.uniform(0.24, 0.34) * Wp, rnd.uniform(0.26, 0.40) * H, farc, snow, rnd)
        for i in range(14):
            _conifer(far, rnd.uniform(0, Wp), g + 0.012 * H, rnd.uniform(0.08, 0.15) * H, farc, rnd, trunk=kf.get("trunk"))
        _ground_band(far, Wp, H, g, grc, rnd, 0.006)
        near.poly([(0, H), (0, 0.50 * H), (0.07 * Wp, 0.58 * H), (0.12 * Wp, 0.56 * H), (0.19 * Wp, 0.70 * H), (0.25 * Wp, H)], nearc)
        near.poly([(Wp, H), (Wp, 0.58 * H), (0.93 * Wp, 0.64 * H), (0.88 * Wp, 0.62 * H), (0.82 * Wp, 0.74 * H), (0.78 * Wp, H)], nearc)
        _conifer(near, 0.04 * Wp, 0.62 * H, 0.34 * H, nearc, rnd, trunk=kn.get("trunk"))
        _ground_band(near, Wp, H, g + 0.06 * H, nearc, rnd, 0.015)
        _grass(near, Wp, g + 0.06 * H, nearc, rnd, 0.012 * H, 0.03 * H)
    elif setting == "cliff":
        # tebing berbatu: punggungan gunung jauh, lembah berkabut, dataran batu bergerigi dengan bibir tebing curam di kanan
        for k_, (yb_, hm_, tt_) in enumerate(((g - 0.04 * H, 0.30 * H, 0.62), (g - 0.01 * H, 0.22 * H, 0.40))):
            rdg = [(-10, H)]
            x_ = -10.0
            while x_ < Wp + 40:
                rdg.append((x_, yb_ - hm_ * rnd.uniform(0.25, 1.0) * (0.55 + 0.45 * math.sin(x_ / Wp * (5.0 + 2 * k_) + k_ * 1.7))))
                x_ += rnd.uniform(0.03, 0.07) * Wp
            rdg.append((Wp + 40, H))
            far.poly(rdg, _mix(pal["far"], pal["sky"][1], tt_) + (255,))
        mist = _mix(pal["fog"], pal["sky"][1], 0.35)
        back_ = _mix(pal["far"], pal["sky"][1], 0.45)
        for i_ in range(6):                                      # lembah berkabut: makin ke bawah makin pucat
            y0_ = g + (0.02 + 0.045 * i_) * H
            far.poly([(0, y0_), (Wp, y0_), (Wp, H), (0, H)], _mix(back_, mist, 0.18 + 0.12 * i_) + (255,))
        xe = 0.84 * Wp
        dk = _mix(pal["ground"], (0, 0, 0), 0.35) + (255,)
        lit = _mix(pal["ground"], pal["glow"], 0.16) + (255,)
        edge = []
        x_ = -10.0
        while x_ < xe:
            edge.append((x_, g + rnd.uniform(-0.010, 0.006) * H - (0.012 * H if rnd.random() < 0.18 else 0.0)))
            x_ += rnd.uniform(0.02, 0.05) * Wp
        lip = [(xe, g - 0.004 * H), (xe + 0.025 * Wp, g + 0.012 * H), (xe + 0.012 * Wp, g + 0.10 * H), (xe + 0.045 * Wp, g + 0.19 * H),
               (xe + 0.02 * Wp, g + 0.30 * H), (xe + 0.06 * Wp, H)]
        far.poly([(0, H)] + edge + lip, grc)
        for i_ in range(46):                                     # bidang batu: sisi terang (menghadap bulan) dan sisi gelap
            bx_, by_ = rnd.uniform(0.0, 0.86) * Wp, rnd.uniform(g + 0.02 * H, 0.97 * H)
            bw_, bh_ = rnd.uniform(0.03, 0.09) * Wp, rnd.uniform(0.02, 0.07) * H
            far.poly([(bx_, by_), (bx_ + bw_ * 0.6, by_ - bh_ * 0.4), (bx_ + bw_, by_ + bh_ * 0.1), (bx_ + bw_ * 0.7, by_ + bh_), (bx_ + bw_ * 0.1, by_ + bh_ * 0.8)],
                     lit if i_ % 3 == 0 else dk if i_ % 3 == 1 else grc)
        for i_ in range(12):                                     # retakan batu memanjang ke bawah
            cx_, cy_ = rnd.uniform(0.02, 0.84) * Wp, g + rnd.uniform(0.03, 0.20) * H
            far.line([(cx_, cy_), (cx_ + rnd.uniform(-0.015, 0.015) * Wp, cy_ + 0.06 * H), (cx_ + rnd.uniform(-0.02, 0.02) * Wp, cy_ + rnd.uniform(0.10, 0.22) * H)], dk, 3)
        far.line(edge, lit, max(2.0, 0.003 * H))                 # cahaya bulan menyapu tepi atas batu
        for fx_ in (0.06, 0.13, 0.52, 0.60, 0.72):               # batu-batu di dataran (tidak di titik berdirinya tokoh)
            bw_, bh_ = rnd.uniform(0.025, 0.05) * Wp, rnd.uniform(0.02, 0.045) * H
            bx_ = fx_ * Wp
            far.poly([(bx_ - bw_, g + 0.006 * H), (bx_ - bw_ * 0.8, g - bh_ * 0.6), (bx_ - bw_ * 0.2, g - bh_), (bx_ + bw_ * 0.5, g - bh_ * 0.8),
                      (bx_ + bw_, g - bh_ * 0.2), (bx_ + bw_ * 1.1, g + 0.006 * H)], grc)
        _dead_tree(far, 0.07 * Wp, g + 0.004 * H, 0.30 * H, farc, rnd, 5)
        _dead_tree(far, 0.80 * Wp, g + 0.002 * H, 0.22 * H, farc, rnd, 5)
        near.poly([(0, H), (0, 0.82 * H), (0.05 * Wp, 0.86 * H), (0.10 * Wp, 0.84 * H), (0.17 * Wp, 0.92 * H), (0.24 * Wp, H)], nearc)
        near.poly([(Wp, H), (Wp, 0.88 * H), (0.94 * Wp, 0.92 * H), (0.89 * Wp, 0.90 * H), (0.84 * Wp, 0.96 * H), (0.80 * Wp, H)], nearc)
    elif setting == "magic_forest":
        _hills(far, Wp, H, g - 0.02 * H, 0.07 * H, _mix(pal["far"], pal["sky"][1], 0.4) + (255,), rnd)
        for i in range(16):
            _leaf_tree(far, rnd.uniform(0, Wp), g + 0.008 * H, rnd.uniform(0.24, 0.40) * H, farc, rnd, **kf)
        for i in range(46):                                                       # titik cahaya melayang di antara pepohonan
            far.dot(rnd.uniform(0, Wp), rnd.uniform(0.20, 0.60) * H, rnd.uniform(1.5, 3.5), pal["glow"] + (215,))
        _ground_band(far, Wp, H, g, grc, rnd, 0.006)
        for x in (0.03, 0.20, 0.90, 1.04):
            _leaf_tree(near, x * Wp, H * 0.86, rnd.uniform(0.66, 0.90) * H, nearc, rnd, **kn)
        _ground_band(near, Wp, H, g + 0.05 * H, nearc, rnd, 0.015)
        _grass(near, Wp, g + 0.05 * H, nearc, rnd, 0.012 * H, 0.03 * H)
        mcols = ((120, 236, 255), (255, 140, 230), (170, 150, 255))
        for i in range(9):
            mx_, my_, mh_ = rnd.uniform(0.04, 0.96) * Wp, rnd.uniform(g + 0.09 * H, 0.95 * H), rnd.uniform(0.03, 0.06) * H
            _mushroom(near, mx_, my_, mh_, mcols[i % 3])
            glows.append(("near", mx_, my_ - mh_ * 0.9, mh_ * 3.2, mcols[i % 3], 0.55))
    elif setting == "glow_cave":
        sky = ImageOps.colorize(Image.linear_gradient("L").resize((W, H), Image.BILINEAR), (2, 8, 16), (8, 34, 50))
        cfar, cnear, cgr = (8, 24, 40, 255), (3, 10, 18, 255), (6, 18, 30, 255)
        ccols = ((90, 240, 235), (190, 130, 255), (255, 130, 215))
        for i in range(30):
            x = rnd.uniform(0, Wp)
            far.poly([(x - 16, -2), (x + 16, -2), (x + rnd.uniform(-4, 4), rnd.uniform(0.04, 0.22) * H)], cfar)
        _ground_band(far, Wp, H, g + 0.01 * H, cgr, rnd, 0.015)
        for i in range(7):
            cx_, hh_ = rnd.uniform(0.04, 0.96) * Wp, rnd.uniform(0.10, 0.20) * H
            col = ccols[i % 3]
            _crystal(far, cx_, g + 0.012 * H, hh_, _mix(col, (6, 12, 30), 0.55) + (255,), col + (255,), rnd)
            glows.append(("far", cx_, g - hh_ * 0.4, hh_ * 1.6, col, 0.5))
        glows.append(("far", 0.5 * Wp, g + 0.05 * H, 0.38 * Wp, (80, 220, 230), 0.22))
        for i in range(16):
            x = rnd.uniform(0, Wp)
            near.poly([(x - 20, -2), (x + 20, -2), (x + rnd.uniform(-4, 4), rnd.uniform(0.10, 0.30) * H)], cnear)
        _ground_band(near, Wp, H, g + 0.07 * H, cnear, rnd, 0.02)
        for x, base_, hh_, ci in ((0.06 * Wp, 0.95 * H, 0.30 * H, 0), (0.94 * Wp, 0.95 * H, 0.26 * H, 1), (0.24 * Wp, g + 0.10 * H, 0.12 * H, 2), (0.80 * Wp, g + 0.10 * H, 0.14 * H, 0)):
            col = ccols[ci]
            _crystal(near, x, base_, hh_, _mix(col, (4, 8, 20), 0.6) + (255,), col + (255,), rnd)
            glows.append(("near", x, base_ - hh_ * 0.45, hh_ * 1.5, col, 0.5))
    elif setting == "ruins":
        _hills(far, Wp, H, g - 0.03 * H, 0.08 * H, _mix(pal["far"], pal["sky"][1], 0.5) + (255,), rnd)
        _arch(far, 0.50 * Wp, g, 0.22 * Wp, 0.34 * H, farc)
        for i, x in enumerate((0.14, 0.26, 0.74, 0.88)):
            _pillar(far, x * Wp, g, 0.035 * Wp, rnd.uniform(0.14, 0.30) * H, farc, i % 2 == 0, rnd)
        for i in range(6):
            _leaf_tree(far, rnd.choice((rnd.uniform(0.0, 0.30), rnd.uniform(0.70, 1.0))) * Wp, g + 0.006 * H, rnd.uniform(0.14, 0.24) * H, farc, rnd, False, **kf)
        _ground_band(far, Wp, H, g, grc, rnd, 0.006)
        glows.append(("far", 0.50 * Wp, g - 0.10 * H, 0.14 * Wp, pal["glow"], 0.40))
        _pillar(near, 0.05 * Wp, H * 0.94, 0.05 * Wp, 0.62 * H, nearc, True, rnd)
        _pillar(near, 0.95 * Wp, H * 0.94, 0.05 * Wp, 0.50 * H, nearc, True, rnd)
        for i in range(6):
            bx_, bw_ = rnd.uniform(0.10, 0.90) * Wp, rnd.uniform(0.02, 0.05) * Wp
            by_ = rnd.uniform(g + 0.08 * H, 0.94 * H)
            near.poly([(bx_ - bw_, by_), (bx_ - bw_ * 0.4, by_ - bw_ * 0.8), (bx_ + bw_, by_ - bw_ * 0.5), (bx_ + bw_ * 1.2, by_)], nearc)
        _ground_band(near, Wp, H, g + 0.06 * H, nearc, rnd, 0.015)
        _grass(near, Wp, g + 0.06 * H, nearc, rnd, 0.012 * H, 0.03 * H)
    elif setting in ("classroom", "library", "lab"):
        wall, floor, wood = pal["far"] + (255,), pal["ground"] + (255,), pal["near"] + (255,)
        trim = _mix(pal["far"], (0, 0, 0), 0.22) + (255,)
        sky = Image.new("RGB", (W, H), pal["far"])
        far.rect(0, 0, Wp, g, wall)
        far.rect(0, g, Wp, H, floor)
        far.rect(0, g - 0.012 * H, Wp, g + 0.006 * H, trim)
        for k_ in range(7):                                                       # garis papan lantai
            yy_ = g + (0.03 + 0.05 * k_) * H
            far.line([(0, yy_), (Wp, yy_)], _mix(pal["ground"], (0, 0, 0), 0.10) + (255,), 2)

        def pane(x0, y0, x1, y1):
            far.rect(x0 - 7, y0 - 7, x1 + 7, y1 + 7, wood)
            for k2 in range(8):
                far.rect(x0, y0 + (y1 - y0) * k2 / 8.0, x1, y0 + (y1 - y0) * (k2 + 1) / 8.0 + 1, _mix(pal["sky"][0], pal["sky"][1], k2 / 7.0) + (255,))
            far.line([((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1)], wood, 5)
            far.line([(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)], wood, 5)

        if setting == "classroom":
            bx0, by0, bx1, by1 = 0.07 * W, 0.12 * H, 0.60 * W, 0.44 * H
            far.rect(bx0 - 9, by0 - 9, bx1 + 9, by1 + 9, wood)
            far.rect(bx0, by0, bx1, by1, (44, 92, 76, 255))
            far.rect(bx0 - 9, by1 + 9, bx1 + 9, by1 + 16, wood)
            chalk = (240, 240, 228, 255)
            for k2 in range(3):                                                   # tulisan kapur
                yy_ = by0 + (0.06 + 0.05 * k2) * H
                far.line([(bx0 + 0.04 * W, yy_), (bx0 + (0.20 + 0.08 * (k2 % 2)) * W, yy_)], chalk, 3)
            cx_, cy_, r_ = bx0 + 0.40 * W, by0 + 0.16 * H, 0.055 * W
            far.line([(cx_ + r_ * math.cos(math.radians(a)), cy_ + r_ * math.sin(math.radians(a))) for a in range(0, 375, 15)], chalk, 3)
            far.line([(cx_ + r_, cy_), (cx_ + r_ + 0.07 * W, cy_)], chalk, 3)
            far.line([(cx_ + r_ + 0.055 * W, cy_ - 0.012 * H), (cx_ + r_ + 0.07 * W, cy_), (cx_ + r_ + 0.055 * W, cy_ + 0.012 * H)], chalk, 3)
            pane(0.70 * W, 0.11 * H, 0.94 * W, 0.42 * H)
            far.dot(0.655 * W, 0.075 * H, 0.025 * W, trim)                          # jam dinding
            far.dot(0.655 * W, 0.075 * H, 0.021 * W, (250, 250, 240, 255))
            far.line([(0.655 * W, 0.075 * H), (0.655 * W, 0.075 * H - 0.016 * W)], (40, 40, 48, 255), 2)
            far.line([(0.655 * W, 0.075 * H), (0.655 * W + 0.011 * W, 0.075 * H)], (40, 40, 48, 255), 2)
            far.poly([(0.70 * W, g), (0.94 * W, g), (1.02 * W, H), (0.58 * W, H)], _mix(pal["ground"], pal["glow"], 0.25) + (255,))       # cahaya jendela di lantai
            for x0_ in (0.0, 0.84 * Wp):                                          # meja siswa di tepi layar
                near.rect(x0_, 0.86 * H, x0_ + 0.16 * Wp, 0.89 * H, wood)
                near.rect(x0_ + 0.02 * Wp, 0.89 * H, x0_ + 0.03 * Wp, H, wood)
                near.rect(x0_ + 0.13 * Wp, 0.89 * H, x0_ + 0.14 * Wp, H, wood)
                near.rect(x0_ + 0.03 * Wp, 0.835 * H, x0_ + 0.08 * Wp, 0.86 * H, (196, 70, 70, 255))
        elif setting == "library":
            bcols = ((200, 70, 70), (70, 120, 200), (80, 160, 100), (230, 180, 70), (150, 90, 170), (60, 150, 160))
            inner = _mix(pal["near"], (0, 0, 0), 0.35) + (255,)
            rh = (g - 0.10 * H) / 5.0
            for sx in (0.03, 0.35, 0.67):
                x0_, x1_ = sx * Wp, (sx + 0.29) * Wp
                far.rect(x0_ - 5, 0.05 * H, x1_ + 5, g, wood)
                far.rect(x0_, 0.07 * H, x1_, g - 0.012 * H, inner)
                for r2 in range(5):
                    yb_ = 0.07 * H + (r2 + 1) * (g - 0.012 * H - 0.07 * H) / 5.0
                    ya_ = yb_ - (g - 0.012 * H - 0.07 * H) / 5.0
                    x_ = x0_ + 4
                    while x_ < x1_ - 14:
                        bw_ = rnd.uniform(0.007, 0.015) * Wp
                        bh_ = (yb_ - ya_ - 6) * rnd.uniform(0.62, 0.96)
                        far.rect(x_, yb_ - bh_, x_ + bw_, yb_, rnd.choice(bcols) + (255,))
                        x_ += bw_ + 1.5
                    far.rect(x0_, yb_, x1_, yb_ + 5, wood)
            for k2, c_ in enumerate(bcols[:3]):                                   # tumpukan buku di depan
                near.rect(0.02 * Wp, H - 0.045 * H * (k2 + 1), 0.11 * Wp, H - 0.045 * H * k2 - 2, c_ + (255,))
            near.rect(0.90 * Wp, 0.88 * H, 0.95 * Wp, H, (176, 104, 72, 255))     # pot tanaman
            for a in range(-3, 4):
                near.line([(0.925 * Wp, 0.88 * H), (0.925 * Wp + a * 0.025 * Wp, 0.72 * H - abs(a) * 0.01 * H)], (60, 140, 84, 255), 8)
        else:                                                                     # lab
            far.rect(0, 0.30 * H, Wp, g - 0.012 * H, _mix(pal["far"], (150, 200, 220), 0.35) + (255,))
            for x_ in range(0, int(Wp), 64):
                far.line([(x_, 0.30 * H), (x_, g - 0.012 * H)], _mix(pal["far"], (120, 170, 190), 0.4) + (255,), 1.5)
            pcols = ((230, 110, 110), (110, 170, 230), (120, 200, 140), (240, 200, 90), (170, 130, 210))
            for r2 in range(4):                                                   # poster tabel berwarna
                for c2 in range(6):
                    far.rect(0.08 * W + c2 * 0.052 * W, 0.08 * H + r2 * 0.05 * H, 0.08 * W + (c2 + 1) * 0.052 * W - 3, 0.08 * H + (r2 + 1) * 0.05 * H - 3, pcols[(r2 + c2) % 5] + (255,))
            pane(0.64 * W, 0.10 * H, 0.90 * W, 0.34 * H)
            far.rect(0.05 * W, g - 0.09 * H, 0.95 * W, g - 0.075 * H, wood)       # meja lab
            for lx in (0.07, 0.90):
                far.rect(lx * W, g - 0.075 * H, lx * W + 0.03 * W, g + 0.03 * H, wood)
            for i_, x_ in enumerate((0.16, 0.30, 0.46, 0.74)):                    # labu erlenmeyer
                col = ((90, 200, 120), (230, 110, 150), (90, 160, 230), (240, 200, 80))[i_]
                bx_, by_ = x_ * W, g - 0.09 * H
                far.poly([(bx_ - 0.012 * W, by_ - 0.10 * H), (bx_ + 0.012 * W, by_ - 0.10 * H), (bx_ + 0.012 * W, by_ - 0.06 * H),
                          (bx_ + 0.04 * W, by_), (bx_ - 0.04 * W, by_), (bx_ - 0.012 * W, by_ - 0.06 * H)], (225, 240, 248, 255))
                far.poly([(bx_ - 0.026 * W, by_ - 0.035 * H), (bx_ + 0.026 * W, by_ - 0.035 * H), (bx_ + 0.04 * W, by_), (bx_ - 0.04 * W, by_)], col + (255,))
            near.rect(0.86 * Wp, 0.90 * H, Wp, 0.93 * H, wood)
        nimg = near.out()
        lamp = _glow(int(0.40 * W), pal["glow"], 0.16 if tm in ("day", "dawn") else 0.36)
        nimg.paste(lamp, (int(0.5 * W - 0.40 * W), int(0.22 * H - 0.40 * W)), lamp)
        return sky, far.out(), nimg, None
    elif setting == "assembly":
        wood = pal["near"] + (255,)
        dark = _mix(pal["near"], (0, 0, 0), 0.3) + (255,)
        sky = Image.new("RGB", (W, H), pal["far"])
        far.rect(0, 0, Wp, g, pal["far"] + (255,))
        far.rect(0, g, Wp, H, pal["ground"] + (255,))
        for k_ in range(8):                                   # panel dinding
            far.rect((0.04 + k_ * 0.125) * Wp, 0.06 * H, (0.09 + k_ * 0.125) * Wp, g - 0.14 * H, _mix(pal["far"], pal["near"], 0.3) + (255,))
        far.rect(0.20 * Wp, g - 0.14 * H, 0.80 * Wp, g, wood)  # meja pimpinan
        for k_ in range(5):
            far.rect((0.25 + k_ * 0.11) * Wp, g - 0.19 * H, (0.30 + k_ * 0.11) * Wp, g - 0.14 * H, dark)
        far.rect(0.45 * Wp, g - 0.09 * H, 0.55 * Wp, g + 0.02 * H, dark)   # podium
        for r_ in range(2):                                    # deretan kursi anggota
            y_ = (0.82 + 0.09 * r_) * H
            for k_ in range(7):
                x_ = (0.02 + k_ * 0.145 + 0.05 * r_) * Wp
                near.rect(x_, y_, x_ + 0.09 * Wp, y_ + 0.07 * H, dark)
        return sky, far.out(), near.out(), None
    elif setting == "parliament":
        stone = _mix(pal["far"], (255, 255, 255), 0.35) + (255,)
        roof = _mix(pal["near"], (60, 130, 90), 0.5) + (255,)
        far.poly([(0.22 * Wp, g - 0.22 * H), (0.50 * Wp, g - 0.36 * H), (0.78 * Wp, g - 0.22 * H)], roof)
        far.rect(0.18 * Wp, g - 0.22 * H, 0.82 * Wp, g - 0.19 * H, roof)
        far.rect(0.22 * Wp, g - 0.19 * H, 0.78 * Wp, g, _mix(pal["near"], (0, 0, 0), 0.15) + (255,))
        for k_ in range(8):
            far.rect((0.24 + k_ * 0.071) * Wp, g - 0.19 * H, (0.265 + k_ * 0.071) * Wp, g, stone)
        far.line([(0.88 * Wp, g), (0.88 * Wp, g - 0.40 * H)], (120, 120, 128, 255), 4)
        far.rect(0.88 * Wp, g - 0.40 * H, 0.93 * Wp, g - 0.38 * H, (210, 50, 60, 255))
        far.rect(0.88 * Wp, g - 0.38 * H, 0.93 * Wp, g - 0.36 * H, (250, 250, 250, 255))
        _ground_band(far, Wp, H, g, grc, rnd, 0.004)
        _ground_band(near, Wp, H, g + 0.08 * H, _mix((70, 150, 92), pal["sky"][0], 0.15) + (255,), rnd, 0.006)
    elif setting == "campus":
        _hills(far, Wp, H, g - 0.03 * H, 0.08 * H, _mix(pal["far"], pal["sky"][1], 0.5) + (255,), rnd)
        tg = _mix((70, 150, 92), pal["sky"][0], 0.30 if tm in ("night", "dusk") else 0.0) + (255,)
        bx0, bx1, top = 0.16 * Wp, 0.78 * Wp, g - 0.30 * H
        far.rect(bx0, top, bx1, g, _mix(pal["far"], pal["near"], 0.18) + (255,))
        far.rect(bx0 - 0.01 * Wp, top - 0.025 * H, bx1 + 0.01 * Wp, top, pal["near"] + (255,))
        wcol = _mix(pal["sky"][0], pal["sky"][1], 0.5) + (255,)
        for r2 in range(2):
            for c2 in range(9):
                wx_ = bx0 + (0.05 + c2 * 0.065) * Wp
                far.rect(wx_, top + (0.04 + r2 * 0.12) * H, wx_ + 0.04 * Wp, top + (0.10 + r2 * 0.12) * H, wcol)
        far.rect(0.45 * Wp, g - 0.09 * H, 0.51 * Wp, g, pal["near"] + (255,))     # pintu utama
        far.line([(0.84 * Wp, g), (0.84 * Wp, g - 0.42 * H)], (120, 120, 128, 255), 4)      # tiang bendera
        far.rect(0.84 * Wp, g - 0.42 * H, 0.84 * Wp + 0.05 * W, g - 0.40 * H, (210, 50, 60, 255))
        far.rect(0.84 * Wp, g - 0.40 * H, 0.84 * Wp + 0.05 * W, g - 0.38 * H, (250, 250, 250, 255))
        for x in (0.06, 0.11, 0.90, 0.96):
            _leaf_tree(far, x * Wp, g + 0.008 * H, rnd.uniform(0.20, 0.30) * H, tg, rnd, False, **kf)
        _ground_band(far, Wp, H, g, grc, rnd, 0.004)
        _ground_band(near, Wp, H, g + 0.06 * H, tg, rnd, 0.010)
        _grass(near, Wp, g + 0.06 * H, tg, rnd, 0.012 * H, 0.03 * H)
    elif setting == "cave":
        sky = Image.new("RGB", (W, H), _mix(pal["ground"], (0, 0, 0), 0.3))
        for i in range(26):
            x = rnd.uniform(0, Wp)
            hh = rnd.uniform(0.04, 0.2) * H
            far.poly([(x - 14, -2), (x + 14, -2), (x + rnd.uniform(-3, 3), hh)], farc)
        _ground_band(far, Wp, H, g + 0.01 * H, grc, rnd, 0.015)
        for i in range(14):
            x = rnd.uniform(0, Wp)
            hh = rnd.uniform(0.03, 0.12) * H
            near.poly([(x - 16, H), (x + 16, H), (x + rnd.uniform(-3, 3), H - hh - 0.12 * H)], nearc)
        _ground_band(near, Wp, H, g + 0.07 * H, nearc, rnd, 0.02)
    elif setting == "corridor":
        wl, wr, tp, bt = 0.34 * W, 0.66 * W, 0.33 * H, 0.60 * H
        wallc, floorc, ceilc = (22, 28, 28, 255), (11, 13, 13, 255), (15, 19, 19, 255)
        far.poly([(0, 0), (W, 0), (wr, tp), (wl, tp)], ceilc)
        far.poly([(0, 0.02 * H), (wl, tp), (wl, bt), (0, 0.98 * H)], wallc)
        far.poly([(W, 0.02 * H), (wr, tp), (wr, bt), (W, 0.98 * H)], _mix(wallc[:3], (0, 0, 0), 0.12) + (255,))
        far.rect(wl, tp, wr, bt, (8, 10, 10, 255))
        far.poly([(0, 0.98 * H), (wl, bt), (wr, bt), (W, 0.98 * H), (W, H), (0, H)], floorc)
        for side in (-1, 1):
            for f0, f1 in ((0.22, 0.40), (0.55, 0.72)):
                def wp(f, top):
                    x = f * wl if side < 0 else W - f * wl
                    yt, yb = 0.02 * H + f * (tp - 0.02 * H), 0.98 * H - f * (0.98 * H - bt)
                    return x, (yt if top else yb)
                a0, b0, a1, b1 = wp(f0, 1), wp(f0, 0), wp(f1, 1), wp(f1, 0)
                dh = lambda a_, b_: (a_[0], b_[1] - 0.74 * (b_[1] - a_[1]))    # noqa: E731
                far.poly([dh(a0, b0), dh(a1, b1), b1, b0], (5, 6, 6, 255))
                far.poly([dh(a0, b0), (dh(a0, b0)[0], dh(a0, b0)[1] - 3), (dh(a1, b1)[0], dh(a1, b1)[1] - 3), dh(a1, b1)], (34, 42, 42, 255))
        pool = _glow(int(0.5 * W), (150, 175, 160), 0.30)
        nimg = near.out()
        nimg.paste(pool, (int(W / 2 - 0.5 * W), int(0.62 * H - 0.5 * W)), pool)       # genangan cahaya lampu lorong
        return sky, far.out(), nimg, moon
    elif setting == "street":
        _skyline(far, 0, Wp, g - 0.02 * H, 0.10 * H, 0.30 * H, _mix(pal["far"], pal["sky"][1], 0.35) + (255,), win, rnd, 0.10)
        _skyline(far, 0, Wp, g, 0.07 * H, 0.22 * H, farc, win, rnd, 0.18)
        _ground_band(far, Wp, H, g - 0.005 * H, grc, rnd, 0.002)
        near.rect(0, 0, 0.17 * Wp, H, nearc)
        for yy in range(int(0.06 * H), int(0.56 * H), 22):
            for xx in (0.03 * Wp, 0.095 * Wp):
                if rnd.random() < 0.28:
                    near.rect(xx, yy, xx + 9, yy + 13, win)
        for k_ in range(5):                                                    # tangga darurat
            near.line([(0.17 * Wp, 0.16 * H + k_ * 0.085 * H), (0.17 * Wp + 0.07 * W, 0.16 * H + k_ * 0.085 * H + 0.03 * H)], nearc, 3)
        road = _mix(pal["ground"], (0, 0, 0), 0.3) + (255,)
        near.poly([(0, g + 0.02 * H), (Wp, g + 0.02 * H), (Wp, H), (0, H)], road)
        near.rect(0, g + 0.02 * H, Wp, g + 0.032 * H, _mix(pal["far"], pal["glow"], 0.25) + (255,))        # tepi trotoar
        for _ in range(9):                                                      # pantulan genangan
            px_, py_ = rnd.uniform(0, Wp), rnd.uniform(g + 0.05 * H, H * 0.96)
            near.ell(px_ - 0.09 * W, py_, px_ + 0.09 * W, py_ + 0.012 * H, _mix(road[:3], win[:3], 0.22) + (255,))
    elif setting == "alley":
        wl = 0.30 * W
        brick = _mix(pal["far"], pal["glow"], 0.10) + (255,)
        far.rect(wl, 0.18 * H, W - wl, g, _mix(pal["far"], (0, 0, 0), 0.4) + (255,))         # ujung gang
        far.rect(wl + 0.05 * W, 0.30 * H, wl + 0.09 * W, 0.34 * H, win)
        far.poly([(0, 0), (wl, 0.16 * H), (wl, g), (0, 0.93 * H)], brick)
        far.poly([(W, 0), (W - wl, 0.16 * H), (W - wl, g), (W, 0.93 * H)], _mix(brick[:3], (0, 0, 0), 0.25) + (255,))
        far.rect(W, 0, Wp, H, nearc)
        for k_ in range(11):                                                      # garis bata
            f = k_ / 11.0
            far.line([(0, 0.93 * H * f), (wl, 0.16 * H + (g - 0.16 * H) * f)], _mix(brick[:3], (0, 0, 0), 0.35) + (255,), 1.5)
        far.poly([(0, 0.93 * H), (wl, g), (W - wl, g), (W, 0.93 * H), (W, H), (0, H)], grc)
        for k_ in range(4):                                                       # tangga darurat di dinding kiri
            far.line([(0.04 * W, 0.12 * H + k_ * 0.12 * H), (0.22 * W, 0.20 * H + k_ * 0.10 * H)], nearc, 3)
            far.line([(0.04 * W, 0.12 * H + k_ * 0.12 * H), (0.04 * W, 0.20 * H + k_ * 0.12 * H)], nearc, 2)
        for _ in range(5):                                                        # genangan
            px_ = rnd.uniform(0.2, 0.8) * W
            far.ell(px_ - 0.08 * W, g + rnd.uniform(0.02, 0.2) * H, px_ + 0.08 * W, g + rnd.uniform(0.215, 0.23) * H, _mix(grc[:3], pal["glow"], 0.18) + (255,))
        near.rect(0.70 * Wp * 0.93, g + 0.00 * H, 0.70 * Wp * 0.93 + 0.2 * W, g + 0.13 * H, nearc)       # tong sampah
        near.rect(0.70 * Wp * 0.93 - 4, g - 0.01 * H, 0.70 * Wp * 0.93 + 0.2 * W + 4, g + 0.01 * H, nearc)
        _ground_band(near, Wp, H, g + 0.11 * H, nearc, rnd, 0.004)
    elif setting == "rooftop":
        _skyline(far, 0, Wp, g - 0.015 * H, 0.05 * H, 0.18 * H, _mix(pal["far"], pal["sky"][1], 0.3) + (255,), win, rnd, 0.12)
        far.rect(0.62 * Wp, g - 0.30 * H, 0.74 * Wp, g - 0.20 * H, farc)                        # tangki air
        far.poly([(0.61 * Wp, g - 0.30 * H), (0.68 * Wp, g - 0.34 * H), (0.75 * Wp, g - 0.30 * H)], farc)
        for lx in (0.63, 0.73):
            far.rect(lx * Wp, g - 0.20 * H, lx * Wp + 4, g, farc)
        far.rect(0.14 * Wp, g - 0.34 * H, 0.14 * Wp + 3, g, farc)
        for k_ in range(3):
            far.rect(0.14 * Wp - 12, g - 0.32 * H + k_ * 0.03 * H, 0.14 * Wp + 15, g - 0.31 * H + k_ * 0.03 * H, farc)
        far.rect(0, g - 0.012 * H, Wp, H, grc)
        near.rect(0, g + 0.05 * H, Wp, H, nearc)
        near.rect(0, g + 0.045 * H, Wp, g + 0.055 * H, _mix(pal["far"], pal["glow"], 0.3) + (255,))        # bibir tembok
        near.rect(0.78 * Wp, g - 0.02 * H, 0.90 * Wp, g + 0.05 * H, nearc)                       # cerobong ventilasi
    elif setting == "office":
        sky = Image.new("RGB", (W, H), (5, 6, 9))
        far.rect(0, 0, Wp, g, (23, 25, 31, 255))
        far.rect(0, g, Wp, H, (10, 10, 13, 255))
        far.rect(0, g - 0.012 * H, Wp, g + 0.004 * H, (16, 17, 22, 255))
        wx0, wy0, wx1, wy1 = 0.50 * W, 0.08 * H, 0.94 * W, 0.46 * H
        far.rect(wx0 - 8, wy0 - 8, wx1 + 8, wy1 + 8, (6, 6, 8, 255))
        far.rect(wx0, wy0, wx1, wy1, _mix(pal["sky"][1], (90, 100, 120), 0.5) + (255,))
        _skyline(far, wx0, wx1, wy1, 0.06 * H, 0.22 * H, (14, 17, 24, 255), win, rnd, 0.16, False)
        for k_ in range(9):                                                           # kerai jendela
            yy = wy0 + k_ * (wy1 - wy0) / 9.0
            far.rect(wx0, yy, wx1, yy + (wy1 - wy0) / 9.0 * 0.28, (9, 9, 12, 255))
        far.poly([(wx0, wy1 + 10), (wx1, wy1 + 10), (wx1 + 0.15 * W, H), (wx0 - 0.30 * W, H)], (30, 33, 42, 255))     # cahaya jendela di lantai
        for k_ in range(5):
            xx = wx0 - 0.20 * W + k_ * 0.14 * W
            far.poly([(xx, g + 0.03 * H), (xx + 0.05 * W, g + 0.03 * H), (xx + 0.15 * W, H), (xx + 0.08 * W, H)], (10, 10, 13, 255))
        far.rect(0.04 * W, g - 0.10 * H, 0.40 * W, g - 0.085 * H, (7, 8, 10, 255))               # meja
        far.rect(0.06 * W, g - 0.085 * H, 0.09 * W, g + 0.02 * H, (7, 8, 10, 255))
        far.rect(0.35 * W, g - 0.085 * H, 0.38 * W, g + 0.02 * H, (7, 8, 10, 255))
        far.line([(0.30 * W, g - 0.10 * H), (0.32 * W, g - 0.17 * H), (0.27 * W, g - 0.20 * H)], (7, 8, 10, 255), 4)     # lampu meja
        far.poly([(0.24 * W, g - 0.20 * H), (0.30 * W, g - 0.20 * H), (0.285 * W, g - 0.17 * H), (0.255 * W, g - 0.17 * H)], (7, 8, 10, 255))
        far.rect(0.42 * W, g - 0.26 * H, 0.50 * W, g + 0.015 * H, (8, 9, 11, 255))                # lemari arsip
        nimg = near.out()
        lamp = _glow(int(0.26 * W), (255, 200, 120), 0.35)
        nimg.paste(lamp, (int(0.275 * W - 0.26 * W), int((g - 0.18 * H) - 0.26 * W)), lamp)
        return sky, far.out(), nimg, None
    elif setting == "bedroom":
        sky = Image.new("RGB", (W, H), (9, 10, 15))
        far.rect(0, 0, Wp, g, (21, 23, 34, 255))
        far.rect(0, g, Wp, H, (9, 9, 13, 255))
        far.rect(0, g - 0.012 * H, Wp, g + 0.004 * H, (14, 15, 22, 255))
        wx, wy, ww, wh = 0.70 * W, 0.12 * H, 0.22 * W, 0.28 * H
        far.rect(wx - 8, wy - 8, wx + ww + 8, wy + wh + 8, (6, 7, 10, 255))
        far.rect(wx, wy, wx + ww, wy + wh, _mix(pal["glow"], pal["sky"][1], 0.4) + (255,))
        far.rect(wx + ww / 2 - 4, wy, wx + ww / 2 + 4, wy + wh, (6, 7, 10, 255))
        far.rect(wx, wy + wh * 0.45, wx + ww, wy + wh * 0.45 + 8, (6, 7, 10, 255))
        far.poly([(wx, wy + wh + 10), (wx + ww, wy + wh + 10), (wx + ww * 1.5, g + 0.05 * H), (wx - ww * 0.4, g + 0.05 * H)], (28, 31, 44, 255))
        far.rect(0.04 * W, g - 0.20 * H, 0.40 * W, g + 0.02 * H, (8, 9, 13, 255))
        far.rect(0.04 * W, g - 0.28 * H, 0.07 * W, g + 0.02 * H, (8, 9, 13, 255))
        far.rect(0.05 * W, g - 0.23 * H, 0.17 * W, g - 0.20 * H, (30, 33, 46, 255))
        far.rect(0.50 * W, g - 0.34 * H, 0.62 * W, g + 0.01 * H, (7, 8, 11, 255))
        moon = (0.81, 0.26)
    fi, ni = far.out(), near.out()
    if glows:
        fi = _apply_glows(fi, [g_ for g_ in glows if g_[0] == "far"])
        ni = _apply_glows(ni, [g_ for g_ in glows if g_[0] == "near"])
    return sky, fi, ni, moon


def _fog_layer(W, H, col, seed):
    rnd = random.Random(seed)
    Wf, Hf = W * 2, int(H * 0.30)
    n = Image.effect_noise((Wf // 10, Hf // 10), 70).resize((Wf, Hf), Image.BICUBIC).filter(ImageFilter.GaussianBlur(16))
    n = ImageOps.autocontrast(n, cutoff=2).point(lambda v: max(0, v - 105))
    fade = Image.linear_gradient("L").resize((Wf, Hf))
    fade = ImageChops.multiply(ImageOps.invert(fade).point(lambda v: min(255, v * 2)), fade.point(lambda v: min(255, v * 3)))
    a = ImageChops.multiply(n.point(lambda v: min(255, int(v * 2.0))), fade)
    spr = Image.new("RGBA", (Wf, Hf), tuple(col) + (255,))
    spr.putalpha(a)
    return spr


# ================================================================ spesifikasi
def _clean_id(s, i):
    s = re.sub(r"[^\w\-]+", "_", str(s or "").strip().lower()).strip("_")
    return (s or f"tokoh{i + 1}")[:24]


def _xval(v, default):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(_clamp(float(v), -0.2, 1.2), 3)
    s = str(v or "").strip().lower()
    if s in _XS:
        return _XS[s]
    try:
        return round(_clamp(float(s), -0.2, 1.2), 3)
    except ValueError:
        return default


def _int_or(v, default):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


_ANCHOR_LEN = (("base", 2), ("grip", 2), ("fit", 2), ("top", 3))


def clean_anchors(raw):
    """Titik jangkar objek custom, pecahan 0..1 dari kotak luar gambarnya (0,0 = kiri-atas, 1,1 = kanan-bawah):
    base [x, y] = titik tumpu / menapak, grip [x, y] = titik yang digenggam tangan, fit [x, y] = titik yang menempel pada pemakai,
    top [x0, x1, y] = garis permukaan datar atas tempat benda lain diletakkan. Kunci yang tidak valid dibuang (diganti bawaan saat render)."""
    out = {}
    if not isinstance(raw, dict):
        return out
    vals = []
    for key, n in _ANCHOR_LEN:
        v = raw.get(key)
        if isinstance(v, (list, tuple)) and len(v) >= n:
            for q in v[:n]:
                try:
                    f = abs(float(q))
                except (TypeError, ValueError):
                    continue
                if math.isfinite(f):
                    vals.append(f)
    m = max(vals) if vals else 0.0
    unit = 1000.0 if m > 100 else (100.0 if m > 1.5 else 1.0)          # AI kadang memakai persen / 0..1000
    for key, n in _ANCHOR_LEN:
        v = raw.get(key)
        if not (isinstance(v, (list, tuple)) and len(v) >= n):
            continue
        try:
            nums = [float(q) / unit for q in v[:n]]
        except (TypeError, ValueError):
            continue
        if not all(math.isfinite(q) for q in nums):
            continue
        nums = [round(_clamp(q, 0.0, 1.0), 3) for q in nums]
        if key == "top":
            nums[:2] = sorted(nums[:2])
            if nums[1] - nums[0] < 0.08:
                continue
        out[key] = nums
    return out


def normalize_spec(raw, n_sent):
    """Spesifikasi cerita bersih: nilai valid, kalimat dalam rentang, jumlah tokoh / properti / efek dibatasi."""
    raw = raw if isinstance(raw, dict) else {}
    n_sent = max(1, int(n_sent))
    last = n_sent - 1
    chars = []
    for i, c in enumerate(raw.get("characters") or []):
        if not isinstance(c, dict) or len(chars) >= MAX_CHARS:
            continue
        kind = _canon(c.get("kind") or c.get("type"), KINDS, _A_KIND) or "man"
        enter = max(0, min(last, _int_or(c.get("enter", c.get("sentence", 0)), 0)))
        ex = c.get("exit")
        ex = None if ex in (None, "", "scene") else max(enter + 1, min(n_sent, _int_or(ex, n_sent)))
        acts = []
        for a in c.get("acts") or c.get("timeline") or []:
            if isinstance(a, dict):
                p = _canon(a.get("pose"), POSES, _A_POSE)
                if p:
                    acts.append({"sentence": max(0, min(last, _int_or(a.get("sentence"), 0))), "pose": p})
        p0 = _canon(c.get("pose"), POSES, _A_POSE)
        if p0 and not any(a["sentence"] <= enter for a in acts):
            acts.append({"sentence": enter, "pose": p0})
        acts.sort(key=lambda a: a["sentence"])
        xv = _xval(c.get("x"), (0.3, 0.7, 0.5, 0.15)[min(i, 3)])
        to = c.get("to")
        eyes = str(c.get("eyes") if c.get("eyes") is not None else ("white" if kind == "ghost" else "")).strip().lower()
        resep = tokoh.clean(c.get("resep"))
        chars.append({**({"resep": resep} if resep else {}), "id": _clean_id(c.get("id") or c.get("name"), i), "kind": kind, "x": xv,
                      "to": _xval(to, None) if to not in (None, "") else None,
                      "facing": _canon(c.get("facing"), FACINGS, _A_FACE) or ("left" if xv > 0.55 else "right"),
                      "size": _canon(c.get("size"), SIZES, _A_SIZE) or "medium", "enter": enter, "exit": ex,
                      "enter_fx": _canon(c.get("enter_fx") or c.get("enter_style"), ENTERS, _A_ENTER) or ("fade" if kind in ("ghost", "tall") else "walk"),
                      "approach": bool(c.get("approach", kind == "tall")), "eyes": eyes if eyes in ("white", "red") else "",
                      "color": _parse_color(c.get("color") or c.get("warna")),
                      "acts": acts})
    props = []
    n_custom = 0
    for i, p in enumerate(raw.get("props") or []):
        if not isinstance(p, dict):
            continue
        s = max(0, min(last, _int_or(p.get("sentence"), 0)))
        ex = p.get("exit")
        if str(p.get("kind") or p.get("type") or "").strip().lower() == "custom":
            # objek buatan AI (bentuk poligon, bukan kode): benda di luar daftar properti bawaan, dengan relasinya (di atas benda, dipegang, dipakai, ...)
            if n_custom >= MAX_CUSTOM:
                continue
            shp, _asp = scene2d._custom_shapes(p.get("shapes"))
            if shp:
                n_custom += 1
                place = _canon(p.get("place"), PLACES, _A_PLACE) or "ground"
                props.append({"kind": "custom", "name": " ".join(str(p.get("name") or "").split())[:40], "shapes": p.get("shapes"),
                              "sentence": s, "exit": None if ex in (None, "", "scene") else max(s + 1, min(n_sent, _int_or(ex, n_sent))),
                              "x": _xval(p.get("x"), None), "y": (round(_clamp(float(p["y"]), 0.0, 1.0), 3) if isinstance(p.get("y"), (int, float)) else None),
                              "size": _canon(p.get("size"), SIZES, _A_SIZE) or "medium", "figure": False,
                              "place": place,
                              "holder": " ".join(str(p.get("holder") or "").split())[:40],
                              "target": " ".join(str(p.get("target") or "").split())[:40],
                              "slot": _canon(p.get("slot"), SLOTS, _A_SLOT) or ("torso" if place == "worn" else ""),
                              "anchors": clean_anchors(p.get("anchors")),
                              "rel_h": (round(_clamp(float(p["rel_h"]), 0.02, 1.6), 3) if isinstance(p.get("rel_h"), (int, float)) and not isinstance(p.get("rel_h"), bool) else None)})
            continue
        if len([q for q in props if q["kind"] != "custom"]) >= MAX_PROPS:
            continue
        kind = _canon(p.get("kind") or p.get("type"), PROPS, _A_PROP)
        if not kind:
            continue
        props.append({"kind": kind, "sentence": s, "exit": None if ex in (None, "", "scene") else max(s + 1, min(n_sent, _int_or(ex, n_sent))),
                      "x": _xval(p.get("x"), None), "y": (round(_clamp(float(p["y"]), 0.0, 1.0), 3) if isinstance(p.get("y"), (int, float)) else None),
                      "size": _canon(p.get("size"), SIZES, _A_SIZE) or "medium", "figure": bool(p.get("figure", False))})
    fx = []
    for f in raw.get("fx") or raw.get("effects") or []:
        if not isinstance(f, dict) or len(fx) >= MAX_FX:
            continue
        kind = _canon(f.get("kind") or f.get("type"), FX, _A_FX)
        if not kind:
            continue
        s = max(0, min(last, _int_or(f.get("sentence"), 0)))
        ex = f.get("until") if f.get("until") not in ("",) else None
        fx.append({"kind": kind, "sentence": s, "word": " ".join(str(f.get("word") or "").split())[:30],
                   "until": None if ex is None else max(s + 1, min(n_sent, _int_or(ex, n_sent)))})
    genre = _canon(raw.get("genre"), GENRES)
    setting = _canon(raw.get("setting") or raw.get("location"), SETTINGS, _A_SETTING)
    tm = _canon(raw.get("time"), TIMES, _A_TIME)
    if genre in _FILTERED_GENRES:                 # genre baru: hanya nilai yang cocok dengan genre-nya
        setting, tm = _fit_setting(genre, raw.get("setting") or raw.get("location"), setting), _fit_time(genre, tm)
        for c in chars:
            if c["kind"] not in GENRE_KINDS[genre]:
                c["kind"] = "man"
            c["acts"] = [a for a in c["acts"] if a["pose"] in GENRE_POSES[genre]]
            c["eyes"] = ""
            c["approach"] = False
        props = [p for p in props if p["kind"] in GENRE_PROPS[genre] or p["kind"] == "custom"]
        fx = [f for f in fx if f["kind"] in GENRE_FX[genre]]
    look = str(raw.get("look") or "").strip().lower()
    if look in ("colour", "warna", "berwarna"):
        look = "color"
    if look not in ("color", "modern", "shadow", "stickman"):
        look = "color" if genre in ALWAYS_COLOR else "silhouette"
    latar = bggen.clean(raw.get("backdrop"))                 # latar buatan AI (data bentuk), opsional
    return {**({"backdrop": latar} if latar else {}), "style": "story", "genre": genre,
            "setting": setting,
            "time": tm,
            "look": look,
            "intensity": _canon(raw.get("intensity"), INTENSITIES, _A_INT) or "mid",
            "camera": str(raw.get("camera") or "on").strip().lower() != "off",
            "characters": chars, "props": props, "fx": fx}


_FAIRY_SETTING = {"forest": "tale_forest", "hutan": "tale_forest", "cave": "tale_forest", "village": "kampung", "desa": "kampung", "kampung": "kampung",
                  "house": "kampung", "rumah": "kampung", "road": "meadow", "jalan": "meadow", "graveyard": "tale_forest",
                  "mountain": "meadow", "magic_forest": "tale_forest", "glow_cave": "tale_forest", "ruins": "castle",
                  "cliff": "meadow", "tebing": "meadow", "jurang": "meadow"}
_FAIRY_TIME = {"storm": "dusk", "blood_moon": "night"}
_FANTASY_SETTING = {"forest": "magic_forest", "hutan": "magic_forest", "tale_forest": "magic_forest", "hutan_ajaib": "magic_forest",
                    "hutan_dongeng": "magic_forest", "cave": "glow_cave", "gua": "glow_cave", "goa": "glow_cave", "graveyard": "ruins",
                    "castle": "ruins", "istana": "ruins", "kastil": "ruins", "village": "mountain", "kampung": "mountain", "meadow": "mountain",
                    "road": "mountain", "jalan": "mountain", "padang": "mountain", "bukit": "mountain"}
_EDU_SETTING = {"tale_forest": "forest", "magic_forest": "forest", "glow_cave": "cave"}     # lokasi lain dipakai apa adanya
_SETTING_FIT = {"fairy": _FAIRY_SETTING, "fantasy": _FANTASY_SETTING, "education": _EDU_SETTING}
_TIME_FIT = {"fairy": _FAIRY_TIME, "fantasy": _FAIRY_TIME, "education": _FAIRY_TIME}


def _fit_setting(genre, raw_value, canon_value):
    """Lokasi yang tidak ada di genre dipetakan ke padanannya (mis. forest -> tale_forest), selain itu kosong."""
    if canon_value in GENRE_SETTINGS[genre]:
        return canon_value
    key = str(raw_value or "").strip().lower().replace(" ", "_")
    table = _SETTING_FIT.get(genre, {})
    return table.get(key) or table.get(canon_value) or ""


def _fit_time(genre, tm):
    return tm if tm in GENRE_TIMES[genre] else (_TIME_FIT.get(genre, {}).get(tm, "") if tm else "")


def apply_options(spec, opts, manual=False):
    """Pengaturan global kartu "Cerita 2D" (opts: setting, time, intensity, camera). Rencana otomatis: pilihan global menimpa;
    spesifikasi manual: isian spesifikasi menang, pilihan global hanya mengisi yang kosong."""
    opts = opts if isinstance(opts, dict) else {}
    out = dict(spec)
    g = _canon(opts.get("genre"), GENRES)
    if g and (not manual or not out.get("genre")):
        out["genre"] = g
    out["genre"] = out.get("genre") or "horror"
    for k, options, al in (("setting", SETTINGS, _A_SETTING), ("time", TIMES, _A_TIME), ("intensity", INTENSITIES, _A_INT)):
        v = _canon(opts.get(k), options, al)
        if v and (not manual or not out.get(k)):
            out[k] = v
    if str(opts.get("camera") or "").lower() == "off":
        out["camera"] = False
    lk = str(opts.get("look") or "").strip().lower()
    if lk in ("color", "modern", "shadow", "stickman"):                 # pilihan eksplisit berlaku untuk semua genre
        out["look"] = lk
    else:
        if lk == "silhouette" and not manual:
            out["look"] = "silhouette"
        out["look"] = out.get("look") or "silhouette"
        if out["genre"] in ALWAYS_COLOR and out["look"] == "silhouette":
            out["look"] = "color"
    g = out["genre"]
    # lokasi / waktu harus milik genre-nya (mis. terbawa dari scene sebelumnya yang genre lain): dipetakan, atau default genre
    if out.get("setting") and out["setting"] not in GENRE_SETTINGS[g]:
        if g in _FILTERED_GENRES:
            out["setting"] = _fit_setting(g, out["setting"], out["setting"])
        elif any(out["setting"] in GENRE_SETTINGS[x] for x in _FILTERED_GENRES):          # horor / noir tetap longgar, kecuali lokasi genre baru yang terbawa
            out["setting"] = ""
    if out.get("time") and out["time"] not in GENRE_TIMES[g]:
        if g in _FILTERED_GENRES:
            out["time"] = _fit_time(g, out["time"])
        elif out["time"] in ("dawn", "day"):
            out["time"] = ""
    out["setting"] = out.get("setting") or DEFAULT_SETTING[g]
    out["time"] = out.get("time") or DEFAULT_TIME[g]
    if g == "noir" and out["time"] == "blood_moon":
        out["time"] = "night"
    return out


# ---------------------------------------------------------------- rencana tanpa AI (kata kunci)
def _has(text, words):
    return any(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", text) for w in words)


_HOWL_WORDS = ("melolong", "lolongan", "lolong", "meraung", "howl", "howling")


def _wolf_howl(chars, sents):
    """Serigala melolong sejak kalimat pertama yang menyebut lolongan (dipakai genre fairy / fantasy; horor punya blok sendiri)."""
    for c in chars:
        if c["kind"] != "wolf":
            continue
        first = next((i for i, s in enumerate(sents) if _has(s, _HOWL_WORDS)), None)
        if first is None:
            continue
        keep = [a for a in c.get("acts", []) if a["sentence"] < first]
        c["acts"] = keep + [{"sentence": first, "pose": "howl"}]


_KW_SETTING = (("cliff", ("tebing", "jurang", "bukit berbatu", "cliff")),
               ("graveyard", ("kuburan", "makam", "pemakaman", "nisan", "cemetery", "graveyard")),
               ("cave", ("gua", "goa", "terowongan", "cave", "tunnel")),
               ("corridor", ("lorong", "koridor", "selasar", "tangga", "hallway", "corridor")),
               ("bedroom", ("kamar", "ranjang", "kasur", "tempat tidur", "bedroom")),
               ("forest", ("hutan", "rimba", "belantara", "forest", "woods")),
               ("village", ("desa", "kampung", "dusun", "village")),
               ("road", ("jalan", "jalanan", "aspal", "tiang listrik", "road", "highway")),
               ("house", ("rumah", "vila", "mansion", "bangunan", "gedung", "sekolah", "house")))
_KW_KIND = (("wolf", ("serigala", "srigala", "wolf")),
            ("tall", ("sosok tinggi", "sosok hitam", "bayangan hitam", "siluet", "makhluk tinggi", "shadow", "tall figure")),
            ("ghost", ("hantu", "arwah", "roh", "setan", "iblis", "penampakan", "kuntilanak", "pocong", "genderuwo", "gaib",
                       "sosok putih", "makhluk", "ghost", "spirit", "demon")),
            ("child", ("anak", "bocah", "adik", "bayi", "child", "kid")),
            ("woman", ("wanita", "perempuan", "gadis", "ibu", "nenek", "istri", "woman", "girl")),
            ("man", ("pria", "lelaki", "laki-laki", "bapak", "ayah", "kakek", "penjaga", "satpam", "pemuda", "man")))
_KW_POSE = (("run", ("berlari", "lari", "kabur", "melarikan", "mengejar", "run", "ran")),
            ("crouch", ("jongkok", "meringkuk", "bersembunyi", "sembunyi", "merunduk", "hide")),
            ("cover", ("menutup wajah", "menutup mata", "menjerit", "berteriak", "ketakutan", "scream")),
            ("tremble", ("gemetar", "menggigil", "membeku", "terpaku", "tremble")),
            ("point", ("menunjuk", "point")),
            ("reach", ("meraih", "mengulurkan", "menggapai", "reach")),
            ("walk", ("berjalan", "melangkah", "menyusuri", "mendekat", "menghampiri", "masuk", "walk")))
_KW_PROP = (("door", ("pintu", "door")), ("window", ("jendela", "window")), ("lantern", ("lentera", "senter", "lampu minyak", "lantern")),
            ("candle", ("lilin", "candle")), ("crow", ("gagak", "burung", "crow")), ("bat", ("kelelawar", "bat")),
            ("eyes", ("mata merah", "sepasang mata", "menatap", "mata", "eyes")), ("hand", ("tangan", "cakar", "hand")),
            ("tombstone", ("nisan", "batu nisan", "tombstone")))
_KW_FX = (("flash", ("petir", "kilat", "menyambar", "lightning")), ("blood", ("darah", "berdarah", "blood")),
          ("blackout", ("padam", "mati lampu", "gelap gulita", "tiba-tiba gelap", "blackout")),
          ("flicker", ("berkedip", "kedip", "redup", "flicker")), ("heartbeat", ("jantung", "berdebar", "detak", "heartbeat")),
          ("zoom", ("tiba-tiba", "mendadak", "muncul di", "teriakan", "suddenly")), ("shake", ("gemuruh", "gempa", "bergetar", "membanting", "shake")),
          ("glitch", ("terdistorsi", "suara aneh", "radio", "kaset", "glitch")), ("rain", ("hujan", "rain")))


_NOIR_SETTING = (("alley", ("gang", "lorong sempit", "tempat sampah", "alley")),
                 ("office", ("kantor", "ruang kerja", "meja kerja", "agensi", "office")),
                 ("rooftop", ("atap", "rooftop", "gedung tinggi", "menara")),
                 ("street", ("jalan", "kota", "trotoar", "perempatan", "halte", "bar", "street", "city")))
_NOIR_KIND = (("femme", ("wanita misterius", "perempuan misterius", "klien wanita", "penyanyi", "wanita berbaju", "perempuan berbaju", "femme")),
              ("thug", ("preman", "penjahat", "bandit", "mafia", "kaki tangan", "orang suruhan", "bos", "gangster", "thug")),
              ("detective", ("detektif", "penyelidik", "inspektur", "polisi", "detective")),
              ("woman", ("wanita", "perempuan", "gadis", "istri", "woman")),
              ("man", ("pria", "lelaki", "laki-laki", "saksi", "korban", "man")))
_NOIR_POSE = (("run", ("berlari", "lari", "kabur", "mengejar", "melarikan", "run")),
              ("smoke", ("merokok", "menyalakan rokok", "menghisap", "cerutu", "smoke")),
              ("lean", ("bersandar", "menyandar", "lean")),
              ("point", ("menunjuk", "point")),
              ("reach", ("meraih", "mengulurkan", "menggapai", "reach")),
              ("walk", ("berjalan", "melangkah", "menyusuri", "mendekat", "menghampiri", "masuk", "walk")))
_NOIR_PROP = (("car", ("mobil", "sedan", "taksi", "car")), ("neon", ("neon", "papan nama", "klub", "bar")),
              ("streetlamp", ("lampu jalan", "tiang lampu", "streetlamp")), ("blinds", ("tirai", "kerai", "jendela", "blinds")),
              ("smoke", ("rokok", "asap", "cerutu", "smoke")), ("door", ("pintu", "door")))
_NOIR_FX = (("rain", ("hujan", "rain")), ("flash", ("petir", "kilat", "tembakan", "dor", "ledakan", "lampu kilat")),
            ("flicker", ("berkedip", "kedip", "redup", "flicker")), ("blackout", ("padam", "mati lampu", "gelap gulita", "blackout")),
            ("zoom", ("tiba-tiba", "mendadak", "terkejut", "suddenly")), ("shake", ("membanting", "bergetar", "dobrak", "shake")),
            ("fog", ("kabut", "asap tebal", "fog")))
_PROT = {"horror": ("man", "woman", "child"), "noir": ("detective", "man", "woman", "femme", "thug")}


_FAIRY_KW_SETTING = (("castle", ("istana", "kastil", "kerajaan", "keraton", "singgasana", "castle", "palace")),
                     ("kampung", ("kampung", "desa", "sawah", "rumah panggung", "dusun", "village")),
                     ("meadow", ("padang", "ladang", "bukit", "rumput", "sungai", "danau", "tebing", "jurang", "meadow", "cliff")),
                     ("tale_forest", ("hutan", "rimba", "belantara", "pohon", "forest", "woods")))
_FAIRY_KW_KIND = (("king", ("raja", "sultan", "baginda", "king")),
                  ("princess", ("putri", "tuan putri", "permaisuri", "ratu", "princess", "queen")),
                  ("kancil", ("kancil",)),
                  ("tiger", ("harimau", "macan", "tiger")),
                  ("wolf", ("serigala", "srigala", "wolf")),
                  ("turtle", ("kura-kura", "kura kura", "kura", "turtle")),
                  ("farmer", ("petani", "penggembala", "farmer")),
                  ("child", ("anak", "bocah", "adik", "child", "kid")),
                  ("woman", ("nenek", "ibu", "wanita", "perempuan", "gadis", "woman")),
                  ("man", ("kakek", "bapak", "ayah", "pria", "lelaki", "pemuda", "pengembara", "man")))
_FAIRY_KW_POSE = (("run", ("berlari", "lari", "kabur", "mengejar", "run")),
                  ("cheer", ("bersorak", "gembira", "bahagia", "menari", "melompat", "senang", "cheer")),
                  ("bow", ("membungkuk", "memberi hormat", "menyembah", "bow")),
                  ("point", ("menunjuk", "point")),
                  ("reach", ("meraih", "mengambil", "menggapai", "mengulurkan", "reach")),
                  ("walk", ("berjalan", "melangkah", "menyusuri", "mendekat", "menghampiri", "pergi", "walk")))
_FAIRY_KW_PROP = (("chest", ("peti", "harta", "chest")), ("bird", ("burung", "bird")), ("flower", ("bunga", "taman bunga", "flower")),
                  ("lantern", ("lentera", "obor", "lampu minyak", "lantern")), ("candle", ("lilin", "candle")),
                  ("window", ("jendela", "window")))
_FAIRY_KW_FX = (("sparkle", ("sihir", "ajaib", "mantra", "bercahaya", "bintang", "keajaiban", "magic")),
                ("fireflies", ("kunang", "kunang-kunang", "fireflies")),
                ("rain", ("hujan", "rain")), ("fog", ("kabut", "embun", "fog")))
_FAIRY_PROT = ("king", "princess", "farmer", "child", "man", "woman")


def _heuristic_fairy(sentences, theme=""):
    sents = [str(s or "").lower() for s in sentences] or [""]
    n = len(sents)
    whole = " ".join(sents + [str(theme or "").lower()])
    setting = next((k for k, w in _FAIRY_KW_SETTING if _has(whole, w)), "")
    tm = ("night" if _has(whole, ("malam", "bulan", "bintang", "night")) else
          "dawn" if _has(whole, ("pagi", "fajar", "subuh", "dawn")) else
          "day" if _has(whole, ("siang", "tengah hari", "cerah", "day")) else
          "dusk" if _has(whole, ("senja", "sore", "petang", "dusk")) else "")
    chars, seen = [], set()
    for i, s in enumerate(sents):
        for kind, words in _FAIRY_KW_KIND:
            if kind not in seen and _has(s, words) and len(chars) < MAX_CHARS:
                seen.add(kind)
                chars.append({"id": kind, "kind": kind, "enter": i, "exit": None})
    if not chars:
        chars.append({"id": "tokoh", "kind": "man", "enter": 0, "exit": None})
    prot = next((c for c in chars if c["kind"] in _FAIRY_PROT), chars[0])
    xs = {id(prot): 0.30}
    for k, c in enumerate(chars):
        if id(c) not in xs:
            xs[id(c)] = (0.72, 0.5, 0.88)[k % 3] if c["kind"] in ANIMALS else (0.62, 0.5, 0.86)[k % 3]
        c["x"] = xs[id(c)]
    acts = []
    for i, s in enumerate(sents):
        pose = next((p for p, words in _FAIRY_KW_POSE if _has(s, words)), "")
        if pose and (not acts or acts[-1]["pose"] != pose):
            acts.append({"sentence": i, "pose": pose})
    prot["acts"] = acts
    _wolf_howl(chars, sents)
    props = []
    for i, s in enumerate(sents):
        for kind, words in _FAIRY_KW_PROP:
            if _has(s, words) and len(props) < MAX_PROPS and not any(p["kind"] == kind for p in props):
                props.append({"kind": kind, "sentence": i})
    fx = []
    for i, s in enumerate(sents):
        for kind, words in _FAIRY_KW_FX:
            if _has(s, words) and len(fx) < MAX_FX and not any(f["kind"] == kind and f["sentence"] == i for f in fx):
                fx.append({"kind": kind, "sentence": i})
    if tm in ("night", "dusk") and not any(f["kind"] == "fireflies" for f in fx) and setting in ("", "tale_forest", "meadow", "kampung"):
        fx.append({"kind": "fireflies", "sentence": 0})           # suasana malam / senja: kunang-kunang menemani
    spec = {"style": "story", "genre": "fairy", "setting": setting, "time": tm, "characters": chars, "props": props, "fx": fx}
    out = normalize_spec(spec, n)
    out["setting"], out["time"] = setting, tm
    return out


_FANTASY_KW_SETTING = (("cliff", ("tebing", "jurang", "bukit berbatu", "cliff")),
                       ("glow_cave", ("gua", "goa", "terowongan", "kristal", "cave")),
                       ("ruins", ("reruntuhan", "candi", "kuil", "puing", "kuno", "ruins", "temple")),
                       ("mountain", ("gunung", "pegunungan", "puncak", "mountain")),
                       ("magic_forest", ("hutan", "rimba", "belantara", "pohon", "forest", "woods")))
_FANTASY_KW_KIND = (("wizard", ("penyihir", "tukang sihir", "ahli sihir", "pesulap", "wizard", "mage")),
                    ("knight", ("ksatria", "kesatria", "prajurit", "pendekar", "pahlawan", "knight", "hero")),
                    ("elf", ("peri", "elf", "pemanah")),
                    ("dragon", ("naga", "dragon")),
                    ("wolf", ("serigala", "srigala", "wolf")),
                    ("child", ("anak", "bocah", "adik", "child", "kid")),
                    ("woman", ("nenek", "ibu", "wanita", "perempuan", "gadis", "putri", "woman")),
                    ("man", ("kakek", "bapak", "ayah", "pria", "lelaki", "pemuda", "pengembara", "petualang", "man")))
_FANTASY_KW_POSE = (("cast", ("merapal", "mantra", "menyihir", "mengucap", "mengangkat tongkat", "cast")),
                    ("run", ("berlari", "lari", "kabur", "mengejar", "run")),
                    ("cheer", ("bersorak", "gembira", "bahagia", "melompat", "senang", "menang", "cheer")),
                    ("point", ("menunjuk", "point")),
                    ("reach", ("meraih", "mengambil", "menggapai", "mencabut", "mengulurkan", "reach")),
                    ("walk", ("berjalan", "melangkah", "menyusuri", "mendekat", "menghampiri", "pergi", "mendaki", "walk")))
_FANTASY_KW_PROP = (("portal", ("portal", "gerbang ajaib", "gerbang sihir", "gerbang waktu")),
                    ("crystal", ("kristal", "permata", "crystal")), ("sword", ("pedang", "sword")),
                    ("torch", ("obor", "torch")), ("mushroom", ("jamur", "mushroom")),
                    ("chest", ("peti", "harta", "chest")), ("bird", ("burung", "elang", "bird")))
_FANTASY_KW_FX = (("sparkle", ("sihir", "mantra", "ajaib", "bercahaya", "keajaiban", "magic")),
                  ("fireflies", ("kunang", "kunang-kunang", "fireflies")),
                  ("flash", ("ledakan", "petir", "kilat", "menyambar", "kilatan")),
                  ("rain", ("hujan", "rain")), ("fog", ("kabut", "embun", "fog")))
_FANTASY_PROT = ("knight", "wizard", "elf", "child", "man", "woman")


_EDU_KW_SETTING = (("lab", ("laboratorium", "eksperimen", "percobaan", "reaksi kimia", "mikroskop", "tabung reaksi")),
                   ("library", ("perpustakaan", "rak buku", "library")),
                   ("classroom", ("kelas", "papan tulis", "classroom")),
                   ("campus", ("kampus", "sekolah", "wisuda", "universitas", "campus")),
                   ("office", ("kantor", "rapat", "perusahaan")),
                   ("bedroom", ("kamar", "tidur")),
                   ("house", ("rumah", "dapur", "ruang tamu", "keluarga")),
                   ("street", ("kota", "pasar", "toko", "trotoar")),
                   ("road", ("jalan raya", "perjalanan", "jalan")),
                   ("village", ("desa", "sawah", "petani", "ladang")),
                   ("forest", ("hutan", "pepohonan")),
                   ("cave", ("gua", "goa")),
                   ("mountain", ("gunung", "gunung berapi", "pegunungan")),
                   ("ruins", ("candi", "situs", "purbakala", "reruntuhan")),
                   ("meadow", ("taman", "kebun", "padang", "alam", "tanaman")))
_EDU_KW_KIND = (("child", ("murid", "siswa", "anak", "pelajar", "bocah", "adik", "student", "child")),
                ("farmer", ("petani", "farmer")),
                ("woman", ("bu guru", "ibu guru", "ibu", "wanita", "perempuan", "gadis", "mahasiswi", "woman")),
                ("man", ("pak guru", "guru", "dosen", "profesor", "bapak", "ayah", "pria", "lelaki", "pemuda", "mahasiswa", "ilmuwan", "man")))
_EDU_KW_POSE = (("point", ("menunjuk", "menjelaskan", "menerangkan", "mengajar", "point")),
                ("cheer", ("bersorak", "senang", "gembira", "berhasil", "paham", "cheer")),
                ("reach", ("mengambil", "meraih", "membuka", "reach")),
                ("bow", ("membungkuk", "memberi hormat", "bow")),
                ("walk", ("berjalan", "melangkah", "masuk", "mendekat", "menghampiri", "walk")))
_EDU_KW_PROP = (("window", ("jendela", "window")), ("flower", ("bunga", "flower")), ("bird", ("burung", "bird")), ("door", ("pintu", "door")))
_EDU_KW_FX = (("sparkle", ("ide", "paham", "aha", "penemuan", "cemerlang", "inspirasi", "ajaib", "bintang", "berhasil")),)
_EDU_PROT = ("man", "woman", "child")


def _heuristic_edu(sentences, theme=""):
    sents = [str(s or "").lower() for s in sentences] or [""]
    n = len(sents)
    whole = " ".join(sents + [str(theme or "").lower()])
    setting = next((k for k, w in _EDU_KW_SETTING if _has(whole, w)), "")
    tm = ("night" if _has(whole, ("malam", "night")) else
          "dawn" if _has(whole, ("pagi", "dawn")) else
          "dusk" if _has(whole, ("senja", "sore", "dusk")) else
          "day" if _has(whole, ("siang", "day")) else "")
    chars, seen = [], set()
    for i, s in enumerate(sents):
        for kind, words in _EDU_KW_KIND:
            if kind not in seen and _has(s, words) and len(chars) < MAX_CHARS:
                seen.add(kind)
                chars.append({"id": kind, "kind": kind, "enter": i, "exit": None})
    prot = next((c for c in chars if c["kind"] in _EDU_PROT), chars[0] if chars else {})     # tanpa tokoh di naskah: latar + benda saja
    for k, c in enumerate(chars):
        c["x"] = 0.30 if c is prot else (0.62, 0.5, 0.86)[k % 3]
    acts = []
    for i, s in enumerate(sents):
        pose = next((p for p, words in _EDU_KW_POSE if _has(s, words)), "")
        if pose and (not acts or acts[-1]["pose"] != pose):
            acts.append({"sentence": i, "pose": pose})
    prot["acts"] = acts
    props, fx = [], []
    for i, s in enumerate(sents):
        for kind, words in _EDU_KW_PROP:
            if _has(s, words) and len(props) < MAX_PROPS and not any(p["kind"] == kind for p in props):
                props.append({"kind": kind, "sentence": i})
        for kind, words in _EDU_KW_FX:
            if _has(s, words) and len(fx) < MAX_FX and not any(f["kind"] == kind and f["sentence"] == i for f in fx):
                fx.append({"kind": kind, "sentence": i})
    spec = {"style": "story", "genre": "education", "setting": setting, "time": tm, "characters": chars, "props": props, "fx": fx}
    out = normalize_spec(spec, n)
    out["setting"], out["time"] = setting, tm
    return out


_SCENERY_WORDS = ("pohon", "hutan", "langit", "bulan", "matahari", "awan", "tanah", "rumput", "bukit", "gunung", "bintang", "cahaya",
                  "sinar", "kabut", "jalan", "sungai", "lautan", "laut", "angin", "hujan", "malam", "senja", "pagi")


def covered_words(genre):
    """Kata yang sudah ditangani latar / tokoh / properti bawaan genre. Benda lain di narasi digambar AI sebagai properti `custom`."""
    tabs = {"fairy": (_FAIRY_KW_SETTING, _FAIRY_KW_KIND, _FAIRY_KW_PROP),
            "fantasy": (_FANTASY_KW_SETTING, _FANTASY_KW_KIND, _FANTASY_KW_PROP),
            "education": (_EDU_KW_SETTING, _EDU_KW_KIND, _EDU_KW_PROP)}.get(genre, ())
    words = set(_SCENERY_WORDS)
    for tab in tabs:
        for _kind, kws in tab:
            words.update(str(w).lower() for w in kws)
    return words


def _heuristic_fantasy(sentences, theme=""):
    sents = [str(s or "").lower() for s in sentences] or [""]
    n = len(sents)
    whole = " ".join(sents + [str(theme or "").lower()])
    setting = next((k for k, w in _FANTASY_KW_SETTING if _has(whole, w)), "")
    tm = ("night" if _has(whole, ("malam", "bulan", "bintang", "night")) else
          "dawn" if _has(whole, ("pagi", "fajar", "subuh", "dawn")) else
          "day" if _has(whole, ("siang", "tengah hari", "cerah", "day")) else
          "dusk" if _has(whole, ("senja", "sore", "petang", "dusk")) else "")
    chars, seen = [], set()
    for i, s in enumerate(sents):
        for kind, words in _FANTASY_KW_KIND:
            if kind not in seen and _has(s, words) and len(chars) < MAX_CHARS:
                seen.add(kind)
                chars.append({"id": kind, "kind": kind, "enter": i, "exit": None})
    if not chars:
        chars.append({"id": "tokoh", "kind": "man", "enter": 0, "exit": None})
    prot = next((c for c in chars if c["kind"] in _FANTASY_PROT), chars[0])
    xs = {id(prot): 0.30}
    for k, c in enumerate(chars):
        if id(c) not in xs:
            xs[id(c)] = (0.74, 0.5, 0.88)[k % 3] if c["kind"] in ANIMALS else (0.62, 0.5, 0.86)[k % 3]
        c["x"] = xs[id(c)]
    acts = []
    for i, s in enumerate(sents):
        pose = next((p for p, words in _FANTASY_KW_POSE if _has(s, words)), "")
        if pose and (not acts or acts[-1]["pose"] != pose):
            acts.append({"sentence": i, "pose": pose})
    prot["acts"] = acts
    _wolf_howl(chars, sents)
    props = []
    for i, s in enumerate(sents):
        for kind, words in _FANTASY_KW_PROP:
            if _has(s, words) and len(props) < MAX_PROPS and not any(p["kind"] == kind for p in props):
                props.append({"kind": kind, "sentence": i})
    fx = []
    for i, s in enumerate(sents):
        for kind, words in _FANTASY_KW_FX:
            if _has(s, words) and len(fx) < MAX_FX and not any(f["kind"] == kind and f["sentence"] == i for f in fx):
                fx.append({"kind": kind, "sentence": i})
    if any(a["pose"] == "cast" for c in chars for a in c.get("acts", [])) and not any(f["kind"] == "sparkle" for f in fx):
        first = next(a["sentence"] for c in chars for a in c.get("acts", []) if a["pose"] == "cast")
        fx.append({"kind": "sparkle", "sentence": first})
    if (tm in ("night", "dusk") or setting in ("glow_cave", "magic_forest")) and not any(f["kind"] == "fireflies" for f in fx) and setting in ("", "magic_forest", "glow_cave"):
        fx.append({"kind": "fireflies", "sentence": 0})
    spec = {"style": "story", "genre": "fantasy", "setting": setting, "time": tm, "characters": chars, "props": props, "fx": fx}
    out = normalize_spec(spec, n)
    out["setting"], out["time"] = setting, tm
    return out


def heuristic_spec(sentences, theme="", genre="horror"):
    """Spesifikasi cerita dari kata kunci (tanpa AI): lokasi, waktu, tokoh, pose, properti, dan efek per kalimat.
    Lokasi / waktu yang tidak terdeteksi dibiarkan kosong (pemanggil mengisi dari scene sebelumnya atau pengaturan global)."""
    genre = genre if genre in GENRES else "horror"
    if genre == "fairy":
        return _heuristic_fairy(sentences, theme)
    if genre == "fantasy":
        return _heuristic_fantasy(sentences, theme)
    if genre == "education":
        return _heuristic_edu(sentences, theme)
    if genre == "noir":
        return _heuristic_noir(sentences, theme)
    return _heuristic_horror(sentences, theme)


def _heuristic_noir(sentences, theme=""):
    sents = [str(s or "").lower() for s in sentences] or [""]
    n = len(sents)
    whole = " ".join(sents + [str(theme or "").lower()])
    setting = next((k for k, w in _NOIR_SETTING if _has(whole, w)), "")
    tm = "storm" if _has(whole, ("hujan", "badai", "petir", "rain")) else "dusk" if _has(whole, ("senja", "petang", "dusk")) else ""
    chars, seen = [], set()
    for i, s in enumerate(sents):
        for kind, words in _NOIR_KIND:
            if kind == "woman" and "femme" in seen:
                continue
            if kind not in seen and _has(s, words) and len(chars) < MAX_CHARS:
                seen.add(kind)
                chars.append({"id": kind, "kind": kind, "enter": i, "exit": None})
    if "detective" not in seen and (_has(whole, ("aku", "saya", "kami", "i ")) or not chars):
        chars.insert(0, {"id": "detektif", "kind": "detective", "enter": 0, "exit": None})
        chars[:] = chars[:MAX_CHARS]
    prot = next((c for c in chars if c["kind"] == "detective"), chars[0])
    others = [c for c in chars if c is not prot]
    prot["x"] = 0.30
    for k, c in enumerate(others):
        c["x"] = (0.72, 0.50, 0.88)[k % 3]
    acts = []
    for i, s in enumerate(sents):
        pose = next((p for p, words in _NOIR_POSE if _has(s, words)), "")
        if pose and (not acts or acts[-1]["pose"] != pose):
            acts.append({"sentence": i, "pose": pose})
    prot["acts"] = acts
    props = []
    for i, s in enumerate(sents):
        for kind, words in _NOIR_PROP:
            if _has(s, words) and len(props) < MAX_PROPS and not any(p["kind"] == kind for p in props):
                props.append({"kind": kind, "sentence": i})
    if not any(p["kind"] == "streetlamp" for p in props) and setting in ("", "street", "alley"):
        props.append({"kind": "streetlamp", "sentence": 0})
    fx = []
    for i, s in enumerate(sents):
        for kind, words in _NOIR_FX:
            if _has(s, words) and len(fx) < MAX_FX and not any(f["kind"] == kind and f["sentence"] == i for f in fx):
                fx.append({"kind": kind, "sentence": i})
    if tm == "storm" and not any(f["kind"] == "rain" for f in fx):
        fx.append({"kind": "rain", "sentence": 0})
    spec = {"style": "story", "genre": "noir", "setting": setting, "time": tm, "characters": chars, "props": props, "fx": fx}
    out = normalize_spec(spec, n)
    out["setting"], out["time"] = setting, tm
    return out


def _heuristic_horror(sentences, theme=""):
    sents = [str(s or "").lower() for s in sentences] or [""]
    n = len(sents)
    whole = " ".join(sents + [str(theme or "").lower()])
    setting = ""
    for key, words in _KW_SETTING:
        if _has(whole, words):
            setting = key
            break
    tm = ("blood_moon" if _has(whole, ("bulan merah", "bulan darah", "blood moon")) else
          "storm" if _has(whole, ("hujan", "badai", "petir", "kilat", "storm")) else
          "dusk" if _has(whole, ("senja", "magrib", "maghrib", "petang", "dusk")) else "night")
    chars, seen = [], {}
    for i, s in enumerate(sents):
        for kind, words in _KW_KIND:
            if kind not in seen and _has(s, words) and len(chars) < MAX_CHARS:
                seen[kind] = len(chars)
                chars.append({"id": kind, "kind": kind, "enter": i, "exit": None})
    if not any(c["kind"] in ("man", "woman", "child") for c in chars) and _has(whole, ("aku", "saya", "kami", "kita", "i ", "we ")):
        chars.insert(0, {"id": "aku", "kind": "man", "enter": 0, "exit": None})
    if not chars:
        chars.append({"id": "tokoh", "kind": "man", "enter": 0, "exit": None})
    prot = next((c for c in chars if c["kind"] in ("man", "woman", "child")), None)
    xs = {id(prot): 0.30} if prot else {}
    for k, c in enumerate(chars):
        if id(c) not in xs:
            xs[id(c)] = (0.72, 0.5, 0.88)[k % 3] if c["kind"] in ("ghost", "tall") else 0.34 if (c["kind"] == "wolf" and not prot) else (0.5, 0.15)[k % 2]
        c["x"] = xs[id(c)]
        c["approach"] = c["kind"] == "tall"
    for c in chars:
        if c["kind"] == "wolf":                       # serigala melolong sejak kalimat yang menyebut lolongan
            first = next((i for i, s in enumerate(sents) if _has(s, _HOWL_WORDS)), None)
            if first is not None:
                c["acts"] = [{"sentence": first, "pose": "howl"}]
    for c in chars:                                   # hilang: kalimat sesudah munculnya yang menyebut menghilang
        if c["kind"] in ("ghost", "tall"):
            for i in range(c["enter"] + 1, n):
                if _has(sents[i], ("menghilang", "lenyap", "hilang", "sirna", "disappear")):
                    c["exit"] = i + 1
                    break
    if prot:
        acts = []
        for i, s in enumerate(sents):
            pose = next((p for p, words in _KW_POSE if _has(s, words)), "")
            if pose and (not acts or acts[-1]["pose"] != pose):
                acts.append({"sentence": i, "pose": pose})
        prot["acts"] = acts
    props = []
    for i, s in enumerate(sents):
        for kind, words in _KW_PROP:
            if _has(s, words) and len(props) < MAX_PROPS and not any(p["kind"] == kind for p in props):
                props.append({"kind": kind, "sentence": i})
    fx = []
    for i, s in enumerate(sents):
        for kind, words in _KW_FX:
            if _has(s, words) and len(fx) < MAX_FX and not any(f["kind"] == kind and f["sentence"] == i for f in fx):
                fx.append({"kind": kind, "sentence": i})
    if n > 1 and not any(f["sentence"] == n - 1 for f in fx):
        fx.append({"kind": "heartbeat", "sentence": n - 1})          # penutup: detak jantung
    if n > 2 and not any(f["kind"] == "flicker" for f in fx):
        fx.append({"kind": "flicker", "sentence": n // 2})
    spec = {"style": "story", "genre": "horror", "setting": setting, "time": tm, "characters": chars, "props": props, "fx": fx}
    out = normalize_spec(spec, n)
    if not setting:
        out["setting"] = ""
    if not _has(whole, ("hujan", "badai", "petir", "kilat", "storm", "senja", "magrib", "maghrib", "petang", "dusk", "bulan merah", "bulan darah", "blood moon")):
        out["time"] = ""
    return out


# ---------------------------------------------------------------- rencana AI
_GENRE_BRIEF = {
    "horror": ("horor 2D bergaya siluet (karakter hitam pekat, latar gelap, kabut)",
               "tall = sosok tinggi kurus misterius; ghost = hantu berkerudung putih dengan mata menyala. Tokoh utama (manusia) biasanya di kiri; sosok seram di kanan. "
               "wolf = serigala berkaki empat (hewan, bukan manusia); pose howl = menengadah melolong, cocok saat teks menyebut lolongan, terutama dengan latar cliff (tebing berbatu dengan bulan purnama besar).",
               "Efek kejut (flash, zoom, shake, glitch) hanya untuk 1-3 momen puncak; horor bekerja dengan jeda.",
               "blood_moon = bulan merah; storm = hujan/badai."),
    "noir": ("detektif noir 2D bergaya siluet (kota malam, hujan, lampu jalan, bayangan tajam)",
             "detective = detektif berjas panjang dan topi fedora (tokoh utama, biasanya di kiri); femme = wanita misterius bertopi lebar; thug = preman bertubuh besar bertopi pet. "
             "smoke = merokok (letakkan juga properti smoke), lean = bersandar santai.",
             "Suasana dibangun pelan: hujan, kabut, lampu jalan, tirai jendela. Efek kejut (flash, shake, zoom) hanya untuk 1-2 momen puncak, mis. tembakan atau pengungkapan.",
             "storm = hujan; dusk = senja."),
    "fairy": ("dongeng / fabel Nusantara 2D bergaya siluet wayang / potongan kertas (palet hangat, hutan, istana, kampung, padang; raja, putri, hewan)",
              "king = raja bermahkota berjubah; princess = putri bergaun bermahkota; farmer = petani bercaping; child/man/woman = rakyat biasa; "
              "kancil = kancil cerdik (rusa kecil); tiger = harimau; turtle = kura-kura (hewan berjalan di tanah, ukuran lebih kecil dari manusia). "
              "Tokoh utama biasanya di kiri. cheer = bersorak gembira, bow = membungkuk memberi hormat. "
              "wolf = serigala (hewan berkaki empat, penjahat atau pengganggu cerita); pose howl = menengadah melolong. Latar cliff tidak tersedia di dongeng: tebing dipakai sebagai meadow.",
              "Suasana lembut dan hangat, tanpa efek kejut. fireflies (kunang-kunang) cocok untuk malam / senja di hutan, padang, kampung (until = kalimat berakhirnya); "
              "sparkle (percikan sihir) hanya untuk 1-2 momen ajaib. Properti chest membuka peti harta, bird = burung terbang, flower = bunga.",
              "day = siang cerah; dawn = pagi; dusk = senja hangat; night = malam berbulan."),
    "fantasy": ("petualangan / fantasi 2D bergaya siluet berwarna (gunung bersalju, hutan ajaib, gua kristal bercahaya, reruntuhan kuno; penyihir, ksatria, peri, naga)",
                "wizard = penyihir berjubah, bertopi lancip, bertongkat; knight = ksatria berzirah, berpedang dan berperisai; elf = peri berambut panjang bertelinga runcing, membawa busur; "
                "dragon = naga bersayap (hewan besar berjalan di tanah, ukuran besar); man/woman/child = pengembara biasa. Tokoh utama biasanya di kiri; naga atau musuh di kanan. "
                "cast = merapal sihir (tangan terangkat), cheer = bersorak. "
                "wolf = serigala (hewan berkaki empat); pose howl = menengadah melolong, cocok dengan latar cliff (tebing berbatu dengan bulan purnama besar).",
                "Suasana petualangan megah: bangun pelan dari tenang menuju momen puncak. fireflies (kunang-kunang) cocok untuk hutan ajaib / gua / malam (until = kalimat berakhirnya); "
                "sparkle (percikan sihir) tiap kali tokoh merapal mantra atau benda ajaib muncul; flash (kilatan) hanya 1-2 kali untuk ledakan sihir. "
                "Properti: crystal = kristal bercahaya, torch = obor, sword = pedang tertancap di batu, portal = gerbang sihir berputar, mushroom = jamur bercahaya, chest = peti harta, bird = burung terbang.",
                "day = siang cerah; dawn = fajar; dusk = senja ungu-jingga; night = malam berbintang bercahaya toska."),
    "education": ("edukasi 2D bergaya kartun datar berwarna yang bersih; latar, tokoh, dan alur mengikuti isi naskah (rumah, kota, desa, alam, tempat kerja, sekolah, dll.)",
                  "man / woman / child = orang sesuai perannya di naskah; farmer = petani; kancil / tiger / turtle / wolf = hewan bila dibahas. Jangan menambah guru atau murid bila narasi tidak menyebutnya. "
                  "point = menunjuk / menjelaskan, reach = mengambil, cheer = bersorak saat berhasil, bow = memberi hormat.",
                  "Suasana jelas, informatif, dan ramah; tanpa efek kejut. Pilih setting dari tempat atau topik yang dibahas; classroom / library / lab / campus HANYA bila narasi memang berlangsung di sana. "
                  "sparkle (percikan bintang) HANYA untuk 1-2 momen 'aha' / ide muncul. Benda yang tidak ada di properti bawaan cukup sebut di narasi, nanti digambar sebagai objek.",
                  "day = siang terang; dawn = pagi; dusk = senja hangat; night = malam."),
}
_GENRE_FX_HELP = ("flash = kilat, shake = guncang, zoom = kaget, glitch, blackout = gelap sesaat, flicker = lampu berkedip, heartbeat = detak jantung.",
                  "fireflies = kunang-kunang melayang, sparkle = percikan sihir bintang, rain = hujan, fog = kabut tipis.",
                  "fireflies = kunang-kunang melayang, sparkle = percikan sihir bintang, fog = kabut tipis, rain = hujan, flash = kilatan cahaya sihir (jarang).",
                  "sparkle = percikan bintang untuk momen 'aha' / ide muncul (jarang).")


def _cast_hint(cast):
    """Kalimat prompt: pemeran tetap cerita (tokoh yang sama = id dan kind yang sama di semua scene)."""
    if not cast:
        return ""
    rows = "; ".join(f"id={e['id']} kind={e['kind']}" + (f" (disebut juga: {', '.join(e['alias'][:3])})" if e.get("alias") else "") for e in cast)
    return ("PEMERAN TETAP cerita (satu tokoh = satu id dan kind yang SAMA di semua scene, supaya rupanya konsisten): " + rows + ". "
            "Bila tokoh itu muncul di scene ini, pakai id dan kind persis seperti di atas; JANGAN mengganti kind atau memberi rupa lain, "
            "dan JANGAN menulis color untuk mereka (sudah ditetapkan). Tokoh yang belum ada di daftar boleh ditambah dengan id baru.\n")


def _plan_prompt(sentences, theme="", genre="horror", cast=None):
    genre = genre if genre in GENRES else "horror"
    brief, kinds_help, pace, times_help = _GENRE_BRIEF[genre]
    narasi = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences))
    ex_set, ex_kind, ex_prop = GENRE_SETTINGS[genre][0], GENRE_KINDS[genre][0], GENRE_PROPS[genre][0]
    ex_time = "dusk" if genre in _FILTERED_GENRES else "night"
    ex_fx = ('{"kind":"sparkle","sentence":1}' if genre == "education" else
             '{"kind":"flash","sentence":1,"word":"petir"}' if genre not in _FILTERED_GENRES else '{"kind":"fireflies","sentence":0}')
    fx_help = _GENRE_FX_HELP[{"fairy": 1, "fantasy": 2, "education": 3}.get(genre, 0)]
    return (
        f"Kamu sutradara video cerita {brief}. Narasi satu scene, kalimat bernomor mulai dari 0:\n"
        f"{narasi}\n\n" + (f"Tema video: {theme}\n" if theme else "") + _cast_hint(cast) +
        f'Balas HANYA JSON: {{"setting":"{ex_set}","time":"{ex_time}","characters":[{{"id":"tokoh","kind":"{ex_kind}","x":"left","to":0.45,"enter":0,"exit":null,'
        f'"approach":false,"acts":[{{"sentence":0,"pose":"walk"}}]}}],"props":[{{"kind":"{ex_prop}","sentence":1,"x":0.3}}],'
        f'"fx":[{ex_fx}]}}\n'
        "Aturan:\n"
        f"- setting: {'|'.join(GENRE_SETTINGS[genre])}. time: {'|'.join(GENRE_TIMES[genre])} ({times_help}).\n"
        f"- characters (maks {MAX_CHARS}): kind {'|'.join(GENRE_KINDS[genre])} ({kinds_help}) "
        "x: left|center|right atau 0-1; to = posisi akhir bila berjalan; enter = kalimat saat tokoh muncul; exit = kalimat berakhir (null = sampai scene selesai); "
        "approach true = sosok makin dekat; acts = pose per kalimat: " + "|".join(GENRE_POSES[genre]) + ".\n"
        + ("- characters boleh diberi \"color\" (warna baju / bulu): merah|biru|hijau|kuning|oranye|ungu|merah muda|putih|hitam|cokelat|toska|abu, "
           "HANYA bila narasi menyebut warnanya (mis. \"jubah merah\"); kalau tidak disebut, jangan isi.\n" if genre in COLOR_GENRES else "") +
        f"- props (maks {MAX_PROPS}): kind {'|'.join(GENRE_PROPS[genre])}, sentence, x 0-1 opsional. Pakai yang benar-benar disebut / mendukung suasana.\n"
        f"- fx (maks {MAX_FX}): kind {'|'.join(GENRE_FX[genre])}, sentence, word = SATU kata persis dari kalimat itu sebagai pemicu (opsional), until = kalimat berakhirnya efek menetap "
        f"(blood, rain, fog, fireflies). {fx_help}\n"
        f"- Tahan diri: {pace}\n"
        "- Jangan menambah detail yang tidak ada di narasi.\n"
    )


def ai_spec(sentences, api_key=None, theme="", tag="scene", genre="horror", cast=None):
    """Rencana cerita dari AI (Gemini lalu Groq lewat story_gen._ai_json). None bila AI tidak tersedia / gagal.
    cast = pemeran tetap cerita (lihat normalize_cast): dipakai agar tokoh yang sama memakai id / kind yang sama di tiap scene."""
    from . import story_gen
    try:
        raw = story_gen._ai_json(_plan_prompt(sentences, theme, genre, cast), api_key, story_gen.GEMINI_DEFAULT_MODEL, expect="object",
                                 max_tokens=2048, tag=f"{tag} cerita")
    except Exception as e:  # noqa: BLE001  AI gagal -> kata kunci
        print(f"[cerita] {tag}: AI gagal: {e}", flush=True)
        return None
    if not isinstance(raw, dict) or not (raw.get("characters") or raw.get("props") or raw.get("fx")):
        return None
    raw["genre"] = genre
    return normalize_spec(raw, len(sentences))


# ---------------------------------------------------------------- pemeran tetap (tokoh konsisten antar scene)
# Tiap scene direncanakan AI sendiri-sendiri, jadi tokoh yang sama bisa berganti id / kind / warna / ukuran (dan kulitnya, karena
# diundi dari id + kind). Pemeran tetap = daftar tokoh SATU cerita: AI menyusunnya sekali dari seluruh naskah, lalu tiap scene
# dipaksa memakai rupa yang sama (apply_cast).
MAX_CAST = 6
_GENERIC_ID = re.compile(r"^(tokoh|karakter|character|char|hero|utama|main|protagonis|pemeran|figure)\d*$")


def normalize_cast(raw, genre="horror"):
    """Daftar pemeran bersih: [{id, kind, color, size, alias[], fixed}]. raw = list atau {"cast": [...]}."""
    genre = genre if genre in GENRES else "horror"
    items = raw.get("cast") if isinstance(raw, dict) else raw
    out = []
    for i, c in enumerate(items if isinstance(items, list) else []):
        if not isinstance(c, dict) or len(out) >= MAX_CAST:
            continue
        kind = _canon(c.get("kind") or c.get("type"), KINDS, _A_KIND) or "man"
        if genre in _FILTERED_GENRES and kind not in GENRE_KINDS[genre]:
            kind = "man"
        cid = _clean_id(c.get("id") or c.get("name"), i)
        if any(e["id"] == cid for e in out):
            continue
        al = c.get("alias") or c.get("aliases") or []
        names = [c.get("name")] + (list(al) if isinstance(al, (list, tuple)) else [al])
        alias = [_clean_id(a, 0) for a in names if a and str(a).strip()]
        out.append({"id": cid, "kind": kind, "color": _parse_color(c.get("color") or c.get("warna")),
                    "size": _canon(c.get("size"), SIZES, _A_SIZE) or "medium",
                    "alias": [a for a in dict.fromkeys(alias) if a and a != cid][:6], "fixed": bool(c.get("fixed", False))})
    return out


def _cast_prompt(scenes, theme, genre):
    brief, kinds_help = _GENRE_BRIEF[genre][0], _GENRE_BRIEF[genre][1]
    body = "\n".join(f"Scene {i + 1}: " + " ".join(s) for i, s in enumerate(scenes))[:7000]
    return (
        f"Kamu sutradara video cerita {brief}. Naskah seluruh scene:\n{body}\n\n" + (f"Tema video: {theme}\n" if theme else "") +
        "Tentukan PEMERAN TETAP: tokoh yang digambar di layar, satu entri per orang / makhluk, dipakai ulang di semua scene supaya rupanya konsisten.\n"
        'Balas HANYA JSON: {"cast":[{"id":"raka","name":"Raka","kind":"' + GENRE_KINDS[genre][0] + '","color":"","size":"medium","alias":["pemuda"]}]}\n'
        "Aturan:\n"
        f"- Maks {MAX_CAST} tokoh; hanya yang benar-benar tampil dan berperan (bukan figuran sesaat).\n"
        f"- kind: {'|'.join(GENRE_KINDS[genre])} ({kinds_help})\n"
        "- Satu orang = SATU entri walau disebut dengan nama / sebutan berbeda; sebutan lain masuk `alias` (mis. \"ibu warung\", \"si ibu\").\n"
        "- id: huruf kecil tanpa spasi (nama tokoh). size: small|medium|large (anak = small, normal = medium).\n"
        "- color (warna baju / bulu): merah|biru|hijau|kuning|oranye|ungu|merah muda|putih|hitam|cokelat|toska|abu, HANYA bila naskah menyebut warnanya; kalau tidak, kosongkan.\n"
    )


def ai_cast(scenes, api_key=None, theme="", genre="horror", tag="cerita"):
    """Pemeran tetap dari seluruh naskah (scenes = daftar daftar-kalimat). [] bila AI tidak tersedia / gagal."""
    from . import story_gen
    genre = genre if genre in GENRES else "horror"
    try:
        raw = story_gen._ai_json(_cast_prompt(scenes, theme, genre), api_key, story_gen.GEMINI_DEFAULT_MODEL, expect="object",
                                 max_tokens=1024, tag=f"{tag} pemeran")
    except Exception as e:  # noqa: BLE001
        print(f"[cerita] {tag}: pemeran AI gagal: {e}", flush=True)
        return []
    cast = normalize_cast(raw, genre)
    for e in cast:
        e["fixed"] = True
    return cast


def _cast_match(c, cast, used):
    cid, kind = str(c.get("id") or ""), c.get("kind")
    for e in cast:                                           # id sama, atau sebutan lain tokoh itu
        if e["id"] not in used and (cid == e["id"] or cid in e["alias"]):
            return e
    if _GENERIC_ID.match(cid) or cid == kind:               # id generik ("tokoh", "man"): tokoh pertama yang belum dipakai dengan kind sama
        for e in cast:
            if e["id"] not in used and e["kind"] == kind:
                return e
    same = [e for e in cast if e["kind"] == kind]           # pemeran dari AI: bila hanya satu tokoh berkind itu, pasti dia
    if len(same) == 1 and same[0].get("fixed") and same[0]["id"] not in used:
        return same[0]
    return None


def apply_cast(spec, cast, lock=True):
    """Samakan tokoh scene dengan pemeran tetap `cast` (list, DIUBAH di tempat). Tokoh yang cocok (id / sebutan / kind) dipaksa
    memakai id, kind, warna, dan ukuran pemerannya; tokoh baru didaftarkan (sampai MAX_CAST) agar scene berikutnya mengikutinya.
    lock=False (spesifikasi manual dari JSON): isian spesifikasi tidak ditimpa, tokoh hanya didaftarkan."""
    if not isinstance(spec, dict) or not isinstance(cast, list):
        return spec
    genre = spec.get("genre") or "horror"
    used, chars = set(), []
    for c in spec.get("characters") or []:
        c = dict(c)
        e = _cast_match(c, cast, used)
        if e is not None:
            used.add(e["id"])
            if lock:
                old = c["kind"]
                if genre not in _FILTERED_GENRES or e["kind"] in GENRE_KINDS[genre]:
                    c["kind"] = e["kind"]
                if c["kind"] != old:                      # nilai turunan kind (cara muncul, mata hantu) ikut kind baru
                    if c.get("enter_fx") == ("fade" if old in ("ghost", "tall") else "walk"):
                        c["enter_fx"] = "fade" if c["kind"] in ("ghost", "tall") else "walk"
                    if c["kind"] == "ghost" and not c.get("eyes") and genre not in _FILTERED_GENRES:
                        c["eyes"] = "white"
                c["id"] = e["id"]
                if e.get("color"):
                    c["color"] = tuple(e["color"])
                c["size"] = e["size"]
        elif len(cast) < MAX_CAST:
            new = normalize_cast([{"id": c["id"], "kind": c["kind"], "color": c.get("color"), "size": c.get("size")}], genre)
            if new:
                cast.append(new[0])
                used.add(new[0]["id"])
        chars.append(c)
    out = dict(spec)
    out["characters"] = chars
    return out


# ================================================================ render
class StoryBoard:
    """Latar cerita 2D untuk satu scene. frame(t) -> gambar RGB baru; t = waktu absolut (detik) seperti kata di renderer."""

    def __init__(self, spec, W, H, sent_starts=None, base_t=0.0, palette=None, title_sentences=None, fx=None, words=None, ranges=None,
                 seed=0):
        self.W, self.H = int(W), int(H)
        self.starts = [float(x) for x in (sent_starts or [base_t])]
        self.base_t = float(base_t)
        spec = apply_options(normalize_spec(spec, len(self.starts)), None, manual=True)
        self.spec = spec
        self.words, self.ranges = words or [], ranges or []
        self.genre = spec["genre"]
        self.setting, self.tm = spec["setting"], spec["time"]
        if self.genre == "noir":
            self.tm = "night" if self.tm == "blood_moon" else self.tm
        self.pal = PALS[self.genre][self.tm]
        self.colorful = spec.get("look") == "color" and self.genre in COLOR_GENRES
        if self.colorful and self.genre not in ALWAYS_COLOR:
            self.pal = _color_pal(self.pal, self.tm)
        self.gy = GROUND_Y[self.setting]
        sd = int(seed) + sum(ord(c) for c in (self.setting + self.tm)) * 31
        self.sky, self.far, self.near, self.moon = _build_layers(self.setting, self.tm, self.W, self.H, self.gy, self.pal, sd, self.colorful)
        if self.spec.get("backdrop"):              # latar AI menggantikan latar bawaan (tokoh, properti, efek tetap)
            wp = int(self.W * 1.12)
            far = _SD(wp, self.H, 2)
            self.sky = bggen.paint(self.spec["backdrop"], far, self.W, wp, self.H)
            self.far, self.near, self.moon = far.out(), Image.new("RGBA", (wp, self.H), (0, 0, 0, 0)), None
        self.rim_dir = 1 if (self.moon and self.moon[0] > 0.5) else -1
        self.fog_amt = FOG_AMOUNT[self.setting] * (1.0 + (0.3 if spec["intensity"] == "high" else -0.2 if spec["intensity"] == "low" else 0.0))
        self.fog = [_fog_layer(self.W, self.H, self.pal["fog"], sd + k) for k in (1, 2)]
        self.haze = self._haze()
        self.vig = self._vignette()
        self.vig_inv = ImageOps.invert(self.vig.convert("L"))
        self.noise = [Image.effect_noise((self.W, self.H), 14).convert("RGB") for _ in range(3)]
        self.post_cfg = fx_cv.norm_post((fx or {}).get("post")) or None
        self.title_scene = self          # renderer: fase judul memanggil title_frame(t) (animasi suasana, tanpa tokoh)
        self._title_end = 0.0
        self._pose_cache = {}
        self._stm = (None, {})                   # memo keadaan tokoh per waktu (dipakai benda yang dipegang / dipakai)
        self.chars = [self._compile_char(c) for c in spec["characters"]]
        self.props = [self._compile_prop(p, i) for i, p in enumerate(spec["props"])]
        self._resolve_props()
        self.fxs = [self._compile_fx(f) for f in spec["fx"]]
        if self.tm == "storm" and not any(f["kind"] == "rain" for f in self.fxs):
            self.fxs.append({"kind": "rain", "t0": 0.0, "t1": None, "k": 0})

    # ---- antarmuka renderer
    def fit_title_timeline(self, dur):
        self._title_end = float(dur)

    def anim_areas(self, sentences=None):
        return []

    def title_frame(self, t=None):
        return self.frame(0.0 if t is None else float(t))

    # ---- kompilasi waktu
    def _T(self, s):
        return self.starts[max(0, min(len(self.starts) - 1, int(s)))]

    def _t_end(self, s):
        return None if s is None or s >= len(self.starts) else self.starts[int(s)]

    def _compile_char(self, c):
        c = dict(c)
        c["t0"] = self._T(c["enter"]) + 0.1
        c["t1"] = self._t_end(c["exit"])
        c["hpx"] = int(CHAR_H[c["size"]] * self.H * BODY[c["kind"]]["H"] * 0.25) * 4
        c["look"] = None
        if self.spec.get("look") == "color":
            outfit = _parse_color(c.get("color")) or _OUTFIT.get(c["kind"], (90, 110, 150))
            skin = _SKINS[int(_hash01("skin", c["id"], c["kind"]) * len(_SKINS)) % len(_SKINS)]
            skin = papua.SKIN.get(c["kind"], skin)
            c["look"] = (tuple(outfit), tuple(skin), tuple(_HAIR.get(c["kind"], (50, 34, 28))))
        if self.spec.get("look") in ("modern", "stickman"):
            outfit = _parse_color(c.get("color")) or _OUTFIT.get(c["kind"], (90, 110, 150))
            skin = _SKINS[int(_hash01("skin", c["id"], c["kind"]) * len(_SKINS)) % len(_SKINS)]
            skin = papua.SKIN.get(c["kind"], skin)
            c["look"] = (tuple(outfit), tuple(skin), tuple(_HAIR.get(c["kind"], (50, 34, 28))), self.spec["look"])
        if c.get("resep") and c.get("look") and self.spec.get("look") != "stickman":
            c["look"] = c["look"][:3] + ("modern", tokoh.as_key(c["resep"]))
        return c

    def _compile_prop(self, p, i):
        p = dict(p)
        p["t0"] = self._T(p["sentence"]) + 0.15
        p["t1"] = self._t_end(p["exit"])
        p["i"] = i
        return p

    def _compile_fx(self, f):
        f = dict(f)
        t = None
        if f["word"] and self.words and f["sentence"] < len(self.ranges):
            k = _find_word(self.words, self.ranges[f["sentence"]][0], self.ranges[f["sentence"]][1], f["word"])
            if k is not None:
                t = float(self.words[k]["start"]) - 0.03
        f["t0"] = t if t is not None else self._T(f["sentence"]) + 0.12
        dur = FX_DUR[f["kind"]]
        f["t1"] = self._t_end(f["until"]) if f["until"] else (None if dur is None else f["t0"] + dur)
        f["k"] = len(self.starts) * 17 + f["sentence"]
        return f

    def _haze(self):
        """Kabut tipis di belakang tokoh (naik dari garis tanah): membuat siluet hitam terbaca di atas latar gelap."""
        k = HAZE[self.setting]
        if k <= 0.01:
            return None
        bh = int(0.34 * self.H)
        g = Image.linear_gradient("L").resize((self.W, bh), Image.BILINEAR)
        a = g.point(lambda v: int(255 * k * (v / 255.0) ** 1.4))
        spr = Image.new("RGBA", (self.W, bh), tuple(_mix(self.pal["fog"], self.pal["glow"], 0.35)) + (255,))
        spr.putalpha(a)
        return spr

    def _vignette(self):
        g = Image.radial_gradient("L").resize((self.W, self.H), Image.BILINEAR)
        s = VIGNETTE.get(self.genre, 0.88)
        m = g.point(lambda v: int(255 - 255 * s * max(0.0, (v / 255.0 - 0.28) / 0.72) ** 1.6))
        return m.convert("RGB")

    # ---- tokoh
    def _pose_at(self, c, t):
        pose = "stand"
        for a in c["acts"]:
            if t >= self._T(a["sentence"]):
                pose = a["pose"]
        return pose

    def _talking(self, c, t):
        """Mulut terbuka? Hanya tokoh pembicara (tokoh berwajah pertama yang tampil), saat kata di dalam tanda kutip diucapkan."""
        if not hasattr(self, "_quoted"):
            self._quoted, inside = [], False
            for w in self.words:
                tx = str(w.get("text", "")).strip("*_ ")
                opens = tx.startswith(('"', "\u201c"))
                closes = tx.rstrip(".,!?;:*_) ").endswith(('"', "\u201d"))
                inside = inside or opens
                if inside or w.get("quote"):
                    self._quoted.append((float(w["start"]), float(w["end"])))
                if closes:
                    inside = False
        hit = next((a for a, b in self._quoted if a <= t < b - 0.04), None)
        if hit is None:
            return False
        for o in self.chars:
            if (o.get("look") and len(o["look"]) >= 4 and o["kind"] not in ANIMALS and o["kind"] != "ghost"
                    and o["t0"] <= t and (o["t1"] is None or t < o["t1"])):
                return o is c and int((t - hit) * 9) % 2 == 0
        return False

    def _char_state(self, c, t):
        """dict(spr, cx, cy, feet, alpha, eyes, scale) tokoh pada waktu t, atau None bila belum / tidak lagi tampil."""
        if t < c["t0"] or (c["t1"] is not None and t >= c["t1"] + EXIT_T):
            return None
        W, H = self.W, self.H
        tt = t - c["t0"]
        pose = self._pose_at(c, t)
        walk_in = c["enter_fx"] == "walk" and tt < 2.4
        x, alpha, dy = c["x"], 1.0, 0.0
        if walk_in:
            start = -0.15 if c["x"] < 0.5 else 1.15
            u = _clamp(tt / 2.4)
            x = start + (c["x"] - start) * (1 - (1 - u) ** 2)
            pose = "walk"
            alpha = min(1.0, tt / 0.3)
        elif c["enter_fx"] == "fade":
            alpha = _clamp(tt / ENTER_T)
        elif c["enter_fx"] == "rise":
            u = _clamp(tt / ENTER_T)
            alpha, dy = u, (1 - u) * 0.12 * H
        if pose in ("walk", "run") and not walk_in:
            to = c["to"] if c["to"] is not None else c["x"] + (0.22 if c["facing"] == "right" else -0.22)
            t_move0 = 2.4 if c["enter_fx"] == "walk" else 0.0
            x = c["x"] + (to - c["x"]) * _clamp((tt - t_move0) / (5.0 if pose == "walk" else 2.6))
        if c["t1"] is not None and t >= c["t1"]:
            alpha *= 1.0 - _clamp((t - c["t1"]) / EXIT_T)
        ph = (t * (1.7 if pose == "run" else 1.1 if pose == "walk" else 0.4)) % 1.0
        scale = 0.78 + 0.34 * _clamp(tt / 14.0) if c["approach"] else 1.0
        spr, base_y, eyes = _figure(c["kind"], pose, ph, c["hpx"], c["facing"], c["eyes"], self.rim_dir, self.pal["glow"], self.pal.get("body", (6, 7, 10)), c.get("look"), self._talking(c, t))
        w0, h0 = spr.width, spr.height
        hands = list(spr.info.get("hands") or [])
        pts = dict(spr.info.get("pts") or {})
        if abs(scale - 1.0) > 0.01:
            spr = spr.resize((max(2, int(w0 * scale)), max(2, int(h0 * scale))), Image.BILINEAR)
            base_y, eyes = base_y * scale, [(ex * scale, ey * scale) for ex, ey in eyes]
            hands = [(hx * scale, hy * scale) for hx, hy in hands]
            pts = {k: (v[0] * scale, v[1] * scale, v[2] * scale) for k, v in pts.items()}
        rel = scale * CHAR_H[c["size"]] / CHAR_H["medium"]          # lebih besar = lebih dekat = sedikit lebih rendah
        feet = min(0.68 * H, self.gy * H + (rel - 1.0) * 0.03 * H + dy)
        cx = x * W
        cy = feet - base_y + spr.height / 2.0
        hands_abs = [(cx - spr.width / 2.0 + hx, cy - spr.height / 2.0 + hy) for hx, hy in hands]
        pts_abs = {k: (cx - spr.width / 2.0 + v[0], cy - spr.height / 2.0 + v[1], v[2]) for k, v in pts.items()}
        return {"spr": spr, "cx": cx, "cy": cy, "feet": feet, "alpha": alpha, "eyes": eyes, "scale": scale,
                "hands": hands_abs, "pts": pts_abs, "hpx": c["hpx"] * scale, "facing": c["facing"], "kind": c["kind"]}

    # ---- properti
    def _custom_sprite(self, p, th=None, tw=None):
        """Sprite objek buatan AI (bentuk poligon). th = tinggi target (px), tw = lebar target (px); keduanya None = ukuran menurut `size`.
        Mode berwarna: warna asli; selain itu: siluet satu warna."""
        key = "_spr" + (("w%d" % (int(tw) // 4)) if tw is not None else ("" if th is None else "%d" % (int(th) // 6)))
        spr = p.get(key)
        if spr is None:
            shapes, asp = scene2d._custom_shapes(p["shapes"])
            asp = max(0.2, float(asp or 1.0))
            if tw is not None:
                w = max(12, int(min(0.40 * self.W, tw)))
            elif th is None:
                sz = {"small": 0.75, "medium": 1.0, "large": 1.3}[p["size"]]
                w = max(24, int(min(0.30 * self.W * sz, 0.30 * self.H * sz / asp)))
            else:
                w = max(12, int(min(0.40 * self.W, max(12.0, th) / asp)))
            spr = scene2d.render_shapes(shapes, w, max(12, int(w * asp)), {}, None, 0)
            if not self.colorful:
                sil = Image.new("RGBA", spr.size, tuple(self.pal.get("body", (6, 7, 10))) + (255,))
                sil.putalpha(spr.getchannel("A"))
                spr = sil
            p[key] = spr
        return spr

    def _cbbox(self, p):
        """Kotak luar bentuk (x0, y0, x1, y1) pada satuan lebar sprite; anchors dinyatakan sebagai pecahan kotak ini."""
        bb = p.get("_bb")
        if bb is None:
            shapes, _asp = scene2d._custom_shapes(p["shapes"])
            xs = [q[0] for s in shapes for q in s["pts"]]
            ys = [q[1] for s in shapes for q in s["pts"]]
            bb = (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, 1.0, 1.0)
            p["_bb"] = bb
        return bb

    def _canchor(self, p, spr, name, slot=None):
        """Titik jangkar `name` (base | grip | fit | top) dalam piksel sprite (dari pojok kiri-atas). top -> (x0, x1, y)."""
        x0, y0, x1, y1 = self._cbbox(p)
        a = (p.get("anchors") or {}).get(name) or (_FIT_DEFAULT.get(slot) if name == "fit" else None) or _ANCHOR_DEFAULT[name]
        bw, bh, w = max(1e-6, x1 - x0), max(1e-6, y1 - y0), float(spr.width)
        if name == "top":
            return ((x0 + a[0] * bw) * w, (x0 + a[1] * bw) * w, (y0 + a[2] * bh) * w)
        return ((x0 + a[0] * bw) * w, (y0 + a[1] * bh) * w)

    def _resolve_props(self):
        """Hubungkan objek custom satu sama lain dan ke tokoh: benda `on` mencari penyangganya (menurut nama), `held` / `worn` / `beside`
        mencari pemegangnya; relasi yang tidak bisa dipenuhi turun jadi `ground`. Penyangga digambar lebih dulu dari benda di atasnya."""
        cust = [p for p in self.props if p["kind"] == "custom"]
        byname = {}
        for p in cust:
            if p.get("name"):
                byname.setdefault(p["name"].lower(), p)
        for p in cust:
            pl, p["_tp"] = p.get("place") or "ground", None
            if pl == "on":
                tg = str(p.get("target") or "").strip().lower()
                q = byname.get(tg) or next((v for k, v in byname.items() if tg and (tg in k or k in tg) and v is not p), None)
                if q is None or q is p:
                    pl = "ground"
                else:
                    p["_tp"] = q
            if pl in ("held", "worn", "beside") and self._holder_char(p) is None:
                pl = "ground"
            p["_pl"] = pl
        for p in cust:                                   # putus rantai melingkar / terlalu dalam
            q, seen = p, set()
            while q is not None and q["_pl"] == "on":
                if id(q) in seen or len(seen) > 3:
                    p["_pl"], p["_tp"] = "ground", None
                    break
                seen.add(id(q))
                q = q["_tp"]
        held_n, on_n = {}, {}
        for p in cust:
            if p["_pl"] == "held":
                k = self._holder_char(p)["id"]
                p["_hi"] = held_n.get(k, 0) % 2          # benda kedua yang dipegang tokoh yang sama memakai tangan satunya
                held_n[k] = held_n.get(k, 0) + 1
            elif p["_pl"] == "on":
                k = id(p["_tp"])
                p["_ox"] = (0.5, 0.24, 0.76, 0.37, 0.63)[on_n.get(k, 0) % 5]      # beberapa benda di satu permukaan tidak menumpuk
                on_n[k] = on_n.get(k, 0) + 1

        def depth(p, d=0):
            return 0 if p["kind"] != "custom" or p.get("_pl") != "on" or d > 4 else 1 + depth(p["_tp"], d + 1)

        def front(p, d=0):
            if p["kind"] != "custom" or d > 4:
                return False
            return p["_pl"] in ("held", "worn") or (p["_pl"] == "on" and front(p["_tp"], d + 1))

        for p in cust:
            p["_front"] = front(p)                       # digambar di depan tokoh (dipegang / dipakai, atau bertumpu pada benda seperti itu)
        self.props.sort(key=depth)

    def _holder_char(self, p):
        """Tokoh yang memegang / memakai / didekati properti custom (cocok id atau jenis), atau None."""
        if "_hc" not in p:
            h = str(p.get("holder") or "").strip().lower()
            hit = None
            for c in self.chars:
                if h and (c["id"].lower() == h or c["kind"] == h):
                    hit = c
                    break
            p["_hc"] = hit
        return p["_hc"]

    def _cstate(self, c, t):
        """_char_state dengan memo per waktu: beberapa benda bisa menempel pada tokoh yang sama dalam satu frame."""
        if self._stm[0] != t:
            self._stm = (t, {})
        memo = self._stm[1]
        if c["id"] not in memo:
            memo[c["id"]] = self._char_state(c, t)
        return memo[c["id"]]

    def _prop_alpha(self, p, t):
        if t < p["t0"] or (p["t1"] is not None and t >= p["t1"] + 0.5):
            return 0.0
        a = _clamp((t - p["t0"]) / 0.6)
        if p["t1"] is not None and t >= p["t1"]:
            a *= 1.0 - _clamp((t - p["t1"]) / 0.5)
        return a

    def _body_pt(self, st, slot):
        """Titik tubuh (x, y, ukuran) tempat benda `worn` menempel: dari rangka tokoh; tokoh tanpa rangka (hewan, hantu) diperkirakan dari sprite."""
        pt = (st.get("pts") or {}).get(slot)
        if pt:
            return pt
        spr = st["spr"]
        sw, sh = float(spr.width), float(spr.height)
        side = 1 if st["facing"] == "right" else -1
        cx, cy = st["cx"], st["cy"]
        return {"head": (cx + side * 0.28 * sw, cy - 0.18 * sh, 0.12 * sh),
                "eyes": (cx + side * 0.34 * sw, cy - 0.16 * sh, 0.12 * sh),
                "torso": (cx, cy, 0.45 * sw),
                "back": (cx - side * 0.05 * sw, cy - 0.08 * sh, 0.35 * sw),
                "feet": (cx, st["feet"], 0.25 * sw)}.get(slot, (cx, cy, 0.4 * sw))

    def _cres(self, p, spr, L, T, a, foot=None):
        x0, x1, ys = self._canchor(p, spr, "top")
        return {"spr": spr, "L": L, "T": T, "a": a, "foot": foot, "surf": (L + x0, L + x1, T + ys)}

    def _clay(self, p, t, depth=0):
        """Letak objek custom pada waktu t: dict(spr, L, T, a, foot, surf), atau None bila belum / tidak lagi tampil.
        L, T = pojok kiri-atas sprite; surf = (x kiri, x kanan, y) permukaan atas, tempat benda lain bisa diletakkan."""
        if depth > 4:
            return None
        a = self._prop_alpha(p, t)
        if a <= 0.004:
            return None
        H = self.H
        place, rel = p.get("_pl") or p.get("place") or "ground", p.get("rel_h")
        if place == "on" and p.get("_tp") is None:
            place = "ground"
        adult = CHAR_H["medium"] * H
        if place in ("held", "worn", "beside"):
            c = self._holder_char(p)
            st = self._cstate(c, t) if c is not None else None
            if st is None:                               # pemilik belum muncul / sudah pergi
                return None
            a *= st["alpha"]
            ref = st["hpx"]
            side = 1 if st["facing"] == "right" else -1
            if place == "held":
                spr = self._custom_sprite(p, (rel or 0.22) * ref)
                hands = st.get("hands") or []
                if hands:
                    hx, hy = hands[min(int(p.get("_hi", 0)), len(hands) - 1)]
                else:
                    hx, hy = st["cx"] + side * 0.16 * ref, st["feet"] - 0.45 * ref
                gx, gy = self._canchor(p, spr, "grip")
                return self._cres(p, spr, hx - gx, hy - gy, a)           # titik genggam benda menempel di tangan, ikut bergerak
            if place == "worn":
                slot = p.get("slot") or "torso"
                bx, by, ext = self._body_pt(st, slot)
                if slot == "head":
                    spr, by = self._custom_sprite(p, tw=2.7 * ext), by - 0.72 * ext      # topi menutup bagian atas kepala
                elif slot == "eyes":
                    spr = self._custom_sprite(p, tw=1.9 * ext)
                elif slot == "feet":
                    spr = self._custom_sprite(p, tw=1.1 * ext)
                else:
                    spr = self._custom_sprite(p, (rel or _WORN_REL.get(slot, 0.35)) * ref)
                fx, fy = self._canchor(p, spr, "fit", slot)
                return self._cres(p, spr, bx - fx, by - fy, a)
            spr = self._custom_sprite(p, (rel or 0.30) * ref)             # beside: di samping kaki tokoh
            x, y = st["cx"] + side * 0.30 * ref, st["feet"]
            bx, by = self._canchor(p, spr, "base")
            return self._cres(p, spr, x - bx, y + 2 - by, a, foot=(x, y))
        if place == "on":
            lay = self._clay(p["_tp"], t, depth + 1)
            if lay is None:                              # penyangga belum tampil
                return None
            xl, xr, ys = lay["surf"]
            a *= lay["a"]
            th = (rel or 0.12) * adult
            spr = self._custom_sprite(p, th)
            span = xr - xl
            if span > 8 and spr.width > 0.9 * span:      # tidak boleh lebih lebar dari permukaan penyangganya
                spr = self._custom_sprite(p, th * 0.9 * span / spr.width)
            sx = xl + float(p.get("_ox", 0.5)) * span
            if span > spr.width:
                sx = min(max(sx, xl + spr.width / 2.0), xr - spr.width / 2.0)
            else:
                sx = (xl + xr) / 2.0
            bx, by = self._canchor(p, spr, "base")
            return self._cres(p, spr, sx - bx, ys - by, a)               # titik tumpu benda tepat di permukaan penyangga
        x, y = self._prop_xy(p)
        if place == "high":
            spr = self._custom_sprite(p, (rel or 0.20) * adult)
            y0 = (p["y"] if p["y"] is not None else 0.26) * H + spr.height / 2.0
            return self._cres(p, spr, x - spr.width / 2.0, y0 + math.sin(t * 0.8 + p["i"]) * 0.01 * H - spr.height / 2.0, a)
        spr = self._custom_sprite(p, (rel * adult) if rel else None)       # ground
        bx, by = self._canchor(p, spr, "base")
        return self._cres(p, spr, x - bx, y + 2 - by, a, foot=(x, y))

    def _draw_custom(self, img, p, t, a, x, y):
        lay = self._clay(p, t)
        if lay is None:
            return
        spr, a = lay["spr"], lay["a"]
        if lay["foot"] is not None:                      # bayangan hanya untuk benda yang berdiri di tanah / di samping tokoh
            sh = Image.new("RGBA", (max(8, int(spr.width * 0.8)), max(6, int(spr.height * 0.08))), (0, 0, 0, 0))
            ImageDraw.Draw(sh).ellipse([0, 0, sh.width - 1, sh.height - 1], fill=(0, 0, 0, 90))
            _paste(img, sh.filter(ImageFilter.GaussianBlur(3)), lay["foot"][0], lay["foot"][1], a)
        _paste(img, spr, lay["L"] + spr.width / 2.0, lay["T"] + spr.height / 2.0, a)

    def _prop_xy(self, p):
        W, H = self.W, self.H
        if p["kind"] == "custom":                 # berdiri di tanah; x bergilir agar tidak menumpuk (tokoh biasanya di tengah)
            cx = (0.84, 0.16, 0.68, 0.32, 0.92)[p["i"] % 5]
            return (p["x"] if p["x"] is not None else cx) * W, (p["y"] if p["y"] is not None else self.gy + 0.05) * H
        if p["kind"] in papua.PROPS:
            px, py = papua.PROP_XY[p["kind"]]
            return (p["x"] if p["x"] is not None else px) * W, (p["y"] if p["y"] is not None else self.gy + py) * H
        dx = {"window": 0.78, "lantern": 0.5, "door": 0.28, "tombstone": 0.18, "crow": 0.14, "eyes": (0.18, 0.84)[p["i"] % 2],
              "hand": 0.5, "candle": 0.55, "bat": 0.0, "streetlamp": 0.82, "neon": 0.72, "blinds": 0.5, "smoke": 0.34, "car": 0.74,
              "bird": 0.2, "flower": 0.16, "chest": 0.64, "crystal": 0.30, "torch": 0.80, "sword": 0.50, "portal": 0.62, "mushroom": 0.20}[p["kind"]]
        dy = {"window": 0.22, "lantern": 0.30, "door": self.gy, "tombstone": self.gy, "crow": 0.34, "eyes": 0.50,
              "hand": self.gy + 0.04, "candle": self.gy + 0.03, "bat": 0.2, "streetlamp": self.gy + 0.01, "neon": 0.27,
              "blinds": 0.0, "smoke": self.gy - 0.27, "car": self.gy + 0.012,
              "bird": 0.26, "flower": self.gy + 0.04, "chest": self.gy + 0.05, "crystal": self.gy + 0.04, "torch": self.gy + 0.03,
              "sword": self.gy + 0.05, "portal": self.gy + 0.03, "mushroom": self.gy + 0.06}[p["kind"]]
        return (p["x"] if p["x"] is not None else dx) * W, (p["y"] if p["y"] is not None else dy) * H

    def _draw_prop(self, img, p, t, behind):
        W, H = self.W, self.H
        if t < p["t0"] or (p["t1"] is not None and t >= p["t1"] + 0.5):
            return
        k, tt = p["kind"], t - p["t0"]
        a = _clamp(tt / 0.6)
        if p["t1"] is not None and t >= p["t1"]:
            a *= 1.0 - _clamp((t - p["t1"]) / 0.5)
        x, y = self._prop_xy(p)
        u = H * 0.001 * 1.0
        sz = {"small": 0.75, "medium": 1.0, "large": 1.3}[p["size"]]
        warm = (255, 196, 110) if self.tm != "blood_moon" else (255, 100, 60)
        front_custom = k == "custom" and bool(p.get("_front"))          # dipegang / dipakai (atau bertumpu pada itu): di depan tokoh
        if k in _BEHIND_PROPS and not behind and not front_custom:
            return
        if behind and (k not in _BEHIND_PROPS or front_custom):
            return
        if k == "custom":
            self._draw_custom(img, p, t, a, x, y)
            return
        if k in papua.PROPS:
            spr = papua.prop_sprite(k, W, sz, t)
            if k == "ponsel":
                _paste(img, _glow(int(spr.height * 0.9), (140, 190, 255), 0.45), x, y - spr.height / 2.0, a)
            _paste(img, spr, x, y - spr.height / 2.0, a)
            return
        if k == "streetlamp":
            hh = int(0.40 * H * sz)
            fl = 0.86 + 0.14 * _hash01("sl", int(t * 9), p["i"])
            if self.tm == "storm":
                fl *= 0.8 + 0.2 * _hash01("sl2", int(t * 30), p["i"])
            sd = _SD(int(0.2 * W), hh + 8, 3)
            top = 6
            sd.rect(int(0.1 * W) - 3, top + 10, int(0.1 * W) + 3, hh + 6, (5, 6, 8, 255))
            sd.line([(int(0.1 * W), top + 14), (int(0.1 * W), top + 8), (int(0.1 * W) - int(0.05 * W), top + 3)], (5, 6, 8, 255), 5)
            sd.poly([(int(0.1 * W) - int(0.075 * W), top + 3), (int(0.1 * W) - int(0.025 * W), top + 3), (int(0.1 * W) - int(0.03 * W), top + 10),
                     (int(0.1 * W) - int(0.07 * W), top + 10)], (5, 6, 8, 255))
            spr = sd.out()
            lx, ly = x - int(0.05 * W), y - hh + 10                     # kepala lampu
            cone = Image.new("RGBA", (int(0.34 * W), int(y - ly)), (0, 0, 0, 0))
            ImageDraw.Draw(cone).polygon([(int(0.15 * W), 0), (int(0.19 * W), 0), (cone.width, cone.height), (0, cone.height)],
                                         fill=warm + (int(46 * fl),))
            _paste(img, cone.filter(ImageFilter.GaussianBlur(6)), lx, (ly + y) / 2.0 + 3, a)
            _paste(img, _glow(int(0.17 * W * sz), warm, 0.65), lx, ly + 6, a * fl)
            _paste(img, _glow(int(0.30 * W * sz), warm, 0.18), lx, y - 4, a * fl)          # genangan cahaya di tanah
            _paste(img, spr, x, y - spr.height / 2.0 + 4, a)
        elif k == "neon":
            w_, h_ = int(0.30 * W * sz), int(0.085 * H * sz)
            col = (255, 64, 120) if p["i"] % 2 == 0 else (80, 220, 255)
            ph = _hash01("n", int(t * 20), p["i"])
            on = 0.35 if ph < 0.10 else 1.0
            _paste(img, _glow(int(w_ * 0.9), col, 0.50), x, y, a * on)
            sd = _SD(w_ + 12, h_ + 12, 3)
            sd.rect(0, 0, w_ + 12, h_ + 12, (6, 6, 9, 255))
            lw = max(2.0, h_ * 0.09)
            sd.line([(10, 10), (w_ + 2, 10), (w_ + 2, h_ + 2), (10, h_ + 2), (10, 10)], col + (255,), lw)
            sd.line([(w_ * 0.22, h_ * 0.75), (w_ * 0.38, h_ * 0.25), (w_ * 0.54, h_ * 0.75), (w_ * 0.70, h_ * 0.25)], tuple(min(255, c + 60) for c in col) + (255,), lw)
            _paste(img, sd.out(), x, y, a * (0.55 + 0.45 * on))
        elif k == "blinds":
            sp = _SD(W, int(0.62 * H), 1)
            n_ = 9
            for i_ in range(n_):
                x0 = (i_ / float(n_)) * W * 1.3 - 0.25 * W
                sp.poly([(x0, 0), (x0 + 0.022 * W, 0), (x0 + 0.022 * W - 0.30 * W, 0.62 * H), (x0 - 0.30 * W, 0.62 * H)], (236, 226, 200, 12))
            lay = sp.out().filter(ImageFilter.GaussianBlur(2))
            _paste(img, lay, W / 2.0, lay.height / 2.0, a * (0.9 + 0.1 * math.sin(t * 0.7)))
        elif k == "smoke":
            sz_ = max(0.5, sz)
            for i_ in range(14):
                age = (t * 0.28 + i_ / 14.0) % 1.0
                px = x + math.sin(age * 5.0 + i_ * 1.7) * 0.03 * W * age * sz_
                py = y - age * 0.17 * H * sz_
                r_ = int((5 + 24 * age) * sz_ * W / 360.0 / 3.0) * 3 + 6
                _paste(img, _glow(r_, (168, 172, 182), 0.30), px, py, a * (1.0 - age) ** 1.3)
            _paste(img, _glow(int(0.012 * W) + 2, (255, 150, 60), 0.9), x, y + 2, a * (0.7 + 0.3 * _hash01("em", int(t * 8), p["i"])))
        elif k == "car":
            w_, h_ = int(0.60 * W * sz), int(0.14 * H * sz)
            sd = _SD(w_ + 8, h_ + 8, 3)
            c = (5, 6, 8, 255)
            sd.poly([(4, h_ * 0.78), (4 + w_ * 0.05, h_ * 0.50), (4 + w_ * 0.22, h_ * 0.46), (4 + w_ * 0.32, h_ * 0.10), (4 + w_ * 0.62, h_ * 0.10),
                     (4 + w_ * 0.78, h_ * 0.46), (4 + w_ * 0.96, h_ * 0.52), (4 + w_, h_ * 0.80), (4 + w_ * 0.96, h_ * 0.92), (4, h_ * 0.92)], c)
            sd.poly([(4 + w_ * 0.35, h_ * 0.18), (4 + w_ * 0.60, h_ * 0.18), (4 + w_ * 0.72, h_ * 0.44), (4 + w_ * 0.28, h_ * 0.44)], (30, 36, 48, 255))
            for wx in (0.22, 0.76):
                sd.dot(4 + w_ * wx, h_ * 0.92, h_ * 0.17, c)
                sd.dot(4 + w_ * wx, h_ * 0.92, h_ * 0.07, (40, 42, 48, 255))
            _paste(img, _glow(int(0.22 * W * sz), warm, 0.5), x - w_ * 0.46, y - h_ * 0.35, a)
            _paste(img, sd.out(), x, y - h_ / 2.0 + 2, a)
        elif k == "window":
            w_, h_ = int(0.17 * W * sz), int(0.20 * W * sz)
            fl = 0.75 + 0.25 * _hash01("w", int(t * 14), p["i"])
            _paste(img, _glow(int(w_ * 1.7), warm, 0.45), x, y, a * fl)
            sd = _SD(w_ + 16, h_ + 16, 3)
            sd.rect(0, 0, w_ + 16, h_ + 16, (8, 8, 11, 255))
            sd.rect(8, 8, w_ + 8, h_ + 8, warm + (255,))
            if p["figure"]:
                sd.ell(w_ / 2 + 8 - w_ * 0.13, h_ * 0.30, w_ / 2 + 8 + w_ * 0.13, h_ * 0.30 + w_ * 0.28, (6, 6, 8, 255))
                sd.poly([(w_ / 2 + 8 - w_ * 0.26, h_ + 8), (w_ / 2 + 8 + w_ * 0.26, h_ + 8), (w_ / 2 + 8 + w_ * 0.12, h_ * 0.30 + w_ * 0.28),
                         (w_ / 2 + 8 - w_ * 0.12, h_ * 0.30 + w_ * 0.28)], (6, 6, 8, 255))
            sd.rect(w_ / 2 + 5, 8, w_ / 2 + 11, h_ + 8, (8, 8, 11, 255))
            sd.rect(8, h_ * 0.5, w_ + 8, h_ * 0.5 + 6, (8, 8, 11, 255))
            _paste(img, _alpha(sd.out(), fl), x, y, a)
        elif k == "lantern":
            sw = math.sin(t * 1.6 + p["i"]) * 0.05
            L = y
            bx, by = x + math.sin(sw) * L, L * math.cos(sw)
            ImageDraw.Draw(img).line([(x, 0), (bx, by - 14)], fill=(10, 10, 12), width=3)
            fl = 0.8 + 0.2 * _hash01("l", int(t * 12), p["i"])
            _paste(img, _glow(int(0.30 * W * sz), warm, 0.55), bx, by, a * fl)
            sd = _SD(40, 56, 3)
            sd.rect(6, 12, 34, 50, (8, 8, 10, 255))
            sd.rect(11, 17, 29, 45, warm + (255,))
            sd.poly([(4, 12), (36, 12), (20, 2)], (8, 8, 10, 255))
            sd.rect(4, 49, 36, 55, (8, 8, 10, 255))
            _paste(img, sd.out().resize((int(40 * sz), int(56 * sz))), bx, by, a)
        elif k == "candle":
            fl = 0.7 + 0.3 * _hash01("c", int(t * 16), p["i"])
            _paste(img, _glow(int(0.17 * W * sz), warm, 0.6), x, y - 22, a * fl)
            sd = _SD(24, 56, 3)
            sd.rect(7, 22, 17, 55, (206, 198, 176, 255))
            sd.poly([(12, 4), (7 + 1, 20), (17 - 1, 20)], warm + (255,))
            _paste(img, sd.out().resize((int(24 * sz * 1.4), int(56 * sz * 1.4))), x + math.sin(t * 9) * 0.6, y - 10, a)
        elif k == "eyes":
            op = 1.0
            ph = (t * 0.35 + p["i"] * 0.37) % 1.0
            if ph > 0.92:
                op = 0.08
            col = (255, 40, 30) if self.tm != "night" or p["i"] % 2 == 0 else (255, 235, 150)
            er = int(0.022 * W * sz)
            _paste(img, _glow(er * 5, col, 0.35), x, y, a * (0.55 + 0.45 * op))
            sd = _SD(er * 4, er * 2, 3)
            for sgn in (-1, 1):                  # mata sipit: sudut dalam lebih rendah (tatapan marah)
                cx = er * 2 + sgn * er * 1.2
                inner, outer = cx - sgn * er * 0.95, cx + sgn * er * 0.95
                sd.poly([(outer, er - er * 0.2), (cx, er - er * 0.5 * op), (inner, er + er * 0.3), (cx, er + er * 0.4 * op)], col + (255,))
            _paste(img, sd.out(), x, y, a)
        elif k == "hand":
            rise = _clamp(tt / 2.2) ** 0.7
            hh = int(0.16 * H * sz)
            sd = _SD(int(hh * 0.8), hh, 3)
            w_ = hh * 0.8
            sd.ell(w_ * 0.22, hh * 0.45, w_ * 0.78, hh * 0.92, (5, 5, 7, 255))
            for i_, ang in enumerate((-0.5, -0.22, 0.0, 0.22, 0.5)):
                fx_, fl_ = w_ * (0.3 + 0.1 * i_), hh * (0.5 if i_ in (0, 4) else 0.62) * (1 + 0.05 * math.sin(t * 6 + i_))
                sd.line([(fx_, hh * 0.55), (fx_ + math.sin(ang + 0.15 * math.sin(t * 3 + i_)) * fl_, hh * 0.55 - math.cos(ang) * fl_)],
                        (5, 5, 7, 255), w_ * 0.09)
            spr = sd.out()
            img.paste(spr, (int(x - spr.width / 2), int(y - spr.height * (0.2 + 0.7 * rise) + (1 - rise) * 0)), spr)
        elif k == "crow":
            sd = _SD(90, 70, 3)
            flap = (t % 3.4) > 3.1
            sd.ell(18, 28, 62, 52, (6, 6, 8, 255))
            sd.dot(66, 28, 9, (6, 6, 8, 255))
            sd.poly([(72, 25), (88, 31), (72, 33)], (6, 6, 8, 255))
            sd.poly([(20, 40), (2, 58), (28, 48)], (6, 6, 8, 255))
            if flap:
                sd.poly([(30, 32), (18, 4), (52, 30)], (6, 6, 8, 255))
            else:
                sd.poly([(26, 34), (48, 36), (30, 48)], (12, 12, 15, 255))
            sd.rect(40, 50, 43, 62, (6, 6, 8, 255))
            sd.dot(68, 26, 1.8, (230, 220, 200, 255))
            spr = sd.out().resize((int(90 * 1.3 * sz), int(70 * 1.3 * sz)))
            _paste(img, spr, x, y + (-0.02 * H * (1 - _clamp((t - (p["t1"] or 1e9)) / 0.5)) if p["t1"] and t >= p["t1"] else 0), a)
        elif k == "bat":
            u_ = (tt / 3.6) % 1.0
            bx, by = (-0.1 + 1.2 * u_) * W, y + math.sin(u_ * 9) * 0.04 * H
            up = math.sin(tt * 18) > 0
            sd = _SD(100, 50, 3)
            sd.dot(50, 28, 7, (6, 6, 8, 255))
            sd.poly([(46, 20), (49, 12), (52, 20)], (6, 6, 8, 255))
            wy = 6 if up else 34
            sd.poly([(46, 28), (8, wy), (22, 30), (30, 34), (40, 31)], (6, 6, 8, 255))
            sd.poly([(54, 28), (92, wy), (78, 30), (70, 34), (60, 31)], (6, 6, 8, 255))
            _paste(img, sd.out().resize((int(100 * sz * 1.5), int(50 * sz * 1.5))), bx, by, a)
        elif k == "door":
            op = _clamp(tt / 3.0) * 62
            op += 2.0 * math.sin(tt * 2.3) * _clamp(tt / 3.0)
            w_, h_ = int(0.22 * W * sz), int(0.31 * H * sz)
            c0 = math.cos(math.radians(op))
            lw = w_ * c0
            sd = _SD(w_ + 40, h_ + 12, 2)
            sd.rect(14, 6, w_ + 26, h_ + 6, (8, 8, 10, 255))
            sd.rect(20, 12, w_ + 20, h_ + 6, _mix(warm, (210, 214, 200), 0.6) + (255,) if op > 3 else (11, 12, 14, 255))
            sd.poly([(20, 12), (20 + lw, 12 + (w_ - lw) * 0.08), (20 + lw, h_ + 6 - (w_ - lw) * 0.08), (20, h_ + 6)], (14, 14, 17, 255))
            spr = sd.out()
            if op > 3:
                _paste(img, _glow(int(w_ * 1.8), (230, 232, 214), 0.35), x + w_ * 0.2, y - h_ * 0.4, a * _clamp(op / 40))
                wedge = Image.new("RGBA", (int(w_ * 2.2), int(0.12 * H)), (0, 0, 0, 0))
                ImageDraw.Draw(wedge).polygon([(int(w_ * 0.2), 0), (int(w_ * 1.1), 0), (int(w_ * 2.1), wedge.height), (0, wedge.height)],
                                              fill=(230, 232, 214, 70))
                _paste(img, wedge, x + w_ * 0.5, y + wedge.height * 0.45, a * _clamp(op / 30))
            _paste(img, spr, x, y - h_ / 2.0, a)
        elif k == "tombstone":
            w_, h_ = int(0.11 * W * sz), int(0.17 * H * sz)
            sd = _SD(w_ + 6, h_ + 6, 3)
            sd.rect(3, h_ * 0.35, w_ + 3, h_ + 4, (9, 10, 13, 255))
            sd.ell(3, 3, w_ + 3, h_ * 0.7, (9, 10, 13, 255))
            sd.line([(w_ * 0.5, h_ * 0.25), (w_ * 0.5, h_ * 0.55)], (24, 26, 32, 255), 3)
            sd.line([(w_ * 0.36, h_ * 0.35), (w_ * 0.64, h_ * 0.35)], (24, 26, 32, 255), 3)
            _paste(img, sd.out(), x, y - h_ / 2.0 + 6, a)
        elif k == "bird":
            bc = tuple(self.pal.get("body", (6, 6, 8))) + (255,)
            lift = 18
            if self.spec.get("look") == "color" and self.genre in COLOR_GENRES:          # burung berwarna (bukan siluet)
                bc = ((222, 96, 70), (70, 150, 220), (236, 190, 60))[p["i"] % 3] + (255,)
                lift = 46
            if p["x"] is None:                                    # terbang melintas pelan
                u_ = (tt / 10.0) % 1.0
                bx, by = (-0.1 + 1.2 * u_) * W, y + math.sin(u_ * 12) * 0.03 * H
            else:                                                 # melayang di sekitar titik x
                bx, by = x + math.sin(tt * 0.6) * 0.05 * W, y + math.sin(tt * 1.3) * 0.02 * H
            flap = math.sin(tt * 9.0)
            sd = _SD(80, 44, 3)
            sd.ell(26, 20, 54, 31, bc)
            sd.dot(57, 22, 5.5, bc)
            sd.poly([(61, 21), (72, 24), (61, 26)], bc)
            sd.poly([(28, 25), (12, 29), (27, 30)], bc)
            sd.poly([(34, 24), (26, 22 - 18 * flap), (50, 24)], bc)
            sd.poly([(36, 25), (40, 24 - 14 * flap), (52, 26)], tuple(min(255, c_ + lift) for c_ in bc[:3]) + (255,))
            spr = sd.out()
            _paste(img, spr.resize((int(spr.width * 1.7 * sz * H / 640.0), int(spr.height * 1.7 * sz * H / 640.0))), bx, by, a)
        elif k == "flower":
            stem = _mix(self.pal["near"], (96, 168, 92), 0.55) + (255,)
            cols = ((255, 120, 150), (255, 214, 96), (250, 250, 255))
            grow = _clamp(tt / 1.2)
            cwid, chei = int(0.20 * W * sz), int(0.15 * H * sz)
            sd = _SD(cwid, chei, 3)
            rp = cwid * 0.034
            for j in range(3):
                bx_ = cwid * (0.22 + 0.28 * j)
                hgt = chei * (0.55 + 0.18 * (j % 2)) * grow
                sw_ = math.sin(t * 1.6 + j * 1.3) * 0.05 * chei
                top = (bx_ + sw_, chei - hgt - 2)
                sd.line([(bx_, chei - 1), (bx_ + sw_ * 0.5, chei - hgt * 0.5), top], stem, max(2.0, rp * 0.5))
                for q in range(5):
                    aq = q * 2 * math.pi / 5 + j
                    sd.dot(top[0] + math.cos(aq) * rp * 1.3, top[1] + math.sin(aq) * rp * 1.3, rp, cols[j] + (255,))
                sd.dot(top[0], top[1], rp * 0.8, (255, 236, 150, 255))
            spr = sd.out()
            _paste(img, spr, x, y - spr.height / 2.0 + 2, a)
        elif k == "chest":
            cwid = int(0.16 * W * sz)
            chei = int(cwid * 0.62)
            op = _clamp((tt - 1.0) / 1.6)                         # tutup terbuka pelan, cahaya emas menyembur
            gold = (255, 214, 90)
            if op > 0.02:
                _paste(img, _glow(int(cwid * 1.6), gold, 0.55), x, y - chei * 0.9, a * min(1.0, op * 1.5))
                ray = Image.new("RGBA", (int(cwid * 1.3), int(0.3 * H)), (0, 0, 0, 0))
                ImageDraw.Draw(ray).polygon([(ray.width * 0.35, ray.height), (ray.width * 0.65, ray.height), (ray.width, 0), (0, 0)], fill=gold + (int(80 * op),))
                _paste(img, ray.filter(ImageFilter.GaussianBlur(6)), x, y - chei - ray.height / 2.0 + 6, a)
            sd = _SD(cwid + 30, chei + 30, 3)
            ox, oy = 15, 15
            bodyc, trim = (66, 38, 26, 255), (214, 160, 60, 255)
            top_y = oy + chei * 0.45
            sd.rect(ox, top_y, ox + cwid, oy + chei, bodyc)
            sd.rect(ox, top_y, ox + cwid, top_y + chei * 0.09, trim)
            lid_h = chei * 0.34 * (1.0 - 0.8 * op)
            lid_b = top_y - op * chei * 0.42
            if op > 0.02:
                sd.rect(ox + 3, lid_b, ox + cwid - 3, top_y, (255, 226, 130, 255))
            sd.rect(ox, lid_b - lid_h, ox + cwid, lid_b, bodyc)
            sd.rect(ox, lid_b - lid_h, ox + cwid, lid_b - lid_h + chei * 0.07, trim)
            sd.rect(ox + cwid * 0.46, top_y - chei * 0.03, ox + cwid * 0.54, top_y + chei * 0.17, trim)
            spr = sd.out()
            _paste(img, spr, x, y - spr.height / 2.0 + 14, a)
        elif k == "crystal":
            cols_ = ((110, 240, 255), (200, 140, 255), (255, 140, 220))
            col = cols_[p["i"] % 3]
            pulse = 0.85 + 0.15 * math.sin(t * 2.0 + p["i"])
            w_, h_ = int(0.20 * W * sz), int(0.26 * H * sz)
            grow = _clamp(tt / 1.0)
            _paste(img, _glow(int(w_ * 1.5), col, 0.55 * pulse), x, y - h_ * 0.45 * grow, a)
            sd = _SD(w_ + 20, h_ + 20, 3)
            _crystal(sd, (w_ + 20) / 2.0, h_ + 14, h_ * grow, _mix(col, (8, 10, 34), 0.5) + (255,), _mix(col, (255, 255, 255), 0.35) + (255,), None)
            spr = sd.out()
            _paste(img, spr, x, y - spr.height / 2.0 + 14, a)
        elif k == "torch":
            fl = 0.82 + 0.18 * _hash01("tf", int(t * 14), p["i"])
            hh = int(0.30 * H * sz)
            _paste(img, _glow(int(0.30 * W * sz), (255, 170, 80), 0.55 * fl), x, y - hh * 0.9, a)
            sd = _SD(int(0.12 * W) + 8, hh + 40, 3)
            cxp = (int(0.12 * W) + 8) / 2.0
            sd.poly([(cxp - 3, 40), (cxp + 3, 40), (cxp + 4, hh + 38), (cxp - 4, hh + 38)], (36, 24, 20, 255))
            sd.poly([(cxp - 9, 38), (cxp + 9, 38), (cxp + 5, 52), (cxp - 5, 52)], (60, 40, 30, 255))
            fh = 30 * fl
            sd.poly([(cxp - 9, 38), (cxp - 4, 38 - fh * 0.7), (cxp + 1, 38 - fh), (cxp + 5, 38 - fh * 0.6), (cxp + 9, 38)], (255, 150, 50, 255))
            sd.poly([(cxp - 5, 38), (cxp, 38 - fh * 0.62), (cxp + 5, 38)], (255, 232, 150, 255))
            spr = sd.out()
            _paste(img, spr, x, y - hh / 2.0 - 2, a)
        elif k == "sword":
            hh = int(0.30 * H * sz)
            shim = 0.6 + 0.4 * math.sin(t * 2.2)
            _paste(img, _glow(int(0.16 * W * sz), (150, 230, 255), 0.45 * shim), x, y - hh * 0.65, a)
            sd = _SD(int(0.14 * W) + 8, hh + 20, 3)
            cxp = (int(0.14 * W) + 8) / 2.0
            top = 10
            sd.poly([(cxp - 4, top + 8), (cxp, top), (cxp + 4, top + 8), (cxp + 4, hh - 30), (cxp - 4, hh - 30)], (214, 228, 240, 255))
            sd.rect(cxp - 14, hh - 32, cxp + 14, hh - 26, (170, 130, 60, 255))
            sd.rect(cxp - 3, hh - 26, cxp + 3, hh - 8, (90, 56, 40, 255))
            sd.dot(cxp, hh - 6, 5, (170, 130, 60, 255))
            sd.poly([(cxp - 34, hh + 12), (cxp - 22, hh - 6), (cxp - 6, hh - 14), (cxp + 8, hh - 12), (cxp + 24, hh - 4), (cxp + 36, hh + 12)], (44, 46, 58, 255))
            spr = sd.out()
            _paste(img, spr, x, y - spr.height / 2.0 + 10, a)
        elif k == "portal":
            opn = _clamp(tt / 1.4)
            if opn > 0.02:
                rx_, ry_ = 0.085 * H * sz * opn, 0.17 * H * sz * opn
                cy_ = y - ry_ - 0.01 * H
                pc = (150, 120, 255) if self.tm in ("dusk", "dawn") else (110, 220, 255)
                _paste(img, _glow(int(ry_ * 1.9), pc, 0.60), x, cy_, a)
                bw, bh = int(rx_ * 2 + 40), int(ry_ * 2 + 40)
                sd = _SD(bw, bh, 3)
                ccx, ccy = bw / 2.0, bh / 2.0
                sd.ell(ccx - rx_, ccy - ry_, ccx + rx_, ccy + ry_, _mix(pc, (255, 255, 255), 0.5) + (255,))
                sd.ell(ccx - rx_ * 0.86, ccy - ry_ * 0.90, ccx + rx_ * 0.86, ccy + ry_ * 0.90, _mix(pc, (10, 8, 40), 0.7) + (255,))
                for j in range(4):
                    spiral = []
                    for q in range(18):
                        rr = q / 17.0
                        an = j * math.pi / 2 + t * 2.0 + rr * 3.4
                        spiral.append((ccx + math.cos(an) * rr * rx_ * 0.82, ccy + math.sin(an) * rr * ry_ * 0.86))
                    sd.line(spiral, _mix(pc, (255, 255, 255), 0.35) + (255,), 2.0)
                for q in range(10):
                    an = t * 1.4 + q * 0.63
                    sd.dot(ccx + math.cos(an) * rx_ * 1.04, ccy + math.sin(an) * ry_ * 1.04, 2.4, (255, 255, 255, 255))
                _paste(img, sd.out(), x, cy_, a)
        elif k == "mushroom":
            mcols = ((120, 236, 255), (255, 140, 230), (170, 150, 255))
            w_, h_ = int(0.20 * W * sz), int(0.10 * H * sz)
            pulse = 0.8 + 0.2 * math.sin(t * 2.4 + p["i"])
            grow = _clamp(tt / 0.9)
            sd = _SD(w_ + 20, h_ + 20, 3)
            for j, (dx, sc) in enumerate(((0.28, 0.8), (0.55, 1.0), (0.80, 0.65))):
                col = mcols[(p["i"] + j) % 3]
                _paste(img, _glow(int(h_ * 1.4 * sc), col, 0.55 * pulse), x + (dx - 0.5) * w_, y - h_ * 0.5 * grow, a)
                _mushroom(sd, 10 + dx * w_, h_ + 12, h_ * 0.5 * sc * grow, col)
            spr = sd.out()
            _paste(img, spr, x, y - spr.height / 2.0 + 12, a)

    def _fireflies(self, img, t, a):
        """Kunang-kunang: titik cahaya kuning yang melayang pelan dan berkedip."""
        W, H = self.W, self.H
        for i in range(26):
            r1, r2, r3 = _hash01("ff", i, 1), _hash01("ff", i, 2), _hash01("ff", i, 3)
            px = ((r1 + 0.035 * math.sin(t * (0.3 + 0.4 * r2) + i * 1.7) + 0.012 * t * (r3 - 0.5)) % 1.0) * W
            py = (0.38 + 0.40 * r2 + 0.04 * math.sin(t * (0.4 + 0.4 * r3) + i * 2.0)) * H
            tw = 0.5 + 0.5 * math.sin(t * (1.2 + 1.6 * r3) + i * 3.1)
            rad = int(H * (0.012 + 0.004 * (i % 3)))
            _paste(img, _glow(rad * 3, (255, 236, 130), 0.9), px, py, a * tw)
            _paste(img, _glow(max(3, rad // 2), (255, 255, 225), 1.0), px, py, a * tw)

    def _sparkles(self, img, t, e):
        """Percikan sihir: bintang empat sudut yang muncul bergantian di sekitar tokoh pertama (atau tengah layar)."""
        W, H = self.W, self.H
        cx, cy = 0.5 * W, 0.45 * H
        for c in self.chars:
            st = self._char_state(c, t)
            if st:
                cx, cy = st["cx"], st["cy"] - st["spr"].height * 0.2
                break
        d = ImageDraw.Draw(img)
        cols = ((255, 236, 170), (255, 255, 255), (255, 190, 220), (190, 230, 255))
        for i in range(30):
            u = (e - _hash01("sp", i, 0) * 1.6) / 1.1
            if u <= 0 or u >= 1:
                continue
            ang = _hash01("sp", i, 1) * 6.283
            rad = (0.05 + 0.20 * _hash01("sp", i, 2)) * H * (0.4 + 0.9 * u)
            px, py = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad * 0.8 - u * 0.04 * H
            sz = (0.012 + 0.016 * _hash01("sp", i, 3)) * H * math.sin(math.pi * u)
            col = cols[i % 4]
            _paste(img, _glow(max(8, (int(sz * 3) // 4) * 4), col, 0.6), px, py, 1.0)
            d.polygon([(px, py - sz * 2), (px + sz * 0.4, py - sz * 0.4), (px + sz * 2, py), (px + sz * 0.4, py + sz * 0.4),
                       (px, py + sz * 2), (px - sz * 0.4, py + sz * 0.4), (px - sz * 2, py), (px - sz * 0.4, py - sz * 0.4)], fill=col)

    # ---- efek
    def _active(self, f, t):
        return t >= f["t0"] and (f["t1"] is None or t < f["t1"])

    def _rain(self, img, t, a):
        W, H = self.W, self.H
        rnd = random.Random(int(t * 30) * 13 + 5)
        d = ImageDraw.Draw(img)
        col = _mix(self.pal["fog"], (200, 215, 235), 0.45)
        for _ in range(int(110 * a) + 20):
            x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.9)
            ln = rnd.uniform(0.02, 0.05) * H
            d.line([(x, y), (x - ln * 0.18, y + ln)], fill=col, width=1 if rnd.random() < 0.7 else 2)

    def _glitch(self, img, t, k):
        W, H = self.W, self.H
        rnd = random.Random(int(t * 24) * 7 + k)
        out = img.copy()
        for _ in range(5):
            y, h = rnd.randint(0, H - 100), rnd.randint(10, 90)
            dx = rnd.randint(-int(0.06 * W), int(0.06 * W))
            out.paste(img.crop((0, y, W, y + h)), (dx, y))
        r, g, b = out.split()
        return Image.merge("RGB", (ImageChops.offset(r, 6, 0), g, ImageChops.offset(b, -6, 0)))

    def _camera(self, img, t, zpulse, shake):
        W, H = self.W, self.H
        z = 1.0 + zpulse
        if self.spec["camera"]:
            z += min(0.07, 0.0035 * max(0.0, t - self.base_t))
        if z < 1.003 and not shake[0] and not shake[1]:
            return img
        cw, chh = W / z, H / z
        cx = _clamp(W / 2.0 + shake[0], cw / 2.0, W - cw / 2.0)
        cy = _clamp(H * 0.52 + shake[1], chh / 2.0, H - chh / 2.0)
        return img.resize((W, H), Image.BILINEAR, box=(cx - cw / 2.0, cy - chh / 2.0, cx + cw / 2.0, cy + chh / 2.0))

    def frame(self, t):
        W, H = self.W, self.H
        inten = {"low": 0.7, "mid": 1.0, "high": 1.3}[self.spec["intensity"]]
        img = self.sky.copy()
        sway = math.sin(t * 0.15)
        ox_far, ox_near = int((0.5 + 0.5 * sway) * 0.06 * W), int((0.5 + 0.5 * sway) * 0.11 * W)
        img.paste(self.far, (-ox_far, 0), self.far)
        if self.haze is not None:
            img.paste(self.haze, (0, int(self.gy * self.H - self.haze.height + 0.015 * self.H)), self.haze)
        for p in self.props:
            self._draw_prop(img, p, t, True)
        if self.colorful:                         # mode warna: pohon depan di belakang tokoh (tidak menutupi / menggelapkan tokoh)
            img.paste(self.near, (-ox_near, 0), self.near)
        # tokoh (kedalaman: yang lebih rendah digambar belakangan)
        states = [s for s in (self._char_state(c, t) for c in self.chars) if s]
        for s in sorted(states, key=lambda z: z["feet"]):
            spr, cx, cy, al = s["spr"], s["cx"], s["cy"], s["alpha"]
            sh = Image.new("RGBA", (max(8, int(spr.width * 0.42)), max(6, int(spr.height * 0.05))), (0, 0, 0, 0))
            ImageDraw.Draw(sh).ellipse([0, 0, sh.width - 1, sh.height - 1], fill=(0, 0, 0, 110))
            _paste(img, sh.filter(ImageFilter.GaussianBlur(3)), cx, s["feet"], al)
            _paste(img, spr, cx, cy, al)
            for ex, ey in s["eyes"]:             # cahaya mata menyala (berkedip pelan)
                g = 0.75 + 0.25 * _hash01("e", int(t * 10), int(ex))
                _paste(img, _glow(int(0.035 * H * s["scale"]), (255, 238, 215), 0.55), cx + ex - spr.width / 2.0, cy + ey - spr.height / 2.0, al * g)
        fog_extra = 0.0
        for f in self.fxs:
            if f["kind"] == "fog" and self._active(f, t):
                fog_extra = max(fog_extra, 0.6 * _clamp((t - f["t0"]) / 1.5))
        fog_amt = min(1.0, self.fog_amt + fog_extra)
        for k, fl in enumerate(self.fog):
            off = int((0.5 + 0.5 * math.sin(t * (0.10 + 0.05 * k) + k * 2.0)) * W)
            _paste_fog(img, fl, off, int(self.gy * H - 0.11 * H + k * 0.03 * H), fog_amt * (0.8 if k else 1.0))
        if not self.colorful:
            img.paste(self.near, (-ox_near, 0), self.near)
        for p in self.props:
            self._draw_prop(img, p, t, False)
        zpulse, shake, flash, black, blood, heart, flick, rain_a, glitch_k = 0.0, (0.0, 0.0), 0.0, 0.0, 0.0, 0.0, None, 0.0, None
        fire, sparks = 0.0, None
        for f in self.fxs:
            if t < f["t0"]:
                continue
            e = t - f["t0"]
            k = f["kind"]
            if k == "flash":
                flash = max(flash, math.exp(-e * 7.0) * 0.85, (math.exp(-(e - 0.22) * 8.0) * 0.7 if e >= 0.22 else 0.0))
            elif k == "zoom" and e < FX_DUR["zoom"]:
                zpulse = max(zpulse, 0.26 * inten * (min(1.0, e / 0.16) if e < 0.16 else math.exp(-(e - 0.16) * 1.6)))
            elif k == "shake" and e < FX_DUR["shake"]:
                r = random.Random(int(t * 30) + f["k"])
                amp = 0.022 * W * inten * math.exp(-e * 3.0)
                shake = (shake[0] + r.uniform(-amp, amp), shake[1] + r.uniform(-amp, amp))
            elif k == "glitch" and e < FX_DUR["glitch"]:
                glitch_k = f["k"]
            elif k == "blackout" and f["t1"] is not None and t < f["t1"]:
                black = max(black, _clamp(min(e / 0.15, (f["t1"] - t) / 0.35)))
            elif k == "blood" and self._active(f, t):
                blood = max(blood, _clamp(e / 1.4))
            elif k == "heartbeat" and self._active(f, t):
                beat = (e * 1.15) % 1.0
                heart = max(heart, (math.sin(beat * math.pi * 2) ** 8 + 0.55 * max(0.0, math.sin((beat - 0.22) * math.pi * 2)) ** 6) * 0.55 * inten)
            elif k == "flicker" and self._active(f, t):
                r = random.Random(int(t * 22) + f["k"])
                flick = 0.22 if r.random() < 0.28 else 0.62 + 0.38 * abs(math.sin(t * 37.0) * math.sin(t * 11.0 + 1.0))
            elif k == "rain" and self._active(f, t):
                rain_a = max(rain_a, _clamp(e / 1.2))
            elif k == "fireflies" and self._active(f, t):
                fire = max(fire, _clamp(e / 1.5))
            elif k == "sparkle" and e < FX_DUR["sparkle"]:
                sparks = e
        if fire > 0.01:
            self._fireflies(img, t, fire)
        if sparks is not None:
            self._sparkles(img, t, sparks)
        for f in self.fxs:
            if f["kind"] in papua.FX and self._active(f, t):
                papua.draw_fx(img, f["kind"], t, t - f["t0"])
        if self.genre == "noir":                  # hitam-putih kontras tinggi, lampu hangat tersisa sedikit
            img = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(0.38)).enhance(1.18)
        elif self.genre == "fairy":               # warna sedikit lebih hidup (kertas berwarna)
            img = ImageEnhance.Color(img).enhance(1.10)
        elif self.genre == "fantasy":             # warna jenuh, sedikit kontras
            img = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.18)).enhance(1.05)
        if rain_a > 0:
            self._rain(img, t, rain_a)
        if blood > 0:
            tint = ImageChops.multiply(img, Image.new("RGB", (W, H), (255, 70, 70)))
            img = Image.blend(img, tint, 0.8 * blood)
            img = ImageChops.add(img, Image.new("RGB", (W, H), (int(34 * blood), 0, 0)))
        if flick is not None:
            img = ImageEnhance.Brightness(img).enhance(flick)
        if glitch_k is not None:
            img = self._glitch(img, t, glitch_k)
        img = self._camera(img, t, zpulse, shake)
        img = ImageChops.multiply(img, self.vig)
        if heart > 0.01:
            img = Image.composite(Image.new("RGB", (W, H), (150, 6, 8)), img, self.vig_inv.point(lambda v: int(v * heart)))
        if flash > 0.01:
            col = (255, 220, 220) if self.tm == "blood_moon" else (232, 238, 255)
            img = Image.blend(img, Image.new("RGB", (W, H), col), min(0.95, flash))
        img = ImageChops.add(img, self.noise[int(t * 12) % 3], 1.0, -128)
        if black > 0.004:
            img = ImageEnhance.Brightness(img).enhance(1.0 - min(1.0, black))
        if t < FADE_IN:
            img = ImageEnhance.Brightness(img).enhance(_clamp(t / FADE_IN))
        if self.post_cfg:
            try:
                img = fx_cv.post(img.convert("RGB"), self.post_cfg, t)
            except Exception as exc:  # noqa: BLE001  efek gagal -> tampil apa adanya
                print(f"[cerita] efek tampilan gagal: {exc!r}", flush=True)
                self.post_cfg = None
        return img


def _paste_fog(img, fl, off, y, amt):
    if amt <= 0.01:
        return
    W = img.width
    crop = fl.crop((off, 0, off + W, fl.height))
    crop = _alpha(crop, min(1.0, amt))
    img.paste(crop, (0, y), crop)


# ---------------------------------------------------------------- lembar contoh: python -m storyvid.story2d sheet out.png
if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "sheet":
        W, H = 360, 640
        cells = []
        for g in GENRES:
            for k, st in enumerate(GENRE_SETTINGS[g]):
                kinds = GENRE_KINDS[g]
                spec = {"genre": g, "setting": st, "time": GENRE_TIMES[g][k % len(GENRE_TIMES[g])], "characters": [
                    {"kind": kinds[k % len(kinds)], "x": "left", "pose": "walk", "enter": 0}, {"kind": kinds[(k + 2) % len(kinds)], "x": "right", "enter": 0}],
                    "props": [{"kind": GENRE_PROPS[g][k % len(GENRE_PROPS[g])], "sentence": 0}],
                    "fx": [{"kind": GENRE_FX[g][k % len(GENRE_FX[g])], "sentence": 0}]}
                b = StoryBoard(spec, W, H, [0.0, 3.0], base_t=0.0)
                cells.append(b.frame(4.0))
        cols_ = 4
        sheet = Image.new("RGB", (W * cols_, H * ((len(cells) + cols_ - 1) // cols_)))
        for i, im in enumerate(cells):
            sheet.paste(im, ((i % cols_) * W, (i // cols_) * H))
        sheet.save(sys.argv[2])
        print("tersimpan:", sys.argv[2])
