"""Ringkasan narasi di layar: dari tiap kalimat hanya KATA KUNCI yang ditampilkan (suara TTS tetap membaca narasi penuh).

Kata dipilih dari kata asli kalimat (bukan ditulis ulang), jadi waktu tiap kata tetap sinkron dengan suara.
Yang selalu dipertahankan: kata kutipan/**penegasan**, angka, nama (huruf kapital di tengah kalimat), dan kata
penyangkal (tidak, bukan, jangan, belum, tanpa). Sisanya dipilih dari kata isi terpanjang; kata sambung dan kata
bantu (yang, dan, di, ke, untuk, the, of, ...) dibuang. Kalimat sangat pendek (<= 3 kata) ditampilkan utuh.
"""
import re

STOP = frozenset("""
yang dan di ke dari untuk pada dengan itu ini adalah ialah akan telah sudah juga atau karena sebagai dalam oleh saat
ketika bahwa agar supaya namun tetapi tapi lalu kemudian pun lah kah nya sebuah seorang para ada sangat sekali mulai
bisa dapat harus masih hanya semua setiap seperti sambil seraya hingga sampai sejak bagi antara serta maka jadi
pernah sedang lagi pula dong deh kok sih lho nah ya yaitu yakni dimana mana siapa apa kita kami kamu aku saya dia
mereka anda ku mu itu begitu begini demikian tersebut
the a an of and to in on at for with by from as is are was were be been it its this that these those or but so
then than into out up he she they we you i his her their our your not
""".split())
NEG = frozenset("tidak bukan jangan belum tanpa takkan tak never no".split())
_STRIP = ".,;:!?\"'()[]{}\u2014\u2013-\u2026\u201c\u201d\u2018\u2019*"


def _clean(t):
    return str(t).strip(_STRIP)


def pick_keywords(words, ratio=0.40, kmin=2, kmax=7):
    """words: daftar dict kata satu kalimat (kunci 'text', 'bold', 'quote'). Mengembalikan indeks relatif kata yang tampil,
    urut sesuai kalimat."""
    n = len(words)
    if n <= 3:
        return list(range(n))
    must, score = set(), {}
    for i, w in enumerate(words):
        c = _clean(w.get("text", ""))
        low = c.lower()
        if not c:
            continue
        sc = float(len(c))
        mand = False
        if w.get("bold") or w.get("quote"):
            sc += 10
            mand = True
        if re.search(r"\d", c):
            sc += 8
            mand = True
        if i > 0 and c[0].isupper() and low not in STOP:
            sc += 6                                      # nama / istilah khusus di tengah kalimat
            mand = True
        elif i == 0 and c[0].isupper() and low not in STOP and len(c) >= 3:
            sc += 4                                      # kata pertama berhuruf kapital: bisa nama tokoh, diutamakan
        if low in NEG:
            sc += 5
            mand = True
        if low in STOP and not mand:
            continue
        if len(c) < 3 and not mand:
            continue
        score[i] = sc
        if mand:
            must.add(i)
    k = max(kmin, min(kmax, int(round(n * ratio))))
    chosen = set(sorted(must, key=lambda i: -score[i])[:max(k, min(len(must), kmax + 1))])
    for i in sorted(score, key=lambda i: (-score[i], i)):
        if len(chosen) >= k:
            break
        chosen.add(i)
    if not chosen:
        chosen = set(sorted(range(n), key=lambda i: -len(_clean(words[i].get("text", ""))))[:kmin])
    return sorted(chosen)
