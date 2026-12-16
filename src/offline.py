"""Yapay zekâsız (LLM'siz) makale derleyici.

Türkçe Vikipedi maddesinin temizlenmiş metnini, maddenin kendi bölümlerini koruyarak makale yapısına
(giriş + H2/H3 bölümleri) dönüştürür. Hiçbir harici servis ya da anahtar gerekmez. Metin Vikipedi'den
(CC BY-SA 4.0) alındığı için kaynak ve lisans notu her makalede verilir; 'yeniden yazım' iddiası yoktur.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from . import article, config, wiki

_SKIP_SECTIONS = {"galeri", "notlar", "bibliyografya", "kaynakça", "kaynaklar", "dış bağlantılar", "ayrıca bakınız",
                  "sonnotlar", "referanslar", "dipnotlar", "ek okumalar", "konuyla ilgili yayınlar",
                  "önemli kaynaklar", "külliyat", "eserleri", "yapıtları", "filmografi", "diskografi"}
_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1$")
_PAREN = re.compile(r"\s*\([^()]*\)")
_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“‘'])")
_END = re.compile(r"[.!?…\"”’»)]$")
MAX_PARA_WORDS = 80
MAX_H2 = 10 ** 6  # bölüm sayısı sınırsız: maddenin tüm bölümleri korunur
MAX_H3_PER_H2 = 4
MIN_SECTION_WORDS = 40   # bundan kısa H2, öncekine katılır
MIN_SUB_WORDS = 50       # bundan kısa H3 başlık almaz
MAX_HEADING = 60
_SMALL = {"ve", "ile", "veya", "de", "da", "ki", "mi", "için", "ya", "ama"}
_VOWELS = "aeıioöuüâîû"

# Bölüm başlığındaki anahtar -> başlığa girecek isim öbeği (iyelik biçiminde)
_PERSON_ASPECTS = [
    ("siyasi", "Siyasi Kariyeri"), ("askerî", "Askerî Kariyeri"), ("askeri", "Askerî Kariyeri"),
    ("akademik", "Akademik Çalışmaları"), ("bilimsel", "Bilimsel Çalışmaları"), ("icat", "İcatları"),
    ("buluş", "Buluşları"), ("eser", "Eserleri"), ("yapıt", "Yapıtları"), ("müzik", "Müzik Kariyeri"),
    ("film", "Filmleri"), ("oyunculuk", "Oyunculuğu"), ("futbol", "Futbol Kariyeri"), ("spor", "Spor Kariyeri"),
    ("kariyer", "Kariyeri"), ("düşünce", "Düşünceleri"), ("felsefe", "Felsefesi"), ("saltanat", "Saltanatı"),
    ("hükümdarlık", "Hükümdarlığı"), ("yönetim", "Yönetimi"), ("başarı", "Başarıları"), ("ödül", "Ödülleri"),
    ("çalışma", "Çalışmaları"), ("miras", "Mirası"), ("etki", "Etkisi"),
]
_TOPIC_ASPECTS = [
    ("tarih", "Tarihi"), ("köken", "Kökeni"), ("arkeolojik", "Arkeolojik Önemi"), ("mimari", "Mimarisi"),
    ("özellik", "Özellikleri"), ("yapı", "Yapısı"), ("türler", "Türleri"), ("çeşit", "Çeşitleri"),
    ("yetiştirici", "Yetiştiriciliği"), ("üretim", "Üretimi"), ("tarım", "Tarımı"), ("kullanım", "Kullanım Alanları"),
    ("uygulama", "Uygulamaları"), ("yayılış", "Yayılışı"), ("coğraf", "Coğrafi Konumu"), ("iklim", "İklimi"),
    ("nüfus", "Nüfusu"), ("ekonomik", "Ekonomik Önemi"), ("ekonomi", "Ekonomisi"), ("kültür", "Kültürel Önemi"),
    ("kuram", "Kuramı"), ("teori", "Kuramı"), ("kural", "Kuralları"), ("işleyiş", "İşleyişi"), ("neden", "Nedenleri"),
    ("sonuç", "Sonuçları"), ("belirti", "Belirtileri"), ("tanı", "Tanısı"), ("tedavi", "Tedavisi"), ("etki", "Etkisi"),
]
_ASPECT_WORDS = sorted({a for _, a in _PERSON_ASPECTS + _TOPIC_ASPECTS} | {"Hayatı", "Önemi", "Katkıları", "Tanımı"},
                       key=len, reverse=True)
_ASPECT_RE = re.compile(r"\s+(?:" + "|".join(re.escape(a) for a in _ASPECT_WORDS) + r")\b", re.I)


class OfflinePool:
    """LLMPool ile aynı arayüzün boş hâli: pipeline'ın model yokken de çalışmasını sağlar."""
    calls = 0
    max_calls = 0
    providers = []

    def active(self):
        return [self]

    def complete(self, messages, avoid=()):
        raise article.ArticleError("yerel modda yapay zekâ servisi kullanılmaz")


def _clean_paragraph(line):
    p = unicodedata.normalize("NFC", line)
    p = re.sub(r"\[\d+\]|\[[a-zA-Z]\]", "", p)
    p = _PAREN.sub(lambda m: "" if article._BAD_CHARS.search(m.group(0)) else m.group(0), p)  # yabancı yazılı parantezler
    p = re.sub(r"\s+", " ", p).strip()
    if len(p) < 50 or len(article.words(p)) < 8 or not _END.search(p) or article._BAD_CHARS.search(p):
        return None
    return p


def _split_long(p):
    if len(article.words(p)) <= MAX_PARA_WORDS + 20:
        return [p]
    out, cur, n = [], [], 0
    for s in _SENT_SPLIT.split(p):
        w = len(article.words(s))
        if cur and n + w > MAX_PARA_WORDS:
            out.append(" ".join(cur))
            cur, n = [], 0
        cur.append(s)
        n += w
    if cur:
        out.append(" ".join(cur))
    return out


def _sections(text):
    """[(düzey, başlık, [paragraflar])]; düzey 0 = giriş."""
    secs, cur, skip = [], [0, None, []], False
    for line in text.splitlines():
        s = line.strip()
        m = _HEADING.match(s)
        if m:
            secs.append(cur)
            name = m.group(2).strip()
            skip = article.tr_lower(name) in _SKIP_SECTIONS
            cur = [min(len(m.group(1)), 3), None if skip else name, []]
            continue
        if skip:
            continue
        p = _clean_paragraph(s)
        if p:
            cur[2].extend(_split_long(p))
    secs.append(cur)
    return [(lvl, name, paras) for lvl, name, paras in secs if lvl == 0 or (name and paras)]


def _groups(secs):
    """H2 grupları: (başlık, [paragraflar], [(h3 başlık, [paragraflar])]). Boş H2'nin H3'leri H2'ye yükseltilir."""
    groups = []
    for lvl, name, paras in secs:
        if lvl == 2:
            groups.append([name, paras, []])
        elif lvl == 3:
            if groups:
                groups[-1][2].append((name, paras))
            else:
                groups.append([name, paras, []])
    out = []
    for name, paras, kids in groups:
        if paras:
            out.append((name, paras, kids))
        else:  # içeriksiz H2: altındaki H3'ler kendi başına H2 olur
            out.extend((k, kp, []) for k, kp in kids)
    return out


def _size(g):
    return sum(len(article.words(p)) for p in g[1]) + sum(len(article.words(p)) for _, ps in g[2] for p in ps)


def _upper(ch):
    return {"i": "İ", "ı": "I"}.get(ch, ch.upper())


def _title_case(text):
    out = []
    for i, w in enumerate(text.split()):
        if i and w.lower() in _SMALL:
            out.append(w.lower() if w == w.lower() or w[0].isupper() else w)
        else:
            out.append(_upper(w[0]) + w[1:] if w else w)
    return " ".join(out)


def _heading(name):
    """Bölüm başlığını kısa, temiz ve Başlık Düzeninde döndürür; kullanılamazsa None."""
    h = _PAREN.sub("", unicodedata.normalize("NFC", name))
    h = re.sub(r"\s+", " ", h).strip(" :;.-–—")
    if not h or article._BAD_CHARS.search(h):
        return None
    if len(h) > MAX_HEADING:
        h = h[:MAX_HEADING - 5].rsplit(" ", 1)[0].rstrip(" ,;:-–—")
    return _title_case(h) if len(h) >= 3 else None


def _is_person(src, cat):
    return bool(cat.get("person")) or bool(wiki._PERSON.search(src["text"][:500]))


def _is_proper(base, text):
    """Özel ad mı? Başlık sözcüğü metinde küçük harfle (çekimli de olsa) geçiyorsa cins addır."""
    w = base.split()[0]
    lw = article.tr_lower(w[0]) + w[1:]
    if lw == w:
        return True
    pat = rf"(?<![\wçğıöşüâîû]){re.escape(lw)}(?:nın|nin|nun|nün|ın|in|un|ün|ı|i|u|ü|da|de|ta|te|dan|den|tan|ten|lar|ler|a|e|ya|ye)?(?![\wçğıöşüâîû])"
    return not re.search(pat, text)


def _genitive(name, proper):
    """Türkçe tamlayan eki: özel adda kesmeli ('nin), cins adda bitişik (-in)."""
    last = name.split()[-1]
    low = article.tr_lower(last)
    vowels = [c for c in low if c in _VOWELS]
    if not proper and low.endswith("k") and len(vowels) > 1:
        name = name[:-1] + "ğ"
        low = low[:-1] + "ğ"
    v = vowels[-1] if vowels else "i"
    harmony = "ı" if v in "aıâ" else "i" if v in "eiî" else "u" if v in "ouû" else "ü"
    suffix = ("n" + harmony + "n") if low[-1] in _VOWELS else (harmony + "n")
    return f"{name}'{suffix}" if proper else f"{name}{suffix}"


def _aspects(names, person):
    found = []
    table = (_PERSON_ASPECTS + _TOPIC_ASPECTS) if person else _TOPIC_ASPECTS
    for n in names:
        low = article.tr_lower(n)
        for key, phrase in table:
            if key in low and phrase not in found:
                found.append(phrase)
                break
    return found


def _title(src, cat, names, person):
    """'Nikola Tesla'nın Hayatı ve İcatları' biçiminde, kategori adı ve yapay ek içermeyen SEO başlığı."""
    base = _PAREN.sub("", src["title"]).strip() or src["title"].strip()
    proper = person or _is_proper(base, src["text"])
    if not proper:
        base = _title_case(base)
    asp = _aspects(names, person)
    first, second = ("Hayatı", asp[0] if asp else "Katkıları") if person else \
        (asp[0] if asp else "Tanımı", asp[1] if len(asp) > 1 else "Önemi")
    gen = _genitive(base, proper)
    for t in (f"{gen} {first} ve {second}", f"{gen} {first}", f"{gen} Önemi"):
        if 15 <= len(t) <= 65:
            return t, base
    t = f"{gen} {first}"
    return (t[:65].rsplit(" ", 1)[0] if len(t) > 65 else t), base


def _seo_title(src, base, proper, person, heads):
    """Yoast uyumlu (SEO_TITLE_MIN-MAX karakter) başlık: odak anahtar kelime başta, makalenin gerçek bölüm
    adlarından kurulur (anlamsız dolgu yok). Üç kalıp ailesi makale kimliğine göre döndürülür ('üzerine' kalıbı yoktur); hiçbiri uymazsa None."""
    lo, hi, target = config.SEO_TITLE_MIN, config.SEO_TITLE_MAX, config.SEO_TITLE_TARGET
    names, seen = [], {article.tr_lower(base)}
    for h in heads:
        h = h.strip()
        key = article.tr_lower(h)
        if h and len(h) <= 30 and " ve " not in key and "," not in key and key not in seen and not any(w in article.tr_lower(base).split() for w in key.split()):
            seen.add(key)
            names.append(h)
    names = names[:8]
    asp = _aspects(names, person)
    if person:
        asp = ["Hayatı"] + [a for a in asp if a != "Hayatı"]
    gen = _genitive(base, proper)

    def join(parts):
        return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " ve " + parts[-1]

    def combos(items, sizes):
        import itertools
        return [list(c) for size in sizes for c in itertools.combinations(items, size)]

    families = [
        [f"{gen} {join(c)}" for c in combos(asp, (2, 3))],                    # Nikola Tesla'nın Hayatı, İcatları ve Mirası
        [f"{base}: {join(c)}" for c in combos(names, (2, 3, 4, 5))],          # Python: Tarihçe, Sözdizimi ve Sürümler
        [f"{base} – {join(c)}" for c in combos(names, (2, 3, 4, 5))],         # Python – Tarihçe, Sözdizimi ve Sürümler
    ]
    start = (int(src.get("pageid") or 0) + len(base)) % len(families)
    for off in range(len(families)):
        fits = [t for t in families[(start + off) % len(families)] if lo <= len(t) <= hi]
        if fits:
            return min(fits, key=lambda t: (abs(len(t) - target), t))
    return None


def _stem(title):
    m = _ASPECT_RE.search(title)
    cut = title[:m.start()] if m else title
    return article.tr_lower(re.split(r"['’]", cut)[0]).strip()


def _meta(intro, cat, base):
    text = ""
    for p in intro:
        for s in _SENT_SPLIT.split(_PAREN.sub("", p)):
            text = (text + " " + s).strip()
            if len(text) >= config.META_MIN:
                break
        if len(text) >= config.META_MIN:
            break
    if len(text) < config.META_MIN:
        text = (text + " " + cat["desc"]).strip()
    if article.tr_lower(base) not in article.tr_lower(text):  # Yoast: odak anahtar kelime açıklamada geçmeli
        text = f"{base}: {text}"
    if len(text) > config.META_MAX:
        text = text[:config.META_MAX - 1].rsplit(" ", 1)[0].rstrip(",;:-–") + "…"
    return text


def _wc(paras):
    return sum(len(article.words(p)) for p in paras)


def _tidy(groups, base):
    """Başlık hiyerarşisini sadeleştirir: kısa/farklı başlıklar, gereksiz H3 yok, H3 yalnızca >=2 kardeşle."""
    used = {article.tr_lower(base)}
    out = []  # [ad, paragraflar, [[h3 ad, paragraflar], ...]]
    for name, paras, kids in groups:
        h2 = _heading(name)
        if h2 is None or article.tr_lower(h2) in used:
            if out:  # tekrar/boş başlık: içerik öncekine katılır
                (out[-1][2][-1][1] if out[-1][2] else out[-1][1]).extend(paras)
                for _, kp in kids:
                    (out[-1][2][-1][1] if out[-1][2] else out[-1][1]).extend(kp)
                continue
            h2 = h2 or "Genel Bakış"
        used.add(article.tr_lower(h2))
        grp = [h2, list(paras), []]
        for kname, kparas in kids:
            h3 = _heading(kname)
            tail = grp[2][-1][1] if grp[2] else grp[1]
            if h3 is None or article.tr_lower(h3) in used or _wc(kparas) < MIN_SUB_WORDS or len(grp[2]) >= MAX_H3_PER_H2:
                tail.extend(kparas)
            else:
                used.add(article.tr_lower(h3))
                grp[2].append([h3, list(kparas)])
        if len(grp[2]) < 2:  # tek alt başlık gereksiz: içeriği H2'ye katılır
            for _, kp in grp[2]:
                grp[1].extend(kp)
            grp[2] = []
        if out and _wc(grp[1]) + sum(_wc(k[1]) for k in grp[2]) < MIN_SECTION_WORDS:
            prev = out[-1]
            (prev[2][-1][1] if prev[2] else prev[1]).extend(grp[1])
            for _, kp in grp[2]:
                (prev[2][-1][1] if prev[2] else prev[1]).extend(kp)
            continue
        out.append(grp)
    return [(g[0], g[1], [tuple(k) for k in g[2]]) for g in out]


def compose(cat, src, existing_titles=()):
    """Vikipedi kaynağından doğrulanmış makale sözlüğü üretir; uygun değilse ArticleError fırlatır."""
    if article.is_prophet(src.get("title", ""), src.get("text", "")):  # kesin kural: peygamber maddesinden makale yok
        raise article.ArticleError("peygamberlerle ilgili maddelerden makale üretilmez")
    secs = _sections(src["text"])
    intro = list(secs[0][2]) if secs and secs[0][0] == 0 else []
    if src.get("today"):
        line = src["today"].replace("Yıldönümü olayı:", "Tarihte bugün:").strip()
        intro.insert(0, line if _END.search(line) else line + ".")
    person = _is_person(src, cat)
    base0 = _PAREN.sub("", src["title"]).strip() or src["title"].strip()
    groups = _tidy(_groups(secs), base0)
    problems = []
    if not intro:
        problems.append("giriş paragrafı çıkarılamadı")
    if len(groups) > MAX_H2:  # en dolu bölümleri koru, sırayı bozma
        keep = sorted(sorted(range(len(groups)), key=lambda i: -_size(groups[i]))[:MAX_H2])
        groups = [groups[i] for i in keep]
    if len(groups) < 3:
        problems.append(f"en az 3 H2 bölümü gerekli (var: {len(groups)})")
    if problems:
        raise article.ArticleError(problems)

    blocks = [["p", p] for p in intro]
    for name, paras, kids in groups:
        blocks.append(["h2", name])
        blocks.extend(["p", p] for p in paras)
        for kname, kparas in kids:
            blocks.append(["h3", kname])
            blocks.extend(["p", p] for p in kparas)

    def count():
        return sum(len(article.words(b[1])) for b in blocks if b[0] == "p")

    while count() > config.MAX_WORDS and len(blocks) > 1:  # sondan kırp; boşalan başlığı da at
        blocks.pop()
        while blocks and blocks[-1][0] in ("h2", "h3"):
            blocks.pop()
    if count() < config.MIN_WORDS:
        raise article.ArticleError(f"metin çok kısa ({count()} sözcük; en az {config.MIN_WORDS})")
    if sum(1 for b in blocks if b[0] == "h2") < 3:
        raise article.ArticleError("kırpma sonrası 3'ten az H2 bölümü kaldı")

    prose = [b[1] for b in blocks if b[0] == "p"]
    seen, dup = set(), False
    for p in prose:
        key = article.tr_lower(p)
        dup |= key in seen
        seen.add(key)
    if dup:  # aynı paragraf iki kez geçiyorsa ilkini bırak
        seen, uniq = set(), []
        for b in blocks:
            key = article.tr_lower(b[1]) if b[0] == "p" else None
            if key is not None and key in seen:
                continue
            seen.add(key)
            uniq.append(b)
        blocks = uniq

    title, base = _title(src, cat, [g[0] for g in groups] + [k[0] for g in groups for k in g[2]], person)
    if any(SequenceMatcher(None, _stem(title), _stem(t)).ratio() > 0.95 for t in existing_titles):  # yalnızca neredeyse aynı konu
        raise article.ArticleError("başlık mevcut bir makaleyle neredeyse aynı")
    if cat.get("seo_title"):  # Yoast: 50-60 karakter; uygun başlık kurulamazsa konu elenir, pipeline başka konu dener
        seo = _seo_title(src, base, person or _is_proper(base, src["text"]), person,
                         [g[0] for g in groups] + [k[0] for g in groups for k in g[2]])
        if not seo:
            raise article.ArticleError(f"başlık {config.SEO_TITLE_MIN}-{config.SEO_TITLE_MAX} karaktere getirilemedi")
        title = seo
    if article.has_ustune(title):  # kesin kural: hiçbir başlıkta "X üzerine" olmaz
        raise article.ArticleError('başlıkta "üzerine" kalıbı olamaz')
    meta = _meta(intro, cat, base)
    if not config.META_MIN <= len(meta) <= config.META_MAX:
        raise article.ArticleError(f"açıklama uzunluğu uygun değil ({len(meta)})")
    asp = _aspects([b[1] for b in blocks if b[0] == "h2"], person)
    kws = [base, f"{base} {article.tr_lower(asp[0])}"] if asp else [base, title]
    return {"title": title, "desc": meta, "keywords": kws, "blocks": blocks}
