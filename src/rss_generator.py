"""RSS 2.0 üretimi ve doğrulaması.

Her öğe: title, link, description, pubDate, guid, category, author, content:encoded (tam HTML, CDATA).
Ek olarak (isteğe bağlı ad alanlarıyla): dc:creator, dc:rights, source (Vikipedi atfı), media:* (görsel, kredi,
lisans), wpr:* (SEO alanları: SEO başlığı, meta açıklama, tagline, anahtar kelimeler, slug, önerilen URL, görsel
başlık/ALT/açıklama). Tarihler RFC 822, kodlama UTF-8. XML doğrulanmadan dosya yazılmaz.
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from xml.sax.saxutils import escape, quoteattr

from .html_builder import validate_html
from .license_manager import WIKI_LICENSE_NAME, WIKI_LICENSE_URL

NS = {"content": "http://purl.org/rss/1.0/modules/content/", "dc": "http://purl.org/dc/elements/1.1/",
      "atom": "http://www.w3.org/2005/Atom", "media": "http://search.yahoo.com/mrss/",
      "wpr": "https://github.com/wikipedia-premium-rss/ns"}
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def xml_clean(s) -> str:
    return _BAD_XML.sub("", str(s or ""))


def e(s) -> str:
    return escape(xml_clean(s))


def cdata(s: str) -> str:
    return "<![CDATA[" + xml_clean(s).replace("]]>", "]]]]><![CDATA[>") + "]]>"


def rfc822(dt: datetime) -> str:
    return format_datetime(dt.astimezone(timezone.utc), usegmt=False).replace("-0000", "+0000")


def parse_stamp(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def build_item(rec: dict, body: str, settings: dict) -> str:
    site, seo, img = settings["site"], rec["seo"], rec.get("image") or {}
    cats = [rec["category_label"]] + [k for k in ([seo["focus_keyword"]] + seo["related_keywords"])][:4]
    cat_xml = "".join(f"      <category>{e(c)}</category>\n" for c in dict.fromkeys(cats))
    media = ""
    if img:
        media = (f"      <media:content url={quoteattr(img['url'])} medium=\"image\" type={quoteattr(img.get('mime', 'image/jpeg'))}"
                 + (f" width=\"{int(img['width'])}\"" if img.get("width") else "")
                 + (f" height=\"{int(img['height'])}\"" if img.get("height") else "") + ">\n"
                 f"        <media:title>{e(seo['image_title'])}</media:title>\n"
                 f"        <media:description>{e(seo['image_description'])}</media:description>\n"
                 f"        <media:credit role=\"photographer\">{e(img.get('author') or img.get('credit') or 'Wikimedia Commons')}</media:credit>\n"
                 f"        <media:copyright url={quoteattr(img.get('commons_page') or img.get('license_url') or '')}>{e(img.get('license', ''))}</media:copyright>\n"
                 f"        <media:license type=\"text/html\" href={quoteattr(img.get('license_url') or '')}>{e(img.get('license', ''))}</media:license>\n"
                 "      </media:content>\n")
    return (
        "    <item>\n"
        f"      <title>{e(rec['title'])}</title>\n"
        f"      <link>{e(rec['source_url'])}</link>\n"
        f"      <description>{e(rec['summary'])}</description>\n"
        f"      <pubDate>{rfc822(parse_stamp(rec['pub']))}</pubDate>\n"
        f"      <guid isPermaLink=\"false\">{e(rec['guid'])}</guid>\n"
        f"{cat_xml}"
        f"      <author>{e(site['author_email'])} ({e(site['author_name'])})</author>\n"
        f"      <dc:creator>{e(site['author_name'])}</dc:creator>\n"
        f"      <dc:rights>{e(rec['rights'])}</dc:rights>\n"
        f"      <source url={quoteattr(rec['source_url'])}>Vikipedi</source>\n"
        f"{media}"
        f"      <wpr:seoTitle>{e(seo['seo_title'])}</wpr:seoTitle>\n"
        f"      <wpr:metaDescription>{e(seo['meta_description'])}</wpr:metaDescription>\n"
        f"      <wpr:tagline>{e(seo['tagline'])}</wpr:tagline>\n"
        f"      <wpr:focusKeyword>{e(seo['focus_keyword'])}</wpr:focusKeyword>\n"
        f"      <wpr:keywords>{e(', '.join(seo['related_keywords']))}</wpr:keywords>\n"
        f"      <wpr:slug>{e(seo['slug'])}</wpr:slug>\n"
        f"      <wpr:suggestedUrl>{e(seo['suggested_url'])}</wpr:suggestedUrl>\n"
        f"      <wpr:imageAlt>{e(seo['image_alt'])}</wpr:imageAlt>\n"
        f"      <content:encoded>{cdata(body)}</content:encoded>\n"
        "    </item>\n")


def build_feed(category: dict, items: list[tuple[dict, str]], now: datetime, site_url: str, settings: dict) -> str:
    url = f"{site_url.rstrip('/')}/makale/{category['slug']}/rss.xml"
    ns = " ".join(f'xmlns:{k}="{v}"' for k, v in NS.items())
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<rss version="2.0" {ns}>\n'
        "  <channel>\n"
        f"    <title>{e(settings['site']['title'] + ' – ' + category['label'])}</title>\n"
        f"    <link>{e(site_url.rstrip('/'))}/makale/{e(category['slug'])}/</link>\n"
        f"    <description>{e(category['description'])}</description>\n"
        f"    <language>{e(settings['site']['language'])}</language>\n"
        f"    <copyright>{e('Makaleler Vikipedi içeriğinden türetilmiştir; ' + WIKI_LICENSE_NAME + ' (' + WIKI_LICENSE_URL + ')')}</copyright>\n"
        f"    <lastBuildDate>{rfc822(now)}</lastBuildDate>\n"
        "    <ttl>360</ttl>\n"
        "    <generator>wikipedia-premium-rss</generator>\n"
        f'    <atom:link href="{e(url)}" rel="self" type="application/rss+xml" />\n'
        + "".join(build_item(r, b, settings) for r, b in items) + "  </channel>\n</rss>\n")


# ------------------------------------------------------------------ doğrulama
RFC822_RE = re.compile(r"^(?:[A-Z][a-z]{2}, )?\d{1,2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}(?::\d{2})? (?:[+-]\d{4}|GMT|UT)$")


def valid_rfc822(s: str) -> bool:
    s = (s or "").strip()
    if not RFC822_RE.match(s):
        return False
    try:
        parsedate_to_datetime(s)
    except (TypeError, ValueError):
        return False
    return True


REQUIRED_ITEM = ("title", "link", "description", "pubDate", "guid", "category", "author")


def validate_feed(xml_text: str, expect_items: int | None = None) -> list[str]:
    """XML ve RSS 2.0 uyumluluk sorunları (boş liste = geçerli)."""
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as ex:
        return [f"XML ayrıştırılamadı: {ex}"]
    p: list[str] = []
    if root.tag != "rss" or root.get("version") != "2.0":
        p.append("kök öğe rss version=2.0 olmalı")
    ch = root.find("channel")
    if ch is None:
        return p + ["channel yok"]
    for t in ("title", "link", "description"):
        if not (ch.findtext(t) or "").strip():
            p.append(f"channel/{t} eksik")
    if ch.find("{%s}link" % NS["atom"]) is None:
        p.append("atom:link rel=self eksik")
    if not valid_rfc822(ch.findtext("lastBuildDate")):
        p.append("channel/lastBuildDate RFC 822 değil")
    items = ch.findall("item")
    if expect_items is not None and len(items) != expect_items:
        p.append(f"öğe sayısı beklenenden farklı ({len(items)} != {expect_items})")
    guids = set()
    for n, it in enumerate(items, 1):
        for t in REQUIRED_ITEM:
            if not (it.findtext(t) or "").strip():
                p.append(f"item {n}: {t} eksik")
        g = (it.findtext("guid") or "").strip()
        if g in guids:
            p.append(f"item {n}: yinelenen guid")
        guids.add(g)
        if not valid_rfc822(it.findtext("pubDate")):
            p.append(f"item {n}: pubDate RFC 822 değil")
        body = it.findtext("{%s}encoded" % NS["content"]) or ""
        if not body.strip():
            p.append(f"item {n}: content:encoded boş")
        else:
            hp = validate_html(body)
            if hp:
                p.append(f"item {n}: içerik HTML'i geçersiz: {hp[0]}")
        if it.find("source") is None:
            p.append(f"item {n}: kaynak (Vikipedi) atfı eksik")
    return p


def write_atomic(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)
