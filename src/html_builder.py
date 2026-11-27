"""Blogger uyumlu HTML üretimi ve doğrulaması.

Yapay zekâ ham HTML yazmaz; yapılandırılmış bloklar üretir (p, h2, h3, ul, ol, table, quote). HTML'yi bu modül
üretir, böylece etiketler her zaman doğru kapanır ve içerik her zaman kaçırılır (escape).

İzinli etiketler: h2 h3 p strong ul ol li table thead tbody tr th td blockquote img
Yasak: h1, div, span, a (dış bağlantı), hr, inline CSS, makale metninde URL.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser

ALLOWED_TAGS = {"h2", "h3", "p", "strong", "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td",
                "blockquote", "img"}
IMG_ATTRS = {"src", "alt", "title", "width", "height"}
BLOCK_TYPES = {"p", "h2", "h3", "ul", "ol", "table", "quote"}
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_URL = re.compile(r"(?i)(https?://|www\.)\S+")


def inline(text: str) -> str:
    t = html.escape(" ".join((text or "").split()), quote=False)
    t = _BOLD.sub(r"<strong>\1</strong>", t)
    return t.replace("**", "")


def plain(text: str) -> str:
    """Biçim işaretlerini kaldırır (başlıklar ve metin analizi için)."""
    return " ".join((text or "").replace("**", "").split())


def _attr(v: str) -> str:
    """Öznitelik değeri: yalnızca & < > " kaçırılır (kesme işareti okunabilir kalır)."""
    return (" ".join((v or "").split()).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _render_block(b: dict) -> str:
    t = b["type"]
    if t in ("h2", "h3"):
        return f"<{t}>{html.escape(plain(b['text']), quote=False)}</{t}>"
    if t == "p":
        return f"<p>{inline(b['text'])}</p>"
    if t in ("ul", "ol"):
        items = "\n".join(f"<li>{inline(i)}</li>" for i in b["items"])
        return f"<{t}>\n{items}\n</{t}>"
    if t == "quote":
        return f"<blockquote><p>{inline(b['text'])}</p></blockquote>"
    if t == "table":
        head = "".join(f"<th>{inline(h)}</th>" for h in b["headers"])
        rows = "\n".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in b["rows"])
        return f"<table>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{rows}\n</tbody>\n</table>"
    raise ValueError(f"bilinmeyen blok türü: {t}")


def image_html(image: dict, meta: dict, caption: str) -> str:
    dims = ""
    if image.get("width") and image.get("height"):
        dims = f' width="{int(image["width"])}" height="{int(image["height"])}"'
    return (f'<p><img alt="{_attr(meta["alt"])}" src="{_attr(image["url"])}" title="{_attr(meta["title"])}"{dims} /></p>\n'
            f"<p>{html.escape(caption, quote=False)}</p>")


def build_body(article: dict, image: dict | None, image_caption: str, attribution: str) -> str:
    out = []
    for i, b in enumerate(article["body"]):
        out.append(_render_block(b))
        if i == 0 and image:
            out.append(image_html(image, article["image"], image_caption))
    out.append(f"<p>{html.escape(attribution, quote=False)}</p>")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ düz metin
def blocks_to_text(blocks: list[dict], headings: bool = True) -> str:
    parts = []
    for b in blocks:
        t = b["type"]
        if t in ("h2", "h3"):
            if headings:
                parts.append(plain(b["text"]))
        elif t in ("p", "quote"):
            parts.append(plain(b["text"]))
        elif t in ("ul", "ol"):
            parts += [plain(i) for i in b["items"]]
        elif t == "table":
            parts.append(" ".join(plain(h) for h in b["headers"]))
            parts += [" ".join(plain(c) for c in r) for r in b["rows"]]
    return "\n".join(parts)


def paragraphs(blocks: list[dict]) -> list[str]:
    return [plain(b["text"]) for b in blocks if b["type"] == "p"]


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []

    def handle_data(self, d):
        self.out.append(d)

    def handle_endtag(self, tag):
        self.out.append("\n")


def html_to_text(s: str) -> str:
    p = _Text()
    p.feed(s)
    p.close()
    return " ".join("".join(p.out).split())


# ------------------------------------------------------------------ doğrulama
class _Validator(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.problems: list[str] = []
        self.stack: list[str] = []
        self.text: list[str] = []
        self.h2 = self.h3 = self.imgs = 0
        self.seen_h2 = False
        self.rows: list[int] = []
        self._cells = 0
        self._in_table = False

    def _p(self, msg):
        if msg not in self.problems:
            self.problems.append(msg)

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED_TAGS:
            self._p(f"izin verilmeyen etiket: <{tag}>")
            return
        if tag == "img":
            self.imgs += 1
            names = {k for k, _ in attrs}
            for k in names - IMG_ATTRS:
                self._p(f"img için izin verilmeyen öznitelik: {k}")
            d = dict(attrs)
            if not d.get("src", "").startswith("https://"):
                self._p("img src https:// ile başlamalı")
            if not (d.get("alt") or "").strip():
                self._p("img alt metni boş")
            return
        if attrs:
            self._p(f"<{tag}> üzerinde öznitelik olmamalı")
        if tag == "h2":
            self.h2 += 1
            self.seen_h2 = True
        if tag == "h3":
            self.h3 += 1
            if not self.seen_h2:
                self._p("h3, h2'den önce kullanılmış")
        if tag == "table":
            self._in_table, self.rows = True, []
        if tag == "tr":
            self._cells = 0
        if tag in ("th", "td"):
            if not self.stack or self.stack[-1] != "tr":
                self._p("th/td bir tr içinde olmalı")
            self._cells += 1
        if tag in ("thead", "tbody", "tr") and tag == "tr" and not (set(self.stack) & {"table"}):
            self._p("tr bir tablo içinde olmalı")
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag != "img":
            self._p(f"boş etiket kullanımı yasak: <{tag} />")
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag not in ALLOWED_TAGS:
            return
        if tag == "img":
            return
        if not self.stack or self.stack[-1] != tag:
            self._p(f"etiket yanlış kapanmış: </{tag}>")
            if tag in self.stack:
                while self.stack and self.stack[-1] != tag:
                    self.stack.pop()
                self.stack.pop()
            return
        self.stack.pop()
        if tag == "tr":
            self.rows.append(self._cells)
        if tag == "table":
            if len(set(self.rows)) > 1:
                self._p("tablo satırlarında sütun sayısı tutarsız")
            if not self.rows:
                self._p("boş tablo")

    def handle_data(self, d):
        self.text.append(d)


def validate_html(s: str) -> list[str]:
    """HTML sorunlarının listesi (boş liste = geçerli)."""
    v = _Validator()
    try:
        v.feed(s)
        v.close()
    except Exception as e:  # noqa: BLE001 - ayrıştırıcı hataları sorun olarak raporlanır
        return [f"HTML ayrıştırılamadı: {e}"]
    probs = list(v.problems)
    if v.stack:
        probs.append("kapanmamış etiketler: " + ", ".join(f"<{t}>" for t in v.stack))
    text = "".join(v.text)
    if _URL.search(text):
        probs.append("makale metninde URL var")
    if re.search(r"(?m)^\s*(#{1,6}\s|[-*]\s|```)", text) or "**" in text:
        probs.append("makale metninde markdown kalıntısı var")
    if re.search(r"<\s*(h1|div|span|a|hr|style|script)\b", s, re.I):
        probs.append("yasak etiket bulundu (h1/div/span/a/hr/style/script)")
    if v.h2 < 3:
        probs.append(f"en az 3 h2 bölüm başlığı gerekir (bulunan: {v.h2})")
    for m in re.finditer(r"<(h2|h3)>\s*</\1>", s):
        probs.append("boş başlık")
        break
    return probs
