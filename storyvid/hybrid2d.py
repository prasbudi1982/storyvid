"""Latar 2D hybrid: papan presentasi (board2d) digambar transparan DI ATAS adegan cerita (story2d).

Spesifikasi di scene["scene2d"]:
  {"style": "hybrid", "dim": 0.4, "story": {... spesifikasi story2d ...}, "board": {... spesifikasi board2d ...}}
`dim` = seberapa redup adegan cerita di belakang papan (0 = tanpa redup, 0.85 = hampir tertutup warna kertas papan). Redupnya
memakai WARNA LATAR TEMA PAPAN (bukan hitam), jadi tulisan papan selalu kontras terhadap latarnya, apa pun genre ceritanya.
HybridBoard memakai antarmuka yang sama dengan Board2D / CollageBoard / StoryBoard (frame, title_frame, fit_title_timeline,
anim_areas, title_scene, _title_end), sehingga renderer tidak butuh cabang khusus selain memilih kelas."""
from PIL import Image

from . import board2d, fx_cv, story2d

DIM_DEFAULT = 0.40
DIM_MAX = 0.85
RAMP_IN = 0.6          # detik: redup naik bertahap saat elemen papan pertama muncul


def clean_dim(v, default=DIM_DEFAULT):
    """Angka redup 0..DIM_MAX (boleh persen 0..100 atau pecahan 0..1); tidak valid -> default."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if x > 1.0:
        x /= 100.0
    return round(max(0.0, min(DIM_MAX, x)), 3)


def make_spec(story_spec, board_spec, dim=None):
    return {"style": "hybrid", "dim": clean_dim(dim), "story": story_spec, "board": board_spec}


def is_hybrid(spec):
    return isinstance(spec, dict) and spec.get("style") == "hybrid"


def normalize_spec(raw, n_sent):
    """Spesifikasi hybrid bersih: story + board dinormalkan oleh modul masing-masing; None bila salah satunya kosong."""
    raw = raw if isinstance(raw, dict) else {}
    st = raw.get("story") if isinstance(raw.get("story"), dict) else None
    bd = raw.get("board") if isinstance(raw.get("board"), dict) else None
    if not st or not bd:
        return None
    story = story2d.normalize_spec(st, n_sent)
    board = board2d.normalize_board_spec(bd, n_sent)
    return make_spec(story, board, raw.get("dim"))


class HybridBoard:
    """Satu scene hybrid. frame(t) -> RGB: cerita (diredupkan) + papan transparan di atasnya; t = waktu absolut (detik)."""

    def __init__(self, spec, W, H, sent_starts=None, base_t=0.0, palette=None, title_sentences=None, fx=None, words=None, ranges=None,
                 board_fx=None):
        self.W, self.H = int(W), int(H)
        starts = [float(x) for x in (sent_starts or [base_t])]
        spec = normalize_spec(spec, len(starts))
        if spec is None:
            raise ValueError("spesifikasi hybrid butuh story dan board")
        for c in spec["story"]["characters"]:       # tokoh dikecilkan: kepalanya di bawah area papan (papan hanya di ~42% atas layar)
            c["size"] = "small"
        self.spec = spec
        self.dim = spec["dim"]
        post = (fx or {}).get("post")
        # efek film (post) dipasang SEKALI pada hasil gabungan, bukan pada tiap lapisan
        self.story = story2d.StoryBoard(spec["story"], W, H, starts, base_t=base_t, fx={"post": None}, words=words, ranges=ranges)
        self.board = board2d.Board2D(spec["board"], W, H, starts, base_t=base_t, palette=palette, title_sentences=title_sentences,
                                     fx=dict(board_fx or {}, post=None), overlay=True)
        self.post_cfg = fx_cv.norm_post(post) or None
        self.scrim = tuple(int(c) for c in self.board.theme["bg"][:3])
        self.first_t = min([it["t0"] for it in self.board.items] or [base_t])
        self.title_scene = self           # renderer: fase judul memanggil title_frame(t)
        self._title_end = 0.0
        self._scrim_img = Image.new("RGB", (self.W, self.H), self.scrim)

    # ---- antarmuka renderer
    def fit_title_timeline(self, dur):
        self._title_end = float(dur)
        self.story.fit_title_timeline(dur)

    def anim_areas(self, sentences=None):
        return []

    def title_frame(self, t=None):
        """Kartu judul: adegan cerita tanpa tokoh, diredupkan penuh (teks judul digambar renderer di atasnya)."""
        return self._dimmed(self.story.title_frame(t).convert("RGB"), self.dim)

    # ---- komposit
    def _dim_at(self, t):
        if self.dim <= 0:
            return 0.0
        u = max(0.0, min(1.0, (t - (self.first_t - 0.15)) / RAMP_IN))
        return self.dim * (u * u * (3.0 - 2.0 * u))

    def _dimmed(self, img, d):
        return Image.blend(img, self._scrim_img, max(0.0, min(1.0, d))) if d > 0.004 else img

    def frame(self, t):
        base = self._dimmed(self.story.frame(t).convert("RGB"), self._dim_at(t))
        ov = self.board.frame(t)
        if ov.mode == "RGBA":
            out = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")
        else:
            out = ov.convert("RGB")
        if self.post_cfg:
            try:
                out = fx_cv.post(out, self.post_cfg, t)
            except Exception as exc:       # noqa: BLE001  efek gagal -> tampil apa adanya
                print(f"[hybrid2d] efek tampilan gagal: {exc!r}", flush=True)
                self.post_cfg = None
        return out


def backdrop(spec, W, H, t=2.0, theme=None):
    """Gambar latar hybrid tanpa tokoh / papan (intro dan hook): lokasi + waktu cerita, diredupkan sebesar `dim`
    (warna redup = latar tema papan; `theme` menimpa tema dari spesifikasi, seperti pengaturan tema papan scene)."""
    st = spec.get("story") if isinstance(spec.get("story"), dict) else {}
    sp = {"style": "story", "genre": st.get("genre"), "setting": st.get("setting"), "time": st.get("time"), "intensity": st.get("intensity"),
          "look": st.get("look")}
    img = story2d.StoryBoard(sp, W, H, [0.0], base_t=0.0).frame(t).convert("RGB")
    bd = spec.get("board") if isinstance(spec.get("board"), dict) else {}
    th = (board2d.THEMES.get(str(theme or "").strip().lower()) or board2d.THEMES.get(str(bd.get("theme") or ""))
          or next(iter(board2d.THEMES.values())))
    return Image.blend(img, Image.new("RGB", (int(W), int(H)), tuple(int(c) for c in th["bg"][:3])), clean_dim(spec.get("dim")))
