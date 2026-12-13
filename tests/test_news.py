"""Haber akışı testleri: ağ ve gerçek API kullanılmaz."""
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src import article, config, feed, news

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)

SRC_TEXT = ("Ankara Büyükşehir Belediyesi, kentin kuzeyinde yapımı süren raylı sistem hattının ilk etabını 2027 yılında "
            "hizmete açacağını duyurdu. Belediye yetkilileri, hattın 14 istasyondan oluşacağını ve günde yaklaşık 120 bin "
            "yolcu taşımasının hedeflendiğini söyledi. Proje kapsamında 9 kilometrelik tünel çalışmasının büyük bölümü "
            "tamamlandı. Yetkililer, kalan işlerin kış aylarında hız kazanacağını belirtti. Hattın maliyeti ise 36 milyar "
            "lira olarak açıklandı. Muhalefet temsilcileri ihalenin şeffaflığı konusunda sorular yöneltti. Belediye ise "
            "tüm süreçlerin kamuya açık yürütüldüğünü savundu. Çalışmaların denetimi için bağımsız bir mühendislik "
            "firmasıyla sözleşme yapıldığı da bildirildi.")

GOOD = """BAŞLIK: Ankara raylı sistem hattı 2027de yolcu taşımaya başlıyor
BAŞLIK: Ankara raylı sistem hattının ilk etabı 2027 yılında açılacak
BAŞLIK: Ankara raylı sistem projesinde ilk etap 2027 yılında hizmette
AÇIKLAMA: Ankara raylı sistem hattının ilk etabı 2027 yılında açılıyor; 14 istasyonlu hat günde yaklaşık 120 bin yolcuyu taşımayı hedefliyor.
ANAHTAR KELİME: Ankara raylı sistem, raylı sistem hattı, ilk etap
METİN:
Ankara raylı sistem projesinde ilk etabın açılış tarihi belli oldu. Büyükşehir Belediyesi, kentin kuzeyindeki hattın 2027 yılında yolcu almaya başlayacağını duyurdu. Hat toplam 14 istasyondan oluşacak ve belediyenin hesabına göre her gün yaklaşık 120 bin kişiyi taşıyacak.

## Ankara raylı sistem hattında hedef 120 bin yolcu
Açıklamayı yapan yetkililer, günlük yolcu kapasitesini projenin en önemli ölçütü olarak sundu. Hatta ilişkin planlar yıllardır masadaydı, ancak takvim ilk kez bu kadar net bir biçimde paylaşıldı. Şantiyede çalışan ekipler, tünel kazısında epeyce yol aldıklarını anlattı.

Toplam 9 kilometrelik tünel bölümünün büyük kısmı bitti. Geriye kalan kazı ve kaplama işleri kış aylarında hız kazanacak. Belediye kaynakları, hava koşullarının çalışmayı aksatmaması için vardiya sayısını artırmayı planladığını aktardı. Mühendisler yeraltı çalışmasının mevsimden fazla etkilenmediğini vurguluyor.

Hattın ilk etabı açıldığında kentin kuzeyinde yaşayanlar şehir merkezine çok daha kısa sürede ulaşabilecek. Belediye, istasyonların çevresinde otobüs ve minibüs bağlantılarının yeniden düzenleneceğini de ekledi. Bu düzenleme için ulaşım planlamacıları ayrı bir çalışma yürütüyor.

## Maliyet ve ihale tartışması
Projenin bedeli 36 milyar lira olarak açıklandı. Rakam, kamuoyunda hemen tartışma konusu oldu. Muhalefet temsilcileri, ihale sürecinin ne kadar açık yürütüldüğünü sorgulayan sorular yöneltti ve belgelerin paylaşılmasını istedi.

Belediye yönetimi ise bu eleştirilere yanıt verdi. Yetkililere göre bütün aşamalar kamuya açık biçimde ilerledi ve sözleşmeler herkesin incelemesine açık. Taraflar arasındaki görüş ayrılığının önümüzdeki haftalarda meclis gündeminde de yer alması bekleniyor.

Eleştirilerin bir bölümü rakamın hangi kalemlerden oluştuğuna odaklanıyor. Belediye cephesi ise ayrıntılı dökümün yatırım programında bulunduğunu söylüyor. Vatandaşlar açısından asıl soru, hattın söz verilen tarihte hizmete girip girmeyeceği.

## Çalışmaların denetimi nasıl yapılacak
Şantiyeyi bağımsız bir mühendislik firması izleyecek. Bu iş için belediye ile firma arasında sözleşme imzalandı. Firma, ilerleme raporlarını düzenli aralıklarla belediyeye iletecek ve sonuçlar kamuoyuyla paylaşılacak.

Denetim düzeninin ihale tartışmasını yatıştırıp yatıştırmayacağı belirsiz. Muhalefet, bağımsız firmanın seçiminin de şeffaf yapılıp yapılmadığını soruyor. Belediye yetkilileri bu konuda ayrı bir açıklama yapacaklarını bildirdi.

Takvim açısından bakıldığında kritik eşik kış ayları olacak. Kazının hızı ve hava şartları, 2027 hedefinin tutup tutmayacağını belirleyecek. Ekipler, tünelin kalan kısmında gece gündüz çalışmayı sürdürecek.

Kentliler cephesinde beklenti yüksek. Kuzey mahallelerinde oturanlar, günlük yolculuklarının uzunluğundan uzun süredir yakınıyor. Esnaf ise istasyon çevrelerinde canlanma umuyor. Belediye, açılıştan önce bilgilendirme toplantıları yapmayı düşündüğünü de dile getirdi. Bu toplantılarda güzergâh, sefer sıklığı ve bilet fiyatları konuşulacak. Duyuruların ayrıntıları önümüzdeki aylarda netleşecek.

Başka bir tartışma başlığı da çalışma düzeni. Sendika temsilcileri, vardiya artışının işçilerin dinlenme sürelerini kısaltmaması gerektiğini hatırlattı. Belediye ise iş güvenliği önlemlerinin sıkı tutulduğunu söyledi. Şantiyede düzenli kontroller yapılıyor ve çalışanlara ek eğitim veriliyor. Yetkililer, kazasız bir takvimin hedeflerinin başında geldiğini belirtti.
"""


class ParseSourceTests(unittest.TestCase):
    RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>Maç sonucu</title><link>https://www.birgun.net/haber/mac-1?utm=x</link><description>&lt;p&gt;Özet&amp;nbsp;metin&lt;/p&gt;</description>
<pubDate>Fri, 11 Dec 2026 12:00:00 +0300</pubDate><category>Spor</category><media:content url="https://cdn.x/a.jpg" type="image/jpeg"/></item>
<item><title></title><link>https://www.birgun.net/haber/bos</link></item></channel></rss>"""

    def test_parse(self):
        items = news.parse_source(self.RSS.encode(), "https://www.birgun.net/rss/home")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["tags"], ["Spor"])
        self.assertEqual(items[0]["image"], "https://cdn.x/a.jpg")
        self.assertIn("Özet", items[0]["desc"])
        self.assertEqual(news.classify(items[0]), "spor")

    def test_bad_entity_tolerated(self):
        bad = self.RSS.replace("<description>", "<description>&eacute;&nbsp;").encode()
        self.assertEqual(len(news.parse_source(bad, "https://x.com/rss")), 1)

    def test_index_page_discovers_feeds(self):
        page = b'<html><a href="/rss/home">a</a><a href="/rss/spor">b</a><a href="/haber/x">c</a></html>'
        self.assertIsNone(news.parse_source(page, "https://www.birgun.net/rss"))
        self.assertEqual(news.discover_feeds(page, "https://www.birgun.net/rss"),
                         ["https://www.birgun.net/rss/home", "https://www.birgun.net/rss/spor"])

    def test_classify_default_and_keywords(self):
        base = {"tags": [], "desc": "", "link": "https://www.birgun.net/haber/x-1"}
        self.assertEqual(news.classify({**base, "title": "Bakanlıktan yeni açıklama"}), "gundem")
        self.assertEqual(news.classify({**base, "title": "Süper Lig maçında gol yağmuru"}), "spor")
        self.assertEqual(news.classify({**base, "title": "Yeni yapay zekâ modeli tanıtıldı", "desc": "OpenAI yazılım"}), "teknoloji")
        self.assertEqual(news.classify({**base, "tags": ["Bilim-Teknoloji"], "title": "x"}), "teknoloji")
        self.assertTrue(news.skip_item({**base, "link": "https://www.birgun.net/yazi/abc-1"}))


class PageTests(unittest.TestCase):
    PAGE = """<html><head><meta property="og:image" content="https://cdn.x/big.jpg"><meta property="og:image:width" content="1200">
<meta property="og:image:height" content="675"><script type="application/ld+json">{"@type":"NewsArticle","articleBody":"%s"}</script></head>
<body><nav><p>Menü menü menü menü menü menü menü menü menü menü</p></nav><article><iframe src="https://www.youtube.com/embed/dQw4w9WgXcQ"></iframe></article></body></html>""" % SRC_TEXT

    def test_extract(self):
        pg = news.extract_page(self.PAGE)
        self.assertTrue(pg["text"].startswith("Ankara Büyükşehir"))
        self.assertEqual(pg["image_w"], 1200)
        self.assertEqual(pg["video"], "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ")

    def test_html_paragraphs_and_foreign_video_rejected(self):
        pg = news.extract_page("<article><p>%s</p><iframe src='https://evil.example/x'></iframe></article>" % SRC_TEXT[:300])
        self.assertTrue(pg["text"])
        self.assertEqual(pg["video"], "")

    def test_insufficient_source_skipped(self):
        self.assertIsNone(news.build_source({"title": "t", "desc": "kısa", "body": "", "link": "https://a.b/c"}, {}))


class AuditTests(unittest.TestCase):
    def test_ai_topics_not_forbidden(self):
        self.assertFalse([p for p in news.FORBIDDEN_PHRASES if "yapay" in p])

    def test_unclosed_tags(self):
        self.assertIn("İkinci paragraf", news.extract_page("<article><p>Birinci paragraf yeterince uzun bir cümle olsun diye yazıldı burada.<p>İkinci paragraf da yeterince uzun bir cümle olsun diye yazıldı.</article>")["text"])
        self.assertGreater(len(news.extract_page("<nav><a>x</a><article><p>" + "Metin paragrafı yeterince uzun bir cümle olsun. " * 20 + "</p></article>")["text"]), 600)

    def test_video_only_from_article(self):
        yt = "<iframe src='https://www.youtube.com/embed/AAAAAAAAAAA'></iframe>"
        self.assertEqual(news.extract_page(f"<body><div>{yt}</div></body>")["video"], "")
        self.assertEqual(news.extract_page(f"<article><aside>{yt}</aside></article>")["video"], "")
        self.assertTrue(news.extract_page(f"<article>{yt}</article>")["video"])

    def test_image_url_encoded(self):
        self.assertNotIn(" ", news._figure({"image": "https://cdn.x/a b.jpg"}, "T").split('src="')[1].split('"')[0])


def long_text(paras=40, words=80):
    return "\n\n".join(" ".join(f"sözcük{i}x{j}" for j in range(words)) + "." for i in range(paras))


class LongNewsTests(unittest.TestCase):
    def test_no_limits(self):
        self.assertGreaterEqual(config.NEWS_MAX_WORDS, 10 ** 8)
        self.assertGreaterEqual(config.NEWS_SOURCE_CHARS, 10 ** 8)
        item = {"title": "t", "desc": "", "body": "", "link": "https://a.b/c"}
        src = news.build_source(item, {"text": long_text(200, 80)})  # ~16.000 sözcük, yüzbinlerce karakter
        self.assertGreater(len(src["text"]), 100000)
        self.assertEqual(src["text"].count("sözcük199x79"), 1)  # sondaki sözcük kırpılmadı

    def test_chunking_keeps_every_word_in_order(self):
        text = long_text(40, 80)
        chunks = news.chunk_source(text)
        self.assertGreater(len(chunks), 4)
        self.assertEqual(" ".join(" ".join(chunks).split()), " ".join(text.split()))
        self.assertTrue(all(len(article.words(ch)) <= config.NEWS_CHUNK_WORDS * 1.5 for ch in chunks))
        self.assertEqual(news.chunk_source("kısa metin"), ["kısa metin"])

    def test_chunking_splits_one_giant_paragraph_by_sentences(self):
        text = " ".join(" ".join(f"w{i}x{j}" for j in range(20)) + "." for i in range(200))
        self.assertGreater(len(news.chunk_source(text)), 3)

    def test_parts_are_written_and_merged(self):
        text = long_text(30, 80)
        n = len(news.chunk_source(text))
        seen = []

        class Pool:
            calls, max_calls = 0, 99

            def complete(self, messages, avoid=()):
                user = messages[1]["content"]
                seen.append(user)
                i = len(seen)
                if i == 1:
                    return ("BAŞLIK: Ankara raylı sistem hattı 2027de yolcu taşımaya başlıyor\nAÇIKLAMA: açıklama\n"
                            "ANAHTAR KELİME: Ankara raylı sistem, ikinci\nMETİN:\nGiriş paragrafı burada.\n\n## Birinci başlık\nParça 1 metni.", "fake")
                return f"METİN:\n## Başlık {i}\nParça {i} metni.", "fake"

        room = news.Newsroom(Pool(), "unused", now=NOW, site="https://s.test")
        captured = {}

        def fake_validate(raw, src, known=()):
            captured["raw"], captured["src"] = raw, src
            return {"title": "t", "desc": "d", "keywords": ["k"], "blocks": [["p", "x"]]}

        orig = news.validate
        news.validate = fake_validate
        try:
            art = room.write(config.NEWS_CATEGORIES[0], {"title": "Kaynak", "text": text, "url": "https://a.b/c", "video": ""})
        finally:
            news.validate = orig
        self.assertIsNotNone(art)
        self.assertEqual(len(seen), n)                                   # her bölüm için bir istek
        self.assertIn("BAŞLIK", seen[0])
        self.assertNotIn("BAŞLIK:", seen[1].split("ÇIKTI BİÇİMİ")[1])    # devam isteminde başlık istenmez
        self.assertIn("Birinci başlık", seen[1])                          # önceki ara başlıklar iletilir
        self.assertEqual(captured["src"]["text"], text)                  # doğrulama kaynağın TAMAMINA karşı yapılır
        order = [captured["raw"].index(f"Parça {i} metni") for i in range(2, n + 1)]
        self.assertEqual(order, sorted(order))
        self.assertTrue(captured["raw"].index("Parça 1 metni") < order[0])


class ValidateTests(unittest.TestCase):
    SRC = {"title": "Ankara raylı sistem", "text": SRC_TEXT, "url": "https://www.birgun.net/haber/x-1", "video": "", "image": ""}

    def good(self, raw=GOOD):
        return news.validate(raw, self.SRC)

    def test_title_rules(self):
        for t in ("Ankara raylı sistem hattı 2027de yolcu taşımaya başlıyor",):
            self.assertIsNone(news.title_problem(t, "Ankara raylı sistem"), len(t))
        self.assertIsNotNone(news.title_problem("Ankara raylı sistem: hat açılıyor ve yolcu taşıyor", "Ankara raylı sistem"))
        self.assertIsNotNone(news.title_problem("Ankara raylı sistemi", "Ankara raylı sistem"))

    def test_source_title_copy_rejected(self):
        src = {**self.SRC, "title": "Ankara raylı sistem hattı 2027de yolcu taşımaya başlıyor"}
        raw = GOOD.replace("BAŞLIK: Ankara raylı sistem hattı 2027de yolcu taşımaya başlıyor\n", "")
        out = news.validate(raw, src)  # kopya başlık elenir, sıradaki özgün seçenek alınır
        self.assertNotEqual(out["title"], src["title"])
        with self.assertRaises(article.ArticleError):
            news.validate(GOOD.replace("BAŞLIK: Ankara raylı sistem hattının ilk etabı 2027 yılında açılacak\nBAŞLIK: Ankara raylı sistem projesinde ilk etap 2027 yılında hizmette\n", ""), src)

    def test_meta_copied_from_source_rejected(self):
        copied = ("AÇIKLAMA: Ankara raylı sistem: yapımı süren raylı sistem hattının ilk etabını 2027 yılında "
                  "hizmete açacağını duyurdu, hat 14 istasyondan oluşacak.")
        self.assertTrue(120 <= len(copied) - len("AÇIKLAMA: ") <= 155, len(copied))
        raw = "\n".join(l if not l.startswith("AÇIKLAMA:") else copied for l in GOOD.splitlines())
        with self.assertRaises(article.ArticleError) as cm:
            self.good(raw)
        self.assertIn("kopyalıyor", str(cm.exception))
        self.good()  # özgün açıklama geçer

    def test_long_source_requires_long_article_and_coverage(self):
        long_src = {**self.SRC, "text": (SRC_TEXT + " ") * 12}  # uzun kaynak: yazı da daha uzun olmalı
        lo, _ = news.word_range(long_src)
        self.assertGreater(lo, 380)
        with self.assertRaises(article.ArticleError) as cm:
            news.validate(GOOD, long_src)
        self.assertIn("özetlenmeden", str(cm.exception))
        self.assertEqual(news.word_range(self.SRC)[0], 380)

    def test_dropped_numbers_rejected(self):
        raw = GOOD.replace("36 milyar lira", "milyarlarca lira").replace("9 kilometrelik", "uzun").replace("120 bin", "binlerce")
        with self.assertRaises(article.ArticleError) as cm:
            self.good(raw)
        self.assertIn("atlanmış", str(cm.exception))

    def test_rejections(self):
        with self.assertRaises(article.ArticleError) as cm:
            self.good(GOOD.replace("36 milyar", "48 milyar"))
        self.assertIn("sayı", str(cm.exception))
        with self.assertRaises(article.ArticleError):
            self.good(GOOD.replace("Rakam, kamuoyunda hemen tartışma konusu oldu.", "Sonuç olarak rakam tartışma konusu oldu."))

    def test_html_layout(self):
        src = {**self.SRC, "image": "https://cdn.x/a.jpg", "image_w": 1200, "image_h": 675,
               "video": "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"}
        out = news.to_html([["p", "Giriş."], ["h2", "Ara"], ["p", "Metin."]], src, "Başlık")
        self.assertIn('margin:0 auto', out); self.assertIn('class="separator"', out)
        self.assertEqual(out.count("<iframe"), 1)
        self.assertLess(out.index("<img"), out.index("<h2>"))


class FakePool:
    calls, max_calls = 0, 10

    def __init__(self, raw):
        self.raw = raw

    def complete(self, messages, avoid=()):
        self.calls += 1
        return self.raw, "fake"


class RunTests(unittest.TestCase):
    def rss(self, n):
        items = "".join(f"<item><title>Haber {i}</title><link>https://www.birgun.net/haber/h-{i}</link>"
                        f"<description>{SRC_TEXT}</description><pubDate>{(NOW - timedelta(minutes=i)).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate>"
                        "</item>" for i in range(n))
        return f'<rss version="2.0"><channel>{items}</channel></rss>'.encode()

    def room(self, out, n=3, raw=GOOD):
        r = news.Newsroom(FakePool(raw), out, now=NOW, site="https://s.test", fetch=lambda url: self.rss(n),
                          fetch_page=lambda url: "<html></html>")
        return r

    def test_end_to_end_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.room(tmp, n=1)
            titles_seen = []
            # aynı çıktıyı üreten sahte model: başlık benzerliği ikinci haberi reddeder, birincisi yazılır
            report = r.run()
            p = Path(tmp, "makale", "gundem", "rss.xml")
            self.assertTrue(p.exists())
            feed.validate(p.read_text(encoding="utf-8"), "gundem")
            items = feed.parse(p.read_text(encoding="utf-8"))
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0]["guid"].startswith("news-"))
            self.assertEqual({f.name for f in Path(tmp).rglob("*") if f.is_file()}, {"rss.xml"})
            # ikinci çalışma aynı haberi tekrar üretmez
            r2 = self.room(tmp, n=1)
            r2.run()
            self.assertEqual(len(feed.parse(p.read_text(encoding="utf-8"))), 1)
            self.assertEqual(r2.pool.calls, 0)

    def test_keeps_latest_50(self):
        with tempfile.TemporaryDirectory() as tmp:
            cat = config.NEWS_CATEGORIES[0]
            old = [{"title": f"Eski {i}", "link": f"https://x.test/{i}", "desc": "d", "html": "<p>x</p>",
                    "pub": NOW - timedelta(days=1, minutes=i), "guid": f"news-old{i:03d}", "keywords": ["a"]} for i in range(50)]
            path = Path(tmp, "makale", "gundem", "rss.xml")
            path.parent.mkdir(parents=True)
            path.write_text(feed.render(cat, old, "https://s.test", NOW), encoding="utf-8")
            r = self.room(tmp, n=1)
            r.run()
            items = feed.parse(path.read_text(encoding="utf-8"))
            self.assertEqual(len(items), 50)
            self.assertEqual(items[0]["guid"], news.guid_for("https://www.birgun.net/haber/h-0"))
            self.assertNotIn("news-old049", {i["guid"] for i in items})

    def test_no_keys_uses_free_provider_without_auth_header(self):
        import os
        from unittest import mock
        from src import llm
        sent = {}

        def fake_post(url, payload, headers, timeout=120):
            sent.update(url=url, headers=headers)
            return {"choices": [{"message": {"content": GOOD}, "finish_reason": "stop"}]}

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GROQ_API_KEY": "", "OPENROUTER_API_KEY": "", "OUTPUT_DIR": tmp}), \
                mock.patch.object(news.llm.http, "post_json", fake_post), \
                mock.patch.object(news, "fetch_source_items", lambda s, f=None: news.parse_source(self.rss(1), "https://www.birgun.net/rss/home")), \
                mock.patch.object(news.http, "request", lambda *a, **k: b"<html></html>"), \
                mock.patch.object(config, "NEWS_FREE_INTERVAL", 0.0), mock.patch.object(news.time, "sleep", lambda s: None):
            self.assertEqual(news.main(), 0)
            self.assertTrue(Path(tmp, "makale", "gundem", "rss.xml").exists())
        self.assertEqual(sent["headers"].get("Authorization"), None)
        self.assertIn("pollinations", sent["url"])
        self.assertEqual(llm.build_providers({}), [])  # Vikipedi akışı anahtarsız modda yerel derlemede kalır


class LocalFallbackTests(unittest.TestCase):
    rss = RunTests.rss

    class DeadPool:
        calls, max_calls = 0, 0

        def active(self):
            return []

        def complete(self, messages, avoid=()):
            raise news.llm.LLMUnavailable("kullanılabilir yapay zekâ servisi yok")

    class FailingPool(DeadPool):
        def active(self):
            return [self]

    def room_with(self, pool, out, n=2):
        return news.Newsroom(pool, out, now=NOW, site="https://s.test", fetch=lambda url: self.rss(n),
                             fetch_page=lambda url: "<html></html>")

    def test_dead_pool_still_publishes_local_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.room_with(self.DeadPool(), tmp).run()
            p = Path(tmp, "makale", "gundem", "rss.xml")
            self.assertTrue(p.exists())
            feed.validate(p.read_text(encoding="utf-8"), "gundem")
            items = feed.parse(p.read_text(encoding="utf-8"))
            self.assertEqual(len(items), 2)
            words = len(article.words(re.sub(r"<[^>]+>", " ", items[0]["html"])))
            self.assertGreater(words, 60)  # sınır yok: kaynak metin tam alınır

    def test_llm_error_mid_run_falls_back_to_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.room_with(self.FailingPool(), tmp, n=1).run()
            self.assertEqual(len(feed.parse(Path(tmp, "makale", "gundem", "rss.xml").read_text(encoding="utf-8"))), 1)

    def test_news_ai_off_uses_no_model(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"NEWS_AI": "0", "GEMINI_API_KEY": "x", "OUTPUT_DIR": tmp}), \
                mock.patch.object(news.llm.http, "post_json", lambda *a, **k: self.fail("model çağrıldı")), \
                mock.patch.object(news, "fetch_source_items", lambda s, f=None: news.parse_source(self.rss(1), "https://www.birgun.net/rss/home")), \
                mock.patch.object(news.http, "request", lambda *a, **k: b"<html></html>"):
            self.assertEqual(news.main(), 0)
            self.assertTrue(Path(tmp, "makale", "gundem", "rss.xml").exists())

    def test_title_is_punctuation_free_and_seo_tiers(self):
        from src import news_local
        cat = config.NEWS_CATEGORIES[0]
        art = news_local.compose(cat, {"title": "Son dakika: Büyük patlama! Ne oldu? (Ayrıntılar)", "text": SRC_TEXT}, [])
        self.assertRegex(art["title"], r"^[0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ,]+$")
        self.assertIn(art["seo"], ("tam", "kısmi"))
        # kusursuz kademe: 50-60 karakter, odak başlıkta/açıklamada/girişte
        ok = news_local.compose(cat, {"title": "Ankara raylı sistem hattı", "text": SRC_TEXT}, [])
        if ok["seo"] == "tam":
            self.assertTrue(config.SEO_TITLE_MIN <= len(ok["title"]) <= config.SEO_TITLE_MAX)
            f = article.tr_lower(ok["keywords"][0])
            self.assertIn(f, article.tr_lower(ok["title"]))
            self.assertIn(f, article.tr_lower(ok["desc"]))
        with self.assertRaises(article.ArticleError):
            news_local.compose(cat, {"title": "Kısa", "text": "Çok kısa metin burada."}, [])

    def test_strict_mode_skips_imperfect_titles(self):
        from unittest import mock
        from src import news_local
        cat = config.NEWS_CATEGORIES[0]
        with mock.patch.object(config, "NEWS_LOCAL_STRICT", True):
            with self.assertRaises(article.ArticleError):
                news_local.compose(cat, {"title": "Alakasız kısa başlık", "text": SRC_TEXT}, [])

    def test_shorten_long_source_title_uses_leading_part(self):
        from src import news_local
        self.assertEqual(news_local.shorten_title("Özgür Özel'den dikkat çeken açıklamalar: Yavuzyılmaz'ın istifasına değindi, Kavcıoğlu'nu hatırlattı"),
                         "Özgür Özelden dikkat çeken açıklamalar")
        long_no_colon = "Çağla Tuğaltay cinayetinde 26 yıl sonra 7 şüpheli adliyeye sevk edildi ve tutuklandı"
        self.assertEqual(news_local.shorten_title(long_no_colon), news_local.clean_title(long_no_colon))

    def test_ai_title_punctuation_is_sanitized_not_rejected(self):
        t = news_local_clean = None
        from src import news_local
        self.assertEqual(news_local.clean_title("Uludağ’dan gelen midibüs kazası 8 yaralıyla sonuçlandı"),
                         "Uludağdan gelen midibüs kazası 8 yaralıyla sonuçlandı")

    def test_ai_give_up_after_streak_uses_local_without_model_calls(self):
        class Boom:
            max_calls = calls = 0
            def active(self):
                return [self]
            def complete(self, *a, **k):
                raise AssertionError("model çağrılmamalıydı")
        with tempfile.TemporaryDirectory() as tmp:
            room = self.room_with(Boom(), tmp)
            room.ai_streak = config.NEWS_AI_GIVE_UP
            art = room.write(config.NEWS_CATEGORIES[0], {"title": "Ankara raylı sistem hattı", "text": SRC_TEXT, "url": "https://x.test/a"})
            self.assertIsNotNone(art)
            self.assertIn(art["seo"], ("tam", "kısmi"))

    def test_ollama_provider_only_when_host_set(self):
        from src import llm
        self.assertIsNone(llm.build_ollama({}))
        p = llm.build_ollama({"OLLAMA_HOST": "127.0.0.1:11434"})
        self.assertEqual((p.name, p.url, p.model, p.key), ("ollama", "http://127.0.0.1:11434/v1/chat/completions", "llama3.2:3b", ""))
        self.assertEqual(llm.build_ollama({"OLLAMA_HOST": "http://h:1/", "OLLAMA_MODEL": "qwen2.5:3b"}).model, "qwen2.5:3b")

    class FakeTitlePool:
        def __init__(self, *answers):
            self.answers, self.calls, self.max_calls = list(answers), 0, 99

        def active(self):
            return [self]

        def complete(self, messages, avoid=()):
            self.calls += 1
            return self.answers.pop(0), "ollama"

    def test_local_model_title_is_used_when_valid(self):
        from src import news_local
        good = "Ankara raylı sistem hattının ilk etabı 2027 yılında hizmete"
        pool = self.FakeTitlePool('{"baslik": "%s"}' % good)
        art = news_local.compose(config.NEWS_CATEGORIES[0], {"title": "Raylı sistem", "text": SRC_TEXT}, [],
                                 title_fn=news_local.make_title_fn(pool))
        self.assertEqual(art["title"], good)
        self.assertTrue(config.SEO_TITLE_MIN <= len(art["title"]) <= config.SEO_TITLE_MAX)
        self.assertEqual(art["seo"], "tam")

    def test_local_model_invented_facts_are_rejected(self):
        from src import news_local
        src = {"title": "Raylı sistem", "text": SRC_TEXT}
        ok = "Ankara raylı sistem hattının ilk etabı 2027 yılında açılacak"
        self.assertIsNone(news_local.ai_title_problem(ok, src))                       # kaynakla uyumlu: geçer
        name = "Ankara raylı sistem hattı İstanbul Kadıköy ile birleşecek"
        self.assertIn("özel ad", news_local.ai_title_problem(name, src))              # uydurma özel ad
        num = "Ankara raylı sistem hattının ilk etabı 2031 yılında açılacak"
        self.assertIn("sayı", news_local.ai_title_problem(num, src))                  # uydurma sayı
        self.assertIn("karakter", news_local.ai_title_problem("Kısa başlık", src))   # uzunluk

    def test_local_model_failure_falls_back_to_rule_based_title(self):
        from src import news_local
        class Dead:
            def complete(self, *a, **k):
                raise RuntimeError("ollama yok")
        art = news_local.compose(config.NEWS_CATEGORIES[0], {"title": "Ankara raylı sistem hattı", "text": SRC_TEXT}, [],
                                 title_fn=news_local.make_title_fn(Dead()))
        self.assertTrue(art["title"])

    def test_local_model_returning_source_title_is_rejected(self):
        from src import news_local
        src = {"title": "Ankara raylı sistem hattının ilk etabı 2027 yılında açılacak", "text": SRC_TEXT}
        self.assertIn("aynısı", news_local.ai_title_problem("Ankara raylı sistem hattının ilk etabı 2027 yılında açılacak", src))

    def test_compose_never_crashes_on_odd_input(self):
        import random
        from src import news_local
        rnd = random.Random(7)
        pieces = ["", " ", "\n", "A", "Kısa.", "x" * 400, "Dün İstanbul’da 3 kişi yaralandı. Olay yerine ekipler sevk edildi.", "??!!;;::", "“Tırnak” içinde söz.",
                  "12,5 milyon TL ve %35 artış", "İİİ ııı ŞŞŞ", "<b>etiket</b>", "\x00\x01", "Ünlem! Soru? Nokta."]
        cat = config.NEWS_CATEGORIES[0]
        for _ in range(400):
            title = "".join(rnd.choice(pieces) for _ in range(rnd.randint(0, 4)))
            text = "\n".join("".join(rnd.choice(pieces) + " " for _ in range(rnd.randint(0, 12))) for _ in range(rnd.randint(0, 5)))
            for fn in (None, lambda *a: (_ for _ in ()).throw(RuntimeError("model hatası")), lambda *a: "Rastgele Başlık Deneme"):
                try:
                    art = news_local.compose(cat, {"title": title, "text": text}, ["Eski Başlık"], title_fn=fn)
                except article.ArticleError:
                    continue
                self.assertTrue(art["title"] and art["blocks"] and art["keywords"])
                self.assertRegex(art["title"], r"^[0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ,]+$")


if __name__ == "__main__":
    unittest.main()
