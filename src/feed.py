"""RSS 2.0 üretimi, okuma ve doğrulama."""
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from xml.sax.saxutils import escape, quoteattr

from . import config

NS = {"content": "http://purl.org/rss/1.0/modules/content/", "dc": "http://purl.org/dc/elements/1.1/",
      "atom": "http://www.w3.org/2005/Atom"}
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")


def clean(s):
    return _BAD_XML.sub("", str(s or ""))


def esc(s):
    return escape(clean(s))


def cdata(s):
    return "<![CDATA[" + clean(s).replace("]]>", "]]]]><![CDATA[>") + "]]>"


def rfc822(dt):
    return format_datetime(dt.astimezone(timezone.utc), usegmt=True)


def feed_url(site, cat):
    return f"{site}/makale/{cat['slug']}/rss.xml"


def render(cat, items, site, now):
    """items: title, link, desc, html, pub(datetime), guid, keywords(list)."""
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>\n',
        '<rss version="2.0" xmlns:content="%s" xmlns:dc="%s" xmlns:atom="%s">\n'
        % (NS["content"], NS["dc"], NS["atom"]),
        "  <channel>\n",
        f"    <title>{esc(cat.get('channel_title') or cat['name'] + ' | ' + config.SITE_TITLE)}</title>\n",
        f"    <link>{esc(site + '/makale/' + cat['slug'] + '/')}</link>\n",
        f"    <description>{esc(cat['desc'])}</description>\n",
        f"    <language>{config.LANG}</language>\n",
        f"    <copyright>{esc(cat.get('copyright') or config.LICENSE_TEXT)}</copyright>\n",
        f"    <lastBuildDate>{rfc822(now)}</lastBuildDate>\n",
        f"    <ttl>{int(cat.get('ttl') or 720)}</ttl>\n",
        f"    <generator>{esc(cat.get('generator') or 'wikipedia-premium-rss')}</generator>\n",
        f"    <atom:link href={quoteattr(feed_url(site, cat))} rel=\"self\" type=\"application/rss+xml\"/>\n",
    ]
    for it in items:
        parts.append(
            "    <item>\n"
            f"      <title>{esc(it['title'])}</title>\n"
            f"      <link>{esc(it['link'])}</link>\n"
            f"      <description>{esc(it['desc'])}</description>\n"
            f"      <pubDate>{rfc822(it['pub'])}</pubDate>\n"
            f"      <guid isPermaLink=\"false\">{esc(it['guid'])}</guid>\n"
            f"      <category>{esc(cat['name'])}</category>\n"
            f"      <dc:creator>{esc(config.AUTHOR)}</dc:creator>\n"
            f"      <dc:subject>{esc(', '.join(it['keywords']))}</dc:subject>\n"
            f"      <content:encoded>{cdata(it['html'])}</content:encoded>\n"
            "    </item>\n")
    parts.append("  </channel>\n</rss>\n")
    return "".join(parts)


def parse(xml_text):
    """Var olan bir akıştaki öğeleri okur; bozuksa boş liste döner."""
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
        out = []
        for it in root.findall("./channel/item"):
            g = lambda tag: (it.findtext(tag, namespaces=NS) or "").strip()
            pub = parsedate_to_datetime(g("pubDate"))
            subj = g("dc:subject")
            out.append({"title": g("title"), "link": g("link"), "desc": g("description"),
                        "html": g("content:encoded"), "pub": pub, "guid": g("guid"),
                        "keywords": [k.strip() for k in subj.split(",") if k.strip()]})
        return [i for i in out if i["title"] and i["guid"] and i["html"]]
    except (ET.ParseError, TypeError, ValueError):
        return []


def validate(xml_text, expect_slug=None):
    """RSS 2.0 yapısını denetler; sorun varsa ValueError."""
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        raise ValueError(f"XML ayrıştırılamadı: {e}")
    if root.tag != "rss" or root.get("version") != "2.0":
        raise ValueError("kök öğe rss 2.0 değil")
    ch = root.find("channel")
    if ch is None:
        raise ValueError("channel yok")
    for tag in ("title", "link", "description", "language", "lastBuildDate"):
        if not (ch.findtext(tag) or "").strip():
            raise ValueError(f"channel/{tag} eksik")
    if expect_slug and f"/makale/{expect_slug}/" not in ch.findtext("link"):
        raise ValueError("channel bağlantısı slug ile uyumsuz")
    guids = set()
    for n, it in enumerate(ch.findall("item"), 1):
        for tag in ("title", "link", "description", "pubDate", "guid", "category"):
            if not (it.findtext(tag) or "").strip():
                raise ValueError(f"item {n}: {tag} eksik")
        if not (it.findtext("content:encoded", namespaces=NS) or "").strip():
            raise ValueError(f"item {n}: content:encoded eksik")
        if not it.findtext("link").startswith(("http://", "https://")):
            raise ValueError(f"item {n}: link geçersiz")
        parsedate_to_datetime(it.findtext("pubDate"))
        g = it.findtext("guid")
        if g in guids:
            raise ValueError(f"item {n}: tekrar eden guid")
        guids.add(g)
