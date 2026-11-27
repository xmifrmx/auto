"""Makale motoru: kaynak dosyasından özgün Türkçe makale üretir ve bağımsız denetçi çağrısı yapar.

Model HTML yazmaz; şemaya uygun tek bir JSON nesnesi döndürür. Çıktı burada doğrulanır; geçersiz, eksik ya da
yarım kalmış çıktı ArticleFormatError ile reddedilir ve geri bildirimle yeniden istenir.
"""
from __future__ import annotations

import json

from .ai_client import AiClient, AiError
from .html_builder import BLOCK_TYPES, blocks_to_text
from .text_utils import word_count


class ArticleFormatError(AiError):
    pass


OPENINGS = [
    "somut bir sahne ya da an üzerinden (kaynakta anlatılan bir olay ya da yer)",
    "konunun kaynaklarda doğrulanmış en çarpıcı ayrıntısından",
    "tarihsel bir dönüm noktasından",
    "kaynaklarda tartışmalı ya da belirsiz kalan bir noktadan (kesin hüküm vermeden)",
    "konunun geçmişi ile bugünkü durumu arasındaki karşıtlıktan",
    "bir kişi ya da nesnenin yolculuğundan",
]

SYSTEM_WRITER = """Sen deneyimli bir Türkçe gazeteci, araştırmacı ve editörsün. Sana verilen KAYNAK DOSYASINDAN ve BAĞIMSIZ KANITLARDAN yararlanarak tamamen özgün bir Türkçe makale yazarsın. Kurallar:

1. YALNIZCA verilen kaynaklardaki bilgileri kullan. Kaynaklarda olmayan olay, kişi, tarih, sayı, alıntı ya da ayrıntı ekleme; kendi belleğinden bilgi tamamlama. Emin değilsen o bilgiyi yazma.
2. Yılları, sayıları ve özel isimleri kaynaktaki gibi doğru aktar. Kaynakta bulunmayan hesaplanmış sayılar yazma ("X yıl önce", "yaklaşık %Y" gibi türetmeler yok).
3. Kaynak metni kopyalama. Art arda 8 kelimeden uzun ifadeleri kaynaktan alma; bilgiyi yeniden değerlendirip kendi cümlelerinle anlat. Başka yazarlardan doğrudan alıntı yapma.
4. Kaynaklar çelişiyorsa ya da bir bilgi belirsizse bunu kesin gerçekmiş gibi yazma; "kaynaklarda farklı tarihler geçiyor" gibi temkinli anlat.
5. Kusursuz, doğal, akıcı Türkçe. Cümle uzunlukları çeşitli olsun. Kalıplaşmış giriş, "sonuç olarak/özetle/kısacası" tarzı klişe kapanış, dolgu cümle, aynı bilgiyi farklı sözcüklerle tekrar, anahtar kelime doldurma YASAK. "Bu makalede", "Aşağıda", "Elbette", "Tabii ki" gibi ifadeler kullanma. Yapay zekâ olduğuna dair hiçbir ifade yok.
6. Uzunluk bilgi değeriyle gelmeli; yapay uzatma yok. Ama makale asla belirtilen minimum kelime sayısının altında kalmasın.
7. Makale gövdesinde bağlantı, URL, HTML, markdown başlığı (#) ya da madde işareti karakteri kullanma. Vurgu için çok nadiren **kalın** kullanabilirsin.
8. Konuya özgü bir anlatım kur: giriş güçlü olsun, paragraflar mantıklı geçişlerle ilerlesin, her paragraf yeni bilgi taşısın. Kapanış konuya özgü olsun ("Sonuç" başlığı kullanma).
9. Başlıklar abartısız, yanıltıcı olmayan, Google Discover ve Google News ilkelerine uygun olsun.

Çıktın YALNIZCA tek bir JSON nesnesi olsun; öncesinde ya da sonrasında açıklama, markdown çiti yok."""

SCHEMA = """{
  "title": "özgün makale başlığı (25-100 karakter)",
  "seo_title": "Yoast SEO başlığı (en fazla 60 karakter)",
  "meta_description": "en fazla 155 karakter, ana anahtar kelimeyi doğal biçimde içeren özet",
  "tagline": "tek cümlelik slogan/alt başlık",
  "focus_keyword": "ana anahtar kelime (1-4 kelime; başlıkta ve ilk paragrafta doğal biçimde geçsin)",
  "related_keywords": ["3-6 ilgili anahtar kelime"],
  "slug": "ascii-url-onerisi",
  "summary": "RSS açıklaması: makalenin özgün 1-2 cümlelik özeti (en fazla 300 karakter)",
  "image": {"title": "görsel başlığı", "alt": "Türkçe ALT metni (en fazla 125 karakter, görseli betimler)", "description": "Türkçe görsel açıklaması (1-2 cümle)"},
  "body": [
    {"type": "p", "text": "ilk blok mutlaka giriş paragrafı"},
    {"type": "h2", "text": "bölüm başlığı (en az 4 h2 bölümü)"},
    {"type": "h3", "text": "gerekirse alt başlık (h2'den sonra)"},
    {"type": "p", "text": "paragraf"},
    {"type": "ul", "items": ["madde", "madde"]},
    {"type": "ol", "items": ["adım/sıra", "adım/sıra"]},
    {"type": "table", "headers": ["Sütun 1", "Sütun 2"], "rows": [["...", "..."]]},
    {"type": "quote", "text": "yalnızca kaynakta geçen çok kısa (en fazla 15 kelime) ve temel bir ifade; gerekmiyorsa kullanma"}
  ],
  "source_notes": {
    "editorial_changes": "kaynak metne göre yaptığın editoryal değişikliklerin kısa özeti",
    "conflicts": ["kaynaklar arasında bulduğun çelişkiler ve nasıl ele aldığın (yoksa boş liste)"],
    "cautious_points": ["doğrulanamadığı için temkinli yazdığın noktalar (yoksa boş liste)"]
  }
}"""

SYSTEM_REVIEWER = """Sen, makaleyi yazan kişiden BAĞIMSIZ çalışan, titiz bir editoryal denetçi ve doğrulama editörüsün. Makaledeki her somut iddiayı (tarih, sayı, isim, olay, teknik/bilimsel bilgi) KAYNAK DOSYASI ve BAĞIMSIZ KANITLARLA karşılaştırırsın. Cömert değil, sıkı puan verirsin; sıradan iyi bir makale 80-90 arası alır, 95 üstü istisnadır.

Önem dereceleri:
- critical: kaynaklarla çelişen ya da kaynaklarda hiç bulunmayan somut olgu (uydurma tarih/sayı/isim/olay), kaynakta olmayan alıntı, yanlış kişiye/olaya atıf, makalenin güvenilirliğini bozan hata.
- major: belirsiz bilginin kesin gibi sunulması, çelişkinin gizlenmesi, kaynaktan belirgin sapma, anlatımda ciddi mekanik/tekrarlı bölümler.
- minor: üslup, akış, küçük dil sorunları.

Çıktın YALNIZCA şu şemada tek bir JSON nesnesi olsun:
{
  "scores": {"factual": 0-100, "scientific": 0-100, "language": 0-100, "naturalness": 0-100, "originality": 0-100, "structure": 0-100},
  "unsupported_claims": ["kaynaklarda dayanağı bulunmayan iddialar (yoksa boş liste)"],
  "issues": [{"severity": "critical|major|minor", "type": "kısa tür", "text": "sorunlu ifade (kısa)", "explanation": "neden sorun ve nasıl düzeltilmeli"}],
  "verdict": "approve|revise|reject"
}"""


def target_range(source_words: int, min_words: int, max_words: int) -> tuple[int, int]:
    if source_words < 2500:
        lo, hi = min_words, max(min_words + 300, 1000)
    elif source_words < 6000:
        lo, hi = 1000, 1500
    elif source_words < 10000:
        lo, hi = 1500, 2000
    else:
        lo, hi = 1800, 2600
    return max(lo, min_words), min(max(hi, min_words + 200), max_words)


def validate_article_json(a: dict) -> dict:
    """Şema ve temel biçim denetimi. Sorun varsa ArticleFormatError; yoksa temizlenmiş makale."""
    p: list[str] = []
    for k in ("title", "seo_title", "meta_description", "tagline", "focus_keyword", "slug", "summary"):
        if not isinstance(a.get(k), str) or not a[k].strip():
            p.append(f"'{k}' eksik ya da boş")
    if not isinstance(a.get("related_keywords"), list) or not all(isinstance(x, str) for x in a.get("related_keywords") or []):
        p.append("'related_keywords' metin listesi olmalı")
    img = a.get("image")
    if not isinstance(img, dict) or not all(isinstance(img.get(k), str) and img[k].strip() for k in ("title", "alt", "description")):
        p.append("'image' içinde title/alt/description eksik")
    body = a.get("body")
    if not isinstance(body, list) or not body:
        p.append("'body' boş")
        body = []
    for i, b in enumerate(body):
        if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
            p.append(f"body[{i}] geçersiz blok türü")
            continue
        t = b["type"]
        if t in ("p", "h2", "h3", "quote") and not (isinstance(b.get("text"), str) and b["text"].strip()):
            p.append(f"body[{i}] ({t}) metni boş")
        elif t in ("ul", "ol") and not (isinstance(b.get("items"), list) and b["items"] and all(isinstance(x, str) and x.strip() for x in b["items"])):
            p.append(f"body[{i}] ({t}) maddeleri geçersiz")
        elif t == "table":
            h, r = b.get("headers"), b.get("rows")
            if not (isinstance(h, list) and h and isinstance(r, list) and r and all(isinstance(x, list) and len(x) == len(h) for x in r)):
                p.append(f"body[{i}] tablo geçersiz (satırlar başlık sayısıyla uyumlu olmalı)")
        for s in ([b.get("text")] if "text" in b else []) + list(b.get("items") or []) + [c for row in (b.get("rows") or []) if isinstance(row, list) for c in row]:
            if isinstance(s, str) and ("<" in s and ">" in s):
                p.append(f"body[{i}] içinde HTML var")
                break
    if body and body[0].get("type") != "p":
        p.append("ilk blok giriş paragrafı (p) olmalı")
    if sum(1 for b in body if isinstance(b, dict) and b.get("type") == "h2") < 3:
        p.append("en az 3 (hedef 4+) h2 bölümü gerekli")
    notes = a.get("source_notes")
    if not isinstance(notes, dict):
        a["source_notes"] = {"editorial_changes": "", "conflicts": [], "cautious_points": []}
    else:
        notes.setdefault("editorial_changes", "")
        notes.setdefault("conflicts", [])
        notes.setdefault("cautious_points", [])
    if p:
        raise ArticleFormatError("; ".join(p[:6]))
    return a


def validate_review(r: dict) -> dict:
    sc = r.get("scores")
    keys = ("factual", "scientific", "language", "naturalness", "originality", "structure")
    if not isinstance(sc, dict) or not all(isinstance(sc.get(k), (int, float)) for k in keys):
        raise ArticleFormatError("denetçi yanıtında 'scores' eksik")
    r["scores"] = {k: max(0.0, min(100.0, float(sc[k]))) for k in keys}
    r["unsupported_claims"] = [str(x) for x in (r.get("unsupported_claims") or [])]
    iss = []
    for i in r.get("issues") or []:
        if isinstance(i, dict) and i.get("severity") in ("critical", "major", "minor"):
            iss.append({"severity": i["severity"], "type": str(i.get("type", "")), "text": str(i.get("text", ""))[:300],
                        "explanation": str(i.get("explanation", ""))[:500]})
    r["issues"] = iss
    r["verdict"] = r.get("verdict") if r.get("verdict") in ("approve", "revise", "reject") else "revise"
    return r


def _evidence_text(verification: dict) -> str:
    lines = []
    for i, e in enumerate(verification.get("independent", []), 1):
        lines.append(f"[K{i}] {e['title']} — {e.get('venue') or e['verifier']} ({e.get('year') or 's.t.'})"
                     + (f"\n    özet: {e['snippet']}" if e.get("snippet") else ""))
    return "\n".join(lines) or "(yok)"


def _cut(text: str, n: int) -> str:
    """Metni en fazla n karaktere, mümkünse paragraf/cümle sınırında keser."""
    if len(text) <= n:
        return text
    t = text[:n]
    for sep in ("\n\n", "\n", ". "):
        i = t.rfind(sep)
        if i > n * 0.6:
            return t[:i + len(sep)].rstrip()
    return t


class ArticleEngine:
    def __init__(self, ai: AiClient, settings: dict, log=print):
        self.ai, self.s, self.log = ai, settings, log

    # ------------------------------------------------------------ yazım
    def build_user_prompt(self, *, dossier: dict, verification: dict, category: dict, image: dict,
                          hints: dict, feedback: list[str] | None, previous: dict | None) -> str:
        lo, hi = target_range(dossier["word_count"], self.s["article"]["min_words"], self.s["article"]["max_words"])
        opening = OPENINGS[int(dossier["pageid"]) % len(OPENINGS)]
        cross = "\n".join("- " + c for c in verification.get("conflicts", [])) or "(çelişki bulunmadı)"
        checks = "\n".join(f"- {c['property']}: {c['year']} ({'Vikipedi metniyle uyumlu' if c['in_wikipedia_text'] else 'Vikipedi metninde geçmiyor'})"
                           for c in verification.get("crosschecks", [])) or "(yok)"
        def compose(src: str, prev_chars: int, hn: int) -> str:
            avoid = ""
            if hints.get("openings") or hints.get("closings") or hints.get("titles"):
                avoid = ("\nKAÇINILACAK KALIPLAR (önceki makalelerden; bunların dilini, giriş ve kapanış kalıbını "
                         "KOPYALAMA, benzetme):\n"
                         + "".join(f"- giriş: {o}\n" for o in hints.get("openings", [])[:hn])
                         + "".join(f"- kapanış: {c}\n" for c in hints.get("closings", [])[:hn])
                         + "".join(f"- başlık: {t}\n" for t in hints.get("titles", [])[:max(hn * 2, 2)]))
            fb = ""
            if feedback:
                fb = "\nÖNCEKİ DENEMENİN SORUNLARI (hepsini düzelt, makaleyi baştan eksiksiz JSON olarak döndür):\n" + \
                     "\n".join(f"- {f}" for f in feedback[:15])
                if previous and prev_chars > 0:
                    fb += "\n\nÖNCEKİ DENEME (referans; kopyalamak zorunda değilsin):\n" + \
                          json.dumps({"title": previous.get("title"), "body": previous.get("body")}, ensure_ascii=False)[:prev_chars]
            return f"""KATEGORİ: {category['label']} — {category['description']}
ANLATIM STRATEJİSİ: {category['style']}
KONU: {dossier['title']}
HEDEF UZUNLUK: {lo}-{hi} kelime (kesinlikle {self.s['article']['min_words']} kelimenin altına inme; dolgu ekleme, bilgi ekle).
GİRİŞ YAKLAŞIMI: makaleye {opening} başla; başka bir kalıba kayma.

=== KAYNAK DOSYASI (Vikipedi, revizyon {dossier['revid']}, güncelleme {dossier['updated']}) ===
Vikipedi kategorileri: {', '.join(dossier['categories'][:12]) or '-'}
Bölüm iskeleti:
{chr(10).join(dossier['outline'][:40])}

Metin:
{src}

=== BAĞIMSIZ KANITLAR (akademik/kurumsal; yalnızca bilgiyi desteklemek ve çapraz kontrol için) ===
{_evidence_text(verification)}

=== ÇAPRAZ KONTROL (Wikidata) ===
{checks}
Çelişkiler:
{cross}

=== GÖRSEL BİLGİSİ (ALT/başlık/açıklamayı yalnızca bu bilgiye dayanarak Türkçe yaz) ===
Dosya: {image['file_title']}
Kaynak açıklaması: {image.get('description_source') or '-'}
{avoid}{fb}

ÇIKTI ŞEMASI (yalnızca bu JSON):
{SCHEMA}"""

        src = dossier["prompt_text"]
        out = compose(src, 14000, 5)
        budget = int(self.s["ai"].get("max_input_chars") or 0)      # 0 = sınır yok (eski davranış)
        if budget and len(SYSTEM_WRITER) + len(out) > budget:
            prev_chars, hn = 14000, 5
            for prev_chars, hn in ((6000, 3), (2500, 2), (0, 1)):    # önce yardımcı bölümleri küçült
                out = compose(src, prev_chars, hn)
                if len(SYSTEM_WRITER) + len(out) <= budget:
                    break
            over = len(SYSTEM_WRITER) + len(out) - budget
            if over > 0:                                              # sonra kaynak metni sınıra sığdır
                out = compose(_cut(src, max(3000, len(src) - over - 200)), prev_chars, hn)
        return out

    def write(self, **kw) -> dict:
        user = self.build_user_prompt(**kw)
        raw = self.ai.complete_json(SYSTEM_WRITER, user)
        return validate_article_json(raw)

    # ------------------------------------------------------------ denetim
    def review(self, *, article: dict, dossier: dict, verification: dict) -> dict:
        text = blocks_to_text(article["body"])
        src_limit = 30000
        budget = int(self.s["ai"].get("max_input_chars") or 0)
        if budget:      # makale metni ve diğer bölümler çıkarıldıktan sonra kalan yer kaynağa ayrılır
            fixed = len(SYSTEM_REVIEWER) + len(text) + len(_evidence_text(verification)) + 600
            src_limit = min(src_limit, max(2500, budget - fixed))
        user = f"""KAYNAK DOSYASI (Vikipedi):
{_cut(dossier['prompt_text'], src_limit)}

BAĞIMSIZ KANITLAR:
{_evidence_text(verification)}

ÇELİŞKİLER (kaynaklar arası): {'; '.join(verification.get('conflicts', [])) or 'yok'}

DENETLENECEK MAKALE (başlık: {article['title']}):
{text}

Makalenin kelime sayısı: {word_count(text)}. Şemaya uygun JSON denetim raporunu ver."""
        raw = self.ai.complete_json(SYSTEM_REVIEWER, user, model=self.s["ai"]["review_model"] or None,
                                    temperature=self.s["ai"]["review_temperature"],
                                    max_tokens=self.s["ai"]["review_max_tokens"])
        return validate_review(raw)
