"""Yayıncı: kayıtlardan kategori RSS dosyalarını yeniden kurar, doğrular ve atomik olarak yazar.

Güvenceler:
* Doğrulamadan geçmeyen RSS yazılmaz; mevcut (son geçerli) dosya olduğu gibi kalır.
* Öğesi olmayan kategori için dosya yazılmaz (varsa dokunulmaz); boş besleme yayınlanmaz.
* public/ altında yalnızca makale/<kategori>/rss.xml bulunabilir; index.html, sitemap.xml vb. bulunursa hata verilir.
"""
from __future__ import annotations

import os
from datetime import datetime

from .rss_generator import build_feed, validate_feed, write_atomic
from .storage import Store

FORBIDDEN_NAMES = {"index.html", "index.htm", "sitemap.xml", "sitemap.xml.gz", "404.html"}


def check_public_tree(public_dir: str, allowed_slugs: set[str]) -> list[str]:
    """public/ içinde RSS dışı dosya var mı?"""
    problems = []
    for dirpath, _, files in os.walk(public_dir):
        for f in files:
            rel = os.path.relpath(os.path.join(dirpath, f), public_dir).replace(os.sep, "/")
            if f in (".gitkeep", ".nojekyll"):
                continue
            parts = rel.split("/")
            ok = len(parts) == 3 and parts[0] == "makale" and parts[1] in allowed_slugs and parts[2] == "rss.xml"
            if f.lower() in FORBIDDEN_NAMES or not ok:
                problems.append(f"izin verilmeyen dosya: public/{rel}")
    return problems


def publish_all(root: str, store: Store, articles: list[dict], categories: list[dict], now: datetime,
                site_url: str, settings: dict, log=print) -> dict:
    """-> {'written': [...], 'skipped': [...], 'problems': [...]}"""
    public = os.path.join(root, "public")
    limit = int(settings["schedule"]["feed_items"])
    res = {"written": [], "skipped": [], "problems": []}
    for cat in categories:
        recs = sorted((a for a in articles if a["category"] == cat["slug"]), key=lambda a: a["pub"], reverse=True)[:limit]
        items = []
        for r in recs:
            body = store.read_content(r["guid"])
            if body is None:
                log(f"::warning::gövde dosyası yok, öğe atlandı: {r['guid']}")
                continue
            items.append((r, body))
        if not items:
            res["skipped"].append(cat["slug"])
            continue
        xml = build_feed(cat, items, now, site_url, settings)
        problems = validate_feed(xml, expect_items=len(items))
        if problems:
            res["problems"] += [f"{cat['slug']}: {p}" for p in problems[:5]]
            log(f"::error::{cat['slug']} RSS doğrulanamadı; önceki sürüm korunuyor: {problems[0]}")
            continue
        write_atomic(os.path.join(public, "makale", cat["slug"], "rss.xml"), xml)
        res["written"].append(cat["slug"])
    res["problems"] += check_public_tree(public, {c["slug"] for c in categories})
    return res
