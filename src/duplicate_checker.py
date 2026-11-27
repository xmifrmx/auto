"""Tekrar kontrol motoru.

Konu aşaması (AI çağrısından ÖNCE, ucuz):  Wikipedia sayfa kimliği, kaynak URL'si, normalleştirilmiş konu adı.
Makale aşaması (üretimden SONRA):          makale başlığı benzerliği, içerik benzerliği (MinHash / 4'lü kelime
                                           dizileri), anlamsal benzerlik.

Dürüst not: 'anlamsal benzerlik' burada gömme (embedding) modeliyle değil, kök-tabanlı TF-IDF kosinüs benzerliğiyle
yaklaşıklanır; eş anlamlı ama farklı sözcüklerle yazılmış aynı konuyu yakalamayabilir. Asıl güvence sayfa kimliği ve
normalleştirilmiş konu adıdır.
Tüm kategoriler birlikte denetlenir (aynı konu başka kategoride de yayımlanamaz).
"""
from __future__ import annotations

import difflib
import math
from collections import Counter

from .text_utils import jaccard, minhash, minhash_similarity, norm_title, stems, tokens


def fingerprint(text: str, topic_title: str, article_title: str) -> dict:
    tf = Counter(stems(text))
    return {"minhash": minhash(tokens(text), n=4, k=64), "terms": dict(tf.most_common(80)),
            "norm_topic": norm_title(topic_title), "norm_title": norm_title(article_title)}


def _cosine(a: dict, b: dict, idf: dict) -> float:
    num = sum(a[k] * b[k] * idf.get(k, 1.0) ** 2 for k in a.keys() & b.keys())
    da = math.sqrt(sum((v * idf.get(k, 1.0)) ** 2 for k, v in a.items()))
    db = math.sqrt(sum((v * idf.get(k, 1.0)) ** 2 for k, v in b.items()))
    return num / (da * db) if da and db else 0.0


class DuplicateChecker:
    def __init__(self, articles: list[dict], settings: dict):
        self.articles = articles
        self.cfg = settings["duplicates"]

    # -------------------------------------------------------- konu (ön kontrol)
    def check_topic(self, *, pageid, url: str, title: str) -> list[str]:
        norm, reasons = norm_title(title), []
        for a in self.articles:
            fp = a.get("fingerprint") or {}
            if a.get("pageid") == pageid:
                reasons.append(f"aynı Wikipedia sayfa kimliği ({pageid}) '{a['category']}' kategorisinde yayımlanmış")
            elif a.get("source_url") == url:
                reasons.append(f"aynı kaynak URL'si '{a['category']}' kategorisinde yayımlanmış")
            elif fp.get("norm_topic") == norm:
                reasons.append(f"aynı normalleştirilmiş konu adı '{a['category']}' kategorisinde yayımlanmış")
            if reasons:
                break
        return reasons

    # -------------------------------------------------------- makale (son kontrol)
    def check_article(self, *, text: str, topic_title: str, article_title: str) -> dict:
        fp = fingerprint(text, topic_title, article_title)
        t_thr, c_thr, s_thr = (float(self.cfg[k]) for k in ("title_threshold", "content_threshold", "semantic_threshold"))
        df: Counter = Counter()
        for a in self.articles:
            df.update((a.get("fingerprint") or {}).get("terms", {}).keys())
        n = max(1, len(self.articles))
        idf = {k: math.log((1 + n) / (1 + v)) + 1 for k, v in df.items()}
        best = {"title": 0.0, "content": 0.0, "semantic": 0.0}
        reasons = []
        for a in self.articles:
            old = a.get("fingerprint") or {}
            ts = max(difflib.SequenceMatcher(None, fp["norm_title"], old.get("norm_title", "")).ratio(),
                     difflib.SequenceMatcher(None, fp["norm_topic"], old.get("norm_topic", "")).ratio(),
                     jaccard(set(fp["norm_title"].split()), set(old.get("norm_title", "").split())))
            cs = minhash_similarity(fp["minhash"], old.get("minhash", []))
            ss = _cosine(fp["terms"], old.get("terms", {}), idf) if self.articles else 0.0
            for key, val in (("title", ts), ("content", cs), ("semantic", ss)):
                best[key] = max(best[key], val)
            if ts >= t_thr:
                reasons.append(f"başlık '{a['title']}' ile çok benzer ({ts:.2f})")
            if cs >= c_thr:
                reasons.append(f"içerik '{a['title']}' ile çok benzer ({cs:.2f})")
            if ss >= s_thr:
                reasons.append(f"anlamsal olarak '{a['title']}' ile çok benzer ({ss:.2f})")
        return {"duplicate": bool(reasons), "reasons": reasons[:5], "scores": {k: round(v, 3) for k, v in best.items()},
                "fingerprint": fp}
