"""Türkçe Vikipedi'den konu ve kaynak metin toplama (yalnızca okuma, hiçbir şey saklanmaz)."""
import html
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


def _pinned_candidates(pinned, rng):
    """Yalnızca belirlenmiş madde adlarından ve Vikipedi kategorilerinden aday üretir (serbest arama yok)."""
    out, seen = [], set()

    def add(pid, title):
        if pid and pid not in seen and not _BAD_TITLE.search(title or ""):
            seen.add(pid)
            out.append({"pageid": pid, "title": title})

    titles = list(pinned.get("titles", []))
    for i in range(0, len(titles), 20):
        data = _api({"action": "query", "titles": "|".join(titles[i:i + 20]), "redirects": 1})
        for p in data.get("query", {}).get("pages", []):
            if not p.get("missing") and not p.get("invalid"):
                add(p.get("pageid"), p.get("title", ""))
    for name in pinned.get("categories", []):
        data = _api({"action": "query", "list": "categorymembers", "cmtitle": "Kategori:" + name,
                     "cmnamespace": 0, "cmtype": "page", "cmlimit": 100})
        for m in data.get("query", {}).get("categorymembers", []):
            add(m.get("pageid"), m.get("title", ""))
    rng.shuffle(out)
    return out


def find_candidates(cat, rng=None, per_seed=20):
    """Kategorinin tohum sözcüklerinden 3'ünü rastgele aratır; uygun büyüklükteki maddeleri döndürür."""
    rng = rng or random
    if cat.get("pinned"):   # Avcılık: serbest arama yerine yalnızca belirlenmiş madde ve kategoriler
        return _pinned_candidates(cat["pinned"], rng)
    min_words = 1500 if cat["person"] else 2000
    out, seen = [], set()
    for seed in rng.sample(cat["seeds"], k=min(3, len(cat["seeds"]))):
        data = _api({"action": "query", "list": "search", "srsearch": seed, "srnamespace": 0,
                     "srlimit": per_seed, "sroffset": rng.randint(0, cat.get("offset_max", 60)), "srprop": "wordcount"})
        for hit in data.get("query", {}).get("search", []):
            pid, title = hit.get("pageid"), hit.get("title", "")
            if pid in seen or hit.get("wordcount", 0) < min_words or _BAD_TITLE.search(title):
                continue
            seen.add(pid)
            out.append({"pageid": pid, "title": title})
    rng.shuffle(out)
    return out


def search_pages(query, min_words=1500, limit=5):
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
    if len(text) < 8000:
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


# ---------- görseller ----------
IMG_WIDTH = 1920          # istenen küçük resim genişliği (orijinal daha küçükse orijinali verilir)
IMG_MAX = 8               # bir makaleye en çok bu kadar görsel
IMG_MIN_W, IMG_MIN_H = 800, 500   # bundan küçük görseller (simge, logo, küçük resim) alınmaz
_IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
_IMG_BAD_NAME = re.compile(r"(flag|bayrak|logo|icon|simge|symbol|signature|imza|stub|ambox|question[_ ]book|"
                           r"commons-|wiki(?:pedia|media|data)|edit-|crystal|nuvola|padlock|folder|"
                           r"portal|increase|decrease|steady|red[_ ]pog|green[_ ]pog|disambig)", re.I)


def _plain(s, limit=140):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(re.sub(r"\s+", " ", s)).strip()
    return (s[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…") if len(s) > limit else s


def pick_images(order, pages, limit=IMG_MAX):
    """order: makaledeki görsel dosya adları (görünme sırasıyla); pages: API'nin 'pages' listesi.
    Yalnızca özgür lisanslı, yeterince büyük ve makul oranlı JPEG/PNG/WebP görselleri sırayla döndürür."""
    by_name = {}
    for p in pages:
        title = p.get("title", "")
        if ":" in title:
            by_name[title.split(":", 1)[1].replace(" ", "_")] = p
    out = []
    for name in order:
        p = by_name.get(name.replace(" ", "_"))
        ii = (p or {}).get("imageinfo") or []
        if not ii:
            continue
        ii = ii[0]
        meta = ii.get("extmetadata") or {}
        val = lambda k: ((meta.get(k) or {}).get("value") or "")
        lic = _plain(val("LicenseShortName"), 40)
        if not lic or re.search(r"fair|non[- ]?free|copyright(?:ed)? (?:by|\()", lic, re.I):
            continue
        if val("NonFree").strip().lower() in ("true", "1", "yes"):
            continue
        w, h = ii.get("width") or 0, ii.get("height") or 0
        if (ii.get("mime") or "") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if w < IMG_MIN_W or h < IMG_MIN_H or not 0.4 <= w / h <= 3.5:
            continue
        url = ii.get("thumburl") or ii.get("url") or ""
        if not url.startswith("https://") or not ii.get("descriptionurl", "").startswith("https://"):
            continue
        tw, th = ii.get("thumbwidth") or w, ii.get("thumbheight") or h
        out.append({"url": url, "width": tw, "height": th, "page": ii["descriptionurl"],
                    "artist": _plain(val("Artist"), 60), "license": lic,
                    "desc": _plain(val("ImageDescription"), 140)})
        if len(out) >= limit:
            break
    return out


def fetch_images(pageid, limit=IMG_MAX):
    """Maddedeki özgür görselleri makale sırasıyla getirir. Hata olursa çağıran taraf boş liste kullanır."""
    data = _api({"action": "parse", "pageid": pageid, "prop": "images"})
    seen, order = set(), []
    for n in (data.get("parse") or {}).get("images", []):
        if n in seen or "|" in n or not n.lower().endswith(_IMG_EXT) or _IMG_BAD_NAME.search(n):
            continue
        seen.add(n)
        order.append(n)
    order = order[:40]
    if not order:
        return []
    info = _api({"action": "query", "titles": "|".join("File:" + n for n in order), "prop": "imageinfo",
                 "iiprop": "url|size|mime|extmetadata", "iiurlwidth": IMG_WIDTH, "redirects": 1,
                 "iiextmetadatafilter": "LicenseShortName|Artist|ImageDescription|NonFree"})
    return pick_images(order, info.get("query", {}).get("pages", []), limit)
