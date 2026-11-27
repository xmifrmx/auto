import unittest
from src import license_manager as L
from src import image_engine as IE
from tests import fixtures as F


class LicenseTests(unittest.TestCase):
    def test_allowed_licenses(self):
        for short in ["CC BY-SA 4.0", "CC BY 2.0", "CC BY-SA 3.0", "CC0", "Public domain", "PD-old-100", "CC BY 4.0"]:
            with self.subTest(short):
                self.assertTrue(L.classify_image_license(F.ext(short=short))["ok"], short)

    def test_denied_licenses(self):
        for short in ["CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0", "Fair use", "All rights reserved", "GFDL",
                      "", "Bilinmeyen lisans", "Copyrighted free use"]:
            with self.subTest(short):
                self.assertFalse(L.classify_image_license(F.ext(short=short))["ok"], short)

    def test_restrictions_and_nonfree_rejected(self):
        self.assertFalse(L.classify_image_license(F.ext(Restrictions="trademarked"))["ok"])
        self.assertFalse(L.classify_image_license(F.ext(NonFree="true"))["ok"])

    def test_cc_by_requires_author_and_license_url(self):
        e = F.ext(artist="")
        e["Credit"] = {"value": ""}
        self.assertFalse(L.classify_image_license(e)["ok"])
        self.assertFalse(L.classify_image_license(F.ext(url=""))["ok"])
        self.assertTrue(L.classify_image_license(F.ext(short="Public domain", url="", artist=""))["ok"])

    def test_html_stripped_from_artist(self):
        e = F.ext(artist='<a href="//x">Ayşe <b>Kaya</b></a>')
        self.assertEqual(L.classify_image_license(e)["author"], "Ayşe Kaya")

    def test_attribution_texts_contain_no_urls_but_mention_license(self):
        t = L.wiki_attribution_text("Aytaş Feneri", 12)
        self.assertNotIn("http", t)
        self.assertIn("CC BY-SA 4.0", t)
        self.assertIn("Vikipedi", t)
        self.assertNotIn("http", L.image_caption(F.image()))

    def test_rights_text_has_license_url_for_metadata(self):
        self.assertIn("https://creativecommons.org/licenses/by-sa/4.0/", L.rights_text("X", 5))

    def test_image_evaluate_rejects_small_svg_ok_and_bad_mime(self):
        info = {"mime": "image/jpeg", "width": 400, "height": 300, "url": "https://u/x.jpg", "extmetadata": F.ext()}
        self.assertIsNone(IE.evaluate("File:x.jpg", info, 800)[0])
        info["width"] = 2000
        self.assertIsNotNone(IE.evaluate("File:x.jpg", info, 800)[0])
        info["mime"] = "audio/ogg"
        self.assertIsNone(IE.evaluate("File:x.ogg", info, 800)[0])
        svg = {"mime": "image/svg+xml", "width": 100, "url": "https://u/x.svg", "thumburl": "https://u/x.svg.png",
               "thumbwidth": 1200, "extmetadata": F.ext()}
        self.assertIsNotNone(IE.evaluate("File:x.svg", svg, 800)[0])

    def test_image_evaluate_rejects_bad_license(self):
        info = {"mime": "image/jpeg", "width": 2000, "url": "https://u/x.jpg", "extmetadata": F.ext(short="CC BY-NC 4.0")}
        rec, why = IE.evaluate("File:x.jpg", info, 800)
        self.assertIsNone(rec)
        self.assertIn("lisans", why)

    def test_image_engine_picks_licensed_primary_and_checks_url(self):
        eng = IE.ImageEngine(F.FakeWiki(), F.FakeHttp(), F.settings())
        rec, rej = eng.find(F.dossier())
        self.assertEqual(rec["file_title"], "File:Aytas Feneri.jpg")
        self.assertTrue(rec["url_checked"])

    def test_image_engine_returns_none_when_url_unreachable(self):
        class Dead(F.FakeHttp):
            def head_ok(self, url):
                return {"ok": False, "status": 404, "content_type": ""}
        eng = IE.ImageEngine(F.FakeWiki(), Dead(), F.settings())
        rec, rej = eng.find(F.dossier())
        self.assertIsNone(rec)
        self.assertTrue(any("404" in r for r in rej))

    def test_source_record_has_required_fields(self):
        rec = L.source_record(page=F.page(), dossier=F.dossier(), verification=F.verification(),
                              notes={"editorial_changes": "x"}, access_iso="2026-11-26T00:00:00Z",
                              creation={"created": "c", "created_by": "u"}, rights=F.FakeWiki().rights(), image=F.image())
        w = rec["wikipedia"]
        for k in ("title", "pageid", "url", "revid", "accessed", "license", "license_url"):
            self.assertTrue(w[k], k)
        self.assertTrue(rec["independent_sources"])
        self.assertEqual(rec["derivative_license"], "CC BY-SA 4.0")


if __name__ == "__main__":
    unittest.main()
