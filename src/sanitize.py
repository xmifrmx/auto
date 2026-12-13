"""Makale metninden üst bilgi / künye / paylaşım satırlarını ayıklar ve Blogger editörüyle uyumlu görsel kodu üretir.

Atılan satır örnekleri: "Editör : Ad Soyad", "Yayınlanma : 13.06.2026 16:15", "13.06.2026 16:15", "18 dakika okuma süresi",
"Güncelleme Tarihi: ...", "Haber Merkezi", "Fotoğraf: AA", "Paylaş", "Yazdır", "Kopyala", "A- A+".
Gerçek haber cümleleri (ör. "Yazar Ali Kaya yeni kitabını tanıttı.") korunur: etiketler yalnızca iki nokta ile ya da çok kısa satırlarda atılır.
"""
import html
import re
from urllib.parse import quote

_LABELS = (r"editör|editor|yazar|muhabir|haber merkezi|haber:|fotoğraf|foto|görsel|kaynak|güncelleme(?: tarihi)?|son güncelleme|"
           r"yayınlanma(?: tarihi)?|yayımlanma(?: tarihi)?|yayın tarihi|oluşturulma(?: tarihi)?|eklenme(?: tarihi)?|tarih|"
           r"okuma süresi|etiketler?|konular|paylaş|yorumlar?")
_LABEL_COLON = re.compile(rf"^\s*(?:{_LABELS})\s*[:：]", re.I)
_LABEL_SHORT = re.compile(rf"^\s*(?:{_LABELS})\b", re.I)
_MONTHS = r"ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık"
_DATE_ONLY = re.compile(
    rf"^\s*(?:\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{2,4}}|\d{{1,2}}\s+(?:{_MONTHS})\s+\d{{4}}(?:\s+\w+)?)(?:\s*[-–,]?\s*\d{{1,2}}[:.]\d{{2}})?\s*$", re.I)
_TIME_ONLY = re.compile(r"^\s*\d{1,2}[:.]\d{2}\s*$")
_READ_TIME = re.compile(r"\b\d+\s*(?:dakika|dk\.?|dak\.?)\s*(?:okuma|okunma)(?:\s*süresi)?|okuma süresi|okunma süresi", re.I)
_SHARE = re.compile(r"^\s*(?:paylaş|yazdır|kopyala|a-\s*a\+|abone ol|yorum yap|facebook|twitter|x|whatsapp|telegram|linkedin|e-?posta|"
                    r"haberi paylaş|ana sayfa|anasayfa|geri dön|devamını oku|ilgili haberler|ilgili rüyalar|reklam)\s*$", re.I)
_URLISH = re.compile(r"https?:|www\.|\b[a-z0-9-]+\.(?:com|net|org|tr|info)\b", re.I)
_INLINE = [
    re.compile(r"(?:yayınlanma|yayımlanma|güncelleme|oluşturulma)(?: tarihi)?\s*[:：]?\s*\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?:\s*[-–,]?\s*\d{1,2}[:.]\d{2})?", re.I),
    re.compile(r"\b\d+\s*(?:dakika|dk\.?)\s*(?:okuma|okunma)(?:\s*süresi)?", re.I),
    re.compile(r"(?:editör|editor|muhabir)\s*[:：]\s*[A-ZÇĞİÖŞÜ][\wçğıöşüÇĞİÖŞÜ.]+(?:\s+[A-ZÇĞİÖŞÜ][\wçğıöşüÇĞİÖŞÜ.]+){0,3}"),
]


def is_meta_line(text):
    """True: satır makale metni değil (künye, tarih, okuma süresi, paylaşım, bağlantı)."""
    t = re.sub(r"\s+", " ", text or "").strip()
    if not t:
        return True
    words = len(t.split())
    if _DATE_ONLY.match(t) or _TIME_ONLY.match(t) or _SHARE.match(t):
        return True
    if _READ_TIME.search(t) and words <= 8:
        return True
    if _LABEL_COLON.match(t) and words <= 14:
        return True
    if _LABEL_SHORT.match(t) and words <= 4:
        return True
    if _URLISH.search(t):
        return True
    return False


def clean_inline(text):
    """Cümle içine karışmış künye parçalarını siler ("... Yayınlanma : 13.06.2026 16:15 18 dakika okuma süresi")."""
    t = text or ""
    for rx in _INLINE:
        t = rx.sub(" ", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def clean_text(text):
    """Çok paragraflı metin: künye satırlarını at, kalanlardan satır içi künyeyi sil."""
    out = []
    for p in re.split(r"\n+", text or ""):
        if is_meta_line(p):
            continue
        p = clean_inline(p)
        if p and not is_meta_line(p):
            out.append(p)
    return "\n\n".join(out)


def figure_html(url, alt, width=1200, height=675):
    """Blogger editörünün kendi ürettiği kalıpla büyük ve ortalı görsel (separator + ortalı img)."""
    safe = html.escape(quote(url, safe=":/?&=%#"), quote=True)
    return ('<div class="separator" style="clear:both;text-align:center;margin:1.5em 0">'
            f'<img alt="{html.escape(alt, quote=True)}" border="0" data-original-height="{height}" data-original-width="{width}" '
            f'src="{safe}" width="{width}" height="{height}" '
            'style="display:block;margin:0 auto;width:100%;max-width:1280px;height:auto" /></div>')
