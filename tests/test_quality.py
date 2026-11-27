import copy
import unittest
from src import duplicate_checker as D, license_manager as L, quality_control as Q, seo_engine
from src.article_engine import validate_article_json, validate_review, ArticleFormatError, target_range
from src.html_builder import blocks_to_text, build_body
from tests import fixtures as F


def ctx(art=None, review=True, **over):
    s = F.settings()
    art = art or F.article()
    seo = seo_engine.normalize(art, "tarihi-yapilar", "https://u.github.io/r")
    img = over.pop("image", F.image())
    html = build_body({**art, "image": {"alt": seo["image_alt"], "title": seo["image_title"], "description": seo["image_description"]}},
                      img, L.image_caption(img) if img else "", L.wiki_attribution_text("Aytaş Feneri", 1))
    text = blocks_to_text(art["body"], headings=False)
    c = {"settings": s, "article": art, "seo": seo, "dossier": F.dossier(s), "verification": F.verification(), "image": img,
         "dup": D.DuplicateChecker([], s).check_article(text=text, topic_title="Aytaş Feneri", article_title=seo["title"]),
         "html": html, "hints": {}, "rss_problems": [], "has_source_record": True,
         "review": validate_review(copy.deepcopy(F.REVIEW)) if review else None}
    c.update(over)
    return c


class QualityTests(unittest.TestCase):
    def test_weights_sum_to_100_and_cover_required_checks(self):
        self.assertEqual(sum(Q.WEIGHTS.values()), 100)
        self.assertEqual(len(Q.WEIGHTS), 18)

    def test_good_article_passes(self):
        r = Q.evaluate(ctx())
        self.assertTrue(r["passed"], (r["score"], r["criticals"], r["notes"]))
        self.assertGreaterEqual(r["score"], 90)
        self.assertGreaterEqual(r["word_count"], 700)

    def test_missing_review_blocks_publication_but_pre_ok(self):
        r = Q.evaluate(ctx(review=False))
        self.assertFalse(r["passed"])
        self.assertTrue(r["pre_ok"])
        self.assertTrue(r["review_missing"])

    def test_short_article_is_critical(self):
        a = F.article()
        a["body"] = a["body"][:6]
        r = Q.evaluate(ctx(a))
        self.assertFalse(r["passed"])
        self.assertTrue(any("çok kısa" in c for c in r["criticals"]))

    def test_verbatim_copy_from_source_is_critical(self):
        a = F.article()
        src = F.SOURCE_TEXT.split("== Işık sistemi ==")[1].split("== Bekçiler ==")[0].strip()
        a["body"][2]["text"] = src
        r = Q.evaluate(ctx(a))
        self.assertFalse(r["passed"])
        self.assertTrue(any("kopya" in c for c in r["criticals"]), r["criticals"])

    def test_invented_years_are_critical(self):
        a = F.article()
        a["body"][0]["text"] += " Fener 1923 yılında, 1950 yılında ve 1977 yılında da değişti."
        r = Q.evaluate(ctx(a))
        self.assertFalse(r["passed"])
        self.assertEqual(set(r["unsupported"]["years"]), {"1923", "1950", "1977"})

    def test_invented_numbers_flagged(self):
        a = F.article()
        a["body"][0]["text"] += " Kulede 4500 tuğla, 9300 çivi ve 77.000 vida kullanıldı."
        r = Q.evaluate(ctx(a))
        self.assertFalse(r["passed"])
        self.assertTrue(r["unsupported"]["numbers"])

    def test_invented_names_lower_score(self):
        a = F.article()
        a["body"][0]["text"] += " Bu arada Zeynep Karaca, Murat Bozkurt ve Orhan Demirtaş da fenerde çalışmıştı; Karadeniz Limanı'nda da anılırdı."
        r = Q.evaluate(ctx(a))
        self.assertTrue(r["unsupported"]["names"])
        self.assertLess(r["components"]["isim_dogrulugu"]["fraction"], 0.7)

    def test_reviewer_critical_issue_blocks(self):
        c = ctx()
        c["review"]["issues"].append({"severity": "critical", "type": "uydurma", "text": "x", "explanation": "kaynakta yok"})
        r = Q.evaluate(c)
        self.assertFalse(r["passed"])
        self.assertTrue(any(x.startswith("denetçi:") for x in r["criticals"]))

    def test_reviewer_reject_and_low_factual_block(self):
        c = ctx()
        c["review"]["verdict"] = "reject"
        self.assertFalse(Q.evaluate(c)["passed"])
        c = ctx()
        c["review"]["scores"]["factual"] = 40
        self.assertFalse(Q.evaluate(c)["passed"])

    def test_cliches_and_ai_phrases_penalized(self):
        a = F.article()
        a["body"][0]["text"] = "Elbette, bu makalede fenerin tarihin derinliklerine uzanan eşsiz bir hikâyesi ve zengin bir mirası anlatılacak."
        r = Q.evaluate(ctx(a))
        self.assertLess(r["components"]["dogal_anlatim"]["fraction"], 0.7)

    def test_generic_closing_penalized(self):
        a = F.article()
        a["body"][-1]["text"] = "Sonuç olarak Aytaş Feneri önemli bir yapıdır ve bu yüzden korunmalıdır, bu konuda herkes aynı fikirdedir."
        r = Q.evaluate(ctx(a))
        self.assertIn("dogal_anlatim", r["notes"])

    def test_repetition_detected(self):
        a = F.article()
        a["body"].insert(2, copy.deepcopy(a["body"][3]))
        r = Q.evaluate(ctx(a))
        self.assertTrue(r["notes"].get("tekrar_kontrolu") or r["notes"].get("paragraf_butunlugu"))

    def test_missing_or_unlicensed_image_is_critical(self):
        r = Q.evaluate(ctx(image=None))
        self.assertTrue(any("görsel" in c for c in r["criticals"]))
        bad = F.image()
        bad["license"] = "CC BY-NC 4.0"
        r = Q.evaluate(ctx(image=bad))
        self.assertFalse(r["passed"])
        unchecked = F.image()
        unchecked["url_checked"] = False
        self.assertFalse(Q.evaluate(ctx(image=unchecked))["passed"])

    def test_insufficient_sources_is_critical(self):
        c = ctx()
        c["verification"] = F.verification(n=1)
        r = Q.evaluate(c)
        self.assertFalse(r["passed"])
        self.assertTrue(any("bağımsız kaynak" in x for x in r["criticals"]))

    def test_duplicate_is_critical(self):
        c = ctx()
        c["dup"] = {"duplicate": True, "reasons": ["çok benzer"], "scores": {}}
        self.assertFalse(Q.evaluate(c)["passed"])

    def test_bad_html_and_rss_problems_are_critical(self):
        c = ctx()
        c["html"] = c["html"] + "<div>x</div>"
        self.assertFalse(Q.evaluate(c)["passed"])
        self.assertFalse(Q.evaluate(ctx(rss_problems=["x"]))["passed"])

    def test_missing_attribution_is_critical(self):
        c = ctx()
        c["html"] = c["html"].replace("CC BY-SA 4.0", "lisans")
        self.assertFalse(Q.evaluate(c)["passed"])

    def test_unresolved_conflict_penalized(self):
        c = ctx()
        c["verification"]["conflicts"] = ["Wikidata kuruluş tarihi olarak 1880 yılını gösteriyor."]
        r = Q.evaluate(c)
        self.assertIn("bilimsel_tutarlilik", r["notes"])

    def test_low_reviewer_average_blocks_even_when_rules_pass(self):
        c = ctx()
        c["review"]["scores"] = {k: 75.0 for k in c["review"]["scores"]}
        r = Q.evaluate(c)
        self.assertFalse(r["passed"])
        self.assertTrue(any("ortalaması düşük" in x for x in r["criticals"]))

    def test_min_score_threshold_respected(self):
        c = ctx()
        c["settings"]["quality"]["min_score"] = 100
        c["review"]["scores"]["factual"] = 70
        r = Q.evaluate(c)
        self.assertFalse(r["passed"])
        self.assertFalse(r["criticals"])


class SeoAndSchemaTests(unittest.TestCase):
    def test_meta_description_trimmed_to_160_and_flagged_if_raw_too_long(self):
        a = F.article()
        a["meta_description"] = ("Uzun bir açıklama cümlesi. " * 12).strip()
        seo = seo_engine.normalize(a, "tarih", "https://u.github.io/r")
        self.assertLessEqual(len(seo["meta_description"]), 160)
        raw = dict(seo, meta_description=a["meta_description"])
        self.assertTrue(any(s == "critical" for s, _ in seo_engine.issues(raw, "x", [])))

    def test_seo_title_limit_slug_and_url(self):
        a = F.article()
        a["seo_title"] = "Çok " * 30
        seo = seo_engine.normalize(a, "tarihi-yapilar", "https://u.github.io/r/")
        self.assertLessEqual(len(seo["seo_title"]), 60)
        self.assertEqual(seo["suggested_url"], "https://u.github.io/r/makale/tarihi-yapilar/aytas-feneri-tarihi/")

    def test_clickbait_title_flagged(self):
        seo = seo_engine.normalize(F.article(), "tarih", "https://u")
        seo["title"] = "ŞOK! Bu fener hakkında kimse bilmiyor, inanamayacaksınız"
        self.assertTrue(any("tıklama" in m or "abartılı" in m for _, m in seo_engine.issues(seo, "x", [])))

    def test_reused_title_critical(self):
        seo = seo_engine.normalize(F.article(), "tarih", "https://u")
        self.assertTrue(any(s == "critical" for s, _ in seo_engine.issues(seo, "Aytaş Feneri", [seo["title"]])))

    def test_schema_validation_rejects_broken_output(self):
        bad = F.article()
        del bad["title"]
        with self.assertRaises(ArticleFormatError):
            validate_article_json(bad)
        bad = F.article()
        bad["body"][0] = {"type": "p", "text": "<b>html</b>"}
        with self.assertRaises(ArticleFormatError):
            validate_article_json(bad)
        bad = F.article()
        bad["body"][-5]["rows"] = [["tek"]]
        with self.assertRaises(ArticleFormatError):
            validate_article_json(bad)
        bad = F.article()
        bad["body"] = [{"type": "h2", "text": "x"}]
        with self.assertRaises(ArticleFormatError):
            validate_article_json(bad)
        validate_article_json(F.article())

    def test_review_schema_validation(self):
        with self.assertRaises(ArticleFormatError):
            validate_review({"scores": {"factual": 90}})
        r = validate_review({"scores": {k: 200 for k in ("factual", "scientific", "language", "naturalness", "originality", "structure")}})
        self.assertEqual(r["scores"]["factual"], 100.0)
        self.assertEqual(r["verdict"], "revise")

    def test_target_range_never_below_minimum(self):
        for sw in (500, 3000, 8000, 20000):
            lo, hi = target_range(sw, 700, 3200)
            self.assertGreaterEqual(lo, 700)
            self.assertGreater(hi, lo)


if __name__ == "__main__":
    unittest.main()
