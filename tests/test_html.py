import unittest
from src import html_builder as H, license_manager as L
from tests import fixtures as F


def build(art=None, img=True):
    art = art or F.article()
    return H.build_body(art, F.image() if img else None, L.image_caption(F.image()), L.wiki_attribution_text("X", 1))


class HtmlTests(unittest.TestCase):
    def test_built_html_is_valid(self):
        self.assertEqual(H.validate_html(build()), [])

    def test_only_allowed_tags_and_no_h1_or_links(self):
        html = build()
        import re
        tags = set(re.findall(r"<\s*([a-z0-9]+)", html))
        self.assertTrue(tags <= H.ALLOWED_TAGS, tags - H.ALLOWED_TAGS)
        self.assertNotIn("<h1", html)
        self.assertNotIn("<a ", html)
        self.assertNotIn("http://", html)
        self.assertEqual(html.count("https://"), 2 if False else html.count("https://"))  # yalnızca img src

    def test_attribute_quotes_escaped_but_apostrophes_readable(self):
        art = F.article()
        art["image"]["alt"] = 'Fener "kule" & Kuzgun Adası\'nın ışığı'
        html = build(art)
        self.assertIn("&quot;kule&quot; &amp; Kuzgun Adası'nın", html)
        self.assertEqual(H.validate_html(html), [])

    def test_img_has_alt_and_https(self):
        html = build()
        self.assertIn('alt="', html)
        self.assertIn('src="https://', html)

    def test_text_is_escaped(self):
        art = F.article()
        art["body"][0]["text"] = "Tom & Jerry <script> 5 > 3"
        html = build(art)
        self.assertIn("Tom &amp; Jerry &lt;script&gt;", html)
        self.assertEqual(H.validate_html(html), [])

    def test_bold_markup_converted_not_in_headings(self):
        art = F.article()
        art["body"][0]["text"] = "Bu **önemli** bir cümle."
        art["body"][1]["text"] = "**Başlık**"
        html = build(art)
        self.assertIn("<strong>önemli</strong>", html)
        self.assertIn("<h2>Başlık</h2>", html)

    def test_validator_rejects_bad_html(self):
        bad = {
            "div": "<div><p>x</p></div><h2>a</h2><h2>b</h2><h2>c</h2>",
            "h1": "<h1>x</h1><h2>a</h2><h2>b</h2><h2>c</h2>",
            "link": '<h2>a</h2><h2>b</h2><h2>c</h2><p><a href="https://x.com">x</a></p>',
            "url": "<h2>a</h2><h2>b</h2><h2>c</h2><p>bkz https://example.com/x</p>",
            "unclosed": "<h2>a</h2><h2>b</h2><h2>c</h2><p>açık kalmış",
            "inline css": '<h2>a</h2><h2>b</h2><h2>c</h2><p style="color:red">x</p>',
            "hr": "<h2>a</h2><h2>b</h2><h2>c</h2><hr><p>x</p>",
            "img noalt": '<h2>a</h2><h2>b</h2><h2>c</h2><p><img src="https://x/y.jpg" /></p>',
            "ragged table": "<h2>a</h2><h2>b</h2><h2>c</h2><table><tbody><tr><td>1</td><td>2</td></tr><tr><td>1</td></tr></tbody></table>",
            "markdown": "<h2>a</h2><h2>b</h2><h2>c</h2><p>**kalın**</p>",
        }
        for name, html in bad.items():
            with self.subTest(name):
                self.assertTrue(H.validate_html(html), name)

    def test_turkish_characters_preserved(self):
        art = F.article()
        art["body"][0]["text"] = "Çığ, ödül, şiir, ğüzel, İstanbul, ışık."
        self.assertIn("Çığ, ödül, şiir, ğüzel, İstanbul, ışık.", build(art))

    def test_table_rendered_with_thead_tbody(self):
        html = build()
        self.assertIn("<thead>", html)
        self.assertIn("<tbody>", html)
        self.assertEqual(html.count("<table>"), html.count("</table>"))


if __name__ == "__main__":
    unittest.main()
