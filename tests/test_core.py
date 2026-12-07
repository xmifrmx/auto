"""Çevrimdışı testler: ağ ve gerçek API kullanılmaz."""
import os
import random
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from src import article, config, feed, http, llm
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


def make_raw(w1="Çınar", w2="Güneş", w3="Ördek", body=None):
    return (f"BAŞLIK: {w1} {w2} {w3}\n"
            f"AÇIKLAMA: {w1} ve {w2} hakkında sade ve okunabilir bir değerlendirme; {w3} bağlamında "
            f"temel bilgileri ve önemli sonuçları bir araya getiriyoruz.\n"
            f"ANAHTAR KELİME: {w1}, {w2}, {w3}\nMETİN:\n" + (body or BODY.format(w1=article.tr_lower(w1))))


SRC = {"title": "Deneme", "url": "https://tr.wikipedia.org/wiki/Deneme?x=1&y=2",
       "text": " ".join(VOC) + " " + " ".join(w.lower() for w in VOC)}


class Base(unittest.TestCase):
    def setUp(self):
        self._min = config.MIN_WORDS
        config.MIN_WORDS = 60

    def tearDown(self):
        config.MIN_WORDS = self._min


class TestConfig(unittest.TestCase):
    def test_thirteen_categories_and_slugs(self):
        slugs = [c["slug"] for c in config.CATEGORIES]
        self.assertEqual(len(slugs), 13)
        self.assertEqual(len(set(slugs)), 13)
        for forbidden in ("nostalji", "tarihte-bugun", "tumu"):
            self.assertNotIn(forbidden, slugs)
        self.assertIn("teknoloji-ve-uygulamali-bilimler", slugs)
        self.assertIn("saglik-ve-tip", slugs)
        for c in config.CATEGORIES:
            self.assertRegex(c["slug"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertGreaterEqual(len(c["seeds"]), 10)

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
        self.assertIn("x=1&amp;y=2", html)  # kaçışlı bağlantı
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
            self.check(make_raw(), titles=["Çınar Güneş Ördek"])

    def test_markdown_noise_stripped(self):
        art = self.check(make_raw(body=BODY.format(w1="çınar").replace("basit", "**basit**")))
        self.assertNotIn("*", article.to_html(art["blocks"], SRC))

    def test_dotted_i_labels(self):
        self.check(make_raw().replace("ANAHTAR KELİME:", "Anahtar Kelime:").replace("BAŞLIK:", "**Başlık:**"))
        self.check(make_raw().replace("ANAHTAR KELİME:", "ANAHTAR KELIME:"))


def resp(text, finish="stop"):
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}]}


class TestLLM(unittest.TestCase):
    ENV = {"GITHUB_MODELS_TOKEN": "t"}

    def pool(self, env=None, **kw):
        return llm.LLMPool(llm.build_providers(self.ENV if env is None else env), sleep=lambda s: None, **kw)

    def test_no_token_and_no_external_keys(self):
        self.assertEqual(self.pool({"GITHUB_MODELS_TOKEN": "  "}).providers, [])
        self.assertEqual(self.pool({"GEMINI_API_KEY": "x", "GROQ_API_KEY": "y"}).providers, [])
        with self.assertRaises(llm.LLMUnavailable):
            self.pool({}).complete([])
        for path in ("src", ".github", "README.md"):
            for f in (ROOT / path).rglob("*") if (ROOT / path).is_dir() else [ROOT / path]:
                if f.is_file() and f.suffix in (".py", ".yml", ".md"):
                    txt = f.read_text(encoding="utf-8")
                    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"):
                        self.assertNotIn(name, txt, f"{f} içinde {name}")

    def test_three_models_in_order(self):
        self.assertEqual([p.name for p in self.pool().providers],
                         ["github-llama-3.3-70b", "github-llama-4-maverick", "github-llama-4-scout"])

    def test_failover_on_quota_and_disable(self):
        pool = self.pool()
        calls = []

        def fake(url, payload, headers, timeout=0):
            calls.append(payload["model"])
            if "3.3" in payload["model"]:
                raise http.HttpError(429, "quota", 1)
            return resp("merhaba")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([]), ("merhaba", "github-llama-4-maverick"))
            first = len(calls)
            self.assertEqual(first, 4)  # ilk model 3 deneme + ikinci model 1
            pool.complete([])
            self.assertEqual(len(calls), first + 1)  # ilk model artık atlanıyor
        self.assertTrue(pool.providers[0].disabled)

    def test_auth_error_disables_immediately(self):
        pool = self.pool()

        def fake(url, payload, headers, timeout=0):
            if "3.3" in payload["model"]:
                raise http.HttpError(401, "bad")
            return resp("tamam")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([])[1], "github-llama-4-maverick")
        self.assertIn("401", pool.providers[0].disabled)

    def test_truncated_invalid_and_timeout_fall_through(self):
        pool = self.pool()

        def fake(url, payload, headers, timeout=0):
            if "3.3" in payload["model"]:
                return resp("yarım", finish="length")
            if "Maverick" in payload["model"]:
                return {"unexpected": 1}
            return resp("<think>iç ses</think>sonuç")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([]), ("sonuç", "github-llama-4-scout"))
        self.assertFalse(pool.providers[0].disabled)  # içerik hatası modeli kapatmaz

    def test_timeout_then_next(self):
        pool = self.pool()

        def fake(url, payload, headers, timeout=0):
            if "3.3" in payload["model"]:
                raise http.HttpError(-1, "timeout")
            return resp("ok")

        with mock.patch.object(http, "post_json", fake):
            self.assertEqual(pool.complete([])[1], "github-llama-4-maverick")

    def test_avoid_order_and_call_cap(self):
        pool = self.pool(max_calls=2)
        with mock.patch.object(http, "post_json", lambda *a, **k: resp("x")):
            self.assertEqual(pool.complete([], avoid={"github-llama-3.3-70b"})[1], "github-llama-4-maverick")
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
                self.assertEqual(len(files), 13)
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
            self.assertEqual(len(items), 3)
            self.assertEqual([i["pub"] for i in items], sorted((i["pub"] for i in items), reverse=True))
            pids = [i["guid"].split("-")[1] for i in items]
            self.assertEqual(len(set(pids)), 3)
            tarih = feed.parse(Path(tmp, "makale/tarih-ve-olaylar/rss.xml").read_text(encoding="utf-8"))
            self.assertEqual(len(tarih), 4)
            # 4. çalışma 48 saat sonra: 36 saatten eski öğeler çıkar
            self.run_once(tmp, self.NOW + timedelta(hours=48), previous=self.reader(tmp))
            items = feed.parse(Path(tmp, "makale", cat["slug"], "rss.xml").read_text(encoding="utf-8"))
            cutoff = self.NOW + timedelta(hours=48) - timedelta(hours=config.FEED_AGE_HOURS)
            self.assertTrue(all(i["pub"] >= cutoff for i in items))
            self.assertEqual(len(items), 3)  # 36 saatlik pencerede 3 çalışma (+12, +24 ve +48'in yenisi hariç) kalır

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

    def test_failure_keeps_previous_items_and_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_once(tmp, self.NOW)
            later = self.NOW + timedelta(days=5)
            run, (report, empty) = self.run_once(tmp, later, FakePool(fail=True), previous=self.reader(tmp))
            self.assertEqual(empty, [])
            cat = config.CATEGORIES[0]
            xml = Path(tmp, "makale", cat["slug"], "rss.xml").read_text(encoding="utf-8")
            feed.validate(xml)
            self.assertEqual(len(feed.parse(xml)), 1)  # yeni yok -> eski öğe yaşına bakılmadan korunur

    def test_failure_without_previous_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, (report, empty) = self.run_once(tmp, self.NOW, FakePool(fail=True))
            self.assertEqual(len(empty), 13)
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
            self.assertEqual(sum(1 for _, new, _ in report if new), 12)

    def test_invalid_output_never_written(self):
        class BadPool(FakePool):
            def complete(self, messages, avoid=()):
                return make_raw().replace("ş", "ÅŸ"), "fake"

        with tempfile.TemporaryDirectory() as tmp:
            _, (report, empty) = self.run_once(tmp, self.NOW, BadPool())
            self.assertEqual(len(empty), 13)
            self.assertEqual(list(Path(tmp).rglob("*.xml")), [])


if __name__ == "__main__":
    unittest.main()
