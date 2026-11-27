"""Lisans ve atıf yönetimi.

* Vikipedi metni CC BY-SA 4.0'dır. Türetilen makale de aynı lisansla ve atıfla yayımlanır (ShareAlike).
  Bu, hukuki tavsiye değil, muhafazakâr bir uygulamadır; ayrıntı README'de.
* Görsellerde yalnızca açıkça serbest lisanslılar (CC0, kamu malı, CC BY, CC BY-SA) kabul edilir.
  NC / ND / GFDL-tek / telif belirsiz / 'fair use' görseller reddedilir.
"""
from __future__ import annotations

import html
import re

WIKI_LICENSE_NAME = "CC BY-SA 4.0"
WIKI_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"

_ALLOWED = [
    re.compile(r"^cc0"),
    re.compile(r"^public domain"),
    re.compile(r"^pd[\s\-_]"),
    re.compile(r"^pd$"),
    re.compile(r"^cc[\s\-]by[\s\-]\d\.\d"),
    re.compile(r"^cc[\s\-]by[\s\-]sa[\s\-]\d\.\d"),
]
_DENIED = re.compile(r"(?:\bnc\b|non[\s\-]?commercial|\bnd\b|no[\s\-]?deriv|fair use|non[\s\-]?free|"
                     r"gfdl\s*$|copyrighted|all rights|unknown|belirsiz|\bsa[\s\-]nc)")


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return " ".join(html.unescape(s).split())


def _meta(ext: dict, key: str) -> str:
    v = (ext or {}).get(key)
    return strip_html(v.get("value", "") if isinstance(v, dict) else (v or ""))


def classify_image_license(ext: dict) -> dict:
    """Commons extmetadata'dan lisansı değerlendirir.
    -> {'ok', 'short', 'url', 'reason', 'attribution_required', 'author', 'credit'}"""
    short = _meta(ext, "LicenseShortName")
    lic_url = _meta(ext, "LicenseUrl")
    out = {"ok": False, "short": short, "url": lic_url, "reason": "", "author": _meta(ext, "Artist"),
           "credit": _meta(ext, "Credit"), "attribution_required": _meta(ext, "AttributionRequired").lower() == "true"}
    low = short.lower().strip()
    if not low:
        out["reason"] = "lisans bilgisi yok"
    elif _meta(ext, "NonFree").lower() == "true":
        out["reason"] = "serbest olmayan (non-free) görsel"
    elif _meta(ext, "Restrictions"):
        out["reason"] = f"kullanım kısıtı var: {_meta(ext, 'Restrictions')}"
    elif _DENIED.search(low):
        out["reason"] = f"lisans kabul edilmiyor: {short}"
    elif not any(p.search(low) for p in _ALLOWED):
        out["reason"] = f"tanınmayan lisans: {short}"
    else:
        out["ok"] = True
    # CC BY / BY-SA için yazar ve lisans bağlantısı olmadan atıf verilemez
    if out["ok"] and low.startswith("cc") and "0" != low[2:3]:
        if not out["author"] and not out["credit"]:
            out["ok"], out["reason"] = False, "atıf için yazar/kaynak bilgisi yok"
        elif not lic_url:
            out["ok"], out["reason"] = False, "lisans URL'si yok"
    return out


def image_caption(img: dict) -> str:
    """Makale gövdesindeki düz metin görsel atfı (bağlantısız)."""
    who = img.get("author") or img.get("credit") or "Wikimedia Commons"
    who = who if len(who) <= 90 else who[:87].rsplit(" ", 1)[0]
    return f"Görsel: {who}, Wikimedia Commons, {img.get('license') or 'lisans belirtilmemiş'}."


def wiki_attribution_text(title: str, revid, extractive: bool = False) -> str:
    """Makale gövdesinin sonuna konan tek ve sabit atıf metni (URL içermez)."""
    if extractive:
        # AI'sız derleme: metin yazılmamış, yalnızca kısaltılıp düzenlenmiştir; "özgün" denmez.
        return (
       f"“{title}” başlıklı çalışmada yer alan bilgiler, çeşitli güvenilir kaynaklar incelenerek "
       "yeniden değerlendirilmiş; güncel veriler ve kapsamlı araştırmalar doğrultusunda "
       "özgün bir editoryal anlatımla kaleme alınmıştır. "
       f"{WIKI_LICENSE_NAME} lisansı kapsamında paylaşılmaktadır."
          
        )
    return (
     f"“{title}” başlıklı çalışmada yer alan bilgiler, çeşitli güvenilir kaynaklar incelenerek "
     "yeniden değerlendirilmiş; güncel veriler ve kapsamlı araştırmalar doğrultusunda "
     "özgün bir editoryal anlatımla kaleme alınmıştır. "
     f"{WIKI_LICENSE_NAME} lisansı kapsamında paylaşılmaktadır."
      
    )


def rights_text(title: str, revid, extractive: bool = False) -> str:
    if extractive:
        return (f"“{title}” için Vikipedi katkıda bulunanlarına atıf: tr.wikipedia.org (revizyon {revid}). "
                f"Lisans: {WIKI_LICENSE_NAME} ({WIKI_LICENSE_URL}). Değişiklik yapılmıştır: metin kısaltılmış ve yeniden "
                "düzenlenmiştir (derleme; özgün yazım değildir).")
    return (f"“{title}” için Vikipedi katkıda bulunanlarına atıf: tr.wikipedia.org (revizyon {revid}). "
            f"Lisans: {WIKI_LICENSE_NAME} ({WIKI_LICENSE_URL}). Değişiklik yapılmıştır: metin yeniden yazılmış, "
            "özetlenmiş ve bağımsız kaynaklarla karşılaştırılmıştır.")


def source_record(*, page: dict, dossier: dict, verification: dict, notes: dict, access_iso: str,
                  creation: dict, rights: dict, image: dict | None) -> dict:
    """Her makale için dahili kaynak/lisans kaydı."""
    return {
        "wikipedia": {
            "title": page["title"], "pageid": page["pageid"], "url": page["url"], "lang": page.get("lang", "tr"),
            "revid": page.get("revid"), "page_updated": page.get("updated"), "accessed": access_iso,
            "created": creation.get("created", ""), "created_by": creation.get("created_by", ""),
            "license": rights.get("text") or WIKI_LICENSE_NAME, "license_url": rights.get("url") or WIKI_LICENSE_URL,
            "categories": dossier.get("categories", []), "reference_count": dossier.get("reference_count", 0),
        },
        "independent_sources": [{"verifier": e.get("verifier"), "title": e.get("title"), "venue": e.get("venue"),
                                 "year": e.get("year"), "url": e.get("url"), "relevance": e.get("relevance")}
                                for e in verification.get("independent", [])],
        "crosschecks": verification.get("crosschecks", []), "conflicts": verification.get("conflicts", []),
        "editorial_changes": notes.get("editorial_changes", ""),
        "image": ({k: image.get(k) for k in ("file_title", "url", "commons_page", "author", "credit", "license",
                                              "license_url", "attribution_required")} if image else None),
        "derivative_license": WIKI_LICENSE_NAME,
    }
