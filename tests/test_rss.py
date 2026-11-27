import copy
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from src import html_builder as H, license_manager as L, publisher, rss_generator as R, seo_engine
from src.storage import Store
from tests import fixtures as F

CAT = {"slug": "tarihi-yapilar", "label": "Tarihi Yapılar", "description": "Saraylar, kaleler ve anıtlar."}
def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _touch(path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("x")


NOW = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
SITE = "https://kullanici.github.io/repo"


def rec(i=1, title=None):
    art = F.article()
    seo = seo_engine.normalize(art, CAT["slug"], SITE)
    if title:
        seo["title"] = title
    return {"guid": f"wpr-tarihi-yapilar-{i}-abc", "category": CAT["slug"], "category_label": CAT["label"], "title": seo["title"],
            "summary": art["summary"], "source_url": "https://tr.wikipedia.org/wiki/Ayta%C5%9F_Feneri",
            "pub": f"2026-11-2{i}T06:00:00Z", "date": f"2026-11-2{i}", "seo": seo, "image": F.image(),
            "rights": L.rights_text("Aytaş Feneri", 777001), "pageid": i}


def body():
    img = F.image()
    return H.build_body(F.article(), img, L.image_caption(img), L.wiki_attribution_text("Aytaş Feneri", 777001))


class RssTests(unittest.TestCase):
    def feed(self, recs=None):
        recs = recs or [rec(1), rec(2)]
        return R.build_feed(CAT, [(r, body()) for r in recs], NOW, SITE, F.settings())

    def test_feed_is_valid_rss2_with_required_item_fields(self):
        xml = self.feed()
        self.assertEqual(R.validate_feed(xml, expect_items=2), [])
        root = ET.fromstring(xml.encode("utf-8"))
        self.assertEqual(root.get("version"), "2.0")
        for it in root.find("channel").findall("item"):
            for tag in ("title", "link", "description", "pubDate", "guid", "category", "author"):
                self.assertTrue((it.findtext(tag) or "").strip(), tag)
            self.assertTrue(it.findtext("{%s}encoded" % R.NS["content"]).strip())

    def test_channel_self_link_points_to_category_rss(self):
        root = ET.fromstring(self.feed().encode("utf-8"))
        link = root.find("channel").find("{%s}link" % R.NS["atom"])
        self.assertEqual(link.get("href"), f"{SITE}/makale/tarihi-yapilar/rss.xml")
        self.assertEqual(root.find("channel").findtext("language"), "tr")

    def test_dates_rfc822_and_guid_unique(self):
        root = ET.fromstring(self.feed().encode("utf-8"))
        items = root.find("channel").findall("item")
        dts = [parsedate_to_datetime(i.findtext("pubDate")) for i in items]
        self.assertEqual(dts[0].tzinfo.utcoffset(None).total_seconds(), 0)
        self.assertEqual(len({i.findtext("guid") for i in items}), 2)
        self.assertEqual(items[0].find("guid").get("isPermaLink"), "false")

    def test_full_html_roundtrips_in_content_encoded(self):
        root = ET.fromstring(self.feed().encode("utf-8"))
        enc = root.find("channel").find("item").findtext("{%s}encoded" % R.NS["content"])
        self.assertEqual(enc, body())
        self.assertIn("Çığ" if False else "Kuzgun Adası", enc)

    def test_cdata_terminator_in_body_is_safe(self):
        art = F.article()
        art["body"][0]["text"] = "Dizi ]]> içeriyor ve XML'i bozmamalı."
        b = H.build_body(art, F.image(), "c", "a")
        xml = R.build_feed(CAT, [(rec(1), b)], NOW, SITE, F.settings())
        root = ET.fromstring(xml.encode("utf-8"))
        enc = root.find("channel").find("item").findtext("{%s}encoded" % R.NS["content"])
        self.assertIn("]]&gt;", enc)

    def test_xml_injection_in_titles_escaped(self):
        r = rec(1, title="Başlık </title><evil>x</evil> & \x00\x0b tehlike")
        xml = R.build_feed(CAT, [(r, body())], NOW, SITE, F.settings())
        self.assertEqual(R.validate_feed(xml), [])
        root = ET.fromstring(xml.encode("utf-8"))
        self.assertIsNone(root.find(".//evil"))
        self.assertIn("</title><evil>", root.find(".//item/title").text)

    def test_attribution_and_media_license_metadata_present(self):
        root = ET.fromstring(self.feed().encode("utf-8"))
        it = root.find("channel").find("item")
        self.assertEqual(it.find("source").text, "Vikipedi")
        self.assertIn("tr.wikipedia.org", it.find("source").get("url"))
        self.assertIn("CC BY-SA 4.0", it.findtext("{%s}rights" % R.NS["dc"]))
        lic = it.find("{%s}content" % R.NS["media"]).find("{%s}license" % R.NS["media"])
        self.assertEqual(lic.get("href"), "https://creativecommons.org/licenses/by-sa/4.0/")
        self.assertIn("CC BY-SA 4.0", root.find("channel").findtext("copyright"))

    def test_seo_fields_exposed(self):
        it = ET.fromstring(self.feed().encode("utf-8")).find("channel").find("item")
        ns = R.NS["wpr"]
        self.assertTrue(len(it.findtext("{%s}metaDescription" % ns)) <= 160)
        self.assertEqual(it.findtext("{%s}focusKeyword" % ns), "Aytaş Feneri")
        self.assertTrue(it.findtext("{%s}suggestedUrl" % ns).startswith(SITE))

    def test_validator_catches_problems(self):
        good = self.feed()
        self.assertTrue(R.validate_feed(good.replace("<rss version=\"2.0\"", "<rss version=\"1.0\"")))
        self.assertTrue(R.validate_feed(good.replace("</channel>", "")))
        self.assertTrue(R.validate_feed(good.replace("<guid isPermaLink=\"false\">wpr-tarihi-yapilar-2-abc", "<guid isPermaLink=\"false\">wpr-tarihi-yapilar-1-abc")))
        self.assertTrue(R.validate_feed(good.replace("+0000", "bozuk", 1)))      # lastBuildDate
        i = good.index("<pubDate>")
        self.assertTrue(R.validate_feed(good[:i] + good[i:].replace("+0000", "bozuk", 1)))   # pubDate
        self.assertTrue(R.validate_feed(good.replace("<![CDATA[", "<![CDATA[<div>", 1)))
        self.assertTrue(R.validate_feed("<rss><channel>"))

    def test_write_atomic_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a", "rss.xml")
            R.write_atomic(p, "x")
            self.assertEqual(_read(p), "x")
            self.assertEqual(os.listdir(os.path.dirname(p)), ["rss.xml"])


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.store = Store(self.root)
        self.cats = [CAT, {"slug": "mimari", "label": "Mimari", "description": "Mimari."}]
        self.s = F.settings()

    def tearDown(self):
        self.tmp.cleanup()

    def publish(self, arts):
        return publisher.publish_all(self.root, self.store, arts, self.cats, NOW, SITE, self.s, log=lambda *a: None)

    def test_writes_only_categories_with_items(self):
        r = rec(1)
        self.store.write_content(r["guid"], body())
        res = self.publish([r])
        self.assertEqual(res["written"], ["tarihi-yapilar"])
        self.assertEqual(res["skipped"], ["mimari"])
        self.assertFalse(os.path.exists(os.path.join(self.root, "public/makale/mimari/rss.xml")))
        self.assertEqual(res["problems"], [])

    def test_invalid_feed_never_overwrites_last_good(self):
        r = rec(1)
        self.store.write_content(r["guid"], body())
        self.publish([r])
        path = os.path.join(self.root, "public/makale/tarihi-yapilar/rss.xml")
        good = _read(path)
        self.store.write_content(r["guid"], "<div>bozuk</div>")
        res = self.publish([r])
        self.assertTrue(res["problems"])
        self.assertEqual(_read(path), good)

    def test_empty_run_does_not_wipe_existing_feed(self):
        r = rec(1)
        self.store.write_content(r["guid"], body())
        self.publish([r])
        path = os.path.join(self.root, "public/makale/tarihi-yapilar/rss.xml")
        good = _read(path)
        self.publish([])
        self.assertEqual(_read(path), good)

    def test_feed_item_limit_and_order(self):
        recs = []
        for i in range(1, 6):
            r = rec(i)
            r["guid"] = f"wpr-x-{i}-abc"
            self.store.write_content(r["guid"], body())
            recs.append(r)
        self.s["schedule"]["feed_items"] = 3
        publisher.publish_all(self.root, self.store, recs, self.cats, NOW, SITE, self.s, log=lambda *a: None)
        root = ET.parse(os.path.join(self.root, "public/makale/tarihi-yapilar/rss.xml")).getroot()
        guids = [i.findtext("guid") for i in root.find("channel").findall("item")]
        self.assertEqual(guids, ["wpr-x-5-abc", "wpr-x-4-abc", "wpr-x-3-abc"])

    def test_forbidden_files_detected(self):
        for rel in ("index.html", "sitemap.xml", "makale/index.html", "makale/bilinmeyen/rss.xml", "baska.txt"):
            p = os.path.join(self.root, "public", rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            _touch(p)
        probs = publisher.check_public_tree(os.path.join(self.root, "public"), {"tarihi-yapilar", "mimari"})
        self.assertEqual(len(probs), 5)
        os.makedirs(os.path.join(self.root, "public/makale/mimari"), exist_ok=True)
        _touch(os.path.join(self.root, "public/makale/mimari/rss.xml"))
        self.assertEqual(len(publisher.check_public_tree(os.path.join(self.root, "public"), {"tarihi-yapilar", "mimari"})), 5)


if __name__ == "__main__":
    unittest.main()
