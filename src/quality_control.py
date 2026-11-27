"""Bağımsız editoryal kalite denetimi (100 puan, varsayılan yayın eşiği 90).

Ağırlıklar toplamı 100'dür. Kritik hata varsa puan ne olursa olsun yayınlanmaz.
Kontroller iki katmanlıdır: (1) belirlenimci (kural tabanlı) ölçümler: kaynakla temellendirme, kopya oranı, HTML,
SEO, tekrar ...; (2) ikinci bir yapay zekâ çağrısı olan bağımsız denetçi raporu (bilgi doğruluğu, dil, doğallık).
Denetçi raporu yoksa makale yayınlanamaz (pre_ok ön kontrol için ayrıca raporlanır).
"""
from __future__ import annotations

import re
from collections import Counter

from . import seo_engine
from .content_analyzer import grounding_sets, is_year_like, numbers_in, proper_names
from .html_builder import blocks_to_text, paragraphs, plain, validate_html
from .license_manager import classify_image_license
from .text_utils import (fold, jaccard, longest_common_run, shared_shingle_share, sentences, stem, stems, tokens,
                         word_count)

WEIGHTS = {
    "kaynak_yeterliligi": 6, "bilgi_dogrulugu": 10, "tarih_dogrulugu": 6, "isim_dogrulugu": 5,
    "sayisal_veri_dogrulugu": 4, "bilimsel_tutarlilik": 5, "turkce_dil_kalitesi": 8, "dogal_anlatim": 6,
    "ozgunluk": 8, "paragraf_butunlugu": 4, "tekrar_kontrolu": 4, "baslik_kalitesi": 4, "seo_kalitesi": 6,
    "meta_aciklama": 3, "html_gecerliligi": 6, "gorsel_uygunlugu": 5, "lisans_uygunlugu": 5, "rss_uyumlulugu": 5,
}
assert sum(WEIGHTS.values()) == 100

CLICHES = ["önemli bir yere sahip", "tarihin derinliklerine", "zengin bir miras", "gözler önüne ser", "sır perdesi",
           "eşsiz bir", "benzersiz bir", "büyüleyici", "adeta bir", "hiç şüphesiz", "unutulmaz bir", "dikkat çekici bir şekilde",
           "günümüze kadar ulaşmıştır", "çağlar boyunca", "insanlık tarihinin", "vazgeçilmez"]
AI_PHRASES = re.compile(r"(?i)\b(elbette|tabii ki|yapay zek[aâ]|dil modeli|bu makalede|bu yazıda|aşağıda|bir yapay)\b")
GENERIC_CLOSERS = re.compile(r"(?i)^(sonuç olarak|özetle|kısacası|netice olarak|genel olarak bakıldığında)")
EN_WORDS = {"the", "and", "of", "is", "with", "that", "this", "was", "for", "are"}
CAUTION = re.compile(r"(?i)(kaynaklarda farklı|farklı tarih|farklı görüş|farklı rakam|tartışmalı|kesin değil|kesin olarak bilinm|"
                     r"tahmin edil|rivayet|belirsiz|iddia edil|çelişki|kesin bir tarih)")
TR_CHARS = set("çğıöşüÇĞİÖŞÜ")


def _penalty(frac: float, issues: list[tuple[str, str]]) -> float:
    for sev, _ in issues:
        frac -= {"critical": 1.0, "major": 0.35, "minor": 0.1}[sev]
    return max(0.0, min(1.0, frac))


def _lerp(x: float, good: float, bad: float) -> float:
    """x<=good -> 1, x>=bad -> 0, arası doğrusal."""
    if x <= good:
        return 1.0
    if x >= bad:
        return 0.0
    return 1.0 - (x - good) / (bad - good)


def evaluate(ctx: dict) -> dict:
    S = ctx["settings"]
    Q, A = S["quality"], S["article"]
    art, seo, dossier, ver = ctx["article"], ctx["seo"], ctx["dossier"], ctx["verification"]
    img, dup, review = ctx.get("image"), ctx.get("dup") or {}, ctx.get("review")
    html, hints = ctx["html"], ctx.get("hints") or {}
    text_all = blocks_to_text(art["body"])
    text = blocks_to_text(art["body"], headings=False)
    paras = paragraphs(art["body"])
    wc = word_count(text_all)

    comp: dict[str, dict] = {}
    crit: list[str] = []          # kritik hatalar (belirlenimci)
    notes: dict[str, list[str]] = {}

    def done(name, frac, msgs=None):
        comp[name] = {"weight": WEIGHTS[name], "fraction": round(max(0.0, min(1.0, frac)), 3)}
        notes[name] = msgs or []

    rv = review["scores"] if review else None
    ext = ctx.get("mode") == "extractive"     # AI'sız derleme: özgünlük/denetçi/bağımsız-kaynak kapıları uygulanmaz
    EXCLUDED = {"kaynak_yeterliligi", "bilgi_dogrulugu", "bilimsel_tutarlilik", "dogal_anlatim", "ozgunluk"} if ext else set()

    def rev(key, det):  # denetçi puanı varsa belirlenimci ile 50/50 birleştir
        return det if rv is None else 0.5 * det + 0.5 * rv[key] / 100.0

    # ---- grounding kümeleri
    src_texts = [dossier["text"], dossier["title"], " ".join(dossier["categories"])]
    for e in ver.get("independent", []):
        src_texts += [e["title"], e.get("snippet", ""), str(e.get("year") or "")]
    if img:
        src_texts.append(img.get("description_source", ""))
    g = grounding_sets(src_texts)

    # 1 kaynak yeterliliği
    n_ind, need = len(ver.get("independent", [])), int(ver.get("required", S["verification"]["min_independent_sources"]))
    msgs = []
    if not ver.get("sufficient") and not ext:
        crit.append(f"bağımsız kaynak yetersiz ({n_ind}/{need})")
        msgs.append("bağımsız kaynak yetersiz")
    if dossier["char_count"] < int(S["wikipedia"]["min_source_chars"]):
        crit.append("Vikipedi kaynak metni çok kısa")
    done("kaynak_yeterliligi", min(1.0, n_ind / (need + 1)) if ver.get("sufficient") else 0.0, msgs)

    # 3 tarih / 5 sayısal
    nums = numbers_in(text_all)
    years = {n for n in nums if is_year_like(n)}
    bad_years = sorted(y for y in years if y not in g["numbers"])
    others = {n for n in nums if not is_year_like(n) and len(n.replace(".", "")) >= 2}
    bad_nums = sorted(n for n in others if n not in g["numbers"])
    m = []
    if len(bad_years) > Q["max_unsupported_years"]:
        crit.append(f"kaynaklarda bulunmayan yıllar: {', '.join(bad_years)}")
    if bad_years:
        m.append(f"kaynaklarda geçmeyen yıl(lar): {', '.join(bad_years)}. Yalnızca kaynaktaki yılları kullan")
    done("tarih_dogrulugu", 1.0 if not years else max(0.0, 1.0 - 2.0 * len(bad_years) / len(years)), m)
    m = []
    if len(bad_nums) > Q["max_unsupported_numbers"]:
        crit.append(f"kaynaklarda bulunmayan sayılar: {', '.join(bad_nums[:6])}")
    if bad_nums:
        m.append(f"kaynaklarda geçmeyen sayı(lar): {', '.join(bad_nums[:6])}. Türetilmiş/uydurma sayı yazma")
    done("sayisal_veri_dogrulugu", 1.0 if not others else max(0.0, 1.0 - 2.0 * len(bad_nums) / len(others)), m)

    # 4 isimler
    names = proper_names("\n".join(paras))      # tablo/liste hücreleri özel isim sayılmaz
    bad_names = sorted(n for n in names if stem(fold(n)) not in g["stems"])
    m = []
    if bad_names:
        m.append(f"kaynaklarda geçmeyen özel isim(ler): {', '.join(bad_names[:8])}. Kaynakta olmayan isim ekleme")
    if len(bad_names) >= 5 and len(bad_names) / max(1, len(names)) >= 0.35:
        crit.append(f"kaynaklarda bulunmayan çok sayıda özel isim: {', '.join(bad_names[:6])}")
    done("isim_dogrulugu", 1.0 if not names else max(0.0, 1.0 - 2.5 * len(bad_names) / len(names)), m)

    # 2 bilgi doğruluğu (denetçi) / 6 bilimsel tutarlılık
    m = []
    if review:
        uc = len(review["unsupported_claims"])
        claims_f = {0: 1.0, 1: 0.7, 2: 0.4}.get(uc, 0.0)
        done("bilgi_dogrulugu", 0.6 * rv["factual"] / 100.0 + 0.4 * claims_f,
             [f"denetçi: dayanaksız iddia: {c}" for c in review["unsupported_claims"][:5]])
        sci = rv["scientific"] / 100.0
    else:
        done("bilgi_dogrulugu", 0.0, ["denetçi raporu yok"])
        sci = 1.0
    conflicts = ver.get("conflicts") or []
    if conflicts and not art["source_notes"]["conflicts"] and not CAUTION.search(text):
        sci -= 0.3
        notes_c = ["kaynaklar arası çelişki var ama makale temkinli bir dille ele almıyor"]
    else:
        notes_c = []
    done("bilimsel_tutarlilik", sci, notes_c)

    # 7 Türkçe dil kalitesi
    issues = []
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if c in TR_CHARS) / len(letters) < 0.02:
        issues.append(("major", "Türkçe karakter oranı olağandışı düşük (metin Türkçe değil ya da karakterler bozulmuş)"))
    toks = tokens(text)
    if toks and sum(1 for t in toks if t in EN_WORDS) / len(toks) > 0.01:
        issues.append(("major", "metinde İngilizce sözcükler var"))
    if re.search(r"(?i)\b(\w{3,})\s+\1\b", text):
        issues.append(("minor", "art arda tekrarlanan sözcük var"))
    sents = sentences(text)
    avg = sum(word_count(s) for s in sents) / max(1, len(sents))
    if not (8 <= avg <= 30):
        issues.append(("minor", f"ortalama cümle uzunluğu uygunsuz ({avg:.0f} kelime)"))
    if re.search(r"\[\d+\]|\{\{|\}\}|\bTODO\b|\.\.\.\.", text):
        issues.append(("major", "metinde kaynak işareti/şablon kalıntısı var"))
    done("turkce_dil_kalitesi", rev("language", _penalty(1.0, issues)), [m for _, m in issues])

    # 8 doğal anlatım
    issues = []
    low = fold(text)
    hit = [c for c in CLICHES if fold(c) in low]
    if hit:
        issues.append(("minor" if len(hit) < 3 else "major", f"klişe ifadeler: {', '.join(hit[:4])}"))
    if AI_PHRASES.search(text):
        issues.append(("major", "yapay/kalıp ifade bulundu (örn. 'bu makalede', 'elbette', 'aşağıda')"))
    firsts = Counter(fold(s.split()[0]) for s in sents if s.split())
    if len(sents) >= 10 and firsts.most_common(1)[0][1] / len(sents) > 0.2:
        issues.append(("major", f"cümlelerin büyük bölümü aynı sözcükle başlıyor ('{firsts.most_common(1)[0][0]}')"))
    if paras and GENERIC_CLOSERS.match(paras[-1]):
        issues.append(("major", "kapanış paragrafı kalıplaşmış ('sonuç olarak/özetle' ...); konuya özgü kapat"))
    done("dogal_anlatim", rev("naturalness", _penalty(1.0, issues)), [m for _, m in issues])

    # 9 özgünlük
    atoks, stoks = tokens(text), tokens(dossier["text"])
    share = shared_shingle_share(atoks, stoks, 6)
    run = longest_common_run(atoks, stoks, 6)
    issues = []
    if run > Q["max_verbatim_run"] and not ext:
        crit.append(f"kaynaktan {run} kelimelik birebir kopya var")
        issues.append(("critical", f"kaynaktan {run} kelimelik birebir kopya var; kendi cümlelerinle yeniden yaz"))
    if share > Q["max_copy_share"] and not ext:
        crit.append(f"kaynakla ortak ifade oranı yüksek (%{share * 100:.0f})")
    det = _lerp(share, 0.03, Q["max_copy_share"])
    op = " ".join(atoks[:5])
    if op and any(op == " ".join(tokens(o)[:5]) for o in hints.get("openings", [])):
        issues.append(("major", "giriş önceki bir makalenin girişiyle aynı kalıpta"))
    if share > 0.06:
        issues.append(("minor", f"kaynakla ortak ifade oranı %{share * 100:.0f}; daha özgün anlat"))
    done("ozgunluk", rev("originality", _penalty(det, [i for i in issues if i[0] != "critical"])) if run <= Q["max_verbatim_run"] else 0.0,
         [m for _, m in issues])

    # 10 paragraf bütünlüğü
    issues = []
    if not paras:
        issues.append(("critical", "paragraf yok"))
    for p in paras:
        w = word_count(p)
        if w > 200:
            issues.append(("major", f"çok uzun paragraf ({w} kelime); böl"))
            break
    if any(word_count(p) < 10 for p in paras):
        issues.append(("minor", "çok kısa paragraf var (<10 kelime)"))
    if len({fold(p) for p in paras}) < len(paras):
        issues.append(("major", "aynı paragraf birden fazla kez yazılmış"))
    if paras and not (35 <= sum(word_count(p) for p in paras) / len(paras) <= 130):
        issues.append(("minor", "ortalama paragraf uzunluğu 35-130 kelime aralığında değil"))
    done("paragraf_butunlugu", _penalty(1.0, issues), [m for _, m in issues])

    # 11 tekrar
    issues = []
    ss = [set(stems(s)) for s in sents if word_count(s) >= 6]
    dups = sum(1 for i in range(len(ss)) for j in range(i + 1, len(ss)) if jaccard(ss[i], ss[j]) >= 0.8)
    if dups:
        issues.append(("major", f"{dups} cümle çifti neredeyse aynı"))
    sh = [" ".join(atoks[i:i + 6]) for i in range(max(0, len(atoks) - 5))]
    rep = sum(c - 1 for c in Counter(sh).values() if c > 1) / max(1, len(sh))
    if rep > 0.03:
        issues.append(("major", f"metin içinde tekrarlanan ifadeler (%{rep * 100:.0f})"))
    if seo_engine.keyword_density(text, seo["focus_keyword"]) > 0.03:
        issues.append(("major", "anahtar kelime doldurma: yoğunluk %3'ü aşıyor"))
    if dup.get("duplicate"):
        crit.append("yinelenen içerik: " + "; ".join(dup["reasons"][:2]))
        issues.append(("critical", "yinelenen içerik"))
    done("tekrar_kontrolu", _penalty(1.0, issues), [m for _, m in issues])

    # 12 başlık / 13 SEO / 14 meta
    si = seo_engine.issues(seo, paras[0] if paras else "", hints.get("titles", []))
    title_i = [i for i in si if any(k in i[1] for k in ("makale başlığı", "abartılı", "tamamen büyük", "daha önce kullanılmış"))]
    meta_i = [i for i in si if "meta description" in i[1]]
    seo_i = [i for i in si if i not in title_i and i not in meta_i]
    for sev, msg in si:
        if sev == "critical":
            crit.append(msg)
    done("baslik_kalitesi", _penalty(1.0, title_i), [m for _, m in title_i])
    done("seo_kalitesi", _penalty(1.0, seo_i), [m for _, m in seo_i])
    done("meta_aciklama", _penalty(1.0, meta_i), [m for _, m in meta_i])

    # 15 HTML
    hp = validate_html(html)
    if hp:
        crit.append("HTML geçersiz: " + "; ".join(hp[:3]))
    done("html_gecerliligi", 0.0 if hp else 1.0, hp[:5])

    # 16 görsel / 17 lisans
    m = []
    if not img:
        crit.append("görsel yok")
        m.append("görsel bulunamadı")
        ok_img = False
    else:
        ok_img = True
        if not str(img.get("url", "")).startswith("https://"):
            ok_img = False
            m.append("görsel URL'si geçersiz")
        if S["images"].get("check_url", True) and not img.get("url_checked"):
            ok_img = False
            m.append("görsel URL'si doğrulanmadı")
        if len(seo["image_alt"]) == 0:
            ok_img = False
            m.append("ALT metni yok")
        if not ok_img:
            crit.append("görsel doğrulaması başarısız: " + "; ".join(m))
    done("gorsel_uygunlugu", 1.0 if ok_img else 0.0, m)

    m = []
    lic_ok = False
    if img:
        c = classify_image_license({"LicenseShortName": {"value": img.get("license", "")},
                                    "Artist": {"value": img.get("author", "")}, "Credit": {"value": img.get("credit", "")},
                                    "LicenseUrl": {"value": img.get("license_url", "")}})
        lic_ok = c["ok"]
        if not lic_ok:
            m.append(f"görsel lisansı kabul edilemez: {c['reason']}")
    attr_ok = "Vikipedi" in html and "CC BY-SA 4.0" in html and (not img or "Görsel:" in html)
    if not attr_ok:
        m.append("gövdede Vikipedi/görsel atıf metni eksik")
    if not ctx.get("has_source_record", True):
        m.append("dahili kaynak/lisans kaydı yok")
    if m:
        crit.append("lisans/atıf: " + "; ".join(m))
    done("lisans_uygunlugu", 1.0 if (lic_ok and attr_ok and ctx.get("has_source_record", True)) else 0.0, m)

    # 18 RSS
    rp = ctx.get("rss_problems") or []
    if rp:
        crit.append("RSS uyumsuz: " + "; ".join(rp[:3]))
    done("rss_uyumlulugu", 0.0 if rp else 1.0, rp[:5])

    # ---- genel kritikler
    if wc < A["min_words"]:
        crit.append(f"makale çok kısa ({wc} < {A['min_words']} kelime)")
    if wc > A["max_words"]:
        crit.append(f"makale çok uzun ({wc} > {A['max_words']} kelime)")

    pre_crit = list(crit)
    review_crit: list[str] = []
    if review:
        for i in review["issues"]:
            if i["severity"] == "critical":
                review_crit.append(f"denetçi: {i['text']} — {i['explanation']}")
        if review["verdict"] == "reject":
            review_crit.append("denetçi makaleyi reddetti")
        if rv["factual"] < 60:
            review_crit.append(f"denetçi bilgi doğruluğu puanı çok düşük ({rv['factual']:.0f})")
        avg_rv = sum(rv.values()) / len(rv)
        if avg_rv < Q["min_review_avg"]:
            review_crit.append(f"denetçi puan ortalaması düşük ({avg_rv:.0f} < {Q['min_review_avg']})")
    criticals = pre_crit + review_crit
    if not review and not ext:
        criticals.append("bağımsız denetçi raporu yok")

    inc = {k: c for k, c in comp.items() if k not in EXCLUDED}
    for k in EXCLUDED:
        comp[k]["excluded"] = True
    score = round(sum(c["weight"] * c["fraction"] for c in inc.values()) / sum(c["weight"] for c in inc.values()) * 100, 1)
    feedback = list(crit) + review_crit
    feedback += [f"[{k}] {x}" for k, v in notes.items() for x in v if x not in feedback]
    if review:
        feedback += [f"denetçi ({i['severity']}): {i['text']} — {i['explanation']}" for i in review["issues"] if i["severity"] != "critical"][:8]
    if wc < A["min_words"]:
        feedback.append(f"En az {A['min_words']} kelime olmalı; dolgu değil, kaynaktaki bilgileri daha derin işleyerek uzat")
    return {
        "score": score, "min_score": Q["min_score"], "word_count": wc,
        "passed": (not criticals) and score >= Q["min_score"],
        "pre_ok": not pre_crit, "review_missing": review is None and not ext, "mode": "extractive" if ext else "ai",
        "criticals": criticals, "components": comp, "notes": {k: v for k, v in notes.items() if v},
        "feedback": feedback, "unsupported": {"years": bad_years, "numbers": bad_nums, "names": bad_names},
        "copy": {"share": round(share, 3), "longest_run": run},
    }
