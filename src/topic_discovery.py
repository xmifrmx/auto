"""Konu keşfi.

Aday havuzu iki yoldan kurulur: (1) kategorinin Vikipedi seed kategorileri, (2) kategoriye özgü arama sorguları
(rastgele ofsetli, böylece hep aynı üst sonuçlar gelmez). Havuz; anlam ayrımı, yönlendirme, liste, çok kısa
maddeler ve daha önce yayımlanmış / çok kez başarısız olmuş konulardan arındırılır.
Seçim, tarihe ve kategoriye bağlı sabit tohumlu rastgelelikle yapılır (aynı gün tekrar çalışınca aynı sıra).
"""
from __future__ import annotations

import random
import re
from datetime import datetime, timezone

from .http_client import HttpError
from .text_utils import norm_title
from .wikipedia_api import WikipediaClient, WikiError

EXCLUDE_TITLE = re.compile(
    r"^(liste|kategori|vikipedi|şablon|dosya|yardım|portal|taslak)\b|\blistesi\b|\bkronolojisi\b|"
    r"^\d{1,4}( yılı)?$|^(mö|ms)\s?\d+|^\d+\.? yüzyıl|\(anlam ayrımı\)", re.I)


MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def _fmt(text: str, now: datetime) -> str:
    """{gun} ve {ay} yer tutucularını bugünün tarihiyle doldurur (başka süslü parantezlere dokunmaz)."""
    return text.replace("{gun}", str(now.day)).replace("{ay}", MONTHS_TR[now.month - 1])


def discover(wiki: WikipediaClient, category: dict, settings: dict, known: dict, rng: random.Random,
             log=print, now: datetime | None = None) -> list[dict]:
    """-> sıralı aday listesi [{title, pageid, length, source}]. known: {'pageids', 'norms', 'blocked_pageids'}"""
    cfg = settings["wikipedia"]
    pool: dict[str, str] = {}   # başlık -> kaynak
    now = now or datetime.now(timezone.utc)

    # "Tarihte bugün" türü kategoriler: bugünün gün sayfası (ör. "6 Aralık") ve ona bağlanan maddeler
    for tpl in category.get("day_pages", []):
        page = _fmt(tpl, now)
        try:
            for m in wiki.page_links(page):
                pool.setdefault(m["title"], f"gün:{page}")
        except (WikiError, HttpError, AttributeError) as e:
            log(f"::warning::gün sayfası alınamadı ({page}): {e}")

    for cat in category.get("seed_categories", []):
        try:
            for m in wiki.category_members(cat, max_total=200):
                pool.setdefault(m["title"], f"kategori:{cat}")
        except (WikiError, HttpError) as e:
            log(f"::warning::seed kategori alınamadı ({cat}): {e}")

    queries = [_fmt(q, now) for q in category["search_queries"]]
    rng.shuffle(queries)
    for q in queries[: int(cfg["searches_per_category"])]:
        try:
            for r in wiki.search(q, limit=40, offset=rng.choice([0, 0, 10, 20, 30])):
                pool.setdefault(r["title"], f"arama:{q}")
        except (WikiError, HttpError) as e:
            log(f"::warning::arama başarısız ({q}): {e}")

    titles = [t for t in pool if not EXCLUDE_TITLE.search(t) and norm_title(t) not in known["norms"]]
    rng.shuffle(titles)
    titles = titles[: int(cfg["candidate_pool"])]
    if not titles:
        return []
    try:
        infos = wiki.page_infos(titles)
    except (WikiError, HttpError) as e:
        log(f"::warning::aday bilgileri alınamadı: {e}")
        return []

    cands = []
    for t, info in infos.items():
        if info["missing"] or info["redirect"] or info["disambiguation"]:
            continue
        if info["pageid"] in known["pageids"] or info["pageid"] in known["blocked_pageids"]:
            continue
        if int(info["length"] or 0) < int(cfg["min_page_bytes"]):
            continue
        cands.append({"title": info["title"], "pageid": info["pageid"], "length": info["length"],
                      "source": pool.get(t, "")})
    # uzun (daha kapsamlı) maddeler öne, ama tamamen belirlenimci olmasın
    rng.shuffle(cands)
    cands.sort(key=lambda c: -(int(c["length"]) // 20000))
    return cands
