"""Uçtan uca akış testleri. Sahte Wikipedia/HTTP/AI kullanır: bunlar MANTIK testleridir, gerçek servis testi DEĞİLDİR."""
import contextlib
import copy
import io
import json
import os
import random
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from unittest import mock

from src import pipeline as P, rss_generator as R, source_verifier, topic_discovery, update_queue
from src.ai_client import AiConfigError, AiInfraError
from src.http_client import HttpError
from src.image_engine import ImageEngine
from tests import fixtures as F

NOW = datetime(2026, 11, 26, 6, 0, tzinfo=timezone.utc)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = "tarihi-yapilar"
QUIET = lambda *a: None


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def make_root():
    d = tempfile.mkdtemp()
    shutil.copytree(os.path.join(REPO, "config"), os.path.join(d, "config"))
    path = os.path.join(d, "config", "settings.json")
    with open(path, encoding="utf-8") as f:
        s = json.load(f)
    s["wikipedia"].update(min_source_chars=1500, min_page_bytes=1000)
    s["http"]["pause"] = 0
    s["ai"].update(F.NEUTRAL_AI)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(s, f)
    return d


def pipe(root, ai=None, http=None, wiki=None, now=NOW, env=None, rebuild=False):
    env = {"AI_API_KEY": "k"} if env is None else env
    p = P.Pipeline(root, env, http=http or F.FakeHttp(), ai=ai or (None if rebuild else F.FakeAi()), now=now,
                   log=QUIET, rebuild_only=rebuild)
    p.wiki = wiki or F.FakeWiki()
    p.images = ImageEngine(p.wiki, p.http, p.s, QUIET)
    return p


class FailingAi:
    usage = {}

    def complete_json(self, *a, **k):
        raise AiInfraError("AI servisine ulaşılamadı")


class PingFailAi(FailingAi):
    def ping(self):
        raise AiInfraError("429: kota yok")


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.root = make_root()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def load(self, name):
        with open(os.path.join(self.root, "data", name), encoding="utf-8") as f:
            return json.load(f)

    def feed_path(self, cat=CAT):
        return os.path.join(self.root, "public", "makale", cat, "rss.xml")

    # ------------------------------------------------------------ mutlu yol
    def test_happy_path_publishes_valid_category_feed(self):
        ai = F.FakeAi()
        p = pipe(self.root, ai=ai, env={"AI_API_KEY": "k", "GITHUB_REPOSITORY": "Ahmet/film-rss"})
        self.assertEqual(p.run(only=CAT), 0)
        arts = self.load("articles.json")["articles"]
        self.assertEqual(len(arts), 1)
        a = arts[0]
        self.assertEqual(a["category"], CAT)
        self.assertGreaterEqual(a["score"], 90)
        self.assertGreaterEqual(a["word_count"], 400)
        self.assertEqual([c[0] for c in ai.calls], ["write", "review"])
        xml = read(self.feed_path())
        self.assertEqual(R.validate_feed(xml, expect_items=1), [])
        root = ET.fromstring(xml.encode())
        self.assertEqual(root.find("channel").find("{%s}link" % R.NS["atom"]).get("href"),
                         f"https://ahmet.github.io/film-rss/makale/{CAT}/rss.xml")
        self.assertEqual(root.find("channel/item/guid").text, a["guid"])
        # diğer kategorilerde boş RSS yok; public içinde yalnızca RSS var (kategori beslemesi + tüm kategorileri toplayan "tumu")
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "public", "makale"))), sorted([CAT, "tumu"]))
        self.assertEqual(R.validate_feed(read(os.path.join(self.root, "public", "makale", "tumu", "rss.xml")), expect_items=1), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "public", "index.html")))
        self.assertEqual(self.load("failed_jobs.json")["jobs"], [])

    def test_internal_records_complete(self):
        pipe(self.root).run(only=CAT)
        lic = self.load("licenses.json")["records"]
        guid = self.load("articles.json")["articles"][0]["guid"]
        w = lic[guid]["wikipedia"]
        self.assertEqual((w["pageid"], w["revid"]), (4242, 777001))
        self.assertTrue(w["accessed"] and w["license_url"])
        self.assertTrue(lic[guid]["independent_sources"])
        self.assertTrue(lic[guid]["editorial_changes"])
        hist = self.load("history.json")
        self.assertEqual(hist["topics"]["4242"]["status"], "published")
        self.assertEqual(hist["categories"][CAT]["count"], 1)
        self.assertTrue(os.path.exists(os.path.join(self.root, "data", "content", guid + ".html")))
        art = self.load("articles.json")["articles"][0]
        self.assertEqual(len(art["fingerprint"]["minhash"]), 64)
        self.assertTrue(art["seo"]["suggested_url"].endswith(f"/makale/{CAT}/{art['seo']['slug']}/"))

    def test_second_run_does_not_republish_same_topic(self):
        pipe(self.root).run(only=CAT)
        good = read(self.feed_path())
        ai2 = F.FakeAi()
        p2 = pipe(self.root, ai=ai2, now=NOW + timedelta(hours=6))
        self.assertEqual(p2.run(only=CAT), 0)
        self.assertEqual(len(self.load("articles.json")["articles"]), 1)
        self.assertEqual(ai2.calls, [])          # aday yok: AI'ya hiç gidilmedi (gereksiz istek yok)
        self.assertEqual(read(self.feed_path()).count("<item>"), good.count("<item>"))

    def test_same_topic_with_different_pageid_blocked_by_normalized_name(self):
        pipe(self.root).run(only=CAT)
        pg = F.page()
        pg.update(pageid=9999, title="Aytaş Feneri (yapı)", url="https://tr.wikipedia.org/wiki/Aytaş_Feneri_(yapı)")
        ai = F.FakeAi()
        p = pipe(self.root, ai=ai, wiki=F.FakeWiki(pg), now=NOW + timedelta(hours=6))
        p.run(only=CAT)
        self.assertEqual(len(self.load("articles.json")["articles"]), 1)

    def test_daily_limit_respected_without_calling_ai(self):
        ai = F.FakeAi()
        p = pipe(self.root, ai=ai, env={"AI_API_KEY": "k", "DAILY_LIMIT": "0"})
        self.assertEqual(p.run(), 0)
        self.assertEqual(ai.calls, [])
        self.assertEqual(self.load("articles.json")["articles"], [])

    # ------------------------------------------------------------ ret yolları
    def failed(self):
        return self.load("failed_jobs.json")["jobs"]

    def test_insufficient_independent_sources_blocks_publication(self):
        ai = F.FakeAi()
        p = pipe(self.root, ai=ai, http=F.FakeHttp(openalex_hits=1))
        p.run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertEqual(self.failed()[0]["stage"], "doğrulama")
        self.assertEqual(ai.calls, [])           # doğrulama başarısızsa AI maliyeti yok
        self.assertFalse(os.path.exists(self.feed_path()))

    def test_no_licensed_image_blocks_publication(self):
        class NoImg(F.FakeWiki):
            def commons_imageinfo(self, names, width=1200):
                return {}
        ai = F.FakeAi()
        pipe(self.root, ai=ai, wiki=NoImg()).run(only=CAT)
        self.assertEqual(self.failed()[0]["stage"], "görsel")
        self.assertEqual(ai.calls, [])

    def test_unlicensed_image_blocks_publication(self):
        class NC(F.FakeWiki):
            def commons_imageinfo(self, names, width=1200):
                d = super().commons_imageinfo(names, width)
                d["File:Aytas Feneri.jpg"]["extmetadata"] = F.ext(short="CC BY-NC 4.0")
                return d
        pipe(self.root, wiki=NC()).run(only=CAT)
        self.assertEqual(self.failed()[0]["stage"], "görsel")

    def test_broken_ai_json_is_retried_with_feedback(self):
        broken = F.article()
        del broken["title"]
        ai = F.FakeAi(articles=[broken, F.article()])
        pipe(self.root, ai=ai).run(only=CAT)
        self.assertEqual(len(self.load("articles.json")["articles"]), 1)
        writes = [c for c in ai.calls if c[0] == "write"]
        self.assertEqual(len(writes), 2)
        self.assertIn("ÖNCEKİ DENEMENİN SORUNLARI", writes[1][1])

    def test_short_article_fails_after_bounded_revisions(self):
        short = F.article()
        short["body"] = [dict(b, text=" ".join(b["text"].split()[:30])) if b["type"] == "p" else b
                         for b in short["body"][:10]]            # 3 bölüm var ama 400 kelimenin altında
        ai = F.FakeAi(articles=[short])
        p = pipe(self.root, ai=ai)
        p.run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertEqual(len([c for c in ai.calls if c[0] == "write"]), p.s["article"]["max_revisions"] + 1)
        job = self.failed()[0]
        self.assertEqual(job["stage"], "kalite")
        self.assertTrue(any("kısa" in r for r in job["reasons"]))
        self.assertFalse(os.path.exists(self.feed_path()))

    def test_hallucinated_years_never_reach_rss(self):
        bad = F.article()
        bad["body"][0]["text"] += " Fener 1923, 1950 ve 1977 yıllarında da büyük değişimler geçirdi."
        pipe(self.root, ai=F.FakeAi(articles=[bad])).run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertTrue(any("yıl" in r for r in self.failed()[0]["reasons"]))

    def test_reviewer_reject_blocks_publication(self):
        rv = copy.deepcopy(F.REVIEW)
        rv["verdict"] = "reject"
        rv["issues"] = [{"severity": "critical", "type": "uydurma", "text": "x", "explanation": "kaynakta yok"}]
        pipe(self.root, ai=F.FakeAi(review=rv)).run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertEqual(self.failed()[0]["stage"], "kalite")

    def test_low_score_without_criticals_is_rejected(self):
        rv = copy.deepcopy(F.REVIEW)
        rv["scores"] = {k: 75 for k in rv["scores"]}
        pipe(self.root, ai=F.FakeAi(review=rv)).run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertTrue(any("ortalaması düşük" in r for r in self.failed()[0]["reasons"]))

    def test_ai_outage_is_infra_error_not_topic_failure(self):
        p = pipe(self.root, ai=FailingAi())
        self.assertEqual(p.run(only=CAT), 1)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertEqual(self.failed()[0]["stage"], "altyapı")
        self.assertEqual(self.load("history.json")["topics"], {})      # konu 'başarısız' sayılmadı

    def test_ai_preflight_failure_skips_all_wikipedia_work(self):
        class CountingWiki(F.FakeWiki):
            calls = 0

            def search(self, *a, **k):
                CountingWiki.calls += 1
                return super().search(*a, **k)
        http = F.FakeHttp()
        p = pipe(self.root, ai=PingFailAi(), http=http, wiki=CountingWiki())
        self.assertEqual(p.run(only=CAT), 1)
        self.assertEqual(CountingWiki.calls, 0)       # konu keşfine hiç geçilmedi
        self.assertEqual(http.count, 0)               # doğrulama istekleri boşa gitmedi
        self.assertEqual(self.failed()[0]["stage"], "altyapı")

    def test_topic_blocked_after_max_failures(self):
        short = F.article()
        short["body"] = [dict(b, text=" ".join(b["text"].split()[:30])) if b["type"] == "p" else b
                         for b in short["body"][:10]]            # 3 bölüm var ama 400 kelimenin altında
        for i in range(3):
            pipe(self.root, ai=F.FakeAi(articles=[short]), now=NOW + timedelta(hours=6 * i)).run(only=CAT)
        topic = self.load("history.json")["topics"]["4242"]
        self.assertEqual(topic["attempts"], 2)        # 3. çalışmada aday listesine hiç girmedi

    # ------------------------------------------------------------ yapılandırma ve dayanıklılık
    def test_missing_api_key_errors_instead_of_fake_content(self):
        with self.assertRaises(AiConfigError):
            P.Pipeline(self.root, {}, http=F.FakeHttp(), log=QUIET)
        out = io.StringIO()      # beklenen ::error:: satırları Actions günlüğünde sahte hata etiketi oluşturmasın
        with mock.patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(out):
            self.assertEqual(P.main(["--root", self.root]), 2)
        self.assertIn("AI_API_KEY", out.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.root, "data", "articles.json")))

    def test_unknown_category_is_config_error(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"AI_API_KEY": "k"}, clear=True), contextlib.redirect_stdout(out):
            self.assertEqual(P.main(["--root", self.root, "--category", "yok"]), 2)
        self.assertIn("bilinmeyen kategori", out.getvalue())

    def test_rebuild_only_needs_no_ai_key_and_restores_feed(self):
        pipe(self.root).run(only=CAT)
        os.remove(self.feed_path())
        self.assertEqual(pipe(self.root, env={}, rebuild=True).run(), 0)
        self.assertTrue(os.path.exists(self.feed_path()))

    def test_forbidden_public_file_fails_run(self):
        os.makedirs(os.path.join(self.root, "public"), exist_ok=True)
        with open(os.path.join(self.root, "public", "index.html"), "w") as f:
            f.write("x")
        self.assertEqual(pipe(self.root, rebuild=True, env={}).run(), 1)

    def test_corrupt_data_file_falls_back_to_backup(self):
        pipe(self.root).run(only=CAT)
        path = os.path.join(self.root, "data", "articles.json")
        with open(path, "w") as f:
            f.write("{bozuk json")
        with open(path + ".bak", "w", encoding="utf-8") as f:
            json.dump({"version": 1, "articles": [{"guid": "g", "category": CAT, "pub": "2026-01-01T00:00:00Z"}]}, f)
        from src.storage import Store
        self.assertEqual(Store(self.root).load("articles.json")["articles"][0]["guid"], "g")

    def test_category_order_balances_by_count_then_recency(self):
        p = pipe(self.root)
        p.arts.extend([{"category": "bilim", "pub": "x", "date": "d"}] * 3 + [{"category": "tarih", "pub": "x", "date": "d"}])
        order = [c["slug"] for c in p.category_order(None)]
        self.assertEqual(order[-2:], ["tarih", "bilim"])
        self.assertEqual([c["slug"] for c in p.category_order("mimari")], ["mimari"])

    def test_update_scan_queues_changed_pages_without_regenerating(self):
        pipe(self.root).run(only=CAT)
        class Changed(F.FakeWiki):
            def latest_revisions(self, titles):
                return {t: {"revid": 999999, "length": 40000, "pageid": 4242} for t in titles}
        ai = F.FakeAi()
        p = pipe(self.root, ai=ai, wiki=Changed(), now=NOW + timedelta(hours=6))
        p.run(only=CAT)
        q = self.load("update_queue.json")["items"]
        self.assertEqual(len(q), 1)
        self.assertEqual((q[0]["status"], q[0]["new_revid"]), ("pending", 999999))
        self.assertEqual(len(self.load("articles.json")["articles"]), 1)
        # aynı değişiklik ikinci kez kuyruğa eklenmez
        pipe(self.root, wiki=Changed(), now=NOW + timedelta(hours=12)).run(only=CAT)
        self.assertEqual(len(self.load("update_queue.json")["items"]), 1)

    def test_small_source_change_not_queued(self):
        pipe(self.root).run(only=CAT)
        class Tiny(F.FakeWiki):
            def latest_revisions(self, titles):
                return {t: {"revid": 888888, "length": 22100, "pageid": 4242} for t in titles}
        pipe(self.root, wiki=Tiny(), now=NOW + timedelta(hours=6)).run(only=CAT)
        self.assertEqual(self.load("update_queue.json")["items"], [])

    def test_previous_feed_preserved_when_new_feed_invalid(self):
        pipe(self.root).run(only=CAT)
        good = read(self.feed_path())
        guid = self.load("articles.json")["articles"][0]["guid"]
        with open(os.path.join(self.root, "data", "content", guid + ".html"), "w", encoding="utf-8") as f:
            f.write("<div>bozuk</div>")
        self.assertEqual(pipe(self.root, rebuild=True, env={}).run(), 1)
        self.assertEqual(read(self.feed_path()), good)


class VerifierTests(unittest.TestCase):
    def cat(self):
        return {"slug": CAT, "verifiers": ["openalex", "crossref"]}

    def test_sufficient_with_english_title_from_wikipedia_langlinks(self):
        v = source_verifier.verify(F.dossier(), self.cat(), F.FakeHttp(), F.settings(), QUIET)
        self.assertTrue(v["sufficient"])
        self.assertGreaterEqual(len(v["independent"]), 2)
        self.assertTrue(all(e["url"] and e["relevance"] >= 0.6 for e in v["independent"]))

    def test_irrelevant_results_do_not_count(self):
        class Noise(F.FakeHttp):
            def get_json(self, url, params=None, **kw):
                if "openalex" in url:
                    return {"results": [{"id": "https://openalex.org/W9", "doi": "https://doi.org/x", "title": "Protein folding in yeast",
                                         "publication_year": 2020, "primary_location": {"source": {"display_name": "J"}}}] * 5}
                return super().get_json(url, params, **kw)
        v = source_verifier.verify(F.dossier(), self.cat(), Noise(), F.settings(), QUIET)
        self.assertFalse(v["sufficient"])

    def test_wikidata_conflict_reported(self):
        class Conflict(F.FakeHttp):
            def get_json(self, url, params=None, **kw):
                if "wikidata" in url:
                    return {"entities": {"Q999001": {"labels": {}, "claims": {"P571": [{"mainsnak": {"datavalue": {"value": {"time": "+1880-00-00T00:00:00Z"}}}}]}}}}
                return super().get_json(url, params, **kw)
        v = source_verifier.verify(F.dossier(), self.cat(), Conflict(), F.settings(), QUIET)
        self.assertTrue(v["conflicts"])
        self.assertFalse(v["crosschecks"][0]["in_wikipedia_text"])

    def test_wikidata_agreement_recorded(self):
        v = source_verifier.verify(F.dossier(), self.cat(), F.FakeHttp(), F.settings(), QUIET)
        self.assertTrue(v["crosschecks"][0]["in_wikipedia_text"])
        self.assertEqual(v["conflicts"], [])

    def test_all_services_down_is_infra_error(self):
        class Down(F.FakeHttp):
            def get_json(self, url, params=None, **kw):
                raise HttpError("kapalı", transient=True)
        with self.assertRaises(source_verifier.VerifierInfraError):
            source_verifier.verify(F.dossier(), self.cat(), Down(), F.settings(), QUIET)

    def test_one_verifier_failing_does_not_break_others(self):
        class Partial(F.FakeHttp):
            def get_json(self, url, params=None, **kw):
                if "crossref" in url:
                    raise HttpError("kapalı", transient=True)
                return super().get_json(url, params, **kw)
        v = source_verifier.verify(F.dossier(), self.cat(), Partial(), F.settings(), QUIET)
        self.assertTrue(v["sufficient"])
        self.assertTrue(v["errors"])


class DiscoveryTests(unittest.TestCase):
    def test_filters_disambiguation_redirect_short_known_and_lists(self):
        class W(F.FakeWiki):
            def search(self, q, limit=50, offset=0):
                return [{"title": t, "pageid": 0} for t in ["İyi Madde", "Anlam", "Yönlendirme", "Kısa", "Bilinen", "Liste (x)", "Tarihi yapılar listesi", "1987"]]

            def page_infos(self, titles):
                base = {"missing": False, "redirect": False, "disambiguation": False, "length": 30000}
                m = {"İyi Madde": dict(base, pageid=1), "Anlam": dict(base, pageid=2, disambiguation=True),
                     "Yönlendirme": dict(base, pageid=3, redirect=True), "Kısa": dict(base, pageid=4, length=100),
                     "Bilinen": dict(base, pageid=5)}
                return {t: dict(v, title=t) for t, v in m.items() if t in titles}
        cat = {"slug": CAT, "search_queries": ["a"], "seed_categories": []}
        known = {"pageids": {5}, "norms": set(), "blocked_pageids": set()}
        out = topic_discovery.discover(W(), cat, F.settings(), known, random.Random(1), QUIET)
        self.assertEqual([c["title"] for c in out], ["İyi Madde"])

    def test_seed_category_failure_is_tolerated(self):
        from src.wikipedia_api import WikiError
        class W(F.FakeWiki):
            def category_members(self, c, max_total=300):
                raise WikiError("yok")
        cat = {"slug": CAT, "search_queries": ["a"], "seed_categories": ["Olmayan"]}
        out = topic_discovery.discover(W(), cat, F.settings(), {"pageids": set(), "norms": set(), "blocked_pageids": set()}, random.Random(1), QUIET)
        self.assertEqual(len(out), 1)


class ConfigTests(unittest.TestCase):
    def test_env_overrides_and_site_url(self):
        from src import config
        s = config.load_settings(REPO, {"AI_MODEL": "m1", "AI_PROVIDER": " Anthropic ", "FEED_ITEMS": "10", "AI_TEMPERATURE": "0.2"})
        self.assertEqual((s["ai"]["model"], s["ai"]["provider"], s["schedule"]["feed_items"], s["ai"]["temperature"]), ("m1", "anthropic", 10, 0.2))
        with self.assertRaises(config.ConfigError):
            config.load_settings(REPO, {"FEED_ITEMS": "abc"})
        self.assertEqual(config.get_site_url({"GITHUB_REPOSITORY": "Ali/Proje"}), "https://ali.github.io/Proje")
        self.assertEqual(config.get_site_url({"GITHUB_REPOSITORY": "Ali/ali.github.io"}), "https://ali.github.io")
        self.assertEqual(config.get_site_url({"SITE_URL": "https://x.org/a/"}), "https://x.org/a")

    def test_categories_complete_and_match_required_list(self):
        from src import config
        slugs = [c["slug"] for c in config.load_categories(REPO)]
        required = """bilim teknoloji uzay-astronomi tarih antik-uygarliklar arkeoloji cografya doga hayvanlar insanlik-tarihi buluslar
                      muhendislik mimari kultur-sanat mitoloji biyografiler cografi-kesifler tarihi-yapilar dunya-mirasi bilimsel-kesifler
                      onemli-olaylar ilginc-tarihsel-gercekler ruya-tabirleri""".split()
        self.assertTrue(set(required) <= set(slugs))           # çekirdek 23 kategori korunur; yenileri eklenebilir
        self.assertEqual(len(slugs), len(set(slugs)))
        for must in ("tarihte-bugun", "tarihte-bugun-biyografi", "gunun-makalesi", "nostaljik-esyalar", "nostaljik-filmler",
                     "eski-cag", "orta-cag", "yeni-cag", "yakin-cag"):
            self.assertIn(must, slugs)


if __name__ == "__main__":
    unittest.main()
