import unittest

from src import config, news, sanitize

META = ["Editör : Metin Karip", "Editör Metin Karip", "Yayınlanma :", "13.06.2026 16:15", "13.06.2026 - 16:15", "13 Haziran 2026 16:15",
        "18 dakika okuma süresi", "Güncelleme Tarihi: 13.06.2026", "Fotoğraf: AA", "Haber Merkezi", "Paylaş", "A- A+", "16:15",
        "https://example.com/a", "Muhabir : Ali Veli"]
REAL = ["Yazar Ali Kaya yeni kitabını bugün düzenlenen törenle okurlarla buluşturdu.",
        "Editör masasına gelen bilgilere göre yangın saat 16:15 sıralarında başladı ve kısa sürede söndürüldü.",
        "Rüyada salça kutusu görmek, rızka ve geçim imkânlarına işaret eder.", "Tarih boyunca bu bölgede pek çok medeniyet yaşadı."]


class SanitizeTests(unittest.TestCase):
    def test_metadata_detected(self):
        self.assertEqual([x for x in META if not sanitize.is_meta_line(x)], [])

    def test_real_sentences_kept(self):
        self.assertEqual([x for x in REAL if sanitize.is_meta_line(x)], [])

    def test_inline_metadata_removed(self):
        t = sanitize.clean_inline("Ekipler gitti. Yayınlanma : 13.06.2026 16:15 18 dakika okuma süresi Yaralılar kaldırıldı.")
        self.assertEqual(t, "Ekipler gitti. Yaralılar kaldırıldı.")

    def test_clean_text_multiline(self):
        t = sanitize.clean_text("Editör : Ad Soyad\nYayınlanma :\n13.06.2026 16:15\n18 dakika okuma süresi\n" + REAL[2])
        self.assertEqual(t, REAL[2])

    def test_blogger_figure_markup(self):
        h = sanitize.figure_html("https://x.test/a b.jpg", 'Başlık "x"', 1200, 675)
        self.assertIn('class="separator"', h)
        self.assertIn("text-align:center", h)
        self.assertIn("margin:0 auto", h)
        self.assertIn("width:100%;max-width:1280px", h)
        self.assertIn('data-original-width="1200"', h)
        self.assertNotIn("a b.jpg", h)   # boşluklu adres kodlanır


class NewsHtmlTests(unittest.TestCase):
    SRC = {"url": "https://x.test/a", "image": "https://cdn.x/a.jpg", "image_w": 1200, "image_h": 675, "video": ""}

    def test_news_html_drops_metadata_blocks(self):
        out = news.to_html([["p", "Giriş cümlesi burada yer alıyor ve haberi anlatıyor."], ["p", "Editör : Ad Soyad"],
                            ["p", "Yayınlanma : 13.06.2026 16:15"], ["p", "18 dakika okuma süresi"], ["h2", "Ara başlık"],
                            ["p", "Devam eden paragraf haberin ayrıntılarını veriyor ve sürüyor."]], self.SRC, "Başlık")
        self.assertNotRegex(out, r"Editör|Yayınlanma|okuma süresi")
        self.assertIn('class="separator"', out)
        self.assertEqual(out.count("<p>"), 2)   # yalnızca iki gerçek paragraf kalır

    def test_build_source_strips_metadata(self):
        item = {"title": "T", "link": "https://x.test/a", "desc": "Editör : Ad Soyad\nYayınlanma : 13.06.2026 16:15",
                "body": "", "image": ""}
        page = {"text": "Haber metni burada başlıyor ve devam ediyor. " * 40 + "\n\n18 dakika okuma süresi", "desc": ""}
        src = news.build_source(item, page)
        self.assertIsNotNone(src)
        self.assertNotRegex(src["text"], r"Editör|Yayınlanma|okuma süresi")


if __name__ == "__main__":
    unittest.main()
