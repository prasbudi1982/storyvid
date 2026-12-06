"""Potong latar polos (putih / warna rata) dari gambar objek -> PNG RGBA transparan, untuk aset kolase obj_scene_<n>_<k>.

Generator gambar jarang menghasilkan alpha asli, jadi prompt objek meminta latar putih polos; di sini latar yang tersambung ke tepi
gambar dibuang (bagian putih DI DALAM objek tetap utuh). PNG yang sudah transparan dipakai apa adanya."""
import numpy as np
from PIL import Image, ImageFilter

TOL = 36            # selisih warna maksimum (per kanal) terhadap warna latar yang masih dianggap latar
MIN_BG = 0.04       # latar yang terdeteksi kurang dari ini -> gambar tidak dipotong
MAX_BG = 0.985      # latar yang terdeteksi lebih dari ini -> gagal (tidak ada objek), gambar tidak dipotong


def has_alpha(im, min_clear=0.02):
    """True bila gambar punya transparansi asli (minimal min_clear bagian piksel tembus)."""
    if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
        return False
    a = np.asarray(im.convert("RGBA").getchannel("A"))
    return float((a < 250).mean()) >= min_clear


def _border_connected(cand):
    """Mask piksel kandidat latar yang tersambung ke tepi gambar."""
    h, w = cand.shape
    try:
        import cv2
        n, labels = cv2.connectedComponents(cand.astype(np.uint8), connectivity=4)
        edge = np.concatenate([labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]])
        keep = np.unique(edge[edge > 0])
        if not len(keep):
            return np.zeros_like(cand)
        return np.isin(labels, keep) & cand
    except ImportError:
        seed = np.zeros_like(cand)
        seed[0, :] = seed[-1, :] = True
        seed[:, 0] = seed[:, -1] = True
        m = seed & cand
        for _ in range(max(h, w) * 2):
            g = m.copy()
            g[1:, :] |= m[:-1, :]
            g[:-1, :] |= m[1:, :]
            g[:, 1:] |= m[:, :-1]
            g[:, :-1] |= m[:, 1:]
            g &= cand
            if (g == m).all():
                break
            m = g
        return m


def cutout(im, tol=TOL):
    """Gambar RGBA dengan latar polos yang tersambung ke tepi dibuat transparan (tepi dihaluskan 1 piksel)."""
    rgb = im.convert("RGB")
    arr = np.asarray(rgb).astype(np.int16)
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]])
    bgc = np.median(border, axis=0)
    cand = np.abs(arr - bgc).max(axis=2) <= tol
    bg = _border_connected(cand)
    frac = float(bg.mean())
    out = rgb.convert("RGBA")
    if frac < MIN_BG or frac > MAX_BG:
        return out
    alpha = Image.fromarray(np.where(bg, 0, 255).astype(np.uint8), "L")
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))     # buang halo putih tipis + haluskan tepi
    out.putalpha(alpha)
    return out


def ensure_alpha(im):
    """Transparan asli dipertahankan; selain itu latar polos dipotong."""
    if has_alpha(im):
        return im.convert("RGBA")
    return cutout(im)
