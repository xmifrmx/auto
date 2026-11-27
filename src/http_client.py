"""Ortak HTTP istemcisi (yalnızca standart kütüphane).

* Zaman aşımı, üstel geri çekilme ve Retry-After desteğiyle kontrollü yeniden deneme.
* Çalışma başına istek bütçesi (gereksiz API isteklerini sınırlar).
* Günlüklerde API anahtarı sızmasın diye URL'ler maskelenir.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

TRANSIENT = (429, 500, 502, 503, 504)
_SECRET_Q = re.compile(r"(?i)([?&](?:api_key|key|token|access_token)=)[^&]+")


class HttpError(RuntimeError):
    def __init__(self, msg: str, status: int | None = None, transient: bool = False):
        super().__init__(msg)
        self.status, self.transient = status, transient


class BudgetExceeded(HttpError):
    pass


def safe_url(url: str) -> str:
    return _SECRET_Q.sub(r"\1***", url)


_SECRET_BODY = re.compile(r"(?i)(sk-|key[-_ ]?|bearer )[\w*.\-]{4,}")


def error_reason(err) -> str:
    """HTTP hata gövdesinden kısa, anahtar içermeyen neden (tanı için)."""
    try:
        raw = err.read()[:2000].decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""
    try:
        d = json.loads(raw)
        e = d.get("error", d) if isinstance(d, dict) else d
        raw = (e.get("message") or e.get("code") or str(e)) if isinstance(e, dict) else str(e)
    except ValueError:
        pass
    return _SECRET_BODY.sub("***", " ".join(str(raw).split()))[:220]


def _retry_after(err) -> int | None:
    try:
        return int(err.headers.get("Retry-After"))
    except (TypeError, ValueError, AttributeError):
        return None


class HttpClient:
    def __init__(self, user_agent: str, *, opener=None, sleep=time.sleep, timeout: float = 25, retries: int = 4,
                 pause: float = 0.1, max_requests: int = 0):
        self.user_agent = user_agent
        self.open = opener or urllib.request.urlopen
        self.sleep, self.timeout, self.retries, self.pause = sleep, timeout, retries, pause
        self.max_requests = max_requests
        self.count = 0

    # ------------------------------------------------------------ çekirdek
    def request(self, method: str, url: str, *, params: dict | None = None, headers: dict | None = None,
                data: bytes | None = None, timeout: float | None = None, retries: int | None = None):
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
        hdrs = {"User-Agent": self.user_agent, "Accept": "*/*"}
        hdrs.update(headers or {})
        retries = self.retries if retries is None else retries
        last, last_status = None, None
        for n in range(retries + 1):
            if self.max_requests and self.count >= self.max_requests:
                raise BudgetExceeded("çalışma başına HTTP istek bütçesi doldu")
            self.count += 1
            wait = 2 ** n
            try:
                req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
                with self.open(req, timeout=timeout or self.timeout) as r:
                    body = r.read()
                    status = getattr(r, "status", None) or r.getcode()
                    rh = r.headers
                self.sleep(self.pause)
                return status, rh, body
            except urllib.error.HTTPError as e:
                why = error_reason(e)
                if e.code not in TRANSIENT:
                    raise HttpError(f"HTTP {e.code}: {safe_url(url)[:200]}" + (f" — {why}" if why else ""), status=e.code)
                last, last_status, wait = f"HTTP {e.code}" + (f" — {why}" if why else ""), e.code, _retry_after(e) or wait
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = str(getattr(e, "reason", e))
            if n < retries:
                self.sleep(min(wait, 30))
        raise HttpError(f"yanıt alınamadı ({last}): {safe_url(url)[:200]}", status=last_status, transient=True)

    # ------------------------------------------------------------ kolaylıklar
    def get_json(self, url: str, params: dict | None = None, headers: dict | None = None, **kw):
        h = {"Accept": "application/json"}
        h.update(headers or {})
        _, _, body = self.request("GET", url, params=params, headers=h, **kw)
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError:
            raise HttpError(f"geçersiz JSON yanıtı: {safe_url(url)[:200]}", transient=True)

    def post_json(self, url: str, payload: dict, headers: dict | None = None, **kw):
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        h.update(headers or {})
        _, _, body = self.request("POST", url, headers=h, data=json.dumps(payload).encode("utf-8"), **kw)
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError:
            snippet = " ".join(body.decode("utf-8", "replace").split())[:160]      # tanı için yanıtın başı
            raise HttpError(f"geçersiz JSON yanıtı (POST): {snippet or 'boş yanıt'}", transient=True)

    def head_ok(self, url: str) -> dict:
        """Görsel gibi kaynakların erişilebilirliğini doğrular. -> {'ok', 'status', 'content_type'}"""
        for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-1023"})):
            try:
                status, hdrs, _ = self.request(method, url, headers=extra, retries=1, timeout=20)
                ctype = (hdrs.get("Content-Type") or "").split(";")[0].strip().lower()
                return {"ok": status in (200, 206), "status": status, "content_type": ctype}
            except HttpError as e:
                if method == "HEAD" and e.status in (403, 405, 501):
                    continue
                return {"ok": False, "status": e.status, "content_type": ""}
        return {"ok": False, "status": None, "content_type": ""}
