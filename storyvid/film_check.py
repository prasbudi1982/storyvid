"""Validasi kecocokan teks scene untuk MODE FILM (voice over mati).

Di mode film tidak ada suara narasi dan teks tidak tampil di layar: teks scene hanya menjadi naskah untuk prompt video
(aksi yang terlihat + ucapan tokoh yang diucapkan model video). Jadi teks yang cocok = kejadian yang BISA DIFILMKAN: aksi,
tempat, ekspresi, dan dialog. Teks yang penjelasan, ceramah, refleksi, atau data kehilangan isinya (tidak ada yang membacakan).

check_scene(text) -> {"score": 0-100, "level": "ok" | "warn" | "bad", "reasons": [...], "tips": [...], "stats": {...}}
Penilaian heuristik (kata kunci bahasa Indonesia), bukan pengganti membaca naskah; hasilnya saran, bukan larangan.
"""
import re

OK, WARN, BAD = "ok", "warn", "bad"
MAX_CLIPS = 6          # sama dengan prompt_gen.MAX_CLIPS; 1 klip per 2 kalimat

_TEACH = re.compile(r"\b(perhatikan|coba bayangkan|bayangkan|ingat(lah)?|catat|kita akan|kita belajar|hari ini kita|langkah (pertama|kedua|ketiga|selanjutnya)|"
                    r"yang dimaksud|artinya|definisi|rumus|contohnya|misalnya|kesimpulannya|intinya|sebagai rangkuman|pertanyaannya|tahukah kamu|"
                    r"faktanya|menurut (para )?(ahli|penelitian|data)|secara (ilmiah|teori)|konsep|prinsip|teori)\b", re.I)
_AUDIENCE = re.compile(r"\b(teman-teman|guys|kalian|pemirsa|penonton|subscribe|follow|like dan|komentar di bawah)\b", re.I)
_INNER = re.compile(r"\b(merasa|teringat|berpikir|batinnya|dalam hati|menyadari|mengira|sadar|membayangkan|berharap|takut|khawatir|bimbang|"
                    r"mengingat|pikirnya|benaknya|pikirannya)\b", re.I)
_ABSTRACT = re.compile(r"\b(kehidupan|hidup adalah|makna|pelajaran|hikmah|manusia|selalu|seharusnya|harus|penting|filosofi|kebahagiaan|"
                       r"kesuksesan|kenyataan|takdir|waktu adalah)\b", re.I)
_JUMP = re.compile(r"\b(keesokan harinya|esok harinya|beberapa (hari|minggu|bulan|tahun) (kemudian|lalu|setelahnya|berselang)|bertahun-tahun|"
                   r"sementara itu|di tempat lain|bertahun tahun|sepuluh tahun|dua puluh tahun|dahulu kala|flashback)\b", re.I)
_ACTION = re.compile(r"\b(berjalan|melangkah|membuka|menutup|menatap|mengambil|meletakkan|menaruh|berlari|duduk|berdiri|menoleh|tersenyum|menuang|"
                     r"memegang|mendorong|menarik|masuk|keluar|naik|turun|menyalakan|mematikan|mengetuk|melihat|menunjuk|mengangguk|menggeleng|"
                     r"memeluk|menangis|tertawa|berteriak|berbisik|tersandung|menyuap|makan|minum|menyodorkan|menyerahkan|membaca|menulis|"
                     r"membanting|menggenggam|menahan|mengusap|bergetar|membeku|menghampiri|mendekat|menjauh|menunduk|mengangkat|membawa|"
                     r"menyentuh|membungkuk|berbalik|menghela|melompat|jatuh|bangkit|mengintip|menoleh|memandang|menyalakan|membuka)\b", re.I)
_QUOTE = re.compile(r'["\u201c][^"\u201d]{2,}["\u201d]')
_MARK = re.compile(r"\[[^\]\n]{1,24}\]")


def _sentences(text):
    t = _MARK.sub(" ", str(text or ""))
    parts = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", t) if x.strip()]
    return parts or ([t.strip()] if t.strip() else [])


def check_scene(text, vlog=False):
    text = str(text or "").strip()
    if not text:
        return {"score": 0, "level": BAD, "reasons": ["Teks scene kosong."], "tips": ["Isi teks scene dulu."], "stats": {}}
    sents = _sentences(text)
    n = max(1, len(sents))
    clean = _MARK.sub(" ", text)
    quotes = len(_QUOTE.findall(clean))
    marks = len(_MARK.findall(text))
    teach = len(_TEACH.findall(clean))
    aud = len(_AUDIENCE.findall(clean))
    inner = len(_INNER.findall(clean))
    abstract = len(_ABSTRACT.findall(clean))
    jump = len(_JUMP.findall(clean))
    action = len(_ACTION.findall(clean))
    nums = len(re.findall(r"\d[\d.,]*", clean))
    names = {w for s in sents for w in re.findall(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]{2,}\b", s)}
    score, reasons, tips = 100, [], []

    if n > MAX_CLIPS * 2:
        score -= 20
        reasons.append(f"{n} kalimat: mode film hanya membuat maksimal {MAX_CLIPS} klip per scene (sekitar {MAX_CLIPS * 2} kalimat), sisanya tidak tergambar.")
        tips.append("Pecah scene menjadi dua atau kurangi kalimat.")
    if teach:
        score -= 25 + (15 if teach >= 3 else 0)
        reasons.append("Bernada penjelasan atau mengajar (mis. 'perhatikan', 'langkah pertama', 'konsep'): tanpa narasi, tidak ada yang membacakannya.")
        tips.append("Ubah jadi kejadian yang terlihat, atau pakai mode narasi untuk scene ini.")
    if aud and not vlog:
        score -= 15
        reasons.append("Menyapa penonton ('teman-teman', 'kalian'): cocok untuk vlog, bukan film bercerita.")
        tips.append("Pilih gaya film vlog, atau tulis ulang sebagai adegan tokoh.")
    if inner / n >= 0.5 and inner >= 2:
        score -= 20
        reasons.append("Banyak isi hati atau pikiran tokoh (merasa, teringat, batinnya) yang tidak bisa difilmkan.")
        tips.append("Tunjukkan lewat ekspresi, gerak, atau ucapan tokoh.")
    if abstract >= 3:
        score -= 15
        reasons.append("Banyak kalimat abstrak atau refleksi (makna, pelajaran, harus, selalu).")
    if jump:
        score -= 15 if jump == 1 else 25
        reasons.append("Lompatan waktu atau tempat dalam satu scene (keesokan harinya, sementara itu): klip dibuat bersambung dari frame terakhir sehingga lompatan merusak kesinambungan.")
        tips.append("Pindahkan lompatan ke scene berikutnya: satu tempat dan satu waktu per scene.")
    if nums >= 3:
        score -= 10
        reasons.append("Banyak angka atau data: sulit tampil sebagai gambar bila tidak dibacakan.")
    if len(names) >= 5:
        score -= 10
        reasons.append(f"Banyak tokoh bernama dalam satu scene ({len(names)}): wajah dan pakaian sulit konsisten antar klip.")
        tips.append("Batasi 2-3 tokoh per scene.")
    if action == 0 and n >= 2 and not (quotes or marks):
        score -= 25
        reasons.append("Tidak ada aksi yang terlihat (berjalan, membuka, menatap, ...) dan tidak ada dialog.")
        tips.append("Tulis apa yang dilakukan dan dilihat tokoh, kalimat demi kalimat.")
    elif action / n < 0.3 and not (quotes or marks):
        score -= 10
        reasons.append("Aksi yang terlihat sedikit dibanding jumlah kalimat.")
    score = max(0, min(100, score))
    level = OK if score >= 70 else WARN if score >= 40 else BAD
    if level != OK and not any("Film pendek" in t for t in tips):
        tips.append("Atau buat ulang draft dengan format naskah 'Film pendek (adegan visual)'.")
    return {"score": score, "level": level, "reasons": reasons, "tips": tips,
            "stats": {"kalimat": n, "dialog": quotes + marks, "aksi": action, "penjelasan": teach, "pikiran": inner}}


def check_scenes(scenes):
    """scenes: daftar dict (kunci 'text', opsional 'film_style'). Mengembalikan daftar hasil check_scene (urut sama)."""
    out = []
    for sc in scenes or []:
        sc = sc if isinstance(sc, dict) else {}
        out.append(check_scene(sc.get("text"), vlog=str(sc.get("film_style") or "").lower() == "vlog"))
    return out
