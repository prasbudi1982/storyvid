"""Latar 2D backdrop: gambar / video aset sebagai latar di bawah papan presentasi (board2d).

Papan digambar transparan (Board2D overlay=True) di atas lapisan dasar yang diredupkan dengan WARNA LATAR TEMA PAPAN
(bukan hitam), jadi tulisan papan tetap kontras terhadap foto apa pun. Mirip hybrid2d.HybridBoard, tetapi lapisan dasarnya
bukan adegan cerita.

Lapisan dasar:
  - gambar diam : BackdropBoard(..., base_image=<PIL.Image>)  atau  set_base_image(img)
  - video/frame : BackdropBoard(..., base_fn=<fungsi t -> PIL.Image>). Renderer mengisinya dari _bg_image (mode fps, kalimat,
                  lipsync, tahan frame) sehingga efek gerak (Ken Burns, zoom tahan frame) ikut pada lapisan dasar saja
                  dan teks papan tidak ikut bergeser.
Tanpa keduanya: dasar = warna latar tema papan (papan tampil seperti biasa).

BackdropBoard memakai antarmuka yang sama dengan Board2D / HybridBoard (frame, title_frame, fit_title_timeline, anim_areas,
title_scene, _title_end), sehingga renderer tidak butuh cabang khusus selain memilih kelasnya."""
from PIL import Image, ImageOps

from . import board2d, fx_cv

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


def load_still(path, W, H):
    """Gambar diam dari berkas, dipotong/diskalakan memenuhi (W, H); None bila gagal dibuka."""
    try:
        return ImageOps.fit(ImageOps.exif_transpose(Image.open(path)).convert("RGB"), (int(W), int(H)))
    except Exception as exc:       # noqa: BLE001  berkas rusak / tidak ada -> pemanggil memakai latar biasa
        print(f"[backdrop2d] gambar latar gagal dibuka: {exc!r}", flush=True)
        return None


class BackdropBoard:
    """Satu scene backdrop. frame(t) -> RGB: dasar (diredupkan) + papan transparan; t = waktu absolut (detik)."""

    def __init__(self, spec, W, H, sent_starts=None, base_t=0.0, palette=None, title_sentences=None, fx=None, board_fx=None,
                 dim=None, base_image=None, base_fn=None, base_post=None):
        self.W, self.H = int(W), int(H)
        starts = [float(x) for x in (sent_starts or [base_t])]
        self.dim = clean_dim(dim)
        # papan memakai tinggi panggung penuh (bukan mode overlay hybrid yang hanya ~42% atas layar)
        self.board = board2d.Board2D(spec, W, H, starts, base_t=base_t, palette=palette, title_sentences=title_sentences,
                                     fx=dict(board_fx or {}, post=None), overlay=True, stage_ratio=board2d.STAGE_RATIO)
        self.spec = self.board.spec
        post = (fx or {}).get("post")
        self.post_cfg = fx_cv.norm_post(post) or None        # efek film dipasang SEKALI pada hasil gabungan
        self.scrim = tuple(int(c) for c in self.board.theme["bg"][:3])
        self._scrim_img = Image.new("RGB", (self.W, self.H), self.scrim)
        self.base_t = float(base_t)
        self.first_t = min([it["t0"] for it in self.board.items] or [base_t])
        self._still = None
        self._title_cache = None
        self.base_fn = base_fn
        self.base_post = base_post        # fungsi (gambar) -> gambar, dipasang pada dasar SETELAH diredupkan (mis. letterbox: bar tetap hitam, di bawah papan)
        if base_image is not None:
            self.set_base_image(base_image)
        self.title_scene = self           # renderer: fase judul memanggil title_frame(t)
        self._title_end = 0.0

    # ---- lapisan dasar
    def set_base_image(self, img):
        """Gambar diam sebagai dasar (diskalakan ke ukuran video bila perlu)."""
        im = img.convert("RGB")
        if im.size != (self.W, self.H):
            im = ImageOps.fit(im, (self.W, self.H))
        self._still = im
        self._title_cache = None

    def _base(self, t):
        if self.base_fn is not None:
            try:
                im = self.base_fn(t)
                if im is not None:
                    im = im.convert("RGB")
                    return im if im.size == (self.W, self.H) else ImageOps.fit(im, (self.W, self.H))
            except Exception as exc:       # noqa: BLE001  satu frame gagal -> pakai dasar cadangan, render lanjut
                print(f"[backdrop2d] frame dasar gagal: {exc!r}", flush=True)
        return self._still if self._still is not None else self._scrim_img

    # ---- antarmuka renderer
    def fit_title_timeline(self, dur):
        self._title_end = float(dur)

    def anim_areas(self, sentences=None):
        return []

    def title_frame(self, t=None):
        """Kartu judul: dasar diredupkan penuh (teks judul digambar renderer di atasnya)."""
        if self.base_fn is None and self._still is not None:
            if self._title_cache is None:
                self._title_cache = self._dimmed(self._still, self.dim)
            return self._title_cache.copy()
        return self._dimmed(self._base(self.base_t), self.dim)

    # ---- komposit
    def _dim_at(self, t):
        if self.dim <= 0:
            return 0.0
        u = max(0.0, min(1.0, (t - (self.first_t - 0.15)) / RAMP_IN))
        return self.dim * (u * u * (3.0 - 2.0 * u))

    def _dimmed(self, img, d):
        out = Image.blend(img, self._scrim_img, max(0.0, min(1.0, d))) if d > 0.004 else img.copy()
        if self.base_post is not None:
            try:
                out = self.base_post(out) or out
            except Exception as exc:       # noqa: BLE001  efek dasar gagal -> dasar tampil apa adanya
                print(f"[backdrop2d] efek dasar gagal: {exc!r}", flush=True)
                self.base_post = None
        return out

    def frame(self, t):
        base = self._dimmed(self._base(t), self._dim_at(t))
        ov = self.board.frame(t)
        if ov.mode == "RGBA":
            out = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")
        else:
            out = ov.convert("RGB")
        if self.post_cfg:
            try:
                out = fx_cv.post(out, self.post_cfg, t)
            except Exception as exc:       # noqa: BLE001  efek gagal -> tampil apa adanya
                print(f"[backdrop2d] efek tampilan gagal: {exc!r}", flush=True)
                self.post_cfg = None
        return out
