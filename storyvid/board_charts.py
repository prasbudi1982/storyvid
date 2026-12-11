"""Objek edukasi untuk papan presentasi 2D: GRAFIK dan DIAGRAM (selain kotak, daftar, tabel, panah).

Dipakai oleh board2d.py (elemen type "chart" dan "diagram"). Semua digambar dengan Pillow saja, bertahap
(sumbu dulu, lalu batang tumbuh / garis menyapu / irisan berputar / kotak muncul berurutan).

GRAFIK  {"type": "chart", "kind": "...", "caption": "judul kecil", "unit": "%", ...}
  bar        batang vertikal   labels + values  (atau series: [{"name","values"}] maks 3 seri)
  hbar       batang horizontal labels + values  (untuk peringkat / label panjang)
  histogram  data mentah "data": [angka...] (+ "bins") ATAU labels + values (frekuensi tiap kelas); garis rata-rata otomatis
  line       garis tren        labels + values / series
  area       garis + isi area  labels + values / series
  pie        diagram lingkaran labels + values (2-7 irisan, persen dihitung otomatis)
  donut      seperti pie + "center": teks di tengah
  scatter    diagram sebar     points: [[x, y], ...] + x_label, y_label (garis tren + r otomatis bila >= 5 titik)
  gauge      meter setengah lingkaran: value, max (bawaan 100), label
  Pilihan umum: unit, x_label, y_label, color. Jenis boleh ditulis langsung sebagai type ("pie", "histogram", ...).

DIAGRAM  {"type": "diagram", "kind": "...", "items": [...], ...}
  venn       2-3 himpunan: items ["A", "B"], overlap: "irisan"
  cycle      siklus 2-6 tahap: items, center
  pyramid    piramida 2-5 tingkat (atas ke bawah): items
  funnel     corong 2-5 tahap: items (teks atau {"text","value"})
  timeline   linimasa 2-6 titik: items ({"label": "2020", "text": "..."} atau "2020: teks")
  tree       pohon/hierarki: root, items (maks 4 cabang; tiap cabang boleh {"text", "children": [maks 3]})
  mindmap    peta pikiran: center, items (2-6 cabang)
  stat       kartu angka besar 1-3: items [{"value": "75%", "label": "Akurasi"}]
  versus     perbandingan dua sisi: items [{"title": "A", "points": ["..."]}, {"title": "B", "points": [...]}]
"""
import math
import re

from PIL import Image, ImageDraw

from . import board_fx, board_icons
from .scene2d import partial_path

SS = 2                                  # supersampling (sama dengan board2d)

CHART_KINDS = ("bar", "hbar", "histogram", "line", "area", "pie", "donut", "scatter", "gauge")
DIAGRAM_KINDS = ("venn", "cycle", "pyramid", "funnel", "timeline", "tree", "mindmap", "stat", "versus")

KIND_ALIAS = {
    "column": "bar", "columns": "bar", "kolom": "bar", "batang": "bar", "bar_chart": "bar", "vertical_bar": "bar",
    "horizontal_bar": "hbar", "batang_horizontal": "hbar", "bar_horizontal": "hbar", "peringkat": "hbar",
    "histograf": "histogram", "distribusi": "histogram",
    "garis": "line", "line_chart": "line", "tren": "line", "trend": "line",
    "area_chart": "area", "luas": "area",
    "lingkaran": "pie", "kue": "pie", "pai": "pie", "pie_chart": "pie",
    "donat": "donut", "doughnut": "donut", "cincin": "donut",
    "sebar": "scatter", "scatter_plot": "scatter", "titik": "scatter", "korelasi": "scatter",
    "meter": "gauge", "speedometer": "gauge", "progress": "gauge",
    "siklus": "cycle", "loop": "cycle", "putaran": "cycle",
    "piramida": "pyramid", "corong": "funnel",
    "linimasa": "timeline", "garis_waktu": "timeline", "waktu": "timeline",
    "pohon": "tree", "hierarki": "tree", "hierarchy": "tree", "struktur": "tree", "org": "tree",
    "peta_pikiran": "mindmap", "mind_map": "mindmap", "peta_konsep": "mindmap",
    "kpi": "stat", "angka": "stat", "statistik": "stat", "stats": "stat", "metrik": "stat",
    "vs": "versus", "perbandingan": "versus", "compare": "versus", "bandingkan": "versus",
    "himpunan": "venn", "irisan": "venn", "venn_diagram": "venn",
}
SEQ = ("blue", "orange", "green", "purple", "teal", "red", "yellow", "pink")

# Titik sambung untuk jenis tambahan (diisi board_math.register() di akhir berkas ini):
NORM = {}        # (type, kind) -> fungsi(el, e) -> bool   normalisasi data
SIZE = {}        # (type, kind) -> fungsi(e) -> (lebar, tinggi) bawaan 0-1
PARTS = {}       # (type, kind) -> fungsi(it) -> daftar teks bagian yang bisa disorot


def _B():
    from . import board2d          # impor tunda: board2d mengimpor modul ini
    return board2d


# ---------------------------------------------------------------- util umum
def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def _grow(p, a, b):
    """Progres jendela waktu [a, b] -> 0..1."""
    return _clamp((p - a) / (b - a)) if b > a else (1.0 if p >= b else 0.0)


def _ease(x):
    x = _clamp(x)
    return 1.0 - (1.0 - x) ** 3


def _t(v, n):
    return " ".join(str(v if v is not None else "").split())[:n]


CHECK_CHARS, CROSS_CHARS = "\u2713\u2714\u2611", "\u2717\u2718\u2715\u2612\u00d7"     # centang / silang
MARK_OK, MARK_NO = (52, 190, 96), (232, 74, 74)


def parse_mark(v):
    """Teks poin -> (tanda, teks bersih). tanda: True = centang, False = silang, None = biasa.
    Dikenali: awalan simbol centang/silang, atau dict {"text": ..., "ok": true/false}."""
    if isinstance(v, dict):
        ok = v.get("ok", v.get("check", v.get("centang")))
        txt = _t(v.get("text") or v.get("teks") or v.get("label"), 40)
        return (bool(ok) if isinstance(ok, bool) else None), txt
    s = str(v if v is not None else "").strip()
    if s and s[0] in CHECK_CHARS:
        return True, _t(s[1:], 40)
    if s and s[0] in CROSS_CHARS:
        return False, _t(s[1:], 40)
    return None, _t(s, 40)


def _f(v):
    """Angka dari angka/teks ('12,5', '1.500', '15%'). None bila bukan angka."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    s = str(v or "").replace(" ", "")
    m = re.search(r"-?\d[\d.,]*", s)
    if not m:
        return None
    s = m.group(0).rstrip(".,")
    neg = s.startswith("-")
    s = s.lstrip("-")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def _fmt(v, unit="", dec=None):
    """Angka gaya Indonesia: 12.500 / 3,5 + satuan."""
    if dec is None:
        dec = 0 if abs(v - round(v)) < 1e-9 else (1 if abs(v * 10 - round(v * 10)) < 1e-9 else 2)
    s = "{:,.{d}f}".format(abs(v), d=dec).replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    if v < 0 and any(c not in "0,." for c in s):
        s = "-" + s
    unit = str(unit or "")
    if unit:
        s += unit if (unit[0] in "%°" or not unit[0].isalnum()) else " " + unit
    return s


def _nice(vmin, vmax, n=4):
    """(lo, hi, ticks) dengan langkah 'bulat'."""
    if vmax <= vmin:
        vmax = vmin + 1.0
    raw = (vmax - vmin) / float(n)
    mag = 10 ** math.floor(math.log10(raw))
    step = 10 * mag
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag + 1e-12:
            step = m * mag
            break
    lo = math.floor(vmin / step + 1e-9) * step
    hi = math.ceil(vmax / step - 1e-9) * step
    ticks, v = [], lo
    while v <= hi + step * 0.01 and len(ticks) < 12:
        ticks.append(round(v, 10))
        v += step
    return lo, hi, ticks


def _pairs(raw):
    """Dari dict {label: nilai} atau daftar {label, value} -> (labels, values); selain itu None."""
    if isinstance(raw, dict):
        labs, vals = [], []
        for k, v in raw.items():
            if _f(v) is not None:
                labs.append(_t(k, 18))
                vals.append(_f(v))
        return labs, vals
    if isinstance(raw, list) and raw and all(isinstance(x, dict) for x in raw):
        labs, vals = [], []
        for x in raw:
            lab = x.get("label", x.get("name", x.get("nama", x.get("x", ""))))
            val = x.get("value", x.get("nilai", x.get("y", x.get("count", x.get("jumlah")))))
            if _f(val) is not None:
                labs.append(_t(lab, 18))
                vals.append(_f(val))
        return labs, vals
    return None


def _list(v):
    return list(v) if isinstance(v, (list, tuple)) else []


# ---------------------------------------------------------------- jenis & normalisasi
def type_alias(t):
    """type dari JSON -> (type, kind|None) bila termasuk objek grafik/diagram, selain itu None."""
    t = str(t or "").strip().lower().replace(" ", "_").replace("-", "_")
    if t in ("chart", "grafik", "graph", "charts", "plot"):
        return "chart", None
    if t in ("diagram", "bagan", "skema"):
        return "diagram", None
    k = KIND_ALIAS.get(t, t)
    if k in CHART_KINDS:
        return "chart", k
    if k in DIAGRAM_KINDS:
        return "diagram", k
    return None


def _kind_of(el, t, kind0):
    k = kind0
    if not k:
        k = str(el.get("kind") or el.get("jenis") or el.get("chart") or el.get("diagram") or "")
        k = k.strip().lower().replace(" ", "_").replace("-", "_")
        k = KIND_ALIAS.get(k, k)
    valid = CHART_KINDS if t == "chart" else DIAGRAM_KINDS
    if k in valid:
        return k
    if t == "chart":
        if any(el.get(x) not in (None, "", [], {}) for x in ("funcs", "functions", "fungsi", "func", "expr", "formula", "rumus")):
            return "function"
        if any(el.get(x) not in (None, "", [], {}) for x in ("from", "dari", "before", "sebelum")) and \
                any(el.get(x) not in (None, "", [], {}) for x in ("to", "ke", "after", "sesudah")):
            return "morph"
        if el.get("points") or (el.get("x") and el.get("y")):
            return "scatter"
        if _list(el.get("data")) and not el.get("labels") and all(_f(x) is not None for x in _list(el.get("data"))):
            return "histogram"
        if el.get("value") is not None and not el.get("values"):
            return "gauge"
        return "bar"
    if el.get("edges"):
        return "flowchart"
    if el.get("root"):
        return "tree"
    if el.get("center") and not el.get("overlap"):
        return "mindmap"
    return "cycle"


def normalize(el, e, t, kind0=None):
    """Isi e (dict elemen papan) dengan data grafik/diagram yang sudah dirapikan. False bila datanya tidak layak."""
    e["kind"] = _kind_of(el, t, kind0)
    e["caption"] = _t(el.get("caption") or el.get("title") or el.get("judul") or el.get("text"), 48)
    e["unit"] = _t(el.get("unit") or el.get("satuan"), 8)
    e["x_label"] = _t(el.get("x_label") or el.get("xlabel") or el.get("sumbu_x"), 26)
    e["y_label"] = _t(el.get("y_label") or el.get("ylabel") or el.get("sumbu_y"), 26)
    try:
        fn = NORM.get((t, e["kind"]))
        if fn is not None:
            return bool(fn(el, e))
        return (_norm_chart if t == "chart" else _norm_diagram)(el, e)
    except Exception:           # noqa: BLE001  data aneh dari AI -> elemen dilewati, papan tetap jalan
        return False


def _norm_chart(el, e):
    k = e["kind"]
    if k == "gauge":
        v, mx, mn = _f(el.get("value", el.get("nilai"))), _f(el.get("max")), _f(el.get("min"))
        if v is None:
            vs = _list(el.get("values"))
            v = _f(vs[0]) if vs else None
        if v is None:
            return False
        mx = 100.0 if mx is None else mx
        mn = 0.0 if mn is None else mn
        if mx <= mn:
            mx = mn + 100.0
        e.update(value=_clamp(v, mn, mx), vmax=mx, vmin=mn, label=_t(el.get("label"), 20), labels=[], series=[])
        e["max"], e["min"] = mx, mn          # bentuk mentah: normalisasi ulang (cache) memberi hasil sama
        return True
    if k == "scatter":
        pts = []
        raw = el.get("points") or el.get("data") or []
        if not raw and el.get("x") and el.get("y"):
            raw = list(zip(_list(el.get("x")), _list(el.get("y"))))
        for q in _list(raw)[:30]:
            if isinstance(q, dict):
                a, b = _f(q.get("x")), _f(q.get("y"))
            elif isinstance(q, (list, tuple)) and len(q) >= 2:
                a, b = _f(q[0]), _f(q[1])
            else:
                continue
            if a is not None and b is not None:
                pts.append((a, b))
        if len(pts) < 3:
            return False
        tr = el.get("trend")
        e.update(points=pts, trend=(len(pts) >= 5) if tr is None else bool(tr), labels=[], series=[])
        return True
    if k == "histogram":
        data = [_f(x) for x in _list(el.get("data"))]
        data = [x for x in data if x is not None][:500]
        if len(data) >= 5 and not el.get("labels"):
            lo, hi = min(data), max(data)
            if hi <= lo:
                hi = lo + 1.0
            try:
                nb = int(el.get("bins"))
            except (TypeError, ValueError):
                nb = int(math.ceil(1 + math.log2(len(data))))
            nb = max(3, min(9, nb))
            raw_w = (hi - lo) / nb
            mag = 10 ** math.floor(math.log10(raw_w))
            step = 10 * mag
            for m in (1, 2, 2.5, 5, 10):
                if raw_w <= m * mag + 1e-12:
                    step = m * mag
                    break
            start = math.floor(lo / step + 1e-9) * step
            edges = [start]
            while edges[-1] < hi - 1e-9 and len(edges) < 12:
                edges.append(round(edges[-1] + step, 10))
            if len(edges) < 3:
                edges.append(round(edges[-1] + step, 10))
            counts = [0] * (len(edges) - 1)
            for x in data:
                j = min(len(counts) - 1, max(0, int((x - start) / step + 1e-9)))
                counts[j] += 1
            e.update(edges=edges, counts=[float(c) for c in counts], labels=[], series=[],
                     mean=sum(data) / len(data), n_data=len(data), data=data, bins=nb)
            e["y_label"] = e["y_label"] or "Frekuensi"
            return True
        # kelas sudah dihitung: labels + values (frekuensi)
        labs, vals = _labvals(el)
        if len(vals) < 2:
            return False
        n = min(len(labs), len(vals), 10)
        e.update(edges=None, counts=vals[:n], labels=labs[:n], series=[], mean=None, values=vals[:n])
        e["y_label"] = e["y_label"] or "Frekuensi"
        return True
    if k in ("pie", "donut"):
        labs, vals = _labvals(el)
        pr = [(a, b) for a, b in zip(labs, vals) if b > 0][:7]
        if len(pr) < 2:
            return False
        e.update(labels=[a for a, _ in pr], values=[b for _, b in pr], series=[],
                 center=_t(el.get("center") or el.get("tengah"), 14))
        return True
    # bar, hbar, line, area: satu atau beberapa seri
    labs, series = [], []
    raw_s = el.get("series") or el.get("datasets")
    if isinstance(raw_s, list) and raw_s:
        for s in raw_s[:3]:
            if isinstance(s, dict):
                vals = [_f(x) for x in _list(s.get("values") or s.get("data") or s.get("nilai"))]
                series.append({"name": _t(s.get("name") or s.get("label") or s.get("nama"), 16), "values": vals,
                               "color": str(s.get("color") or "").lower()})
            elif isinstance(s, (list, tuple)):
                series.append({"name": "", "values": [_f(x) for x in s], "color": ""})
        labs = [_t(x, 18) for x in _list(el.get("labels") or el.get("categories") or el.get("kategori") or el.get("x"))]
    else:
        labs, vals = _labvals(el)
        if vals:
            series = [{"name": "", "values": vals, "color": ""}]
    series = [s for s in series if s["values"]]
    if not series:
        return False
    n = min(len(s["values"]) for s in series)
    if labs:
        n = min(n, len(labs))
    n = min(n, 8)
    if n < (2 if e["kind"] in ("line", "area") else 1):
        return False
    labs = labs[:n] if labs else [str(i + 1) for i in range(n)]
    for s in series:
        s["values"] = [0.0 if v is None else v for v in s["values"][:n]]
        s["color"] = s["color"] if s["color"] in _B().COLORS else ""
    e.update(labels=labs, series=series)
    return True


def _labvals(el):
    """labels + values dari berbagai bentuk isian AI."""
    for key in ("data", "values", "nilai", "items"):
        pr = _pairs(el.get(key))
        if pr and pr[1]:
            return pr
    labs = [_t(x, 18) for x in _list(el.get("labels") or el.get("categories") or el.get("kategori") or el.get("x"))]
    raw = _list(el.get("values") or el.get("data") or el.get("nilai") or el.get("y"))
    vals = [_f(x) for x in raw]
    if labs:
        pr = [(a, b) for a, b in zip(labs, vals) if b is not None]
        return [a for a, _ in pr], [b for _, b in pr]
    vals = [x for x in vals if x is not None]
    return [str(i + 1) for i in range(len(vals))], vals


def _items(el, maxn, n=40, keys=("items", "nodes", "steps", "langkah", "poin", "stages", "tahap", "children")):
    raw = []
    for k in keys:
        if isinstance(el.get(k), (list, tuple)) and el.get(k):
            raw = list(el.get(k))
            break
    out, explicit = [], []
    auto_ok = el.get("_icons", True) is not False
    for x in raw:
        if isinstance(x, dict):
            d = {"text": _t(x.get("text") or x.get("label") or x.get("name") or x.get("nama") or x.get("title")
                            or x.get("judul"), n),
                 "label": _t(x.get("label") if x.get("text") else x.get("date") or x.get("tahun") or "", 14),
                 "value": _t(x.get("value", x.get("nilai", "")), 14),
                 "children": [], "points": []}
            if x.get("date") or x.get("tahun") or x.get("year"):
                d["label"] = _t(x.get("date") or x.get("tahun") or x.get("year"), 14)
            d["children"] = [_t(c.get("text") if isinstance(c, dict) else c, n)
                             for c in _list(x.get("children") or x.get("anak")) if c][:3]
            d["points"] = [_t(c, n) for c in _list(x.get("points") or x.get("poin") or x.get("items")) if c][:4]
            if not d["text"] and not d["value"]:
                continue
            ic = x.get("icon", x.get("ikon"))
        else:
            s = _t(x, n + 14)
            if not s:
                continue
            d = {"text": s, "label": "", "value": "", "children": [], "points": []}
            ic = None
        d["icon"] = board_icons.keep(ic, board_icons.resolve(ic, d["text"], auto=auto_ok))
        explicit.append(ic is not None)
        out.append(d)
        if len(out) >= maxn:
            break
    # ikon otomatis hanya dipakai bila >= 2 butir cocok (tampilan konsisten); ikon eksplisit selalu dipakai
    if sum(1 for d in out if board_icons.usable(d["icon"])) < 2:
        for d, ex in zip(out, explicit):
            if not ex and d["icon"] != "none":
                d["icon"] = None
    return out


def _norm_diagram(el, e):
    k = e["kind"]
    if k == "venn":
        it = _items(el, 3, 22)
        if len(it) < 2:
            return False
        e.update(items=it, overlap=_t(el.get("overlap") or el.get("irisan") or el.get("center"), 24))
    elif k == "cycle":
        it = _items(el, 6, 26)
        if len(it) < 2:
            return False
        e.update(items=it, center=_t(el.get("center") or el.get("tengah"), 24))
    elif k == "mindmap":
        it = _items(el, 6, 26)
        ctr = _t(el.get("center") or el.get("tengah") or el.get("root") or e["caption"], 28)
        if len(it) < 2 or not ctr:
            return False
        if ctr == e["caption"]:
            e["caption"] = ""
        e.update(items=it, center=ctr)
    elif k == "pyramid":
        it = _items(el, 5, 30)
        if len(it) < 2:
            return False
        e["items"] = it
    elif k == "funnel":
        it = _items(el, 5, 24)
        if len(it) < 2:
            return False
        e["items"] = it
    elif k == "timeline":
        it = _items(el, 6, 60)
        for d in it:
            if not d["label"]:
                m = re.match(r"^\s*([^:\-–—]{1,12}?)\s*[:\-–—]\s*(.+)$", d["text"])
                if m:
                    d["label"], d["text"] = _t(m.group(1), 14), _t(m.group(2), 60)
        if len(it) < 2:
            return False
        for i, d in enumerate(it):
            d["label"] = d["label"] or str(i + 1)
        e["items"] = it
    elif k == "tree":
        root = _t(el.get("root") or el.get("center") or el.get("tengah") or el.get("text"), 28)
        it = _items(el, 4, 24)
        if not root or not it:
            return False
        left = 8
        for d in it:
            d["children"] = d["children"][:max(0, min(3, left))]
            left -= len(d["children"])
        if root == e["caption"]:
            e["caption"] = ""
        e.update(root=root, items=it)
    elif k == "stat":
        raw = _list(el.get("items") or el.get("stats") or el.get("cards") or el.get("kartu"))
        it = []
        for x in raw[:3]:
            if isinstance(x, dict):
                v, lab = _t(x.get("value", x.get("nilai", x.get("angka"))), 12), _t(x.get("label") or x.get("text")
                                                                                     or x.get("nama"), 30)
            else:
                m = re.match(r"^\s*(\S+)\s+(.+)$", str(x))
                v, lab = (_t(m.group(1), 12), _t(m.group(2), 30)) if m else (_t(x, 12), "")
            if v:
                it.append({"text": lab, "value": v, "label": lab, "children": [], "points": []})
        if not it:
            return False
        e["items"] = it
    elif k == "versus":
        raw = _list(el.get("items") or el.get("sides") or el.get("sisi"))
        if len(raw) < 2 and isinstance(el.get("left"), dict) and isinstance(el.get("right"), dict):
            raw = [el.get("left"), el.get("right")]
        it = []
        for x in raw[:2]:
            if isinstance(x, dict):
                title = _t(x.get("title") or x.get("judul") or x.get("text") or x.get("label") or x.get("nama"), 20)
                raw_pts = [c for c in _list(x.get("points") or x.get("poin") or x.get("items")) if c][:4]
                prev = x.get("marks") if isinstance(x.get("marks"), (list, tuple)) else []      # spesifikasi bisa dinormalisasi ulang: pertahankan tanda lama
                parsed = []
                for qi, c in enumerate(raw_pts):
                    mk, tx_ = parse_mark(c)
                    if mk is None and qi < len(prev) and isinstance(prev[qi], bool):
                        mk = prev[qi]
                    if tx_:
                        parsed.append((mk, tx_))
                pts, marks = [m[1] for m in parsed], [m[0] for m in parsed]
            else:
                title, pts, marks = _t(x, 20), [], []
            it.append({"text": title, "label": "", "value": "", "children": [], "points": pts, "marks": marks})
        if len(it) < 2 or not all(d["text"] for d in it):
            return False
        e["items"] = it
    return True


# ---------------------------------------------------------------- kanvas gambar (satu sprite elemen)
def _on(col):
    """Warna teks (gelap/terang) yang terbaca di atas warna isian col."""
    return (22, 26, 36) if (0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]) > 150 else (255, 255, 255)


class Cv:
    """Pembungkus gambar: koordinat dalam piksel 1x relatif ke kotak elemen; gambar dalam piksel supersampled.
    Hasil hitung berat (geometri, ukuran font) disimpan di it['_memo'] sehingga animasi per frame tetap ringan."""

    def __init__(self, it, th, W, w, h, layers=None, o=0):
        self.it, self.th, self.W, self.w, self.h, self.o = it, th, W, float(w), float(h), o
        self.ink = th["ink"]
        memo = it.get("_memo")
        if not isinstance(memo, dict) or memo.get("_size") != (int(w), int(h)):
            memo = it["_memo"] = {"_size": (int(w), int(h))}
        self._m = memo
        self.lw = max(2.0, 0.0055 * W)
        if layers is not None:
            self.fl, self.ln, self.tx = layers
            self._drawers()

    def _drawers(self):
        self.dfl, self.dln, self.dtx = (ImageDraw.Draw(x) for x in (self.fl, self.ln, self.tx))

    # ---- memo
    def memo(self, key, fn):
        if key not in self._m:
            self._m[key] = fn()
        return self._m[key]

    def geo(self, fn):
        return self.memo("geo:" + fn.__name__, lambda: fn(self))

    @property
    def cap_h(self):
        return 0.060 * self.W if self.it.get("caption") else 0.0

    # ---- warna
    def col(self, name, default="blue"):
        return _B()._item_color({"color": name or default}, self.th, default=default)

    def fillc(self, col):
        return _B()._fill_color(col, self.th)

    def ccol(self, i):
        return self.col(self.it.get("color") or SEQ[i % len(SEQ)])

    # ---- font
    def font(self, size, title=False):
        fn = self.th["title_font"] if title else self.th["body_font"]
        return _B()._font(fn, max(8, int(round(size * SS))))

    def tw(self, s, size):
        return self.font(size).getlength(s) / SS

    def fitm(self, text, mw, mh, hi, lo=9, title=False):
        lo = int(max(lo, min(hi, self.it.get("_lo", 0))))
        key = ("fit", text, int(mw), int(mh), int(hi), int(lo), title)
        fn = self.th["title_font" if title else "body_font"]
        return self.memo(key, lambda: _B()._fit(text, fn, max(4.0, mw), max(4.0, mh), max(lo, hi), lo))

    def size_for(self, s, maxw, size, lo=8):
        """Ukuran font (px 1x) terbesar <= size agar teks s muat selebar maxw."""
        while size > lo and self.tw(s, size) > maxw:
            size -= 1
        return size

    # ---- primitif
    def P(self, x, y):
        return (self.o + x * SS, self.o + y * SS)

    @staticmethod
    def _a(col, a):
        return tuple(col[:3]) + (int(255 * _clamp(a)),)

    def rrect(self, box, fill=None, outline=None, r=0.0, a=1.0, lw=None, oa=None):
        x0, y0, x1, y1 = box
        if x1 - x0 < 1 or y1 - y0 < 1:
            return
        r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
        p0, p1 = self.P(x0, y0), self.P(x1, y1)
        if fill is not None:
            self.dfl.rounded_rectangle((p0, p1), radius=r * SS, fill=self._a(fill, a))
        if outline is not None:
            self.dln.rounded_rectangle((p0, p1), radius=r * SS, outline=self._a(outline, a if oa is None else oa),
                                       width=int(round((lw or self.lw) * SS)))

    def poly(self, pts, fill, a=1.0, outline=None, lw=None):
        pp = [self.P(x, y) for x, y in pts]
        if len(pp) < 3:
            return
        self.dfl.polygon(pp, fill=self._a(fill, a))
        if outline is not None:
            self.dln.line(pp + [pp[0]], fill=self._a(outline, a), width=int(round((lw or self.lw) * SS)), joint="curve")

    def line(self, pts, col, width=None, a=1.0, closed=False):
        pp = [self.P(x, y) for x, y in pts]
        if closed and pp:
            pp = pp + [pp[0]]
        if len(pp) < 2:
            return
        wpx = int(round((width if width is not None else self.lw) * SS))
        self.dln.line(pp, fill=self._a(col, a), width=max(1, wpx), joint="curve")

    def dash(self, p0, p1, col, width=None, a=1.0, seg=0.016, gap=0.011):
        L = math.dist(p0, p1)
        if L < 1:
            return
        sl, gl = seg * self.W, gap * self.W
        ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
        t = 0.0
        while t < L:
            e = min(L, t + sl)
            self.line([(p0[0] + ux * t, p0[1] + uy * t), (p0[0] + ux * e, p0[1] + uy * e)], col, width, a)
            t += sl + gl

    def circle(self, cx, cy, r, fill=None, outline=None, a=1.0, lw=None):
        box = (self.P(cx - r, cy - r), self.P(cx + r, cy + r))
        if fill is not None:
            self.dfl.ellipse(box, fill=self._a(fill, a))
        if outline is not None:
            self.dln.ellipse(box, outline=self._a(outline, a), width=max(1, int(round((lw or self.lw) * SS))))

    def mark(self, ok, cx, cy, r, a=1.0, bg=None):
        """Tanda centang (ok=True, hijau) atau silang (ok=False, merah) digambar sebagai vektor, di dalam lingkaran."""
        col = MARK_OK if ok else MARK_NO
        self.circle(cx, cy, r, fill=col, a=a * 0.95)
        lw = max(self.lw * 1.15, r * 0.30)
        white = (255, 255, 255)
        if ok:
            self.line([(cx - r * 0.46, cy + r * 0.02), (cx - r * 0.12, cy + r * 0.36), (cx + r * 0.52, cy - r * 0.34)], white, lw, a)
        else:
            self.line([(cx - r * 0.34, cy - r * 0.34), (cx + r * 0.34, cy + r * 0.34)], white, lw, a)
            self.line([(cx - r * 0.34, cy + r * 0.34), (cx + r * 0.34, cy - r * 0.34)], white, lw, a)

    def text(self, s, x, y, size, col=None, a=1.0, anchor="mm", title=False):
        if a <= 0.01 or not s:
            return
        self.dtx.text(self.P(x, y), str(s), font=self.font(size, title), fill=self._a(col or self.ink, a), anchor=anchor)

    def block(self, text, cx, cy, mw, mh, hi, col=None, a=1.0, lo=9, left=None, title=False):
        """Teks dibungkus & disusun di tengah kotak (cx, cy, mw, mh); left = x tepi kiri (rata kiri). Mengembalikan jumlah baris."""
        if a <= 0.01 or not text:
            return 0
        f, lines, lh = self.fitm(text, mw, mh, hi, lo, title)
        y = self.o + cy * SS - len(lines) * lh / 2.0
        for i, ln in enumerate(lines):
            yy = y + i * lh + lh / 2.0
            if left is None:
                self.dtx.text((self.o + cx * SS, yy), ln, font=f, fill=self._a(col or self.ink, a), anchor="mm")
            else:
                self.dtx.text((self.o + left * SS, yy), ln, font=f, fill=self._a(col or self.ink, a), anchor="lm")
        return len(lines)

    def box(self, rect, text, col, a=1.0, hi=None, lo=9, pop=1.0, bold=True, icon=None):
        """Kotak bersudut bulat berteks (seperti elemen box). icon = kunci ikon (board_icons) di kiri teks."""
        x0, y0, x1, y1 = rect
        if pop < 1.0:
            s = 0.80 + 0.20 * pop
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            hw, hh = (x1 - x0) / 2.0 * s, (y1 - y0) / 2.0 * s
            drect = (cx - hw, cy - hh, cx + hw, cy + hh)
        else:
            drect = rect
        r = min((y1 - y0) * 0.26, (x1 - x0) * 0.14)
        self.rrect(drect, fill=self.fillc(col), outline=col, r=r, a=a)
        if text:
            hi = hi or 0.05 * self.W
            ta = a * _clamp(pop * 1.4 - 0.2)
            cx, mw = (x0 + x1) / 2.0, (x1 - x0) * 0.88
            if board_icons.usable(icon) and (x1 - x0) > 0.14 * self.W:
                isz = min((y1 - y0) * 0.72, (x1 - x0) * 0.30)
                ix = drect[0] + (drect[2] - drect[0]) * 0.05 + isz / 2.0
                board_icons.paste(self.fl, icon, self.P(ix, (drect[1] + drect[3]) / 2.0)[0], self.P(ix, (drect[1] + drect[3]) / 2.0)[1],
                                  int(isz * SS), a * _clamp(pop * 1.4 - 0.2))
                xa = x0 + (x1 - x0) * 0.05 + isz + (x1 - x0) * 0.03
                cx, mw = (xa + x1 - (x1 - x0) * 0.04) / 2.0, (x1 - (x1 - x0) * 0.04 - xa) * 0.96
            self.block(text, cx, (y0 + y1) / 2.0, mw, (y1 - y0) * 0.78, hi, a=ta, lo=lo)

    def arrowhead(self, tip, ang, col, size, a=1.0):
        hp = [tip, (tip[0] - size * math.cos(ang - 0.45), tip[1] - size * math.sin(ang - 0.45)),
              (tip[0] - size * math.cos(ang + 0.45), tip[1] - size * math.sin(ang + 0.45))]
        self.poly(hp, col, a)


def _ovl(a, b, m=0.0):
    return a[0] < b[2] + m and b[0] < a[2] + m and a[1] < b[3] + m and b[1] < a[3] + m


# ---------------------------------------------------------------- kerangka sumbu
def _legend_h(cv):
    return 0.050 * cv.W if len(cv.it.get("series") or []) > 1 else 0.0


def _vframe(cv, lo, hi, ticks, cats, n, val_labels=True, edge_labels=None, cap_extra=0.0):
    """Area plot grafik vertikal. cats: label kategori (di bawah slot) | None (tanpa label kategori)."""
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    ts = max(10.0, min(0.029 * W, h * 0.075))
    unit = it.get("unit", "")
    tstr = [_fmt(t, unit) for t in ticks]
    lm = max(cv.tw(s, ts) for s in tstr) + 0.020 * W
    rm = 0.026 * W
    if edge_labels:
        rm = max(rm, cv.tw(edge_labels[-1], ts) / 2.0 + 0.01 * W)
        lm = max(lm, cv.tw(edge_labels[0], ts) / 2.0 + 0.01 * W)
    yl = bool(it.get("y_label"))
    top = cv.cap_h + _legend_h(cv) + (0.040 * W if yl else 0.0) + (ts * 1.25 if val_labels else 0.008 * W) + cap_extra
    slot = (w - lm - rm) / max(1, n)
    cs, lines = ts, []
    if cats:
        while True:
            f = cv.font(cs)
            lines = [_B()._wrap(c, f, slot * 0.94 * SS)[:3] or [c] for c in cats]
            if all(len(l) <= 2 and all(f.getlength(x) / SS <= slot * 0.97 for x in l) for l in lines) or cs <= 9:
                break
            cs -= 1
        nl = max(len(l) for l in lines)
        bh = nl * cs * 1.2 + 0.018 * W
    else:
        bh = ts * 1.3 + 0.014 * W
    if it.get("x_label"):
        bh += 0.042 * W
    plot = (lm, top, w - rm, max(top + 0.2 * h, h - bh))
    y0, y1 = plot[1], plot[3]
    return dict(plot=plot, lo=lo, hi=hi, ticks=ticks, tstr=tstr, ts=ts, cs=cs, lines=lines, slot=slot, n=n,
                base=(0.0 if lo <= 0 <= hi else lo), yv=lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0),
                edge_labels=edge_labels)


def _vaxes(cv, g, p):
    it, W = cv.it, cv.W
    x0, y0, x1, y1 = g["plot"]
    pa = _grow(p, 0.0, 0.22)
    if pa <= 0:
        return
    ink = cv.ink
    for tk, s in zip(g["ticks"], g["tstr"]):
        y = g["yv"](tk)
        z = abs(tk - g["base"]) < 1e-9
        cv.line([(x0, y), (x0 + (x1 - x0) * pa, y)], ink, width=(cv.lw * 0.5 if z else cv.lw * 0.28), a=0.75 if z else 0.20)
        cv.text(s, x0 - 0.009 * W, y, g["ts"], ink, a=pa, anchor="rm")
    cv.line([(x0, y0), (x0, y0 + (y1 - y0) * pa)], ink, width=cv.lw * 0.5, a=0.75)
    if it.get("y_label"):
        cv.text(it["y_label"], x0 - 0.006 * W, y0 - g["ts"] * 1.15, g["ts"] * 0.95, ink, a=pa * 0.85, anchor="lm")
    if it.get("x_label"):
        cv.text(it["x_label"], (x0 + x1) / 2.0, cv.h - 0.018 * W, g["ts"] * 0.95, ink, a=pa * 0.85, anchor="mm")


def _cat_labels(cv, g, p):
    a = _grow(p, 0.10, 0.30)
    if a <= 0 or not g["lines"]:
        return
    x0, y0, x1, y1 = g["plot"]
    cs = g["cs"]
    for i, ln in enumerate(g["lines"]):
        xc = x0 + g["slot"] * (i + 0.5)
        for j, s in enumerate(ln):
            cv.text(s, xc, y1 + 0.011 * cv.W + cs * 0.6 + j * cs * 1.2, cs, cv.ink, a=a, anchor="mm")


def _legend(cv, p):
    ss = cv.it.get("series") or []
    a = _grow(p, 0.25, 0.45)
    if len(ss) < 2 or a <= 0:
        return
    W = cv.W
    sz = 0.028 * W
    sw = 0.022 * W
    names = [s["name"] or "Seri %d" % (i + 1) for i, s in enumerate(ss)]
    total = sum(sw + 0.010 * W + cv.tw(nm, sz) for nm in names) + 0.03 * W * (len(names) - 1)
    x = (cv.w - total) / 2.0
    y = cv.cap_h + 0.025 * W
    for i, nm in enumerate(names):
        c = cv.col(ss[i]["color"] or SEQ[i % len(SEQ)])
        cv.rrect((x, y - sw / 2, x + sw, y + sw / 2), fill=c, r=sw * 0.25, a=a)
        cv.text(nm, x + sw + 0.010 * W, y, sz, cv.ink, a=a, anchor="lm")
        x += sw + 0.010 * W + cv.tw(nm, sz) + 0.03 * W


def _caption(cv, p):
    cap = cv.it.get("caption")
    if not cap:
        return
    a = _grow(p, 0.0, 0.12)
    cv.block(cap, cv.w / 2.0, cv.cap_h / 2.0, cv.w * 0.96, cv.cap_h * 0.92, 0.036 * cv.W, a=a, lo=10, title=True)


def _dec(v):
    """Jumlah desimal angka akhir (supaya format tidak berganti saat hitung naik)."""
    return 0 if abs(v - round(v)) < 1e-9 else (1 if abs(v * 10 - round(v * 10)) < 1e-9 else 2)


def _vlabel(cv, s, x, y, maxw, a, size, up=True, fit=None):
    sz = cv.size_for(fit or s, maxw, size)
    cv.text(s, x, y, sz, cv.ink, a=a, anchor="ms" if up else "mt")


# ---------------------------------------------------------------- GRAFIK: batang, histogram, garis, area
def g_bar(cv):
    it = cv.it
    allv = [v for s in it["series"] for v in s["values"]]
    vmin, vmax = min(0.0, min(allv)), max(0.0, max(allv))
    if vmax == vmin:
        vmax = vmin + 1.0
    lo, hi, ticks = _nice(vmin, vmax)
    return _vframe(cv, lo, hi, ticks, it["labels"], len(it["labels"]))


def d_bar(cv, p):
    it, g = cv.it, cv.geo(g_bar)
    _vaxes(cv, g, p)
    _cat_labels(cv, g, p)
    _legend(cv, p)
    x0, y0, x1, y1 = g["plot"]
    ss, n = it["series"], g["n"]
    ns = len(ss)
    slot = g["slot"]
    grp = slot * (0.74 if ns > 1 else 0.66)
    bw = grp / ns
    yb = g["yv"](g["base"])
    for si, s in enumerate(ss):
        for i, v in enumerate(s["values"]):
            idx = i * ns + si
            st = 0.16 + 0.50 * idx / float(n * ns)
            gr = _ease(_grow(p, st, st + 0.26))
            if gr <= 0.001:
                continue
            xc = x0 + slot * i + (slot - grp) / 2.0 + bw * si
            yt = yb + (g["yv"](v) - yb) * gr
            c = cv.col(s["color"]) if (ns > 1 and s["color"]) else (cv.ccol(si) if ns > 1 else cv.ccol(i))
            top, bot = min(yt, yb), max(yt, yb)
            cv.rrect((xc + bw * 0.05, top, xc + bw * 0.95, max(bot, top + 1)), fill=c, r=min(bw * 0.16, 0.012 * cv.W), a=0.96)
            la = _grow(p, st + 0.02, st + 0.10)
            if la > 0 and (ns == 1 or bw >= 0.050 * cv.W):
                _vlabel(cv, _fmt(v * gr, it["unit"], _dec(v)), xc + bw / 2.0, (top - 0.006 * cv.W) if v >= 0 else (bot + 0.006 * cv.W),
                        max(bw * 1.7, slot * 0.9 if ns == 1 else bw * 1.7), la, g["ts"], up=v >= 0,
                        fit=_fmt(v, it["unit"]))


def g_hist(cv):
    it = cv.it
    counts = it["counts"]
    hi_v = max(counts) if counts else 1.0
    lo, hi, ticks = _nice(0.0, max(hi_v, 1.0))
    if all(abs(t - round(t)) < 1e-9 for t in ticks) is False:       # frekuensi: sumbu bilangan bulat
        top = int(math.ceil(hi_v))
        step = max(1, int(math.ceil(top / 4.0)))
        ticks = list(range(0, top + step, step))
        lo, hi = 0.0, float(ticks[-1])
    edges = it.get("edges")
    if edges:
        es = [_fmt(x, "") for x in edges]
        g = _vframe(cv, lo, hi, ticks, None, len(counts), edge_labels=es)
        mx = max(cv.tw(s, g["ts"]) for s in es) + 0.012 * cv.W
        g["stride"] = max(1, int(math.ceil(mx / g["slot"])))
        g["edge_strs"] = es
    else:
        g = _vframe(cv, lo, hi, ticks, it["labels"], len(counts))
    return g


def d_hist(cv, p):
    it, g = cv.it, cv.geo(g_hist)
    _vaxes(cv, g, p)
    x0, y0, x1, y1 = g["plot"]
    n, slot = g["n"], g["slot"]
    yb = g["yv"](0.0)
    col = cv.col(it.get("color") or "blue")
    for i, v in enumerate(it["counts"]):
        st = 0.14 + 0.50 * i / float(n)
        gr = _ease(_grow(p, st, st + 0.24))
        if gr <= 0.001:
            continue
        yt = yb + (g["yv"](v) - yb) * gr
        cv.rrect((x0 + slot * i + 1, yt, x0 + slot * (i + 1) - 1, max(yb, yt + 1)), fill=col, r=0.004 * cv.W, a=0.93)
        cv.line([(x0 + slot * i + 1, yb), (x0 + slot * i + 1, yt), (x0 + slot * (i + 1) - 1, yt), (x0 + slot * (i + 1) - 1, yb)],
                cv.th["bg"], width=cv.lw * 0.45, a=0.9)
        la = _grow(p, st + 0.02, st + 0.10)
        near_mean = False
        if it.get("edges") and it.get("mean") is not None:
            e_ = it["edges"]
            mxp = x0 + (it["mean"] - e_[0]) / (e_[-1] - e_[0]) * (x1 - x0)
            near_mean = abs(mxp - (x0 + slot * (i + 0.5))) < 0.022 * cv.W
        if la > 0 and v > 0 and n <= 10 and not near_mean:
            _vlabel(cv, _fmt(v * gr, "", _dec(v)), x0 + slot * (i + 0.5), yt - 0.005 * cv.W, slot * 0.95, la, g["ts"],
                    fit=_fmt(v))
    if it.get("edges"):
        a = _grow(p, 0.10, 0.30)
        for i, s in enumerate(g["edge_strs"]):
            if i % g["stride"] == 0 or i == len(g["edge_strs"]) - 1 and g["stride"] == 1:
                cv.text(s, x0 + slot * i, y1 + 0.011 * cv.W + g["ts"] * 0.6, g["ts"], cv.ink, a=a)
        mean = it.get("mean")
        edges = it["edges"]
        if mean is not None and edges[0] <= mean <= edges[-1] and p > 0.72:
            ma = _grow(p, 0.72, 0.9)
            mx = x0 + (mean - edges[0]) / (edges[-1] - edges[0]) * (x1 - x0)
            cv.dash((mx, y0 - 0.004 * cv.W), (mx, yb), cv.th["accent"], width=cv.lw * 0.8, a=ma)
            s = "rata-rata " + _fmt(mean, "", 1 if abs(mean - round(mean)) > 1e-9 else 0)
            sz = cv.size_for(s, (x1 - x0) * 0.55, g["ts"] * 0.95)
            right = mx < (x0 + x1) / 2.0
            cv.text(s, mx + (0.010 if right else -0.010) * cv.W, y0 - g["ts"] * 0.35, sz, cv.th["accent"], a=ma,
                    anchor="lm" if right else "rm")
    else:
        _cat_labels(cv, g, p)


def g_line(cv):
    it = cv.it
    allv = [v for s in it["series"] for v in s["values"]]
    mn, mxv = min(allv), max(allv)
    vmin, vmax = min(0.0, mn), max(0.0, mxv)
    if it["kind"] == "line" and mn > 0 and mn > 0.5 * mxv:        # tren: sumbu tidak harus mulai dari 0
        vmin = mn - 0.35 * (mxv - mn) if mxv > mn else mn - 1
        vmax = mxv
    if vmax == vmin:
        vmax = vmin + 1.0
    lo, hi, ticks = _nice(vmin, vmax)
    g = _vframe(cv, lo, hi, ticks, it["labels"], len(it["labels"]))
    g["base"] = lo if lo > 0 else g["base"]
    return g


def d_line(cv, p):
    it, g = cv.it, cv.geo(g_line)
    _vaxes(cv, g, p)
    _cat_labels(cv, g, p)
    _legend(cv, p)
    x0, y0, x1, y1 = g["plot"]
    ss, n, slot = it["series"], g["n"], g["slot"]
    q = _ease(_grow(p, 0.18, 0.80))
    yb = g["yv"](g["base"])
    for si, s in enumerate(ss):
        c = cv.col(s["color"] or it.get("color") or SEQ[si % len(SEQ)])
        pts = [(x0 + slot * (i + 0.5), g["yv"](v)) for i, v in enumerate(s["values"])]
        seg, _tot = partial_path(pts, q)
        if it["kind"] == "area" and len(seg) >= 2:
            cv.poly(seg + [(seg[-1][0], yb), (seg[0][0], yb)], c, a=0.28 if len(ss) == 1 else 0.20)
        if len(seg) >= 2:
            cv.line(seg, c, width=cv.lw * 1.25, a=1.0)
        total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) or 1.0
        run = 0.0
        for i, (px, py) in enumerate(pts):
            if i:
                run += math.dist(pts[i - 1], pts[i])
            if run / total <= q + 1e-9:
                cv.circle(px, py, 0.0125 * cv.W, fill=c, outline=cv.th["bg"], lw=cv.lw * 0.6)
                la = _grow(p, 0.20 + 0.62 * run / total, 0.34 + 0.62 * run / total)
                if la > 0 and (len(ss) == 1 or i == n - 1):
                    _vv = s["values"][i]
                    _vlabel(cv, _fmt(_vv * _ease(la), it["unit"], _dec(_vv)), px, py - 0.020 * cv.W, slot * 1.5, la, g["ts"],
                            fit=_fmt(_vv, it["unit"]))


# ---------------------------------------------------------------- GRAFIK: batang horizontal
def g_hbar(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    ss, n = it["series"], len(it["labels"])
    allv = [v for s in ss for v in s["values"]]
    vmin, vmax = min(0.0, min(allv)), max(0.0, max(allv))
    if vmax == vmin:
        vmax = vmin + 1.0
    lo, hi, ticks = _nice(vmin, vmax)
    ts = max(10.0, min(0.029 * W, h * 0.07))
    tb = ts * 1.3 + 0.014 * W + (0.040 * W if it.get("x_label") else 0.0)
    top = cv.cap_h + _legend_h(cv) + 0.010 * W
    ph = max(0.2 * h, h - top - tb)
    rowh = ph / n
    cs = max(9.0, min(ts * 1.05, rowh * 0.40 * (1.0 if len(ss) == 1 else 0.7)))
    maxw = w * 0.30
    while True:
        f = cv.font(cs)
        lines = [_B()._wrap(c, f, maxw * SS)[:2] or [c] for c in it["labels"]]
        if all(f.getlength(x) / SS <= maxw for l in lines for x in l) and all(len(l) * cs * 1.2 <= rowh * 0.94 for l in lines) or cs <= 9:
            break
        cs -= 1
    lm = max(f.getlength(x) / SS for l in lines for x in l) + 0.022 * W
    rm = 0.105 * W
    x0, x1, y0, y1 = lm, w - rm, top, top + ph
    return dict(plot=(x0, y0, x1, y1), lo=lo, hi=hi, ticks=ticks, ts=ts, cs=cs, lines=lines, rowh=rowh, n=n, rm=rm,
                xv=lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0), base=(0.0 if lo <= 0 <= hi else lo),
                tstr=[_fmt(t, it["unit"]) for t in ticks])


def d_hbar(cv, p):
    it, g = cv.it, cv.geo(g_hbar)
    x0, y0, x1, y1 = g["plot"]
    W = cv.W
    pa = _grow(p, 0.0, 0.22)
    for tk, s in zip(g["ticks"], g["tstr"]):
        x = g["xv"](tk)
        z = abs(tk - g["base"]) < 1e-9
        cv.line([(x, y0), (x, y0 + (y1 - y0) * pa)], cv.ink, width=cv.lw * (0.5 if z else 0.28), a=(0.75 if z else 0.2) * (pa > 0))
        cv.text(s, x, y1 + 0.012 * W + g["ts"] * 0.6, g["ts"], cv.ink, a=pa)
    if it.get("x_label"):
        cv.text(it["x_label"], (x0 + x1) / 2.0, cv.h - 0.018 * W, g["ts"] * 0.95, cv.ink, a=pa * 0.85)
    _legend(cv, p)
    ss, n = it["series"], g["n"]
    ns = len(ss)
    rowh = g["rowh"]
    grp = rowh * (0.74 if ns > 1 else 0.62)
    bh = grp / ns
    xb = g["xv"](g["base"])
    la_ = _grow(p, 0.10, 0.30)
    for i, ln in enumerate(g["lines"]):
        yc = y0 + rowh * (i + 0.5)
        for j, s in enumerate(ln):
            cv.text(s, x0 - 0.012 * W, yc + (j - (len(ln) - 1) / 2.0) * g["cs"] * 1.2, g["cs"], cv.ink, a=la_, anchor="rm")
    for si, s in enumerate(ss):
        for i, v in enumerate(s["values"]):
            idx = i * ns + si
            st = 0.16 + 0.50 * idx / float(n * ns)
            gr = _ease(_grow(p, st, st + 0.26))
            if gr <= 0.001:
                continue
            yt = y0 + rowh * i + (rowh - grp) / 2.0 + bh * si
            xe = xb + (g["xv"](v) - xb) * gr
            c = cv.col(s["color"]) if (ns > 1 and s["color"]) else (cv.ccol(si) if ns > 1 else cv.ccol(i))
            l_, r_ = min(xe, xb), max(xe, xb)
            cv.rrect((l_, yt + bh * 0.05, max(r_, l_ + 1), yt + bh * 0.95), fill=c, r=min(bh * 0.2, 0.012 * W), a=0.96)
            la = _grow(p, st + 0.02, st + 0.10)
            if la > 0 and (ns == 1 or bh >= 0.04 * W):
                s_ = _fmt(v * gr, it["unit"], _dec(v))
                sz = cv.size_for(_fmt(v, it["unit"]), g["rm"] - 0.012 * W, g["ts"])
                cv.text(s_, r_ + 0.010 * W, yt + bh / 2.0, sz, cv.ink, a=la, anchor="lm")


# ---------------------------------------------------------------- GRAFIK: pie / donut
def g_pie(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    n = len(it["labels"])
    total = sum(it["values"])
    top = cv.cap_h + 0.006 * W
    ph = h - top
    wide = w >= ph * 1.15
    if wide:
        d = min(ph * 0.96, w * 0.50)
        cx = max(d / 2.0 + 0.02 * W, w * 0.27)
        cy = top + ph / 2.0
        lx0, lx1 = cx + d / 2.0 + 0.045 * W, w - 0.01 * W
        avail_h = ph * 0.94
        ly0 = top + (ph - avail_h) / 2.0
    else:
        d = min(w * 0.78, ph * 0.60)
        cx, cy = w / 2.0, top + d / 2.0 + 0.01 * W
        lx0, lx1 = 0.04 * w, 0.96 * w
        ly0 = cy + d / 2.0 + 0.03 * W
        avail_h = h - ly0 - 0.005 * W
    pcts = [100.0 * v / total for v in it["values"]]
    rowh = min(0.075 * W, avail_h / n)
    ls = max(9.0, min(0.034 * W, rowh * 0.62))
    texts = ["%s  %s%%" % (lab, _fmt(pc, "", 0 if pc >= 9.5 or abs(pc - round(pc)) < 0.05 else 1)) for lab, pc in zip(it["labels"], pcts)]
    sw = ls * 0.8
    while ls > 9 and max(cv.tw(s, ls) for s in texts) + sw + 0.014 * W > (lx1 - lx0):
        ls -= 1
        sw = ls * 0.8
    ly = ly0 + (avail_h - rowh * n) / 2.0 if wide else ly0
    return dict(cx=cx, cy=cy, r=d / 2.0, wide=wide, lx0=lx0, rowh=rowh, ls=ls, sw=sw, texts=texts, ly=ly, pcts=pcts, total=total)


def d_pie(cv, p):
    it, g = cv.it, cv.geo(g_pie)
    cx, cy, r = g["cx"], g["cy"], g["r"]
    n = len(it["labels"])
    donut = it["kind"] == "donut"
    sweep = 360.0 * _ease(_grow(p, 0.05, 0.75))
    box = (cv.P(cx - r, cy - r), cv.P(cx + r, cy + r))
    a0 = -90.0
    tot = g["total"]
    mids = []
    for i, v in enumerate(it["values"]):
        ang = 360.0 * v / tot
        a1 = a0 + ang
        vis = min(a1, -90.0 + sweep)
        c = cv.ccol(i) if not it.get("color") else cv.col(SEQ[i % len(SEQ)])
        if vis > a0 + 0.05:
            cv.dfl.pieslice(box, a0, vis, fill=cv._a(c, 1.0), outline=cv._a(cv.th["bg"], 1.0), width=int(cv.lw * 0.7 * SS))
        mids.append(((a0 + a1) / 2.0, a1, c, ang))
        a0 = a1
    hole = 0.52
    if donut:
        hr = r * hole
        cv.dfl.ellipse((cv.P(cx - hr, cy - hr), cv.P(cx + hr, cy + hr)), fill=(0, 0, 0, 0))
        cv.circle(cx, cy, hr, outline=cv.ink, a=0.35, lw=cv.lw * 0.4)
        if it.get("center"):
            a = _grow(p, 0.65, 0.85)
            cv.block(it["center"], cx, cy, hr * 1.7, hr * 1.2, 0.05 * cv.W, a=a, lo=9, title=True)
    la = _grow(p, 0.55, 0.75)
    for i, (am, a1, c, ang) in enumerate(mids):
        if ang >= 22 and la > 0:
            rr = r * ((1 + hole) / 2.0 if donut else 0.64)
            s = "%s%%" % _fmt(g["pcts"][i] * _ease(_grow(p, 0.55, 0.90)), "", 0)
            sz = max(9.0, min(0.038 * cv.W, r * 0.19))
            cv.text(s, cx + rr * math.cos(math.radians(am)), cy + rr * math.sin(math.radians(am)), sz, _on(c), a=la)
        # legenda
        a = _grow(p, 0.10 + 0.45 * i / n, 0.28 + 0.45 * i / n)
        if a > 0:
            y = g["ly"] + g["rowh"] * (i + 0.5)
            if g["wide"]:
                x = g["lx0"]
                cv.rrect((x, y - g["sw"] / 2, x + g["sw"], y + g["sw"] / 2), fill=c, r=g["sw"] * 0.22, a=a)
                cv.text(g["texts"][i], x + g["sw"] + 0.012 * cv.W, y, g["ls"], cv.ink, a=a, anchor="lm")
            else:
                x = g["lx0"] + (cv.w * 0.92 - g["sw"] - cv.tw(g["texts"][i], g["ls"]) - 0.012 * cv.W) / 2.0
                cv.rrect((x, y - g["sw"] / 2, x + g["sw"], y + g["sw"] / 2), fill=c, r=g["sw"] * 0.22, a=a)
                cv.text(g["texts"][i], x + g["sw"] + 0.012 * cv.W, y, g["ls"], cv.ink, a=a, anchor="lm")


# ---------------------------------------------------------------- GRAFIK: diagram sebar
def g_scatter(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    pts = it["points"]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    xlo, xhi, xt = _nice(min(xs), max(xs), 4)
    ylo, yhi, yt = _nice(min(ys), max(ys), 4)
    ts = max(10.0, min(0.028 * W, h * 0.07))
    ystr = [_fmt(t, "") for t in yt]
    xstr = [_fmt(t, "") for t in xt]
    lm = max(cv.tw(s, ts) for s in ystr) + 0.02 * W
    rm = max(0.03 * W, cv.tw(xstr[-1], ts) / 2.0 + 0.01 * W)
    top = cv.cap_h + (0.04 * W if it.get("y_label") else 0.0) + 0.02 * W
    bh = ts * 1.3 + 0.016 * W + (0.042 * W if it.get("x_label") else 0.0)
    x0, y0, x1, y1 = lm, top, w - rm, max(top + 0.2 * h, h - bh)
    return dict(plot=(x0, y0, x1, y1), ts=ts, xt=xt, yt=yt, xstr=xstr, ystr=ystr,
                xv=lambda v: x0 + (v - xlo) / (xhi - xlo) * (x1 - x0), yv=lambda v: y1 - (v - ylo) / (yhi - ylo) * (y1 - y0),
                xr=(xlo, xhi))


def d_scatter(cv, p):
    it, g = cv.it, cv.geo(g_scatter)
    W = cv.W
    x0, y0, x1, y1 = g["plot"]
    pa = _grow(p, 0.0, 0.22)
    ink = cv.ink
    if pa > 0:
        for tk, s in zip(g["yt"], g["ystr"]):
            y = g["yv"](tk)
            cv.line([(x0, y), (x0 + (x1 - x0) * pa, y)], ink, width=cv.lw * 0.28, a=0.2)
            cv.text(s, x0 - 0.009 * W, y, g["ts"], ink, a=pa, anchor="rm")
        for tk, s in zip(g["xt"], g["xstr"]):
            x = g["xv"](tk)
            cv.line([(x, y1), (x, y1 - (y1 - y0) * pa)], ink, width=cv.lw * 0.28, a=0.2)
            cv.text(s, x, y1 + 0.012 * W + g["ts"] * 0.6, g["ts"], ink, a=pa)
        cv.line([(x0, y0), (x0, y1), (x0 + (x1 - x0) * pa, y1)], ink, width=cv.lw * 0.5, a=0.75)
        if it.get("y_label"):
            cv.text(it["y_label"], x0 - 0.006 * W, y0 - g["ts"] * 1.1, g["ts"] * 0.95, ink, a=pa * 0.85, anchor="lm")
        if it.get("x_label"):
            cv.text(it["x_label"], (x0 + x1) / 2.0, cv.h - 0.018 * W, g["ts"] * 0.95, ink, a=pa * 0.85)
    pts = it["points"]
    n = len(pts)
    c = cv.col(it.get("color") or "blue")
    for i, (a, b) in enumerate(pts):
        st = 0.16 + 0.42 * i / float(n)
        k = _ease(_grow(p, st, st + 0.10))
        if k > 0:
            cv.circle(g["xv"](a), g["yv"](b), 0.0135 * W * (0.6 + 0.4 * k), fill=c, outline=cv.th["bg"], a=k, lw=cv.lw * 0.5)
    if it.get("trend") and p > 0.60:
        mx, my = sum(q[0] for q in pts) / n, sum(q[1] for q in pts) / n
        sxx = sum((q[0] - mx) ** 2 for q in pts)
        syy = sum((q[1] - my) ** 2 for q in pts)
        sxy = sum((q[0] - mx) * (q[1] - my) for q in pts)
        if sxx > 1e-12:
            k = sxy / sxx
            b = my - k * mx
            xa, xb_ = g["xr"]
            xmin, xmax = min(q[0] for q in pts), max(q[0] for q in pts)
            seg, _t_ = partial_path([(g["xv"](xmin), g["yv"](k * xmin + b)), (g["xv"](xmax), g["yv"](k * xmax + b))],
                                    _ease(_grow(p, 0.60, 0.82)))
            if len(seg) >= 2:
                cv.line(seg, cv.th["accent"], width=cv.lw * 1.1)
            if syy > 1e-12 and p > 0.84:
                r_ = sxy / math.sqrt(sxx * syy)
                s = "r = " + _fmt(r_, "", 2)
                cv.text(s, x0 + 0.014 * W, y0 + g["ts"] * 0.8, g["ts"] * 1.05, cv.th["accent"], a=_grow(p, 0.84, 0.96), anchor="lm")


# ---------------------------------------------------------------- GRAFIK: gauge (meter)
def g_gauge(cv):
    W, w, h = cv.W, cv.w, cv.h
    top = cv.cap_h + 0.012 * W
    R = min(w * 0.44, (h - top) * 0.76)
    cx = w / 2.0
    cy = top + R + 0.016 * W
    return dict(R=R, cx=cx, cy=cy, th=R * 0.24)


def d_gauge(cv, p):
    it, g = cv.it, cv.geo(g_gauge)
    W = cv.W
    R, cx, cy, thick = g["R"], g["cx"], g["cy"], g["th"]
    mid = R - thick / 2.0
    frac = (it["value"] - it["vmin"]) / (it["vmax"] - it["vmin"])
    q = _ease(_grow(p, 0.10, 0.80))
    pa = _grow(p, 0.0, 0.15)
    wpx = int(round(thick * SS))
    box = (cv.P(cx - R, cy - R), cv.P(cx + R, cy + R))
    cv.dln.arc(box, 180, 360, fill=cv._a(cv.ink, 0.16 * pa), width=wpx)
    col = cv.col(it.get("color") or "green")
    if frac * q > 0.002:
        cv.dln.arc(box, 180, 180 + 180.0 * frac * q, fill=cv._a(col, 1.0), width=wpx)
        for ang in (180.0, 180.0 + 180.0 * frac * q):
            cv.circle(cx + mid * math.cos(math.radians(ang)), cy + mid * math.sin(math.radians(ang)), thick / 2.0, fill=col)
    val = it["vmin"] + (it["value"] - it["vmin"]) * q
    dec = 0 if abs(it["value"] - round(it["value"])) < 1e-9 else 1
    s = _fmt(val, it["unit"], dec)
    sz = cv.size_for(s, (R - thick) * 1.45, R * 0.40, 10)
    cv.text(s, cx, cy - R * 0.30, sz, cv.ink, a=_grow(p, 0.05, 0.2), title=True)
    if it.get("label"):
        cv.block(it["label"], cx, cy + R * 0.02, (R - thick) * 1.3, R * 0.2, R * 0.17, a=_grow(p, 0.2, 0.4), lo=9)
    ts = max(9.0, 0.028 * W)
    ly = cy + thick / 2.0 + 0.012 * W + ts * 0.5
    cv.text(_fmt(it["vmin"], ""), cx - mid, ly, ts, cv.ink, a=pa * 0.8)
    cv.text(_fmt(it["vmax"], ""), cx + mid, ly, ts, cv.ink, a=pa * 0.8)


# ---------------------------------------------------------------- DIAGRAM: util
def _hi(cv, k=0.9):
    return (cv.it.get("fs") or 0.046 * cv.W) * k


def _inside(pt, r):
    return r[0] < pt[0] < r[2] and r[1] < pt[1] < r[3]


def _infl(r, m):
    return (r[0] - m, r[1] - m, r[2] + m, r[3] + m)


def _ring(cv, n, start_deg, avoid=None, gap=0.055, nw0=None):
    """n kotak pada elips dalam area diagram; ukuran dikecilkan sampai tidak bertabrakan (dan menjauhi `avoid`)."""
    W, w, h = cv.W, cv.w, cv.h
    top = cv.cap_h
    ph = h - top
    cx, cy = w / 2.0, top + ph / 2.0
    nw = nw0 or (w * 0.34 if n <= 4 else w * 0.30)
    nh = min(ph * 0.19, 0.118 * W)
    ang = [math.radians(start_deg + 360.0 * i / n) for i in range(n)]
    rx = ry = 0.0
    rects, ctr = [], []
    for _ in range(18):
        rx = max(10.0, w / 2.0 - nw / 2.0 - 0.012 * W)
        ry = max(10.0, ph / 2.0 - nh / 2.0 - 0.010 * W)
        ctr = [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in ang]
        rects = [(x - nw / 2.0, y - nh / 2.0, x + nw / 2.0, y + nh / 2.0) for x, y in ctr]
        ok = all(not _ovl(rects[i], rects[j], gap * W) for i in range(n) for j in range(i + 1, n))
        if ok and avoid is not None:
            ok = all(not _ovl(avoid, r, 0.045 * W) for r in rects)
        if ok:
            break
        nw *= 0.94
        nh *= 0.94
    return dict(cx=cx, cy=cy, rx=rx, ry=ry, ang=ang, rects=rects, ctr=ctr, nw=nw, nh=nh)


def _arc_between(g, i, j, gap):
    a0, a1 = g["ang"][i], g["ang"][j]
    if a1 <= a0:
        a1 += 2 * math.pi
    pts = [(g["cx"] + g["rx"] * math.cos(a0 + (a1 - a0) * s / 48.0), g["cy"] + g["ry"] * math.sin(a0 + (a1 - a0) * s / 48.0))
           for s in range(49)]
    r0, r1 = _infl(g["rects"][i], gap), _infl(g["rects"][j], gap)
    ia = next((k for k, q in enumerate(pts) if not _inside(q, r0)), None)
    ib = next((k for k in range(len(pts) - 1, -1, -1) if not _inside(pts[k], r1)), None)
    if ia is None or ib is None or ib - ia < 3:
        return None
    return pts[ia:ib + 1]


# ---------------------------------------------------------------- DIAGRAM: venn
def g_venn(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    n = len(it["items"])
    top = cv.cap_h
    ph = h - top
    cx, cy = w / 2.0, top + ph / 2.0
    if n == 2:
        r = min(ph * 0.46, w * 0.325)
        cs = [(cx - r / 2.0, cy), (cx + r / 2.0, cy)]
        names = [(cx - r, cy, r * 0.92, r * 1.2), (cx + r, cy, r * 0.92, r * 1.2)]
        ov = (cx, cy, r * 0.74, r * 0.9)
    else:
        r = min(ph / 2.95, w / 3.15)
        d = 0.62 * r
        cy = top + (ph - (1.5 * d + 2 * r)) / 2.0 + d + r
        cs = [(cx, cy - d), (cx - d * 0.866, cy + d * 0.5), (cx + d * 0.866, cy + d * 0.5)]
        names = []
        for (x, y) in cs:
            ux, uy = (x - cx) / d, (y - cy) / d
            names.append((cx + ux * (d + r * 0.36), cy + uy * (d + r * 0.36), r * 1.05, r * 0.62))
        ov = (cx, cy, r * 0.55, r * 0.40)
    slots = [(x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2) for x, y, bw, bh in names]
    return dict(r=r, cs=cs, names=names, ov=ov, slots=slots)


def d_venn(cv, p):
    it, g = cv.it, cv.geo(g_venn)
    for i, (x, y) in enumerate(g["cs"]):
        c = cv.col(SEQ[(i * 2) % len(SEQ)] if i < 2 else "green")
        k = _ease(_grow(p, 0.04 + 0.20 * i, 0.30 + 0.20 * i))
        if k <= 0:
            continue
        r = g["r"] * (0.7 + 0.3 * k)
        tmp = Image.new("RGBA", cv.fl.size, (0, 0, 0, 0))
        ImageDraw.Draw(tmp).ellipse((cv.P(x - r, y - r), cv.P(x + r, y + r)), fill=cv._a(c, 0.40 * k))
        cv.fl = Image.alpha_composite(cv.fl, tmp)
        cv._drawers()
        cv.circle(x, y, r, outline=c, a=k)
    for i, d in enumerate(it["items"]):
        x, y, bw, bh = g["names"][i]
        a = _grow(p, 0.22 + 0.20 * i, 0.40 + 0.20 * i)
        cv.block(d["text"], x, y, bw, bh, _hi(cv, 0.95), a=a, lo=9, title=True)
    if it.get("overlap"):
        x, y, bw, bh = g["ov"]
        cv.block(it["overlap"], x, y, bw, bh, _hi(cv, 0.8), col=cv.th["accent"], a=_grow(p, 0.70, 0.88), lo=8, title=True)


# ---------------------------------------------------------------- DIAGRAM: cycle & mindmap
def g_cycle(cv):
    n = len(cv.it["items"])
    ctr = None
    if cv.it.get("center"):
        ctr = (cv.w / 2 - cv.w * 0.14, cv.h / 2 - 0.05 * cv.W, cv.w / 2 + cv.w * 0.14, cv.h / 2 + 0.05 * cv.W)
    g = _ring(cv, n, -90.0, avoid=ctr, gap=0.075)
    g["arcs"] = [_arc_between(g, i, (i + 1) % n, 0.010 * cv.W) for i in range(n)] if n > 2 else [None] * n
    g["slots"] = g["rects"]
    return g


def d_cycle(cv, p):
    it, g = cv.it, cv.geo(g_cycle)
    n = len(it["items"])
    hi = min(_hi(cv), g["nh"] * 0.5)
    stp = 0.70 / n
    for i, d in enumerate(it["items"]):
        st = 0.04 + stp * i
        k = _ease(_grow(p, st, st + 0.16))
        if k > 0:
            cv.box(g["rects"][i], d["text"], cv.col(SEQ[i % len(SEQ)]), a=k, hi=hi, pop=k, icon=d.get("icon"))
    acol = cv.th["accent"]
    for i, arc in enumerate(g["arcs"]):
        if not arc:
            continue
        st = 0.04 + stp * i + 0.10
        k = _grow(p, st, st + stp * 0.9)
        if k <= 0:
            continue
        seg, _tot = partial_path(arc, k)
        if len(seg) >= 2:
            cv.line(seg, acol, width=cv.lw * 1.15)
        if k >= 0.97:
            tip = arc[-1]
            prev = arc[-3]
            cv.arrowhead(tip, math.atan2(tip[1] - prev[1], tip[0] - prev[0]), acol, 0.034 * cv.W, a=1.0)
    if it.get("center"):
        cv.block(it["center"], g["cx"], g["cy"], cv.w * 0.26, 0.10 * cv.W, 0.05 * cv.W, col=acol, a=_grow(p, 0.55, 0.8), lo=9, title=True)


def g_mind(cv):
    n = len(cv.it["items"])
    cw, ch = cv.w * 0.36, min((cv.h - cv.cap_h) * 0.20, 0.135 * cv.W)
    cx, cy = cv.w / 2.0, cv.cap_h + (cv.h - cv.cap_h) / 2.0
    crect = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
    start = 180.0 if n == 2 else (-45.0 if n == 4 else -90.0)
    g = _ring(cv, n, start, avoid=crect, gap=0.03, nw0=cv.w * 0.30)
    g["crect"] = crect
    g["slots"] = g["rects"]
    return g


def d_mind(cv, p):
    it, g = cv.it, cv.geo(g_mind)
    n = len(it["items"])
    acol = cv.th["accent"]
    k0 = _ease(_grow(p, 0.0, 0.16))
    hi = min(_hi(cv), g["nh"] * 0.5)
    cr = g["crect"]
    for i, d in enumerate(it["items"]):
        st = 0.14 + 0.62 * i / n
        k = _ease(_grow(p, st, st + 0.15))
        if k <= 0:
            continue
        c = cv.col(SEQ[i % len(SEQ)])
        r = g["rects"][i]
        rc = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        a_ = _B()._edge_point(cr, rc, 0.008 * cv.W)
        b_ = _B()._edge_point(r, ((cr[0] + cr[2]) / 2, (cr[1] + cr[3]) / 2), 0.004 * cv.W)
        seg, _tot = partial_path([a_, b_], _grow(p, st - 0.02, st + 0.08))
        if len(seg) >= 2:
            cv.line(seg, c, width=cv.lw * 1.2)
        cv.box(r, d["text"], c, a=k, hi=hi, pop=k, icon=d.get("icon"))
    r = cr
    if k0 > 0:
        cv.rrect(r, fill=cv.fillc(acol), outline=acol, r=(r[3] - r[1]) * 0.45, a=k0, lw=cv.lw * 1.3)
        cv.block(it["center"], (r[0] + r[2]) / 2, (r[1] + r[3]) / 2, (r[2] - r[0]) * 0.88, (r[3] - r[1]) * 0.78,
                 min(_hi(cv, 1.0), (r[3] - r[1]) * 0.5), a=k0 * _clamp(k0 * 1.4 - 0.2), lo=9, title=True)


# ---------------------------------------------------------------- DIAGRAM: pyramid & funnel
def g_pyramid(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    k = len(it["items"])
    top = cv.cap_h + 0.006 * W
    H = h - top - 0.008 * W
    gap = 0.008 * W
    lh = (H - gap * (k - 1)) / k
    bw = min(w * 0.96, H * 1.7)
    tw0 = 0.20 * bw
    cx = w / 2.0
    polys, slots, boxes = [], [], []
    for i in range(k):
        ya = top + i * (lh + gap)
        yb = ya + lh
        f0, f1 = (ya - top) / H, (yb - top) / H
        h0, h1 = (tw0 + (bw - tw0) * f0) / 2.0, (tw0 + (bw - tw0) * f1) / 2.0
        polys.append([(cx - h0, ya), (cx + h0, ya), (cx + h1, yb), (cx - h1, yb)])
        slots.append((cx - h1, ya, cx + h1, yb))
        boxes.append((cx, (ya + yb) / 2.0, (h0 + h1) * 0.80, lh * 0.80))
    return dict(polys=polys, slots=slots, boxes=boxes, lh=lh)


def d_pyramid(cv, p):
    it, g = cv.it, cv.geo(g_pyramid)
    k = len(it["items"])
    for i, d in enumerate(it["items"]):
        st = 0.04 + 0.62 * i / k
        a = _ease(_grow(p, st, st + 0.18))
        if a <= 0:
            continue
        c = cv.col(SEQ[(i * 2) % len(SEQ)] if k <= 4 else SEQ[i % len(SEQ)])
        poly = g["polys"][i]
        cy = (poly[0][1] + poly[2][1]) / 2.0
        slide = (1.0 - a) * 0.03 * cv.W
        pts = [(x, y - slide) for x, y in poly]
        cv.poly(pts, cv.fillc(c), a=a, outline=c)
        x, y, bw, bh = g["boxes"][i]
        cv.block(d["text"], x, y - slide, bw, bh, _hi(cv, 0.95), a=a * _clamp(a * 1.4 - 0.2), lo=8)


def g_funnel(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    k = len(it["items"])
    top = cv.cap_h + 0.006 * W
    H = h - top - 0.008 * W
    gap = 0.008 * W
    lh = (H - gap * (k - 1)) / k
    wt, wb = w * 0.96, w * 0.30
    cx = w / 2.0

    def half(y):
        return (wt + (wb - wt) * (y - top) / H) / 2.0
    polys, slots, boxes = [], [], []
    for i in range(k):
        ya = top + i * (lh + gap)
        yb = ya + lh
        h0, h1 = half(ya), half(yb)
        polys.append([(cx - h0, ya), (cx + h0, ya), (cx + h1, yb), (cx - h1, yb)])
        slots.append((cx - h0, ya, cx + h0, yb))
        boxes.append((cx, (ya + yb) / 2.0, h1 * 2 * 0.84, lh * 0.82))
    return dict(polys=polys, slots=slots, boxes=boxes, lh=lh)


def d_funnel(cv, p):
    it, g = cv.it, cv.geo(g_funnel)
    k = len(it["items"])
    for i, d in enumerate(it["items"]):
        st = 0.04 + 0.62 * i / k
        a = _ease(_grow(p, st, st + 0.18))
        if a <= 0:
            continue
        c = cv.col(SEQ[i % len(SEQ)])
        poly = g["polys"][i]
        w0 = poly[1][0] - poly[0][0]
        sc = 0.55 + 0.45 * a
        cx = (poly[0][0] + poly[1][0]) / 2.0
        pts = [(cx + (x - cx) * sc, y) for x, y in poly]
        cv.poly(pts, cv.fillc(c), a=a, outline=c)
        x, y, bw, bh = g["boxes"][i]
        ta = a * _clamp(a * 1.4 - 0.2)
        if d["value"] and d["text"]:
            cv.block(d["text"], x, y - bh * 0.18, bw, bh * 0.56, _hi(cv, 0.9), a=ta, lo=8)
            cv.block(board_fx.count_string(d["value"], _ease(_grow(p, st + 0.06, st + 0.56))), x, y + bh * 0.28, bw, bh * 0.40, _hi(cv, 0.8),
                     col=cv.th["accent"], a=ta, lo=8, title=True)
        else:
            cv.block(d["text"] or d["value"], x, y, bw, bh, _hi(cv, 0.95), a=ta, lo=8)


# ---------------------------------------------------------------- DIAGRAM: timeline
def g_timeline(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    k = len(it["items"])
    top = cv.cap_h + 0.008 * W
    H = h - top - 0.008 * W
    rowh = H / k
    xl = w * 0.27
    ys = [top + rowh * (i + 0.5) for i in range(k)]
    slots = [(0.0, y - rowh / 2, w, y + rowh / 2) for y in ys]
    return dict(xl=xl, ys=ys, rowh=rowh, slots=slots, tx0=xl + 0.045 * W)


def d_timeline(cv, p):
    it, g = cv.it, cv.geo(g_timeline)
    k = len(it["items"])
    W = cv.W
    xl, ys, rowh = g["xl"], g["ys"], g["rowh"]
    acol = cv.th["accent"]
    seg, _tot = partial_path([(xl, ys[0] - rowh * 0.30), (xl, ys[-1] + rowh * 0.30)], _grow(p, 0.0, 0.85))
    if len(seg) >= 2:
        cv.line(seg, cv.ink, width=cv.lw * 0.8, a=0.7)
    for i, d in enumerate(it["items"]):
        st = 0.04 + 0.74 * i / k
        a = _ease(_grow(p, st, st + 0.14))
        if a <= 0:
            continue
        c = cv.col(SEQ[i % len(SEQ)])
        y = ys[i]
        cv.circle(xl, y, 0.017 * W * (0.5 + 0.5 * a), fill=c, outline=cv.th["bg"], a=a, lw=cv.lw * 0.7)
        ls = min(0.042 * W, rowh * 0.40)
        s = d["label"]
        sz = cv.size_for(s, xl - 0.055 * W, ls, 9)
        cv.text(s, xl - 0.032 * W, y, sz, c, a=a, anchor="rm", title=True)
        cv.block(d["text"], 0, y, cv.w - g["tx0"] - 0.012 * W, rowh * 0.92, min(0.044 * W, rowh * 0.34),
                 a=a, lo=9, left=g["tx0"])


# ---------------------------------------------------------------- DIAGRAM: tree
def g_tree(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    kids = it["items"]
    n = len(kids)
    m = max(len(d["children"]) for d in kids)
    top = cv.cap_h + 0.006 * W
    H = h - top - 0.008 * W
    gv = 0.040 * W
    gl = 0.014 * W
    u = (H - gv * (2 if m else 1) - (gl * (m - 1) if m > 1 else 0)) / (2.0 + 0.85 * m)
    u = max(0.05 * W, min(u, 0.135 * W))
    lu = u * 0.85
    total = u * 2 + gv * (2 if m else 1) + (m * lu + gl * max(0, m - 1))
    y_root = top + max(0.0, (H - total) / 2.0)
    gx = 0.026 * W
    colw = (w - gx * (n - 1)) / n if n > 1 else w * 0.62
    colw = min(colw, w * 0.62) if n == 1 else colw
    x_start = (w - (colw * n + gx * (n - 1))) / 2.0
    rootw = min(w * 0.58, max(colw * 1.2, w * 0.38))
    rroot = ((w - rootw) / 2.0, y_root, (w + rootw) / 2.0, y_root + u)
    ky = y_root + u + gv
    krects, lrects = [], []
    for j in range(n):
        x = x_start + j * (colw + gx)
        krects.append((x, ky, x + colw, ky + u))
        ls = []
        for q in range(len(kids[j]["children"])):
            ya = ky + u + gv * 0.55 + q * (lu + gl)
            ls.append((x + colw * 0.12, ya, x + colw, ya + lu))
        lrects.append(ls)
    slots = [rroot] + krects + [r for ls in lrects for r in ls]
    return dict(root=rroot, kids=krects, leaves=lrects, slots=slots, u=u, gv=gv)


def d_tree(cv, p):
    it, g = cv.it, cv.geo(g_tree)
    kids = it["items"]
    n = len(kids)
    ink = cv.ink
    hi = min(_hi(cv, 0.9), g["u"] * 0.5)
    ar = _ease(_grow(p, 0.0, 0.14))
    rr = g["root"]
    acol = cv.th["accent"]
    if ar > 0:
        cv.rrect(rr, fill=cv.fillc(acol), outline=acol, r=(rr[3] - rr[1]) * 0.3, a=ar, lw=cv.lw * 1.3)
        cv.block(it["root"], (rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2, (rr[2] - rr[0]) * 0.88, (rr[3] - rr[1]) * 0.78, hi * 1.05,
                 a=ar * _clamp(ar * 1.4 - 0.2), lo=9, title=True)
    rcx, rby = (rr[0] + rr[2]) / 2.0, rr[3]
    ymid = rr[3] + g["gv"] / 2.0
    for j, d in enumerate(kids):
        st = 0.12 + 0.46 * j / n
        a = _ease(_grow(p, st, st + 0.16))
        if a <= 0:
            continue
        c = cv.col(SEQ[j % len(SEQ)])
        kr = g["kids"][j]
        kcx = (kr[0] + kr[2]) / 2.0
        seg, _t_ = partial_path([(rcx, rby), (rcx, ymid), (kcx, ymid), (kcx, kr[1])], _grow(p, st - 0.02, st + 0.10))
        if len(seg) >= 2:
            cv.line(seg, ink, width=cv.lw * 0.7, a=0.7)
        cv.box(kr, d["text"], c, a=a, hi=hi, pop=a, icon=d.get("icon"))
        ls = g["leaves"][j]
        if ls:
            xv = kr[0] + (kr[2] - kr[0]) * 0.06
            for q, lr in enumerate(ls):
                st2 = st + 0.14 + 0.10 * q
                a2 = _ease(_grow(p, st2, st2 + 0.14))
                if a2 <= 0:
                    continue
                ym = (lr[1] + lr[3]) / 2.0
                top_y = kr[3] if q == 0 else (ls[q - 1][1] + ls[q - 1][3]) / 2.0
                cv.line([(xv, top_y), (xv, ym), (lr[0] - 0.004 * cv.W, ym)], c, width=cv.lw * 0.6, a=a2)
                cv.box(lr, d["children"][q], c, a=a2, hi=hi * 0.88, pop=a2)


# ---------------------------------------------------------------- DIAGRAM: stat (kartu angka)
def g_stat(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    n = len(it["items"])
    top = cv.cap_h + 0.006 * W
    ph = h - top - 0.006 * W
    gx = 0.03 * W
    cw = (w - gx * (n - 1)) / n
    ch = min(ph, max(0.30 * W, min(cw * 1.15, ph)))
    y0 = top + (ph - ch) / 2.0
    slots = [(i * (cw + gx), y0, i * (cw + gx) + cw, y0 + ch) for i in range(n)]
    return dict(slots=slots, cw=cw, ch=ch)


def _split_num(s):
    m = re.match(r"^(\D*?)(-?\d[\d.,]*)(.*)$", s)
    if not m:
        return None
    pre, num, suf = m.groups()
    v = _f(num)
    if v is None:
        return None
    dec = 0
    md = re.search(r"[.,](\d{1,2})$", num)
    if md and not re.fullmatch(r"-?\d{1,3}(\.\d{3})+", num):
        dec = len(md.group(1))
    return pre, v, dec, suf


def d_stat(cv, p):
    it, g = cv.it, cv.geo(g_stat)
    n = len(it["items"])
    for i, d in enumerate(it["items"]):
        st = 0.04 + 0.40 * i / n
        a = _ease(_grow(p, st, st + 0.16))
        if a <= 0:
            continue
        c = cv.col(SEQ[i % len(SEQ)])
        x0, y0, x1, y1 = g["slots"][i]
        cv.rrect((x0, y0, x1, y1), fill=cv.fillc(c), outline=c, r=0.03 * cv.W, a=a)
        cv.rrect((x0 + 0.02 * cv.W, y0, x1 - 0.02 * cv.W, y0 + 0.012 * cv.W), fill=c, r=0.006 * cv.W, a=a)
        cnt = _ease(_grow(p, st + 0.04, st + 0.46))
        sn = _split_num(d["value"])
        if sn:
            pre, v, dec, suf = sn
            s = pre + _fmt(v * cnt, "", dec) + suf
        else:
            s = d["value"]
        mw = (x1 - x0) * 0.90
        sz = cv.size_for(s, mw, min(0.14 * cv.W, (y1 - y0) * 0.42), 10)
        cy_ = y0 + (y1 - y0) * (0.42 if d["label"] else 0.5)
        cv.text(s, (x0 + x1) / 2.0, cy_, sz, cv.ink, a=a, title=True)
        if d["label"]:
            cv.block(d["label"], (x0 + x1) / 2.0, y0 + (y1 - y0) * 0.78, mw, (y1 - y0) * 0.32, 0.040 * cv.W, a=_grow(p, st + 0.10, st + 0.30), lo=9)


# ---------------------------------------------------------------- DIAGRAM: versus
def g_versus(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    top = cv.cap_h + 0.006 * W
    ph = h - top - 0.006 * W
    gap = 0.07 * W
    pw = (w - gap) / 2.0
    hh = min(ph * 0.20, 0.115 * W)
    rows = max(2, max(len(d["points"]) for d in it["items"]))
    ph2 = min(ph, hh + rows * 0.118 * W)
    top2 = top + (ph - ph2) / 2.0
    slots = [(0.0, top2, pw, top2 + ph2), (pw + gap, top2, w, top2 + ph2)]
    return dict(slots=slots, pw=pw, hh=hh, top=top2, ph=ph2, gap=gap)


def d_versus(cv, p):
    it, g = cv.it, cv.geo(g_versus)
    W = cv.W
    for i, d in enumerate(it["items"]):
        st = 0.04 + 0.30 * i
        a = _ease(_grow(p, st, st + 0.20))
        if a <= 0:
            continue
        c = cv.col(("blue", "orange")[i])
        x0, y0, x1, y1 = g["slots"][i]
        slide = (1.0 - a) * 0.05 * W * (-1 if i == 0 else 1)
        x0, x1 = x0 + slide, x1 + slide
        cv.rrect((x0, y0, x1, y1), fill=cv.fillc(c), outline=c, r=0.03 * W, a=a * 0.9)
        hr = (x0, y0, x1, y0 + g["hh"])
        cv.rrect(hr, fill=c, r=0.03 * W, a=a)
        cv.block(d["text"], (x0 + x1) / 2.0, y0 + g["hh"] / 2.0, (x1 - x0) * 0.86, g["hh"] * 0.78, 0.05 * W, col=_on(c), a=a, lo=9, title=True)
        pts = d["points"]
        if pts:
            area_h = (y1 - y0) - g["hh"]
            rh = area_h / max(len(pts), 3)
            fs = min(0.040 * W, rh * 0.32)
            for q, s in enumerate(pts):
                pa = _grow(p, st + 0.16 + 0.10 * q, st + 0.30 + 0.10 * q)
                if pa <= 0:
                    continue
                yc = y0 + g["hh"] + rh * (q + 0.5)
                mk = (d.get("marks") or [None] * len(pts))[q] if q < len(d.get("marks") or []) else None
                if mk is None:
                    cv.circle(x0 + 0.032 * W, yc, 0.009 * W, fill=c, a=pa)
                else:
                    cv.mark(mk, x0 + 0.034 * W, yc, min(0.020 * W, rh * 0.30), a=pa)
                cv.block(s, 0, yc, (x1 - x0) - 0.07 * W, rh * 0.92, fs, a=pa, lo=8, left=x0 + 0.062 * W)
    k = _ease(_grow(p, 0.36, 0.56))
    if k > 0:
        r = min(0.05 * W, g["pw"] * 0.22) * (0.5 + 0.5 * k)
        cx, cy = cv.w / 2.0, g["top"] + g["hh"] / 2.0
        cv.circle(cx, cy, r, fill=cv.th["bg"], outline=cv.th["accent"], a=k, lw=cv.lw * 1.2)
        cv.text("VS", cx, cy, r * 0.82, cv.th["accent"], a=k, title=True)


# ---------------------------------------------------------------- pintu masuk dari board2d
GEO = {("chart", "bar"): g_bar, ("chart", "hbar"): g_hbar, ("chart", "histogram"): g_hist, ("chart", "line"): g_line,
       ("chart", "area"): g_line, ("chart", "pie"): g_pie, ("chart", "donut"): g_pie, ("chart", "scatter"): g_scatter,
       ("chart", "gauge"): g_gauge, ("diagram", "venn"): g_venn, ("diagram", "cycle"): g_cycle,
       ("diagram", "mindmap"): g_mind, ("diagram", "pyramid"): g_pyramid, ("diagram", "funnel"): g_funnel,
       ("diagram", "timeline"): g_timeline, ("diagram", "tree"): g_tree, ("diagram", "stat"): g_stat,
       ("diagram", "versus"): g_versus}
DRAW = {("chart", "bar"): d_bar, ("chart", "hbar"): d_hbar, ("chart", "histogram"): d_hist, ("chart", "line"): d_line,
        ("chart", "area"): d_line, ("chart", "pie"): d_pie, ("chart", "donut"): d_pie, ("chart", "scatter"): d_scatter,
        ("chart", "gauge"): d_gauge, ("diagram", "venn"): d_venn, ("diagram", "cycle"): d_cycle,
        ("diagram", "mindmap"): d_mind, ("diagram", "pyramid"): d_pyramid, ("diagram", "funnel"): d_funnel,
        ("diagram", "timeline"): d_timeline, ("diagram", "tree"): d_tree, ("diagram", "stat"): d_stat,
        ("diagram", "versus"): d_versus}


def default_size(e):
    """(lebar, tinggi) bawaan 0-1 terhadap area papan, dipakai tata letak otomatis."""
    k = e.get("kind")
    fn = SIZE.get((e.get("type"), k))
    if fn is not None:
        return fn(e)
    n = len(e.get("labels") or e.get("items") or [])
    if e["type"] == "chart":
        h = {"hbar": min(0.66, 0.085 * max(n, 1) + 0.16), "pie": 0.46, "donut": 0.46, "gauge": 0.34,
             "histogram": 0.44}.get(k, 0.46)
    else:
        h = {"cycle": 0.52, "mindmap": 0.54, "venn": 0.44, "pyramid": 0.42, "funnel": 0.42, "stat": 0.26,
             "versus": 0.50, "tree": 0.50, "timeline": min(0.70, 0.105 * max(n, 1) + 0.06)}.get(k, 0.44)
    return 0.92, h


def part_labels(it):
    """Teks bagian yang bisa disorot (highlight target): kategori grafik / butir diagram. Urutan sama dengan slots."""
    fn = PARTS.get((it["type"], it.get("kind")))
    if fn is not None:
        return fn(it)
    if it["type"] == "chart":
        return list(it.get("labels") or []) if it["kind"] not in ("scatter", "gauge") else []
    k = it["kind"]
    if k == "tree":
        return [it["root"]] + [d["text"] for d in it["items"]] + [c for d in it["items"] for c in d["children"]]
    if k == "stat":
        return [d["label"] or d["value"] for d in it["items"]]
    if k == "timeline":
        return [d["text"] for d in it["items"]]
    return [d["text"] for d in it["items"]]


def slot_rect(it, th, W, idx):
    """Kotak (relatif ke kotak elemen) bagian ke-idx untuk sorotan; None bila tidak tersedia."""
    try:
        rect = it["rect"]
        cv = Cv(it, th, W, rect[2] - rect[0], rect[3] - rect[1])
        g = cv.geo(GEO[(it["type"], it["kind"])])
        if it["type"] == "chart":
            k = it["kind"]
            x0, y0, x1, y1 = g["plot"]
            if k in ("bar", "line", "area", "histogram") and 0 <= idx < g["n"]:
                return (x0 + g["slot"] * idx, y0, x0 + g["slot"] * (idx + 1), y1)
            if k == "hbar" and 0 <= idx < g["n"]:
                return (0.0, y0 + g["rowh"] * idx, x1 + 0.1 * W, y0 + g["rowh"] * (idx + 1))
            return None
        sl = g.get("slots") or []
        if 0 <= idx < len(sl):
            return tuple(sl[idx])
    except Exception:       # noqa: BLE001
        return None
    return None


def draw(it, p, th, W, w, h, o, layers):
    """Gambar chart/diagram pada progres p (0-1). layers = (isian, garis, teks) RGBA supersampled; kembalikan versi akhirnya."""
    cv = Cv(it, th, W, w, h, layers, o)
    fn = DRAW.get((it["type"], it.get("kind")))
    if fn is not None:
        try:
            _caption(cv, p)
            fn(cv, p)
        except Exception as exc:         # noqa: BLE001  gagal menggambar -> sprite kosong, render tidak berhenti
            if not it.get("_warned"):
                it["_warned"] = True
                print("[board_charts] %s/%s gagal digambar: %r" % (it["type"], it.get("kind"), exc), flush=True)
    return cv.fl, cv.ln, cv.tx


# Jenis tambahan (fungsi, morph, bentuk berubah, garis bilangan, geometri, flowchart) dipasang paling akhir
# supaya semua nama di atas sudah ada saat board_math mengimpor modul ini. board_math memanggil register() sendiri.
from . import board_math as _board_math      # noqa: E402,F401