"""Rüya tabirleri akışı: Diyadinnet rüya listesi -> /makale/ruyatabirleri/rss.xml

* Günde 3 kez çalışır (ruya.yml). Akışta en çok config.RUYA_FEED_MAX (100) tabir bulunur; yeniler üstte, eskiler altta.
  Her çalışmada RUYA_PER_RUN yeni tabir eklenir, en alttakiler çıkar. İlk kurulumda akış 100'e tamamlanır.
* Sitedeki TÜM tabirler sırayla dolaşılır: ana liste (en yeni/güncellenenler) her seferinde, arşiv sayfaları ise kaldığı yerden
  (imleç) taranır. Yayınlanan her tabir durum dosyasına (config.RUYA_STATE_FILE) yazılır; arşiv bitince döngü baştan başlar.
* Başlık: 50-60 karakter, yalnızca harf-rakam-boşluk (nokta, virgül, ünlem, soru, iki nokta, tire, artı, alt çizgi, diyez,
  yıldız, tırnak yok), "Rüyada ... Görmek" anahtar ifadesi başta. Hiçbir bilgi uydurulmaz: başlık kaynak tabir adından kurulur.
* Makale: büyük ve ortalı görsel + kaynak metin (başlıklar ve paragraflar). Bağlantı, URL, reklam, paylaşım ve yorum alanı yoktur.
* pubDate: yayınlandığı an (en yeni üstte). Arşivden gelen eski tabirler de okuyucular için "yeni" görünür.
"""
import html
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

from . import article, config, feed, http, news_local, sanitize


def log(msg):
    print(msg, flush=True)


# ============================================================ liste
_ITEM_HREF = re.compile(r"/ruyada-(\d+)-[0-9a-z\-]+/?$", re.I)


class _ListParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self._cur = {}, None

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        m = _ITEM_HREF.search(urlparse(a.get("href") or "").path)
        if m:
            self._cur = {"id": int(m.group(1)), "url": urljoin(config.RUYA_SITE + "/", a["href"]),
                         "title": (a.get("title") or "").strip(), "text": ""}

    def handle_data(self, data):
        if self._cur is not None:
            self._cur["text"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._cur is not None:
            c, self._cur = self._cur, None
            title = c["title"] or re.sub(r"^\s*Rüya Tabiri\s*", "", re.sub(r"\s+", " ", c["text"])).strip()
            if title and c["id"] not in self.items:
                self.items[c["id"]] = {"id": c["id"], "url": c["url"], "title": title}


def parse_listing(page):
    p = _ListParser()
    p.feed(page)
    return list(p.items.values())


def page_url(n):
    """1 = ana liste (en yeni/güncellenen tabirler); 2.. = arşiv sayfaları."""
    return config.RUYA_LIST_URL if n <= 1 else f"{config.RUYA_SITE}/{quote('rüya-yorumları-sayfa-')}{n}"


# ============================================================ makale sayfası
_SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button", "svg", "ins", "iframe",
         "select", "textarea", "template"}
_BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "br", "section", "article", "ul", "ol", "figure",
          "figcaption", "tr", "table", "blockquote", "main", "hr"}
_BOLD = {"strong", "b"}
_HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}
_STOP = re.compile(r"^\s*Kaynak\s*:|Bu tabir faydalı oldu mu|Rüyanızı bu tabirde bulamadınız mı|^İlgili Rüyalar|^Yorumlar\b|"
                   r"Rüya Tabirleri Hakkında Önemli Bilgiler|^Yorum yap", re.I)
_NOISE = re.compile(r"başlıklı rüya yorumunu inceliyorsunuz|Okuma Süresi|Yayınlanma|Yazdır|Kopyala|^Paylaş$|A-\s*A\+|Abone Ol|"
                    r"Tercihli Kaynak|^Anasayfa$|^Rüya Yorumu$|Editör$|diyadinnet|https?:|www\.|\.com\b|\.net\b|Google", re.I)


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.blocks = {}, []
        self.skip = self.bold = 0
        self.seg, self.head_depth, self.h1_index = [], 0, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key and a.get("content") is not None:
                self.meta.setdefault(key, a["content"])
        if tag in _SKIP:
            self._flush()
            self.skip += 1
            return
        if tag in _BLOCK:
            self._flush()
        if tag in _BOLD:
            self.bold += 1
        if tag in _HEAD:
            self.head_depth += 1
            if tag == "h1" and self.h1_index is None:
                self.h1_index = len(self.blocks)

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self._flush()
            self.skip = max(0, self.skip - 1)
            return
        if tag in _BLOCK:
            self._flush()
        if tag in _BOLD:
            self.bold = max(0, self.bold - 1)
        if tag in _HEAD:
            self.head_depth = max(0, self.head_depth - 1)

    def handle_data(self, data):
        if self.skip or not data.strip() and not self.seg:
            return
        self.seg.append((data, self.bold > 0 or self.head_depth > 0))

    def _flush(self):
        if self.seg:
            text = re.sub(r"\s+", " ", "".join(t for t, _ in self.seg)).strip()
            bold = all(b for t, b in self.seg if t.strip())
            if text:
                self.blocks.append({"text": text, "bold": bold})
        self.seg = []

    def close(self):
        super().close()
        self._flush()


def _title_tail(s):
    return re.sub(r"\s*(?:-|\|)\s*Diyadinnet.*$", "", s or "", flags=re.I).strip()


def _words_start(text, head, n=4):
    a, b = article.words(text), article.words(head)
    n = min(n, len(b))
    return n >= 2 and a[:n] == b[:n]


def parse_article(page, listing_title=""):
    """{'head','image','image_w','image_h','published','page_desc','blocks':[('h2'|'p', metin)]} ya da None."""
    pp = _PageParser()
    pp.feed(page)
    pp.close()
    blocks = pp.blocks
    start = (pp.h1_index + 1) if pp.h1_index is not None else None
    if start is None:   # h1 bulunamazsa ilk uzun "Rüyada ..." paragrafından başla
        start = next((i for i, b in enumerate(blocks) if b["text"].lower().startswith("rüyada") and len(b["text"].split()) >= 12), None)
        if start is None:
            return None
    # Makale gövdesi, ilk cümlesi tabir adıyla ("Rüyada ... görmek") başlayan paragrafla başlar; ondan önceki her şey
    # (editör, yayınlanma, tarih, okuma süresi, paylaşım) üst bilgidir ve atılır.
    if listing_title:
        for i in range(start, len(blocks)):
            t = blocks[i]["text"]
            if (_words_start(t, listing_title) and len(t.split()) >= 8 and not _NOISE.search(t)
                    and not sanitize.is_meta_line(t) and not blocks[i]["bold"]):
                start = i
                break
    out = []
    for b in blocks[start:]:
        t = b["text"]
        if _STOP.search(t):
            break
        if _NOISE.search(t) or sanitize.is_meta_line(t):
            continue
        t = sanitize.clean_inline(t)
        if not t:
            continue
        words = len(t.split())
        if b["bold"] and words <= 14 and not t.endswith((".", "!", "?")):
            out.append(("h2", t))
        elif words >= 5:
            out.append(("p", t))
    while out and out[0][0] == "h2":   # metin başlıkla başlamasın
        out.pop(0)
    if not any(k == "p" for k, _ in out):
        return None
    m = pp.meta
    published = None
    raw = m.get("og:article:published_time") or m.get("article:published_time") or m.get("datePublished") or ""
    try:
        published = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc) if raw else None
    except ValueError:
        published = None
    img = m.get("og:image") or ""
    return {"image": img if img.startswith("https://") else "",
            "image_w": int(m["og:image:width"]) if str(m.get("og:image:width", "")).isdigit() else 1200,
            "image_h": int(m["og:image:height"]) if str(m.get("og:image:height", "")).isdigit() else 675,
            "published": published, "page_desc": m.get("description", "").strip(), "blocks": out}


# ============================================================ başlık / açıklama
_TAILS = [
    "Ne Anlama Gelir Neye İşaret", "Ne Anlama Gelir İslami Tabiri ve Yorumu", "Ne Anlama Gelir Neye İşaret Eder",
    "Ne Anlama Gelir Tabiri ve Yorumu", "Ne Anlama Gelir İslami Tabiri", "Ne Anlama Gelir Tabiri", "Tabiri Ne Anlama Gelir",
    "Ne Anlama Gelir", "İslami Tabiri ve Yorumu", "Tabiri ve Yorumu", "İslami Tabiri", "Tabiri", "Anlamı",
    "Ne Anlama Gelir Neye İşaret Eder İslami Tabiri",
]
_STRICT = re.compile(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ]")


def strict_title(t):
    """Yalnızca harf, rakam ve boşluk: nokta, virgül, ünlem, soru, iki nokta, tire, artı, alt çizgi, diyez, yıldız, tırnak yok."""
    t = news_local.clean_title(t)
    return re.sub(r"\s+", " ", _STRICT.sub(" ", t)).strip()


def build_title(head, key=0):
    """'Rüya ... Görmek' + sabit, doğru anlatım kalıbı => 50-60 karakter. Uyan kalıplar arasından `key` ile (tabir numarası) seçilir,
    böylece binlerce başlık aynı kalıba yığılmaz. Sığmazsa None (tabir atlanır)."""
    h = strict_title(head)
    if not h:
        return None
    lo, hi = config.SEO_TITLE_MIN, config.SEO_TITLE_MAX
    if lo <= len(h) <= hi:
        return h
    fits = [f"{h} {t}" for t in _TAILS if lo <= len(h) + 1 + len(t) <= hi]
    return fits[key % len(fits)] if fits else None


def build_desc(head, blocks, page_desc):
    lo, hi = config.META_MIN, config.META_MAX
    paras = [t for k, t in blocks if k == "p"]
    meta = ""
    for p in paras[:3]:
        for s in news_local._sentences(p):
            meta = (meta + " " + s).strip()
            if len(meta) >= lo:
                break
        if len(meta) >= lo:
            break
    if len(meta) > hi:
        cut = meta[:hi]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        meta = cut[:end + 1] if end >= lo else cut.rsplit(" ", 1)[0].rstrip(" ,;:-–—") + "…"
    key = article.tr_lower(strict_title(head))
    if key and key not in article.tr_lower(meta) and page_desc:
        meta = page_desc if len(page_desc) <= hi else page_desc[:hi].rsplit(" ", 1)[0] + "…"
    return meta


# ============================================================ HTML
def to_html(title, art):
    """Blogger editörüyle uyumlu sade HTML: ortalı büyük görsel (separator), h2 ve p."""
    parts = []
    if art.get("image"):
        parts.append(sanitize.figure_html(art["image"], title, art["image_w"], art["image_h"]))
    for kind, text in art["blocks"]:
        parts.append(f"<{kind}>{html.escape(text)}</{kind}>")
    return "\n".join(parts)


# ============================================================ akış
def _guid(i):
    return f"ruya-{i}"


def _id_of(guid):
    m = re.fullmatch(r"ruya-(\d+)", guid or "")
    return int(m.group(1)) if m else None


def _text(raw):
    return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else raw


class Ruya:
    def __init__(self, out_dir, site, now=None, fetch=None, sleep=None, state_path=None):
        self.out_dir, self.site = out_dir, site.rstrip("/")
        self.state_path = state_path or config.RUYA_STATE_FILE
        self.now = now or datetime.now(timezone.utc)
        self.cat = config.RUYA_CATEGORY
        self.fetch = fetch or (lambda url: _text(http.request(url, headers={"User-Agent": config.NEWS_UA, "Accept-Language": "tr-TR,tr;q=0.9"},
                                                               timeout=config.NEWS_FETCH_TIMEOUT)))
        self.sleep = time.sleep if sleep is None else sleep
        self.path = Path(out_dir) / "makale" / self.cat["slug"] / "rss.xml"

    def previous(self):
        try:
            items = feed.parse(self.path.read_text(encoding="utf-8"))
        except OSError:
            return []
        return [i for i in items if _id_of(i["guid"]) is not None]

    # ---- durum dosyası
    def load_state(self):
        st = {"cursor": 2, "order": [], "set": set()}
        try:
            text = Path(self.state_path).read_text(encoding="utf-8")
        except OSError:
            return st
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("cursor="):
                st["cursor"] = max(2, int(line[7:] or 2)) if line[7:].isdigit() else 2
            else:
                for tok in line.split():
                    if tok.isdigit() and int(tok) not in st["set"]:
                        st["order"].append(int(tok))
                        st["set"].add(int(tok))
        return st

    def save_state(self, st):
        path = Path(self.state_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        ids = [str(i) for i in st["order"]]
        lines = [" ".join(ids[n:n + 25]) for n in range(0, len(ids), 25)]
        path.write_text(f"cursor={st['cursor']}\n" + "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    @staticmethod
    def _mark(st, i):
        if i not in st["set"]:
            st["set"].add(i)
            st["order"].append(i)

    # ---- aday toplama: ana liste her zaman, arşiv imleçten
    def gather(self, st, need, keep):
        cands, seen = [], set()

        def take(listing, page):
            for it in sorted(listing, key=lambda i: i["id"], reverse=True):
                if it["id"] not in st["set"] and it["id"] not in seen:
                    seen.add(it["id"])
                    cands.append({**it, "page": page})

        take(parse_listing(self.fetch(page_url(1))), 1)   # ana liste okunamazsa çalışma hata verir
        page, fetched = max(2, st["cursor"]), 0
        while len(cands) < need + 5 and fetched < config.RUYA_MAX_PAGES_PER_RUN:
            self.sleep(config.RUYA_FETCH_DELAY)
            fetched += 1
            try:
                items = parse_listing(self.fetch(page_url(page)))
            except http.HttpError as e:
                if e.status not in (404, 410):   # geçici sunucu hatası: wrap yapma, kaldığı yerden devam
                    log(f"::warning::liste sayfası {page} okunamadı ({e.status})")
                    break
                items = []                       # 404/410: arşivin sonu
            except Exception as e:
                log(f"::warning::liste sayfası {page} okunamadı: {type(e).__name__}")
                break
            if not items:            # arşivin sonu
                if cands or page <= 2:
                    break            # önce eldeki yayınlanmamış tabirler tüketilir; döngü ancak hiçbiri kalmayınca baştan başlar
                log("[ruya] arşivin sonuna gelindi; tüm tabirler dolaşıldı, döngü baştan başlıyor.")
                st["order"] = [i for i in st["order"] if i in keep]
                st["set"] = set(st["order"])
                page = 2
                continue
            take(items, page)
            page += 1
        st["cursor"] = page   # run() tüketilmeyen sayfalar için geri alır
        return cands

    def make_item(self, cand, idx):
        try:
            art = parse_article(self.fetch(cand["url"]), cand["title"])
        except Exception as e:
            log(f"[ruya] {cand['id']} sayfa okunamadı: {type(e).__name__}: {e}")
            return None
        if not art:
            log(f"[ruya] {cand['id']} '{cand['title'][:40]}' içerik çıkarılamadı; atlandı")
            return None
        title = build_title(cand["title"], cand["id"])
        if not title:
            log(f"[ruya] {cand['id']} '{cand['title'][:40]}' için 50-60 karakterlik başlık kurulamadı; atlandı")
            return None
        head = strict_title(cand["title"])
        if not art["image"]:
            art["image"] = f"{config.RUYA_SITE}/d/ruya/t/{cand['id']}.jpg"
            art["image_w"], art["image_h"] = 600, 400
        pub = self.now - timedelta(seconds=idx)   # yayınlandığı an: en yeni üstte
        kws = [head, "Rüya Tabirleri", "İslami Rüya Tabiri", "Rüya Yorumu"]
        return {"title": title, "link": cand["url"], "desc": build_desc(head, art["blocks"], art["page_desc"]),
                "html": to_html(title, art), "pub": pub, "guid": _guid(cand["id"]), "keywords": kws}

    def run(self):
        prev = self.previous()
        feed_ids = {_id_of(i["guid"]) for i in prev}
        st = self.load_state()
        for i in sorted(feed_ids):
            self._mark(st, i)                       # akıştakiler yayınlanmış sayılır
        limit = config.RUYA_FEED_MAX if not prev else config.RUYA_PER_RUN
        cands = self.gather(st, limit, keep=feed_ids)
        items = []
        for cand in cands:
            if len(items) >= limit:
                break
            self.sleep(config.RUYA_FETCH_DELAY)
            item = self.make_item(cand, len(items))
            self._mark(st, cand["id"])              # yayınlandı ya da atlandı: tekrar denenmesin
            if item:
                items.append(item)
        # imleç: tüketilmeden kalan en eski arşiv sayfası (okunan ama kullanılmayan tabirler bir sonraki çalışmada alınır)
        left = [c["page"] for c in cands if c["id"] not in st["set"] and c["page"] >= 2]
        if left:
            st["cursor"] = min(left)
        self.save_state(st)
        if not items:
            log("[ruya] eklenecek yeni tabir yok; akış değişmedi.")
            return 0, len(prev)
        final = (items + prev)[:config.RUYA_FEED_MAX]
        xml = feed.render(self.cat, final, self.site, self.now)
        feed.validate(xml, self.cat["slug"])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(xml, encoding="utf-8")
        log(f"[ruya] {len(items)} yeni tabir üste eklendi; akışta {len(final)} tabir; kayıtlı tabir: {len(st['order'])}; arşiv imleci: sayfa {st['cursor']}.")
        return len(items), len(final)


def main():
    site = config.site_url()
    try:
        added, total = Ruya(os.environ.get("OUTPUT_DIR", "site"), site).run()
    except Exception as e:
        log(f"::error::rüya akışı üretilemedi: {type(e).__name__}: {e}")
        return 1
    text = f"| Akış | Eklenen | Akıştaki |\n|---|---|---|\n| Rüya Tabirleri | {added} | {total} |"
    log(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
