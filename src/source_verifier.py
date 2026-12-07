"""Bağımsız kaynak doğrulama.

Wikipedia tek başına yeterli sayılmaz. Her konu için anahtarsız (ücretsiz) akademik / kurumsal API'lerden
kanıt aranır:

* OpenAlex ve Crossref  -> hakemli yayınlar, dergiler, üniversite yayınları
* The Met Collection    -> müze kayıtları (sanat, arkeoloji, tarih)
* NASA Image Library    -> uzay kurumu kayıtları
* Library of Congress   -> kütüphane / arşiv kayıtları
* Wikidata              -> yapılandırılmış veriyle TARİH çapraz kontrolü (bağımsız kaynak olarak SAYILMAZ)

Yeterli sayıda ve yeterince alakalı bağımsız kanıt bulunamazsa makale üretilmez.
Hangi doğrulayıcıların kullanılacağı config/categories.json içinde kategori başına belirlenir.
Bir doğrulayıcının çökmesi tüm doğrulamayı düşürmez; hepsi ağ nedeniyle çökerse VerifierInfraError atılır.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .http_client import HttpClient, HttpError
from .text_utils import fold, stem, STOPWORDS


class VerifierInfraError(RuntimeError):
    """Doğrulayıcıların tamamı altyapı nedeniyle yanıt vermedi (konu başarısızlığı sayılmaz)."""


def _sig_tokens(q: str) -> list[str]:
    out = []
    for t in re.findall(r"[a-z0-9]+", fold(q)):
        if len(t) > 2 and t not in STOPWORDS:
            out.append(t)
    return out


def relevance(query: str, title: str, snippet: str = "") -> tuple[float, float]:
    """(başlık+özet kapsama oranı, başlık kapsama oranı). Sorgu sözcüklerinin ne kadarı bulundu."""
    qt = _sig_tokens(query)
    if not qt:
        return 0.0, 0.0
    ft, fs = fold(title), fold(snippet)
    in_title = sum(1 for t in qt if t in ft)
    in_all = sum(1 for t in qt if t in ft or t in fs)
    return in_all / len(qt), in_title / len(qt)


def _evidence(verifier, etype, title, venue, year, url, snippet, query, min_rel):
    total, in_title = relevance(query, title, snippet)
    ok = total >= min_rel and (in_title >= 0.5 or len(_sig_tokens(query)) == 1 and in_title == 1.0)
    return ({"verifier": verifier, "type": etype, "title": " ".join((title or "").split()),
             "venue": venue or "", "year": year, "url": url or "", "snippet": " ".join((snippet or "").split())[:600],
             "relevance": round(total, 2)} if ok and title and url else None)


# --------------------------------------------------------------------- doğrulayıcılar
def _openalex(http: HttpClient, query: str, n: int, min_rel: float, contact: str):
    params = {"search": query, "per-page": str(n),
              "select": "id,doi,title,publication_year,primary_location,abstract_inverted_index,type"}
    if contact:
        params["mailto"] = contact
    d = http.get_json("https://api.openalex.org/works", params=params)
    out = []
    for w in d.get("results") or []:
        inv = w.get("abstract_inverted_index") or {}
        pos = sorted((p, word) for word, ps in inv.items() for p in ps)
        abstract = " ".join(word for _, word in pos)
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        e = _evidence("openalex", "academic", w.get("title"), src.get("display_name"), w.get("publication_year"),
                      w.get("doi") or loc.get("landing_page_url") or w.get("id"), abstract, query, min_rel)
        if e:
            out.append(e)
    return out


def _crossref(http: HttpClient, query: str, n: int, min_rel: float, contact: str):
    d = http.get_json("https://api.crossref.org/works",
                      params={"query.bibliographic": query, "rows": str(n),
                              "select": "title,container-title,URL,issued,abstract,type,publisher"})
    out = []
    for w in (d.get("message") or {}).get("items") or []:
        title = (w.get("title") or [""])[0]
        venue = (w.get("container-title") or [w.get("publisher") or ""])[0]
        year = ((w.get("issued") or {}).get("date-parts") or [[None]])[0][0]
        abstract = re.sub(r"<[^>]+>", " ", w.get("abstract") or "")
        e = _evidence("crossref", "academic", title, venue, year, w.get("URL"), abstract, query, min_rel)
        if e:
            out.append(e)
    return out


def _met(http: HttpClient, query: str, n: int, min_rel: float, contact: str):
    base = "https://collectionapi.metmuseum.org/public/collection/v1"
    d = http.get_json(f"{base}/search", params={"q": query, "title": "true"})
    out = []
    for oid in (d.get("objectIDs") or [])[:min(n, 5)]:
        o = http.get_json(f"{base}/objects/{oid}")
        snippet = " ".join(str(o.get(k) or "") for k in ("culture", "period", "objectDate", "medium", "department"))
        e = _evidence("met", "museum", o.get("title"), "The Metropolitan Museum of Art", o.get("objectEndDate"),
                      o.get("objectURL"), snippet, query, min_rel)
        if e:
            out.append(e)
    return out


def _nasa(http: HttpClient, query: str, n: int, min_rel: float, contact: str):
    d = http.get_json("https://images-api.nasa.gov/search", params={"q": query, "media_type": "image"})
    out = []
    for it in ((d.get("collection") or {}).get("items") or [])[:n]:
        data = (it.get("data") or [{}])[0]
        year = (data.get("date_created") or "")[:4]
        e = _evidence("nasa", "space-agency", data.get("title"), "NASA", int(year) if year.isdigit() else None,
                      f"https://images.nasa.gov/details/{data.get('nasa_id')}" if data.get("nasa_id") else "",
                      data.get("description") or "", query, min_rel)
        if e:
            out.append(e)
    return out


def _loc(http: HttpClient, query: str, n: int, min_rel: float, contact: str):
    d = http.get_json("https://www.loc.gov/search/", params={"q": query, "fo": "json", "c": str(n)})
    out = []
    for r in d.get("results") or []:
        desc = r.get("description")
        desc = " ".join(desc) if isinstance(desc, list) else (desc or "")
        date = str(r.get("date") or "")[:4]
        e = _evidence("loc", "library", r.get("title"), "Library of Congress", int(date) if date.isdigit() else None,
                      r.get("url") or r.get("id"), desc, query, min_rel)
        if e:
            out.append(e)
    return out


VERIFIERS = {"openalex": _openalex, "crossref": _crossref, "met": _met, "nasa": _nasa, "loc": _loc}


# --------------------------------------------------------------------- Wikidata çapraz kontrolü
WD_PROPS = {"P569": "doğum tarihi", "P570": "ölüm tarihi", "P571": "kuruluş/yapım tarihi", "P580": "başlangıç tarihi",
            "P582": "bitiş tarihi", "P575": "keşif tarihi", "P577": "yayın tarihi"}


def _year_of(value: str) -> int | None:
    m = re.match(r"^([+-])(\d{1,})-", value or "")
    return int(m.group(2)) if m else None


def wikidata_crosscheck(http: HttpClient, qid: str, source_text: str) -> dict:
    """Wikidata'daki yılların Vikipedi metninde geçip geçmediğine bakar. -> {'checks', 'conflicts', 'en_label'}"""
    d = http.get_json("https://www.wikidata.org/w/api.php",
                      params={"action": "wbgetentities", "ids": qid, "props": "labels|claims",
                              "languages": "en|tr", "format": "json"})
    ent = (d.get("entities") or {}).get(qid) or {}
    labels = ent.get("labels") or {}
    out = {"checks": [], "conflicts": [], "en_label": (labels.get("en") or {}).get("value", "")}
    for prop, label in WD_PROPS.items():
        for claim in (ent.get("claims") or {}).get(prop, [])[:2]:
            val = (((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {})
            y = _year_of(val.get("time", "")) if isinstance(val, dict) else None
            if y is None:
                continue
            found = bool(re.search(rf"(?<!\d){y}(?!\d)", source_text))
            out["checks"].append({"property": label, "year": y, "in_wikipedia_text": found})
            if not found:
                out["conflicts"].append(f"Wikidata {label} olarak {y} yılını gösteriyor; Vikipedi metninde bu yıl geçmiyor.")
    return out


# --------------------------------------------------------------------- ana fonksiyon
def verify(dossier: dict, category: dict, http: HttpClient, settings: dict, log=print, now=None) -> dict:
    cfg = settings["verification"]
    min_rel, per = float(cfg["min_relevance"]), int(cfg["results_per_source"])
    contact = settings["site"].get("contact_email", "")
    queries = []
    if dossier.get("en_title"):
        queries.append(dossier["en_title"])
    queries.append(re.sub(r"\s*\(.*?\)", "", dossier["title"]).strip())
    queries = list(dict.fromkeys(q for q in queries if q))

    crosschecks, conflicts, errors, found = [], [], [], []
    en_label = ""
    if dossier.get("wikibase_item"):
        try:
            wd = wikidata_crosscheck(http, dossier["wikibase_item"], dossier["text"])
            crosschecks, conflicts, en_label = wd["checks"], wd["conflicts"], wd["en_label"]
            if en_label and en_label not in queries:
                queries.insert(0, en_label)
        except (HttpError, ValueError) as e:
            errors.append(f"wikidata: {e}")

    attempted = infra = 0
    for name in category.get("verifiers", []):
        fn = VERIFIERS.get(name)
        if not fn:
            log(f"::warning::bilinmeyen doğrulayıcı: {name}")
            continue
        for q in queries[:2]:
            attempted += 1
            try:
                found += fn(http, q, per, min_rel, contact)
            except (HttpError, ValueError, KeyError, TypeError) as e:
                errors.append(f"{name}: {e}")
                if isinstance(e, HttpError):
                    infra += 1
    if attempted and infra == attempted:
        raise VerifierInfraError("bağımsız kaynak servislerinin hiçbiri yanıt vermedi: " + "; ".join(errors[:3]))

    seen, unique = set(), []
    for e in sorted(found, key=lambda x: -x["relevance"]):
        key = fold(e["title"])[:80]
        if key not in seen:
            seen.add(key)
            unique.append(e)
    need = int(category.get("min_independent_sources", cfg["min_independent_sources"]))
    ok = len(unique) >= need
    return {
        "independent": unique[:10], "crosschecks": crosschecks, "conflicts": conflicts, "queries": queries,
        "errors": errors, "sufficient": ok, "required": need,
        "reason": "" if ok else f"yeterli bağımsız kaynak yok ({len(unique)}/{need})",
        "checked_at": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
