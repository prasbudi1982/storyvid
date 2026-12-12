"""websearch: cari referensi web lewat Tavily untuk bahan draft naskah.

Hasil pencarian dirangkum jadi satu blok teks yang ditempelkan ke prompt AI (penyedia apa pun, jadi rantai
AI Studio -> Gemini -> Groq tidak berubah). Kunci diambil dari env TAVILY_API_KEY (.env).
"""
import os

TAVILY_URL = "https://api.tavily.com/search"
QUERY_MAX = 380            # batas query Tavily 400 karakter
RESULT_CHARS = 700         # potongan isi per hasil
CONTEXT_MAX = 4500         # total blok referensi yang ditempel ke prompt
TIMEOUT = 25


def _query_from(prompt):
    """Ringkas tema/prompt menjadi query satu baris."""
    q = " ".join(str(prompt or "").split())
    return q[:QUERY_MAX].rstrip()


def tavily_search(prompt, api_key=None, max_results=5, depth="basic", topic="general", days=None):
    """Cari tema di web. Mengembalikan {"answer": str, "results": [{title, url, content}]}.

    Melempar RuntimeError bila key kosong atau Tavily gagal (pemanggil memutuskan fallback).
    """
    import requests

    key = api_key or os.environ.get("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("TAVILY_API_KEY kosong (isi di .env)")
    query = _query_from(prompt)
    if not query:
        raise RuntimeError("tema kosong, tidak ada yang dicari")
    body = {
        "query": query,
        "search_depth": "advanced" if depth == "advanced" else "basic",
        "max_results": max(1, min(int(max_results), 8)),
        "topic": "news" if topic == "news" else "general",
        "include_answer": True,
    }
    if body["topic"] == "news" and days:
        body["days"] = int(days)
    try:
        r = requests.post(TAVILY_URL, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                          json=body, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise RuntimeError(f"Tavily tidak terjangkau: {e}") from e
    if r.status_code in (401, 403):
        raise RuntimeError("Tavily menolak API key (401/403)")
    if r.status_code == 429:
        raise RuntimeError("Tavily kena rate limit / kuota habis (429)")
    if r.status_code >= 400:
        raise RuntimeError(f"Tavily error {r.status_code}: {r.text[:160]}")
    data = r.json() if r.content else {}
    results = []
    for it in (data.get("results") or []):
        if not isinstance(it, dict):
            continue
        content = " ".join(str(it.get("content") or "").split())
        url = str(it.get("url") or "").strip()
        if not content or not url:
            continue
        results.append({"title": " ".join(str(it.get("title") or "").split())[:140],
                        "url": url, "content": content[:RESULT_CHARS]})
    return {"answer": " ".join(str(data.get("answer") or "").split()), "results": results}


def context_block(found):
    """Susun blok teks referensi untuk prompt AI dari hasil tavily_search. "" bila tidak ada hasil."""
    results = (found or {}).get("results") or []
    if not results:
        return ""
    lines = ["\n\n=== REFERENSI WEB TERBARU (hasil pencarian) ===",
             "Gunakan HANYA sebagai bahan fakta untuk narasi. Jangan mengarang fakta di luar referensi ini untuk hal yang "
             "bisa diperiksa (tanggal, angka, nama, kejadian). Jika referensi saling bertentangan atau kurang, tulis secara "
             "umum, tanpa menebak. Tulis ulang dengan kata-kata sendiri; JANGAN menyebut URL, nama situs, atau kata "
             "'menurut referensi' di dalam narasi."]
    ans = (found.get("answer") or "").strip()
    if ans:
        lines.append(f"Ringkasan: {ans[:800]}")
    for i, it in enumerate(results, 1):
        lines.append(f"[{i}] {it['title']}\n{it['content']}")
    text = "\n".join(lines)
    return text[:CONTEXT_MAX]


def sources_of(found):
    """Daftar [{title, url}] untuk ditampilkan ke pengguna."""
    return [{"title": it["title"] or it["url"], "url": it["url"]} for it in ((found or {}).get("results") or [])]


def editable_text(found):
    """Teks hasil pencarian untuk kolom referensi di UI (bisa diedit pengguna). "" bila tidak ada hasil."""
    results = (found or {}).get("results") or []
    if not results:
        return ""
    lines = []
    ans = (found.get("answer") or "").strip()
    if ans:
        lines.append(f"Ringkasan: {ans[:800]}")
    for i, it in enumerate(results, 1):
        lines.append(f"[{i}] {it['title']} ({it['url']})\n{it['content']}")
    return "\n\n".join(lines)
