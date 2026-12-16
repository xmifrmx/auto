"""Hikayeler akışı: Türkçe Vikipedi -> /makale/hikayeler/rss.xml

* Günde 2 kez çalışır (hikaye.yml), her çalışmada 3 yeni hikaye üste eklenir. Akışta en çok 50 hikaye durur,
  fazlası en alttan silinir. Akış 50'ye dolana kadar her çalışma eksiği tamamlamaya çalışır.
* Madde özetlenmez: kaynakça benzeri bölümler dışındaki metnin tamamı alınır. En az 2500 sözcük, üst sınır yok.
* Başlık 50-60 karakter; yalnızca harf, rakam ve boşluk.
* Yayınlanan ve elenen maddeler data/hikaye-durum.txt dosyasında tutulur. Uygun madde kalmazsa döngü baştan başlar.
"""
import html
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import article, config, feed, http, offline, wiki


def log(msg):
    print(msg, flush=True)


# ============================================================ konular
# (ad, arama sorguları). Çalışmalar temaları sırayla dolaşır; hepsi tek "Hikayeler" kategorisinde yayınlanır.
THEMES = [
    ("savaş", ["intitle:Muharebesi Osmanlı", "intitle:Savaşı Selçuklu", "intitle:Kuşatması Osmanlı",
               "intitle:Seferi Osmanlı", "intitle:Savaşı Osmanlı", "intitle:Muharebesi Türk", "intitle:Fethi Osmanlı"]),
    ("efsane", ["intitle:Destanı Türk", "intitle:Efsanesi Türk", "intitle:mitolojisi Türk", "Türk destanı",
                "Dede Korkut", "Anadolu efsanesi Türk"]),
    ("tarih", ["intitle:Devleti Türk", "intitle:İmparatorluğu Türk", "intitle:Beyliği Anadolu",
               "intitle:Kağanlığı", "intitle:Hanlığı Türk", "intitle:Sultanlığı Türk"]),
    ("kahramanlık", ["Osmanlı padişahı", "Selçuklu sultanı", "Osmanlı akıncı beyi", "Osmanlı kaptanıderya",
                     "Türk kağanı", "Osmanlı sadrazam komutan sefer"]),
    ("dram", ["Osmanlı şehzade taht mücadelesi", "Osmanlı hatun valide sultan", "intitle:İsyanı Osmanlı",
              "Türk halk hikâyesi aşk", "mesnevi aşk hikâyesi Türk"]),
    ("çizgi roman", ["Türk çizgi roman kahramanı", "Karaoğlan çizgi roman", "Tarkan çizgi roman",
                     "Kara Murat çizgi roman", "Malkoçoğlu çizgi roman"]),
]

# Madde adı bunlardan birini içeriyorsa hiç alınmaz
_BLOCKED = re.compile(r"listesi|bibliyografya|kronoloji|sanat hayatı|ekonomi|edebiyat|futbol|basketbol|spor kulübü|parti|"
                      r"seçim|üniversite|lisesi|\((?:film|dizi)|albüm|şarkı|davası|operasyonu|terör|darbe|soykırım|katliam|"
                      r"saldırı|karabağ|\b19[3-9]\d\b|\b20\d\d\b")
# Madde adından anlaşılan tarihî konu / efsane
_EVENT = re.compile(r"muharebe|savaş|kuşatma|\bsefer(?:i|leri)?\b|\bfethi\b|isyan|ayaklanma|devleti|imparatorluğu|beyliği|kağanlığı|"
                    r"hanlığı|sultanlığı|atabeyliği|oğulları|selçuklu|gazneliler|karahanlılar|göktürk|donanma|ocağı|"
                    r"saltanatı|akıncı")
_LEGEND_TITLE = re.compile(r"destan|efsane|mitoloji")
_LEGEND_LEAD = re.compile(r"destanı|destanıdır|bir destan|halk hik[aâ]ye|efsanesi|efsanevi|mitolojisinde|mitolojisinin|mesnevi")
_HERO = re.compile(r"sultan|padişah|hükümdar|hakan|kağan|komutan|akıncı|şehzade|vezir|sadrazam|hatun|denizci|amiral|"
                   r"kaptanıderya|kaptan-ı derya|beylerbeyi|fatih|savaşçı")
_HISTORY = re.compile(r"türk|osmanlı|selçuk|göktürk|oğuz|timur|memlük|gazne|karahan|dede korkut")
# Kişi/eser maddelerinde günümüz konusu işareti
_MODERN_LEAD = re.compile(r"futbol|basketbol|voleybol|oyuncu|şarkıcı|antrenör|televizyon|sinema film|siyasetçi|iş adamı|"
                          r"gazeteci|youtuber|milletvekili")
_YEAR = re.compile(r"(?<![\d.,])(1\d{3}|20\d\d)(?![\d])")


# Adı yabancı bir devletle başlayan devlet maddeleri (Türk tarihiyle savaşları ayrıca alınır)
_FOREIGN_STATE = re.compile(r"^(?:rus|bizans|roma|doğu roma|batı roma|kutsal roma|pers|sasani|britanya|ingiliz|fransız|"
                            r"alman|avusturya|çin|japon|ispanyol|portekiz)\b[^,]*\b(?:imparatorluğu|devleti|krallığı)")


def relevant(theme, title, lead):
    """Yalnızca Türk tarihi, efsane/halk hikayesi ve çizgi roman maddeleri. Karar madde adı ve ilk cümlelerle verilir."""
    t, head = article.tr_lower(title), article.tr_lower(lead[:500])
    if _BLOCKED.search(t) or _FOREIGN_STATE.search(t):
        return False
    years = [int(y) for y in _YEAR.findall(head)]
    if "çizgi roman" in head[:300] or "çizgi roman" in t:
        return (theme == "çizgi roman" and bool(_HISTORY.search(head))
                and not re.search(r"çizer|sanatçı|yazar", head[:300]))
    if _MODERN_LEAD.search(head):
        return False
    if _LEGEND_TITLE.search(t) or _LEGEND_LEAD.search(head[:300]):
        return bool(_HISTORY.search(head))
    if _EVENT.search(t):
        return bool(_HISTORY.search(t + " " + head)) and max(years, default=0) < 1924
    # tarihî kişi: ilk anılan yıl (doğum) 1900 öncesi olmalı
    return bool(years) and years[0] < 1900 and bool(_HERO.search(head[:300])) and bool(_HISTORY.search(head))


def _lead_of(item_html):
    """Yayındaki öğenin giriş metni (süzgeç sonradan sıkılaştığında eski öğeleri yeniden denetlemek için)."""
    paras = re.findall(r"<p>(.*?)</p>", item_html, re.S)
    return html.unescape(" ".join(paras[:4]))


# ============================================================ başlık / açıklama
_ALLOWED = re.compile(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ]")
_TR_KEEP = set("ÇĞİÖŞÜçğıöşüÂÎÛâîû")
_TAILS = [
    "Öyküsü", "Hikayesi", "Tarihi Hikayesi", "Uzun Tarihi Hikayesi", "Sürükleyici Hikayesi",
    "Baştan Sona Uzun Hikayesi", "Tarihten Günümüze Hikayesi", "Uzun ve Sürükleyici Hikayesi",
    "Bütün Yönleriyle Uzun Hikayesi", "Tarihten Günümüze Uzanan Hikayesi", "Bütün Yönleriyle Sürükleyici Hikayesi",
    "Bütün Yönleriyle Uzun ve Sürükleyici Hikayesi", "Tarihten Günümüze Uzun ve Sürükleyici Hikayesi",
    "Bütün Yönleriyle Tarihten Günümüze Uzanan Uzun Hikayesi",
]


def clean_title(text):
    """Parantez içi ve bütün simgeler atılır; kesme işareti boşluksuz silinir (Osman'ın -> Osmanın)."""
    t = unicodedata.normalize("NFC", text or "")
    t = re.sub(r"\([^()]*\)", " ", t)
    t = re.sub(r"['’‘`´]", "", t)
    t = "".join(c if c in _TR_KEEP or c.isascii() else
                "".join(d for d in unicodedata.normalize("NFKD", c) if not unicodedata.combining(d)) for c in t)
    return re.sub(r"\s+", " ", _ALLOWED.sub(" ", t)).strip()


def build_title(base, key=0):
    """Madde adı + sabit kalıp => 50-60 karakter. Kurulamıyorsa None."""
    lo, hi = config.SEO_TITLE_MIN, config.SEO_TITLE_MAX
    if not base:
        return None
    if lo <= len(base) <= hi:
        return base
    fits = [f"{base} {t}" for t in _TAILS if lo <= len(base) + 1 + len(t) <= hi]
    if "tarih" in article.tr_lower(base):
        fits = [t for t in fits if "Tarih" not in t[len(base):]] or fits
    return fits[key % len(fits)] if fits else None


def build_desc(base, paragraphs):
    """120-155 karakterlik meta açıklama; odak anahtar kelime (madde adı) içinde geçer."""
    text = re.sub(r"\s*\([^()]*\)", "", " ".join(paragraphs[:6]))
    text = re.sub(r"\s+", " ", text).strip()
    if article.tr_lower(base) not in article.tr_lower(text[:config.META_MAX - 1]):
        text = f"{base}: {text}"
    if len(text) < config.META_MIN:
        text = f"{text} {config.HIKAYE_CATEGORY['desc']}"
    if len(text) > config.META_MAX:
        cut = text[:config.META_MAX - 1]
        space = cut.rfind(" ")
        if space >= config.META_MIN:
            cut = cut[:space]
        text = cut.rstrip(" ,;:-–—") + "…"
    return text


# ============================================================ tam metin
_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1$")
_FOREIGN = re.compile("[Ͱ-ϿЀ-ӿ԰-׿؀-ۿݐ-ݿႠ-ჿ"
                      "぀-ヿ㐀-鿿가-힯ﭐ-﷿ﹰ-﻿�"
                      "\U00010c00-\U00010c4f]+")


def _strip_foreign(m):
    """Parantezin yalnızca yabancı alfabe içeren bölümünü (';' ile ayrılmış) atar; tarih gibi bilgiler korunur."""
    group = m.group(0)
    if not _FOREIGN.search(group):
        return group
    lead = group[:len(group) - len(group.lstrip())]
    keep = [x.strip() for x in group.strip()[1:-1].split(";") if x.strip() and not _FOREIGN.search(x)]
    return f"{lead}({'; '.join(keep)})" if keep else ""


def clean_line(line):
    """Satırı atmadan temizler: dipnot numaraları ve yabancı alfabe harfleri silinir, cümleler korunur."""
    p = unicodedata.normalize("NFC", line)
    p = re.sub(r"\[\d+\]|\{\\[^\n]*\}", "", p)
    p = offline._PAREN.sub(_strip_foreign, p)  # "(Arapça: ...)" gider, aynı parantezdeki tarihler kalır
    p = _FOREIGN.sub("", p)
    p = re.sub(r"\(\s*[,;:–—-]*\s*\)", "", p)
    p = re.sub(r"\(\s*[,;:]\s*", "(", p)
    p = re.sub(r"\s+([,.;:!?)])", r"\1", p)
    return re.sub(r"\s+", " ", p).strip()


def to_blocks(text):
    """Vikipedi düz metni -> [('p'|'h2'|'h3', metin)]. Kaynakça benzeri bölümler dışında her şey korunur."""
    blocks, skip_level = [], 0
    for line in text.splitlines():
        s = line.strip()
        m = _HEADING.match(s)
        if m:
            level, name = len(m.group(1)), clean_line(m.group(2))
            if skip_level and level > skip_level:
                continue
            skip_level = level if article.tr_lower(name) in offline._SKIP_SECTIONS else 0
            if not skip_level and name:
                blocks.append(("h2" if level == 2 else "h3", name))
            continue
        if skip_level:
            continue
        p = clean_line(s)
        if len(article.words(p)) >= 1 and len(p) > 2:
            blocks.extend(("p", part) for part in offline._split_long(p))
    out = []  # altında içerik olmayan başlıkları at
    for kind, val in reversed(blocks):
        if kind != "p":
            nxt = out[-1][0] if out else None
            if nxt is None or nxt == kind or (kind == "h3" and nxt == "h2"):
                continue
        out.append((kind, val))
    return out[::-1]


def word_count(blocks):
    return sum(len(article.words(v)) for k, v in blocks if k == "p")


# ============================================================ akış
def _id_of(guid):
    m = re.fullmatch(r"hikaye-(\d+)", guid or "")
    return int(m.group(1)) if m else None


class Hikaye:
    def __init__(self, out_dir, site, now=None, api=None, images=None, sleep=None, state_path=None):
        self.site = site.rstrip("/")
        self.now = now or datetime.now(timezone.utc)
        self.cat = config.HIKAYE_CATEGORY
        self.api = api or wiki._api
        self.images = images or wiki.fetch_images
        self.sleep = time.sleep if sleep is None else sleep
        self.state_path = Path(state_path or config.HIKAYE_STATE_FILE)
        self.path = Path(out_dir) / "makale" / self.cat["slug"] / "rss.xml"
        self.deadline = time.monotonic() + config.HIKAYE_DEADLINE_SECONDS
        self.errors = 0

    def previous(self):
        if not self.path.exists():
            return []
        xml = self.path.read_text(encoding="utf-8")
        items = feed.parse(xml)
        if not items and ("<item>" in xml or "</rss>" not in xml):  # bozuk dosyanın üzerine yazıp 50 hikayeyi kaybetme
            raise RuntimeError(f"{self.path} okunamadı; dosyayı düzeltin ya da silin")
        return items

    @staticmethod
    def fits(item):
        base = item["keywords"][0] if item["keywords"] else item["title"]
        theme = "çizgi roman" if "çizgi roman" in article.tr_lower(_lead_of(item["html"])[:300]) else ""
        return relevant(theme, base, _lead_of(item["html"]))

    def load_state(self):
        st = {"next": 0, "ids": []}
        if self.state_path.exists():
            for tok in self.state_path.read_text(encoding="utf-8").split():
                if tok.startswith("next=") and tok[5:].isdigit():
                    st["next"] = int(tok[5:]) % len(THEMES)
                elif tok.isdigit():
                    st["ids"].append(int(tok))
        return st

    def save_state(self, st, used):
        ids = [str(i) for i in dict.fromkeys(st["ids"]) if i in used]
        lines = [" ".join(ids[n:n + 25]) for n in range(0, len(ids), 25)]
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text("\n".join([f"next={st['next']}"] + lines) + "\n", encoding="utf-8")

    def expired(self):
        return time.monotonic() > self.deadline

    def candidates(self, queries, used):
        """Sorguları dönüşümlü tarar; yeterince uzun ve kullanılmamış maddeleri tek tek verir."""
        offsets, tried = {q: 0 for q in queries}, set()
        for _ in range(config.HIKAYE_SEARCH_PAGES):
            for q in list(offsets):
                if self.expired():
                    return
                self.sleep(config.HIKAYE_FETCH_DELAY)
                try:
                    data = self.api({"action": "query", "list": "search", "srsearch": q, "srnamespace": 0,
                                     "srlimit": 50, "sroffset": offsets[q], "srprop": "wordcount"})
                except http.HttpError as e:
                    self.errors += 1
                    log(f"::warning::[hikaye] arama başarısız ({e.status}): {q}")
                    del offsets[q]
                    continue
                for hit in data.get("query", {}).get("search", []):
                    pid, title = hit.get("pageid"), hit.get("title", "")
                    if (pid and pid not in used and pid not in tried and hit.get("wordcount", 0) >= config.HIKAYE_MIN_WORDS
                            and not wiki._BAD_TITLE.search(title) and not _BLOCKED.search(title) and not article.is_prophet(title)):
                        tried.add(pid)
                        yield pid
                if "continue" in data:
                    offsets[q] += 50
                else:
                    del offsets[q]
            if not offsets:
                return

    def make_item(self, pid, theme, titles):
        """(öğe ya da None, maddeyi 'görüldü' say)."""
        try:
            data = self.api({"action": "query", "pageids": pid, "prop": "extracts|pageprops|info", "explaintext": 1,
                             "exsectionformat": "wiki", "ppprop": "disambiguation", "inprop": "url"})
        except http.HttpError as e:
            self.errors += 1
            log(f"::warning::[hikaye] madde {pid} alınamadı ({e.status})")
            return None, False
        pages = data.get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing") or "disambiguation" in (pages[0].get("pageprops") or {}):
            return None, True
        page = pages[0]
        name, text = page.get("title", ""), page.get("extract") or ""
        blocks = to_blocks(text)
        count = word_count(blocks)
        lead = " ".join([v for k, v in blocks if k == "p"][:4])
        if count < config.HIKAYE_MIN_WORDS:
            return None, True
        if not relevant(theme, name, lead):
            # çizgi roman maddesi başka temanın aramasında çıktıysa kendi temasına bırakılır
            return None, not (theme != "çizgi roman" and relevant("çizgi roman", name, lead))
        base = clean_title(name)
        title = build_title(base, pid)
        if not title or article.tr_lower(title) in titles:
            return None, True
        try:
            images = self.images(pid)
        except Exception as e:  # görsel alınamazsa hikaye görselsiz yayınlanır
            log(f"[hikaye] görseller alınamadı ({type(e).__name__})")
            images = []
        url = page.get("fullurl") or f"https://tr.wikipedia.org/?curid={pid}"
        src = {"pageid": pid, "title": base, "url": url}
        paragraphs = [v for k, v in blocks if k == "p"]
        log(f"[hikaye] + {title} ({count} sözcük, {theme})")
        return {"title": title, "link": url, "desc": build_desc(base, paragraphs),
                "html": article.to_html(blocks, src, config.ATTRIBUTION, images),
                "keywords": [base, "Hikayeler"], "guid": f"hikaye-{pid}"}, True

    def collect(self, need, st, used, titles):
        items, sources, empty, turn = [], {}, set(), st["next"]
        while len(items) < need and len(empty) < len(THEMES) and not self.expired():
            i = turn % len(THEMES)
            turn += 1
            if i in empty:
                continue
            theme, queries = THEMES[i]
            gen = sources.setdefault(i, self.candidates(queries, used))
            for pid in gen:
                if pid in used:
                    continue
                self.sleep(config.HIKAYE_FETCH_DELAY)
                item, seen = self.make_item(pid, theme, titles)
                if seen:
                    used.add(pid)
                    st["ids"].append(pid)
                if item:
                    item["pub"] = self.now - timedelta(seconds=len(items))
                    items.append(item)
                    titles.add(article.tr_lower(item["title"]))
                    st["next"] = turn % len(THEMES)
                    break
                if self.expired():
                    break
            else:
                empty.add(i)
        return items

    def run(self):
        old = self.previous()
        prev = [i for i in old if self.fits(i)]
        removed = len(old) - len(prev)
        if removed:
            log(f"[hikaye] konuya uymayan {removed} öğe akıştan çıkarıldı")
        st = self.load_state()
        feed_ids = {_id_of(i["guid"]) for i in prev} - {None}
        used = set(st["ids"]) | feed_ids | ({_id_of(i["guid"]) for i in old} - {None})
        st["ids"].extend(sorted(feed_ids - set(st["ids"])))
        titles = {article.tr_lower(i["title"]) for i in prev}
        need = max(config.HIKAYE_PER_RUN, config.HIKAYE_FEED_MAX - len(prev))
        items = self.collect(need, st, used, titles)
        if len(items) < config.HIKAYE_PER_RUN and not self.errors and not self.expired() and used - feed_ids:
            log("[hikaye] kullanılmamış madde kalmadı; döngü baştan başlıyor")
            used = feed_ids | {_id_of(i["guid"]) for i in items}
            st["ids"] = [i for i in st["ids"] if i in used]
            more = self.collect(config.HIKAYE_PER_RUN - len(items), st, used, titles)
            for n, item in enumerate(more, len(items)):
                item["pub"] = self.now - timedelta(seconds=n)
            items += more
        if not items and not removed:
            self.save_state(st, used)
            log("[hikaye] eklenecek yeni hikaye yok; akış değişmedi")
            return 0, len(prev)
        final = (items + prev)[:config.HIKAYE_FEED_MAX]
        xml = feed.render(self.cat, final, self.site, self.now)
        feed.validate(xml, self.cat["slug"])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(xml, encoding="utf-8")
        tmp.replace(self.path)
        self.save_state(st, used)  # akış yazıldıktan sonra: yazılamazsa maddeler kaybolmaz
        log(f"[hikaye] {len(items)} yeni hikaye eklendi; akışta {len(final)} hikaye")
        return len(items), len(final)


def main():
    job = Hikaye(os.environ.get("OUTPUT_DIR", "public"), config.site_url())
    _, total = job.run()
    if not total:
        log("::error::[hikaye] akış oluşturulamadı")
        return 1
    if total < config.HIKAYE_FEED_MAX:
        log(f"::warning::[hikaye] akışta {total}/{config.HIKAYE_FEED_MAX} hikaye var; sonraki çalışmalarda tamamlanmaya çalışılır")
    return 0


if __name__ == "__main__":
    sys.exit(main())
