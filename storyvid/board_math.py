"""Objek papan 2D tambahan (dipasang ke board_charts lewat register()): fungsi matematika, morphing, geometri, garis bilangan, flowchart.

GRAFIK  {"type": "chart", "kind": "...", ...}
  function   grafik fungsi (numpy): funcs ["x^2 - 4", {"expr": "sin(x)", "label": "sinus"}] maks 3, xmin/xmax (bawaan -5..5),
             ymin/ymax (opsional; bila kosong dihitung otomatis), marks [{"x": 2, "label": "titik"}] (y dihitung dari fungsi pertama)
             Ditulis bebas: ^ pangkat, 2x, pi, sin cos tan sqrt abs exp ln (alami) log (basis 10), f(x)= di depan boleh.
  morph      satu grafik berubah ke grafik lain: from + to (daftar angka / {label: nilai}), labels, from_name, to_name,
             style: line (bawaan) | bar. Jumlah titik kedua grafik boleh beda (di-resample sama banyak).

DIAGRAM  {"type": "diagram", "kind": "...", ...}
  shapemorph bentuk berubah: items ["kotak", "lingkaran", "bintang"] atau [{"shape": "heart", "text": "Cinta"}, {"points": [[x, y], ...]}] (2-5)
             bentuk: kotak, persegi_panjang, lingkaran, elips, segitiga, belah_ketupat, segilima, segienam, bintang, hati, plus, panah
  numberline garis bilangan: min, max, step, points [3, {"value": -2, "label": "A"}], ranges [{"from": 1, "to": 4, "open_from": true}]
             (from/to kosong = tak hingga), jumps [{"from": 0, "to": 3, "label": "+3"}]
  geometry   bangun & sudut: figure angle (angle: derajat) | triangle (angles [60, 60, 60], names, sides) |
             rectangle / square (width, height, unit) | circle (radius, diameter: true, sector: derajat) | polygon (n: 3-8)
  flowchart  alur: nodes [{"id": "a", "text": "Mulai", "shape": "start|end|process|decision|io"}] (maks 8) atau items teks urut,
             edges [{"from": "a", "to": "b", "label": "Ya"}] (konektor melengkung; kosong = berurutan)
"""
import ast
import math
import os
import re

from . import board_charts as BC
from . import morph
from .board_charts import (SEQ, _caption, _dec, _ease, _f, _fmt, _grow, _hi, _legend, _list, _nice, _pairs, _t, _vaxes,
                           _vlabel, _cat_labels, g_line)
from .scene2d import partial_path

try:
    if os.environ.get("STORYVID_CV", "1") == "0":
        raise ImportError("dimatikan lewat STORYVID_CV=0")
    import numpy as np
except Exception:          # noqa: BLE001  numpy tidak ada -> hitung dengan math (lebih lambat, hasil sama)
    np = None

SS = BC.SS


def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def _pick(el, *keys):
    for k in keys:
        if el.get(k) not in (None, "", [], {}):
            return el.get(k)
    return None


def _mixc(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _text_pill(cv, s, x, y, size, col, a):
    """Teks kecil dengan alas warna latar (agar terbaca di atas garis)."""
    if a <= 0.01 or not s:
        return
    tw = cv.tw(s, size)
    pad = size * 0.28
    cv.rrect((x - tw / 2 - pad, y - size * 0.62, x + tw / 2 + pad, y + size * 0.62), fill=cv.th["bg"], r=size * 0.4, a=0.92 * a)
    cv.text(s, x, y, size, col, a=a)


# ================================================================ mesin ekspresi fungsi (aman: hanya x, konstanta, fungsi putih)
_FUNCS = ("sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh", "sqrt", "abs", "exp", "log", "ln",
          "log10", "log2", "floor", "ceil")
_NP_NAMES = {"sin": "sin", "cos": "cos", "tan": "tan", "asin": "arcsin", "acos": "arccos", "atan": "arctan", "sinh": "sinh",
             "cosh": "cosh", "tanh": "tanh", "sqrt": "sqrt", "abs": "abs", "exp": "exp", "log": "log10", "ln": "log",
             "log10": "log10", "log2": "log2", "floor": "floor", "ceil": "ceil"}
_PY_FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
             "sinh": math.sinh, "cosh": math.cosh, "tanh": math.tanh, "sqrt": math.sqrt, "abs": abs, "exp": math.exp,
             "log": math.log10, "ln": math.log, "log10": math.log10, "log2": math.log2, "floor": math.floor, "ceil": math.ceil}
_CONSTS = {"pi": math.pi, "e": math.e}
_LEAD = re.compile(r"^\s*(?:y|f|g|h)\s*(?:\(\s*x\s*\))?\s*=\s*", re.I)
_IMPL = re.compile(r"(?<=[\d)])\s*(?=(?:x|pi|" + "|".join(_FUNCS) + r")\b|\()")


def _prep(expr):
    s = str(expr or "").strip()[:80]
    s = _LEAD.sub("", s)
    for a, b in (("^", "**"), ("×", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("²", "**2"), ("³", "**3"), ("π", "pi"), (",", ".")):
        s = s.replace(a, b)
    s = _IMPL.sub("*", s)
    s = re.sub(r"(?<=\bx)\s*(?=\()", "*", s)
    s = re.sub(r"(?<=\bpi)\s*(?=\()", "*", s)
    return s


def _check(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)):
        _check(node.left)
        _check(node.right)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        _check(node.operand)
    elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool) \
            and abs(node.value) <= 1e6:
        pass
    elif isinstance(node, ast.Name) and (node.id == "x" or node.id in _CONSTS):
        pass
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS \
            and not node.keywords and len(node.args) == 1:
        _check(node.args[0])
    else:
        raise ValueError("ekspresi tidak diizinkan")


def compile_fn(expr):
    """'x^2 - 4' -> f(xs) yang mengembalikan daftar nilai (nan bila tak terdefinisi). ValueError bila ekspresi tidak sah."""
    s = _prep(expr)
    if not s:
        raise ValueError("kosong")
    tree = ast.parse(s, mode="eval")
    _check(tree.body)
    code = compile(tree, "<fungsi>", "eval")
    if np is not None:
        env = {k: getattr(np, v) for k, v in _NP_NAMES.items()}
        env.update(_CONSTS)

        def f(xs):
            with np.errstate(all="ignore"):
                x = np.asarray(xs, dtype=np.float64)
                r = eval(code, {"__builtins__": {}}, dict(env, x=x))     # noqa: S307  AST sudah divalidasi (daftar putih)
                r = np.broadcast_to(np.asarray(r, dtype=np.float64), x.shape)
                return np.where(np.isfinite(r), r, np.nan).tolist()
        return f
    env = dict(_PY_FUNCS)
    env.update(_CONSTS)

    def g(xs):
        out = []
        for xv in xs:
            try:
                r = eval(code, {"__builtins__": {}}, dict(env, x=xv))   # noqa: S307
                r = math.nan if isinstance(r, complex) else float(r)
                out.append(r if math.isfinite(r) else math.nan)
            except (ValueError, ZeroDivisionError, OverflowError, TypeError):
                out.append(math.nan)
        return out
    return g


# ================================================================ NORMALISASI
def _norm_function(el, e):
    raw = _pick(el, "funcs", "functions", "fungsi", "func", "fn", "expr", "formula", "rumus", "f")
    if raw is None:
        return False
    fs = []
    for r in (raw if isinstance(raw, (list, tuple)) else [raw])[:3]:
        if isinstance(r, dict):
            expr = _pick(r, "expr", "f", "fungsi", "formula", "rumus", "y")
            lab, colr = _t(r.get("label") or r.get("name") or r.get("nama"), 28), str(r.get("color") or "").lower()
        else:
            expr, lab, colr = r, "", ""
        expr = _t(expr, 60)
        try:
            compile_fn(expr)
        except Exception:      # noqa: BLE001  ekspresi tak sah dilewati
            continue
        fs.append({"expr": expr, "label": lab, "color": colr if colr in BC._B().COLORS else ""})
    if not fs:
        return False
    xmin, xmax = _f(el.get("xmin")), _f(el.get("xmax"))
    xr = _pick(el, "x_range", "xrange", "domain")
    if isinstance(xr, (list, tuple)) and len(xr) >= 2:
        xmin, xmax = _f(xr[0]), _f(xr[1])
    xmin = -5.0 if xmin is None else _clamp(xmin, -1e4, 1e4)
    xmax = 5.0 if xmax is None else _clamp(xmax, -1e4, 1e4)
    if xmax <= xmin:
        xmin, xmax = -5.0, 5.0
    ymin, ymax = _f(el.get("ymin")), _f(el.get("ymax"))
    yr = _pick(el, "y_range", "yrange")
    if isinstance(yr, (list, tuple)) and len(yr) >= 2:
        ymin, ymax = _f(yr[0]), _f(yr[1])
    if ymin is None or ymax is None or ymax <= ymin:
        ymin = ymax = None
    marks = []
    for m in _list(el.get("marks") or el.get("titik") or el.get("points"))[:4]:
        if isinstance(m, dict):
            mx, my, ml = _f(m.get("x")), _f(m.get("y")), _t(m.get("label") or m.get("text"), 16)
        elif isinstance(m, (list, tuple)) and m:
            mx, my, ml = _f(m[0]), (_f(m[1]) if len(m) > 1 else None), ""
        else:
            continue
        if mx is not None:
            marks.append({"x": mx, "y": my, "label": ml})
    e.update(funcs=fs, xmin=xmin, xmax=xmax, ymin=ymin, ymax=ymax, marks=marks, labels=[], series=[])
    return True


def _ser(raw):
    """Deret grafik -> (labels | None, values); None bila tak layak."""
    if raw is None:
        return None
    pr = _pairs(raw)
    if pr and pr[1]:
        return pr
    if isinstance(raw, (list, tuple)):
        v = [x for x in (_f(x) for x in raw) if x is not None]
        if v:
            return None, v
    return None


def _norm_morph_chart(el, e):
    A = _ser(_pick(el, "from", "dari", "before", "sebelum", "awal"))
    B = _ser(_pick(el, "to", "ke", "after", "sesudah", "akhir"))
    if not A or not B:
        if _pick(el, "items", "shapes", "bentuk"):         # AI menulis morph bentuk dengan type chart
            e["type"], e["kind"] = "diagram", "shapemorph"
            return _norm_shapemorph(el, e)
        return False
    style = "bar" if str(el.get("style") or "").strip().lower() in ("bar", "batang", "kolom", "column") else "line"
    need = 1 if style == "bar" else 2
    if len(A[1]) < need or len(B[1]) < need:
        return False
    labs = [_t(x, 18) for x in _list(_pick(el, "labels", "categories", "kategori"))] or list(B[0] or A[0] or [])
    n = min(8, len(labs) if labs else max(len(A[1]), len(B[1])))
    labs = [(labs[i] if i < len(labs) else str(i + 1)) for i in range(n)]
    fn, tn = _t(_pick(el, "from_name", "dari_nama", "before_name"), 16) or "Sebelum", _t(_pick(el, "to_name", "ke_nama", "after_name"), 16) or "Sesudah"
    e.update(labels=labs, style=style, **{"from": list(A[1]), "to": list(B[1])}, from_name=fn, to_name=tn,
             series=[{"name": fn, "values": list(A[1]), "color": ""}, {"name": tn, "values": list(B[1]), "color": ""}])
    return True


def _shape_item(x):
    """Butir morph bentuk -> dict {text, shape, pts, ...} atau None."""
    pts, shape, text = None, None, ""
    if isinstance(x, dict):
        raw = _pick(x, "pts", "points", "titik", "path")
        if isinstance(raw, (list, tuple)) and len(raw) >= 3 and all(isinstance(q, (list, tuple)) and len(q) >= 2 for q in raw[:3]):
            try:
                pts = morph.fit_points([(float(q[0]), float(q[1])) for q in raw[:200]])
            except (TypeError, ValueError):
                pts = None
        shape = morph.shape_name(_pick(x, "shape", "bentuk", "type", "name"))
        text = _t(_pick(x, "text", "label", "judul", "title") or "", 24)
        if not (pts or shape):
            shape = morph.shape_name(text)
    else:
        text = _t(x, 24)
        shape = morph.shape_name(text)
    if not (pts or shape):
        return None
    if not text and shape:
        text = shape.replace("_", " ").capitalize()
    return {"text": text, "shape": shape if not pts else None, "pts": [list(q) for q in pts] if pts else None,
            "label": "", "value": "", "children": [], "points": []}


def _norm_shapemorph(el, e):
    it = [d for d in (_shape_item(x) for x in _list(_pick(el, "items", "shapes", "bentuk"))[:5]) if d]
    if len(it) < 2:
        return False
    e["items"] = it
    return True


def _norm_numline(el, e):
    def vals(lst, keys):
        out = []
        for r in _list(lst):
            for k in keys:
                if isinstance(r, dict) and r.get(k) is not None:
                    out.append(_f(r.get(k)))
            if not isinstance(r, dict):
                out.append(_f(r))
        return [v for v in out if v is not None]
    pts = []
    for r in _list(el.get("points") or el.get("titik") or el.get("values"))[:6]:
        if isinstance(r, dict):
            v, lab, col = _f(r.get("value", r.get("nilai", r.get("x")))), _t(r.get("label") or r.get("text"), 10), str(r.get("color") or "").lower()
        else:
            v, lab, col = _f(r), "", ""
        if v is not None:
            pts.append({"value": v, "label": lab, "color": col if col in BC._B().COLORS else ""})
    rngs = []
    for r in _list(el.get("ranges") or el.get("interval") or el.get("selang"))[:3]:
        if not isinstance(r, dict):
            continue
        a, b = _f(_pick(r, "from", "dari", "start", "a")), _f(_pick(r, "to", "ke", "end", "b"))
        if a is None and b is None:
            continue
        col = str(r.get("color") or "").lower()
        rngs.append({"from": a, "to": b, "label": _t(r.get("label") or r.get("text"), 14), "color": col if col in BC._B().COLORS else "",
                     "open_from": bool(r.get("open_from", r.get("buka_dari", False))), "open_to": bool(r.get("open_to", r.get("buka_ke", False)))})
    jumps = []
    for r in _list(el.get("jumps") or el.get("lompatan"))[:4]:
        if isinstance(r, dict) and _f(r.get("from")) is not None and _f(r.get("to")) is not None:
            jumps.append({"from": _f(r.get("from")), "to": _f(r.get("to")), "label": _t(r.get("label") or r.get("text"), 10)})
    if not (pts or rngs or jumps) and _f(el.get("min")) is None:
        return False
    known = [p["value"] for p in pts] + [v for r in rngs for v in (r["from"], r["to"]) if v is not None] + \
            [v for j in jumps for v in (j["from"], j["to"])]
    lo, hi = _f(el.get("min")), _f(el.get("max"))
    if lo is None:
        lo = (min(known + [0.0]) - 1.0) if known else 0.0
    if hi is None:
        hi = (max(known + [0.0]) + 1.0) if known else 10.0
    if hi <= lo:
        hi = lo + 10.0
    lo, hi = _clamp(lo, -1e6, 1e6), _clamp(hi, -1e6, 1e6)
    step = _f(el.get("step"))
    if not step or step <= 0 or (hi - lo) / step > 24:
        step = _nice(lo, hi, 8)[2][1] - _nice(lo, hi, 8)[2][0] if len(_nice(lo, hi, 8)[2]) > 1 else 1.0
    e.update(min=lo, max=hi, step=float(step), points=pts, ranges=rngs, jumps=jumps, labels=[], series=[])
    return True


_FIG_ALIAS = {"sudut": "angle", "angle": "angle", "segitiga": "triangle", "triangle": "triangle", "persegi_panjang": "rectangle",
              "rectangle": "rectangle", "persegi": "square", "square": "square", "lingkaran": "circle", "circle": "circle",
              "poligon": "polygon", "polygon": "polygon", "segi_banyak": "polygon"}


def _norm_geometry(el, e):
    fig = str(_pick(el, "figure", "bentuk", "shape", "bangun") or "").strip().lower().replace(" ", "_")
    fig = _FIG_ALIAS.get(fig, fig)
    if not fig:
        fig = "angle" if (_f(el.get("angle")) is not None and not el.get("angles")) else "triangle"
    names = [_t(x, 3) for x in _list(el.get("names") or el.get("titik"))]
    if fig == "angle":
        a = _f(_pick(el, "angle", "sudut", "derajat"))
        a = 60.0 if a is None else _clamp(a, 1.0, 359.0)
        e.update(figure="angle", angle=a, label=_t(el.get("label"), 8), names=(names + ["A", "O", "B"])[:3] if len(names) < 3 else names[:3])
    elif fig == "triangle":
        angs = [x for x in (_f(v) for v in _list(el.get("angles") or el.get("sudut"))[:3]) if x is not None]
        if len(angs) == 2:
            angs.append(180.0 - sum(angs))
        if len(angs) != 3 or min(angs) < 1 or abs(sum(angs) - 180.0) > 1.0:
            angs = [60.0, 60.0, 60.0]
        sides = [_t(x, 8) for x in _list(el.get("sides") or el.get("sisi"))][:3]
        e.update(figure="triangle", angles=angs, names=(names + ["A", "B", "C"])[:3] if len(names) < 3 else names[:3],
                 sides=sides + [""] * (3 - len(sides)))
    elif fig in ("rectangle", "square"):
        w_, h_ = _t(_pick(el, "width", "lebar", "panjang", "sisi", "side"), 12), _t(_pick(el, "height", "tinggi"), 12)
        if fig == "square" or not h_:
            h_ = w_ if fig == "square" else h_
        e.update(figure=fig, width=w_, height=h_ or w_, formula=el.get("formula") is not False)
    elif fig == "circle":
        sec = _f(el.get("sector"))
        e.update(figure="circle", radius=_t(_pick(el, "radius", "jari", "r"), 12), diameter=bool(el.get("diameter", False)),
                 sector=_clamp(sec, 5, 355) if sec else None, label=_t(el.get("label"), 8))
    elif fig == "polygon":
        n = _f(_pick(el, "n", "jumlah_sisi", "sisi", "sides"))
        e.update(figure="polygon", n=int(_clamp(n if n else 5, 3, 8)))
    else:
        return False
    e["labels"], e["series"] = [], []
    return True


_NODE_SHAPES = {"start": "start", "mulai": "start", "end": "end", "selesai": "end", "akhir": "end", "terminator": "start",
                "process": "process", "proses": "process", "decision": "decision", "keputusan": "decision", "cabang": "decision",
                "if": "decision", "io": "io", "input": "io", "output": "io", "data": "io"}


def _shape_of(raw, text):
    k = _NODE_SHAPES.get(str(raw or "").strip().lower())
    if k:
        return k
    low = text.lower()
    if re.match(r"^(mulai|start)\b", low):
        return "start"
    if re.match(r"^(selesai|end|akhir|stop|berhenti)\b", low):
        return "end"
    if "?" in text or re.match(r"^(apakah|jika|if)\b", low):
        return "decision"
    if re.match(r"^(input|baca|masukkan|tampilkan|cetak|output)\b", low):
        return "io"
    return "process"


def _norm_flow(el, e):
    raw = _list(_pick(el, "nodes", "items", "steps", "langkah", "tahap"))
    nodes, seen = [], set()
    for i, x in enumerate(raw[:8]):
        if isinstance(x, dict):
            text = _t(_pick(x, "text", "label", "name", "nama", "title"), 30)
            nid, shp = _t(x.get("id"), 20), _shape_of(_pick(x, "shape", "type", "jenis"), text)
        else:
            text, nid, shp = _t(x, 30), "", _shape_of(None, _t(x, 30))
        if not text:
            continue
        nid = nid if nid and nid not in seen else "n%d" % (len(nodes) + 1)
        seen.add(nid)
        nodes.append({"id": nid, "text": text, "shape": shp, "label": "", "value": "", "children": [], "points": []})
    if len(nodes) < 2:
        return False

    def ref(v):
        if v is None:
            return None
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(v) - 1 if 1 <= int(v) <= len(nodes) else None
        s = str(v).strip().lower()
        for i, n in enumerate(nodes):
            if s == n["id"].lower():
                return i
        for i, n in enumerate(nodes):
            if s == n["text"].lower():
                return i
        for i, n in enumerate(nodes):
            if s and s in n["text"].lower():
                return i
        return None
    edges, have = [], set()
    for x in _list(_pick(el, "edges", "links", "konektor", "hubungan", "panah"))[:14]:
        a = b = lab = None
        if isinstance(x, dict):
            a, b, lab = _pick(x, "from", "dari", "source"), _pick(x, "to", "ke", "target"), x.get("label") or x.get("text")
        elif isinstance(x, str):
            m = re.match(r"^\s*(.+?)\s*(?:-->|->|→|=>)\s*(.+?)\s*(?::\s*(.+))?$", x)
            if m:
                a, b, lab = m.groups()
        ia, ib = ref(a), ref(b)
        if ia is None or ib is None or ia == ib or (ia, ib) in have:
            continue
        have.add((ia, ib))
        edges.append({"from": nodes[ia]["id"], "to": nodes[ib]["id"], "label": _t(lab, 10)})
    if not edges:
        for i in range(len(nodes) - 1):
            if nodes[i]["shape"] != "end":
                edges.append({"from": nodes[i]["id"], "to": nodes[i + 1]["id"], "label": ""})
    e.update(nodes=nodes, edges=edges, labels=[], series=[])
    return True


NORM = {("chart", "function"): _norm_function, ("chart", "morph"): _norm_morph_chart, ("diagram", "shapemorph"): _norm_shapemorph,
        ("diagram", "numberline"): _norm_numline, ("diagram", "geometry"): _norm_geometry, ("diagram", "flowchart"): _norm_flow}


# ================================================================ GRAFIK: fungsi
def _hit(inside, outside, y0, y1):
    yt = y0 if outside[1] < y0 else y1
    t = (yt - inside[1]) / ((outside[1] - inside[1]) or 1e-9)
    return (inside[0] + (outside[0] - inside[0]) * t, yt)


def _clip_y(pts, y0, y1):
    """Potong garis patah pada pita y0..y1 (titik di luar dipotong tepat di batas)."""
    out, cur = [], []
    for a, b in zip(pts, pts[1:]):
        ia, ib = y0 <= a[1] <= y1, y0 <= b[1] <= y1
        if ia and not cur:
            cur = [a]
        if ia and ib:
            cur.append(b)
        elif ia:
            cur.append(_hit(a, b, y0, y1))
            out.append(cur)
            cur = []
        elif ib:
            cur = [_hit(b, a, y0, y1), b]
    if len(cur) >= 2:
        out.append(cur)
    return out


def g_function(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    xmin, xmax = it["xmin"], it["xmax"]
    N = 260
    xs = [xmin + (xmax - xmin) * i / (N - 1) for i in range(N)]
    curves = []
    for f in it["funcs"]:
        try:
            curves.append(compile_fn(f["expr"])(xs))
        except Exception:      # noqa: BLE001
            curves.append([math.nan] * N)
    if it.get("ymin") is not None and it.get("ymax") is not None:
        ylo, yhi = it["ymin"], it["ymax"]
        yt = [t for t in _nice(ylo, yhi, 4)[2] if ylo - 1e-9 <= t <= yhi + 1e-9]
    else:
        vals = sorted(v for ys in curves for v in ys if v == v)
        if len(vals) >= 8:
            lo, hi = vals[int(0.03 * (len(vals) - 1))], vals[int(0.97 * (len(vals) - 1))]
        elif vals:
            lo, hi = vals[0], vals[-1]
        else:
            lo, hi = -5.0, 5.0
        if hi - lo < 1e-9:
            lo, hi = lo - 1.0, hi + 1.0
        pad = 0.08 * (hi - lo)
        ylo, yhi, yt = _nice(lo - pad, hi + pad, 4)
    xt = [t for t in _nice(xmin, xmax, 6)[2] if xmin - 1e-9 <= t <= xmax + 1e-9] or [xmin, xmax]
    yt = yt if len(yt) >= 2 else [ylo, yhi]
    ts = max(10.0, min(0.028 * W, h * 0.07))
    ystr, xstr = [_fmt(t, "") for t in yt], [_fmt(t, "") for t in xt]
    lm = max(cv.tw(s, ts) for s in ystr) + 0.02 * W
    rm = max(0.03 * W, cv.tw(xstr[-1], ts) / 2.0 + 0.01 * W)
    leg_h = 0.05 * W
    top = cv.cap_h + leg_h + (0.04 * W if it.get("y_label") else 0.0) + 0.012 * W
    bh = ts * 1.3 + 0.016 * W + (0.042 * W if it.get("x_label") else 0.0)
    x0, y0, x1, y1 = lm, top, w - rm, max(top + 0.2 * h, h - bh)
    return dict(plot=(x0, y0, x1, y1), ts=ts, xt=xt, yt=yt, xstr=xstr, ystr=ystr, curves=curves, xs=xs, xr=(xmin, xmax),
                yr=(ylo, yhi), leg_h=leg_h, xv=lambda v: x0 + (v - xmin) / (xmax - xmin) * (x1 - x0),
                yv=lambda v: y1 - (v - ylo) / (yhi - ylo) * (y1 - y0))


def _curve_segments(g, ys, xq):
    """Segmen garis (piksel) fungsi sampai x = xq; putus di nan dan lonjakan (asimtot), dipotong ke bidang plot."""
    x0, y0, x1, y1 = g["plot"]
    jump = 0.8 * (y1 - y0)
    raw, cur, prev = [], [], None
    xs = g["xs"]
    for i, y in enumerate(ys):
        x = xs[i]
        if y != y:
            if len(cur) >= 2:
                raw.append(cur)
            cur, prev = [], None
            if x > xq:
                break
            continue
        pt = (g["xv"](x), g["yv"](y))
        if x > xq:
            if prev is not None:
                t = (xq - xs[i - 1]) / (x - xs[i - 1])
                cur.append((g["xv"](xq), prev[1] + (pt[1] - prev[1]) * t))
            break
        if prev is not None and abs(pt[1] - prev[1]) > jump:
            if len(cur) >= 2:
                raw.append(cur)
            cur = []
        cur.append(pt)
        prev = pt
    if len(cur) >= 2:
        raw.append(cur)
    segs = []
    for s in raw:
        segs += _clip_y(s, y0, y1)
    return segs


def d_function(cv, p):
    it, g = cv.it, cv.geo(g_function)
    W = cv.W
    x0, y0, x1, y1 = g["plot"]
    ink = cv.ink
    ts = g["ts"]
    pa = _grow(p, 0.0, 0.2)
    if pa > 0:
        for tk, s in zip(g["yt"], g["ystr"]):
            y = g["yv"](tk)
            cv.line([(x0, y), (x0 + (x1 - x0) * pa, y)], ink, width=cv.lw * 0.28, a=0.18)
            cv.text(s, x0 - 0.009 * W, y, ts, ink, a=pa, anchor="rm")
        for tk, s in zip(g["xt"], g["xstr"]):
            x = g["xv"](tk)
            cv.line([(x, y1), (x, y1 - (y1 - y0) * pa)], ink, width=cv.lw * 0.28, a=0.18)
            cv.text(s, x, y1 + 0.012 * W + ts * 0.6, ts, ink, a=pa)
        (xlo, xhi), (ylo, yhi) = g["xr"], g["yr"]
        if ylo <= 0 <= yhi:
            ay = g["yv"](0.0)
            cv.line([(x0, ay), (x0 + (x1 - x0) * pa, ay)], ink, width=cv.lw * 0.6, a=0.85)
        if xlo <= 0 <= xhi:
            ax = g["xv"](0.0)
            cv.line([(ax, y1), (ax, y1 - (y1 - y0) * pa)], ink, width=cv.lw * 0.6, a=0.85)
        cv.line([(x0, y0), (x0, y1), (x1, y1)], ink, width=cv.lw * 0.4, a=0.45)
        if it.get("y_label"):
            cv.text(it["y_label"], x0 - 0.006 * W, y0 - ts * 1.1, ts * 0.95, ink, a=pa * 0.85, anchor="lm")
        if it.get("x_label"):
            cv.text(it["x_label"], (x0 + x1) / 2.0, cv.h - 0.018 * W, ts * 0.95, ink, a=pa * 0.85)
    fs = it["funcs"]
    cols = [cv.col(f["color"] or (it.get("color") if len(fs) == 1 else None) or SEQ[i % len(SEQ)]) for i, f in enumerate(fs)]
    la = _grow(p, 0.05, 0.22)
    if la > 0:                                               # legenda di atas bidang plot
        sz = 0.032 * W
        labs = [f["label"] or "y = " + f["expr"] for f in fs]
        sw = 0.022 * W
        tot = sum(sw + 0.010 * W + cv.tw(s, sz) for s in labs) + 0.03 * W * (len(labs) - 1)
        k = min(1.0, cv.w * 0.96 / max(tot, 1.0))
        sz, sw, tot = sz * k, sw * k, tot * k
        x, y = (cv.w - tot) / 2.0, cv.cap_h + g["leg_h"] / 2.0
        for c, s in zip(cols, labs):
            cv.rrect((x, y - sw / 2, x + sw, y + sw / 2), fill=c, r=sw * 0.25, a=la)
            cv.text(s, x + sw + 0.010 * W * k, y, sz, ink, a=la, anchor="lm")
            x += sw + 0.010 * W * k + cv.tw(s, sz) + 0.03 * W * k
    for i, ys in enumerate(g["curves"]):
        st = 0.16 + 0.16 * i
        q = _ease(_grow(p, st, min(0.92, st + 0.55)))
        if q <= 0:
            continue
        xq = g["xr"][0] + (g["xr"][1] - g["xr"][0]) * q
        for seg in _curve_segments(g, ys, xq):
            cv.line(seg, cols[i], width=cv.lw * 1.35)
    ma = _grow(p, 0.80, 0.95)
    if ma > 0 and it.get("marks"):
        for m in it["marks"]:
            y = m.get("y")
            if y is None:
                try:
                    y = compile_fn(fs[0]["expr"])([m["x"]])[0]
                except Exception:      # noqa: BLE001
                    y = math.nan
            if y is None or y != y or not (g["yr"][0] <= y <= g["yr"][1]) or not (g["xr"][0] <= m["x"] <= g["xr"][1]):
                continue
            px, py = g["xv"](m["x"]), g["yv"](y)
            cv.dash((px, py), (px, y1), ink, width=cv.lw * 0.4, a=0.55 * ma)
            cv.dash((px, py), (x0, py), ink, width=cv.lw * 0.4, a=0.55 * ma)
            cv.circle(px, py, 0.0135 * W * (0.6 + 0.4 * ma), fill=cv.th["accent"], outline=cv.th["bg"], a=ma, lw=cv.lw * 0.5)
            lab = m.get("label") or "(%s; %s)" % (_fmt(m["x"], ""), _fmt(y, "", 2))
            cv.text(lab, min(max(px, x0 + 0.05 * W), x1 - 0.05 * W), py - 0.03 * W, ts, cv.th["accent"], a=ma, title=True)


# ================================================================ GRAFIK: morph (satu grafik berubah ke grafik lain)
def d_morph_chart(cv, p):
    it, g = cv.it, cv.geo(g_line)
    _vaxes(cv, g, p)
    _cat_labels(cv, g, p)
    _legend(cv, p)
    x0, y0, x1, y1 = g["plot"]
    n, slot = g["n"], g["slot"]
    fv, tv = it["from"], it["to"]
    a, b = cv.memo("rs", lambda: (morph.resample_series([i / max(1, len(fv) - 1) for i in range(len(fv))], fv, n),
                                  morph.resample_series([i / max(1, len(tv) - 1) for i in range(len(tv))], tv, n)))
    t1 = _ease(_grow(p, 0.10, 0.40))
    u = _ease(_grow(p, 0.48, 0.88))
    c0, c1 = cv.col(SEQ[0]), cv.col(SEQ[1])
    col = _mixc(c0, c1, u)
    cur = [a[i] + (b[i] - a[i]) * u for i in range(n)]
    dec = max([_dec(v) for v in fv + tv] or [0])
    yb = g["yv"](g["base"])
    ts = g["ts"]
    if it.get("style") == "bar":
        bw = slot * 0.58
        for i, v in enumerate(cur):
            xc = x0 + slot * (i + 0.5)
            yt = yb + (g["yv"](v) - yb) * t1
            top, bot = min(yt, yb), max(yt, yb)
            cv.rrect((xc - bw / 2, top, xc + bw / 2, max(bot, top + 1)), fill=col, r=min(bw * 0.16, 0.012 * cv.W), a=0.96)
            la = _grow(p, 0.22, 0.40)
            if la > 0:
                _vlabel(cv, _fmt(v * t1, it["unit"], dec), xc, (top - 0.006 * cv.W) if v >= 0 else (bot + 0.006 * cv.W),
                        slot * 0.95, la, ts, up=v >= 0, fit=_fmt(v, it["unit"], dec))
        return
    if u > 0:                                              # jejak grafik awal (hantu) selama berubah
        ghost = [(x0 + slot * (i + 0.5), g["yv"](a[i])) for i in range(n)]
        cv.line(ghost, c0, width=cv.lw * 0.9, a=0.28 * min(1.0, u * 4))
    pts = [(x0 + slot * (i + 0.5), g["yv"](cur[i])) for i in range(n)]
    seg, _tot = partial_path(pts, t1)
    if u > 0:
        seg = pts
    if len(seg) >= 2:
        cv.line(seg, col, width=cv.lw * 1.35)
    for i, (px, py) in enumerate(pts):
        if u > 0 or (i / max(1, n - 1)) <= t1 + 1e-9:
            cv.circle(px, py, 0.0125 * cv.W, fill=col, outline=cv.th["bg"], lw=cv.lw * 0.6)
            la = _grow(p, 0.22 + 0.15 * i / max(1, n), 0.40 + 0.15 * i / max(1, n))
            if la > 0:
                _vlabel(cv, _fmt(cur[i], it["unit"], dec), px, py - 0.020 * cv.W, slot * 1.5, la, ts, fit=_fmt(cur[i], it["unit"], dec))


# ================================================================ DIAGRAM: morph bentuk
def g_shapemorph(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    lab_h = 0.075 * W
    S = min(w * 0.62, (h - cv.cap_h - lab_h) * 0.92)
    cx, cy = w / 2.0, cv.cap_h + (h - cv.cap_h - lab_h) / 2.0
    cs = []
    for d in it["items"]:
        cs.append(d["pts"] if d.get("pts") else morph.shape_points(d["shape"]))
    m = morph.Morpher(cs)
    return dict(m=m, S=S, cx=cx, cy=cy, lab_y=h - lab_h / 2.0 - 0.004 * W, slots=[(cx - S / 2, cy - S / 2, cx + S / 2, cy + S / 2)])


def d_shapemorph(cv, p):
    it, g = cv.it, cv.geo(g_shapemorph)
    n = len(it["items"])
    m, S, cx, cy = g["m"], g["S"], g["cx"], g["cy"]

    def px(pts):
        return [(cx + x * S / 2.0 * 0.92, cy + y * S / 2.0 * 0.92) for x, y in pts]
    raw = (n - 1) * _grow(p, 0.26, 0.96)
    i = min(int(raw), n - 2)
    f = _clamp((raw - i - 0.22) / 0.56)                   # tahan di tiap bentuk, lalu berubah
    pos = i + f
    pts = px(m.at(pos))
    c0, c1 = cv.col(SEQ[i % len(SEQ)]), cv.col(SEQ[(i + 1) % len(SEQ)])
    k = morph.ease_io(f)
    col = _mixc(c0, c1, k)
    a0 = _ease(_grow(p, 0.0, 0.26))
    if p < 0.26:                                           # bentuk pertama digambar garisnya, lalu terisi
        seg, _t_ = partial_path(pts, _grow(p, 0.0, 0.16), closed=True)
        if len(seg) >= 2:
            cv.line(seg, col, width=cv.lw * 1.3)
        fa = _grow(p, 0.12, 0.26)
        if fa > 0:
            cv.poly(pts, cv.fillc(col), a=fa, outline=col)
    else:
        cv.poly(pts, cv.fillc(col), a=1.0, outline=col, lw=cv.lw * 1.3)
    la = a0
    items = it["items"]
    for j, alpha in ((i, 1.0 - 2.0 * k if k < 0.5 else 0.0), (i + 1, 2.0 * k - 1.0 if k > 0.5 else 0.0)):
        if alpha > 0 and la > 0:
            cv.block(items[j]["text"], cx, g["lab_y"], cv.w * 0.8, 0.07 * cv.W, 0.052 * cv.W, a=alpha * la, lo=10, title=True)
    if n > 2:                                              # titik kemajuan
        for j in range(n):
            xx = cx + (j - (n - 1) / 2.0) * 0.035 * cv.W
            on = abs(pos - j) < 0.5
            cv.circle(xx, cv.h - 0.006 * cv.W, 0.0075 * cv.W, fill=(cv.th["accent"] if on else cv.ink), a=(1.0 if on else 0.3) * la)


# ================================================================ DIAGRAM: garis bilangan
def g_numline(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    xm = 0.075 * W
    lo, hi, step = it["min"], it["max"], it["step"]
    cy = cv.cap_h + (h - cv.cap_h) * 0.60
    ticks, v = [], math.ceil(lo / step - 1e-9) * step
    while v <= hi + step * 0.01 and len(ticks) < 30:
        ticks.append(round(v, 10))
        v += step
    return dict(cy=cy, xm=xm, ticks=ticks, ts=max(10.0, min(0.030 * W, h * 0.12)),
                xv=lambda t: xm + (t - lo) / (hi - lo) * (w - 2 * xm))


def d_numline(cv, p):
    it, g = cv.it, cv.geo(g_numline)
    W, w = cv.W, cv.w
    cy, xv, ts, ink = g["cy"], g["xv"], g["ts"], cv.ink
    lo, hi = it["min"], it["max"]
    acol = cv.th["accent"]
    pa = _grow(p, 0.0, 0.22)
    if pa > 0:
        xa, xb = g["xm"] * 0.45, w - g["xm"] * 0.45
        cv.line([(xa, cy), (xa + (xb - xa) * pa, cy)], ink, width=cv.lw * 0.8, a=0.9)
        if pa >= 0.98:
            cv.arrowhead((xb + 0.008 * W, cy), 0.0, ink, 0.026 * W, a=0.9)
            cv.arrowhead((xa - 0.008 * W, cy), math.pi, ink, 0.026 * W, a=0.9)
        for tk in g["ticks"]:
            x = xv(tk)
            if (x - xa) / max(1.0, xb - xa) > pa:
                continue
            big = abs(tk) < 1e-9
            cv.line([(x, cy - 0.014 * W), (x, cy + 0.014 * W)], ink, width=cv.lw * (0.8 if big else 0.55), a=0.9)
            cv.text(_fmt(tk, ""), x, cy + 0.017 * W + ts * 0.62, ts * (1.12 if big else 1.0), ink, a=pa, anchor="mm", title=big)
    nr, npnt, nj = len(it["ranges"]), len(it["points"]), len(it["jumps"])
    ry0 = cy - 0.05 * W
    for i, r in enumerate(it["ranges"]):
        st = 0.20 + 0.22 * i / max(1, nr)
        k = _ease(_grow(p, st, st + 0.20))
        if k <= 0:
            continue
        c = cv.col(r["color"] or SEQ[(i + 2) % len(SEQ)])
        y = ry0 - i * 0.052 * W
        a_, b_ = (lo if r["from"] is None else max(lo, r["from"])), (hi if r["to"] is None else min(hi, r["to"]))
        xa, xb = xv(a_), xv(b_)
        seg, _t_ = partial_path([(xa, y), (xb, y)], k)
        cv.line(seg, c, width=cv.lw * 2.4)
        for val, op, edge in ((a_, r["open_from"], r["from"]), (b_, r["open_to"], r["to"])):
            if edge is None or k < 0.98 and val == b_:
                continue
            cv.circle(xv(val), y, 0.0125 * W, fill=(cv.th["bg"] if op else c), outline=c, lw=cv.lw * 1.2)
        for edge, xx, ang in ((r["from"], xa, math.pi), (r["to"], xb, 0.0)):
            if edge is None and k >= 0.98:
                cv.arrowhead((xx + (0.012 * W if ang == 0.0 else -0.012 * W), y), ang, c, 0.03 * W)
        if r["label"]:
            cv.text(r["label"], (xa + xb) / 2.0, y - 0.034 * W, ts * 1.05, c, a=_grow(p, st + 0.12, st + 0.30), title=True)
    base = ry0 - max(0, nr - 1) * 0.052 * W
    for i, pt in enumerate(it["points"]):
        st = 0.46 + 0.34 * i / max(1, npnt)
        k = _ease(_grow(p, st, st + 0.14))
        if k <= 0:
            continue
        c = cv.col(pt["color"] or "red")
        x = xv(_clamp(pt["value"], lo, hi))
        cv.circle(x, cy, 0.0165 * W * (0.5 + 0.5 * k), fill=c, outline=cv.th["bg"], a=k, lw=cv.lw * 0.6)
        cv.text(pt["label"] or _fmt(pt["value"], ""), x, cy - 0.050 * W - (0.0 if nr == 0 else (nr * 0.052 * W)), ts * 1.15, c, a=k, title=True)
    for i, j in enumerate(it["jumps"]):
        st = 0.26 + 0.58 * i / max(1, nj)
        k = _grow(p, st, st + 0.22)
        if k <= 0:
            continue
        xa, xb = xv(_clamp(j["from"], lo, hi)), xv(_clamp(j["to"], lo, hi))
        hgt = _clamp(0.36 * abs(xb - xa), 0.05 * W, 0.20 * cv.h)
        y0_ = cy - 0.02 * W - (nr * 0.052 * W if nr else 0.0)
        mid = ((xa + xb) / 2.0, y0_ - 2.0 * hgt)
        arc = [((1 - t) ** 2 * xa + 2 * (1 - t) * t * mid[0] + t * t * xb, (1 - t) ** 2 * y0_ + 2 * (1 - t) * t * mid[1] + t * t * y0_)
               for t in [s / 28.0 for s in range(29)]]
        c = cv.col(SEQ[(i + 3) % len(SEQ)])
        seg, _t_ = partial_path(arc, _ease(k))
        if len(seg) >= 2:
            cv.line(seg, c, width=cv.lw * 1.3)
        if k >= 0.97:
            cv.arrowhead(arc[-1], math.atan2(arc[-1][1] - arc[-3][1], arc[-1][0] - arc[-3][0]), c, 0.03 * W)
            cv.text(j["label"] or _fmt(j["to"] - j["from"], ""), (xa + xb) / 2.0, y0_ - hgt - 0.03 * W, ts * 1.1, c, title=True)


# ================================================================ DIAGRAM: geometri
def _arc_pts(cx, cy, r, a0, sweep, n=26):
    return [(cx + r * math.cos(a0 + sweep * i / n), cy + r * math.sin(a0 + sweep * i / n)) for i in range(n + 1)]


def _between(v, a, b, r):
    """Busur sudut di titik v antara arah ke a dan ke b (sudut dalam, < 180). -> (titik, arah bisektor, besar sudut radian)."""
    a0, a1 = math.atan2(a[1] - v[1], a[0] - v[0]), math.atan2(b[1] - v[1], b[0] - v[0])
    d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    return _arc_pts(v[0], v[1], r, a0, d), a0 + d / 2.0, abs(d)


def _right_mark(v, a, b, s):
    ua = (a[0] - v[0], a[1] - v[1])
    ub = (b[0] - v[0], b[1] - v[1])
    la, lb = math.hypot(*ua) or 1.0, math.hypot(*ub) or 1.0
    ua, ub = (ua[0] / la * s, ua[1] / la * s), (ub[0] / lb * s, ub[1] / lb * s)
    return [(v[0] + ua[0], v[1] + ua[1]), (v[0] + ua[0] + ub[0], v[1] + ua[1] + ub[1]), (v[0] + ub[0], v[1] + ub[1])]


def _fit_to(pts_list, box):
    """Beberapa daftar titik (koordinat bebas) -> fungsi pemetaan ke kotak box dengan rasio tetap, terpusat."""
    allp = [q for pts in pts_list for q in pts]
    xs, ys = [q[0] for q in allp], [q[1] for q in allp]
    bw, bh = (max(xs) - min(xs)) or 1.0, (max(ys) - min(ys)) or 1.0
    s = min((box[2] - box[0]) / bw, (box[3] - box[1]) / bh)
    ox = (box[0] + box[2]) / 2.0 - (min(xs) + max(xs)) / 2.0 * s
    oy = (box[1] + box[3]) / 2.0 - (min(ys) + max(ys)) / 2.0 * s
    return (lambda q: (ox + q[0] * s, oy + q[1] * s)), s


def _tri_kind(an):
    eq = lambda a, b: abs(a - b) < 0.6      # noqa: E731
    if eq(an[0], an[1]) and eq(an[1], an[2]):
        return "Segitiga sama sisi"
    right, obt = any(abs(a - 90) < 0.6 for a in an), any(a > 90.6 for a in an)
    iso = any(eq(an[i], an[j]) for i, j in ((0, 1), (1, 2), (0, 2)))
    if right:
        return "Segitiga siku-siku" + (" sama kaki" if iso else "")
    return "Segitiga tumpul" if obt else ("Segitiga sama kaki" if iso else "Segitiga lancip")


def _ang_kind(a):
    if abs(a - 90) < 0.5:
        return "Sudut siku-siku"
    if abs(a - 180) < 0.5:
        return "Sudut lurus"
    return "Sudut lancip" if a < 90 else ("Sudut tumpul" if a < 180 else "Sudut refleks")


def g_geometry(cv):
    """Daftar gambar: outline (digambar bertahap), fills, marks (tanda siku), arcs, dots, texts, note (keterangan bawah)."""
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    fig = it["figure"]
    note_h = 0.075 * W if fig not in ("rectangle",) else (0.115 * W if it.get("formula") and _f(it["width"]) is not None and _f(it["height"]) is not None else 0.075 * W)
    box = (0.16 * w, cv.cap_h + 0.05 * W, 0.84 * w, h - note_h - 0.02 * W)
    G = dict(outline=[], fills=[], marks=[], arcs=[], dots=[], texts=[], note=[], slots=[])
    ts = max(10.0, 0.034 * W)

    def txt(s, xy, k=1.0, c=None, t0=0.62, title=False):
        if s:
            G["texts"].append(dict(s=s, xy=xy, size=ts * k, c=c, t0=t0, title=title))
    if fig == "angle":
        deg = it["angle"]
        r = math.radians(deg)
        raw = [[(0, 0), (1, 0)], [(0, 0), (math.cos(r), -math.sin(r))]]
        f, s = _fit_to(raw + [[(0.55 * math.cos(-r / 2), 0.55 * math.sin(-r / 2))]], box)
        O, A, B = f((0, 0)), f((1, 0)), f(raw[1][1])
        G["outline"] = [([O, A], False), ([O, B], False)]
        rad = 0.3 * s
        if abs(deg - 90) < 0.5:
            G["marks"].append(_right_mark(O, A, B, 0.16 * s))
        else:
            G["arcs"].append((_arc_pts(O[0], O[1], rad, 0.0, -r), 0))
        mid = -r / 2.0
        txt("%s%s°" % ((it["label"] + " = ") if it["label"] else "", _fmt(deg, "", 0 if abs(deg - round(deg)) < 1e-9 else 1)),
            (O[0] + (rad + 0.075 * W) * math.cos(mid) * (1.0 if deg < 330 else 1.0), O[1] + (rad + 0.075 * W) * math.sin(mid)), 1.15, 0, title=True)
        for nm, q, dirv in ((it["names"][0], A, (1, 0)), (it["names"][1], O, (-0.7, 0.7)), (it["names"][2], B, (math.cos(r), -math.sin(r)))):
            G["dots"].append(q)
            txt(nm, (q[0] + dirv[0] * 0.04 * W, q[1] + dirv[1] * 0.04 * W), 1.0, None, 0.35, True)
        G["note"] = [_ang_kind(deg)]
    elif fig == "triangle":
        an = it["angles"]
        A_, B_ = math.radians(an[0]), math.radians(an[1])
        ac = math.sin(B_) / (math.sin(math.radians(an[2])) or 1e-9)
        raw = [(0, 0), (1, 0), (ac * math.cos(A_), -ac * math.sin(A_))]
        f, s = _fit_to([raw], box)
        P = [f(q) for q in raw]
        G["outline"] = [(P, True)]
        G["fills"].append(P)
        cen = (sum(q[0] for q in P) / 3.0, sum(q[1] for q in P) / 3.0)
        for i in range(3):
            v, a_, b_ = P[i], P[(i + 1) % 3], P[(i + 2) % 3]
            if abs(an[i] - 90) < 0.6:
                G["marks"].append(_right_mark(v, a_, b_, 0.05 * W))
                mid = math.atan2((a_[1] + b_[1]) / 2 - v[1], (a_[0] + b_[0]) / 2 - v[0])
                rad = 0.05 * W
            else:
                rad = min(0.075 * W, 0.28 * min(math.dist(v, a_), math.dist(v, b_)))
                arc, mid, _d = _between(v, a_, b_, rad)
                G["arcs"].append((arc, i))
            lr = rad + 0.046 * W
            txt("%s°" % _fmt(an[i], "", 0 if abs(an[i] - round(an[i])) < 1e-9 else 1),
                (v[0] + lr * math.cos(mid), v[1] + lr * math.sin(mid)), 0.92, i, 0.66)
            ox, oy = v[0] - cen[0], v[1] - cen[1]
            ol = math.hypot(ox, oy) or 1.0
            G["dots"].append(v)
            txt(it["names"][i], (v[0] + ox / ol * 0.045 * W, v[1] + oy / ol * 0.045 * W), 1.05, None, 0.30, True)
            mx_, my_ = (a_[0] + b_[0]) / 2.0, (a_[1] + b_[1]) / 2.0                    # sisi di seberang titik i
            sx, sy = mx_ - cen[0], my_ - cen[1]
            sl = math.hypot(sx, sy) or 1.0
            txt(it["sides"][i], (mx_ + sx / sl * 0.04 * W, my_ + sy / sl * 0.04 * W), 0.95, 3, 0.80)
        G["note"] = [_tri_kind(an)]
    elif fig == "rectangle":
        wn, hn = _f(it["width"]), _f(it["height"])
        asp = (wn / hn) if (wn and hn and wn > 0 and hn > 0) else (1.0 if it.get("height") == it.get("width") else 1.6)
        asp = _clamp(asp, 0.4, 3.0)
        raw = [(0, 0), (asp, 0), (asp, 1), (0, 1)]
        f, s = _fit_to([raw], (box[0], box[1] + 0.03 * W, box[2], box[3] - 0.03 * W))
        P = [f(q) for q in raw]
        G["outline"] = [(P, True)]
        G["fills"].append(P)
        for i in range(4):
            G["marks"].append(_right_mark(P[i], P[(i + 1) % 4], P[(i + 3) % 4], 0.032 * W))
        unit = it.get("unit") or ""
        wl = it["width"] and (it["width"] if not _f(it["width"]) or unit == "" or unit in it["width"] else it["width"] + " " + unit)
        hl = it["height"] and (it["height"] if not _f(it["height"]) or unit == "" or unit in it["height"] else it["height"] + " " + unit)
        txt(wl, ((P[0][0] + P[1][0]) / 2.0, P[0][1] - 0.04 * W), 1.1, 0, 0.62, True)
        txt(hl, (P[1][0] + 0.04 * W + cv.tw(hl or "", ts) / 2.0, (P[1][1] + P[2][1]) / 2.0), 1.1, 1, 0.70, True)
        if it.get("formula") and wn is not None and hn is not None:
            u2 = (unit + "²") if unit else ""
            G["note"] = ["Luas = %s × %s = %s" % (_fmt(wn, ""), _fmt(hn, ""), _fmt(wn * hn, u2)),
                         "Keliling = 2 × (%s + %s) = %s" % (_fmt(wn, ""), _fmt(hn, ""), _fmt(2 * (wn + hn), unit))]
    elif fig == "circle":
        f, s = _fit_to([[(-1, -1), (1, 1)]], box)
        C = f((0, 0))
        R = s
        ring = _arc_pts(C[0], C[1], R, -math.pi / 2, 2 * math.pi, 72)
        G["outline"] = [(ring[:-1], True)]
        G["fills"].append(ring[:-1])
        ang = math.radians(-28)
        tip = (C[0] + R * math.cos(ang), C[1] + R * math.sin(ang))
        G["outline"].append(([C, tip], False))
        G["dots"].append(C)
        txt("r" if not it["radius"] else "r = " + it["radius"], ((C[0] + tip[0]) / 2.0 + 0.012 * W, (C[1] + tip[1]) / 2.0 - 0.036 * W), 1.0, 1, 0.55, True)
        if it.get("diameter"):
            a2 = math.radians(152)
            G["outline"].append(([(C[0] + R * math.cos(a2), C[1] + R * math.sin(a2)), tip], False))
            txt("d = 2r", (C[0] + R * 0.5 * math.cos(a2) - 0.01 * W, C[1] + R * 0.5 * math.sin(a2) + 0.04 * W), 1.0, 2, 0.65, True)
        if it.get("sector"):
            sw = math.radians(it["sector"])
            wedge = [C] + _arc_pts(C[0], C[1], R, ang, sw)
            G["fills"].append(wedge)
            G["arcs"].append((_arc_pts(C[0], C[1], R * 0.28, ang, sw), 0))
            m_ = ang + sw / 2
            txt("%s°" % _fmt(it["sector"], "", 0), (C[0] + R * 0.5 * math.cos(m_), C[1] + R * 0.5 * math.sin(m_)), 1.0, 0, 0.7, True)
        G["note"] = [it["label"]] if it["label"] else []
    else:                                                  # polygon
        n = it["n"]
        raw = [(math.cos(math.radians(-90 + 360.0 * i / n)), math.sin(math.radians(-90 + 360.0 * i / n))) for i in range(n)]
        f, s = _fit_to([raw], box)
        P = [f(q) for q in raw]
        G["outline"] = [(P, True)]
        G["fills"].append(P)
        inner = (n - 2) * 180.0 / n
        arc, mid, _d = _between(P[0], P[1], P[n - 1], 0.07 * W)
        G["arcs"].append((arc, 0))
        txt("%s°" % _fmt(inner, "", 0 if abs(inner - round(inner)) < 1e-9 else 1), (P[0][0] + 0.12 * W * math.cos(mid), P[0][1] + 0.12 * W * math.sin(mid)), 0.95, 0, 0.7)
        for q in P:
            G["dots"].append(q)
        G["note"] = ["%d sisi · jumlah sudut dalam = %s°" % (n, _fmt((n - 2) * 180.0, "", 0))]
    G["note_h"] = note_h
    return G


def d_geometry(cv, p):
    it, G = cv.it, cv.geo(g_geometry)
    W = cv.W
    ink, acc = cv.ink, cv.th["accent"]
    pc = [cv.col(c) for c in ("blue", "orange", "green", "purple")]
    base = pc[0] if it["figure"] not in ("circle", "polygon") else cv.col("teal")
    pf = _grow(p, 0.0, 0.55)
    ff = _grow(p, 0.35, 0.62)
    for pts in G["fills"]:
        if ff > 0 and len(pts) >= 3:
            cv.poly(pts, cv.fillc(base), a=ff * 0.9)
    for pts, closed in G["outline"]:
        seg, _t_ = partial_path(pts, _ease(pf), closed=closed)
        if len(seg) >= 2:
            cv.line(seg, base if closed else ink, width=cv.lw * 1.4)
    for mk in G["marks"]:
        a = _grow(p, 0.50, 0.66)
        if a > 0:
            cv.line(mk, ink, width=cv.lw * 0.8, a=a)
    for arc, ci in G["arcs"]:
        seg, _t_ = partial_path(arc, _ease(_grow(p, 0.52, 0.76)))
        if len(seg) >= 2:
            cv.line(seg, pc[ci % 4], width=cv.lw * 1.15)
    for q in G["dots"]:
        a = _grow(p, 0.25, 0.4)
        if a > 0:
            cv.circle(q[0], q[1], 0.0105 * W, fill=ink, a=a)
    for t_ in G["texts"]:
        a = _grow(p, t_["t0"], t_["t0"] + 0.16)
        col = ink if t_["c"] is None else (acc if t_["c"] == 3 else pc[t_["c"] % 4])
        cv.text(t_["s"], t_["xy"][0], t_["xy"][1], t_["size"], col, a=a, title=t_["title"])
    na = _grow(p, 0.80, 0.98)
    for i, s in enumerate(G["note"]):
        cv.text(s, cv.w / 2.0, cv.h - G["note_h"] + 0.04 * W + i * 0.044 * W, max(10.0, 0.036 * W) * (1.0 if i == 0 else 0.9),
                acc if i == 0 else ink, a=na, title=(i == 0))


# ================================================================ DIAGRAM: flowchart
def _flow_levels(nodes, edges):
    idx = {n["id"]: i for i, n in enumerate(nodes)}
    n = len(nodes)
    out = [[] for _ in range(n)]
    for ed in edges:
        out[idx[ed["from"]]].append(idx[ed["to"]])
    state, back = [0] * n, set()

    def dfs(u):
        state[u] = 1
        for v in out[u]:
            if state[v] == 1:
                back.add((u, v))
            elif state[v] == 0:
                dfs(v)
        state[u] = 2
    for s in [0] + list(range(n)):
        if state[s] == 0:
            dfs(s)
    level = [0] * n
    for _ in range(n):
        for u in range(n):
            for v in out[u]:
                if (u, v) not in back and level[v] < level[u] + 1:
                    level[v] = level[u] + 1
    return level, back, idx


def flow_size(e):
    level, _b, _i = _flow_levels(e["nodes"], e["edges"])
    L = max(level) + 1
    per = max(level.count(k) for k in range(L))
    return 0.92, (min(0.58, 0.46 + 0.05 * (per - 2)) if per > 2 else 0.46) if L <= 4 else min(0.82, 0.105 * L + 0.06)


def g_flow(cv):
    it, W, w, h = cv.it, cv.W, cv.w, cv.h
    nodes, edges = it["nodes"], it["edges"]
    level, back, idx = _flow_levels(nodes, edges)
    L = max(level) + 1
    horiz = L <= 4
    has_back = bool(back)
    top, m = cv.cap_h + 0.02 * W, 0.015 * W
    H = h - top - 0.02 * W - (0.07 * W if (has_back and horiz) else 0.0)
    Wu = w - 2 * m - (0.07 * W if (has_back and not horiz) else 0.0)
    layers = [[i for i in range(len(nodes)) if level[i] == k] for k in range(L)]
    rects = [None] * len(nodes)
    for k, grp in enumerate(layers):
        for j, i in enumerate(grp):
            dia = nodes[i]["shape"] == "decision"
            if horiz:
                cw, ch = Wu / L, H / len(grp)
                nw, nh = min(cw * 0.66, 0.30 * W), min(ch * 0.62, 0.15 * W)
                if dia:
                    nw, nh = min(nw * 1.18, cw * 0.82), min(nh * 1.25, ch * 0.9)
                cx, cy = m + cw * (k + 0.5), top + ch * (j + 0.5)
            else:
                ch, cw = H / L, Wu / len(grp)
                nh, nw = min(ch * 0.60, 0.11 * W), min(cw * 0.80, 0.52 * W)
                if dia:
                    nh, nw = min(nh * 1.2, ch * 0.86), min(nw * 1.2, cw * 0.95)
                cx, cy = m + cw * (j + 0.5), top + ch * (k + 0.5)
            rects[i] = (cx - nw / 2, cy - nh / 2, cx + nw / 2, cy + nh / 2)
    order = sorted(range(len(nodes)), key=lambda i: (level[i], i))
    rank = {i: r for r, i in enumerate(order)}
    paths = []
    for ed in edges:
        a, b = idx[ed["from"]], idx[ed["to"]]
        sr, tr = rects[a], rects[b]
        isback = (a, b) in back
        if horiz and not isback:
            p0, p3 = (sr[2], (sr[1] + sr[3]) / 2), (tr[0], (tr[1] + tr[3]) / 2)
            dx = max(0.03 * W, (p3[0] - p0[0]) * 0.5)
            c1, c2 = (p0[0] + dx, p0[1]), (p3[0] - dx, p3[1])
        elif horiz:
            p0, p3 = ((sr[0] + sr[2]) / 2, sr[3]), ((tr[0] + tr[2]) / 2, tr[3])
            yb = min(h - 0.008 * W, max(sr[3], tr[3]) + 0.085 * W)
            c1, c2 = (p0[0], yb), (p3[0], yb)
        elif not isback:
            p0, p3 = ((sr[0] + sr[2]) / 2, sr[3]), ((tr[0] + tr[2]) / 2, tr[1])
            dy = max(0.02 * W, (p3[1] - p0[1]) * 0.5)
            c1, c2 = (p0[0], p0[1] + dy), (p3[0], p3[1] - dy)
        else:
            p0, p3 = (sr[2], (sr[1] + sr[3]) / 2), (tr[2], (tr[1] + tr[3]) / 2)
            xr = min(w - 0.012 * W, max(sr[2], tr[2]) + 0.075 * W)
            c1, c2 = (xr, p0[1]), (xr, p3[1])
        pts = [((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t ** 3 * p3[0],
                (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t ** 3 * p3[1])
               for t in [s / 30.0 for s in range(31)]]
        paths.append(dict(pts=pts, a=a, b=b, label=ed["label"], back=isback))
    return dict(rects=rects, slots=rects, paths=paths, rank=rank, n=len(nodes))


_FLOW_COL = {"start": "green", "end": "red", "process": "blue", "decision": "orange", "io": "purple"}


def _flow_node(cv, n, rect, a, pop, hi):
    col = cv.col(_FLOW_COL.get(n["shape"], "blue"))
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    s = 0.80 + 0.20 * pop
    hw, hh = (x1 - x0) / 2.0 * s, (y1 - y0) / 2.0 * s
    sh = n["shape"]
    if sh == "decision":
        cv.poly([(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)], cv.fillc(col), a=a, outline=col)
        tw_, th_ = hw * 1.15, hh * 1.15
    elif sh == "io":
        k = hh * 0.55
        cv.poly([(cx - hw + k, cy - hh), (cx + hw, cy - hh), (cx + hw - k, cy + hh), (cx - hw, cy + hh)], cv.fillc(col), a=a, outline=col)
        tw_, th_ = hw * 1.5, hh * 1.5
    elif sh in ("start", "end"):
        cv.rrect((cx - hw, cy - hh, cx + hw, cy + hh), fill=cv.fillc(col), outline=col, r=hh, a=a)
        tw_, th_ = hw * 1.7, hh * 1.5
    else:
        cv.rrect((cx - hw, cy - hh, cx + hw, cy + hh), fill=cv.fillc(col), outline=col, r=min(hh * 0.4, hw * 0.14), a=a)
        tw_, th_ = hw * 1.78, hh * 1.5
    cv.block(n["text"], cx, cy, tw_, th_, hi, a=a * _clamp(pop * 1.4 - 0.2), lo=8)


def d_flow(cv, p):
    it, g = cv.it, cv.geo(g_flow)
    nodes, W = it["nodes"], cv.W
    n = g["n"]
    hi = min(_hi(cv, 0.85), min((r[3] - r[1]) for r in g["rects"]) * 0.42)
    st = {i: 0.03 + 0.62 * g["rank"][i] / max(1, n) for i in range(n)}
    for i, nd in enumerate(nodes):
        k = _ease(_grow(p, st[i], st[i] + 0.13))
        if k > 0:
            _flow_node(cv, nd, g["rects"][i], k, k, hi)
    acol = cv.th["accent"]
    for pa in g["paths"]:
        s0 = st[pa["a"]] + 0.08
        e0 = max(s0 + 0.10, st[pa["b"]] + 0.02)
        k = _grow(p, s0, e0)
        if k <= 0:
            continue
        seg, _t_ = partial_path(pa["pts"], _ease(k))
        if len(seg) >= 2:
            cv.line(seg, acol, width=cv.lw * 1.15)
        if k >= 0.98:
            tip, prv = pa["pts"][-1], pa["pts"][-4]
            cv.arrowhead(tip, math.atan2(tip[1] - prv[1], tip[0] - prv[0]), acol, 0.03 * W)
        if pa["label"] and k > 0.5:
            mid = pa["pts"][len(pa["pts"]) // 2]
            _text_pill(cv, pa["label"], mid[0], mid[1], 0.030 * W, acol, _grow(k, 0.5, 1.0))


# ================================================================ pendaftaran ke board_charts
def _size_of(h):
    return lambda e: (0.92, h)


_REGISTERED = False


def register():
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    BC.CHART_KINDS = BC.CHART_KINDS + ("function", "morph")
    BC.DIAGRAM_KINDS = BC.DIAGRAM_KINDS + ("numberline", "geometry", "flowchart", "shapemorph")
    BC.KIND_ALIAS.update({
        "fungsi": "function", "grafik_fungsi": "function", "function_plot": "function", "plot_fungsi": "function",
        "persamaan": "function", "kurva": "function", "fx": "function",
        "ubah_grafik": "morph", "grafik_morph": "morph", "morph_grafik": "morph", "transformasi_grafik": "morph",
        "garis_bilangan": "numberline", "number_line": "numberline", "bilangan": "numberline", "numline": "numberline",
        "geometri": "geometry", "bangun": "geometry", "bangun_datar": "geometry", "sudut": "geometry", "angle": "geometry",
        "alur": "flowchart", "diagram_alur": "flowchart", "bagan_alur": "flowchart", "flow": "flowchart", "flow_chart": "flowchart",
        "morfing": "shapemorph", "morph_bentuk": "shapemorph", "bentuk_morph": "shapemorph", "transformasi_bentuk": "shapemorph",
        "shape_morph": "shapemorph"})
    BC.NORM.update(NORM)
    BC.GEO.update({("chart", "function"): g_function, ("chart", "morph"): g_line, ("diagram", "shapemorph"): g_shapemorph,
                   ("diagram", "numberline"): g_numline, ("diagram", "geometry"): g_geometry, ("diagram", "flowchart"): g_flow})
    BC.DRAW.update({("chart", "function"): d_function, ("chart", "morph"): d_morph_chart, ("diagram", "shapemorph"): d_shapemorph,
                    ("diagram", "numberline"): d_numline, ("diagram", "geometry"): d_geometry, ("diagram", "flowchart"): d_flow})
    BC.SIZE.update({("chart", "function"): _size_of(0.52), ("chart", "morph"): _size_of(0.46), ("diagram", "shapemorph"): _size_of(0.48),
                    ("diagram", "numberline"): _size_of(0.30), ("diagram", "geometry"): _size_of(0.54), ("diagram", "flowchart"): flow_size})
    BC.PARTS.update({("diagram", "flowchart"): lambda it: [n["text"] for n in it["nodes"]],
                     ("diagram", "shapemorph"): lambda it: [d["text"] for d in it["items"]],
                     ("chart", "function"): lambda it: [], ("chart", "morph"): lambda it: list(it.get("labels") or []),
                     ("diagram", "numberline"): lambda it: [], ("diagram", "geometry"): lambda it: []})


register()
