"""Dahili JSON kayıtları (data/). Tüm yazmalar atomiktir (geçici dosya + os.replace) ve .bak yedeği tutulur.

data/history.json      konu ve kategori geçmişi (yayımlanan / başarısız konular, kategori sayaçları)
data/articles.json     yayımlanmış makale kayıtları (SEO, kaynak, kalite, parmak izi); gövde HTML ayrı dosyada
data/content/<guid>.html  makale gövdesi (content:encoded kaynağı)
data/failed_jobs.json  yayınlanmayan içerikler: aşama, nedenler, kalite puanı
data/licenses.json     makale başına kaynak/lisans/atıf kaydı
data/update_queue.json kaynak sayfası önemli ölçüde değişen makaleler
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone

DEFAULTS = {
    "history.json": {"version": 1, "topics": {}, "categories": {}},
    "articles.json": {"version": 1, "articles": []},
    "failed_jobs.json": {"version": 1, "jobs": []},
    "licenses.json": {"version": 1, "records": {}},
    "update_queue.json": {"version": 1, "items": []},
}
MAX_FAILED = 500


class Store:
    def __init__(self, root: str):
        self.dir = os.path.join(root, "data")
        self.content = os.path.join(self.dir, "content")
        os.makedirs(self.content, exist_ok=True)

    def _path(self, name: str) -> str:
        return os.path.join(self.dir, name)

    def load(self, name: str) -> dict:
        p = self._path(name)
        for cand in (p, p + ".bak"):
            if os.path.exists(cand):
                try:
                    with open(cand, encoding="utf-8") as f:
                        data = json.load(f)
                    for k, v in DEFAULTS[name].items():
                        data.setdefault(k, json.loads(json.dumps(v)))
                    return data
                except (OSError, ValueError):
                    continue
        return json.loads(json.dumps(DEFAULTS[name]))

    def save(self, name: str, data: dict) -> None:
        p = self._path(name)
        os.makedirs(self.dir, exist_ok=True)
        if name == "failed_jobs.json":
            data["jobs"] = data["jobs"][-MAX_FAILED:]
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=False)
            f.write("\n")
        if os.path.exists(p):
            shutil.copyfile(p, p + ".bak")
        os.replace(tmp, p)

    # ---------------------------------------------------------------- içerik dosyaları
    def _cpath(self, guid: str) -> str:
        return os.path.join(self.content, re.sub(r"[^A-Za-z0-9._-]", "_", guid) + ".html")

    def write_content(self, guid: str, html: str) -> str:
        p = self._cpath(guid)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        os.replace(tmp, p)
        return os.path.basename(p)

    def read_content(self, guid: str) -> str | None:
        try:
            with open(self._cpath(guid), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return None

    def prune_content(self, articles: list[dict], feed_items: int, keep_days: int, now: datetime) -> int:
        """Besleme sınırının dışına çıkmış ve eski makalelerin gövde dosyalarını siler (kayıtlar kalır)."""
        removed = 0
        cutoff = (now - timedelta(days=keep_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        by_cat: dict[str, list[dict]] = {}
        for a in articles:
            by_cat.setdefault(a["category"], []).append(a)
        for lst in by_cat.values():
            lst.sort(key=lambda a: a["pub"], reverse=True)
            for a in lst[feed_items:]:
                if a["pub"] < cutoff and a.get("content_file"):
                    try:
                        os.remove(self._cpath(a["guid"]))
                        removed += 1
                    except OSError:
                        pass
                    a["content_file"] = None
        return removed
