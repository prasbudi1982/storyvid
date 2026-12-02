"""Efek teks untuk papan 2D: TYPEWRITER (kursor + irama alami), COUNTER ANGKA, dan efek muncul lain.

Dipakai board2d.py lewat draw_text(): menggantikan penulisan huruf bertahap lama. Semua koordinat memakai skala
supersampling yang sama dengan pemanggil (x, y, lh sudah dalam piksel SS). Pustaka: Pillow saja.

Pilihan (spesifikasi papan atau per elemen):
  text_anim  type (bawaan: ketik huruf + kursor) | word (kata demi kata) | fade | slide (naik + memudar)
             | pop (naik memantul) | none (langsung tampil)
  counter    true (bawaan): angka di dalam teks (75%, Rp 1.500.000, 3,5 juta) berhitung naik dari 0 sampai nilai akhir
  cursor     true (bawaan): kursor berkedip pada typewriter
  pop        true (bawaan): kotak muncul membesar dengan pantulan kecil
Angka yang TIDAK dihitung: tahun (1900-2100), nomor panjang (telepon), jam/tanggal (12:30, 12/05), dan bilangan bulat
satu digit tanpa satuan (supaya 'langkah 2' tidak berkedip dari 0).
"""
import math
import re

TEXT_ANIMS = ("type", "word", "fade", "slide", "pop", "none")
TEXT_ANIM_LABEL = {"type": "Typewriter (ketik huruf + kursor)", "word": "Kata demi kata", "fade": "Fade (memudar)",
                   "slide": "Naik + memudar", "pop": "Naik memantul", "none": "Langsung tampil"}
DEFAULT_TEXT_ANIM = "type"

_NUM_RE = re.compile(r"\d[\d.,]*\d|\d")
_WS_RE = re.compile(r"(\s+)")
_TYPE_FRAC = 0.97          # bagian progres untuk mengetik bila tidak ada angka yang dihitung
_TYPE_FRAC_CNT = 0.58      # bila ada angka: mengetik selesai lebih awal, sisanya untuk hitung naik
_MIN_COUNT_WIN = 0.36      # jendela hitung naik minimal (bagian progres)


def _clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def ease_out(x):
    x = _clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_back(x, k=1.35):
    """Naik lalu sedikit melewati batas dan kembali (pantulan kecil)."""
    x = _clamp(x)
    return 1.0 + (k + 1.0) * (x - 1.0) ** 3 + k * (x - 1.0) ** 2


def norm_anim(v, default=DEFAULT_TEXT_ANIM):
    v = str(v or "").strip().lower()
    alias = {"typewriter": "type", "ketik": "type", "kata": "word", "memudar": "fade", "naik": "slide",
             "bounce": "pop", "pantul": "pop", "off": "none", "tanpa": "none", "mati": "none", "langsung": "none"}
    v = alias.get(v, v)
    return v if v in TEXT_ANIMS else default


def norm_bool(v, default=True):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower() if v is not None else ""
    if s in ("0", "false", "off", "no", "mati", "tidak", "none"):
        return False
    if s in ("1", "true", "on", "yes", "ya", "hidup", "auto"):
        return True
    return default


# ---------------------------------------------------------------- angka
def parse_number(tok):
    """'1.500.000' -> (1500000.0, 0, '.', ',') ; '3,5' -> (3.5, 1, '', ',') ; '1,500.25' -> (1500.25, 2, ',', '.').
    Hasil: (nilai, jumlah desimal, pemisah ribuan, pemisah desimal) atau None."""
    t = str(tok)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
        ip, _, fp = t.partition(",")
        return float(ip.replace(".", "") + ("." + fp if fp else "")), len(fp), ".", ","
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", t):
        ip, _, fp = t.partition(".")
        return float(ip.replace(",", "") + ("." + fp if fp else "")), len(fp), ",", "."
    if re.fullmatch(r"\d+[.,]\d{1,2}", t):
        sep = "," if "," in t else "."
        ip, _, fp = t.partition(sep)
        return float(ip + "." + fp), len(fp), "", sep
    if re.fullmatch(r"\d+", t):
        return float(t), 0, "", ","
    return None


def format_number(v, dec, thou, dsep):
    s = "{:.{d}f}".format(max(0.0, v), d=dec)
    ip, _, fp = s.partition(".")
    if thou:
        out, ip2 = [], ip
        while len(ip2) > 3:
            out.insert(0, ip2[-3:])
            ip2 = ip2[:-3]
        out.insert(0, ip2)
        ip = thou.join(out)
    return ip + (dsep + fp if dec and fp else "")


def countable(line, m):
    """Apakah angka hasil regex m (pada line) layak dihitung naik."""
    tok = m.group(0)
    pn = parse_number(tok)
    if pn is None:
        return False
    v, dec, thou, _ds = pn
    digits = re.sub(r"\D", "", tok)
    if len(digits) >= 10 and not thou:
        return False                                   # nomor telepon / ID
    if not thou and not dec and len(digits) == 4 and 1900 <= v <= 2100:
        return False                                   # tahun
    a, b = m.start(), m.end()
    prev = line[a - 1] if a > 0 else ""
    nxt = line[b] if b < len(line) else ""
    if prev in ":/" or nxt in ":/" or (prev == "-" and a > 1 and line[a - 2].isdigit()) or (nxt == "-" and b + 1 < len(line) and line[b + 1].isdigit()):
        return False                                   # jam, tanggal, rentang
    if v < 10 and not dec and not thou and nxt != "%":
        return False                                   # bilangan kecil tanpa satuan
    return v > 0


def has_countable(text):
    s = str(text or "")
    return any(countable(s, m) for m in _NUM_RE.finditer(s))


# ---------------------------------------------------------------- irama ketik
def _char_weight(ch):
    if ch in ".!?":
        return 6.0
    if ch in ",;:":
        return 3.5
    if ch == " ":
        return 0.7
    return 1.0


def _weights(lines):
    w = []
    for ln in lines:
        for ch in ln:
            w.append(_char_weight(ch))
    return w


def _typed_chars(lines, prog):
    """Jumlah karakter yang sudah diketik pada progres 0-1 (jeda pendek di tanda baca)."""
    w = _weights(lines)
    tot = sum(w) or 1.0
    target = _clamp(prog) * tot
    acc = 0.0
    for i, x in enumerate(w):
        acc += x
        if acc > target + 1e-9:
            return i
    return len(w)


# ---------------------------------------------------------------- penggambar utama
def draw_text(d, lines, font, lh, xs, y0, fill, p, fx=None, accent=None):
    """Gambar baris teks pada progres lokal p (0-1) sesuai efek fx.
    d = ImageDraw RGBA; lines/xs = baris dan x awal masing-masing (dihitung dari teks AKHIR, jadi tata letak tidak bergeser).
    fx: {'anim', 'counter', 'cursor', 'dur'} (dur = detik total animasi elemen, untuk kedip kursor)."""
    fx = fx or {}
    anim = norm_anim(fx.get("anim"))
    counter = norm_bool(fx.get("counter"), True)
    cursor = norm_bool(fx.get("cursor"), True)
    dur = float(fx.get("dur") or 2.0)
    lines = [str(x) for x in lines]
    total = sum(len(x) for x in lines)
    if total <= 0 or p <= 0:
        return
    cnt_on = counter and any(has_countable(x) for x in lines)
    tf = _TYPE_FRAC_CNT if cnt_on else _TYPE_FRAC
    prog = _clamp(p / tf)                  # progres tampil/ketik
    gl = {"fade": ease_out(prog), "slide": ease_out(prog), "pop": _clamp(prog * 1.6), "none": 1.0}.get(anim, 1.0)
    shift = 0.0
    if anim == "slide":
        shift = (1.0 - ease_out(prog)) * lh * 0.55
    elif anim == "pop":
        shift = (1.0 - ease_back(prog)) * lh * 0.9
    n_typed = _typed_chars(lines, prog) if anim == "type" else total
    # kata: indeks kata global untuk mode 'word'
    words_total = sum(len([w for w in _WS_RE.split(x) if w.strip()]) for x in lines) or 1
    wi = 0
    base = 0                                # indeks karakter global awal baris
    cursor_pos = None                       # (x, y, tinggi) ujung teks yang sudah diketik
    y = y0
    for ln, x in zip(lines, xs):
        pos = 0
        for run in _WS_RE.split(ln):
            if not run:
                continue
            if run.isspace():
                pos += len(run)
                continue
            rs = base + pos                 # indeks global huruf pertama kata
            rx = x + font.getlength(ln[:pos])
            # visibilitas kata
            if anim == "type":
                k = max(0, min(len(run), n_typed - rs))
                alpha = 1.0 if k > 0 else 0.0
                vis = run[:k]
            elif anim == "word":
                st = 0.88 * wi / words_total
                alpha = _clamp((prog - st) / 0.12)
                k = len(run) if alpha > 0 else 0
                vis = run[:k]
            else:
                alpha, k, vis = gl, len(run), run
            wi += 1
            if alpha > 0 and k > 0:
                _draw_run(d, run, vis, ln, pos, rx, y + shift, font, fill, alpha, p, tf, cnt_on, anim, rs, total, accent)
                if anim == "type":
                    cursor_pos = (rx + font.getlength(vis), y, lh)
            pos += len(run)
        base += len(ln)
        y += lh
    if anim == "type" and cursor and cursor_pos is not None and accent is not None and p < 1.0:
        _draw_cursor(d, cursor_pos, font, accent, prog, p * dur)


def _draw_cursor(d, pos, font, color, prog, tsec):
    typing = prog < 1.0
    if not typing and int(tsec * 2.4) % 2 == 1:      # setelah selesai mengetik: berkedip
        return
    x, y, lh = pos
    size = getattr(font, "size", lh)
    w = max(2.0, size * 0.075)
    h = lh * 0.86
    d.rectangle((x + w * 0.6, y + lh * 0.07, x + w * 1.6, y + lh * 0.07 + h), fill=tuple(color) + (255,))


def _draw_run(d, run, vis, ln, pos, rx, y, font, fill, alpha, p, tf, cnt_on, anim, rs, total, accent):
    """Gambar satu kata; angka di dalamnya berhitung naik dan rata kanan pada posisi akhirnya."""
    col = tuple(fill) + (int(255 * _clamp(alpha)),)
    pieces = list(_NUM_RE.finditer(run))
    if not cnt_on or not pieces:
        d.text((rx, y), vis, font=font, fill=col)
        return
    cur = 0
    for m in pieces:
        a, b = m.start(), m.end()
        if a > cur:
            seg = run[cur:a][:max(0, len(vis) - cur)]
            if seg:
                d.text((rx + font.getlength(run[:cur]), y), seg, font=font, fill=col)
        tok = m.group(0)
        if len(vis) <= a:                              # angka belum sampai
            cur = b
            continue
        if not countable(ln, _Shift(m, pos)):
            seg = tok[:max(0, len(vis) - a)]
            d.text((rx + font.getlength(run[:a]), y), seg, font=font, fill=col)
            cur = b
            continue
        v, dec, thou, dsep = parse_number(tok)
        if anim == "type":
            ts = (rs + a) / float(total) * (tf if tf else 1.0)
        else:
            ts = 0.0
        ts = min(ts, 1.0 - _MIN_COUNT_WIN)
        c = ease_out(_clamp((p - ts) / max(1e-6, 1.0 - ts)))
        shown = tok if c >= 1.0 else format_number(v * c, dec, thou, dsep)
        end_x = rx + font.getlength(run[:b])           # tepi kanan angka pada teks akhir
        d.text((end_x - font.getlength(shown), y), shown, font=font, fill=col)
        cur = b
    if cur < len(run):
        seg = run[cur:][:max(0, len(vis) - cur)]
        if seg:
            d.text((rx + font.getlength(run[:cur]), y), seg, font=font, fill=col)


class _Shift:
    """Pembungkus match supaya countable() melihat posisi angka pada baris penuh (bukan pada satu kata)."""

    def __init__(self, m, off):
        self._m, self._off = m, off

    def group(self, i=0):
        return self._m.group(i)

    def start(self):
        return self._m.start() + self._off

    def end(self):
        return self._m.end() + self._off


def count_string(s, c):
    """Teks satu baris dengan semua angka yang layak dihitung diganti nilai berhitung pada progres c (0-1).
    Untuk sel tabel dan nilai pendek; c >= 1 mengembalikan s apa adanya."""
    s = str(s)
    if c >= 1.0:
        return s
    out, cur = [], 0
    for m in _NUM_RE.finditer(s):
        if not countable(s, m):
            continue
        v, dec, thou, dsep = parse_number(m.group(0))
        out.append(s[cur:m.start()])
        out.append(format_number(v * ease_out(c), dec, thou, dsep))
        cur = m.end()
    out.append(s[cur:])
    return "".join(out)


def pop_scale(p, span=0.32, k=1.5):
    """Skala sprite kotak saat muncul: 0.72 -> ~1.06 -> 1.0 (pantulan kecil)."""
    x = _clamp(p / span)
    if x >= 1.0:
        return 1.0
    return 0.72 + 0.28 * ease_back(x, k)
