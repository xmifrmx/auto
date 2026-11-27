"""AI'sız (derleme) mod: AI_PROVIDER=none.

Yapay zekâ KULLANMADAN, Vikipedi metninden derleme makale üretir: giriş + bölümler sırayla alınır, kaynakça/kısa
satırlar/URL içeren satırlar çıkarılır, uzun paragraflar bölünür, SEO alanları metinden türetilir.

DİKKAT (dürüst sınırlar):
* Bu metin ÖZGÜN DEĞİLDİR; Vikipedi metninin derlemesidir. CC BY-SA 4.0 gereği atıfla ve aynı lisansla paylaşılır.
* Arama motorları aynı metni Vikipedi'de de gördüğü için "yinelenen içerik" sayabilir; reklam politikaları (örn.
  AdSense) kopya içeriği kısıtlayabilir.
* Bağımsız kaynak doğrulaması yayın kapısı değildir; metin Vikipedi'nin kendi ifadeleridir.
Kalite denetiminde özgünlük/doğal anlatım/denetçi bileşenleri bu modda dışarıda bırakılır (quality_control, mode=extractive).
"""
from __future__ import annotations

import re

from .article_engine import ArticleFormatError, target_range, validate_article_json
from .html_builder import blocks_to_text
from .text_utils import sentences, slugify, smart_trim, word_count

TITLE_VARIANTS = ["{t}: Ansiklopedik Bilgi ve Ayrıntılar", "{t} Hakkında Kapsamlı Bilgi",
                  "{t}: Tarihçe, Özellikler ve Önemi", "{t}: Bilinmesi Gerekenler"]
_BAD_LINE = re.compile(r"(?i)(https?://|www\.|^[-*#•]+\s|\[\d+\]|\{\{|\}\}|^\s*(kaynakça|dış bağlantılar)\b)")


def _sentence_end(w: str) -> bool:
    """Sözcük cümleyi bitiriyor mu? Kısaltmaları (M.Ö., Dr., St.) cümle sonu saymaz."""
    if not re.search(r"[.!?…][\"”')]*$", w):
        return False
    core = w.rstrip(".!?…\"”')")
    return not (len(core) <= 3 and (core[:1].isupper() or "." in core))


def _split_long(p: str, limit: int = 120) -> list[str]:
    """Uzun paragrafı cümle sonlarında böler (yeni cümlenin büyük harfle başlaması şart değil)."""
    ws = p.split()
    if len(ws) <= limit:
        return [p]
    out, cur = [], []
    for w in ws:
        cur.append(w)
        if (len(cur) >= 70 and _sentence_end(w)) or len(cur) >= limit:
            out.append(" ".join(cur))
            cur = []
    if cur:
        if out and len(cur) < 20:
            out[-1] += " " + " ".join(cur)
        else:
            out.append(" ".join(cur))
    return out


def _paragraphs(text: str) -> list[str]:
    out = []
    for line in (text or "").split("\n"):
        line = " ".join(line.split())
        if word_count(line) < 12 or _BAD_LINE.search(line):
            continue
        out += _split_long(line)
    return out


class ExtractiveEngine:
    def __init__(self, settings: dict, log=print):
        self.s, self.log = settings, log

    def write(self, *, dossier: dict, verification: dict, category: dict, image: dict, hints: dict,
              feedback=None, previous=None) -> dict:
        A = self.s["article"]
        lo, hi = target_range(dossier["word_count"], A["min_words"], A["max_words"], None, A.get("target_words", 1500))
        topic = re.sub(r"\s*\(.*?\)", "", dossier["title"]).strip()
        lead = _paragraphs(dossier["lead"])
        if not lead:
            raise ArticleFormatError("giriş paragrafı çıkarılamadı")
        body: list[dict] = [{"type": "p", "text": t} for t in lead[:4]]
        words = sum(word_count(b["text"]) for b in body)
        h2 = 0
        for sec in dossier["sections"]:
            if sec["skip"] or not sec["text"]:
                continue
            paras = _paragraphs(sec["text"])
            if not paras:
                continue
            if words >= hi and words >= lo and h2 >= 3:
                break
            room = int(A["max_words"]) - word_count(blocks_to_text(body)) - word_count(sec["title"])
            kept = []                                  # üst sınırı aşacak paragraflar bölüme alınmaz
            for t in paras:
                room -= word_count(t)
                if room < 0:
                    break
                kept.append(t)
            if not kept:
                break
            paras = kept
            level = "h2" if sec["level"] == 1 else "h3"
            if level == "h3" and h2 == 0:
                level = "h2"
            if level == "h2":
                h2 += 1
            body.append({"type": level, "text": sec["title"]})
            body += [{"type": "p", "text": t} for t in paras]
            words += sum(word_count(t) for t in paras)
        if h2 < 3:
            raise ArticleFormatError(f"derleme için yeterli bölüm yok ({h2} < 3)")

        sents = sentences(" ".join(lead[:2]))
        meta = ""
        for s in sents:
            if len(meta) >= 110:
                break
            meta = (meta + " " + s).strip()
        meta = smart_trim(meta, 155)
        kw = " ".join(topic.split()[:4]) if len(topic.split()) > 6 else topic
        title = topic if len(topic) >= 25 else TITLE_VARIANTS[int(dossier["pageid"]) % 4].format(t=topic)
        title = smart_trim(title, 100)
        seo_title = smart_trim(f"{topic}: Özet Bilgi", 60) if len(topic) <= 45 else smart_trim(topic, 60)
        rel = [c for c in dossier["categories"][:5]] or []
        for e in dossier["entities"]:
            if len(rel) >= 3:
                break
            if e.lower() not in {r.lower() for r in rel} and e != topic:
                rel.append(e)
        if len(rel) < 2:
            rel += ["Vikipedi", "ansiklopedi"][: 2 - len(rel)]
        desc = (image.get("description_source") or "").strip()
        article = {
            "title": title, "seo_title": seo_title, "meta_description": meta or smart_trim(lead[0], 155),
            "tagline": smart_trim(sents[0] if sents else lead[0], 140), "focus_keyword": kw,
            "related_keywords": rel[:6], "slug": slugify(topic),
            "summary": smart_trim(" ".join(sents[:2]) or lead[0], 300),
            "image": {"title": f"{topic} görseli",
                      "alt": smart_trim(f"{topic} ile ilgili görsel" + (f": {desc}" if desc else ""), 125),
                      "description": desc or f"{topic} konusuyla ilgili Wikimedia Commons görseli."},
            "body": body,
            "source_notes": {
                "editorial_changes": "Yapay zekâ kullanılmadan derlendi: Vikipedi metninden bölümler sırayla seçildi; "
                                     "kaynakça, kısa satırlar ve bağlantı içeren satırlar çıkarıldı; uzun paragraflar bölündü. "
                                     "Metin özgün değildir.",
                "conflicts": list(verification.get("conflicts", [])), "cautious_points": []},
        }
        return validate_article_json(article)
