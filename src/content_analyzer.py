"""Wikipedia sayfasını çözümler ve yapay zekâya verilecek 'kaynak dosyasını' (dossier) hazırlar.

Ayrıca kalite denetiminin kullandığı temellendirme (grounding) yardımcılarını içerir:
makaledeki yıl, sayı ve özel isimlerin kaynaklarda gerçekten geçip geçmediğini ölçmek için.
"""
from __future__ import annotations

import re
from collections import Counter
from urllib.parse import urlparse

from .text_utils import fold, sentences, stem, tokens, word_count, MONTH_STOP

HEADING_RE = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.M)
SKIP_SECTIONS = {"kaynakca", "dis baglantilar", "ayrica bakiniz", "notlar", "dipnotlar", "kaynaklar",
                 "konuyla ilgili yayinlar", "okuma onerileri", "bibliyografya", "galeri", "ek okumalar",
                 "atiflar", "dis kaynaklar", "referanslar", "ilgili maddeler", "yayinlar"}
BAD_CATEGORY = ("vikipedi", "vikiveri", "kaynak", "madde", "sayfa", "baglanti", "sablon", "wikidata",
                "dogrudan", "yazim", "eksik", "tartisma", "taslak")

NUM_RE = re.compile(r"(?<![\w.,])\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")
_THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?$")

COMMON_NAMES = {"turkiye", "turk", "turkce", "avrupa", "asya", "afrika", "amerika", "dunya", "ingilizce", "fransizca",
                "almanca", "arapca", "latince", "yunanca", "turkler", "avrupali", "ingiliz", "fransiz", "alman"}


# ------------------------------------------------------------------ bölümleme
def split_sections(text: str) -> tuple[str, list[dict]]:
    """Düz metni (== Başlık == biçimli) giriş + bölümlere ayırır."""
    text = (text or "").replace("\r", "")
    matches = list(HEADING_RE.finditer(text))
    lead = text[:matches[0].start()].strip() if matches else text.strip()
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end].strip()
        title = m.group(2).strip()
        out.append({"level": len(m.group(1)) - 1, "title": title, "text": body, "words": word_count(body),
                    "skip": fold(title) in SKIP_SECTIONS})
    return lead, out


def clean_categories(cats: list[str]) -> list[str]:
    out = []
    for c in cats or []:
        name = c.split(":", 1)[-1].strip()
        if name and not any(b in fold(name) for b in BAD_CATEGORY) and name not in out:
            out.append(name)
    return out


# ------------------------------------------------------------------ sayılar ve isimler
def norm_number(tok: str) -> str:
    if _THOUSANDS.match(tok):
        tok = tok.replace(".", "").replace(",", ".")
    else:
        tok = tok.replace(",", ".")
    if "." in tok:
        tok = tok.rstrip("0").rstrip(".")
    return tok


def numbers_in(text: str) -> list[str]:
    return [norm_number(m.group(0)) for m in NUM_RE.finditer(text or "")]


def is_year_like(n: str) -> bool:
    return n.isdigit() and 3 <= len(n) <= 4 and 100 <= int(n) <= 2100


def proper_names(text: str) -> Counter:
    """Cümle başı olmayan büyük harfli sözcükleri (özel isim adayları) sayar."""
    out: Counter = Counter()
    for sent in sentences(text):
        parts = sent.split()
        for i, tok in enumerate(parts):
            if i == 0:
                continue
            w = re.sub(r"^[^\w]+|[^\w]+$", "", tok)
            w = re.sub(r"['’].*$", "", w)
            if len(w) < 3 or not w[0].isupper() or w.isdigit():
                continue
            f = fold(w)
            if f in MONTH_STOP or f in COMMON_NAMES:
                continue
            out[w] += 1
    return out


def grounding_sets(texts: list[str]) -> dict:
    """Kaynak metinlerden: sayı kümesi ve kök (stem) kümesi."""
    nums: set[str] = set()
    st: set[str] = set()
    for t in texts:
        nums.update(numbers_in(t))
        st.update(stem(x) for x in tokens(t))
    return {"numbers": nums, "stems": st}


# ------------------------------------------------------------------ kaynak dosyası
def _compact(lead: str, sections: list[dict], max_chars: int) -> str:
    usable = [s for s in sections if not s["skip"] and s["text"]]
    parts = [("Giriş", lead[:7000])]
    budget = max(0, max_chars - len(parts[0][1]))
    total = sum(len(s["text"]) for s in usable) or 1
    for s in usable:
        share = max(500, int(budget * len(s["text"]) / total))
        txt = s["text"]
        if len(txt) > share:
            cut = txt[:share]
            k = max(cut.rfind(". "), cut.rfind("\n"))
            txt = cut[:k + 1] if k > share * 0.5 else cut
        parts.append(("#" * (s["level"] + 1) + " " + s["title"], txt))
    return "\n\n".join(f"{h}\n{t}".strip() for h, t in parts)


def analyze(page: dict, settings: dict) -> dict:
    lead, sections = split_sections(page["text"])
    usable_text = "\n\n".join([lead] + [s["text"] for s in sections if not s["skip"] and s["text"]])
    years = Counter(n for n in numbers_in(usable_text) if is_year_like(n))
    domains = Counter()
    for u in page.get("external_links") or []:
        try:
            d = urlparse(u).netloc.lower().removeprefix("www.")
        except ValueError:
            continue
        if d and "wikipedia" not in d and "wikimedia" not in d:
            domains[d] += 1
    names = proper_names(usable_text)
    max_chars = int(settings["wikipedia"]["prompt_source_chars"])
    return {
        "title": page["title"], "pageid": page["pageid"], "url": page["url"], "revid": page.get("revid"),
        "updated": page.get("updated"), "lang": page.get("lang", "tr"), "length": page.get("length", 0),
        "en_title": page.get("en_title", ""), "wikibase_item": page.get("wikibase_item"),
        "categories": clean_categories(page.get("categories")),
        "lead": lead, "sections": sections,
        "outline": [("  " * (s["level"] - 1)) + s["title"] for s in sections if not s["skip"]],
        "text": usable_text, "word_count": word_count(usable_text), "char_count": len(usable_text),
        "key_years": [y for y, _ in years.most_common(20)],
        "entities": [n for n, _ in names.most_common(30)],
        "reference_domains": [d for d, _ in domains.most_common(15)],
        "reference_count": len(page.get("external_links") or []),
        "prompt_text": _compact(lead, sections, max_chars),
        "pageimage": page.get("pageimage"), "images": page.get("images") or [],
    }
