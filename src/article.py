"""İstem hazırlama, model çıktısını ayrıştırma ve sıkı doğrulama.

Model HTML üretmez: düz metin biçiminde yazar, HTML'i bu modül güvenli biçimde (kaçışlı) kurar.
"""
import html
import re
import unicodedata
from difflib import SequenceMatcher

from . import config


class ArticleError(Exception):
    def __init__(self, problems):
        self.problems = problems if isinstance(problems, list) else [problems]
        super().__init__("; ".join(self.problems))


def tr_lower(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def words(s):
    return re.findall(r"[0-9a-zçğıöşüâîû]+", tr_lower(s))


# ---------- yasaklı konu/başlık kuralları ----------
# 1) Hiçbir peygamber hakkında makale üretilmez (hiçbir kategoride).
# 2) Hiçbir başlıkta "X üzerine" kalıbı olmaz (hiçbir kategoride).
_FOLD = str.maketrans({"â": "a", "î": "i", "û": "u", "’": "'", "`": "'"})
_PROPHET_NAMES = {
    "adem", "idris", "nuh", "hud", "salih", "ibrahim", "lut", "ismail", "ishak", "yakub", "yusuf", "eyyub", "eyup",
    "eyüp", "şuayb", "suayb", "musa", "harun", "zülkifl", "zulkifl", "davud", "davut", "süleyman", "suleyman",
    "ilyas", "elyasa", "yunus", "zekeriya", "yahya", "isa", "isa mesih", "muhammed", "muhammed bin abdullah",
    "muhammed ibn abdullah", "uzeyir", "zerdüşt", "zerdust", "yeremya", "yeşaya", "hezekiel", "daniel", "yeşu",
    "elişa", "amos", "hoşea", "yoel", "habakkuk", "malaki", "ilya", "samuel", "ayyub", "yesus",
}
_PROPHET_TITLE = re.compile(r"peygamber|enbiya|nübüvvet|nubuvvet")
_PROPHET_HZ = re.compile(r"^(?:hz\.?|hazreti|hazret-i)\s+")
_PROPHET_LEAD = re.compile(r"peygamber(?:dir|idir|lerinden|lerindendir)\b")
_PAREN_RE = re.compile(r"\s*\([^()]*\)")


def _fold(s):
    return tr_lower(s).translate(_FOLD)


def is_prophet(title, text=""):
    """True: madde bir peygamberle (ya da peygamberlerle) ilgili; böyle konulardan makale üretilmez.
    Başlık adı tek başına (ör. 'Musa', 'Yusuf (peygamber)', 'Hz. Muhammed') ya da maddenin ilk cümlesi
    ('... peygamberdir') belirleyicidir; 'Yunus Emre' gibi tam adlı kişiler etkilenmez."""
    t = _fold(title or "")
    if _PROPHET_TITLE.search(t) or _PROPHET_HZ.match(t):
        return True
    base = _PAREN_RE.sub("", t).strip()
    base = re.sub(r"\s+(?:peygamber|aleyhisselam)$", "", base).strip()
    head = re.split(r"[:']", base, maxsplit=1)[0].strip()   # "İbrahim: ...", "Nuh'un Hayatı ..." gibi üretilmiş başlıklar
    if base in _PROPHET_NAMES or head in _PROPHET_NAMES:
        return True
    if text:
        first = re.split(r"(?<=[.!?])\s", text.strip()[:700], maxsplit=1)[0]
        if _PROPHET_LEAD.search(_fold(first)):
            return True
    return False


_USTUNE = re.compile(r"(?<![\wçğıöşü])üzerine(?![\wçğıöşü])")


def has_ustune(title):
    """'Ahmet Üzerine: ...' gibi 'üzerine' kalıplı başlıkları yakalar."""
    return bool(_USTUNE.search(tr_lower(title or "")))


SYSTEM = ("Sen deneyimli bir Türkçe editörsün. Verilen kaynak metinden yalnızca doğrulanabilir bilgiyi alıp "
          "tamamen özgün, akıcı ve kusursuz Türkçeyle yeni bir makale yazarsın. Türkçe karakterleri "
          "(ç, ğ, ı, İ, ö, ş, ü) eksiksiz ve doğru kullanırsın.")


def build_messages(cat, src, feedback=None):
    today = f"\nBağlam: {src['today']}\nMakaleyi bu yıldönümü bağlamında kur ve girişte tarihi an.\n" \
        if src.get("today") else ""
    fb = ("\nÖNCEKİ DENEME REDDEDİLDİ. Şu sorunları gider:\n- " + "\n- ".join(feedback) + "\n") if feedback else ""
    user = f"""Kategori: {cat['name']}
Anlatım yönergesi: {cat['style']}
Madde başlığı: {src['title']}
{today}{fb}
KAYNAK METİN (yalnızca bilgi kaynağıdır):
\"\"\"
{src['text']}
\"\"\"

KURALLAR
1. Yalnızca kaynak metindeki bilgileri kullan. Kaynakta olmayan tarih, sayı, isim, iddia ekleme; emin değilsen yazma.
2. Kaynaktan cümle kopyalama ve cümle çevirisi yapma. Konuyu kendi kurgunla, kendi cümlelerinle yeniden anlat.
3. Aynı bilgiyi iki kez anlatma; dolgu cümlesi, kalıp ifade ve gereksiz sözcük tekrarı kullanma. Aynı sözcükle arka arkaya iki cümleye başlama; cümle uzunluklarını değiştir. "Kaynak metin", "Vikipedi" gibi ifadeler yazma.
4. {config.MIN_WORDS}-1400 sözcük yaz. Güçlü bir giriş paragrafıyla başla (başlıksız, ilk 2-3 cümlede odak anahtar kelime geçsin).
5. Ardından 4-6 adet "## " ile başlayan H2 bölümü yaz; gerekirse H2 altında "### " H3 kullan. Son H2 doğal bir sonuç bölümü olsun.
6. Paragraflar 2-4 cümle (en çok 90 sözcük) olsun. En çok bir kısa madde listesi ("- " ile) kullanabilirsin.
7. Kalın, italik, tablo, emoji, bağlantı ve HTML kullanma. "# " (H1) kullanma.

ÇIKTI BİÇİMİ (yalnızca bu alanlar, başka açıklama yazma):
BAŞLIK: <Yoast uyumlu, TAM OLARAK {config.SEO_TITLE_MIN}-{config.SEO_TITLE_MAX} karakter (boşluklar dahil, hedef {config.SEO_TITLE_TARGET}), odak anahtar kelime başlığın başında, anlamlı ve doğal; dolgu sözcüğü ve tıklama tuzağı yok; "X üzerine", "X hakkında", "kimdir" gibi kalıplar kesinlikle yok>
AÇIKLAMA: <{config.META_MIN}-{config.META_MAX} karakterlik özgün meta açıklama; odak anahtar kelimeyi içersin, konunun temel bilgisini doğrudan versin>
ANAHTAR KELİME: <odak anahtar kelime>, <ikincil 1>, <ikincil 2>
METİN:
<giriş paragrafı>

## <Birinci bölüm>
<paragraflar>
"""
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


_KEYS = {"anahtar kelıme": "anahtar kelime", "başlık": "başlık", "baslik": "başlık", "açıklama": "açıklama", "aciklama": "açıklama",
         "anahtar kelime": "anahtar kelime", "metin": "metin"}


def parse(raw):
    raw = re.sub(r"^```[a-z]*\s*|\s*```\s*$", "", unicodedata.normalize("NFC", raw).strip(), flags=re.I)
    fields, body, in_body = {}, [], False
    for line in raw.splitlines():
        key = None
        if not in_body and ":" in line:
            head, _, tail = line.partition(":")
            key = _KEYS.get(tr_lower(head.replace("*", "")).strip())
        if key == "metin":
            in_body = True
            if tail.strip():
                body.append(tail)
        elif key:
            fields[key] = tail.strip()
        elif in_body:
            body.append(line)
    return fields, "\n".join(body)


def parse_blocks(body):
    blocks, para = [], []

    def flush():
        if para:
            blocks.append(["p", " ".join(para)])
            para.clear()

    for line in body.splitlines():
        s = re.sub(r"^\s*\*\s+", "- ", line).strip()
        s = re.sub(r"[*`]|__", "", s)
        if not s:
            flush()
            continue
        m = re.match(r"^(#{1,6})\s+(.+)$", s)
        if m:
            flush()
            blocks.append([f"h{len(m.group(1))}", m.group(2).strip().rstrip(":")])
        elif re.match(r"^[-•]\s+\S", s):
            flush()
            item = re.sub(r"^[-•]\s+", "", s)
            if blocks and blocks[-1][0] == "ul":
                blocks[-1][1].append(item)
            else:
                blocks.append(["ul", [item]])
        else:
            para.append(s)
    flush()
    return blocks


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]


def _ngrams(ws, n):
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


_BAD_CHARS = re.compile("[ÃÄÅ\ufffd\u0400-\u04ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0600-\u06ff]|â€")
_PROPER = re.compile(r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]{3,}")
_YEAR = re.compile(r"(?<![\d.,])(1\d{3}|20\d{2})(?![\d])")
_TR_SPECIAL = re.compile(r"[çğıöşü]")


def validate(raw, src, existing_titles=(), cat=None):
    """Ham model çıktısını doğrular; tüm sorunları toplayıp ArticleError fırlatır. Başarıda sözlük döndürür."""
    problems = []
    fields, body = parse(raw)
    title = fields.get("başlık", "").strip(' "“”')
    meta = fields.get("açıklama", "").strip(' "“”')
    kws = [k.strip() for k in fields.get("anahtar kelime", "").split(",") if k.strip()]
    for need, val in (("BAŞLIK", title), ("AÇIKLAMA", meta), ("ANAHTAR KELİME", kws), ("METİN", body.strip())):
        if not val:
            problems.append(f"{need} alanı eksik")
    if problems:
        raise ArticleError(problems)

    if is_prophet(src.get("title", ""), src.get("text", "")):
        raise ArticleError("peygamberlerle ilgili maddelerden makale üretilmez")
    if has_ustune(title):
        problems.append('başlıkta "üzerine" kalıbı olmamalı (ör. "Ahmet Üzerine"); başlığı doğrudan konu adıyla kur')

    blocks = parse_blocks(body)
    prose = " ".join(b[1] if b[0] == "p" else " ".join(b[1]) for b in blocks if b[0] in ("p", "ul"))
    ws = words(prose)
    full = "\n".join([title, meta, body])

    # --- biçim ve SEO ---
    strict = bool(cat and cat.get("seo_title"))
    t_lo, t_hi = (config.SEO_TITLE_MIN, config.SEO_TITLE_MAX) if strict else (15, 65)
    m_lo, m_hi = (config.META_MIN, config.META_MAX) if strict else (100, 165)
    if not t_lo <= len(title) <= t_hi or title.endswith("."):
        problems.append(f"başlık {t_lo}-{t_hi} karakter olmalı ve nokta ile bitmemeli (şu an {len(title)})")
    if not m_lo <= len(meta) <= m_hi:
        problems.append(f"açıklama {m_lo}-{m_hi} karakter olmalı (şu an {len(meta)})")
    if strict and not tr_lower(title).startswith(tr_lower(kws[0])) and kws and tr_lower(kws[0]) in tr_lower(title) \
            and tr_lower(title).index(tr_lower(kws[0])) > 15:
        problems.append("odak anahtar kelime başlığın başında olmalı")
    if not 2 <= len(kws) <= 6:
        problems.append("2-6 anahtar kelime ver")
    else:
        focus = tr_lower(kws[0])
        if focus not in tr_lower(title):
            problems.append("odak anahtar kelime başlıkta geçmeli")
        if focus not in tr_lower(meta):
            problems.append("odak anahtar kelime açıklamada geçmeli")
        first_p = next((b[1] for b in blocks if b[0] == "p"), "")
        if focus not in tr_lower(first_p):
            problems.append("odak anahtar kelime giriş paragrafında geçmeli")
    kinds = [b[0] for b in blocks]
    if kinds and kinds[0] != "p":
        problems.append("metin başlıksız bir giriş paragrafıyla başlamalı")
    if any(k in ("h1", "h4", "h5", "h6") for k in kinds):
        problems.append("yalnızca H2 ve H3 kullanılmalı")
    if not 3 <= kinds.count("h2") <= 7:
        problems.append(f"3-7 adet H2 bölümü olmalı (şu an {kinds.count('h2')})")
    seen_h2 = False
    for i, k in enumerate(kinds):
        if k == "h2":
            seen_h2 = True
        if k == "h3" and not seen_h2:
            problems.append("H3, H2'den önce kullanılamaz")
        if k in ("h2", "h3") and (i + 1 >= len(kinds) or kinds[i + 1] in ("h2", "h3")):
            problems.append("her başlığın altında içerik olmalı")
            break
    if not config.MIN_WORDS <= len(ws) <= config.MAX_WORDS:
        problems.append(f"metin {config.MIN_WORDS}-{config.MAX_WORDS} sözcük olmalı (şu an {len(ws)})")
    for b in blocks:
        if b[0] == "p" and len(words(b[1])) > 120:
            problems.append("bir paragraf 120 sözcüğü aşıyor; kısalt")
            break
    sents = [tr_lower(s) for s in _sentences(prose) if len(words(s)) >= 5]
    if len(sents) != len(set(sents)):
        problems.append("tekrar eden cümleler var")
    if any(SequenceMatcher(None, tr_lower(title), tr_lower(t)).ratio() > 0.85 for t in existing_titles):
        problems.append("başlık mevcut bir makaleyle neredeyse aynı")

    # --- Türkçe ve karakter sağlığı ---
    if _BAD_CHARS.search(full):
        problems.append("bozuk karakter ya da Türkçe dışı yazı sistemi var")
    if len(ws) >= 60:
        special = sum(1 for w in ws if _TR_SPECIAL.search(w)) / len(ws)
        stop = sum(1 for w in ws if w in {"ve", "bir", "bu", "için", "ile", "olarak", "da", "de", "ise"}) / len(ws)
        eng = sum(1 for w in ws if w in {"the", "and", "of", "is", "to", "with"}) / len(ws)
        if special < 0.18:
            problems.append("Türkçe karakterler eksik (metin ASCII'ye indirgenmiş görünüyor)")
        if stop < 0.02 or eng > 0.01:
            problems.append("metin akıcı Türkçe gibi görünmüyor")

    # --- kopya ve doğruluk ---
    sw = words(src["text"])
    if _ngrams(ws, 12) & _ngrams(sw, 12):
        problems.append("kaynaktan 12+ sözcüklük ardışık kopya var; cümleleri kendi sözlerinle yeniden kur")
    a8 = _ngrams(ws, 8)
    if a8 and len(a8 & _ngrams(sw, 8)) / len(a8) > 0.05:
        problems.append("metnin %5'inden fazlası kaynakla birebir örtüşüyor")
    src_all = src["text"] + " " + (src.get("today") or "")
    src_years = set(_YEAR.findall(src_all))
    bad_years = sorted({y for y in _YEAR.findall(full) if y not in src_years})
    if bad_years:
        problems.append("kaynakta bulunmayan yıllar: " + ", ".join(bad_years))
    src_stems = {w[:5] for w in words(src_all)}
    unknown = set()
    for s in _sentences(prose):
        for m in _PROPER.finditer(s):
            if m.start() == 0 or s[:m.start()].strip() == "":
                continue
            w = tr_lower(m.group(0))
            if w[:5] not in src_stems:
                unknown.add(m.group(0))
    if len(unknown) > 5:
        problems.append("kaynakta geçmeyen özel adlar var: " + ", ".join(sorted(unknown)[:8]))

    if problems:
        raise ArticleError(problems)
    return {"title": title, "desc": meta, "keywords": kws, "blocks": blocks}


def _figure(img, title):
    """Ortalanmış, büyük görsel. Alt metni konu adını (odak anahtar kelime) içerir; kredi yalnızca metindir (bağlantısız)."""
    desc = img.get("desc") or ""
    alt_raw = desc if (not desc or title.lower() in desc.lower()) and desc else (f"{title}: {desc}" if desc else title)
    alt = html.escape(alt_raw, quote=True)
    cap = html.escape(desc or title)
    credit = " / ".join(x for x in (img.get("artist"), img.get("license"), "Vikimedya Commons") if x)
    credit_html = html.escape(credit)
    if config.ATTRIBUTION_LINK and img.get("page"):
        credit_html = f'<a href="{html.escape(img["page"], quote=True)}">{credit_html}</a>'
    return ('<div align="center" style="text-align:center;margin:1.5em 0">'
            f'<img src="{html.escape(img["url"], quote=True)}" alt="{alt}" width="{int(img["width"])}" '
            f'height="{int(img["height"])}" loading="lazy" '
            'style="display:block;margin:0 auto;max-width:100%;height:auto">'
            f'<small style="display:block;text-align:center">{cap}<br>Görsel: {credit_html}</small></div>')


def _place_images(blocks, images):
    """Görselleri paragraflar arasına eşit aralıkla yerleştirir; ilki girişin hemen ardından gelir.
    Döndürür: {blok_indeksi: [görsel, ...]} (görsel, o bloktan SONRA eklenir)."""
    para_idx = [i for i, (k, _) in enumerate(blocks) if k == "p"]
    if not images or not para_idx:
        return {}
    n = min(len(images), len(para_idx))
    slots = {}
    for j in range(n):
        p = 0 if j == 0 else min(int((j + 0.5) * len(para_idx) / n), len(para_idx) - 1)
        while p in slots and p < len(para_idx) - 1:
            p += 1
        slots[p] = images[j]
    return {para_idx[p]: img for p, img in slots.items()}


def to_html(blocks, src, attribution=True, images=None):
    after = _place_images(blocks, images or [])
    out = []
    for idx, (kind, val) in enumerate(blocks):
        if kind == "ul":
            out.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in val) + "</ul>")
        else:
            out.append(f"<{kind}>{html.escape(val)}</{kind}>")
        if idx in after:
            out.append(_figure(after[idx], src["title"]))
    if attribution:
        note = f"Bu yazı, Vikipedi’deki “{html.escape(src['title'])}” maddesinden derlenmiştir (CC BY-SA 4.0 lisansıyla)."
        if config.ATTRIBUTION_LINK and src.get("url"):
            url = html.escape(src["url"], quote=True)
            note += f" Kaynak: <a href=\"{url}\">{url}</a>"
        out.append(f"<p><em>{note}</em></p>")
    return "\n".join(out)
