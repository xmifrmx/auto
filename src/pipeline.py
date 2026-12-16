"""Üretim akışı: önceki akışları oku -> yeni makaleleri üret -> akışları kur, doğrula, yaz.

Hiçbir makale/kayıt dosyası tutulmaz. Tek durum kaynağı, yayındaki önceki rss.xml dosyalarıdır:
bunlar yalnızca (a) tekrar önleme ve (b) 36 saatlik kayan pencere için okunur, sonra yenisiyle değiştirilir.
"""
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import article, config, feed, http, llm, offline, wiki


def log(msg):
    print(msg, flush=True)


class Run:
    def __init__(self, pool, now=None, site=None, load_previous=None, wiki_api=wiki, rng=None, deadline=None, writer=None):
        self.pool = pool
        self.writer = writer  # None: LLM havuzu; işlev: yapay zekâsız yerel derleme
        self.topic_tries = config.OFFLINE_TOPIC_TRIES if writer else config.TOPIC_TRIES
        self.now = now or datetime.now(timezone.utc)
        self.today = self.now.astimezone(config.TR_TZ).date()
        self.site = site or config.site_url()
        self.load_previous = load_previous or self._fetch_live
        self.wiki = wiki_api
        self.rng = rng or random.Random()
        self.deadline = deadline or (time.monotonic() + config.RUN_DEADLINE_SECONDS)
        self.lock = threading.Lock()
        self.used_ids = set()
        self.titles = []
        self.previous = {}

    # ---------- önceki akışlar ----------
    def _fetch_live(self, cat):
        e = None
        for attempt in range(3):  # geçici ağ/sunucu hatasında geçmiş akışı yanlışlıkla sıfırlamamak için yeniden dene
            try:
                return feed.parse(http.request(feed.feed_url(self.site, cat), timeout=20))
            except http.HttpError as err:
                e = err
                if err.status not in (-1, 429, 500, 502, 503, 504):
                    break  # 404 gibi kesin yanıt: yeniden denemenin anlamı yok
                time.sleep(2 * (attempt + 1))
        log(f"[{cat['slug']}] önceki akış okunamadı ({e}); boş başlanıyor")
        return []

    def load_all_previous(self):
        for cat in config.CATEGORIES:
            items = [i for i in self.load_previous(cat)   # yasaklı (peygamber / "üzerine") eski öğeler akıştan temizlenir
                     if not article.is_prophet(i["title"]) and not article.has_ustune(i["title"])]
            self.previous[cat["slug"]] = items
            for it in items:
                self.titles.append(it["title"])
                parts = it["guid"].split("-")
                if len(parts) > 1 and parts[0] == "wpr" and parts[1].isdigit():
                    self.used_ids.add(int(parts[1]))

    # ---------- konu ve makale ----------
    def expired(self):
        return time.monotonic() > self.deadline

    def exhausted(self):
        active = getattr(self.pool, "active", None)
        return bool(active) and not active()

    def claim(self, pageid):
        with self.lock:
            if pageid in self.used_ids:
                return False
            self.used_ids.add(pageid)
            return True

    def pick_today(self, cat):
        events = self.wiki.today_events(self.today)
        self.rng.shuffle(events)
        label = f"{self.today.day} {wiki.MONTHS[self.today.month - 1]}"
        for year, text in events[:6]:
            query = " ".join(text.split()[:12])
            for cand in self.wiki.search_pages(query):
                if article.is_prophet(cand["title"]):
                    continue
                if self.claim(cand["pageid"]):
                    src = self.wiki.fetch_source(cand["pageid"])
                    if src and article.is_prophet(src["title"], src["text"]):
                        log(f"[{cat['slug']}] '{src['title']}' peygamber maddesi; atlandı")
                        continue
                    if src:
                        src["today"] = f"Bugün {label}. Yıldönümü olayı: {year} – {text}"
                        return src
        return None

    @staticmethod
    def relevant(cat, src):
        """Yalnızca 'require' tanımlı kategorilerde (ör. Türk Şiiri) konu dışı maddeleri eler; diğerleri etkilenmez."""
        req = cat.get("require")
        if not req:
            return True
        pattern, total, lead, *rest = req
        lead_pattern = rest[0] if rest and rest[0] else pattern
        reject = rest[1] if len(rest) > 1 else None
        lead_reject = rest[2] if len(rest) > 2 else None
        title_require = rest[3] if len(rest) > 3 else None
        text, title = article.tr_lower(src["text"]), article.tr_lower(src.get("title", ""))
        if title_require and not title_require.search(title):
            return False
        if reject and reject.search(title):
            return False
        if lead_reject and lead_reject.search(text[:lead]):
            return False
        return len(pattern.findall(text)) >= total and bool(lead_pattern.search(text[:lead]))

    def pick_regular(self, cat):
        for cand in self.wiki.find_candidates(cat, self.rng)[:8]:
            if article.is_prophet(cand["title"]):
                continue
            if self.claim(cand["pageid"]):
                src = self.wiki.fetch_source(cand["pageid"], cat["person"])
                if src and article.is_prophet(src["title"], src["text"]):
                    log(f"[{cat['slug']}] '{src['title']}' peygamber maddesi; atlandı")
                    continue
                if src and not self.relevant(cat, src):
                    log(f"[{cat['slug']}] '{src['title']}' konu dışı; atlandı")
                    continue
                if src:
                    return src
        return None

    def write_article(self, cat, src):
        if self.writer:
            with self.lock:
                known = list(self.titles)
            try:
                art = self.writer(cat, src, known)
            except article.ArticleError as e:
                log(f"[{cat['slug']}] '{src['title']}' uygun değil: {e}")
                return None
            log(f"[{cat['slug']}] '{src['title']}' derlendi (yerel)")
            return art
        feedback, avoid = None, set()
        for attempt in range(1, config.LLM_TRIES + 1):
            if self.expired():
                return None
            with self.lock:
                known = list(self.titles)
            raw, provider = self.pool.complete(article.build_messages(cat, src, feedback), avoid)
            try:
                art = article.validate(raw, src, known, cat)
            except article.ArticleError as e:
                feedback = e.problems
                avoid.add(provider)
                log(f"[{cat['slug']}] '{src['title']}' deneme {attempt} ({provider}) reddedildi: {e}")
                continue
            log(f"[{cat['slug']}] '{src['title']}' kabul edildi ({provider}, deneme {attempt})")
            return art
        return None

    def produce(self, cat, kind, index):
        try:
            for topic_try in range(self.topic_tries):
                if self.expired() or self.exhausted():
                    break
                src = None
                try:
                    if kind == "today" and (topic_try == 0 or cat.get("today")):
                        src = self.pick_today(cat)
                        if not src:
                            log(f"[{cat['slug']}] bugünün olayı için uygun madde yok; sıradan konuya geçiliyor")
                    src = src or (None if cat.get("today") else self.pick_regular(cat))  # Tarihte Bugün: bugünün olayı yoksa konu uydurulmaz
                except http.HttpError as e:  # geçici Vikipedi hatası (429/5xx) kategoriyi bırakmasın; sonraki denemeye geç
                    log(f"::warning::[{cat['slug']}] Vikipedi isteği başarısız ({e.status}); yeniden deneniyor")
                    time.sleep(5)
                    continue
                if not src:
                    log(f"[{cat['slug']}] uygun kaynak madde bulunamadı (deneme {topic_try + 1})")
                    continue
                art = self.write_article(cat, src)
                if art:
                    with self.lock:
                        self.titles.append(art["title"])
                    images = []
                    fetch_images = getattr(self.wiki, "fetch_images", None)
                    if fetch_images:  # görsel bulunamazsa ya da hata olursa makale görselsiz yayınlanır
                        try:
                            images = fetch_images(src["pageid"])
                        except Exception as e:
                            log(f"[{cat['slug']}] görseller alınamadı ({type(e).__name__}); görselsiz devam")
                    return {"title": art["title"], "link": src["url"], "desc": art["desc"],
                            "html": article.to_html(art["blocks"], src, config.ATTRIBUTION, images),
                            "pub": self.now - timedelta(seconds=index),
                            "guid": f"wpr-{src['pageid']}-{self.now:%Y%m%d%H%M}",
                            "keywords": art["keywords"]}
        except llm.LLMError as e:
            log(f"::warning::[{cat['slug']}] üretim durdu: {e}")
        except Exception as e:  # bir kategorideki beklenmedik hata diğerlerini durdurmasın
            log(f"::warning::[{cat['slug']}] beklenmedik hata: {type(e).__name__}: {e}")
        return None

    # ---------- akış kurma ----------
    def merge(self, cat, new_items):
        prev = sorted(self.previous.get(cat["slug"], []), key=lambda i: i["pub"], reverse=True)
        if new_items:
            cutoff = self.now - timedelta(hours=cat.get("age_hours") or config.FEED_AGE_HOURS)
            prev = [i for i in prev if i["pub"] >= cutoff]
        merged = sorted(new_items, key=lambda i: i["pub"], reverse=True) + prev
        return merged[:cat["feed_max"]]

    def build_feed(self, cat, new_items):
        for items in (self.merge(cat, new_items), self.merge(cat, [])):
            xml = feed.render(cat, items, self.site, self.now)
            try:
                feed.validate(xml, cat["slug"])
                return xml, items
            except ValueError as e:
                log(f"::error::[{cat['slug']}] XML doğrulaması başarısız: {e}")
        return None, []

    def run(self, out_dir):
        self.load_all_previous()
        tasks = []
        for cat in config.CATEGORIES:
            for i in range(cat["per_run"]):
                kind = "today" if cat.get("today") or (cat["slug"] == "tarih-ve-olaylar" and i == 0) else "regular"
                tasks.append((cat, kind, len(tasks)))
        new = {c["slug"]: [] for c in config.CATEGORIES}
        with ThreadPoolExecutor(max_workers=config.WORKERS) as ex:
            for (cat, _, _), item in zip(tasks, ex.map(lambda t: self.produce(*t), tasks)):
                if item:
                    new[cat["slug"]].append(item)
        report, empty = [], []
        for cat in config.CATEGORIES:
            xml, items = self.build_feed(cat, new[cat["slug"]])
            if xml and items:  # öğesiz akış yayınlanmaz: canlı akışı boşla ezmemek için
                path = Path(out_dir) / "makale" / cat["slug"] / "rss.xml"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(xml, encoding="utf-8")
            if not items:
                empty.append(cat["name"])
            report.append((cat["name"], len(new[cat["slug"]]), len(items)))
        return report, empty


def summarize(report, empty, pool):
    lines = ["| Kategori | Yeni | Akıştaki |", "|---|---|---|"] + [f"| {n} | {a} | {b} |" for n, a, b in report]
    if pool.max_calls:
        lines.append(f"\nModel isteği: {pool.calls}/{pool.max_calls}. "
                     f"Devre dışı kalan servisler: {[p.name + ' (' + p.disabled + ')' for p in pool.providers if p.disabled] or 'yok'}")
    else:
        lines.append("\nMod: yerel derleme (yapay zekâ kullanılmadı).")
    if empty:
        lines.append(f"\n**Makalesiz kalan akışlar:** {', '.join(empty)}")
    text = "\n".join(lines)
    log(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def main(argv=None):
    providers = llm.build_providers()
    if providers:
        log("Etkin servisler: " + ", ".join(f"{p.name}={p.model}" for p in providers))
        pool, writer = llm.LLMPool(providers), None
    else:
        log("Yapay zekâ anahtarı yok: yapay zekâsız yerel derleme modu kullanılıyor.")
        config.SOURCE_CHARS = config.OFFLINE_SOURCE_CHARS  # derleme için kaynak metin kırpılmaz
        pool, writer = offline.OfflinePool(), offline.compose
    run = Run(pool, writer=writer)
    report, empty = run.run(os.environ.get("OUTPUT_DIR", "site"))
    summarize(report, empty, pool)
    if empty and len(empty) == len(config.CATEGORIES):  # hiçbir akış yok: gerçek hata
        log(f"::error::{len(empty)} akışta hiç makale yok: {', '.join(empty)}")
        return 1
    if empty:  # birkaç akış bu turda boş kaldı: yayın sürer, sonraki turda dolar
        log(f"::warning::{len(empty)} akışta henüz makale yok (sonraki çalışmada dolacak): {', '.join(empty)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
