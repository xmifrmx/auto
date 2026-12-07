"""Wikipedia (Vikipedi) MediaWiki API istemcisi.

Tek bir sayfa için toplanan bilgiler: başlık, sayfa kimliği, tam düz metin (bölüm başlıklarıyla),
kategoriler, görseller, dış bağlantılar (kaynakça), son revizyon kimliği ve tarihi, dil, URL,
oluşturulma bilgisi, Wikidata öğesi ve İngilizce karşılığı.

Uzun sayfalarda API'nin döndürdüğü `continue` belirteçleri sonuna kadar izlenir.
"""
from __future__ import annotations

import time

from .http_client import HttpClient, HttpError

MAX_CONTINUES = 40
BATCH = 50


class WikiError(RuntimeError):
    pass


class WikipediaClient:
    def __init__(self, http: HttpClient, *, lang: str = "tr", api: str | None = None,
                 commons_api: str | None = None, sleep=time.sleep, log=print):
        self.http, self.lang, self.sleep, self.log = http, lang, sleep, log
        self.api_url = api or f"https://{lang}.wikipedia.org/w/api.php"
        self.commons_url = commons_api or "https://commons.wikimedia.org/w/api.php"

    # ------------------------------------------------------------ çekirdek
    def api(self, params: dict, base: str | None = None) -> dict:
        q = {"format": "json", "formatversion": "2", "maxlag": "5"}
        q.update(params)
        for attempt in range(4):
            data = self.http.get_json(base or self.api_url, params=q)
            err = data.get("error") if isinstance(data, dict) else None
            if not err:
                return data
            if err.get("code") == "maxlag" and attempt < 3:
                self.sleep(5 * (attempt + 1))
                continue
            raise WikiError(f"{err.get('code')}: {err.get('info')}")
        raise WikiError("maxlag: sunucu meşgul")

    def query_all(self, params: dict, base: str | None = None) -> dict:
        """`continue` belirteçlerini izleyerek sayfa verilerini birleştirir. -> {pageid|title: sayfa}

        Korumalar: aynı belirteç tekrar gelirse döngü kesilir; sunucu aynı metni her devamda yeniden
        gönderirse metin çoğaltılmaz ve metin devamı bırakılır; üst sınır MAX_CONTINUES."""
        p = dict(params)
        acc: dict = {}
        ext_cont, drop_ex, prev = False, False, None
        for _ in range(MAX_CONTINUES):
            data = self.api(p, base)
            for page in (data.get("query") or {}).get("pages", []):
                cur = acc.setdefault(page.get("pageid") or page.get("title"), {})
                for k, v in page.items():
                    if isinstance(v, list):
                        cur.setdefault(k, []).extend(v)
                    elif k == "extract" and k in cur:
                        if ext_cont and v and v not in cur[k]:
                            cur[k] += v
                        elif v and v in cur[k]:
                            drop_ex = True          # aynı metin yeniden geldi: metin devamı yok say
                    elif isinstance(v, dict):
                        cur.setdefault(k, {}).update(v)
                    else:
                        cur[k] = v
            cont = dict(data.get("continue") or {})
            if drop_ex:
                cont.pop("excontinue", None)
            if not cont or set(cont) <= {"continue"}:
                return acc
            if cont == prev:
                self.log("::warning::API aynı devam belirtecini tekrarladı; döngü kesildi")
                return acc
            prev = cont
            ext_cont = "excontinue" in cont
            for k in [k for k in p if k.endswith("continue") and k not in cont]:
                p.pop(k)
            p.update(cont)
        self.log(f"::warning::devam belirteci sınırı ({MAX_CONTINUES}) aşıldı; sonuç kısmi olabilir")
        return acc

    # ------------------------------------------------------------ keşif
    def search(self, query: str, limit: int = 50, offset: int = 0) -> list[dict]:
        out: list[dict] = []
        while len(out) < limit:
            d = self.api({"action": "query", "list": "search", "srsearch": query, "srnamespace": "0",
                          "srlimit": str(min(50, limit - len(out))), "srprop": "size|wordcount",
                          "sroffset": str(offset)})
            res = (d.get("query") or {}).get("search", [])
            out += res
            nxt = (d.get("continue") or {}).get("sroffset")
            if not res or nxt is None:
                break
            offset = nxt
        return out[:limit]

    def page_links(self, title: str, max_total: int = 800) -> list[dict]:
        """Bir sayfanın (ör. "6 Aralık") ana ad alanındaki bağlantıları. -> [{'title': ...}]"""
        acc = self.query_all({"action": "query", "prop": "links", "titles": title, "plnamespace": "0",
                              "pllimit": "max", "redirects": "1"})
        out: list[dict] = []
        for page in acc.values():
            out += [{"title": l["title"]} for l in page.get("links", []) if l.get("title")]
        return out[:max_total]

    def category_members(self, category: str, max_total: int = 300) -> list[dict]:
        name = category if ":" in category else f"Kategori:{category}"
        out: list[dict] = []
        cont: dict = {}
        for _ in range(MAX_CONTINUES):
            d = self.api({"action": "query", "list": "categorymembers", "cmtitle": name, "cmnamespace": "0",
                          "cmtype": "page", "cmlimit": "100", **cont})
            out += (d.get("query") or {}).get("categorymembers", [])
            cont = d.get("continue") or {}
            if not cont or len(out) >= max_total:
                break
        return out[:max_total]

    def page_infos(self, titles: list[str]) -> dict:
        """Başlık listesi için hafif bilgi (kimlik, revizyon, boyut, anlam ayrımı/yönlendirme/yok)."""
        out: dict = {}
        for i in range(0, len(titles), BATCH):
            pages = self.query_all({"action": "query", "titles": "|".join(titles[i:i + BATCH]),
                                    "prop": "info|pageprops|revisions", "ppprop": "disambiguation|wikibase_item",
                                    "rvprop": "ids|timestamp|size", "inprop": "url"})
            for p in pages.values():
                rev = (p.get("revisions") or [{}])[0]
                pp = p.get("pageprops") or {}
                out[p.get("title")] = {
                    "pageid": p.get("pageid"), "title": p.get("title"), "missing": bool(p.get("missing")),
                    "redirect": bool(p.get("redirect")), "disambiguation": "disambiguation" in pp,
                    "wikibase_item": pp.get("wikibase_item"), "length": p.get("length") or rev.get("size") or 0,
                    "revid": rev.get("revid"), "timestamp": rev.get("timestamp"), "url": p.get("fullurl"),
                }
        return out

    # ------------------------------------------------------------ tam sayfa
    def fetch_page(self, title: str) -> dict:
        base = {"action": "query", "titles": title, "redirects": "1"}
        # 1) metin ve temel bilgiler
        pages = self.query_all({**base,
            "prop": "extracts|info|pageprops|pageimages|langlinks|revisions", "explaintext": "1",
            "exsectionformat": "wiki", "inprop": "url", "ppprop": "disambiguation|wikibase_item",
            "piprop": "name|original", "lllang": "en", "lllimit": "max", "rvprop": "ids|timestamp|size"})
        if not pages:
            raise WikiError(f"sayfa alınamadı: {title}")
        p = next(iter(pages.values()))
        if p.get("missing") or not p.get("extract"):
            raise WikiError(f"sayfa yok ya da boş: {title}")
        # 2) liste özellikleri ayrı istekler (her biri kendi devam belirteciyle; metin yeniden gelmez)
        lists: dict = {}
        for prop, extra in (("categories", {"clshow": "!hidden", "cllimit": "max"}),
                            ("extlinks", {"ellimit": "max"}), ("images", {"imlimit": "max"})):
            try:
                got = self.query_all({**base, "prop": prop, **extra})
                lists.update(next(iter(got.values()), {}))
            except WikiError as e:
                self.log(f"::warning::{prop} alınamadı ({title}): {e}")
        rev = (p.get("revisions") or [{}])[0]
        pp = p.get("pageprops") or {}
        ll = p.get("langlinks") or []
        links = []
        for e in lists.get("extlinks") or []:
            u = e.get("url") if isinstance(e, dict) else e
            if u and u not in links:
                links.append(u)
        return {
            "title": p["title"], "pageid": p["pageid"], "lang": self.lang, "url": p.get("fullurl") or "",
            "revid": rev.get("revid"), "updated": rev.get("timestamp") or p.get("touched"),
            "length": p.get("length") or rev.get("size") or 0, "text": p["extract"],
            "categories": [c["title"] for c in lists.get("categories") or [] if c.get("title")],
            "images": [i["title"] for i in lists.get("images") or [] if i.get("title")],
            "pageimage": p.get("pageimage"), "pageimage_original": p.get("original"),
            "wikibase_item": pp.get("wikibase_item"), "disambiguation": "disambiguation" in pp,
            "redirect": bool(p.get("redirect")),
            "en_title": ll[0]["title"] if ll else "", "external_links": links,
        }

    def creation_info(self, pageid: int) -> dict:
        try:
            pages = self.query_all({"action": "query", "pageids": str(pageid), "prop": "revisions",
                                    "rvdir": "newer", "rvlimit": "1", "rvprop": "timestamp|user"})
            rev = (next(iter(pages.values())).get("revisions") or [{}])[0]
            return {"created": rev.get("timestamp", ""), "created_by": rev.get("user", "")}
        except (WikiError, HttpError, StopIteration):
            return {"created": "", "created_by": ""}

    def rights(self) -> dict:
        """Sitenin içerik lisansı (Vikipedi için CC BY-SA 4.0)."""
        try:
            d = self.api({"action": "query", "meta": "siteinfo", "siprop": "rightsinfo"})
            r = (d.get("query") or {}).get("rightsinfo") or {}
            if r.get("url"):
                return {"text": r.get("text") or "", "url": r["url"]}
        except (WikiError, HttpError):
            pass
        return {"text": "Creative Commons Attribution-ShareAlike 4.0",
                "url": "https://creativecommons.org/licenses/by-sa/4.0/"}

    def latest_revisions(self, titles: list[str]) -> dict:
        """Güncelleme taraması için: başlık -> {revid, length}."""
        return {t: {"revid": v["revid"], "length": v["length"], "pageid": v["pageid"]}
                for t, v in self.page_infos(titles).items() if not v["missing"]}

    # ------------------------------------------------------------ Commons
    def commons_imageinfo(self, file_titles: list[str], width: int = 1200) -> dict:
        out: dict = {}
        for i in range(0, len(file_titles), BATCH):
            pages = self.query_all({
                "action": "query", "titles": "|".join(file_titles[i:i + BATCH]), "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata", "iiurlwidth": str(width),
                "iiextmetadatalanguage": "tr"}, base=self.commons_url)
            for p in pages.values():
                if p.get("imageinfo"):
                    out[p["title"]] = p["imageinfo"][0]
        return out

    def commons_search(self, query: str, limit: int = 12, width: int = 1200) -> dict:
        d = self.api({"action": "query", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
                      "gsrnamespace": "6", "gsrlimit": str(limit), "prop": "imageinfo",
                      "iiprop": "url|size|mime|extmetadata", "iiurlwidth": str(width),
                      "iiextmetadatalanguage": "tr"}, base=self.commons_url)
        out = {}
        for p in (d.get("query") or {}).get("pages", []):
            if p.get("imageinfo"):
                out[p["title"]] = p["imageinfo"][0]
        return out
