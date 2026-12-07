"""Ana akış.

Her aday konu için sıra: sayfa al -> çözümle -> tekrar ön kontrolü -> bağımsız kaynak doğrulama -> görsel ve lisans
-> (yapay zekâ ile yaz -> SEO -> HTML -> tekrar/kalite ön denetimi -> bağımsız denetçi -> nihai kalite) -> kayıt.
Yapay zekâ çıktısı hiçbir zaman doğrudan RSS'e yazılmaz; yalnızca tüm denetimleri geçen makale kayda alınır ve RSS
bu kayıtlardan kurulur. Hata kodları: 0 başarılı, 1 üretim/yayın hatası, 2 yapılandırma hatası.
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from collections import Counter
from datetime import datetime, timezone

from . import (content_analyzer, duplicate_checker, license_manager, publisher, quality_control, rss_generator,
               seo_engine, source_verifier, topic_discovery, update_queue)
from .ai_client import AiConfigError, AiError, AiInfraError, build_ai_client
from .article_engine import ArticleEngine, ArticleFormatError
from .extractive_engine import ExtractiveEngine
from .config import ConfigError, ROOT, get_contact, get_site_url, load_categories, load_settings
from .html_builder import blocks_to_text, build_body, paragraphs
from .http_client import BudgetExceeded, HttpClient, HttpError
from .image_engine import ImageEngine
from .storage import Store
from .text_utils import norm_title, sentences, sha
from .wikipedia_api import WikipediaClient, WikiError


class InfraError(RuntimeError):
    """Ağ / AI servisi sorunu: konu başarısızlığı sayılmaz."""


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class Pipeline:
    def __init__(self, root, env, *, http=None, ai=None, now=None, log=print, rebuild_only=False):
        self.root, self.env, self.log = root, env, log
        self.now = now or datetime.now(timezone.utc)
        self.s = load_settings(root, env)
        self.cats = load_categories(root)
        self.site_url = get_site_url(env)
        self.store = Store(root)
        ua = f"WikipediaPremiumRSS/1.0 ({get_contact(env)})"
        h = self.s["http"]
        self.http = http or HttpClient(ua, timeout=h["timeout"], retries=h["retries"], pause=h["pause"],
                                       max_requests=h["max_requests_per_run"])
        self.wiki = WikipediaClient(self.http, lang=self.s["wikipedia"]["lang"], api=self.s["wikipedia"]["api"],
                                    commons_api=self.s["wikipedia"]["commons_api"], log=log)
        self.images = ImageEngine(self.wiki, self.http, self.s, log)
        self.rebuild_only = rebuild_only
        self.extractive = self.s["ai"]["provider"] == "none"     # AI'sız derleme modu
        self.engine = None
        self.ai = None
        if not rebuild_only:
            if self.extractive:
                self.engine = ExtractiveEngine(self.s, log)
            else:
                if ai is None:
                    ai = build_ai_client(self.s, HttpClient(ua, timeout=self.s["ai"]["timeout"], retries=0, pause=0.0), env, log)
                self.ai = ai
                self.engine = ArticleEngine(ai, self.s, log)
        self.history = self.store.load("history.json")
        self.articles_doc = self.store.load("articles.json")
        self.failed = self.store.load("failed_jobs.json")
        self.licenses = self.store.load("licenses.json")
        self.queue = self.store.load("update_queue.json")
        self.arts: list[dict] = self.articles_doc["articles"]
        self._rights = None
        self.stats = Counter()

    # ------------------------------------------------------------------ kayıt
    def flush(self):
        self.store.save("articles.json", self.articles_doc)
        self.store.save("history.json", self.history)
        self.store.save("failed_jobs.json", self.failed)
        self.store.save("licenses.json", self.licenses)
        self.store.save("update_queue.json", self.queue)

    def fail(self, cat, cand, stage, reasons, *, score=None, count=True):
        reasons = [str(r)[:400] for r in reasons][:10]
        self.failed["jobs"].append({"time": iso(self.now), "category": cat["slug"], "title": cand["title"],
                                    "pageid": cand["pageid"], "stage": stage, "reasons": reasons, "score": score})
        if count:
            t = self.history["topics"].setdefault(str(cand["pageid"]), {"title": cand["title"], "attempts": 0})
            t.update({"status": "failed", "attempts": int(t.get("attempts", 0)) + 1, "last": iso(self.now),
                      "category": cat["slug"], "stage": stage})
        self.stats["failed"] += 1
        self.log(f"✗ {cand['title']} [{stage}]: {reasons[0] if reasons else ''}")

    def known(self) -> dict:
        t = self.history["topics"]
        maxf = int(self.s["schedule"]["max_failures_per_topic"])
        return {
            "pageids": {a["pageid"] for a in self.arts},
            "norms": {(a.get("fingerprint") or {}).get("norm_topic") for a in self.arts},
            "blocked_pageids": {int(k) for k, v in t.items() if v.get("status") == "failed" and v.get("attempts", 0) >= maxf},
        }

    def hints(self, cat) -> dict:
        recent = sorted(self.arts, key=lambda a: a["pub"], reverse=True)
        same = [a for a in recent if a["category"] == cat["slug"]][:8]
        return {"openings": [a.get("opening", "") for a in same if a.get("opening")],
                "closings": [a.get("closing", "") for a in same if a.get("closing")],
                "titles": [a["title"] for a in recent]}

    def _switch_extractive(self, err) -> bool:
        """Tüm AI sağlayıcıları tükendiyse (ayar açıksa) bu çalışmanın geri kalanını AI'sız derlemeyle sürdürür."""
        if self.extractive or self.rebuild_only or not self.s["ai"].get("fallback_extractive"):
            return False
        self.extractive = True
        self.engine = ExtractiveEngine(self.s, self.log)
        self.log(f"::warning::AI sağlayıcıları tükendi; bu çalışmanın kalanı AI'sız derlemeyle sürdürülüyor: {str(err)[:200]}")
        return True

    # ------------------------------------------------------------------ tek konu
    def process(self, cat: dict, cand: dict) -> str:
        """-> 'published' | 'failed'. Altyapı sorununda InfraError atar."""
        s, log = self.s, self.log
        try:
            page = self.wiki.fetch_page(cand["title"])
        except WikiError as e:
            self.fail(cat, cand, "sayfa", [e])
            return "failed"
        except HttpError as e:
            raise InfraError(str(e))
        if page["disambiguation"] or page["redirect"]:
            self.fail(cat, cand, "sayfa", ["anlam ayrımı ya da yönlendirme sayfası"])
            return "failed"
        dossier = content_analyzer.analyze(page, s)
        if dossier["char_count"] < int(s["wikipedia"]["min_source_chars"]):
            self.fail(cat, cand, "kaynak", [f"kaynak metin kısa ({dossier['char_count']} karakter)"])
            return "failed"
        checker = duplicate_checker.DuplicateChecker(self.arts, s)
        dr = checker.check_topic(pageid=page["pageid"], url=page["url"], title=page["title"])
        if dr:
            self.fail(cat, cand, "tekrar", dr, count=True)
            return "failed"

        try:
            ver = source_verifier.verify(dossier, cat, self.http, s, log, self.now)
        except source_verifier.VerifierInfraError as e:
            if not self.extractive:
                raise InfraError(str(e))
            ver = {"independent": [], "crosschecks": [], "conflicts": [], "queries": [], "errors": [str(e)],
                   "sufficient": False, "required": 0, "reason": "doğrulama servisleri yanıt vermedi", "checked_at": iso(self.now)}
        if not ver["sufficient"] and not self.extractive:
            self.fail(cat, cand, "doğrulama", [ver["reason"]] + ver["errors"][:2])
            return "failed"

        image, rejected = self.images.find(dossier)
        if not image:
            self.fail(cat, cand, "görsel", ["lisanslı, erişilebilir görsel bulunamadı"] + rejected[:4])
            return "failed"

        creation = self.wiki.creation_info(page["pageid"])
        if self._rights is None:
            self._rights = self.wiki.rights()
        hints = self.hints(cat)
        guid = f"wpr-{cat['slug']}-{page['pageid']}-{sha(page['title'] + str(page['revid']), 8)}"
        attribution = license_manager.wiki_attribution_text(page["title"], page["revid"], self.extractive)
        caption = license_manager.image_caption(image)
        rights = license_manager.rights_text(page["title"], page["revid"], self.extractive)

        feedback, prev, report, article, seo, html, dup, review = None, None, None, None, None, "", {}, None
        last_err = ""
        for attempt in range(int(s["article"]["max_revisions"]) + 1):
            review = None
            try:
                article = self.engine.write(dossier=dossier, verification=ver, category=cat, image=image,
                                            hints=hints, feedback=feedback, previous=prev)
            except AiInfraError as e:
                if self._switch_extractive(e):
                    return self.process(cat, cand)
                raise InfraError(str(e))
            except AiError as e:
                feedback, prev, last_err = [f"Önceki çıktı kullanılamadı: {e}"], None, str(e)
                log(f"  ! deneme {attempt + 1}: {e}")
                if self.extractive:
                    break          # derleme belirlenimcidir; yeniden denemek aynı sonucu verir
                continue
            seo = seo_engine.normalize(article, cat["slug"], self.site_url)
            art_html = {**article, "image": {"alt": seo["image_alt"], "title": seo["image_title"],
                                              "description": seo["image_description"]}}
            html = build_body(art_html, image, caption, attribution)
            text = blocks_to_text(article["body"], headings=False)
            dup = checker.check_article(text=text, topic_title=page["title"], article_title=seo["title"])
            paras = paragraphs(article["body"])
            rec = self.make_record(cat, page, dossier, guid, article, seo, image, rights, dup, paras, None, creation)
            rss_problems = rss_generator.validate_feed(
                rss_generator.build_feed(cat, [(rec, html)], self.now, self.site_url, s), 1)
            if any(a["guid"] == guid for a in self.arts):
                rss_problems.append("guid zaten kullanılmış")
            ctx = {"settings": s, "article": article, "seo": seo, "dossier": dossier, "verification": ver,
                   "image": image, "dup": dup, "html": html, "hints": hints, "rss_problems": rss_problems,
                   "has_source_record": True, "review": None, "mode": "extractive" if self.extractive else "ai"}
            report = quality_control.evaluate(ctx)
            if self.extractive:
                review = {}        # denetçi çağrısı yok; kapı kural tabanlı denetimdir
                if not report["passed"]:
                    log(f"  ! derleme reddedildi: {(report['criticals'] or ['puan düşük'])[0]}")
                break
            if not report["pre_ok"]:
                feedback, prev = report["feedback"], article
                log(f"  ! deneme {attempt + 1}: ön denetim kritik: {report['criticals'][0]}")
                continue
            for _ in range(2):          # denetçi yanıtı bozuksa bir kez daha dene
                try:
                    review = self.engine.review(article=article, dossier=dossier, verification=ver)
                    break
                except AiInfraError as e:
                    if self._switch_extractive(e):
                        return self.process(cat, cand)
                    raise InfraError(str(e))
                except AiError as e:
                    log(f"  ! denetçi yanıtı geçersiz: {e}")
            if review is None:
                feedback, prev = ["Denetçi yanıtı alınamadı"], article
                continue
            ctx["review"] = review
            report = quality_control.evaluate(ctx)
            log(f"  deneme {attempt + 1}: puan {report['score']} (eşik {report['min_score']}), kritik: {len(report['criticals'])}")
            if report["passed"]:
                break
            feedback, prev = report["feedback"], article
        else:
            report = report or {"score": None, "criticals": ["üretim başarısız"]}
        if not (report and report.get("passed") and review is not None):
            self.fail(cat, cand, "kalite", (report or {}).get("criticals") or [last_err or "makale üretilemedi"],
                      score=(report or {}).get("score"))
            return "failed"

        rec = self.make_record(cat, page, dossier, guid, article, seo, image, rights, dup, paragraphs(article["body"]),
                               report, creation)
        rec["source_notes"] = article["source_notes"]
        rec["content_file"] = self.store.write_content(guid, html)
        self.arts.append(rec)
        self.licenses["records"][guid] = license_manager.source_record(
            page=page, dossier=dossier, verification=ver, notes=article["source_notes"],
            access_iso=iso(self.now), creation=creation, rights=self._rights, image=image)
        self.history["topics"][str(page["pageid"])] = {"title": page["title"], "status": "published", "category": cat["slug"],
                                                       "guid": guid, "last": iso(self.now), "attempts": 0}
        ch = self.history["categories"].setdefault(cat["slug"], {"count": 0, "last_pub": "", "items": []})
        ch["count"] += 1
        ch["last_pub"] = rec["pub"]
        ch["items"].append({"guid": guid, "title": rec["title"], "pageid": page["pageid"], "pub": rec["pub"]})
        self.flush()
        self.stats["published"] += 1
        log(f"✓ yayına alındı: {rec['title']} [{cat['slug']}] — {report['word_count']} kelime, puan {report['score']}")
        return "published"

    def make_record(self, cat, page, dossier, guid, article, seo, image, rights, dup, paras, report, creation):
        first = sentences(paras[0])[0] if paras else ""
        last = sentences(paras[-1])[0] if paras else ""
        return {
            "guid": guid, "category": cat["slug"], "category_label": cat["label"], "pageid": page["pageid"],
            "title": seo["title"], "summary": " ".join(article["summary"].split())[:300],
            "source_title": page["title"], "source_url": page["url"], "source_length": page.get("length", 0),
            "revid": page["revid"], "pub": iso(self.now), "date": self.now.strftime("%Y-%m-%d"),
            "seo": seo, "image": image, "rights": rights, "opening": first, "closing": last,
            "word_count": (report or {}).get("word_count"), "score": (report or {}).get("score"),
            "quality": {k: round(v["fraction"] * v["weight"], 2) for k, v in (report or {}).get("components", {}).items()},
            "fingerprint": dup.get("fingerprint"), "update_checked": iso(self.now),
            "ai": {"provider": "none" if self.extractive else self.s["ai"]["provider"],
                   "model": "" if self.extractive else (getattr(self.ai, "last_model", "") or self.s["ai"]["model"])},
            "mode": "extractive" if self.extractive else "ai",
            "created": creation.get("created", ""),
        }

    # ------------------------------------------------------------------ ana akış
    def category_order(self, only: str | None) -> list[dict]:
        cnt = Counter(a["category"] for a in self.arts)
        today = self.now.strftime("%Y-%m-%d")
        tcnt = Counter(a["category"] for a in self.arts if a.get("date") == today)
        last = {c["slug"]: (self.history["categories"].get(c["slug"]) or {}).get("last_pub", "") for c in self.cats}
        cats = [c for c in self.cats if not only or c["slug"] == only]
        # önce bugün en az üretilen kategori (günlük kategori kotası), sonra toplam sayı ve son yayın zamanı
        return sorted(cats, key=lambda c: (tcnt[c["slug"]], cnt[c["slug"]], last[c["slug"]], c["slug"]))

    def generate(self, limit: int | None, only: str | None) -> None:
        sch = self.s["schedule"]
        today = self.now.strftime("%Y-%m-%d")
        done_today = sum(1 for a in self.arts if a["date"] == today)
        per_cat = int(sch.get("per_category_daily", 0) or 0)     # her kategoriden günde en az bu kadar makale
        daily = int(sch["daily_limit"])
        if daily > 0 and per_cat > 0:
            daily = max(daily, per_cat * len(self.cats))         # kategori kotası toplam sınırdan küçük kalamaz
        cap = min(limit or int(sch["articles_per_run"]), daily - done_today)
        if cap <= 0:
            self.log(f"Günlük sınıra ulaşıldı ({done_today}/{daily}); yeni makale üretilmeyecek.")
            return
        ping = getattr(self.ai, "ping", None)
        if ping:                       # anahtar/model/kota sorunuysa Wikipedia ve doğrulama istekleri boşa harcanmasın
            try:
                ping()
            except AiError as e:
                if not self._switch_extractive(e):      # ayar açıksa AI'sız derlemeyle devam eder, hata sayılmaz
                    self.stats["infra"] += 1
                    self.log(f"::error::AI ön kontrolü başarısız, üretim atlandı: {e}")
                    self.failed["jobs"].append({"time": iso(self.now), "category": "-", "title": "-", "pageid": 0,
                                                "stage": "altyapı", "reasons": [str(e)[:400]], "score": None})
                    return
        rng = random.Random(f"{today}-{len(self.arts)}-{self.now.hour}")
        today_cnt = Counter(a["category"] for a in self.arts if a["date"] == today)
        attempts = streak = 0
        # Deneme sınırı, istenen makale sayısından küçük kalamaz (çalışma başı hedef büyüdüğünde 4 denemede kesilmesin);
        # varsayılan 1 makale/çalışma için sınır ayardaki değerde (4) kalır.
        max_attempts = max(int(sch["max_attempts_per_run"]), cap * 4)
        progress = True
        while progress and self.stats["published"] < cap and attempts < max_attempts:
            # Kota açıksa tur tekrarlanır (her turda kategori başına en fazla 1 makale); kota kapalıysa tek tur.
            progress = False
            for cat in self.category_order(only):
                if self.stats["published"] >= cap or attempts >= max_attempts:
                    break
                if per_cat > 0 and today_cnt[cat["slug"]] >= per_cat:
                    continue
                self.log(f"== {cat['label']} ({cat['slug']}) bugün {today_cnt[cat['slug']]}/{per_cat or '-'}")
                try:
                    cands = topic_discovery.discover(self.wiki, cat, self.s, self.known(), rng, self.log, now=self.now)
                except (WikiError, HttpError) as e:
                    self.log(f"::warning::konu keşfi başarısız: {e}")
                    streak += 1
                    if streak >= int(sch["max_infra_errors"]):
                        return
                    continue
                for cand in cands:
                    if self.stats["published"] >= cap or attempts >= max_attempts:
                        break
                    attempts += 1
                    try:
                        out = self.process(cat, cand)
                        streak = 0
                    except (InfraError, BudgetExceeded) as e:
                        streak += 1
                        self.stats["infra"] += 1
                        self.log(f"::warning::altyapı hatası: {e}")
                        self.failed["jobs"].append({"time": iso(self.now), "category": cat["slug"], "title": cand["title"],
                                                    "pageid": cand["pageid"], "stage": "altyapı", "reasons": [str(e)[:300]],
                                                    "score": None})
                        if streak >= int(sch["max_infra_errors"]) or isinstance(e, BudgetExceeded):
                            self.log("::error::art arda altyapı hatası/bütçe aşımı; çalışma durduruluyor")
                            return
                        continue
                    if out == "published":
                        today_cnt[cat["slug"]] += 1
                        progress = True
                        break
            if per_cat <= 0:
                break

    def run(self, limit=None, only=None) -> int:
        log = self.log
        try:
            if not self.rebuild_only:
                try:
                    update_queue.scan(self.wiki, self.arts, self.queue, self.s, iso(self.now), log)
                except BudgetExceeded:
                    pass
                self.generate(limit, only)
        finally:
            self.flush()
        removed = self.store.prune_content(self.arts, int(self.s["schedule"]["feed_items"]),
                                           int(self.s["schedule"]["content_keep_days"]), self.now)
        if removed:
            self.store.save("articles.json", self.articles_doc)
        res = publisher.publish_all(self.root, self.store, self.arts, self.cats, self.now, self.site_url, self.s, log)
        for slug in res["written"]:
            log(f"RSS: {self.site_url}/makale/{slug}/rss.xml")
        self.summary(res)
        if res["problems"]:
            for p in res["problems"]:
                log(f"::error::{p}")
            return 1
        if self.stats["infra"] and not self.stats["published"]:
            return 1
        return 0

    def summary(self, res):
        path = self.env.get("GITHUB_STEP_SUMMARY")
        usage = getattr(getattr(self, "ai", None), "usage", {}) or {}
        lines = ["### Wikipedia Premium RSS", f"- Yeni makale: {self.stats['published']}",
                 f"- Reddedilen/başarısız konu: {self.stats['failed']}", f"- Altyapı hatası: {self.stats['infra']}",
                 f"- Toplam makale: {len(self.arts)}", f"- Yazılan RSS: {', '.join(res['written']) or '-'}",
                 f"- HTTP istekleri: {self.http.count}", f"- AI: {usage}"]
        if path:
            try:
                with open(path, "a", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass
        self.log("\n".join(lines))


# ---------------------------------------------------------------------- CLI
def check_categories(root, env) -> int:
    """Seed kategorilerinin ve arama sorgularının canlı API'de gerçekten sonuç verip vermediğini sınar."""
    s, cats = load_settings(root, env), load_categories(root)
    http = HttpClient(f"WikipediaPremiumRSS/1.0 ({get_contact(env)})", timeout=s["http"]["timeout"])
    wiki = WikipediaClient(http, lang=s["wikipedia"]["lang"], api=s["wikipedia"]["api"])
    bad = 0
    for c in cats:
        for sc in c["seed_categories"]:
            n = len(wiki.category_members(sc, 20))
            print(f"{c['slug']:26s} kategori {sc!r}: {n} madde" + ("  <-- BOŞ/YOK" if not n else ""))
            bad += not n
        for q in c["search_queries"][:2]:
            n = len(wiki.search(q, 5))
            print(f"{c['slug']:26s} arama {q!r}: {n} sonuç" + ("  <-- BOŞ" if not n else ""))
            bad += not n
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Wikipedia Premium RSS motoru")
    ap.add_argument("--root", default=ROOT)
    ap.add_argument("--count", type=int, help="bu çalışmada en fazla yeni makale")
    ap.add_argument("--category", help="yalnızca bu kategori (slug)")
    ap.add_argument("--rebuild-only", action="store_true", help="yeni makale üretme; yalnızca RSS'leri kayıtlardan yeniden kur")
    ap.add_argument("--check-categories", action="store_true", help="kategori tanımlarını canlı API'de sına")
    a = ap.parse_args(argv)
    try:
        if a.check_categories:
            try:
                return check_categories(a.root, os.environ)
            except (HttpError, WikiError) as e:
                print(f"::error::Vikipedi API'sine ulaşılamadı: {e}")
                return 1
        p = Pipeline(a.root, os.environ, rebuild_only=a.rebuild_only)
        if a.category and a.category not in {c["slug"] for c in p.cats}:
            print(f"::error::bilinmeyen kategori: {a.category}")
            return 2
        return p.run(limit=a.count, only=a.category)
    except (ConfigError, AiConfigError) as e:
        print(f"::error::{e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
