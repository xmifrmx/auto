import copy
import unittest
from src import duplicate_checker as D
from src.html_builder import blocks_to_text
from tests import fixtures as F


def record(cat="tarihi-yapilar", pageid=4242, title="Aytaş Feneri", url="https://tr.wikipedia.org/wiki/Ayta%C5%9F_Feneri",
           art=None, article_title=None):
    art = art or F.article()
    text = blocks_to_text(art["body"], headings=False)
    return {"guid": "g1", "category": cat, "pageid": pageid, "title": article_title or art["title"], "source_title": title,
            "source_url": url, "fingerprint": D.fingerprint(text, title, article_title or art["title"])}


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.s = F.settings()

    def test_topic_duplicate_by_pageid_url_and_normalized_name(self):
        chk = D.DuplicateChecker([record()], self.s)
        self.assertTrue(chk.check_topic(pageid=4242, url="x", title="Başka"))
        self.assertTrue(chk.check_topic(pageid=1, url="https://tr.wikipedia.org/wiki/Ayta%C5%9F_Feneri", title="Başka"))
        self.assertTrue(chk.check_topic(pageid=1, url="y", title="AYTAŞ FENERİ (yapı)"))
        self.assertTrue(chk.check_topic(pageid=1, url="y", title="Aytas feneri"))
        self.assertFalse(chk.check_topic(pageid=1, url="y", title="Tamamen farklı konu"))

    def test_duplicate_detected_across_categories(self):
        chk = D.DuplicateChecker([record(cat="mimari")], self.s)
        self.assertTrue(chk.check_topic(pageid=4242, url="z", title="z"))
        self.assertIn("'mimari'", chk.check_topic(pageid=4242, url="z", title="z")[0])

    def test_same_content_with_minor_title_change_is_duplicate(self):
        chk = D.DuplicateChecker([record()], self.s)
        art = F.article()
        res = chk.check_article(text=blocks_to_text(art["body"], headings=False), topic_title="Başka Ad",
                                article_title="Aytaş Feneri: Kuzgun Adası'nın Ucunda Bir Asırdan Uzun Süredir Yanan Işık!")
        self.assertTrue(res["duplicate"])
        self.assertGreaterEqual(res["scores"]["content"], 0.35)

    def test_slightly_edited_article_still_caught(self):
        chk = D.DuplicateChecker([record()], self.s)
        art = F.article()
        art["body"][0]["text"] = "Yeni bir giriş cümlesi tamamen farklı sözcüklerle yazıldı ve başka bir şey anlatıyor."
        res = chk.check_article(text=blocks_to_text(art["body"], headings=False), topic_title="Aytaş Feneri (yapı)",
                                article_title="Başka bir başlık")
        self.assertTrue(res["duplicate"])

    def test_different_topic_is_not_duplicate(self):
        chk = D.DuplicateChecker([record()], self.s)
        other = ("Kuyruklu yıldızlar buzlu çekirdekleri ve uzun yörüngeleriyle bilinir. Güneş'e yaklaştıklarında çekirdekten "
                 "gaz ve toz salınır, parlak bir koma oluşur. Halley Kuyruklu Yıldızı yaklaşık yetmiş altı yılda bir görünür. "
                 "Gökbilimciler bu cisimlerin Güneş Sistemi'nin ilk dönemlerinden kalan malzemeyi taşıdığını düşünür. ") * 6
        res = chk.check_article(text=other, topic_title="Kuyruklu yıldız", article_title="Buzdan Yapılmış Gökyüzü Gezginleri")
        self.assertFalse(res["duplicate"], res["reasons"])

    def test_empty_history_never_duplicates(self):
        res = D.DuplicateChecker([], self.s).check_article(text="Bir iki üç dört beş altı yedi.", topic_title="a", article_title="b")
        self.assertFalse(res["duplicate"])

    def test_fingerprint_is_compact_and_json_safe(self):
        import json
        fp = D.fingerprint("kelime " * 500, "T", "T2")
        self.assertEqual(len(fp["minhash"]), 64)
        self.assertLessEqual(len(fp["terms"]), 80)
        json.dumps(fp)


if __name__ == "__main__":
    unittest.main()
