"""Standart kütüphane ile küçük HTTP yardımcıları."""
import gzip
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

_REPO = os.environ.get("GITHUB_REPOSITORY", "")
UA = "WikipediaPremiumRSS/2.0 (https://github.com/%s; RSS uretim motoru)" % (_REPO or "local")


class _KeepMethodRedirect(urllib.request.HTTPRedirectHandler):
    """POST yönlendirmesinde yöntemi ve gövdeyi korur (curl -L gibi). Varsayılan davranış 301/302/303'te
    POST'u gövdesiz GET'e çevirir; Bazı servislerde bu, gövdesiz/yanlış bir yanıta yol açar."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.data is None or code not in (301, 302, 303, 307, 308):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        hdrs = dict(req.header_items())
        if urllib.parse.urlparse(newurl).netloc != urllib.parse.urlparse(req.full_url).netloc:
            hdrs = {k: v for k, v in hdrs.items() if k.lower() != "authorization"}  # anahtar başka sunucuya sızmasın
        return urllib.request.Request(newurl, data=req.data, headers=hdrs, method=req.get_method(),
                                      origin_req_host=req.origin_req_host, unverifiable=True)


_OPENER = urllib.request.build_opener(_KeepMethodRedirect)


class HttpError(Exception):
    """status: HTTP kodu; -1 = ağ/zaman aşımı/bozuk yanıt (geçici hata)."""

    def __init__(self, status, message="", retry_after=None):
        super().__init__(f"HTTP {status}: {message}"[:300])
        self.status = status
        self.retry_after = retry_after


def request(url, data=None, headers=None, timeout=30):
    hdrs = {"User-Agent": UA, "Accept-Encoding": "identity"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        ra = e.headers.get("Retry-After") if e.headers else None
        try:
            ra = float(ra) if ra is not None else None
        except ValueError:
            ra = None
        body = ""
        try:
            body = e.read(200).decode("utf-8", "replace")
        except Exception:
            pass
        raise HttpError(e.code, body, ra)
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:
        raise HttpError(-1, str(e))


def get_json(url, params=None, timeout=30, tries=6):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for attempt in range(tries):
        wait = 1.5 * (attempt + 1)
        try:
            return json.loads(request(url, timeout=timeout).decode("utf-8"))
        except ValueError as e:
            last = HttpError(-1, f"bozuk JSON: {e}")
        except HttpError as e:
            last = e
            if e.status not in (-1, 429, 500, 502, 503, 504):
                break
            if e.status == 429:  # Vikipedi hız sınırı: Retry-After'a uy, yoksa artan bekleme
                wait = min(max(e.retry_after or 0, 3 * 2 ** attempt), 30)
        if attempt < tries - 1:
            time.sleep(wait)
    raise last


def _snippet(raw, limit=120):
    return " ".join(raw[:limit].decode("utf-8", "replace").split())


def parse_json_body(raw):
    """Boş, BOM'lu, gzip'li ya da başında/sonunda ek metin olan gövdeleri de tolere eden JSON ayrıştırıcı."""
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    text = raw.decode("utf-8-sig", "replace").strip()
    if not text:
        raise ValueError("boş yanıt gövdesi")
    try:
        return json.loads(text)
    except ValueError:
        start = text.find("{")
        if start < 0:
            raise
        return json.JSONDecoder().raw_decode(text[start:])[0]


def post_json(url, payload, headers, timeout=120):
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    hdrs.update(headers)
    raw = request(url, data=json.dumps(payload).encode("utf-8"), headers=hdrs, timeout=timeout)
    try:
        return parse_json_body(raw)
    except ValueError as e:
        raise HttpError(-1, f"bozuk JSON: {e}; {len(raw)} bayt: {_snippet(raw)!r}")
