"""Türkçe Vikipedi'den konu ve kaynak metin toplama (yalnızca okuma, hiçbir şey saklanmaz)."""
import random
import re

from . import config, http

API = "https://tr.wikipedia.org/w/api.php"
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
          "Ekim", "Kasım", "Aralık"]
_CUT = re.compile(r"^==\s*(Kaynakça|Dış bağlantılar|Notlar|Ayrıca bakınız|Dipnotlar|Kaynaklar|"
                  r"Konuyla ilgili yayınlar|Ek okumalar|Önemli kaynaklar)\s*==\s*$", re.M | re.I)
_BAD_TITLE = re.compile(r"(listesi|anlam ayrımı|^\d|^kategori:|yüzyıl$)", re.I)
_PERSON = re.compile(r"\((?:[^)]{0,80}\bd\.|\s*\d{3,4}\s*[–—-]\s*\d{0,4}\s*[,)])")


def _api(params):
    return http.get_json(API, {**params, "format": "json", "formatversion": "2"})


def find_candidates(cat, rng=None, per_seed=20):
    """Kategorinin tohum sözcüklerinden 3'ünü rastgele aratır; uygun büyüklükteki maddeleri döndürür."""
    rng = rng or random
    min_words = 800 if cat["person"] else 1200
    out, seen = [], set()
    for seed in rng.sample(cat["seeds"], k=min(3, len(cat["seeds"]))):
        data = _api({"action": "query", "list": "search", "srsearch": seed, "srnamespace": 0,
                     "srlimit": per_seed, "sroffset": rng.randint(0, 60), "srprop": "wordcount"})
        for hit in data.get("query", {}).get("search", []):
            pid, title = hit.get("pageid"), hit.get("title", "")
            if pid in seen or hit.get("wordcount", 0) < min_words or _BAD_TITLE.search(title):
                continue
            seen.add(pid)
            out.append({"pageid": pid, "title": title})
    rng.shuffle(out)
    return out


def search_pages(query, min_words=600, limit=5):
    data = _api({"action": "query", "list": "search", "srsearch": query, "srnamespace": 0,
                 "srlimit": limit, "srprop": "wordcount"})
    return [{"pageid": h["pageid"], "title": h["title"]} for h in data.get("query", {}).get("search", [])
            if h.get("wordcount", 0) >= min_words and not _BAD_TITLE.search(h["title"])]


def fetch_source(pageid, person=False):
    """Maddenin temizlenmiş düz metnini getirir; yetersiz/uygunsuzsa None."""
    data = _api({"action": "query", "pageids": pageid, "prop": "extracts|pageprops|info",
                 "explaintext": 1, "exsectionformat": "wiki", "ppprop": "disambiguation",
                 "inprop": "url", "redirects": 1})
    pages = data.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing") or "disambiguation" in (pages[0].get("pageprops") or {}):
        return None
    page = pages[0]
    text = page.get("extract") or ""
    m = _CUT.search(text)
    if m:
        text = text[:m.start()]
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 3000:
        return None
    if person and not _PERSON.search(text[:500]):
        return None
    if len(text) > config.SOURCE_CHARS:
        cut = text.rfind("\n", 0, config.SOURCE_CHARS)
        text = text[:cut if cut > config.SOURCE_CHARS * 0.6 else config.SOURCE_CHARS]
    return {"pageid": page["pageid"], "title": page["title"], "text": text,
            "url": page.get("fullurl") or f"https://tr.wikipedia.org/?curid={page['pageid']}"}


def today_events(date):
    """'7 Aralık' gibi gün maddesindeki 'Olaylar' bölümünden (yıl, metin) çiftleri."""
    title = f"{date.day} {MONTHS[date.month - 1]}"
    data = _api({"action": "query", "titles": title, "prop": "extracts", "explaintext": 1,
                 "exsectionformat": "wiki", "redirects": 1})
    pages = data.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return []
    text, events, inside = pages[0].get("extract") or "", [], False
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^==\s*[^=].*==$", s):
            inside = bool(re.match(r"^==\s*Olaylar\s*==$", s, re.I))
            continue
        m = inside and re.match(r"^(\d{3,4})\s*[–—-]\s*(.{25,})$", s)
        if m:
            events.append((int(m.group(1)), m.group(2).strip()))
    return events
