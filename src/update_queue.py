"""Kaynak sayfa güncelleme taraması.

Yayımlanmış makalelerin Vikipedi sayfası önemli ölçüde değiştiyse (boyut değişimi >= updates.change_ratio) yeni
makale ÜRETİLMEZ; konu data/update_queue.json'a 'pending' olarak eklenir. Tarama tek bir toplu API isteğiyle
(50 başlık) yapılır, en uzun süredir kontrol edilmeyenler önce gelir.
"""
from __future__ import annotations

from .http_client import HttpError
from .wikipedia_api import WikipediaClient, WikiError


def scan(wiki: WikipediaClient, articles: list[dict], queue: dict, settings: dict, now_iso: str, log=print) -> int:
    batch = int(settings["schedule"]["update_scan_batch"])
    ratio = float(settings["updates"]["change_ratio"])
    if batch <= 0 or not articles:
        return 0
    pending = {q["guid"] for q in queue["items"] if q.get("status") == "pending"}
    ordered = sorted(articles, key=lambda a: a.get("update_checked") or "")[:batch]
    try:
        latest = wiki.latest_revisions([a["source_title"] for a in ordered])
    except (WikiError, HttpError) as e:
        log(f"::warning::güncelleme taraması yapılamadı: {e}")
        return 0
    added = 0
    for a in ordered:
        a["update_checked"] = now_iso
        cur = latest.get(a["source_title"])
        if not cur or not cur.get("revid") or cur["revid"] == a.get("revid"):
            continue
        old_len = max(1, int(a.get("source_length") or 1))
        change = abs(int(cur["length"]) - old_len) / old_len
        if change >= ratio and a["guid"] not in pending:
            queue["items"].append({"guid": a["guid"], "category": a["category"], "title": a["source_title"],
                                   "pageid": a["pageid"], "old_revid": a.get("revid"), "new_revid": cur["revid"],
                                   "change_ratio": round(change, 3), "detected": now_iso, "status": "pending"})
            added += 1
            log(f"~ güncelleme kuyruğuna alındı: {a['source_title']} (değişim %{change * 100:.0f})")
    return added
