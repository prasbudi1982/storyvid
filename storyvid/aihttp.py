"""HTTP ke gateway AI Studio (aistudio.id): header seperti klien biasa + pengenalan halaman verifikasi bot.

Klien Python polos (UA "python-requests/x.y", sidik TLS non-browser) sering dicegat verifikasi bot (Cloudflare "Just a moment...")
sehingga respons HTTP 403 / 429 / 503 berisi HTML, bukan JSON, dan terbaca keliru sebagai "API key ditolak".

Modul ini bisa dipakai menggantikan modul `requests` (post / get / RequestException):
  - User-Agent browser + Accept / Accept-Language; dapat diatur lewat .env:
      AISTUDIO_USER_AGENT   User-Agent persis dari browser yang sudah lolos verifikasi
      AISTUDIO_COOKIE       isi Cookie browser itu (mis. "cf_clearance=...")
      AISTUDIO_IMPERSONATE  auto (default: pakai curl_cffi bila terpasang) | off | chrome / chrome124 / ...
  - challenge_message(r): pesan yang jelas bila respons adalah tantangan bot, bukan penolakan API key.
"""
import os

import requests as _rq

RequestException = _rq.RequestException

_DEFAULT_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/131.0.0.0 Safari/537.36")
_MARKERS = ("just a moment", "cf-chl", "_cf_chl", "challenge-platform", "verify you are human", "verifying you are human",
            "attention required", "enable javascript and cookies", "captcha")


def user_agent():
    return (os.environ.get("AISTUDIO_USER_AGENT") or "").strip() or _DEFAULT_UA


def base_headers():
    """Header ala browser untuk semua permintaan ke gateway (tanpa Authorization / Content-Type)."""
    h = {"User-Agent": user_agent(), "Accept": "application/json, text/plain, */*",
         "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7"}
    ck = (os.environ.get("AISTUDIO_COOKIE") or "").strip()
    if ck:
        h["Cookie"] = ck
    return h


def headers(api_key=None, json_body=True):
    h = base_headers()
    if api_key:
        h["Authorization"] = f"Bearer {api_key}"
    if json_body:
        h["Content-Type"] = "application/json"
    return h


def _impersonation():
    """(modul curl_cffi.requests, nama profil) bila dipakai, selain itu (None, None)."""
    v = (os.environ.get("AISTUDIO_IMPERSONATE") or "auto").strip().lower()
    if v in ("0", "off", "false", "no", "tidak"):
        return None, None
    try:
        from curl_cffi import requests as cr          # opsional: pip install curl_cffi
    except ImportError:
        return None, None
    return cr, ("chrome" if v in ("auto", "1", "on", "true", "yes", "ya") else v)


def _request(method, url, **kw):
    kw["headers"] = {**base_headers(), **(kw.get("headers") or {})}
    cr, profile = _impersonation()
    if cr is None:
        return getattr(_rq, method)(url, **kw)
    try:
        return getattr(cr, method)(url, impersonate=profile, **kw)
    except Exception as e:  # noqa: BLE001  kesalahan jaringan curl_cffi -> jenis yang sama dengan requests (ditangkap pemanggil)
        if type(e).__module__.startswith("curl_cffi"):
            raise _rq.ConnectionError(f"{type(e).__name__}: {e}") from e
        raise


def post(url, **kw):
    return _request("post", url, **kw)


def get(url, **kw):
    return _request("get", url, **kw)


def is_challenge(r):
    """True bila respons adalah halaman verifikasi bot (bukan jawaban API)."""
    try:
        if r.status_code not in (403, 429, 503):
            return False
        if str(r.headers.get("cf-mitigated", "")).lower() == "challenge":
            return True
        ctype = str(r.headers.get("content-type") or "").lower()
        if "json" in ctype:
            return False
        txt = (r.text or "")[:6000].lower()
        return any(m in txt for m in _MARKERS)
    except Exception:  # noqa: BLE001
        return False


def challenge_message(r):
    """Pesan error yang jelas bila `r` tantangan bot; None bila bukan."""
    if not is_challenge(r):
        return None
    return (f"AI Studio meminta verifikasi bot (HTTP {r.status_code}); ini BUKAN API key salah. Coba: "
            "(1) pip install curl_cffi (permintaan meniru sidik TLS browser, otomatis dipakai); "
            "(2) buka aistudio.id di browser sampai lolos verifikasi, lalu salin cookie cf_clearance dan User-Agent browser itu ke .env "
            "sebagai AISTUDIO_COOKIE=... dan AISTUDIO_USER_AGENT=... (cookie berlaku singkat dan terikat ke IP dan User-Agent yang sama); "
            "(3) bila tetap gagal, minta pengelola AI Studio mengecualikan jalur /v1 dari verifikasi bot atau mengizinkan IP server ini.")
