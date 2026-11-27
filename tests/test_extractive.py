"""AI'sız (derleme) mod testleri. Sahte Wikipedia/HTTP kullanır; gerçek servis testi DEĞİLDİR."""
import os
import random
import shutil
import unittest

from src import quality_control as Q
from src.ai_client import AiConfigError
from src.article_engine import ArticleFormatError
from src.extractive_engine import ExtractiveEngine, _paragraphs
from src.html_builder import validate_html
from src import content_analyzer, pipeline as P
from tests import fixtures as F
from tests.test_pipeline import CAT, NOW, make_root, pipe, read

WORDS = ("deniz kıyı taş ışık gemi rüzgâr dalga liman kule ada yol harita yıl dönem usta işçi kayıt rapor karar "
         "plan proje yapı duvar temel çatı kapı pencere merdiven oda salon bahçe avlu köprü nehir göl dağ ova vadi "
         "orman tarla köy kasaba şehir pazar çarşı han hamam cami kilise saray kale sur hendek yağmur kar sis bulut "
         "güneş ay yıldız gökyüzü toprak su ateş hava ses renk biçim ölçü ağırlık uzunluk yükseklik genişlik derinlik "
         "malzeme yöntem araç gereç alet makine motor hat ağ iletişim ulaşım ticaret tarım hayvan bitki meyve tahıl "
         "balık kuş böcek ağaç çiçek yaprak kök tohum mevsim gün gece sabah akşam hafta ay çağ asır bölge sınır "
         "komşu halk topluluk aile çocuk yaşlı genç usta çırak öğretmen öğrenci kitap defter harf sözcük cümle "
         "anlam öykü masal efsane türkü şiir resim heykel müzik oyun yarış spor takım").split()


def make_text(seed=7, sections=6, paras=3):
    rng = random.Random(seed)

    def para():
        return " ".join(rng.sample(WORDS, 15).__iter__().__next__().capitalize() + " " + " ".join(rng.sample(WORDS, 14)) + "."
                        for _ in range(3))
    out = ["\n".join(para() for _ in range(3))]
    for i in range(sections):
        out.append(f"== Bölüm{'ABCDEFGHIJ'[i]} ==\n" + "\n".join(para() for _ in range(paras)))
    out.append("== Kaynakça ==\nBir kaynak satırı https://example.org/x ile.")
    return "\n\n".join(out)


def long_page(**kw):
    pg = F.page()
    pg["text"] = make_text(**kw)
    return pg


class EngineTests(unittest.TestCase):
    def build(self, pg=None):
        s = F.settings()
        d = content_analyzer.analyze(pg or long_page(), s)
        return ExtractiveEngine(s, lambda *a: None).write(dossier=d, verification=F.verification(), category={}, image=F.image(), hints={}), d

    def test_builds_valid_schema_article(self):
        art, d = self.build()
        self.assertEqual(art["body"][0]["type"], "p")
        self.assertGreaterEqual(sum(1 for b in art["body"] if b["type"] == "h2"), 3)
        self.assertLessEqual(len(art["meta_description"]), 160)
        self.assertLessEqual(len(art["seo_title"]), 60)
        self.assertTrue(art["slug"] and art["focus_keyword"] and 2 <= len(art["related_keywords"]) <= 6)
        self.assertNotIn("Kaynakça", [b.get("text") for b in art["body"]])
        self.assertIn("derlendi", art["source_notes"]["editorial_changes"])

    def test_paragraph_filter_drops_short_urls_and_splits_long(self):
        short = "Kısa bir satır."
        url = " ".join(["kelime"] * 20) + " https://example.org/a"
        mark = "- " + " ".join(["madde"] * 20)
        long = " ".join(" ".join(["söz"] * 14) + "." for _ in range(20))
        got = _paragraphs("\n".join([short, url, mark, long]))
        self.assertTrue(got)
        self.assertTrue(all("http" not in g and not g.startswith("-") for g in got))
        self.assertTrue(all(len(g.split()) <= 150 for g in got))
        self.assertGreater(len(got), 1)

    def test_split_keeps_abbreviations_and_splits_digit_started_sentences(self):
        from src.extractive_engine import _split_long
        base = " ".join(["kelime"] * 60) + " M.Ö. 300 yılında bitti. " + " ".join(["söz"] * 40) + ". 1887 yılında başladı " + " ".join(["bir"] * 60) + "."
        parts = _split_long(base)
        self.assertTrue(len(parts) >= 2)
        self.assertTrue(all(len(x.split()) <= 150 for x in parts))
        self.assertFalse(any(x.endswith("M.Ö.") for x in parts))

    def test_too_few_sections_rejected(self):
        with self.assertRaises(ArticleFormatError):
            self.build(long_page(sections=2))

    def test_extractive_mode_does_not_apply_originality_gate_but_standard_mode_does(self):
        from tests.test_quality import ctx
        art, d = self.build()
        c = ctx(art)
        c["dossier"] = d
        c["mode"] = "extractive"
        r = Q.evaluate(c)
        self.assertEqual(r["mode"], "extractive")
        self.assertFalse(any("kopya" in x for x in r["criticals"]), r["criticals"])
        self.assertTrue(r["components"]["ozgunluk"].get("excluded"))
        c2 = ctx(art)
        c2["dossier"] = d
        r2 = Q.evaluate(c2)
        self.assertTrue(any("kopya" in x for x in r2["criticals"]))


class PipelineExtractiveTests(unittest.TestCase):
    ENV = {"AI_PROVIDER": "none"}

    def setUp(self):
        self.root = make_root()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def load(self, name):
        import json
        with open(os.path.join(self.root, "data", name), encoding="utf-8") as f:
            return json.load(f)

    def test_publishes_without_any_api_key_and_never_calls_ai(self):
        ai = F.FakeAi()
        p = pipe(self.root, ai=ai, wiki=F.FakeWiki(long_page()), env=self.ENV)
        self.assertEqual(p.run(only=CAT), 0)
        self.assertEqual(ai.calls, [])
        a = self.load("articles.json")["articles"][0]
        self.assertEqual((a["mode"], a["ai"]["provider"]), ("extractive", "none"))
        self.assertGreaterEqual(a["word_count"], 700)
        self.assertGreaterEqual(a["score"], 90)
        feed = read(os.path.join(self.root, "public", "makale", CAT, "rss.xml"))
        self.assertIn("özgün bir anlatıma dönüştürülmüştür", feed)
        self.assertNotIn("yeniden yazılmıştır", feed)
        self.assertIn("derleme; özgün yazım değildir", feed)
        self.assertEqual(validate_html(read(os.path.join(self.root, "data", "content", a["content_file"]))), [])

    def test_no_key_needed_but_default_provider_still_requires_key(self):
        P.Pipeline(self.root, self.ENV, http=F.FakeHttp(), log=lambda *a: None)
        with self.assertRaises(AiConfigError):
            P.Pipeline(self.root, {}, http=F.FakeHttp(), log=lambda *a: None)

    def test_independent_sources_do_not_gate_in_extractive_mode(self):
        p = pipe(self.root, http=F.FakeHttp(openalex_hits=0), wiki=F.FakeWiki(long_page()), env=self.ENV)
        p.run(only=CAT)
        self.assertEqual(len(self.load("articles.json")["articles"]), 1)

    def test_license_and_image_gates_still_apply(self):
        class NoImg(F.FakeWiki):
            def commons_imageinfo(self, names, width=1200):
                return {}
        pipe(self.root, wiki=NoImg(long_page()), env=self.ENV).run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertEqual(self.load("failed_jobs.json")["jobs"][0]["stage"], "görsel")

    def test_unusable_source_is_rejected_with_reason(self):
        pipe(self.root, wiki=F.FakeWiki(long_page(sections=2)), env=self.ENV).run(only=CAT)
        self.assertEqual(self.load("articles.json")["articles"], [])
        self.assertTrue(any("bölüm" in r for r in self.load("failed_jobs.json")["jobs"][0]["reasons"]))

    def test_same_topic_not_republished(self):
        pipe(self.root, wiki=F.FakeWiki(long_page()), env=self.ENV).run(only=CAT)
        from datetime import timedelta
        pipe(self.root, wiki=F.FakeWiki(long_page()), env=self.ENV, now=NOW + timedelta(hours=6)).run(only=CAT)
        self.assertEqual(len(self.load("articles.json")["articles"]), 1)


if __name__ == "__main__":
    unittest.main()
