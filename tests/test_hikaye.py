import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src import config, feed, hikaye, http

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
STRICT = re.compile(r"[0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ]+")


def text(pid, words=2600):
    para = f"Osmanlı ordusu {pid} numaralı seferde uzun bir yol boyunca ilerledi ve kaleyi kuşattı.\n"
    return ("== Giriş ==\n" + para * (words // 12) +
            "== Sonuç ==\nKısa satır\n== Kaynakça ==\nBu satır akışa girmemeli.\n=== Alt ===\nBu da girmemeli.\n")


class FakeWiki:
    def __init__(self, ids, words=2600):
        self.ids, self.words = list(ids), words

    def __call__(self, p):
        if "srsearch" in p:
            # her sorgu ve tema aynı havuzu görür; çizgi roman teması metin süzgecine takılır
            off = p["sroffset"]
            hits = [{"pageid": i, "title": f"Deneme {i} Savaşı", "wordcount": 5000} for i in self.ids[off:off + 50]]
            return {"query": {"search": hits}, **({"continue": {}} if off + 50 < len(self.ids) else {})}
        i = p["pageids"]
        return {"query": {"pages": [{"pageid": i, "title": f"Deneme {i} Savaşı", "extract": text(i, self.words),
                                     "fullurl": f"https://tr.wikipedia.org/wiki/{i}"}]}}


class TestTitle(unittest.TestCase):
    def test_every_length_gets_valid_title(self):
        for n in range(1, 61):
            title = hikaye.build_title("a" * n, n)
            self.assertIsNotNone(title, n)
            self.assertTrue(50 <= len(title) <= 60, (n, len(title)))
        self.assertIsNone(hikaye.build_title("a" * 61))

    def test_symbols_removed(self):
        t = hikaye.clean_title("I. Kosova'nın ?!;:\"*/)(+-&_₺#@ Muharebesi (1389) Kādī")
        self.assertTrue(STRICT.fullmatch(t), t)
        self.assertIn("Kosovanın", t)
        self.assertIn("Kadi", t)


class TestFilter(unittest.TestCase):
    def test_real_world_junk_rejected(self):
        junk = [
            ("Adnan Oktar", "Adnan Oktar (d. 2 Şubat 1956), Türk yazar ve iş adamı."),
            ("Beren Saat", "Beren Saat (d. 26 Şubat 1984), Türk oyuncudur."),
            ("Ergin Ataman", "Ergin Ataman (d. 7 Ocak 1966), Türk basketbol antrenörü."),
            ("Belgin Doruk", "Belgin Doruk (1936 - 1995), Türk sinema oyuncusu."),
            ("Deli Yürek", "Deli Yürek, Türk televizyon dizisidir."),
            ("Kastamonu", "Kastamonu, Türkiye'nin bir ilidir. Osmanlı döneminde sancaktı."),
            ("Hatay", "Hatay, Türkiye'nin güneyinde bir ildir."),
            ("Aşk", "Aşk, bir kimseye duyulan derin sevgidir. Türk Dil Kurumu tanımlar."),
            ("Koşma", "Koşma, Türk halk edebiyatında bir nazım biçimidir."),
            ("Nasreddin Hoca bibliyografyası", "Nasreddin Hoca üzerine Türk eserleri."),
            ("Rus İmparatorluğu", "Rus İmparatorluğu, 1721 yılında kurulmuştur. Osmanlı ile savaştı."),
            ("Bizans İmparatorluğu", "Bizans İmparatorluğu, 395 yılında kuruldu ve 1453 yılında Osmanlı tarafından yıkıldı."),
            ("Maraton Muharebesi", "Maraton Muharebesi, MÖ 490 yılında Atinalılar ile Persler arasında yapıldı."),
            ("İkinci Dağlık Karabağ Savaşı", "2020 yılında Azerbaycan ile Ermenistan arasında yaşandı. Türk desteği."),
        ]
        for name, lead in junk:
            for theme, _ in hikaye.THEMES:
                self.assertFalse(hikaye.relevant(theme, name, lead), (name, theme))

    def test_dates_survive_foreign_script_cleanup(self):
        line = hikaye.clean_line("I. Bayezid (Osmanlıca: بايزيد; 1360 - 1403), Osmanlı padişahıdır.")
        self.assertEqual(line, "I. Bayezid (1360 - 1403), Osmanlı padişahıdır.")
        self.assertTrue(hikaye.relevant("kahramanlık", "I. Bayezid", line))
        self.assertFalse(hikaye.relevant("savaş", "Seferihisar", "Seferihisar, İzmir ilinin ilçesidir. Türk yerleşimi 2000 yılında büyüdü."))

    def test_history_accepted(self):
        good = [
            ("Malazgirt Meydan Muharebesi", "26 Ağustos 1071 tarihinde Büyük Selçuklu ile Bizans arasında yapılan savaştır."),
            ("I. Bayezid", "I. Bayezid (1360 - 8 Mart 1403), dördüncü Osmanlı padişahıdır."),
            ("Anadolu Selçuklu Devleti", "Anadolu'da 1077 yılında kurulan Türk devletidir."),
            ("Ergenekon Destanı", "Ergenekon, Türk mitolojisinde yer alan bir destandır."),
            ("Bizans Selçuklu savaşları", "Bizans ile Selçuklu Türkleri arasında 1048 yılında başlayan savaşlardır."),
            ("Osmanlı donanması", "Osmanlı İmparatorluğunun deniz gücüdür."),
            ("Kadınlar saltanatı", "Osmanlı tarihinde kadınların yönetimde etkili olduğu dönemdir."),
            ("Karamanoğulları Beyliği", "Anadolu'da kurulmuş bir Türk beyliğidir."),
        ]
        for name, lead in good:
            self.assertTrue(hikaye.relevant("tarih", name, lead), name)
        self.assertTrue(hikaye.relevant("çizgi roman", "Karaoğlan", "Karaoğlan, bir Türk çizgi roman kahramanıdır."))


class TestFeed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def job(self, api, now=NOW):
        return hikaye.Hikaye(self.dir / "out", "https://ornek.com", now=now, api=api, images=lambda i: [],
                             sleep=lambda s: None, state_path=self.dir / "durum.txt")

    def items(self):
        return feed.parse((self.dir / "out/makale/hikayeler/rss.xml").read_text(encoding="utf-8"))

    def test_fill_then_rotate(self):
        api = FakeWiki(range(1, 81))
        self.assertEqual(self.job(api).run(), (50, 50))
        first = self.items()
        self.assertEqual(self.job(api, NOW + timedelta(hours=12)).run(), (3, 50))
        second = self.items()
        self.assertEqual([i["guid"] for i in second[3:]], [i["guid"] for i in first[:47]])
        self.assertEqual(len({i["guid"] for i in second}), 50)
        for i in second:
            self.assertTrue(STRICT.fullmatch(i["title"]) and 50 <= len(i["title"]) <= 60, i["title"])
            self.assertTrue(120 <= len(i["desc"]) <= 155, len(i["desc"]))
            self.assertNotIn("girmemeli", i["html"])
            self.assertIn("Kısa satır", i["html"])
        cats = ET.parse(self.dir / "out/makale/hikayeler/rss.xml").findall("./channel/item/category")
        self.assertEqual({c.text for c in cats}, {"Hikayeler"})

    def test_short_articles_rejected(self):
        self.assertEqual(self.job(FakeWiki(range(1, 10), words=2000)).run(), (0, 0))

    def test_cycle_restarts_when_pool_exhausted(self):
        api = FakeWiki(range(1, 57))
        self.job(api).run()
        self.job(api, NOW + timedelta(hours=12)).run()
        self.job(api, NOW + timedelta(hours=24)).run()
        self.assertEqual(self.job(api, NOW + timedelta(hours=36)).run(), (3, 50))
        self.assertEqual(len({i["guid"] for i in self.items()}), 50)

    def test_network_error_keeps_feed(self):
        self.job(FakeWiki(range(1, 81))).run()
        before = (self.dir / "out/makale/hikayeler/rss.xml").read_text(encoding="utf-8")

        def down(p):
            raise http.HttpError(-1, "ağ yok")

        self.assertEqual(self.job(down).run(), (0, 50))
        self.assertEqual((self.dir / "out/makale/hikayeler/rss.xml").read_text(encoding="utf-8"), before)

    def test_junk_already_in_feed_is_removed(self):
        self.job(FakeWiki(range(1, 81))).run()
        path = self.dir / "out/makale/hikayeler/rss.xml"
        items = self.items()
        items[0].update(keywords=["Beren Saat"], html="<p>Beren Saat (d. 1984), Türk oyuncudur.</p>")
        path.write_text(feed.render(config.HIKAYE_CATEGORY, items, "https://ornek.com", NOW), encoding="utf-8")
        bad = items[0]["guid"]
        self.assertEqual(self.job(FakeWiki(range(1, 81)), NOW + timedelta(hours=12)).run(), (3, 50))
        self.assertNotIn(bad, {i["guid"] for i in self.items()})

    def test_corrupt_feed_not_overwritten(self):
        p = self.dir / "out/makale/hikayeler/rss.xml"
        p.parent.mkdir(parents=True)
        p.write_text("<rss", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.job(FakeWiki(range(1, 5))).run()


if __name__ == "__main__":
    unittest.main()
