"""SEO motoru.

Her makale için: özgün başlık, Yoast SEO başlığı, meta description (<=160 karakter), tagline, ana anahtar kelime,
ilgili anahtar kelimeler, SEO uyumlu URL önerisi, görsel ALT metni / başlığı / açıklaması.
Başlıklar Google Discover / News ilkelerine aykırı (yanıltıcı, abartılı, tıklama tuzağı) olmamalıdır.
"""
from __future__ import annotations

import re

from .text_utils import fold, norm_title, slugify, smart_trim, stem, tokens, word_count

TITLE_MAX = 100
SEO_TITLE_MAX = 60
META_MAX = 160
META_MIN = 70
ALT_MAX = 125

CLICKBAIT = re.compile(r"(?i)\b(şok|şoke|inanılmaz|müthiş|korkunç|dehşet|mutlaka (?:izle|oku|bil)|kimse bilmiyor|"
                       r"bakın ne oldu|inanamayacaksınız|herkes bunu|bu yüzden|sır perdesi|çılgın|efsane)\b|!{1,}|\?{2,}")


def normalize(article: dict, category_slug: str, site_url: str) -> dict:
    """Modelin SEO alanlarını temizler ve sınırlar içine sokar. -> seo sözlüğü"""
    clean = lambda s: " ".join((s or "").replace("**", "").split())
    title = clean(article["title"])
    seo_title = clean(article["seo_title"])
    meta = clean(article["meta_description"])
    # Sınır aşımında son çare olarak kelime sınırında kırp (asıl düzeltme yeniden yazım turunda istenir)
    if len(seo_title) > SEO_TITLE_MAX:
        seo_title = smart_trim(seo_title, SEO_TITLE_MAX)
    if len(meta) > META_MAX:
        meta = smart_trim(meta, META_MAX)
    kws = []
    for k in [article["focus_keyword"]] + list(article.get("related_keywords") or []):
        k = clean(k)
        if k and fold(k) not in {fold(x) for x in kws}:
            kws.append(k)
    slug = slugify(article.get("slug") or title) or slugify(title)
    img = article["image"]
    return {
        "title": title, "seo_title": seo_title, "meta_description": meta, "tagline": clean(article["tagline"]),
        "focus_keyword": clean(article["focus_keyword"]), "related_keywords": kws[1:9], "slug": slug,
        "suggested_url": f"{site_url.rstrip('/')}/makale/{category_slug}/{slug}/",
        "image_alt": smart_trim(clean(img["alt"]), ALT_MAX), "image_title": clean(img["title"]),
        "image_description": clean(img["description"]),
    }


def issues(seo: dict, first_paragraph: str, history_titles: list[str]) -> list[tuple[str, str]]:
    """(önem, mesaj) listesi. önem: critical | major | minor"""
    out: list[tuple[str, str]] = []
    t, st, meta, fk = seo["title"], seo["seo_title"], seo["meta_description"], seo["focus_keyword"]
    if not (25 <= len(t) <= TITLE_MAX):
        out.append(("major", f"makale başlığı 25-{TITLE_MAX} karakter olmalı (şu an {len(t)})"))
    if CLICKBAIT.search(t) or CLICKBAIT.search(st):
        out.append(("major", "başlık abartılı/tıklama tuzağı ifadeler içeriyor (Discover/News ilkelerine aykırı)"))
    if t.isupper():
        out.append(("major", "başlık tamamen büyük harf"))
    if not st or len(st) > SEO_TITLE_MAX:
        out.append(("major", f"SEO başlığı en fazla {SEO_TITLE_MAX} karakter olmalı"))
    if len(meta) > META_MAX:
        out.append(("critical", f"meta description {META_MAX} karakteri aşıyor ({len(meta)})"))
    elif len(meta) < META_MIN:
        out.append(("minor", f"meta description çok kısa ({len(meta)} < {META_MIN})"))
    if not fk or word_count(fk) > 6:
        out.append(("major", "ana anahtar kelime boş ya da çok uzun"))
    else:
        f = fold(fk)
        if f not in fold(t) and f not in fold(st):
            out.append(("major", "ana anahtar kelime ne başlıkta ne SEO başlığında geçiyor"))
        if f not in fold(meta):
            out.append(("minor", "ana anahtar kelime meta description'da geçmiyor"))
        if f not in fold(" ".join(first_paragraph.split()[:120])):
            out.append(("minor", "ana anahtar kelime ilk paragrafta geçmiyor"))
    if not (2 <= len(seo["related_keywords"]) <= 8):
        out.append(("minor", "ilgili anahtar kelime sayısı 2-8 olmalı"))
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", seo["slug"] or ""):
        out.append(("major", "URL önerisi (slug) geçersiz"))
    if not seo["image_alt"] or not seo["image_title"] or not seo["image_description"]:
        out.append(("major", "görsel ALT/başlık/açıklama eksik"))
    if not seo["tagline"]:
        out.append(("minor", "tagline boş"))
    nt = norm_title(t)
    if any(norm_title(h) == nt for h in history_titles):
        out.append(("critical", "başlık daha önce kullanılmış"))
    return out


def keyword_density(text: str, keyword: str) -> float:
    toks = [stem(t) for t in tokens(text)]     # ek tolerans: 'Feneri'nin' ~ 'Feneri'
    k = [stem(t) for t in tokens(keyword)]
    if not toks or not k:
        return 0.0
    n = len(k)
    hits = sum(1 for i in range(len(toks) - n + 1) if toks[i:i + n] == k)
    return hits * n / len(toks)
