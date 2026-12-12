"""Yapay zekâsız (yerel) haber derleyici.

Servisler kullanılamadığında (kota bitti, anahtar yok, çağrı sınırı doldu) akış boş kalmasın diye kullanılır.
Hiçbir şey uydurulmaz: başlık, açıklama ve metin yalnızca kaynak haberin kendi sözcüklerinden kurulur.

Başlık kuralları (Yoast): 50-60 karakter, yalnızca harf-rakam-boşluk (noktalama, ünlem, noktalı virgül, iki nokta,
tırnak yok), odak anahtar kelime başlığın başında, aynı kelime açıklamada ve ilk paragrafta geçer.
Kademe 1 (seo="tam"): başlık haberin kendi cümlelerinden/yan cümleciklerinden seçilir, kaynak başlıkla konu uyumu
şarttır. Kademe 2 (seo="kısmi"): uygun cümlecik yoksa kaynak başlık yalnızca noktalamadan arındırılarak kullanılır
(uzunluk/odak kelime kuralları tutmayabilir). config.NEWS_LOCAL_STRICT True ise kademe 2 yazılmaz, haber atlanır.
"""
import re
from difflib import SequenceMatcher

from . import article, config

_SENT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“‘'])")
_PCT = re.compile(r"%\s*(\d+)")
_DROP = re.compile(r"[\'’‘`´]")                        # kesme işareti silinir (Sırbistan'da -> Sırbistanda)
_OTHER = re.compile(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû ]")  # kalan her işaret boşluk olur
_STOP = {"için", "ile", "gibi", "daha", "olarak", "sonra", "önce", "karşı", "kadar", "ancak", "çok", "yeni", "bile",
         "ayrıca", "ancak", "fakat", "ama", "veya", "yani", "çünkü", "ise", "değil", "olan", "oldu", "olduğu"}
_BAD_END = {"ve", "ile", "için", "gibi", "de", "da", "ki", "mi", "mı", "mu", "mü", "ama", "ancak", "fakat", "veya",
            "ise", "bir", "bu", "şu", "o", "her", "çok", "daha", "en", "ya", "hem", "kadar", "göre", "ayrıca"}
_BAD_START = {"bu", "şu", "o", "bunun", "buna", "bunu", "onun", "ona", "onu", "ancak", "ama", "fakat", "ayrıca",
              "ise", "ve", "ile", "çünkü", "yani", "veya", "ki", "de", "da", "onlar", "bunlar", "dün", "bugün",
              "geçen", "kendisi", "kendisini"}


def _stems_of(raw):
    """Kesme işaretinden önceki kök de sayılır (TRT'den -> trt)."""
    return {k for _, k in _sig(re.sub(r"['’‘`´]\w*", " ", raw or ""))} | {k for _, k in _sig(clean_title(raw))}


def clean_title(t):
    """Yalnızca harf, rakam ve boşluk bırakır; sözcük eklemez."""
    t = _PCT.sub(r"yüzde \1", t or "")
    t = _DROP.sub("", t)
    t = re.sub(r"(?<=\d)[.,](?=\d)", "QQSEPQQ", t)   # sayıdaki ondalık/binlik ayracı kaynaktaki gibi kalır (67,5)
    t = _OTHER.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip().replace("QQSEPQQ", ",")
    return t


def _sentences(par):
    return [s.strip() for s in _SENT.split(par) if s.strip()]


def _paragraphs(text):
    seen, out = [], []
    for p in re.split(r"\n+", text or ""):
        p = re.sub(r"\s+", " ", p).strip()
        if len(article.words(p)) < 6:
            continue
        key = article.tr_lower(p)
        if any(key in x or x in key for x in seen):  # aynı bilgi iki kez gelmesin
            continue
        seen.append(key)
        out.append(p)
    return out


def _sig(text):
    """Önemli sözcükler: (sözcük, 5 harflik kök)."""
    out = []
    for w in article.words(text):
        lw = article.tr_lower(w)
        if (len(lw) > 3 or (len(w) == 3 and w.isupper())) and lw not in _STOP and not lw.isdigit():
            out.append((w, lw[:4]))
    return out


def _ok_edges(t):
    ws = article.words(t)
    return bool(ws) and article.tr_lower(ws[-1]) not in _BAD_END and article.tr_lower(ws[0]) not in _BAD_START


def _clauses(sentence):
    """Cümlenin virgülle ayrılmış ardışık parçaları (i..j) ve tamamı."""
    raw = [x.strip() for x in re.split(r",\s*", sentence.rstrip(".…")) if x.strip()]
    for i in range(len(raw)):
        for j in range(i, len(raw)):
            yield ", ".join(raw[i:j + 1])


def build_title(src_title, paragraphs, known=()):
    """(başlık, kaynak) ya da None. Başlık haberin kendi cümlelerinden seçilir."""
    base = clean_title(src_title)
    tstems = _stems_of(src_title)
    cands = []  # (aday, kaynak_cümle_sırası)
    sents = [s for p in paragraphs[:3] for s in _sentences(p)][:8]
    for n, s in enumerate(sents):
        if s.endswith("?") or s[:1] in "\"“‘'":
            continue
        for c in _clauses(s):
            cands.append((c, n))
    cands.append((src_title, -1))
    best, best_score = None, -1.0
    for raw, n in cands:
        t = clean_title(raw)
        if not config.SEO_TITLE_MIN <= len(t) <= config.SEO_TITLE_MAX or not _ok_edges(t):
            continue
        if t[:1].islower():
            continue
        stems = _stems_of(raw)
        shared = len(stems & tstems)
        if tstems and (shared < 1 or shared / len(tstems) < 0.25):
            continue  # kaynak başlıkla konu uyumu yok
        if any(SequenceMatcher(None, article.tr_lower(t), article.tr_lower(clean_title(k))).ratio() > 0.85 for k in known):
            continue
        first = _sig(t)[:1]
        score = shared / max(len(tstems), 1) * 2 + (1.0 if first and first[0][1] in tstems else 0.0)
        score += 0.5 if n == 0 else 0.0
        if SequenceMatcher(None, article.tr_lower(t), article.tr_lower(base)).ratio() > 0.9:
            score -= 0.7  # başlığın değişmesi istenir; yalnızca başka aday yoksa kaynak başlık kalır
        if score > best_score:
            best, best_score = t, score
    return best


def _focus(title, meta, first_par):
    """Başlığın başındaki 1-3 sözcüklük ifade; açıklamada ve ilk paragrafta da aynen geçmeli."""
    ws = article.words(title)
    lm, lp, lt = article.tr_lower(meta), article.tr_lower(first_par), article.tr_lower(title)
    for n in (3, 2, 1):
        for i in range(0, min(4, len(ws) - n + 1)):
            ph = " ".join(ws[i:i + n])
            lph = article.tr_lower(ph)
            if len(ph) < 4 or lt.find(lph) > 25:
                continue
            if all(article.tr_lower(w) in _STOP or len(w) < 4 for w in ws[i:i + n]):
                continue
            if lph in lm and lph in lp:
                return ph
    return ""


def _meta(paragraphs):
    meta = ""
    for p in paragraphs:
        for s in _sentences(p):
            meta = (meta + " " + s).strip()
            if len(meta) >= config.META_MIN:
                break
        if len(meta) >= config.META_MIN:
            break
    if len(meta) > config.META_MAX:
        cut = meta[:config.META_MAX]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        meta = cut[:end + 1] if end >= config.META_MIN else cut.rsplit(" ", 1)[0].rstrip(" ,;:-–—") + "…"
    return meta


def _blocks(paragraphs):
    limit = config.NEWS_LOCAL_MAX_WORDS
    blocks, used = [], 0
    for p in paragraphs:
        take = []
        for sent in _sentences(p):
            n = len(article.words(sent))
            if used + n > limit and (used or take):
                break
            take.append(sent)
            used += n
        if take:
            blocks.append(["p", " ".join(take)])
        if used >= limit:
            break
    return blocks, used


def _focus_any(title, meta, first_par):
    """Kademe 2 için odak: başlıkta geçen, açıklama ve girişte de bulunan en baştaki ifade; yoksa ilk önemli sözcük."""
    ph = _focus(title, meta, first_par)
    if ph:
        return ph
    lm, lp = article.tr_lower(meta), article.tr_lower(first_par)
    ws = article.words(title)
    for n in (3, 2, 1):
        for i in range(len(ws) - n + 1):
            cand = " ".join(ws[i:i + n])
            lc = article.tr_lower(cand)
            if len(cand) >= 4 and lc in lm and lc in lp and not all(article.tr_lower(w) in _STOP for w in ws[i:i + n]):
                return cand
    sig = _sig(title)
    return sig[0][0] if sig else (ws[0] if ws else "")


def compose(cat, src, known_titles=()):
    """{'title','desc','keywords','blocks','seo'} sözlüğü; yazılacak bilgi yoksa article.ArticleError."""
    paragraphs = _paragraphs(src.get("text", ""))
    blocks, used = _blocks(paragraphs)
    if used < config.NEWS_LOCAL_MIN_WORDS:
        raise article.ArticleError(f"yerel haber için kaynak çok kısa ({used} sözcük)")
    meta = _meta([b[1] for b in blocks])
    title = build_title(src.get("title"), paragraphs, known_titles)
    focus, seo = "", "tam"
    if title and config.META_MIN <= len(meta) <= config.META_MAX + 1:
        focus = _focus(title, meta, blocks[0][1])
    if not focus:
        if config.NEWS_LOCAL_STRICT:
            raise article.ArticleError("kusursuz başlık/odak kelime kurulamadı (NEWS_LOCAL_STRICT)")
        title, seo = clean_title(src.get("title")), "kısmi"
        if len(title) < 4:
            raise article.ArticleError("kaynak başlık çok kısa")
        if article.tr_lower(title) in {article.tr_lower(clean_title(k)) for k in known_titles}:
            raise article.ArticleError("başlık mevcut bir haberle aynı")
        focus = _focus_any(title, meta, blocks[0][1])
    extra = [w for w, _ in _sig(title) if article.tr_lower(w) not in article.tr_lower(focus)][:3]
    return {"title": title, "desc": meta, "keywords": [focus] + extra + [cat["name"]], "blocks": blocks, "seo": seo}
