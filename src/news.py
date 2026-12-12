"""Haber akışı: BirGün RSS -> özgün, SEO uyumlu haber makalesi -> /makale/{gundem,spor,teknoloji}/rss.xml.

Tek durum kaynağı, depodaki (ya da yayındaki) önceki rss.xml dosyalarıdır; JSON/TXT/veri tabanı/ek klasör yoktur.
Haber metni yalnızca yapay zekâ servisiyle (GEMINI/GROQ/OPENROUTER anahtarı) yazılır. Anahtar yoksa kaynak metin
kopyalanmaz, hiçbir şey yayınlanmaz ve mevcut akışlar olduğu gibi kalır.
"""
import hashlib
import html
import json
import os
import re
import sys
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

from . import article, config, feed, http, llm, news_local


def log(msg):
    print(msg, flush=True)


# ============================================================ kaynak RSS okuma
_MEDIA = "{http://search.yahoo.com/mrss/}"
_CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
_DC_DATE = "{http://purl.org/dc/elements/1.1/}date"
_ATOM = "{http://www.w3.org/2005/Atom}"
_XML_ENT = {"amp", "lt", "gt", "quot", "apos"}
_ENT = re.compile(r"&([A-Za-z][A-Za-z0-9]*);")


def _sanitize_xml(raw):
    """Bozuk karakterleri ve XML'de tanımsız adlandırılmış varlıkları (&nbsp; gibi) düzeltir."""
    text = raw.decode("utf-8-sig", "replace") if isinstance(raw, bytes) else raw

    def fix(m):
        return m.group(0) if m.group(1) in _XML_ENT else html.escape(html.unescape(m.group(0)), quote=False)

    text = _ENT.sub(fix, feed.clean(text))
    text = re.sub(r"^<\?xml[^>]*\?>", "", text.lstrip())
    return text.encode("utf-8")


def _load_xml(raw):
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        return ET.fromstring(_sanitize_xml(raw))


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in ("p", "br", "div", "li", "h2", "h3"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def strip_html(s):
    p = _Text()
    try:
        p.feed(s or "")
        p.close()
    except Exception:
        return re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", "".join(p.parts))).strip()


def canonical(url):
    u = urlparse((url or "").strip())
    return f"{u.scheme.lower()}://{u.netloc.lower()}{u.path.rstrip('/')}" if u.scheme and u.netloc else ""


def _date(text):
    text = (text or "").strip()
    if not text:
        return None
    try:
        d = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=config.TR_TZ)


def _img_ok(url):
    return bool(url) and url.startswith(("http://", "https://")) and not url.lower().endswith((".svg", ".gif"))


def _safe_url(url):
    return quote(url.strip(), safe=":/?&=%#@+,;~!$'()*[]")


def parse_source(raw, base=""):
    """RSS 2.0 ya da Atom kaynağından haber listesi; akış değilse (HTML dizin sayfası) None döner."""
    try:
        root = _load_xml(raw)
    except ET.ParseError:
        return None
    entries = root.findall("./channel/item") or root.findall(f"{_ATOM}entry")
    if not entries and root.tag not in ("rss", f"{_ATOM}feed", "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}RDF"):
        return None
    out = []
    for it in entries:
        def g(*tags):
            for t in tags:
                v = it.findtext(t)
                if v and v.strip():
                    return v.strip()
            return ""

        link = g("link")
        if not link:
            a = it.find(f"{_ATOM}link")
            link = (a.get("href") if a is not None else "") or ""
        link = urljoin(base, link)
        img = ""
        for el in it.iter():
            if el.tag in (f"{_MEDIA}content", f"{_MEDIA}thumbnail", "enclosure") and el.get("url"):
                typ = (el.get("type") or el.get("medium") or "image").lower()
                if "image" in typ or el.tag.endswith("thumbnail"):
                    img = el.get("url").strip()
                    break
        out.append({"title": strip_html(g("title", f"{_ATOM}title")), "link": link,
                    "desc": strip_html(g("description", f"{_ATOM}summary")),
                    "body": strip_html(g(_CONTENT, f"{_ATOM}content")),
                    "pub": _date(g("pubDate", _DC_DATE, f"{_ATOM}published", f"{_ATOM}updated")),
                    "tags": [strip_html(c.text) for c in it.findall("category") if c.text],
                    "image": img if _img_ok(img) else ""})
    return [e for e in out if e["title"] and canonical(e["link"])]


def discover_feeds(raw, base):
    """Dizin (HTML) sayfasındaki RSS bağlantılarını bulur; yalnızca aynı sitedeki /rss yolları."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    host = urlparse(base).netloc
    found = []
    for h in re.findall(r'href=["\']([^"\'#]+)["\']', text):
        u = urljoin(base, html.unescape(h))
        pu = urlparse(u)
        if pu.netloc == host and "/rss" in pu.path.lower() and u not in found and u.rstrip("/") != base.rstrip("/"):
            found.append(u)
    return found[:6]


def _fetch_source(url):
    """Önce tarayıcı benzeri UA, 403/406/429 gelirse ikinci bir UA ile bir kez daha dener."""
    last = None
    for ua in (config.NEWS_UA, config.NEWS_UA_ALT):
        try:
            return http.request(url, headers={"User-Agent": ua, "Accept-Language": "tr-TR,tr;q=0.9",
                                              "Accept": "application/rss+xml, application/xml, text/xml, */*"},
                                timeout=config.NEWS_FETCH_TIMEOUT)
        except http.HttpError as e:
            last = e
            if e.status not in (403, 406, 429):
                break
    raise last


def fetch_source_items(sources, fetch=None):
    fetch = fetch or _fetch_source
    items, seen, queue, done = [], set(), list(sources), set()
    while queue:
        url = queue.pop(0)
        if url in done:
            continue
        done.add(url)
        try:
            raw = fetch(url)
        except http.HttpError as e:
            log(f"::warning::kaynak okunamadı {url} ({e.status})")
            continue
        parsed = parse_source(raw, url)
        if parsed is None:
            more = [u for u in discover_feeds(raw, url) if u not in done]
            log(f"[kaynak] {url} akış değil; {len(more)} RSS bağlantısı bulundu")
            queue.extend(more)
            continue
        log(f"[kaynak] {url}: {len(parsed)} haber")
        for it in parsed:
            key = canonical(it["link"])
            if key not in seen:
                seen.add(key)
                items.append(it)
    return items


# ============================================================ sınıflandırma
_SKIP_PATHS = ("/yazi/", "/yazar/", "/yazarlar", "/kose", "/galeri", "/foto-galeri", "/karikatur")


def _fold(s):
    return re.sub(r"[^a-z0-9]+", " ", config.slugify(s).replace("-", " ")).strip()


_SPORT_TAGS = {"spor", "futbol", "basketbol", "voleybol", "super lig", "transfer", "formula 1", "tenis", "olimpiyat"}
_TECH_TAGS = {"teknoloji", "bilim teknoloji", "bilim ve teknoloji", "teknoloji bilim", "bilisim", "bilim", "internet",
              "yapay zeka", "mobil", "oyun", "uzay"}
_OTHER_TAGS = {"gundem", "ekonomi", "dunya", "politika", "kultur sanat", "kultur", "yasam", "saglik", "egitim",
               "emek", "cevre", "ropörtaj", "roportaj", "yerel", "magazin", "medya", "hukuk", "kadin", "turkiye"}
_SPORT_WORDS = ("maç", "mac", "süper lig", "super lig", "şampiyon", "transfer", "teknik direktör", "futbolcu", "gol",
                "galatasaray", "fenerbahçe", "beşiktaş", "trabzonspor", "basketbol", "voleybol", "milli takım",
                "uefa", "fifa", "tff", "lig", "hakem", "kulüp", "antrenör", "olimpiyat", "turnuva", "stadyum")
_TECH_WORDS = ("yapay zekâ", "yapay zeka", "teknoloji", "yazılım", "akıllı telefon", "uygulama", "siber", "iphone",
               "android", "google", "apple", "microsoft", "openai", "chatgpt", "robot", "uzay", "nasa", "işlemci",
               "algoritma", "internet", "sosyal medya", "elektrikli araç", "tesla", "veri sızıntısı", "bilişim")


def _hits(text, words):
    low = article.tr_lower(text)
    return sum(1 for w in words if re.search(r"(?<![a-zçğıöşü0-9])" + re.escape(w), low))


def classify(item):
    """'spor' | 'teknoloji' | 'gundem'. Önce RSS kategorisi ve URL yolu, sonra başlıktaki anahtar sözcükler."""
    tokens = {_fold(t) for t in item.get("tags", [])}
    path = [seg for seg in urlparse(item["link"]).path.lower().split("/") if seg]
    tokens |= {_fold(s) for s in path[:-1]}  # son parça haberin kendi slug'ı
    if tokens & _SPORT_TAGS:
        return "spor"
    if tokens & _TECH_TAGS:
        return "teknoloji"
    if tokens & {_fold(t) for t in _OTHER_TAGS}:
        return "gundem"
    s, t = _hits(item["title"], _SPORT_WORDS), _hits(item["title"], _TECH_WORDS)
    d = _hits(item["desc"], _SPORT_WORDS), _hits(item["desc"], _TECH_WORDS)
    if s + d[0] >= 2 and s >= 1:
        return "spor"
    if t + d[1] >= 2 and t >= 1:
        return "teknoloji"
    return "gundem"


def skip_item(item):
    path = urlparse(item["link"]).path.lower() + "/"
    return any(p in path for p in _SKIP_PATHS)


# ============================================================ haber sayfasından bilgi çıkarma
_YT = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?(?:[^\"'#]*&)?v=)|youtu\.be/)([A-Za-z0-9_-]{11})")
_VIMEO = re.compile(r"player\.vimeo\.com/video/(\d{6,12})")
_BOILER = ("abone ol", "tüm hakları saklıdır", "takip edin", "bültenimize", "çerez", "yorum yap", "paylaş",
           "whatsapp", "telegram", "reklam", "birgün+", "üye ol", "giriş yap", "okumaya devam", "ilginizi çekebilir")


def video_from(url):
    """Yalnızca YouTube/Vimeo kimliği kabul edilir; iframe adresi kimlikten yeniden kurulur."""
    m = _YT.search(url or "")
    if m:
        return f"https://www.youtube-nocookie.com/embed/{m.group(1)}"
    m = _VIMEO.search(url or "")
    return f"https://player.vimeo.com/video/{m.group(1)}" if m else ""


class _Page(HTMLParser):
    def __init__(self, strict=True):
        super().__init__(convert_charrefs=True)
        self.skip_tags = ("style", "nav", "footer", "aside", "form", "header", "noscript") if strict else ("style", "noscript")
        self.meta, self.paras, self.ld, self.iframes = {}, [], [], []
        self.stack, self.skip, self.in_article, self.cur, self.in_ld, self.ld_buf = [], 0, 0, None, False, []
        self.art_paras, self.art_iframes = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k and a.get("content") and k not in self.meta:
                self.meta[k] = a["content"].strip()
        elif tag == "script":
            if (a.get("type") or "").lower() == "application/ld+json":
                self.in_ld, self.ld_buf = True, []
            else:
                self.skip += 1
        elif tag in self.skip_tags:
            self.skip += 1
        elif tag == "article":
            self.in_article += 1
        elif tag == "iframe":
            if not self.skip:
                src = a.get("src") or a.get("data-src") or ""
                (self.art_iframes if self.in_article else self.iframes).append(src)
        elif tag == "p" and not self.skip:
            self._flush()  # kapanış etiketi olmayan <p> bir öncekini bitirir
            self.cur = []

    def handle_endtag(self, tag):
        if tag == "script":
            if self.in_ld:
                self.ld.append("".join(self.ld_buf))
                self.in_ld = False
            elif self.skip:
                self.skip -= 1
        elif tag in self.skip_tags and self.skip:
            self.skip -= 1
        elif tag == "article" and self.in_article:
            self._flush()
            self.in_article -= 1
        elif tag == "p":
            self._flush()

    def _flush(self):
        if self.cur is not None:
            t = re.sub(r"\s+", " ", "".join(self.cur)).strip()
            if t:
                (self.art_paras if self.in_article else self.paras).append(t)
            self.cur = None

    def handle_data(self, data):
        if self.in_ld:
            self.ld_buf.append(data)
        elif self.cur is not None and not self.skip:
            self.cur.append(data)


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _good_para(p):
    low = article.tr_lower(p)
    return len(p) >= 40 and not any(b in low for b in _BOILER)


def _parse_page(page_html, strict):
    pg = _Page(strict)
    try:
        pg.feed(page_html)
        pg.close()
        pg._flush()
    except Exception:
        pass
    return pg


def extract_page(page_html):
    """Haber sayfasından metin, görsel ve video çıkarır: {'text', 'image', 'image_w', 'image_h', 'video'}."""
    pg = _parse_page(page_html, True)
    loose = None
    if len(" ".join(pg.art_paras or pg.paras)) < config.NEWS_MIN_SOURCE_CHARS and not any("articleBody" in b for b in pg.ld):
        loose = _parse_page(page_html, False)  # kapanmamış menü/üst bilgi etiketi metni yutmuş olabilir; yalnızca metin için
    body, video = "", ""
    for blob in pg.ld:
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        for n in _walk(data):
            ab = n.get("articleBody")
            if isinstance(ab, str) and len(strip_html(ab)) > len(body):
                body = strip_html(ab)
            if not video and str(n.get("@type", "")).lower() == "videoobject":
                video = video_from(str(n.get("embedUrl") or n.get("contentUrl") or ""))
    paras = [p for p in ((loose or pg).art_paras or (loose or pg).paras) if _good_para(p)]
    html_body = "\n\n".join(paras)
    if len(html_body) > len(body):
        body = html_body
    if not video:
        for src in pg.art_iframes + [pg.meta.get("og:video:url", ""), pg.meta.get("og:video", "")]:
            video = video_from(src)
            if video:
                break
    img = pg.meta.get("og:image") or pg.meta.get("twitter:image") or ""
    num = lambda k: int(pg.meta[k]) if pg.meta.get(k, "").isdigit() else 0
    return {"text": body, "image": img if _img_ok(img) else "", "image_w": num("og:image:width"),
            "image_h": num("og:image:height"), "video": video, "desc": pg.meta.get("og:description", "")}


def build_source(item, page):
    """Modele verilecek doğrulanabilir bilgi kümesi; yetersizse None (haber uydurulmaz)."""
    parts = []
    for t in (item["desc"], page.get("desc", ""), item["body"], page.get("text", "")):
        t = (t or "").strip()
        if t and not any(t in x or x in t for x in parts):
            parts.append(t)
    text = "\n\n".join(parts)
    if len(text) > config.NEWS_SOURCE_CHARS:
        text = text[:config.NEWS_SOURCE_CHARS].rsplit(" ", 1)[0]
    if len(text) < config.NEWS_MIN_SOURCE_CHARS:
        return None
    video = page.get("video") or video_from(item["body"])
    return {"title": item["title"], "text": text, "url": item["link"], "pageid": 0,
            "image": page.get("image") or item.get("image") or "", "image_w": page.get("image_w", 0),
            "image_h": page.get("image_h", 0), "video": video}


# ============================================================ istem
SYSTEM = ("Sen yirmi yıllık deneyime sahip bir Türkçe haber editörüsün. Önüne gelen bilgi notundan, olguları değiştirmeden "
          "tamamen özgün bir haber yazarsın. Üslubun sade, somut ve doğaldır; kalıp cümle, süs ve dolgu kullanmazsın. "
          "Türkçe karakterleri (ç, ğ, ı, İ, ö, ş, ü) eksiksiz kullanırsın.")

FORBIDDEN_PHRASES = (
    "önemli bir adım", "dikkat çekiyor", "dikkat çekmektedir", "göz önünde bulundur", "sonuç olarak", "özetle",
    "bu bağlamda", "bu doğrultuda", "ışığında", "söz konusu", "kritik bir", "büyük önem taşı", "önem arz",
    "gelişmeler yaşan", "merakla bekleniyor", "yakından takip", "gündemde yer", "etkisini sürdürüyor",
    "tarafından gerçekleştirilen", "elbette", "unutulmamalı", "şüphesiz", "hiç şüphe yok",
    "bir kez daha gözler", "kamuoyunun gündemi", "ilerleyen süreçte", "sürecin devamında", "bilgi notu", "kaynak metin")


def word_range(src):
    """Kaynak ne kadar uzunsa yazı da o kadar uzun olur: haber özetlenmez, tamamı yeniden anlatılır."""
    sw = len(article.words(src["text"]))
    lo = max(config.NEWS_MIN_WORDS, int(sw * config.NEWS_COVER_RATIO))
    return lo, config.NEWS_MAX_WORDS


def chunk_source(text, limit=None, single=None):
    """Kaynak metni paragraf (gerekirse cümle) sınırlarından bölümlere ayırır. Kısa haber tek bölümdür."""
    limit = limit or config.NEWS_CHUNK_WORDS
    if len(article.words(text)) <= (single or config.NEWS_SINGLE_CALL_WORDS):
        return [text]
    units = []
    for para in re.split(r"\n{2,}", text):
        para = para.strip()
        if not para:
            continue
        if len(article.words(para)) <= limit:
            units.append(para)
        else:
            units.extend(article._sentences(para))
    chunks, cur, n = [], [], 0
    for u in units:
        w = len(article.words(u))
        if cur and n + w > limit:
            chunks.append("\n\n".join(cur))
            cur, n = [], 0
        cur.append(u)
        n += w
    if cur:
        if chunks and n < limit * 0.25:  # çok kısa kuyruk bir önceki bölüme eklenir
            chunks[-1] += "\n\n" + "\n\n".join(cur)
        else:
            chunks.append("\n\n".join(cur))
    return chunks


def _names(text):
    out = set()
    for sent in article._sentences(text):
        for m in article._PROPER.finditer(sent):
            if sent[:m.start()].strip():
                out.add(article.tr_lower(m.group(0))[:5])
    return out


def build_messages(cat, src, feedback=None, part=None):
    """part=(i, n): uzun haberin 1. bölümü; başlık, açıklama ve anahtar kelime de istenir."""
    lo, hi = word_range(src)
    part_note = ""
    if part:
        n = part[1]
        lo = max(int(len(article.words(src["text"])) * config.NEWS_COVER_RATIO), 150)
        part_note = (f"\nBu haber uzun olduğu için {n} bölümde yazılıyor; şimdi 1. bölümü yazıyorsun. Başlık, açıklama ve anahtar kelime "
                     "haberin TAMAMI için olsun (aşağıdaki ilk bölümdeki en önemli olguya dayansın). Haber devam edecek: "
                     "kapanış ya da özet yazma, son paragrafı yarım bırakma.\n")
    length = f"en az {lo} sözcük yaz (bilgi notu ne kadar uzunsa haber de o kadar uzun olur, üst sınır yok)"
    fb = ("\nÖNCEKİ DENEME REDDEDİLDİ. Şu sorunları gider:\n- " + "\n- ".join(feedback) + "\n") if feedback else ""
    video = "\nHaberle ilgili bir video var; metinde video hakkında cümle kurma, yerleştirmeyi sistem yapacak.\n" \
        if src.get("video") else ""
    user = f"""Kategori: {cat['name']}
Kaynak başlığı: {src['title']}
{video}{part_note}{fb}
BİLGİ NOTU (yalnızca olgu kaynağıdır):
\"\"\"
{src['text']}
\"\"\"

KURALLAR
1. Yalnızca bilgi notundaki olguları kullan ama hiçbirini atlama: notta geçen her olguyu, sayıyı, ismi, tarihi, alıntıyı ve iddiayı habere aktar. ÖZET YAZMA, haberin tamamını yeniden anlat. Notta olmayan isim, tarih, sayı, alıntı, iddia ekleme.
2. Notun cümlelerini kopyalama, çevirme ya da yer değiştirme yapma; haberi kendi kurgunla yeniden yaz. Ardışık 8 sözcüğü notla aynı kurma.
3. Baştan sona ters piramit kur: ilk paragraf kim, ne, nerede, ne zaman, neden sorularının en önemlisini yanıtlasın. Ayrıntılar önemine göre sıralansın.
4. İddiaları ve yorumları sahibine bağla (örn. "...iddia etti", "...dedi"). Gazetenin editoryal görüşünü benimseme; haber dili tarafsız olsun, kişilere hakaret ya da yargı içermesin.
5. {length[0].upper() + length[1:]}. Giriş paragrafı başlıksız olsun ve odak anahtar kelime ilk iki cümlede geçsin.
6. Girişten sonra en az 2 adet "## " ile başlayan H2 ara başlığı kullan (haber uzadıkça artır); en az birinde odak anahtar kelime geçsin. Gerekirse H2 altında "### " kullan. "# " kullanma. Ara başlıklar haber cümlesi gibi somut olsun.
7. Paragraflar 2-4 cümle olsun. Cümlelerin en çok beşte biri 20 sözcüğü aşsın; kısa ve uzun cümleleri dönüşümlü kur. Arka arkaya iki cümleyi aynı sözcükle başlatma.
8. Aynı sözcüğü ve aynı cümle kalıbını tekrarlama; eş anlamlılar ve farklı cümle yapıları kullan. Bir yazı boyunca odak anahtar kelime doğal sıklıkta (yaklaşık her 100 sözcükte bir) geçsin.
9. Şu ve benzeri kalıpları KULLANMA: {", ".join(FORBIDDEN_PHRASES[:18])}. "Sonuç" bölümü ya da özetleyen kapanış yazma; haberi en son bilgiyle bitir.
10. Kalın, italik, tablo, emoji, madde işareti, bağlantı ve HTML kullanma.

ÇIKTI BİÇİMİ (yalnızca bu alanlar, başka açıklama yazma):
BAŞLIK: <seçenek 1>
BAŞLIK: <seçenek 2>
BAŞLIK: <seçenek 3>
AÇIKLAMA: <{config.META_MIN}-{config.META_MAX} karakterlik özgün meta açıklama; odak anahtar kelimeyi içersin, haberin özünü versin>
ANAHTAR KELİME: <odak anahtar kelime (1-3 sözcük, başlıkta aynen geçecek)>, <ikincil 1>, <ikincil 2>
METİN:
<giriş paragrafı>

## <ara başlık>
<paragraflar>

BAŞLIK kuralları (üç seçeneğin her biri için): kaynak başlığı kopyalama ya da küçük değişiklikle uyarlama, haberi kendi cümlenle özetleyen yeni bir başlık yaz; boşluklar dahil TAM OLARAK {config.SEO_TITLE_MIN}-{config.SEO_TITLE_MAX} karakter; odak anahtar kelime başlığın ilk yarısında; haberin içeriğini ve açıklamayı eksiksiz yansıt; \
? ! ; : ' ’ " ve tırnak işareti KULLANMA (özel ada ek getiren kesme işaretinden kaçınmak için cümleyi ek gerektirmeyecek biçimde kur); nokta ile bitirme; tıklama tuzağı ve dolgu sözcük yok.
"""
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def build_continue(cat, src, chunk, i, n, headings, last_par, focus, feedback=None):
    """Uzun haberin 2. ve sonraki bölümleri: yalnızca METİN istenir (başlık/açıklama ilk bölümde üretilmiştir)."""
    fb = ("\nÖNCEKİ DENEME REDDEDİLDİ. Şu sorunları gider:\n- " + "\n- ".join(feedback) + "\n") if feedback else ""
    lo = max(int(len(article.words(chunk)) * config.NEWS_COVER_RATIO), 120)
    last = "SON BÖLÜM: haberi en son bilgiyle bitir; özet ya da sonuç paragrafı yazma." if i == n else \
        "Haber devam edecek: kapanış ya da özet yazma."
    user = f"""Kategori: {cat['name']}
Haberin başlığı: {src['title']}
Odak anahtar kelime: {focus}
{fb}
Bu haber {n} bölümde yazılıyor; şimdi {i}. bölümü yazıyorsun. {last}
Şimdiye kadar kullanılan ara başlıklar: {"; ".join(headings) or "yok"}
Önceki bölümün son paragrafı (akışı bozmadan sürdür, tekrar etme):
\"\"\"{last_par}\"\"\"

BİLGİ NOTU ({i}. bölüm; yalnızca olgu kaynağıdır):
\"\"\"
{chunk}
\"\"\"

KURALLAR
1. Yalnızca bu bilgi notundaki olguları kullan ve hiçbirini atlama: her olguyu, sayıyı, ismi, tarihi, alıntıyı ve iddiayı aktar. Özet yazma. Notta olmayan bilgi ekleme.
2. Cümleleri kopyalama ya da çevirme; kendi cümlelerinle yeniden anlat. Ardışık 6 sözcüğü notla aynı kurma.
3. En az {lo} sözcük yaz (üst sınır yok). Yeni giriş paragrafı yazma; doğrudan "## " ile başlayan yeni ara başlıklarla devam et (önceki başlıkları tekrarlama). Odak anahtar kelime ({focus}) en az bir ara başlıkta ve metinde doğal sıklıkta geçsin.
4. Paragraflar 2-4 cümle olsun, cümlelerin en çok beşte biri 20 sözcüğü aşsın, arka arkaya iki cümleyi aynı sözcükle başlatma, kalıp ifade kullanma: {", ".join(FORBIDDEN_PHRASES[:18])}.
5. İddiaları sahibine bağla; tarafsız ol. Kalın, italik, madde işareti, tablo, emoji, bağlantı ve HTML kullanma.

ÇIKTI BİÇİMİ (başka açıklama yazma):
METİN:
## <ara başlık>
<paragraflar>
"""
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


# ============================================================ ayrıştırma ve doğrulama
_TITLE_OK = re.compile(r"^[0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ,.\-%+]+$")
_NUM = re.compile(r"\d[\d.,]*")
_STOP = {"ve", "bir", "bu", "için", "ile", "olarak", "da", "de", "ise", "ama", "gibi", "daha", "çok", "kadar", "ancak",
         "olan", "olduğu", "etti", "edildi", "dedi", "ifade", "göre", "sonra", "önce", "yeni", "ayrıca", "bunun", "bunu"}


def parse(raw):
    raw = re.sub(r"^```[a-z]*\s*|\s*```\s*$", "", unicodedata.normalize("NFC", raw).strip(), flags=re.I)
    titles, metas, kws, body, in_body = [], [], "", [], False
    for line in raw.splitlines():
        if not in_body:
            head, sep, tail = line.partition(":")
            key = article.tr_lower(head.replace("*", "")).strip() if sep else ""
            if key in ("başlık", "baslik"):
                titles.append(tail.strip(' "“”*'))
                continue
            if key in ("açıklama", "aciklama"):
                metas.append(tail.strip(' "“”*'))
                continue
            if key == "anahtar kelime":
                kws = tail.strip()
                continue
            if key == "metin":
                in_body = True
                if tail.strip():
                    body.append(tail)
                continue
        else:
            body.append(line)
    return titles, metas, [k.strip() for k in kws.split(",") if k.strip()], "\n".join(body)


def _stem(w):
    return w[:5]


def _digits(s):
    return {re.sub(r"\D", "", n) for n in _NUM.findall(s) if len(re.sub(r"\D", "", n)) >= 1}


def title_problem(t, focus, existing=(), source_title=""):
    if not config.SEO_TITLE_MIN <= len(t) <= config.SEO_TITLE_MAX:
        return f"başlık {config.SEO_TITLE_MIN}-{config.SEO_TITLE_MAX} karakter olmalı (şu an {len(t)}: {t})"
    if not _TITLE_OK.match(t) or t.endswith((".", ",", "-")):
        return f"başlıkta ? ! ; : ' ’ \" gibi işaretler olmamalı ve noktayla bitmemeli ({t})"
    if focus and tr_idx(t, focus) < 0:
        return f"odak anahtar kelime başlıkta aynen geçmeli ({t})"
    if focus and tr_idx(t, focus) > 25:
        return f"odak anahtar kelime başlığın başlarında olmalı ({t})"
    if source_title and article.SequenceMatcher(None, article.tr_lower(t), article.tr_lower(source_title)).ratio() > 0.7:
        return f"başlık kaynak başlığa fazla benziyor; tamamen kendi cümlenle yeniden kur ({t})"
    if any(article.SequenceMatcher(None, article.tr_lower(t), article.tr_lower(x)).ratio() > 0.8 for x in existing):
        return "başlık mevcut bir haberle neredeyse aynı"
    return None


def tr_idx(text, sub):
    return article.tr_lower(text).find(article.tr_lower(sub))


def validate(raw, src, existing_titles=()):
    """Ham model çıktısını doğrular; başarıda {'title','desc','keywords','blocks'} döndürür, değilse ArticleError."""
    problems = []
    titles, metas, kws, body = parse(raw)
    if not titles:
        problems.append("BAŞLIK alanı eksik")
    if not metas:
        problems.append("AÇIKLAMA alanı eksik")
    if not body.strip():
        problems.append("METİN alanı eksik")
    if not 2 <= len(kws) <= 6:
        problems.append("2-6 anahtar kelime ver (ilki odak anahtar kelime)")
    if problems:
        raise article.ArticleError(problems)
    focus = kws[0]
    if len(article.words(focus)) > 4:
        raise article.ArticleError("odak anahtar kelime en çok 4 sözcük olmalı")

    title, tprob = "", []
    focus_t = news_local.clean_title(focus)   # başlıkta kesme işareti olmayacağı için odak da aynı biçimde aranır
    for t in titles:
        t = news_local.clean_title(t)         # ? ! ; : ' ’ " ve noktalama silinir, sözcük eklenmez
        pr = title_problem(t, focus_t, existing_titles, src.get("title", ""))
        if pr is None:
            title = t
            break
        tprob.append(pr)
    if not title:
        problems.append(tprob[0] if tprob else "uygun başlık yok")
    src_words = article.words(src["text"] + " " + src.get("title", ""))
    src_grams = article._ngrams(src_words, 6)
    meta, meta_copy = "", False
    for m in metas:
        if not (config.META_MIN <= len(m) <= config.META_MAX and tr_idx(m, focus) >= 0):
            continue
        if article._ngrams(article.words(m), 6) & src_grams:  # özet kaynaktan 6+ sözcük kopyalıyor
            meta_copy = True
            continue
        meta = m
        break
    if meta_copy and not meta:
        problems.append("açıklama kaynak özetten/metinden ardışık 6+ sözcük kopyalıyor; tamamen kendi cümlenle yaz")
    elif not meta:
        problems.append(f"açıklama {config.META_MIN}-{config.META_MAX} karakter olmalı ve odak anahtar kelimeyi içermeli "
                        f"(şu an {[len(m) for m in metas]})")

    blocks = article.parse_blocks(body)
    kinds = [b[0] for b in blocks]
    prose = " ".join(b[1] if b[0] == "p" else " ".join(b[1]) for b in blocks if b[0] in ("p", "ul"))
    ws = article.words(prose)
    full = "\n".join([title, meta, body])

    # --- yapı (Yoast) ---
    if kinds and kinds[0] != "p":
        problems.append("metin başlıksız bir giriş paragrafıyla başlamalı")
    if any(k in ("h1", "h4", "h5", "h6") for k in kinds) or "ul" in kinds:
        problems.append("yalnızca H2/H3 ve paragraf kullanılmalı (madde listesi yok)")
    if kinds.count("h2") < 2 or kinds.count("h2") > max(7, len(ws) // 100):
        problems.append(f"en az 2 H2 ara başlığı olmalı, her ~100 sözcüğe en çok 1 (şu an {kinds.count('h2')})")
    seen_h2 = False
    for i, k in enumerate(kinds):
        seen_h2 |= k == "h2"
        if k == "h3" and not seen_h2:
            problems.append("H3, H2'den önce kullanılamaz")
        if k in ("h2", "h3") and (i + 1 >= len(kinds) or kinds[i + 1] in ("h2", "h3")):
            problems.append("her ara başlığın altında içerik olmalı")
            break
    lo, hi = word_range(src)
    if not lo <= len(ws) <= hi:
        problems.append(f"metin en az {lo} sözcük olmalı; haber özetlenmeden tamamı anlatılmalı (şu an {len(ws)})")
    if any(b[0] == "p" and len(article.words(b[1])) > 120 for b in blocks):
        problems.append("bir paragraf 120 sözcüğü aşıyor")
    first_p = next((b[1] for b in blocks if b[0] == "p"), "")
    first2 = " ".join(article._sentences(first_p)[:2])
    if tr_idx(first2, focus) < 0:
        problems.append("odak anahtar kelime giriş paragrafının ilk iki cümlesinde geçmeli")
    if not any(b[0] in ("h2", "h3") and tr_idx(b[1], focus) >= 0 for b in blocks):
        problems.append("odak anahtar kelime en az bir ara başlıkta geçmeli")
    dens = article.tr_lower(prose).count(article.tr_lower(focus)) * len(article.words(focus)) / max(len(ws), 1) * 100
    if not 0.5 <= dens <= 3.0:
        problems.append(f"odak anahtar kelime yoğunluğu %0,5-3 olmalı (şu an %{dens:.1f}); doğal sıklıkta kullan")

    # --- dil akışı, yapay zekâ izlenimi ---
    low = article.tr_lower(full)
    bad = [p for p in FORBIDDEN_PHRASES if p in low]
    if bad:
        problems.append("kalıp ifadeler var, yeniden yaz: " + ", ".join(bad[:5]))
    sents = [s for s in article._sentences(prose) if len(article.words(s)) >= 3]
    if sents:
        long_ratio = sum(1 for s in sents if len(article.words(s)) > 20) / len(sents)
        if long_ratio > 0.25:
            problems.append(f"cümlelerin %{long_ratio * 100:.0f}'i 20 sözcükten uzun; kısalt")
        starts = [article.words(s)[0] for s in sents if article.words(s)]
        if any(starts[i] == starts[i + 1] == starts[i + 2] for i in range(len(starts) - 2)):
            problems.append("üç cümle arka arkaya aynı sözcükle başlıyor")
        if starts and max(starts.count(w) for w in set(starts)) / len(starts) > 0.2 and len(starts) >= 10:
            problems.append("cümle başlangıçları çok benzer; çeşitlendir")
        keys = [tr_key(s) for s in sents]
        if len(keys) != len(set(keys)):
            problems.append("tekrar eden cümleler var")
    caps = {_stem(article.tr_lower(w)) for w in re.findall(r"[A-ZÇĞİÖŞÜ][a-zçğıöşüâîû]{2,}", src["text"] + " " + src["title"])}
    ignore = caps | {_stem(w) for w in article.words(focus)} | {_stem(w) for w in article.words(title)}
    counts = {}
    for w in ws:
        if len(w) >= 5 and w not in _STOP and _stem(w) not in ignore:
            counts[_stem(w)] = counts.get(_stem(w), 0) + 1
    limit = max(6, int(len(ws) * 0.02))
    rep = sorted(k for k, v in counts.items() if v > limit)
    if rep:
        problems.append("sözcük tekrarı fazla: " + ", ".join(rep[:5]) + "; eş anlamlılar kullan")

    # --- başlık-içerik uyumu ---
    body_stems = {_stem(w) for w in article.words(meta + " " + prose)}
    tw = [_stem(w) for w in article.words(title) if len(w) >= 4 and w not in _STOP]
    if tw and sum(1 for w in tw if w in body_stems) / len(tw) < 0.7:
        problems.append("başlık içerikle ve açıklamayla tam uyumlu değil; başlıktaki sözcükler metinde geçmeli")

    # --- Türkçe ve karakter sağlığı ---
    if article._BAD_CHARS.search(full):
        problems.append("bozuk karakter ya da Türkçe dışı yazı sistemi var")
    if len(ws) >= 60:
        special = sum(1 for w in ws if article._TR_SPECIAL.search(w)) / len(ws)
        stop = sum(1 for w in ws if w in {"ve", "bir", "bu", "için", "ile", "olarak", "da", "de", "ise"}) / len(ws)
        eng = sum(1 for w in ws if w in {"the", "and", "of", "is", "to", "with"}) / len(ws)
        if special < 0.18:
            problems.append("Türkçe karakterler eksik (ASCII'ye indirgenmiş görünüyor)")
        if stop < 0.02 or eng > 0.01:
            problems.append("metin akıcı Türkçe gibi görünmüyor")

    # --- kopya ve doğruluk ---
    sw = article.words(src["text"])
    if article._ngrams(ws, 10) & article._ngrams(sw, 10):
        problems.append("kaynaktan 10+ sözcüklük ardışık kopya var; cümleleri kendi sözlerinle yeniden kur")
    a8 = article._ngrams(ws, 8)
    if a8 and len(a8 & article._ngrams(sw, 8)) / len(a8) > 0.05:
        problems.append("metnin %5'inden fazlası kaynakla birebir örtüşüyor")
    src_all = src["text"] + " " + src["title"]
    src_nums = _digits(src_all)
    bad_nums = sorted({n for n in _digits(full) if n not in src_nums})
    if bad_nums:
        problems.append("kaynakta bulunmayan sayı/yıllar: " + ", ".join(bad_nums[:6]))
    src_stems = {w[:5] for w in article.words(src_all)}
    unknown = set()
    for s in article._sentences(prose):
        for m in article._PROPER.finditer(s):
            if s[:m.start()].strip() and article.tr_lower(m.group(0))[:5] not in src_stems:
                unknown.add(m.group(0))
    if len(unknown) > 3:
        problems.append("kaynakta geçmeyen özel adlar var: " + ", ".join(sorted(unknown)[:6]))
    # --- tamlık: kaynaktaki sayılar ve özel adlar habere aktarılmış olmalı ---
    src_n = {n for n in _digits(src["text"]) if len(n) >= 2}
    if src_n:
        missing_n = sorted(n for n in src_n if n not in _digits(prose))
        if len(missing_n) / len(src_n) > 0.25:
            problems.append("kaynaktaki sayılar atlanmış, habere ekle: " + ", ".join(missing_n[:6]))
    src_names = _names(src["text"])
    if len(src_names) >= 4:
        out_stems = {w[:5] for w in article.words(prose)}
        missing_s = sorted(n for n in src_names if n not in out_stems)
        if len(missing_s) / len(src_names) > 0.4:
            problems.append("kaynaktaki özel adların çoğu atlanmış (haber özetlenmiş): " + ", ".join(missing_s[:6]))
    if "http" in low or "www." in low:
        problems.append("metinde bağlantı olmamalı")

    if problems:
        raise article.ArticleError(problems)
    return {"title": title, "desc": meta, "keywords": kws, "blocks": blocks}


def tr_key(s):
    return " ".join(article.words(s))


# ============================================================ HTML
def _figure(src, title):
    url = html.escape(_safe_url(src["image"]), quote=True)
    dims = f' width="{src["image_w"]}" height="{src["image_h"]}"' if src.get("image_w") and src.get("image_h") else ""
    return ('<div align="center" style="text-align:center;margin:1.5em 0">'
            f'<img src="{url}" alt="{html.escape(title, quote=True)}"{dims} loading="lazy" '
            'style="display:block;margin:0 auto;width:100%;max-width:1280px;height:auto">'
            f'<small style="display:block;text-align:center">Görsel: {html.escape(config.NEWS_SOURCE_NAME)}</small></div>')


def _video(src, title):
    return ('<div align="center" style="text-align:center;margin:1.5em 0">'
            f'<iframe src="{html.escape(src["video"], quote=True)}" title="{html.escape(title, quote=True)} videosu" '
            'width="960" height="540" loading="lazy" frameborder="0" allowfullscreen '
            'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
            'referrerpolicy="strict-origin-when-cross-origin" '
            'style="display:block;margin:0 auto;width:100%;max-width:960px;aspect-ratio:16/9;border:0"></iframe></div>')


def to_html(blocks, src, title):
    out, video_done = [], not src.get("video")
    first_h2_seen = False
    for idx, (kind, val) in enumerate(blocks):
        out.append(f"<{kind}>{html.escape(val)}</{kind}>")
        if idx == 0 and src.get("image"):
            out.append(_figure(src, title))
        if kind == "h2":
            first_h2_seen = True
        elif kind == "p" and first_h2_seen and not video_done and idx > 0 and blocks[idx - 1][0] == "h2":
            out.append(_video(src, title))
            video_done = True
    if not video_done:
        out.append(_video(src, title))
    out.append(f'<p><em>Haberin kaynağı: <a href="{html.escape(src["url"], quote=True)}" rel="noopener">'
               f"{html.escape(config.NEWS_SOURCE_NAME)}</a></em></p>")
    return "\n".join(out)


# ============================================================ akış yönetimi
def guid_for(link):
    return "news-" + hashlib.sha1(canonical(link).encode("utf-8")).hexdigest()[:16]


def load_previous(cat, out_dir, site):
    """Önce depodaki yerel rss.xml (yayın gecikmesi yok), yoksa yayındaki akış. Yalnızca haber öğeleri alınır."""
    path = Path(out_dir) / "makale" / cat["slug"] / "rss.xml"
    items = []
    if path.exists():
        items = feed.parse(path.read_text(encoding="utf-8"))
    else:
        try:
            items = feed.parse(http.request(feed.feed_url(site, cat), timeout=20))
        except http.HttpError:
            items = []
    return [i for i in items if i["guid"].startswith("news-")]


class Newsroom:
    ai_streak = 0   # üst üste kabul edilmeyen yapay zekâ haberi sayısı

    def __init__(self, pool, out_dir, now=None, site=None, fetch=None, fetch_page=None, title_pool=None):
        self.pool = pool
        self.title_pool = title_pool   # yerel Ollama: yalnızca başlık üretir, metin kaynaktan alınır
        self.out_dir = out_dir
        self.now = now or datetime.now(timezone.utc)
        self.site = site or config.site_url()
        self.fetch = fetch  # test için kaynak RSS okuyucu
        self.fetch_page = fetch_page or (lambda url: http.request(
            url, headers={"User-Agent": config.NEWS_UA, "Accept": "text/html,application/xhtml+xml"},
            timeout=config.NEWS_FETCH_TIMEOUT).decode("utf-8", "replace"))
        self.deadline = time.monotonic() + config.NEWS_DEADLINE_SECONDS
        self.lock = threading.Lock()
        self.previous, self.titles, self.seen = {}, [], set()
        self.queues = {}

    def expired(self):
        return time.monotonic() > self.deadline

    # ---- hazırlık
    def prepare(self):
        for cat in config.NEWS_CATEGORIES:
            prev = load_previous(cat, self.out_dir, self.site)
            self.previous[cat["slug"]] = prev
            for it in prev:
                self.titles.append(it["title"])
                self.seen.add(it["guid"])
        items = fetch_source_items(config.NEWS_SOURCES, self.fetch)
        cutoff = self.now - timedelta(hours=config.NEWS_MAX_AGE_HOURS)
        self.queues = {c["slug"]: [] for c in config.NEWS_CATEGORIES}
        for it in sorted(items, key=lambda i: i["pub"] or self.now, reverse=True):
            if skip_item(it) or guid_for(it["link"]) in self.seen or (it["pub"] and it["pub"] < cutoff):
                continue
            self.queues[classify(it)].append(it)
        for cat in config.NEWS_CATEGORIES:
            oldest = min((i["pub"] for i in self.previous[cat["slug"]]), default=None)
            full = len(self.previous[cat["slug"]]) >= cat["feed_max"]
            if full and oldest:  # akış dolu: en eski kayıttan da eski haber hemen elenecekti, üretme
                self.queues[cat["slug"]] = [i for i in self.queues[cat["slug"]] if (i["pub"] or self.now) > oldest]
            log(f"[{cat['slug']}] aday haber: {len(self.queues[cat['slug']])}, akışta: {len(self.previous[cat['slug']])}")

    def next_candidate(self, cat):
        with self.lock:
            q = self.queues[cat["slug"]]
            return q.pop(0) if q else None

    # ---- üretim
    def write(self, cat, src):
        """Önce yapay zekâ; servisler kullanılamıyorsa (kota, anahtar yok, çağrı sınırı) yerel derleme."""
        active = getattr(self.pool, "active", None)
        if active is not None and not active():
            return self.write_local(cat, src)
        if self.ai_streak >= config.NEWS_AI_GIVE_UP:
            return self.write_local(cat, src)
        try:
            art = self._write_ai(cat, src)
            with self.lock:
                self.ai_streak = 0 if art else self.ai_streak + 1
                if self.ai_streak == config.NEWS_AI_GIVE_UP:
                    log(f"::warning::yapay zekâ üst üste {self.ai_streak} haberde kabul edilmedi; bu çalışmada yerel derlemeye geçildi (kota korunur)")
            return art
        except llm.LLMError as e:
            log(f"::warning::[{cat['slug']}] yapay zekâ kullanılamadı, yerel derleme: {str(e)[:120]}")
            return self.write_local(cat, src)

    def write_local(self, cat, src):
        with self.lock:
            known = list(self.titles)
        try:
            tp = self.title_pool
            title_fn = news_local.make_title_fn(tp) if tp is not None and tp.active() else None
            art = news_local.compose(cat, src, known, title_fn=title_fn)
        except article.ArticleError as e:
            log(f"[{cat['slug']}] '{src['title'][:50]}' yerel derlenemedi: {e}")
            return None
        log(f"[{cat['slug']}] '{src['title'][:50]}' kabul edildi (yerel, SEO {art.get('seo', '?')}): {art['title']}")
        return art

    def _write_ai(self, cat, src):
        chunks = chunk_source(src["text"])
        feedback = None
        for attempt in range(1, config.NEWS_LLM_TRIES + 1):
            if self.expired():
                return None
            with self.lock:
                known = list(self.titles)
            if len(chunks) == 1:
                raw, provider = self.pool.complete(build_messages(cat, src, feedback))
            else:
                raw, provider = self._write_parts(cat, src, chunks, feedback)
                if raw is None:
                    feedback = [provider]
                    log(f"[{cat['slug']}] '{src['title'][:50]}' deneme {attempt} bölümlü yazım başarısız: {provider}")
                    continue
            try:
                art = validate(raw, src, known)
            except article.ArticleError as e:
                feedback = e.problems
                log(f"[{cat['slug']}] '{src['title'][:50]}' deneme {attempt} ({provider}) reddedildi: {e}")
                continue
            log(f"[{cat['slug']}] '{src['title'][:50]}' kabul edildi ({provider}, deneme {attempt}, {len(chunks)} bölüm)")
            return art
        return None

    def _write_parts(self, cat, src, chunks, feedback):
        """Uzun haber: 1. bölüm başlık/açıklama/anahtar kelime ile, sonrakiler yalnızca metinle yazılır; sonra birleştirilir.
        Döndürür: (birleşik ham metin, servis) ya da (None, hata nedeni)."""
        n = len(chunks)
        raw, provider = self.pool.complete(build_messages(cat, {**src, "text": chunks[0]}, feedback, part=(1, n)))
        titles, metas, kws, body = parse(raw)
        if not (titles and metas and kws and body.strip()):
            return None, "1. bölümde BAŞLIK/AÇIKLAMA/ANAHTAR KELİME/METİN alanları eksik"
        bodies = [body.strip()]
        for i in range(2, n + 1):
            if self.expired():
                return None, "süre doldu"
            blocks = article.parse_blocks("\n\n".join(bodies))
            heads = [b[1] for b in blocks if b[0] in ("h2", "h3")]
            last_par = next((b[1] for b in reversed(blocks) if b[0] == "p"), "")
            raw_i, _ = self.pool.complete(build_continue(cat, src, chunks[i - 1], i, n, heads, last_par, kws[0], feedback))
            _, _, _, body_i = parse(raw_i if "METİN" in raw_i.upper() else "METİN:\n" + raw_i)
            if not body_i.strip():
                return None, f"{i}. bölüm boş geldi"
            bodies.append(body_i.strip())
        merged = "\n".join([f"BAŞLIK: {t}" for t in titles] + [f"AÇIKLAMA: {m}" for m in metas]
                           + ["ANAHTAR KELİME: " + ", ".join(kws), "METİN:", "\n\n".join(bodies)])
        return merged, provider

    def produce(self, cat, slot):
        tries = 0
        try:
            while tries < config.NEWS_CANDIDATE_FACTOR and not self.expired():
                item = self.next_candidate(cat)
                if item is None:
                    return None
                tries += 1
                try:
                    page = extract_page(self.fetch_page(item["link"]))
                except http.HttpError as e:
                    log(f"[{cat['slug']}] sayfa okunamadı ({e.status}); yalnızca RSS bilgisi kullanılacak")
                    page = {}
                src = build_source(item, page)
                if not src:
                    log(f"[{cat['slug']}] '{item['title'][:50]}' için yeterli bilgi yok; atlandı")
                    continue
                art = self.write(cat, src)
                if not art:
                    continue
                with self.lock:
                    self.titles.append(art["title"])
                pub = min(item["pub"] or self.now, self.now) - timedelta(seconds=slot)
                return {"title": art["title"], "link": item["link"], "desc": art["desc"],
                        "html": to_html(art["blocks"], src, art["title"]), "pub": pub,
                        "guid": guid_for(item["link"]), "keywords": art["keywords"]}
        except llm.LLMError as e:
            log(f"::warning::[{cat['slug']}] üretim durdu: {e}")
        except Exception as e:  # bir kategorideki beklenmedik hata diğerlerini durdurmasın
            log(f"::warning::[{cat['slug']}] beklenmedik hata: {type(e).__name__}: {e}")
        return None

    # ---- akış kurma
    def merge(self, cat, new_items):
        merged = sorted(new_items + self.previous.get(cat["slug"], []), key=lambda i: i["pub"], reverse=True)
        return merged[:cat["feed_max"]]  # en eski kayıtlar çıkar, en güncel 50 kalır

    def build_feed(self, cat, new_items):
        items = self.merge(cat, new_items)
        xml = feed.render(cat, items, self.site, self.now)
        try:
            feed.validate(xml, cat["slug"])
            return xml, items
        except ValueError as e:
            log(f"::error::[{cat['slug']}] XML doğrulaması başarısız: {e}")
            return None, []

    def run(self):
        self.prepare()
        tasks = [(cat, i) for cat in config.NEWS_CATEGORIES for i in range(cat["per_run"])]
        new = {c["slug"]: [] for c in config.NEWS_CATEGORIES}
        with ThreadPoolExecutor(max_workers=config.NEWS_WORKERS) as ex:
            for (cat, _), item in zip(tasks, ex.map(lambda t: self.produce(*t), tasks)):
                if item:
                    new[cat["slug"]].append(item)
        report = []
        for cat in config.NEWS_CATEGORIES:
            path = Path(self.out_dir) / "makale" / cat["slug"] / "rss.xml"
            if new[cat["slug"]]:  # yalnızca yeni haber varsa yazılır: gereksiz commit oluşmaz
                xml, items = self.build_feed(cat, new[cat["slug"]])
                if xml and items:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(xml, encoding="utf-8")
            report.append((cat["name"], len(new[cat["slug"]]), len(self.merge(cat, new[cat["slug"]]))))
        return report


def free_providers():
    """Anahtarsız, ücretsiz servis. Yalnızca haber akışında kullanılır; Vikipedi akışı bundan etkilenmez."""
    return [llm.Provider("ucretsiz-" + urlparse(config.NEWS_FREE_URL).netloc, config.NEWS_FREE_URL,
                         config.NEWS_FREE_MODEL, "", config.NEWS_FREE_INTERVAL, 7000, {"temperature": 0.6})]


def main():
    ollama = llm.build_ollama()
    ai_flag = os.environ.get("NEWS_AI", "").strip()
    if ai_flag == "0":
        providers = []   # NEWS_AI=0: bulut servisleri kapalı
        log("NEWS_AI=0: bulut yapay zekâ kapalı.")
    elif ollama is not None and ai_flag != "1":
        providers = []   # yerel Ollama varsa bulut servisleri kullanılmaz (kota/anahtar gerekmez); NEWS_AI=1 ile birlikte kullanılır
        log("Yerel Ollama bulundu: haber metni kaynaktan alınır, başlığı yerel model üretir. Bulut servisler kapalı (NEWS_AI=1 ile açılır).")
    else:
        providers = llm.build_providers()
        if not providers:
            providers = free_providers()
            log("Yapay zekâ anahtarı yok: anahtarsız ücretsiz servis kullanılıyor (daha yavaş ve daha az kararlı olabilir).")
    log("Etkin servisler: " + ", ".join(f"{p.name}={p.model}" for p in providers) + (f" | başlık: {ollama.name}={ollama.model}" if ollama else ""))
    pool = llm.LLMPool(providers, max_calls=config.NEWS_MAX_LLM_CALLS)
    title_pool = llm.LLMPool([ollama], max_calls=config.NEWS_OLLAMA_MAX_CALLS) if ollama is not None else None
    room = Newsroom(pool, os.environ.get("OUTPUT_DIR", "site"), title_pool=title_pool)
    report = room.run()
    lines = ["| Haber akışı | Yeni | Akıştaki |", "|---|---|---|"] + [f"| {n} | {a} | {b} |" for n, a, b in report]
    lines.append(f"\nModel isteği: {pool.calls}/{pool.max_calls}." + (f" Yerel başlık isteği: {title_pool.calls}/{title_pool.max_calls}." if title_pool else ""))
    text = "\n".join(lines)
    log(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
