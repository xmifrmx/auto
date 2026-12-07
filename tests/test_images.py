"""Görsel seçme, yerleştirme ve RSS'e yazma testleri (çevrimdışı)."""
import unittest
from datetime import datetime, timezone

from src import article, config, feed, wiki


def _page(name, w=2400, h=1600, mime="image/jpeg", lic="CC BY-SA 4.0", nonfree=""):
    meta = {"LicenseShortName": {"value": lic}, "Artist": {"value": '<a href="x">Ali <b>Veli</b></a>'},
            "ImageDescription": {"value": "<p>Güzel   bir   manzara</p>"}}
    if nonfree:
        meta["NonFree"] = {"value": nonfree}
    return {"title": "Dosya:" + name.replace("_", " "),
            "imageinfo": [{"url": "https://upload.wikimedia.org/o/" + name,
                           "thumburl": "https://upload.wikimedia.org/t/1920px-" + name,
                           "thumbwidth": 1920, "thumbheight": int(1920 * h / w), "width": w, "height": h,
                           "mime": mime, "descriptionurl": "https://commons.wikimedia.org/wiki/File:" + name,
                           "extmetadata": meta}]}


class PickImages(unittest.TestCase):
    def test_filters_and_order(self):
        order = ["B_buyuk.jpg", "kucuk.jpg", "harita.svg", "fair.jpg", "nonfree.png", "uzun.jpg", "A_son.png"]
        pages = [_page("A_son.png", mime="image/png"), _page("B_buyuk.jpg"), _page("kucuk.jpg", 300, 200),
                 _page("harita.svg", mime="image/svg+xml"), _page("fair.jpg", lic="Fair use"),
                 _page("nonfree.png", mime="image/png", nonfree="true"), _page("uzun.jpg", 4000, 500)]
        got = wiki.pick_images(order, pages)
        self.assertEqual([g["page"].rsplit(":", 1)[1] for g in got], ["B_buyuk.jpg", "A_son.png"])
        self.assertEqual(got[0]["artist"], "Ali Veli")
        self.assertEqual(got[0]["desc"], "Güzel bir manzara")
        self.assertEqual(got[0]["width"], 1920)

    def test_limit(self):
        names = [f"r{i}.jpg" for i in range(12)]
        self.assertEqual(len(wiki.pick_images(names, [_page(n) for n in names])), wiki.IMG_MAX)

    def test_fetch_images_end_to_end(self):
        calls = []

        def fake(params):
            calls.append(params["action"])
            if params["action"] == "parse":
                return {"parse": {"images": ["Foto_1.jpg", "Bayrak_of_x.png", "Foto_2.jpg", "Foto_2.jpg", "x.svg"]}}
            self.assertNotIn("Bayrak", params["titles"])
            return {"query": {"pages": [_page("Foto_1.jpg"), _page("Foto_2.jpg")]}}
        orig, wiki._api = wiki._api, fake
        try:
            got = wiki.fetch_images(1)
        finally:
            wiki._api = orig
        self.assertEqual(len(got), 2)
        self.assertEqual(calls, ["parse", "query"])


class Placement(unittest.TestCase):
    BLOCKS = [["p", "Giriş."]] + [x for i in range(4) for x in (["h2", f"B{i}"], ["p", f"p{i}a."], ["p", f"p{i}b."])]
    IMG = lambda self, n: {"url": f"https://upload.wikimedia.org/{n}.jpg", "width": 1920, "height": 1080,
                           "page": f"https://commons.wikimedia.org/wiki/File:{n}.jpg", "artist": "A", "license": "CC0",
                           "desc": "Açıklama <b>"}

    def test_centered_escaped_and_first_after_intro(self):
        html = article.to_html(self.BLOCKS, {"title": "T", "url": "https://tr.wikipedia.org/x"}, True,
                               [self.IMG(i) for i in range(3)])
        self.assertEqual(html.count("<img "), 3)
        self.assertIn("text-align:center", html)
        self.assertIn("margin:0 auto", html)
        self.assertIn("Açıklama &lt;b&gt;", html)
        self.assertLess(html.index("Giriş."), html.index("<img "))
        self.assertLess(html.index("<img "), html.index("<h2>B0</h2>"))  # ilk görsel girişin hemen sonrası
        self.assertNotIn("<b>", html.replace("&lt;b&gt;", ""))

    def test_no_images_unchanged(self):
        s = {"title": "T", "url": "https://tr.wikipedia.org/x"}
        self.assertEqual(article.to_html(self.BLOCKS, s, True), article.to_html(self.BLOCKS, s, True, []))
        self.assertNotIn("<img", article.to_html(self.BLOCKS, s, True))

    def test_more_images_than_paragraphs(self):
        html = article.to_html([["p", "Tek."]], {"title": "T", "url": "https://x.org"}, True,
                               [self.IMG(i) for i in range(5)])
        self.assertEqual(html.count("<img "), 1)

    def test_feed_roundtrip(self):
        cat = config.CATEGORIES[0]
        html = article.to_html(self.BLOCKS, {"title": "T", "url": "https://tr.wikipedia.org/x"}, True,
                               [self.IMG(i) for i in range(3)])
        now = datetime(2026, 12, 7, tzinfo=timezone.utc)
        item = {"title": "T", "link": "https://tr.wikipedia.org/x", "desc": "d", "html": html, "pub": now,
                "guid": "wpr-1-1", "keywords": ["a"]}
        xml = feed.render(cat, [item], "https://auto.mifrm.workers.dev", now)
        feed.validate(xml, cat["slug"])
        back = feed.parse(xml)
        self.assertEqual(back[0]["html"].count("<img "), 3)


if __name__ == "__main__":
    unittest.main()
