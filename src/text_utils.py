"""Metin yardımcıları: Türkçe normalizasyon, kelime/cümle ayrıştırma, benzerlik ölçümü."""
from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from datetime import datetime

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

_TR_MAP = str.maketrans({"ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i", "I": "i",
                         "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u"})
WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ\"“‘'(])")
STOPWORDS = {"ve", "bir", "bu", "da", "de", "ile", "icin", "olarak", "gibi", "en", "cok", "daha", "ki", "ya", "veya",
             "ama", "fakat", "ancak", "o", "su", "her", "bazi", "tum", "the", "of", "and", "in", "to", "a", "is",
             "on", "for", "by", "with", "at", "from", "an", "as", "or", "ne", "mi", "mu", "ise", "kadar", "sonra"}


def _f(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.translate(_TR_MAP)).lower() if not unicodedata.combining(c))


MONTH_STOP = {_f(x) for x in AYLAR + GUNLER}


def fold(s: str) -> str:
    """Küçük harfe çevirir, Türkçe harfleri ve aksanları ASCII'ye indirger (karşılaştırma için)."""
    s = unicodedata.normalize("NFKD", (s or "").translate(_TR_MAP)).lower()
    return "".join(c for c in s if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    return WORD_RE.findall(text or "")


def word_count(text: str) -> int:
    return len(words(text))


def tokens(text: str) -> list[str]:
    return [fold(w) for w in words(text)]


def stem(tok: str) -> str:
    """Kaba kök: ayraçtan sonrasını at, ilk 5 karakteri al (Türkçe ekleri tolere eder)."""
    t = tok.split("'")[0].split("’")[0]
    return t[:5]


def stems(text: str, drop_stop: bool = True) -> list[str]:
    out = []
    for t in tokens(text):
        if drop_stop and t in STOPWORDS:
            continue
        s = stem(t)
        if len(s) >= 3 or s.isdigit():
            out.append(s)
    return out


def sentences(text: str) -> list[str]:
    text = " ".join((text or "").split())
    return [s for s in SENT_SPLIT.split(text) if s.strip()]


def norm_title(s: str) -> str:
    """Konu adını karşılaştırma için normalleştirir (parantez, noktalama, büyük/küçük harf, aksan)."""
    s = re.sub(r"\(.*?\)", " ", s or "")
    s = fold(s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def slugify(s: str, max_len: int = 70) -> str:
    s = re.sub(r"['’]", "", fold(s))
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > max_len:
        s = s[:max_len].rsplit("-", 1)[0] or s[:max_len]
    return s.strip("-")


def smart_trim(text: str, limit: int) -> str:
    """Metni sınırın altına, cümle ya da kelime sınırında keser (üç nokta eklemeden)."""
    t = " ".join((text or "").split())
    if len(t) <= limit:
        return t
    cut = t[:limit]
    m = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if m >= int(limit * 0.6):
        return cut[:m + 1].strip()
    cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return cut.rstrip(" ,;:-–—(") .strip()


def sha(text: str, n: int = 10) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:n]


def tr_date(iso: str) -> str:
    try:
        y, m, d = (int(x) for x in (iso or "")[:10].split("-"))
        return f"{d} {AYLAR[m - 1]} {y}"
    except (ValueError, IndexError):
        return ""


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- benzerlik
_P = (1 << 61) - 1
_RNG = random.Random(1337)
_COEF = [(_RNG.randrange(1, _P), _RNG.randrange(0, _P)) for _ in range(64)]


def _h64(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "big")


def shingles(toks: list[str], n: int) -> set[str]:
    return {" ".join(toks[i:i + n]) for i in range(max(0, len(toks) - n + 1))}


def minhash(toks: list[str], n: int = 4, k: int = 64) -> list[int]:
    sh = shingles(toks, n)
    if not sh:
        return [0] * k
    hs = [_h64(s) for s in sh]
    return [min((a * h + b) % _P for h in hs) for a, b in _COEF[:k]]


def minhash_similarity(a: list[int], b: list[int]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(1 for x, y in zip(a, b) if x == y) / len(a)


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def longest_common_run(a: list[str], b: list[str], n: int = 6) -> int:
    """a ile b arasındaki en uzun ortak art arda kelime dizisinin uzunluğu (n'den kısa diziler yok sayılır)."""
    if len(a) < n or len(b) < n:
        return 0
    index: dict[tuple, list[int]] = {}
    for j in range(len(b) - n + 1):
        index.setdefault(tuple(b[j:j + n]), []).append(j)
    best, i = 0, 0
    while i <= len(a) - n:
        hits = index.get(tuple(a[i:i + n]))
        if not hits:
            i += 1
            continue
        local = 0
        for j in hits[:50]:
            k = n
            while i + k < len(a) and j + k < len(b) and a[i + k] == b[j + k]:
                k += 1
            local = max(local, k)
        best = max(best, local)
        i += max(1, local - n + 1)
    return best


def shared_shingle_share(a: list[str], b: list[str], n: int = 6) -> float:
    """a'nın n'li dizilerinin ne kadarı b'de de var (0-1)."""
    sa = shingles(a, n)
    if not sa:
        return 0.0
    return len(sa & shingles(b, n)) / len(sa)
