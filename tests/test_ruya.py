import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from src import config, feed, ruya

NOW = datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)
_LISTING_ROW = '<a href="https://www.diyadinnet.com/ruyada-{id}-{slug}" title="{title}"><img src="https://www.diyadinnet.com/d/ruya/t/{id}.jpg">Rüya Tabiri{title}</a>'


def listing(rows):
    return "<html><body><nav><a href='/x'>Menü</a></nav>" + "".join(_LISTING_ROW.format(id=i, slug=s, title=t) for i, s, t in rows) + "</body></html>"


def article_page(i, head, noise=True):
    return f"""<html><head><title>{head} Ne Anlama Gelir? Neye İşaret? - Diyadinnet Rüya Tabirleri</title>
<meta name="description" content="{head} neye işaret ne anlamına geliyor? Bir kimsenin rüyasında görmesi anlamı nedir?">
<meta property="og:image" content="https://www.diyadinnet.com/d/ruya/{head.lower().replace(' ', '-')}-{i}.jpg">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="675">
<meta property="og:article:published_time" content="2026-12-{'10' if i % 2 else '09'}T15:38:00+03:00"></head><body>
<nav><a href="/">Ana Sayfa</a><a href="/Ruya-Tabirleri">Rüya Tabirleri</a></nav>
<h1>{head} Ne Anlama Gelir?</h1>
<h2>“{head} Ne Demek?” başlıklı rüya yorumunu inceliyorsunuz. Klasik kaynaklardan derlenen tabirler için <a href="https://www.diyadinnet.com/Ruya-Tabirleri">rüya tabirleri</a> sayfamıza göz atın.</h2>
<div class="meta"><span>Editör :</span> <a href="/editor/metin-karip-1/">Metin Karip</a></div>
<div><span>Yayınlanma :</span></div><div>13.06.2026 16:15</div><div>18 dakika okuma süresi</div>
<div>Güncelleme Tarihi: 13.06.2026 17:00</div>
<div>Yazdır Kopyala A- A+</div><div><a href="https://www.facebook.com/sharer/sharer.php?u=x">Facebook</a></div>
<figure><a href="https://www.diyadinnet.com/d/ruya/x.jpg"><img src="https://www.diyadinnet.com/d/ruya/x.jpg"></a></figure>
<div class="content">
<p><strong>{head}</strong>, kaynaklara göre rızka ve geçim imkânlarına işaret eder. İbn-i Sîrîn'e göre yeni bir <a href="https://www.diyadinnet.com/ruyada-6691-kutu-gormek">kutu</a> görmek evliliğe yorulur. Dedikodu ve sıkıntı ise ayrı bir tabirdir.</p>
<p><strong>{head} Dolu Olarak</strong></p>
<p>Dolu olarak görmek rızka, bolluğa ve aileye bırakılacak mirasa işaret eder. Tatlı ve hoş kokulu olması hayır ve berekete delalet eder.</p>
<p><strong>{head} Boş Olarak</strong></p>
<p>Boş olarak görmek, aileye fazla miras kalmayacağına işaret eder. Boş kap görmek kanaatkâr olmaya yorulur.</p>
<p><strong>Kaynak:</strong> DİYADİNNET RÜYA</p></div>
<p>Bu tabir faydalı oldu mu?</p><h2>İlgili Rüyalar</h2><h3><a href="/ruyada-1-x">Rüyada Başka Görmek</a></h3>
<script>var ad="reklam banner";</script><ins class="adsbygoogle">reklam banner alanı reklam banner alanı</ins>
</body></html>"""


HEADS_OLD = {11162: ("salca-kutusu-gormek", "Rüyada Salça Kutusu Görmek"), 11161: ("salcali-yemek-gormek", "Rüyada Salçalı Yemek Görmek"),
         11160: ("salca-satmak-gormek", "Rüyada Salça Satmak"), 11159: ("bozulmus-salca-gormek", "Rüyada Bozulmuş Salça Görmek"),
         11154: ("kirmit-gormek", "Rüyada Kirmit Toplamak, Topladığını Görmek"), 3990: ("celik-gormek", "Rüyada Çelik Görmek")}


def head_of(i):
    return (f"urun-{i}-gormek", f"Rüyada Ürün {i} Görmek")


HEADS = {**{i: head_of(i) for i in range(1, 400)}, **HEADS_OLD}


def make_site(page1, archive=None, broken=()):
    """page1: ana listedeki tabir numaraları; archive: {sayfa_no: [numaralar]}. Boş sayfa = arşivin sonu."""
    archive = archive or {}
    pages = {ruya.page_url(1): listing([(i, HEADS[i][0], HEADS[i][1]) for i in page1])}
    for n, ids in archive.items():
        pages[ruya.page_url(n)] = listing([(i, HEADS[i][0], HEADS[i][1]) for i in ids])
    for i in set(page1).union(*archive.values()) if archive else set(page1):
        if i not in broken:
            pages[f"https://www.diyadinnet.com/ruyada-{i}-{HEADS[i][0]}"] = article_page(i, HEADS[i][1])
    return pages


def run_with(pages, out, now=NOW):
    def fetch(url):
        if url not in pages:
            raise OSError("bağlantı hatası")
        return pages[url]
    return ruya.Ruya(out, "https://s.test", now=now, fetch=fetch, sleep=lambda s: None, state_path=str(Path(out) / "durum.txt")).run()


class ParseTests(unittest.TestCase):
    def test_listing_extracts_ids_titles_and_urls(self):
        items = ruya.parse_listing(make_site([11162, 3990])[ruya.page_url(1)])
        self.assertEqual([(i["id"], i["title"]) for i in items], [(11162, "Rüyada Salça Kutusu Görmek"), (3990, "Rüyada Çelik Görmek")])
        self.assertTrue(items[0]["url"].startswith("https://www.diyadinnet.com/ruyada-11162-"))

    def test_article_body_is_clean(self):
        art = ruya.parse_article(article_page(11162, "Rüyada Salça Kutusu Görmek"))
        kinds = [k for k, _ in art["blocks"]]
        text = " ".join(t for _, t in art["blocks"])
        self.assertEqual(kinds, ["p", "h2", "p", "h2", "p"])
        self.assertNotRegex(text, r"Kaynak|DİYADİNNET|Yazdır|Facebook|faydalı|İlgili|Metin Karip|reklam|banner|http|inceliyorsunuz|Menü")
        self.assertIn("kutu görmek evliliğe yorulur", text)       # bağlantı metni korunur, bağlantı silinir
        self.assertEqual(art["image"].startswith("https://"), True)
        self.assertEqual((art["image_w"], art["image_h"]), (1200, 675))
        self.assertEqual(art["published"].date().isoformat(), "2026-12-09")

    def test_metadata_lines_never_reach_the_article(self):
        art = ruya.parse_article(article_page(11162, "Rüyada Salça Kutusu Görmek"), "Rüyada Salça Kutusu Görmek")
        text = " | ".join(t for _, t in art["blocks"])
        self.assertNotRegex(text, r"Editör|Yayınlanma|okuma süresi|Güncelleme|\d{2}\.\d{2}\.\d{4}|Metin Karip|\d{2}:\d{2}")
        self.assertTrue(art["blocks"][0][1].startswith("Rüyada Salça Kutusu Görmek"))   # gövde tabir cümlesiyle başlar

    def test_metadata_between_paragraphs_is_removed_too(self):
        page = article_page(11162, "Rüyada Salça Kutusu Görmek").replace(
            "<p><strong>Rüyada Salça Kutusu Görmek Dolu Olarak</strong></p>",
            "<p>Yayınlanma : 13.06.2026 16:15 18 dakika okuma süresi</p><p><strong>Rüyada Salça Kutusu Görmek Dolu Olarak</strong></p>")
        art = ruya.parse_article(page, "Rüyada Salça Kutusu Görmek")
        self.assertNotRegex(" ".join(t for _, t in art["blocks"]), r"Yayınlanma|okuma süresi")

    def test_article_without_content_returns_none(self):
        self.assertIsNone(ruya.parse_article("<html><body><h1>Boş</h1><p>Kısa.</p></body></html>"))


class TitleTests(unittest.TestCase):
    def test_all_lengths_get_perfect_title_or_skip(self):
        for n in range(6, 70):
            head = ("Rüyada " + "x" * (n - 7)) if n > 7 else "Rüyada"
            t = ruya.build_title(head)
            if t is None:
                self.assertTrue(n > 60 or n < 12, f"uzunluk {n} için başlık kurulamadı")
                continue
            self.assertTrue(50 <= len(t) <= 60, (n, t))
            self.assertRegex(t, r"^[0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ]+$")
            self.assertTrue(t.startswith(head))

    def test_symbols_never_appear(self):
        t = ruya.build_title("Rüyada Kirmit Toplamak, Topladığını Görmek")
        self.assertIsNotNone(t)
        self.assertFalse(re.search(r"[*\"':;!?+\-_#.,]", t), t)
        self.assertTrue(50 <= len(t) <= 60)

    def test_desc_contains_keyphrase_and_has_good_length(self):
        art = ruya.parse_article(article_page(11162, "Rüyada Salça Kutusu Görmek"))
        d = ruya.build_desc("Rüyada Salça Kutusu Görmek", art["blocks"], art["page_desc"])
        self.assertIn("rüyada salça kutusu görmek", d.lower())
        self.assertLessEqual(len(d), config.META_MAX + 1)


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        self.path = Path(self.out, "makale", "ruyatabirleri", "rss.xml")
        self.state = Path(self.out, "durum.txt")
        self.cfg = [mock.patch.object(config, "RUYA_FEED_MAX", 6), mock.patch.object(config, "RUYA_PER_RUN", 3),
                    mock.patch.dict(config.RUYA_CATEGORY, {"feed_max": 6})]
        for c in self.cfg:
            c.start()

    def tearDown(self):
        for c in self.cfg:
            c.stop()
        self.tmp.cleanup()

    def guids(self):
        return [i["guid"] for i in feed.parse(self.path.read_text(encoding="utf-8"))]

    def test_first_run_fills_feed_newest_first_and_items_are_clean(self):
        added, total = run_with(make_site([20, 19, 18], {2: [17, 16, 15], 3: [14, 13, 12]}), self.out)
        self.assertEqual((added, total), (6, 6))
        feed.validate(self.path.read_text(encoding="utf-8"), "ruyatabirleri")
        self.assertEqual(self.guids(), ["ruya-20", "ruya-19", "ruya-18", "ruya-17", "ruya-16", "ruya-15"])
        for it in feed.parse(self.path.read_text(encoding="utf-8")):
            self.assertTrue(50 <= len(it["title"]) <= 60, it["title"])
            self.assertRegex(it["title"], r"^[0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ]+$")
            self.assertNotIn("<a ", it["html"])
            self.assertNotRegex(re.sub(r"<img [^>]*>", "", it["html"]), r"https?://|www\.")
            self.assertIn('class="separator"', it["html"])
            self.assertNotRegex(it["html"], r"Editör|Yayınlanma|okuma süresi|\d{2}\.\d{2}\.\d{4}|Metin Karip")
            self.assertIn("width:100%;max-width:1280px;height:auto", it["html"])
            self.assertTrue(it["title"].startswith(it["keywords"][0]))

    def test_each_run_adds_next_batch_on_top_and_drops_oldest(self):
        site = make_site([20, 19, 18], {2: [17, 16, 15], 3: [14, 13, 12], 4: [11, 10, 9]})
        run_with(site, self.out)
        added, total = run_with(site, self.out, now=datetime(2026, 12, 13, 14, tzinfo=timezone.utc))
        self.assertEqual((added, total), (3, 6))
        self.assertEqual(self.guids(), ["ruya-14", "ruya-13", "ruya-12", "ruya-20", "ruya-19", "ruya-18"])   # 17-15 en alttan düştü
        run_with(site, self.out, now=datetime(2026, 12, 13, 22, tzinfo=timezone.utc))
        self.assertEqual(self.guids(), ["ruya-11", "ruya-10", "ruya-9", "ruya-14", "ruya-13", "ruya-12"])

    def test_new_site_items_appear_on_top_of_archive_batch(self):
        site = make_site([20, 19, 18], {2: [17, 16, 15], 3: [14, 13, 12]})
        run_with(site, self.out)
        site2 = make_site([22, 21, 20, 19, 18], {2: [17, 16, 15], 3: [14, 13, 12]})
        run_with(site2, self.out)
        self.assertEqual(self.guids()[:3], ["ruya-22", "ruya-21", "ruya-14"])

    def test_state_file_records_published_and_skipped_and_cursor(self):
        site = make_site([20, 19, 18], {2: [17, 16, 15], 3: [14, 13, 12]}, broken=(19,))
        run_with(site, self.out)
        text = self.state.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("cursor="))
        ids = [int(x) for x in text.split()[1:]]
        self.assertIn(19, ids)                      # bozuk sayfa atlandı ama tekrar denenmesin
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("ruya-19", self.guids())

    def test_archive_end_restarts_cycle(self):
        site = make_site([20, 19, 18], {2: [17, 16, 15], 3: [14, 13, 12], 4: []})
        run_with(site, self.out)                    # 20..15 yayınlandı, imleç 4'te
        run_with(site, self.out)                    # 14,13,12 yayınlandı; arşiv sonu görüldü
        self.assertEqual(self.guids()[:3], ["ruya-14", "ruya-13", "ruya-12"])
        added, total = run_with(site, self.out)     # döngü baştan: 17,16,15 yeniden yayınlanır (akışta olmayanlar)
        self.assertEqual((added, total), (3, 6))
        self.assertEqual(len(set(self.guids())), 6)  # akışta tekrar eden öğe yok

    def test_unconsumed_tabirs_at_archive_end_are_published_before_cycle_restarts(self):
        site = make_site([20, 19], {2: [18, 17, 16], 3: [15, 14], 4: []})
        run_with(site, self.out)                    # 20 19 18 17 16 15 yayınlandı; 14 henüz yok
        self.assertNotIn("ruya-14", self.guids())
        run_with(site, self.out)                    # kalan 14 yayınlanmalı (döngü onu atlamamalı)
        self.assertEqual(self.guids()[0], "ruya-14")
        self.assertEqual(len(set(self.guids())), len(self.guids()))

    def test_transient_errors_do_not_reset_cycle(self):
        site = make_site([20, 19, 18], {2: [17, 16, 15]})
        run_with(site, self.out)
        before = self.state.read_text(encoding="utf-8")
        run_with(site, self.out)                    # sayfa 3 okunamıyor (OSError): imleç sıfırlanmaz, hiçbir şey yeniden yayınlanmaz
        self.assertEqual(self.guids(), ["ruya-20", "ruya-19", "ruya-18", "ruya-17", "ruya-16", "ruya-15"])
        self.assertEqual(self.state.read_text(encoding="utf-8").split("\n")[0][:7], "cursor=")
        self.assertEqual(sorted(before.split()[1:]), sorted(self.state.read_text(encoding="utf-8").split()[1:]))

    def test_state_roundtrip(self):
        r = ruya.Ruya(self.out, "https://s.test", fetch=lambda u: "", sleep=lambda s: None, state_path=str(self.state))
        st = r.load_state()
        self.assertEqual((st["cursor"], st["order"]), (2, []))
        for i in range(60):
            r._mark(st, 100 + i)
        st["cursor"] = 9
        r.save_state(st)
        again = r.load_state()
        self.assertEqual((again["cursor"], again["order"]), (9, list(range(100, 160))))

    def test_workflow_runs_three_times_a_day(self):
        wf = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ruya.yml"
        if wf.exists():
            text = wf.read_text(encoding="utf-8")
            self.assertRegex(text, r'cron:\s*"\d+ \d+,\d+,\d+ \* \* \*"')
            self.assertIn("data/ruya-durum.txt", text)


if __name__ == "__main__":
    unittest.main()
