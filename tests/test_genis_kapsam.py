"""Yeni özellikler: günlük sayfa keşfi, birleşik RSS, kategori bazlı kaynak eşiği, günlük kategori kotası."""
import os
import random
import tempfile
import unittest
from datetime import datetime, timezone

from src import config, publisher, source_verifier, topic_discovery
from src.storage import Store
from tests import fixtures as F
from tests.test_rss import CAT, NOW, SITE, body, rec

REPO = config.ROOT
QUIET = lambda *a, **k: None


class DayWiki:
    """6 Aralık sayfası bağlantıları + normal arama."""
    def __init__(self):
        self.asked = []

    def page_links(self, title, max_total=800):
        self.asked.append(title)
        return [{"title": "Ali Veli"}, {"title": "1900"}, {"title": "Liste of x"}]

    def search(self, q, limit=50, offset=0):
        self.asked.append("q:" + q)
        return [{"title": "Ayşe Fatma"}]

    def category_members(self, c, max_total=300):
        return []

    def page_infos(self, titles):
        return {t: {"pageid": 100 + i, "title": t, "missing": False, "redirect": False, "disambiguation": False,
                    "length": 50000} for i, t in enumerate(titles)}


class GunlukKesifTests(unittest.TestCase):
    def test_gun_sayfasi_bugunun_tarihiyle_istenir(self):
        cat = {"slug": "tarihte-bugun", "label": "x", "search_queries": ["{gun} {ay} doğumlu"],
               "seed_categories": [], "day_pages": ["{gun} {ay}"]}
        w = DayWiki()
        known = {"pageids": set(), "norms": set(), "blocked_pageids": set()}
        out = topic_discovery.discover(w, cat, F.settings(), known, random.Random(1), QUIET,
                                       now=datetime(2026, 12, 6, tzinfo=timezone.utc))
        self.assertIn("6 Aralık", w.asked)
        self.assertIn("q:6 Aralık doğumlu", w.asked)
        titles = {c["title"] for c in out}
        self.assertIn("Ali Veli", titles)
        self.assertNotIn("1900", titles)          # yıl sayfaları elenir

    def test_gun_sayfasi_hatasi_aramayi_engellemez(self):
        class Bad(DayWiki):
            def page_links(self, *a, **k):
                from src.wikipedia_api import WikiError
                raise WikiError("x")
        cat = {"slug": "t", "label": "x", "search_queries": ["q"], "seed_categories": [], "day_pages": ["{gun} {ay}"]}
        known = {"pageids": set(), "norms": set(), "blocked_pageids": set()}
        out = topic_discovery.discover(Bad(), cat, F.settings(), known, random.Random(1), QUIET)
        self.assertEqual([c["title"] for c in out], ["Ayşe Fatma"])

    def test_ay_adlari(self):
        self.assertEqual(topic_discovery._fmt("{gun} {ay}", datetime(2026, 3, 9)), "9 Mart")
        self.assertEqual(topic_discovery._fmt("{x} {ay}", datetime(2026, 1, 1)), "{x} Ocak")


class KategoriAyariTests(unittest.TestCase):
    def test_yeni_kategoriler_gecerli_ve_gunluk_kota_hepsini_kapsar(self):
        cats = config.load_categories(REPO)
        self.assertGreaterEqual(len(cats), 50)
        s = config.load_settings(REPO, {})
        self.assertEqual(s["schedule"]["per_category_daily"], 1)
        self.assertTrue(s["ai"]["fallback_extractive"])
        # günlük kapasite (çalışma sayısı × çalışma başı makale) kategori sayısını karşılar
        self.assertGreaterEqual(8 * s["schedule"]["articles_per_run"], len(cats))
        for c in cats:
            for d in c.get("day_pages", []):
                self.assertIsInstance(d, str)

    def test_kategori_bazli_kaynak_esigi(self):
        import copy
        from unittest import mock
        dossier = {"title": "Konu", "en_title": "", "wikibase_item": "", "text": "x"}
        cat = {"slug": "a", "verifiers": ["openalex"], "min_independent_sources": 0}
        with mock.patch.dict(source_verifier.VERIFIERS, {"openalex": lambda *a: []}):
            r = source_verifier.verify(dossier, cat, object(), F.settings(), QUIET)
            self.assertTrue(r["sufficient"])
            cat2 = {"slug": "a", "verifiers": ["openalex"]}
            self.assertFalse(source_verifier.verify(dossier, cat2, object(), F.settings(), QUIET)["sufficient"])


class BirlesikBeslemeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.store = Store(self.root)
        self.cats = [CAT, {"slug": "mimari", "label": "Mimari", "description": "Mimari."}]

    def tearDown(self):
        self.tmp.cleanup()

    def run_pub(self, arts, **over):
        s = F.settings(schedule__all_feed_slug="tumu", **over)
        return publisher.publish_all(self.root, self.store, arts, self.cats, NOW, SITE, s, log=QUIET)

    def test_tum_kategoriler_tek_rss_de_toplanir(self):
        a, b = rec(1), rec(2)
        b["category"], b["category_label"], b["guid"] = "mimari", "Mimari", "wpr-mimari-2-abc"
        for r in (a, b):
            self.store.write_content(r["guid"], body())
        res = self.run_pub([a, b])
        self.assertIn("tumu", res["written"])
        self.assertEqual(res["problems"], [])
        xml = open(os.path.join(self.root, "public", "makale", "tumu", "rss.xml"), encoding="utf-8").read()
        self.assertEqual(xml.count("<item>"), 2)
        self.assertIn("<category>Mimari</category>", xml)             # her öğenin ilk etiketi kendi kategorisi
        self.assertIn("<category>Tarihi Yapılar</category>", xml)

    def test_birlesik_besleme_sinirlari_ve_kapatma(self):
        arts = [rec(i) for i in (1, 2, 3)]
        for r in arts:
            self.store.write_content(r["guid"], body())
        self.run_pub(arts, schedule__all_feed_items=2)
        xml = open(os.path.join(self.root, "public", "makale", "tumu", "rss.xml"), encoding="utf-8").read()
        self.assertEqual(xml.count("<item>"), 2)
        s = F.settings(schedule__all_feed_slug="")
        res = publisher.publish_all(self.root, self.store, arts, self.cats, NOW, SITE, s, log=QUIET)
        self.assertNotIn("tumu", res["written"])

    def test_icerigi_olmayan_birlesik_besleme_yazilmaz(self):
        res = self.run_pub([rec(1)])            # gövde dosyası yok
        self.assertNotIn("tumu", res["written"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "public", "makale", "tumu", "rss.xml")))


if __name__ == "__main__":
    unittest.main()
