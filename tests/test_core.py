"""Çevrimdışı testler: ağ ve gerçek API kullanılmaz."""
import os
import random
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from src import article, config, feed, http, llm, offline
from src.pipeline import Run

ROOT = Path(__file__).resolve().parent.parent
VOC = ("Çınar Güneş Ördek Şelale Bulut Zeytin Ahşap Ilgaz Kervan Pusula Yıldız Orman Deniz Lale Sedir Kıyı "
       "Vadi Ceylan Rüzgâr Mercan Tomurcuk Sığınak Dalga Kavak Pınar Obruk Sahil Ihlamur Kehribar Yamaç "
       "Ağaç Öğüt Süzme Dümen Çakıl Bozkır Tuğla Fener").split()
BODY = """Bu yazıda {w1} kavramını, çevresindeki ilişkileri ve günlük yaşamdaki yansımalarını sade bir dille ele alıyoruz. Amacımız, konuyu ilk kez duyan okurun bile akışı kolayca izleyebilmesi ve sonunda anlamlı bir bütün görmesidir.

## Temel fikir
Konunun çıkış noktası, gözlemlenen düzenin arkasındaki basit bir ilkeye dayanır. Bu ilke zamanla daha geniş bir çerçeveye dönüşmüş ve farklı alanlardan insanların ilgisini çekmiştir. Her yeni gözlem, bu çerçevenin biraz daha sağlamlaşmasına yardımcı olmuştur.

## Gelişim süreci
İlk dönemlerde yalnızca küçük bir çevre bu konuyla ilgilenirdi. Sonraki kuşaklar ise elde edilen birikimi daha sistemli biçimde aktardı. Böylece dağınık bilgiler ışığında tutarlı bir anlatı ortaya çıktı.

### Öne çıkan ayrıntılar
Ayrıntılar incelendiğinde, küçük farkların büyük sonuçlar doğurabildiği görülür. Bu yüzden dikkatli bir okuma her zaman işe yarar.

## Günümüzdeki yeri
Bugün konu, hem eğitimde hem de gündelik tartışmalarda sık sık karşımıza çıkıyor. Uzmanlar, işin ayrıntılarını titizlikle inceleyerek yeni sorular üretmeyi sürdürüyor. Okurlar için en önemli nokta, temel ilkeyi doğru anlamaktır.

## Sonuç
Özetle, ele aldığımız başlık sandığımızdan daha geniş bir etki alanına sahiptir. Sabırlı bir okuma, bu etkiyi anlamak için en güvenilir yoldur.
"""


def seo_title(w1, w2, w3):
    rng = random.Random(w1 + w2 + w3)          # aynı girdiye aynı başlık; farklı girdilere farklı sözcükler
    t = f"{w1} {w2} {w3}:"
    while len(t) < 50:
        t += " " + rng.choice(VOC).lower()
    assert 50 <= len(t) <= 60, (len(t), t)
    return t


def make_raw(w1="Çınar", w2="Güneş", w3="Ördek", body=None):
    meta = (f"{w1} ve {w2} hakkında sade ve okunabilir bir değerlendirme; {w3} bağlamında "
            f"temel bilgileri ve önemli sonuçları bir araya getiriyoruz.")
    assert 120 <= len(meta) <= 155, (len(meta), meta)
    return (f"BAŞLIK: {seo_title(w1, w2, w3)}\n"
            f"AÇIKLAMA: {meta}\n"
            f"ANAHTAR KELİME: {w1}, {w2}, {w3}\nMETİN:\n" + (body or BODY.format(w1=article.tr_lower(w1))))


SRC = {"title": "Deneme", "url": "https://tr.wikipedia.org/wiki/Deneme?x=1&y=2",
       "text": " ".join(VOC) + " " + " ".join(w.lower() for w in VOC)}


class Base(unittest.TestCase):
    def setUp(self):
        self._min = config.MIN_WORDS
        config.MIN_WORDS = 60
        # Sahte maddeler kategorilerle ilgili değildir: konu süzgeci yalnızca kendi testlerinde açıktır.
        self._req = [(c, c.get("require")) for c in config.CATEGORIES]
        for c in config.CATEGORIES:
            c["require"] = None

    def tearDown(self):
        config.MIN_WORDS = self._min
        for c, r in self._req:
            c["require"] = r


class TestConfig(unittest.TestCase):
    def test_categories_and_slugs(self):
        slugs = [c["slug"] for c in config.CATEGORIES]
        self.assertEqual(len(slugs), 22)          # 13 genel + 7 teknoloji + Tarihte Bugün + Türk Şiiri
        self.assertEqual(len(set(slugs)), 22)
        for forbidden in ("nostalji", "tumu"):
            self.assertNotIn(forbidden, slugs)
        self.assertIn("teknoloji-ve-uygulamali-bilimler", slugs)
        self.assertIn("saglik-ve-tip", slugs)
        for c in config.CATEGORIES:
            self.assertRegex(c["slug"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertGreaterEqual(len(c["seeds"]), 10)

    def test_original_thirteen_categories_untouched(self):
        orig = config.CATEGORIES[:13]
        self.assertEqual(len(orig), 13)
        self.assertEqual(orig[0]["slug"], "bilim-ve-doga")
        self.assertTrue(all(not c["today"] for c in orig))

    def test_all_categories_share_same_settings(self):
        regular = [c for c in config.CATEGORIES if not c["today"]]
        self.assertEqual(len(regular), 21)
        for key in ("per_run", "feed_max", "seo_title", "age_hours"):
            self.assertEqual(len({repr(c[key]) for c in regular}), 1, key)
        self.assertEqual((regular[0]["per_run"], regular[0]["feed_max"]), (2, 10))

    def test_technology_categories(self):
        tech = config.CATEGORIES[13:20]
        slugs = {c["slug"] for c in tech}
        self.assertEqual(len(slugs), 7)
        for need in ("teknoloji-rehberi", "yapay-zeka", "sosyal-medya"):
            self.assertIn(need, slugs)
        for c in tech:
            self.assertTrue(1 <= c["per_run"] <= c["feed_max"] <= 10)   # akışta en az 1, en çok 10 öğe
            self.assertGreaterEqual(len(c["seeds"]), 10)
        self.assertEqual((config.SEO_TITLE_MIN, config.SEO_TITLE_MAX, config.SEO_TITLE_TARGET), (50, 60, 55))
        self.assertTrue(all(c["seo_title"] for c in config.CATEGORIES))  # Yoast sınırları tüm kategorilerde geçerli

    def test_turk_siiri_relevance_filter(self):
        from src.pipeline import Run
        c = next(c for c in config.CATEGORIES if c["slug"] == "turk-siiri")
        self.assertIsNotNone(c["require"])
        F = " kelime" * 80
        poet = {"title": "Fuzûlî", "text": "Fuzûlî, Osmanlı divan edebiyatının önde gelen şairidir." + F + " şiir şair gazel divan beyit mesnevi " * 6}
        foreign = {"title": "Walt Whitman", "text": "Walt Whitman, Amerikalı şairdir." + F + " şiir şair dize " * 10}
        film = {"title": "Bir film", "text": "Türk şairin hayatını anlatan film." + F + " şiir şair dize " * 10}
        self.assertTrue(Run.relevant(c, poet))
        self.assertFalse(Run.relevant(c, foreign))   # Türk/Osmanlı/Anadolu bağlamı olmayan şair girmez
        self.assertFalse(Run.relevant(c, film))
        self.assertFalse(any(x["slug"] == "avcilik" for x in config.CATEGORIES))

    def test_topic_filter_covers_all_but_tarihte_bugun_and_rejects_drift(self):
        from src.pipeline import Run
        by = {c["slug"]: c for c in config.CATEGORIES}
        self.assertEqual([s for s, c in by.items() if not c["require"]], ["tarihte-bugun"])
        med = {"title": "Langerhans hücreli histiyositoz", "text": "Langerhans hücreli histiyositoz, hastalık ve tedavi konusudur. " * 20}
        self.assertFalse(Run.relevant(by["siber-guvenlik"], med))
        self.assertTrue(Run.relevant(by["saglik-ve-tip"], med))
        sec = {"title": "Botnet", "text": "Botnet, siber saldırı ve güvenlik konusudur; kötü amaçlı yazılım bilgisayar ağını ele geçirir. " * 8}
        self.assertTrue(Run.relevant(by["siber-guvenlik"], sec))
        self.assertFalse(Run.relevant(by["sosyal-medya"], sec))
        war = {"title": "Osmanlı-Bizans Savaşı", "text": "Osmanlı-Bizans Savaşı (1299-1453), doğum ve ölüm hayat çocuk eser kitap genç aile. " * 10}
        self.assertFalse(Run.relevant(by["biografiler"], war))   # kişi olmayan madde (savaş) biyografiye girmez
        man = {"title": "Max Born", "text": "Max Born (d. 11 Aralık 1882 - ö. 5 Ocak 1970), fizikçi. Hayatı, eğitimi, çocukları ve eserleri. " * 10}
        self.assertTrue(Run.relevant(by["biografiler"], man))

    def test_tarihte_bugun_category(self):
        c = next(c for c in config.CATEGORIES if c["slug"] == "tarihte-bugun")
        self.assertTrue(c["today"] and c["seo_title"] and c["age_hours"] == 24)
        self.assertTrue(1 <= c["per_run"] <= c["feed_max"] <= 10)

    def test_slugify_turkish(self):
        self.assertEqual(config.slugify("Çığ İşÖğÜ ŞAŞKIN"), "cig-isogu-saskin")

    def test_site_url(self):
        with mock.patch.dict(os.environ, {"SITE_URL": "", "GITHUB_REPOSITORY": "Ali/auto"}):
            self.assertEqual(config.site_url(), "https://ali.github.io/auto")
        with mock.patch.dict(os.environ, {"SITE_URL": "https://x.example/", "GITHUB_REPOSITORY": "a/b"}):
            self.assertEqual(config.site_url(), "https://x.example")

    def test_no_data_dir_in_repo(self):
        d = ROOT / "data"
        self.assertTrue(not d.exists() or not any(d.iterdir()))


class TestFeed(unittest.TestCase):
    def item(self, **kw):
        base = {"title": "İstanbul'un “Çığır Açan” R&D <Şehri> ığüşöç", "link": "https://tr.wikipedia.org/wiki/A?x=1&y=2",
                "desc": "Açıklama & \"tırnak\" ğüşiöç", "html": "<p>Metin ]]> ığüşöçİĞÜŞÖÇ &amp;</p>",
                "pub": datetime(2026, 12, 7, 5, 0, tzinfo=timezone.utc), "guid": "wpr-1-202612070500",
                "keywords": ["istanbul", "tarih"]}
        base.update(kw)
        return base

    def test_roundtrip_and_validation(self):
        cat = config.CATEGORIES[0]
        now = datetime(2026, 12, 7, 6, tzinfo=timezone.utc)
        xml = feed.render(cat, [self.item(), self.item(guid="wpr-2-x")], "https://a.github.io/r", now)
        feed.validate(xml, cat["slug"])
        got = feed.parse(xml)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["title"], self.item()["title"])
        self.assertEqual(got[0]["html"], self.item()["html"])
        self.assertEqual(got[0]["link"], self.item()["link"])
        self.assertIn("GMT", xml)
        self.assertIn("ığüşöçİĞÜŞÖÇ", xml)
        self.assertTrue(xml.startswith('<?xml version="1.0" encoding="UTF-8"?>'))

    def test_control_chars_removed(self):
        cat = config.CATEGORIES[0]
        xml = feed.render(cat, [self.item(title="Merhaba\x00\x0b dünya")], "https://a.b", datetime.now(timezone.utc))
        feed.validate(xml)
        self.assertEqual(feed.parse(xml)[0]["title"], "Merhaba dünya")

    def test_validation_rejects(self):
        with self.assertRaises(ValueError):
            feed.validate("<rss><broken>")
        cat = config.CATEGORIES[0]
        now = datetime.now(timezone.utc)
        dup = feed.render(cat, [self.item(), self.item()], "https://a.b", now)
        with self.assertRaises(ValueError):
            feed.validate(dup)
        bad_link = feed.render(cat, [self.item(link="ftp://x")], "https://a.b", now)
        with self.assertRaises(ValueError):
            feed.validate(bad_link)
        self.assertEqual(feed.parse("bozuk"), [])


class TestArticle(Base):
    def check(self, raw, src=SRC, titles=()):
        return article.validate(raw, src, titles)

    def assertRejected(self, raw, fragment, src=SRC):
        with self.assertRaises(article.ArticleError) as cm:
            self.check(raw, src)
        self.assertIn(fragment, str(cm.exception))

    def test_valid_article(self):
        art = self.check(make_raw())
        self.assertEqual(art["keywords"][0], "Çınar")
        html = article.to_html(art["blocks"], SRC)
        self.assertIn("<h2>Temel fikir</h2>", html)
        self.assertIn("<h3>Öne çıkan ayrıntılar</h3>", html)
        self.assertNotIn("<a ", html)                    # varsayılan: makale içinde hiçbir bağlantı yok
        self.assertNotIn("http", html)
        self.assertIn("Vikipedi", html)                  # ama CC BY-SA kaynak/lisans notu metin olarak var
        self.assertIn("CC BY-SA 4.0", html)
        with mock.patch.object(config, "ATTRIBUTION_LINK", True):
            self.assertIn("x=1&amp;y=2", article.to_html(art["blocks"], SRC))  # bağlantı açılırsa kaçışlı
        self.assertNotIn("<script", html)

    def test_html_is_escaped(self):
        art = self.check(make_raw(body=BODY.format(w1="çınar").replace("basit", "<b>basit</b>")))
        self.assertNotIn("<b>", article.to_html(art["blocks"], SRC))

    def test_ascii_turkish_rejected(self):
        ascii_map = str.maketrans("çğıöşüÇĞİÖŞÜâ", "cgiosuCGIOSUa")
        raw = (make_raw().translate(ascii_map).replace("BASLIK:", "BAŞLIK:").replace("ACIKLAMA:", "AÇIKLAMA:")
               .replace("ANAHTAR KELIME:", "ANAHTAR KELİME:").replace("METIN:", "METİN:"))
        self.assertRejected(raw, "Türkçe karakterler eksik")

    def test_mojibake_rejected(self):
        self.assertRejected(make_raw().replace("ş", "ÅŸ"), "bozuk karakter")
        self.assertRejected(make_raw() + "\nBu \ufffd bozuk", "bozuk karakter")

    def test_foreign_script_rejected(self):
        self.assertRejected(make_raw() + " Привет мир", "bozuk karakter")

    def test_unsupported_year_rejected(self):
        self.assertRejected(make_raw(body=BODY.format(w1="çınar") + "\nOlay 1453 yılında yaşandı.\n"), "1453")

    def test_supported_year_accepted(self):
        src = dict(SRC, text=SRC["text"] + " 1453")
        self.check(make_raw(body=BODY.format(w1="çınar").replace("## Sonuç", "## Sonuç\nOlay 1453 yılında yaşandı.")), src)

    def test_verbatim_copy_rejected(self):
        intro = BODY.format(w1="çınar").split("\n")[0]
        self.assertRejected(make_raw(), "kopya", dict(SRC, text=intro))

    def test_structure_rejected(self):
        no_h2 = "\n\n".join(l for l in BODY.format(w1="çınar").split("\n") if not l.startswith("#"))
        self.assertRejected(make_raw(body=no_h2), "H2")
        self.assertRejected(make_raw(body="## Başlıkla başlıyor\n" + BODY.format(w1="çınar")), "giriş paragrafıyla")
        self.assertRejected(make_raw(body=BODY.format(w1="çınar") + "\n# Büyük başlık\nMetin."), "yalnızca H2")

    def test_seo_rejected(self):
        self.assertRejected(make_raw().replace("BAŞLIK: Çınar", "BAŞLIK: Zeytin"), "odak anahtar kelime başlıkta")
        short = re.sub(r"AÇIKLAMA:.*", "AÇIKLAMA: Çınar kısa özet.", make_raw())
        self.assertRejected(short, "açıklama")
        self.assertRejected("rastgele metin", "eksik")

    def test_word_floor_enforced(self):
        config.MIN_WORDS = 700
        self.assertRejected(make_raw(), "sözcük olmalı")

    def test_duplicate_title_rejected(self):
        with self.assertRaises(article.ArticleError):
            self.check(make_raw(), titles=[seo_title("Çınar", "Güneş", "Ördek")])

    def test_markdown_noise_stripped(self):
        art = self.check(make_raw(body=BODY.format(w1="çınar").replace("basit", "**basit**")))
        self.assertNotIn("*", article.to_html(art["blocks"], SRC))

    def test_dotted_i_labels(self):
        self.check(make_raw().replace("ANAHTAR KELİME:", "Anahtar Kelime:").replace("BAŞLIK:", "**Başlık:**"))
        self.check(make_raw().replace("ANAHTAR KELİME:", "ANAHTAR KELIME:"))


def resp(text, finish="stop"):
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}]}


class TestLLM(unittest.TestCase):
    ENV = {"GEMINI_API_KEY": "t", "GROQ_API_KEY": "t", "OPENROUTER_API_KEY": "t"}

    def pool(self, env=None, **kw):
        return llm.LLMPool(llm.build_providers(self.ENV if env is None else env), sleep=lambda s: None, **kw)

    def test_no_key_means_no_providers_and_only_keyed_ones_enabled(self):
        self.assertEqual(self.pool({"GEMINI_API_KEY": "  "}).providers, [])
        self.assertEqual(self.pool({"GITHUB_MODELS_TOKEN": "x"}).providers, [])
        self.assertEqual([p.name for p in self.pool({"GROQ_API_KEY": "y"}).providers], ["groq-llama-3.3-70b"])
        with self.assertRaises(llm.LLMUnavailable):
            self.pool({}).complete([])

    def test_three_models_in_order(self):
        self.assertEqual([p.name for p in self.pool().providers],
                         ["gemini", "groq-llama-3.3-70b", "openrouter-llama-3.3-70b"])

    def test_failover_on_quota_and_disable(self):
        pool = self.pool()
        calls = []

        def fake(url, payload, headers, timeout=0):
            calls.append(payload["model"])
            if "gemini" in payload["model"]:
                raise http.HttpError(429, "quota", 1)
            return resp("merhaba")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([]), ("merhaba", "groq-llama-3.3-70b"))
            first = len(calls)
            self.assertEqual(first, 4)  # ilk model 3 deneme + ikinci model 1
            pool.complete([])
            self.assertEqual(len(calls), first + 1)  # ilk model artık atlanıyor
        self.assertTrue(pool.providers[0].disabled)

    def test_auth_error_disables_immediately(self):
        pool = self.pool()

        def fake(url, payload, headers, timeout=0):
            if "gemini" in payload["model"]:
                raise http.HttpError(401, "bad")
            return resp("tamam")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([])[1], "groq-llama-3.3-70b")
        self.assertIn("401", pool.providers[0].disabled)

    def test_truncated_invalid_and_timeout_fall_through(self):
        pool = self.pool()

        def fake(url, payload, headers, timeout=0):
            if "gemini" in payload["model"]:
                return resp("yarım", finish="length")
            if "gpt-oss" in payload["model"]:
                return {"unexpected": 1}
            return resp("<think>iç ses</think>sonuç")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([]), ("sonuç", "openrouter-llama-3.3-70b"))
        self.assertFalse(pool.providers[0].disabled)  # içerik hatası modeli kapatmaz

    def test_timeout_then_next(self):
        pool = self.pool()

        def fake(url, payload, headers, timeout=0):
            if "gemini" in payload["model"]:
                raise http.HttpError(-1, "timeout")
            return resp("ok")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([])[1], "groq-llama-3.3-70b")

    def test_avoid_order_and_call_cap(self):
        pool = self.pool(max_calls=2)
        with mock.patch.object(http, "post_json", lambda *a, **k: resp("x")):
            self.assertEqual(pool.complete([], avoid={"gemini"})[1], "groq-llama-3.3-70b")
            pool.complete([])
            with self.assertRaises(llm.LLMUnavailable):
                pool.complete([])

    def test_all_fail_raises(self):
        pool = self.pool()
        with mock.patch.object(http, "post_json", mock.Mock(side_effect=http.HttpError(503, "down"))):
            with self.assertRaises(llm.LLMError):
                pool.complete([])


class FakeWiki:
    MONTHS = ["Ocak"] * 12

    def __init__(self):
        self.n = 1000
        self.stale = [1001]  # önceki akışta kullanılmış gibi davranan kimlik

    def find_candidates(self, cat, rng):
        out = [{"pageid": i, "title": f"Madde {i}"} for i in self.stale]
        for _ in range(4):
            self.n += 1
            out.append({"pageid": self.n, "title": f"Madde {self.n}"})
        return out

    def fetch_source(self, pid, person=False):
        return dict(SRC, pageid=pid, title=f"Madde {pid}", url=f"https://tr.wikipedia.org/?curid={pid}")

    def today_events(self, date):
        return [(1941, "Bugün yaşanan örnek bir tarihî olayın yeterince uzun açıklaması burada yer alır")]

    def search_pages(self, query):
        self.n += 1
        return [{"pageid": self.n, "title": f"Olay {self.n}"}]


class FakePool:
    def __init__(self, fail=False, seed=7):
        self.rng = random.Random(seed)
        self.fail = fail
        self.seen = []
        self.calls, self.max_calls, self.providers = 0, 90, []

    def complete(self, messages, avoid=()):
        if self.fail:
            raise llm.LLMUnavailable("test: servis yok")
        self.calls += 1
        self.seen.append(messages[1]["content"])
        w = self.rng.sample(VOC, 3)
        return make_raw(*w), "fake"


class TestPipeline(Base):
    NOW = datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)
    SITE = "https://ali.github.io/auto"

    def run_once(self, out, now, pool=None, previous=None):
        wiki_api = FakeWiki()
        wiki_api.n = int(now.timestamp()) % 100000
        run = Run(pool or FakePool(seed=int(now.timestamp())), now=now, site=self.SITE, load_previous=previous or (lambda c: []),
                  wiki_api=wiki_api, rng=random.Random(3))
        return run, run.run(out)

    @staticmethod
    def reader(out):
        def load(cat):
            p = Path(out) / "makale" / cat["slug"] / "rss.xml"
            return feed.parse(p.read_text(encoding="utf-8")) if p.exists() else []
        return load

    def test_full_run_writes_only_valid_rss_and_no_data_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                pool = FakePool()
                run, (report, empty) = self.run_once("site", self.NOW, pool)
                self.assertEqual(empty, [])
                self.assertEqual(os.listdir("."), ["site"])  # data/ vb. oluşmaz
                files = sorted(str(p.relative_to("site")) for p in Path("site").rglob("*") if p.is_file())
                self.assertEqual(len(files), len(config.CATEGORIES))
                self.assertTrue(all(f.endswith("rss.xml") for f in files))
                for cat in config.CATEGORIES:
                    xml = Path("site/makale", cat["slug"], "rss.xml").read_text(encoding="utf-8")
                    feed.validate(xml, cat["slug"])
                    items = feed.parse(xml)
                    self.assertEqual(len(items), cat["per_run"])
                    self.assertIn("ı", xml)
                    self.assertIn(f"{self.SITE}/makale/{cat['slug']}/rss.xml", xml)
                self.assertTrue(any("Yıldönümü olayı: 1941" in m for m in pool.seen))
            finally:
                os.chdir(cwd)

    def test_rolling_window_dedup_and_aging(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_once(tmp, self.NOW)
            run2, _ = self.run_once(tmp, self.NOW + timedelta(hours=12), previous=self.reader(tmp))
            run3, _ = self.run_once(tmp, self.NOW + timedelta(hours=24), previous=self.reader(tmp))
            cat = config.CATEGORIES[0]
            items = feed.parse(Path(tmp, "makale", cat["slug"], "rss.xml").read_text(encoding="utf-8"))
            self.assertEqual(len(items), 6)   # 3 çalışma x 2 makale
            self.assertEqual([i["pub"] for i in items], sorted((i["pub"] for i in items), reverse=True))
            pids = [i["guid"].split("-")[1] for i in items]
            self.assertEqual(len(set(pids)), 6)
            tarih = feed.parse(Path(tmp, "makale/tarih-ve-olaylar/rss.xml").read_text(encoding="utf-8"))
            self.assertEqual(len(tarih), 6)
            # 4. çalışma 47 saat sonra (pencere sınırından uzak): 36 saatten eski öğeler çıkar
            self.run_once(tmp, self.NOW + timedelta(hours=47), previous=self.reader(tmp))
            items = feed.parse(Path(tmp, "makale", cat["slug"], "rss.xml").read_text(encoding="utf-8"))
            cutoff = self.NOW + timedelta(hours=47) - timedelta(hours=config.FEED_AGE_HOURS)
            self.assertTrue(all(i["pub"] >= cutoff for i in items))
            self.assertEqual(len(items), 6)  # 36 saatlik pencerede +12 ve +24 çalışmaları (4 öğe) + 47. saatin 2 yeni öğesi

    def test_previously_used_page_ids_are_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            run1, _ = self.run_once(tmp, self.NOW)
            ids1 = {int(i["guid"].split("-")[1]) for c in config.CATEGORIES
                    for i in feed.parse(Path(tmp, "makale", c["slug"], "rss.xml").read_text(encoding="utf-8"))}
            self.assertIn(1001, run1.used_ids)  # FakeWiki her çalışmada 1001'i de aday gösterir
            self.assertIn(1001, ids1)           # ilk çalışmada bir kez kullanıldı
            self.run_once(tmp, self.NOW + timedelta(hours=12), previous=self.reader(tmp))
            count = sum(1 for c in config.CATEGORIES
                        for i in feed.parse(Path(tmp, "makale", c["slug"], "rss.xml").read_text(encoding="utf-8"))
                        if i["guid"].startswith("wpr-1001-"))
            self.assertEqual(count, 1)          # ikinci çalışmada yeniden üretilmedi

    def test_tarihte_bugun_only_todays_events_and_24h_window(self):
        cat = next(c for c in config.CATEGORIES if c["slug"] == "tarihte-bugun")
        with tempfile.TemporaryDirectory() as tmp:
            pool = FakePool()
            run, _ = self.run_once(tmp, self.NOW, pool=pool)
            items = self.reader(tmp)(cat)
            self.assertTrue(1 <= len(items) <= 10)
            prompts = [m for m in pool.seen if "Kategori: Tarihte Bugün" in m]
            self.assertEqual(len(prompts), cat["per_run"])
            self.assertTrue(all("Yıldönümü olayı" in m for m in prompts))   # her makale bugünün olayından kurulur
            run2, _ = self.run_once(tmp, self.NOW + timedelta(hours=12), previous=self.reader(tmp))
            run3, _ = self.run_once(tmp, self.NOW + timedelta(hours=30), previous=self.reader(tmp))
            old = {i["guid"] for i in items}
            now_items = self.reader(tmp)(cat)
            self.assertFalse(old & {i["guid"] for i in now_items})       # 24 saatten eski öğeler kalmadı

    def test_failure_keeps_previous_items_and_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_once(tmp, self.NOW)
            later = self.NOW + timedelta(days=5)
            run, (report, empty) = self.run_once(tmp, later, FakePool(fail=True), previous=self.reader(tmp))
            self.assertEqual(empty, [])
            cat = config.CATEGORIES[0]
            xml = Path(tmp, "makale", cat["slug"], "rss.xml").read_text(encoding="utf-8")
            feed.validate(xml)
            self.assertEqual(len(feed.parse(xml)), 2)  # yeni yok -> eski öğe yaşına bakılmadan korunur

    def test_failure_without_previous_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, (report, empty) = self.run_once(tmp, self.NOW, FakePool(fail=True))
            self.assertEqual(len(empty), len(config.CATEGORIES))
            self.assertEqual(list(Path(tmp).rglob("*.xml")), [])  # öğesiz akış yazılmaz

    def test_one_category_failure_does_not_stop_others(self):
        pool = FakePool()
        orig = pool.complete

        def flaky(messages, avoid=()):
            if "Kategori: Din ve İnanç" in messages[1]["content"]:
                raise RuntimeError("beklenmedik")
            return orig(messages, avoid)

        pool.complete = flaky
        with tempfile.TemporaryDirectory() as tmp:
            _, (report, empty) = self.run_once(tmp, self.NOW, pool)
            self.assertEqual(empty, ["Din ve İnanç"])
            self.assertEqual(sum(1 for _, new, _ in report if new), len(config.CATEGORIES) - 1)

    def test_invalid_output_never_written(self):
        class BadPool(FakePool):
            def complete(self, messages, avoid=()):
                return make_raw().replace("ş", "ÅŸ"), "fake"

        with tempfile.TemporaryDirectory() as tmp:
            _, (report, empty) = self.run_once(tmp, self.NOW, BadPool())
            self.assertEqual(len(empty), len(config.CATEGORIES))
            self.assertEqual(list(Path(tmp).rglob("*.xml")), [])


class TestOffline(unittest.TestCase):
    """Yapay zekâsız yerel derleme."""

    def setUp(self):  # test metinleri kısadır; gerçek (uzun) sınır ayrıca test_production_limits_are_long ile denetlenir
        self._min = config.MIN_WORDS
        config.MIN_WORDS = 700

    def tearDown(self):
        config.MIN_WORDS = self._min

    def test_production_limits_are_long(self):
        self.assertGreaterEqual(self._min, 1200)
        self.assertGreaterEqual(config.MAX_WORDS, 6000)
        self.assertGreaterEqual(config.OFFLINE_SOURCE_CHARS, 60000)

    @staticmethod
    def wiki_text(sections=5, per=3):
        def para(h, i):
            return (f"{h} konusunun {i}. yönü, uzun yıllar boyunca araştırmacıların ilgisini çekmiş ve çeşitli çalışmalara konu olmuştur. "
                    f"Bu dönemde yapılan gözlemler, {i} numaralı bulguların beklenenden daha geniş bir etkisi olduğunu göstermiştir. "
                    f"Kaynaklarda anlatıldığına göre gelişmeler adım adım ilerlemiş ve her aşamada yeni sorular ortaya çıkmıştır. "
                    f"Sonraki kuşaklar ise bu birikimi düzenleyerek daha anlaşılır bir bütün hâline getirmiştir.")
        out = ["Deneme Konusu (Arapça: مثال; d. 1850), farklı toplumların yaşamını etkilemiş önemli bir kavramdır. "
               "Kavram hem günlük hayatta hem de bilimsel tartışmalarda sıkça anılır ve birçok alanla ilişkilidir.", ""]
        for n in range(sections):
            h = f"Bölüm {chr(65 + n)} Ayrıntıları"
            out += [f"== {h} ==", ""]
            for i in range(per):
                out += [para(h, i + 1), "", "Kısa satır", ""]
        out += ["== Kaynakça ==", "Bu kaynak satırı yeterince uzundur ama atlanmalıdır, çünkü kaynakça bölümüdür."]
        return "\n".join(out)

    CAT = config.CATEGORIES[0]

    def src(self, **kw):
        return dict({"title": "Deneme", "url": "https://tr.wikipedia.org/wiki/Deneme", "text": self.wiki_text()}, **kw)

    @staticmethod
    def build(lead, heads, per=4, kids=None):
        def para(h, i):
            return (f"{h} konusunda {i}. gelişme, uzun yıllar boyunca araştırmacıların ilgisini çekmiş ve çeşitli çalışmalara konu olmuştur. "
                    f"Bu dönemde yapılan gözlemler, {i} numaralı bulguların beklenenden daha geniş bir etkisi olduğunu göstermiştir. "
                    f"Kaynaklarda anlatıldığına göre gelişmeler adım adım ilerlemiş ve her aşamada yeni sorular ortaya çıkmıştır. "
                    f"Sonraki kuşaklar ise bu birikimi düzenleyerek daha anlaşılır bir bütün hâline getirmiştir.")
        out = [lead, ""]
        for h in heads:
            out += [f"== {h} ==", ""] + sum(([para(h, i + 1), ""] for i in range(per)), [])
            for k in (kids or {}).get(h, []):
                out += [f"=== {k} ===", ""] + sum(([para(k, i + 1), ""] for i in range(per)), [])
        return "\n".join(out)

    def assert_hierarchy(self, art, cat=None):
        kinds = [b[0] for b in art["blocks"]]
        self.assertEqual(kinds[0], "p")                                  # giriş başlıksız
        self.assertFalse({"h1", "h4", "h5", "h6"} & set(kinds))         # H1 yalnızca makale başlığı
        self.assertGreaterEqual(kinds.count("h2"), 3)
        seen_h2, heads = False, []
        for i, b in enumerate(art["blocks"]):
            if b[0] == "h2":
                seen_h2 = True
            if b[0] == "h3":
                self.assertTrue(seen_h2)                                 # H3, H2'den önce gelmez
            if b[0] in ("h2", "h3"):
                self.assertEqual(art["blocks"][i + 1][0], "p")           # her başlığın altında içerik var
                self.assertLessEqual(len(b[1]), 60)
                heads.append(article.tr_lower(b[1]))
        self.assertEqual(len(heads), len(set(heads)))                    # başlıklar birbirinden farklı
        for i, k in enumerate(kinds):                                    # tek başına H3 (gereksiz alt başlık) yok
            if k == "h2":
                j = i + 1
                n = 0
                while j < len(kinds) and kinds[j] != "h2":
                    n += kinds[j] == "h3"
                    j += 1
                self.assertIn(n, (0, 2, 3, 4))
        if cat:
            self.assertNotIn(article.tr_lower(cat["name"]), article.tr_lower(art["title"]))

    def test_seo_titles_follow_hierarchy_and_style(self):
        cases = [
            ("Nikola Tesla", "Nikola Tesla (d. 10 Temmuz 1856 – ö. 7 Ocak 1943), Sırp asıllı mucit ve mühendistir. "
             "Nikola Tesla alternatif akım çalışmalarıyla tanınır.", ["Erken yaşamı", "İcatları", "Ölümü", "Mirası"]),
            ("Göbeklitepe", "Göbeklitepe, Şanlıurfa'da bulunan tarih öncesi bir tören yeridir. Göbeklitepe en eski anıtsal "
             "yapılardan biri sayılır.", ["Tarihçe", "Arkeolojik önemi", "Yapılar", "Koruma", "Keşfi"]),
            ("Safran", "Safran, çiğdem bitkisinin kurutulmuş stigmalarından elde edilen bir baharattır. Safran en pahalı "
             "baharatlar arasındadır; safran üretimi emek ister. Safran ürünleri geniş kullanılır.",
             ["Yetiştiriciliği", "Ekonomik önemi", "Kullanım alanları", "Sağlık etkileri", "Tarihçe"]),
        ]
        for title, lead, heads in cases:
            art = offline.compose(self.CAT, self.src(title=title, text=self.build(lead, heads)), [])
            self.assertTrue(config.SEO_TITLE_MIN <= len(art["title"]) <= config.SEO_TITLE_MAX, art["title"])
            self.assertTrue(art["title"].startswith(title[:5]), art["title"])    # odak anahtar kelime başta
            self.assertIn(article.tr_lower(art["keywords"][0]), article.tr_lower(art["desc"]))
            self.assertTrue(config.META_MIN <= len(art["desc"]) <= config.META_MAX)
            self.assert_hierarchy(art, self.CAT)

    def test_heading_cleanup_merges_duplicates_and_lone_subheadings(self):
        lead = "Örnek Şehir, bir ülkenin önemli kentlerinden biridir. Örnek Şehir pek çok ziyaretçi çeker."
        text = self.build(lead, ["Tarihçe", "Tarihçe", "Yapılar", "Nüfus"],
                          kids={"Yapılar": ["Tek alt başlık"], "Nüfus": ["Genç nüfus", "Yaşlı nüfus", "Genç nüfus"]})
        art = offline.compose(self.CAT, self.src(title="Örnek Şehir", text=text), [])
        heads = [b[1] for b in art["blocks"] if b[0] in ("h2", "h3")]
        self.assertNotIn("Tek Alt Başlık", heads)       # kardeşsiz H3 kaldırıldı
        self.assertEqual(heads.count("Tarihçe"), 1)      # tekrar eden başlık birleştirildi
        self.assertEqual(heads.count("Genç Nüfus"), 1)
        self.assert_hierarchy(art, self.CAT)

    def test_title_has_no_category_or_artificial_prefix(self):
        for cat in config.CATEGORIES:
            art = offline.compose(cat, self.src(title="Kısa Konu"), [])
            for bad in ("Kimdir", "Temel Bilgiler", "Hakkında", cat["name"]):
                self.assertNotIn(bad, art["title"])

    TECH = next(c for c in config.CATEGORIES if c["slug"] == "yapay-zeka")

    def test_tech_titles_are_50_to_60_chars_and_start_with_keyword(self):
        lead = ("Python, genel amaçlı ve yüksek düzeyli bir programlama dilidir. Python okunabilir sözdizimiyle tanınır "
                "ve yazılım dünyasında geniş biçimde kullanılır.")
        heads = ["Tarihçe", "Sözdizimi ve anlambilim", "Kütüphaneler", "Sürümler", "Kullanım alanları"]
        seen = set()
        for pid in range(40):
            art = offline.compose(self.TECH, self.src(title="Python", pageid=pid, text=self.build(lead, heads)), [])
            self.assertTrue(config.SEO_TITLE_MIN <= len(art["title"]) <= config.SEO_TITLE_MAX, art["title"])
            self.assertTrue(art["title"].startswith("Python"), art["title"])
            self.assertEqual(art["title"].count(" ve "), 1, art["title"])   # "ve ... ve" çifti yok
            self.assertNotIn("üzerine", art["title"].lower())   # hiçbir başlıkta "X üzerine" kalıbı yok
            seen.add((art["title"].count(","), ":" in art["title"]))
        self.assertGreater(len(seen), 1)   # tek bir başlık kalıbı tekrarlanmıyor

    def test_no_ustune_titles_in_any_category(self):
        lead = ("Örnek Konu, ansiklopedik bir maddedir. Örnek Konu pek çok kaynakta ele alınır ve geniş biçimde "
                "tanınır.")
        heads = ["Tarihçe", "Özellikler", "Kullanım alanları", "Sürümler", "Etkisi"]
        for cat in config.CATEGORIES:
            for pid in range(12):
                try:
                    art = offline.compose(cat, self.src(title="Örnek Konu", pageid=pid, text=self.build(lead, heads)), [])
                except article.ArticleError:
                    continue
                self.assertFalse(article.has_ustune(art["title"]), art["title"])

    def test_prophet_articles_are_never_composed(self):
        lead = "Örnek Kişi, eski bir anlatıda geçen bir kişidir. Örnek Kişi birçok kaynakta anılır."
        for title in ("Muhammed", "Hz. Muhammed", "İsa", "Nuh", "Davud", "Yusuf (peygamber)", "İslam peygamberleri"):
            with self.assertRaises(article.ArticleError, msg=title):
                offline.compose(self.CAT, self.src(title=title, text=self.build(lead, ["A", "B", "C"])), [])
        with self.assertRaises(article.ArticleError):   # ilk cümlesi "... peygamberdir" olan madde
            offline.compose(self.CAT, self.src(title="Örnek Kişi", text=self.build(
                "Örnek Kişi, bir peygamberdir. Örnek Kişi birçok kaynakta anılır.", ["A", "B", "C"])), [])

    def test_prophet_and_ustune_helpers(self):
        for t in ("Muhammed", "Hz. Muhammed", "Âdem", "İbrahim: Çedorlaomer ve Yahudilikte", "Nuh'un Hayatı ve Mirası"):
            self.assertTrue(article.is_prophet(t), t)
        for t in ("Yunus Emre", "Musa Anter", "Kanuni Sultan Süleyman", "Python"):
            self.assertFalse(article.is_prophet(t), t)
        self.assertTrue(article.has_ustune("Muhammed Üzerine: Doğum Tarihi"))
        self.assertFalse(article.has_ustune("Python: Tarihçe ve Sürümler"))

    def test_tech_title_rejected_when_it_cannot_reach_50(self):
        lead = "Kısa, bir örnek maddedir. Kısa maddesi sınama içindir."
        with self.assertRaises(article.ArticleError):
            offline.compose(self.TECH, self.src(title="Kısa", text=self.build(lead, ["A", "B", "C"])), [])

    def test_genitive_suffix_harmony(self):
        g = offline._genitive
        self.assertEqual(g("Nikola Tesla", True), "Nikola Tesla'nın")
        self.assertEqual(g("Devlet Bahçeli", True), "Devlet Bahçeli'nin")
        self.assertEqual(g("Mustafa Kemal Atatürk", True), "Mustafa Kemal Atatürk'ün")
        self.assertEqual(g("Safran", False), "Safranın")
        self.assertEqual(g("Yaprak", False), "Yaprağın")

    def test_compose_structure_and_limits(self):
        art = offline.compose(self.CAT, self.src(), [])
        kinds = [b[0] for b in art["blocks"]]
        self.assertEqual(kinds[0], "p")
        self.assertEqual(kinds.count("h2"), 5)
        self.assertTrue(config.META_MIN <= len(art["desc"]) <= config.META_MAX)
        self.assertTrue(config.SEO_TITLE_MIN <= len(art["title"]) <= config.SEO_TITLE_MAX)
        self.assertNotIn("Kaynakça", [b[1] for b in art["blocks"]])
        self.assertNotIn("مثال", " ".join(b[1] for b in art["blocks"] if b[0] == "p"))
        self.assertNotIn("Kısa satır", " ".join(b[1] for b in art["blocks"]))
        n = sum(len(article.words(b[1])) for b in art["blocks"] if b[0] == "p")
        self.assertTrue(config.MIN_WORDS <= n <= config.MAX_WORDS)
        self.assertEqual(len(art["keywords"]), 2)
        for b in art["blocks"]:
            if b[0] == "p":
                self.assertLessEqual(len(article.words(b[1])), 120)

    def test_too_short_or_few_sections_rejected(self):
        with self.assertRaises(article.ArticleError):
            offline.compose(self.CAT, self.src(text=self.wiki_text(sections=5, per=1)), [])
        with self.assertRaises(article.ArticleError):
            offline.compose(self.CAT, self.src(text=self.wiki_text(sections=2, per=8)), [])

    def test_duplicate_title_and_today_intro(self):
        with self.assertRaises(article.ArticleError):
            offline.compose(self.CAT, self.src(), ["Deneme'nin Hayatı ve Katkıları"])
        art = offline.compose(self.CAT, self.src(today="Bugün 7 Aralık. Yıldönümü olayı: 1941 – Örnek bir olay"), [])
        self.assertTrue(art["blocks"][0][1].startswith("Bugün 7 Aralık. Tarihte bugün: 1941"))

    def test_long_section_count_capped(self):
        art = offline.compose(self.CAT, self.src(text=self.wiki_text(sections=24, per=2)), [])
        self.assertLessEqual([b[0] for b in art["blocks"]].count("h2"), offline.MAX_H2)

    def test_pipeline_runs_without_any_llm(self):
        class W(FakeWiki):
            def fetch_source(self, pid, person=False):
                return dict(TestOffline().src(), pageid=pid, title=f"{VOC[pid % len(VOC)]} {VOC[pid // len(VOC) % len(VOC)]} {pid}", url=f"https://tr.wikipedia.org/?curid={pid}")

        for c in config.CATEGORIES:   # sahte maddeler kategorilerle ilgili değil: konu süzgeci bu testte kapalı
            self.addCleanup(c.__setitem__, "require", c.get("require"))
            c["require"] = None
        with tempfile.TemporaryDirectory() as tmp:
            run = Run(offline.OfflinePool(), now=TestPipeline.NOW, site=TestPipeline.SITE, load_previous=lambda c: [],
                      wiki_api=W(), rng=random.Random(3), writer=offline.compose)
            report, empty = run.run(tmp)
            self.assertEqual(empty, [])
            files = list(Path(tmp).rglob("rss.xml"))
            self.assertEqual(len(files), len(config.CATEGORIES))
            self.assertIn("CC BY-SA 4.0", files[0].read_text(encoding="utf-8"))

    def test_main_without_keys_uses_offline_mode(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(llm.build_providers(), [])


if __name__ == "__main__":
    unittest.main()
