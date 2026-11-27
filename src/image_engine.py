"""Görsel motoru (öncelikli kaynak: Wikimedia Commons).

Sıra: (1) maddenin ana görseli  (2) maddedeki diğer görseller  (3) Commons'ta başlıkla arama.
Her aday için: tür, çözünürlük, lisans (license_manager), kullanım kısıtı ve URL erişilebilirliği doğrulanır.
Lisansı belirsiz ya da erişilemeyen görsel ASLA kullanılmaz; görsel bulunamazsa sahte URL üretilmez (None döner).
"""
from __future__ import annotations

import re

from .http_client import HttpClient, HttpError
from .license_manager import classify_image_license, strip_html, _meta
from .text_utils import fold
from .wikipedia_api import WikipediaClient, WikiError

OK_MIME = {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
BAD_NAME = re.compile(r"(?i)(icon|logo|flag|bayrak|symbol|ambox|edit-|question|portal|folder|disambig|stub|"
                      r"commons-|wikidata|pictogram|map[_ ]?pin|blank|\.ogg|\.ogv|\.webm|\.pdf|\.tif)")


def _num(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def evaluate(title: str, info: dict, min_width: int) -> tuple[dict | None, str]:
    """Tek Commons görselini değerlendirir. -> (kayıt | None, ret nedeni)"""
    mime = (info.get("mime") or "").lower()
    if mime not in OK_MIME:
        return None, f"desteklenmeyen tür: {mime}"
    ext = info.get("extmetadata") or {}
    lic = classify_image_license(ext)
    if not lic["ok"]:
        return None, lic["reason"]
    width = _num(info.get("thumbwidth")) or _num(info.get("width"))
    if mime != "image/svg+xml" and _num(info.get("width")) < min_width:
        return None, f"çözünürlük düşük ({_num(info.get('width'))}px)"
    url = info.get("thumburl") or info.get("url")
    if not url or not url.startswith("https://"):
        return None, "geçerli URL yok"
    height = _num(info.get("thumbheight")) or _num(info.get("height"))
    return {
        "file_title": title, "url": url, "width": width, "height": height, "mime": mime,
        "original_url": info.get("url"), "commons_page": info.get("descriptionurl") or "",
        "author": lic["author"], "credit": lic["credit"], "license": lic["short"], "license_url": lic["url"],
        "attribution_required": lic["attribution_required"],
        "description_source": strip_html(_meta(ext, "ImageDescription"))[:300],
        "date": _meta(ext, "DateTimeOriginal"),
    }, ""


class ImageEngine:
    def __init__(self, wiki: WikipediaClient, http: HttpClient, settings: dict, log=print):
        self.wiki, self.http, self.s, self.log = wiki, http, settings["images"], log

    def _candidates(self, dossier: dict) -> list[str]:
        names = []
        if dossier.get("pageimage"):
            names.append("File:" + dossier["pageimage"].replace("_", " "))
        for t in dossier.get("images") or []:
            if not BAD_NAME.search(t) and t not in names:
                names.append(t)
        return names[: int(self.s["max_candidates"])]

    def _score(self, rec: dict, title: str, dossier: dict, primary: bool, searched: bool) -> float:
        sc = 100.0 if primary else 0.0
        sc += min(rec["width"], 2000) / 100.0
        sc += 3.0 if rec["mime"] == "image/jpeg" else 0.0
        if searched:   # arama sonucu: konuyla ilgisi başlık/açıklamada geçmeli
            keys = {fold(dossier["title"]), fold(dossier.get("en_title") or "")} - {""}
            hay = fold(title + " " + rec["description_source"])
            sc += 40.0 if any(k and k in hay for k in keys) else -1000.0
        return sc

    def find(self, dossier: dict) -> tuple[dict | None, list[str]]:
        """-> (görsel kaydı | None, ret günlüğü)"""
        rejected: list[str] = []
        min_w = int(self.s["min_width"])
        pool: list[tuple[float, dict]] = []
        names = self._candidates(dossier)
        try:
            infos = self.wiki.commons_imageinfo(names, int(self.s["preferred_width"])) if names else {}
        except (WikiError, HttpError) as e:
            rejected.append(f"commons sorgusu başarısız: {e}")
            infos = {}
        for i, n in enumerate(names):
            info = infos.get(n)
            if not info:
                rejected.append(f"{n}: Commons'ta yok (yerel/serbest olmayan olabilir)")
                continue
            rec, why = evaluate(n, info, min_w)
            if rec:
                pool.append((self._score(rec, n, dossier, i == 0 and bool(dossier.get("pageimage")), False), rec))
            else:
                rejected.append(f"{n}: {why}")
        if not pool:    # son çare: Commons araması
            for q in [dossier.get("en_title"), dossier["title"]]:
                if not q:
                    continue
                try:
                    found = self.wiki.commons_search(q, 12, int(self.s["preferred_width"]))
                except (WikiError, HttpError) as e:
                    rejected.append(f"commons araması başarısız: {e}")
                    continue
                for n, info in found.items():
                    if BAD_NAME.search(n):
                        continue
                    rec, why = evaluate(n, info, min_w)
                    if rec:
                        sc = self._score(rec, n, dossier, False, True)
                        if sc > 0:
                            pool.append((sc, rec))
                    else:
                        rejected.append(f"{n}: {why}")
                if pool:
                    break
        for _, rec in sorted(pool, key=lambda x: -x[0]):
            if not self.s.get("check_url", True):
                return rec, rejected
            chk = self.http.head_ok(rec["url"])
            if chk["ok"] and chk["content_type"].startswith("image/"):
                rec["url_checked"] = True
                return rec, rejected
            rejected.append(f"{rec['file_title']}: URL erişilemedi (HTTP {chk['status']})")
        return None, rejected
