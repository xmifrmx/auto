"""Test verileri. KONU KURGUSALDIR ("Aytaş Feneri" gerçek değildir); testlerde yanlış gerçek bilgi dolaşmasın diye.
Buradaki sahte API'ler yalnızca mantığı sınar; gerçek Wikipedia/AI bağlantısı testi DEĞİLDİR."""
from __future__ import annotations

import copy

from src import content_analyzer
from src.config import load_settings

SOURCE_TEXT = """Aytaş Feneri, Ege Denizi'ndeki Kuzgun Adası'nın kuzey ucunda, kayalık bir burun üzerinde yükselen taş bir deniz fenerisidir. Mühendis Selim Arıkan'ın hazırladığı projeye göre 1887 yılında temeli atılmış, 1891 yılında hizmete girmiştir. Kulenin yüksekliği 34 metre, ışık merkezinin deniz seviyesinden yüksekliği ise 61 metredir. Yapı, adanın kuzey kıyısından çıkarılan gri kireçtaşıyla örülmüştür; fenere adını veren de bu yerel taştır.

== Tarihçe ==
=== Fenerin yapılma nedeni ===
1870'li yıllarda Kuzgun Adası çevresinde art arda gemi kazaları yaşandı. Bahriye Nezareti 1874 yılında Kaptan Hasan Tuncer başkanlığında bir inceleme heyeti oluşturdu. Heyet, adanın kuzey burnunun hem en tehlikeli hem de feneri taşıyabilecek tek kayalık olduğunu bildirdi. Kaptan Tuncer'in raporunda 1869 ile 1873 arasında bölgede yedi geminin battığı kayıtlıdır. Proje çalışmaları ancak 1885 yılında başladı ve Selim Arıkan'ın planı 1886 yılında onaylandı.

=== İnşaat ===
İnşaat 1887 yılında başladı. Malzeme adanın kendi taş ocağından sağlandı; ustalar ve işçiler kıyıya kurulan bir barakada yaşadı. Duvarların kalınlığı tabanda 2,1 metre, tepede 0,9 metredir. Kuleye çıkan spiral merdiven 187 basamaklıdır. Lamba odasındaki mercek Paris'te Lemoine ve Oğulları atölyesinde üretildi. 2,4 ton ağırlığındaki bu Fresnel merceği 1890 yılında adaya getirildi. Fener 1891 yılında ilk kez yakıldı.

== Işık sistemi ==
İlk yıllarda lamba bitkisel yağla yakılıyordu. 1912 yılında petrol buharlı lambaya geçildi, 1958 yılında ise elektrikli sisteme dönüldü. Fener her 15 saniyede iki beyaz çakış verir ve ışığı 22 deniz mili uzaktan görülebilir. Sisli havalarda kullanılmak üzere 1898 yılında bir sis çanı eklendi.

== Bekçiler ==
İlk baş bekçi Yüzbaşı Cemal Duran'dı; 1891'den 1909'a kadar görev yaptı. Fener bekçileri aileleriyle birlikte adada yaşıyordu ve adanın nüfusu 1900 yılında 48 kişiydi. Bekçiler gece vardiyalarında lambayı bakımlar, mercek camını temizler ve hava kayıtlarını tutardı. 14 Ocak 1936 gecesi bekçiler fırtınada sürüklenen Seyyar vapurunun mürettebatını ışık işaretleriyle kayalıklardan uzaklaştırdı; vapurdaki 31 kişi kurtuldu.

== Yakın dönem ==
1974 yılında fener otomatik işletmeye geçti ve bekçiler adadan ayrıldı. 1992 yılında Kültür Bakanlığı yapıyı tescilledi. 2009 yılında 18 ay süren bir restorasyon yapıldı ve maliyeti 3,2 milyon lira oldu. Fener 2015 yılında müze olarak ziyarete açıldı. 2023 yılında 21.500 ziyaretçi ağırladı.

== Kaynakça ==
Örnek kaynak listesi.
"""

P = lambda t: {"type": "p", "text": t}
H2 = lambda t: {"type": "h2", "text": t}

ARTICLE = {
    "title": "Aytaş Feneri: Kuzgun Adası'nın Ucunda Bir Asırdan Uzun Süredir Yanan Işık",
    "seo_title": "Aytaş Feneri: Kuzgun Adası'nın Taş Bekçisi",
    "meta_description": "Aytaş Feneri, Kuzgun Adası'nın kuzey ucunda 1891'den beri denizcilere yol gösteriyor. Fenerin inşası, bekçileri ve müzeye dönüşen öyküsü.",
    "tagline": "Bir kayalığın üstünde, gemileri uyaran gri bir kule",
    "focus_keyword": "Aytaş Feneri",
    "related_keywords": ["Kuzgun Adası", "deniz feneri", "Fresnel merceği", "fener bekçileri", "fener restorasyonu"],
    "slug": "aytas-feneri-tarihi",
    "summary": "Kuzgun Adası'nın kuzey burnundaki Aytaş Feneri, gemi kazalarının ardından yapıldı; bekçilerin fırtına gecesindeki kurtarma işinden bugünkü müze işlevine uzanan bir öykü taşıyor.",
    "image": {"title": "Aytaş Feneri'nin kayalık burundaki görünümü",
              "alt": "Kuzgun Adası'nın kayalık burnunda yükselen gri taş Aytaş Feneri",
              "description": "Gri kireçtaşından örülmüş fener kulesi, adanın kuzey ucundaki kayalığın üzerinde görülüyor."},
    "body": [
        P("Kuzgun Adası'nın kuzey ucunda, dalgaların yıllardır aşındırdığı bir kayalığın üstünde gri bir kule durur. Aytaş Feneri, 1891 yılında ilk kez yandığında Ege'nin bu kesiminden geçen kaptanlara tek bir şey söylüyordu: burada kayalar var, uzak durun. Bugün ışığı kendiliğinden yanıyor, odaları ise bir müzenin sessizliğiyle dolu. Yine de kulenin öyküsü denizcilerin, mühendislerin ve bekçilerin ortak hafızasında canlılığını koruyor."),
        H2("Kazalardan Karara"),
        P("Fenerin yapılmasına giden yol, bir mühendislik hevesinden çok bir hesaplaşmayla açıldı. 1870'li yıllarda adanın çevresinde gemiler birbiri ardına karaya oturunca Bahriye Nezareti sorunu görmezden gelemedi. 1874 yılında Kaptan Hasan Tuncer'in başkanlığında bir heyet adaya gönderildi. Heyetin hazırladığı rapor, kuzey burnunu hem en tehlikeli nokta hem de kuleyi taşıyabilecek tek sağlam zemin olarak tarif ediyordu."),
        P("Rapordaki kayıtlara göre 1869 ile 1873 arasında bölgede yedi gemi batmıştı. Bu tablo, karar vericilerin gözünde adayı uzak bir köşe olmaktan çıkarıp ihmal edilemez bir rota üzerine yerleştirdi. Yine de iş hızlı ilerlemedi; proje çalışmaları 1885 yılında başlayabildi ve Mühendis Selim Arıkan'ın planı ancak 1886 yılında onay gördü. Aradan geçen bu yıllar, bir fenerin yalnızca kuleden ibaret olmadığını, kararların ve onayların da bu yapının görünmeyen bir parçası olduğunu hatırlatıyor."),
        H2("Taşın ve Merceğin Hikâyesi"),
        P("Temeli 1887 yılında atılan kule için malzeme uzaklardan getirilmedi. Gri kireçtaşı adanın kuzey kıyısındaki ocaktan çıkarıldı ve fener adını da bu yerel taştan aldı. Ustalar ve işçiler kıyıya kurulan bir barakada yaşadı. Böylece kule, üzerinde durduğu coğrafyanın malzemesiyle büyümüş oldu; taşın rengi kayalıkla neredeyse bütünleşti."),
        P("Tamamlandığında kule 34 metre yüksekliğe ulaşmıştı. Işığın deniz seviyesinden 61 metrede durması ise onu uzak mesafelerden fark edilir kılıyordu. Duvarlar tabanda 2,1 metre kalınlığındaydı ve yukarı çıktıkça 0,9 metreye inerek kuleye hem sağlamlık hem de zarif bir daralma kazandırıyordu. Lamba odasına ulaşmak isteyen biri 187 basamaklı spiral bir merdiveni tırmanmak zorundaydı."),
        P("Kulenin en değerli parçası ise Paris'te Lemoine ve Oğulları atölyesinde üretilen Fresnel merceğiydi. 2,4 ton ağırlığındaki bu mercek 1890 yılında adaya getirildi ve fener bir sonraki yıl ilk kez yakıldı. Işık her 15 saniyede iki beyaz çakış veriyor, 22 deniz mili uzaktan görülebiliyordu. Bir gemi kaptanı için bu ritim, karanlıkta okunan bir imza gibiydi; aynı ritmi taşıyan başka bir ışığın bulunmaması, kıyıyı tanımayı da kolaylaştırıyordu."),
        H2("Işığın Yakıtı Değişirken"),
        P("Fenerin kalbi aynı kaldı ama onu besleyen yakıt zamanla değişti. İlk yıllarda lamba bitkisel yağla yanıyordu. Bu düzen 1912 yılına kadar sürdü; o tarihte petrol buharlı bir lamba devreye girdi. Elektrik ise ancak 1958 yılında geldi ve fener sistemi tamamen elektrikli hale geçti. Sis çanı 1898 yılında kuleye eklendi; görüşün kapandığı gecelerde ışığın yetmediği yerde ses devreye girdi ve uyarı görevini üstlendi."),
        H2("Bekçilerin Dünyası"),
        P("İlk baş bekçi Yüzbaşı Cemal Duran, 1891'den 1909'a kadar görevde kaldı. Bekçiler ailelerini de adaya getiriyordu; 1900 yılında adanın nüfusu 48 kişiydi ve fener bu küçük topluluğun gündeliğinde belirleyici bir yer tutuyordu. Gündüzleri bakım, geceleri nöbet düzeni, adadaki hayatın ritmini kuruyordu. Böyle küçük bir yerleşimde bir fenerin ışığı, aynı zamanda günün ne zaman başlayıp ne zaman bittiğini de belirleyen bir saat işlevi görüyordu."),
        P("Gece vardiyalarında bekçiler lambayı bakımlar, mercek camını temizler ve hava durumunu kayda geçirirdi. Bu sessiz emeğin en bilinen sonucu 14 Ocak 1936 gecesi görüldü. Fırtınada sürüklenen Seyyar vapurunun mürettebatı, bekçilerin verdiği ışık işaretleriyle kayalıklardan uzaklaştırıldı ve vapurdaki 31 kişinin tamamı kurtuldu. Bu olay, fenerin yalnızca bir yön işareti değil, doğrudan insan hayatına dokunan bir araç olduğunu gösterdi."),
        H2("Otomasyon, Koruma ve Müze Dönemi"),
        P("1974 yılında fener otomatik işletmeye geçti ve bekçiler adadan ayrıldı. Yapı, 1992 yılında Kültür Bakanlığı tarafından tescillendi. 2009 yılında 18 ay süren kapsamlı bir restorasyon gerçekleştirildi; çalışmanın maliyeti 3,2 milyon lira oldu. Tescil ve onarım, kuleyi yalnızca ayakta tutmakla kalmadı, ona yeni bir işlev kazandırmanın da zeminini hazırladı."),
        P("Kulenin kapıları 2015 yılında müze olarak halka açıldı. 2023 boyunca 21.500 kişi, bir zamanlar yalnızca denizcilere seslenen bu kuleye çıktı. Merdiveni tırmanan her ziyaretçi, bekçilerin attığı adımları farklı bir amaçla da olsa yeniden atıyor."),
        H2("Sayılarla Aytaş Feneri"),
        {"type": "table", "headers": ["Özellik", "Değer"], "rows": [
            ["Hizmete giriş", "1891"], ["Kule yüksekliği", "34 metre"], ["Işık merkezi yüksekliği", "61 metre"],
            ["Basamak sayısı", "187"], ["Işık menzili", "22 deniz mili"]]},
        H2("Kısa Zaman Çizelgesi"),
        {"type": "ol", "items": [
            "1874: Kaptan Hasan Tuncer başkanlığındaki heyet adayı inceledi.",
            "1887: Kulenin temeli atıldı.", "1891: Fener ilk kez yandı.", "1898: Sis çanı eklendi.",
            "1912: Petrol buharlı lambaya geçildi.", "1958: Elektrikli sisteme dönüldü.",
            "1974: Fener otomatik işletmeye alındı.", "2015: Fener müze olarak ziyarete açıldı."]},
        H2("Kulenin Bıraktığı İz"),
        P("Aytaş Feneri'nin hikâyesi, teknik bir yapının zamanla bir topluluğun belleğine nasıl yerleştiğini gösteriyor. Bir mühendisin çizimiyle başlayan iş, yedi geminin batışını izleyen bir kararın ürünüydü; sonra bekçilerin gece nöbetlerine, fırtınada kurtarılan otuz bir canın anısına ve bugünün ziyaretçilerine uzandı. Kulenin ışığı artık tek başına bir yol göstermiyor; geçmişe de ışık tutuyor."),
    ],
    "source_notes": {"editorial_changes": "Kaynak metin yeniden kurgulandı, olaylar nedensellikle bağlandı.", "conflicts": [], "cautious_points": []},
}

REVIEW = {"scores": {"factual": 95, "scientific": 94, "language": 94, "naturalness": 92, "originality": 93, "structure": 94},
          "unsupported_claims": [], "issues": [], "verdict": "approve"}


# Testler gönderilen config/settings.json'daki AI sağlayıcı seçimine bağlı olmasın (hermetik)
NEUTRAL_AI = {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o", "review_model": "",
              "max_tokens": 8192, "review_max_tokens": 3000, "json_mode": True, "max_input_chars": 0,
              "fallbacks": [], "fallback_extractive": False}


def settings(**over):
    s = load_settings(None, {})
    s["ai"].update(NEUTRAL_AI)
    s["wikipedia"]["min_source_chars"] = 1500
    s["wikipedia"]["min_page_bytes"] = 1000
    s["http"]["pause"] = 0
    s["schedule"]["all_feed_slug"] = ""      # birleşik besleme yalnızca kendi testlerinde açılır
    for k, v in over.items():
        sec, key = k.split("__")
        s[sec][key] = v
    return s


def page():
    return {"title": "Aytaş Feneri", "pageid": 4242, "lang": "tr", "url": "https://tr.wikipedia.org/wiki/Ayta%C5%9F_Feneri",
            "revid": 777001, "updated": "2026-10-01T10:00:00Z", "length": 22000, "text": SOURCE_TEXT,
            "categories": ["Kategori:Deniz fenerleri", "Kategori:Vikipedi bakım", "Kategori:Ege Denizi"],
            "images": ["Dosya:Aytas Feneri.jpg", "Dosya:Flag of X.svg"], "pageimage": "Aytas_Feneri.jpg",
            "pageimage_original": None, "wikibase_item": "Q999001", "disambiguation": False, "redirect": False,
            "en_title": "Aytas Lighthouse", "external_links": ["https://example.org/a", "https://example.edu/b"]}


def dossier(s=None):
    return content_analyzer.analyze(page(), s or settings())


def verification(n=3):
    ev = [{"verifier": "openalex", "type": "academic", "title": f"Aytas Lighthouse and Aegean navigation study {i}",
           "venue": "Journal of Maritime Heritage", "year": 2010 + i, "url": f"https://doi.org/10.1/x{i}",
           "snippet": "Kuzgun lighthouse Fresnel lens keepers.", "relevance": 0.9} for i in range(n)]
    return {"independent": ev, "crosschecks": [], "conflicts": [], "queries": ["Aytas Lighthouse"], "errors": [],
            "sufficient": n >= 2, "required": 2, "reason": "", "checked_at": "2026-11-26T06:00:00Z"}


def image():
    return {"file_title": "File:Aytas Feneri.jpg", "url": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/aa/Aytas_Feneri.jpg/1200px-Aytas_Feneri.jpg",
            "width": 1200, "height": 800, "mime": "image/jpeg", "original_url": "https://upload.wikimedia.org/wikipedia/commons/a/aa/Aytas_Feneri.jpg",
            "commons_page": "https://commons.wikimedia.org/wiki/File:Aytas_Feneri.jpg", "author": "Deniz Yıldız", "credit": "Own work",
            "license": "CC BY-SA 4.0", "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "attribution_required": True, "description_source": "Aytaş Feneri kuzey burnu", "date": "2020-05-01", "url_checked": True}


def ext(short="CC BY-SA 4.0", url="https://creativecommons.org/licenses/by-sa/4.0/", artist="Deniz Yıldız", **more):
    d = {"LicenseShortName": {"value": short}, "LicenseUrl": {"value": url}, "Artist": {"value": artist},
         "Credit": {"value": "Own work"}, "AttributionRequired": {"value": "true"},
         "ImageDescription": {"value": "<b>Aytaş Feneri</b> kuzey burnu"}}
    d.update({k: {"value": v} for k, v in more.items()})
    return d


def article():
    return copy.deepcopy(ARTICLE)


# ---------------------------------------------------------------------- sahte API'ler
class FakeAi:
    """Sırayla hazır JSON yanıtları döndürür (OpenAI/Anthropic çağrısı YAPMAZ)."""
    def __init__(self, article_=None, review=None, articles=None):
        self.articles = list(articles) if articles else [article_ or article()]
        self.review = review or copy.deepcopy(REVIEW)
        self.calls = []
        self.usage = {"calls": 0}

    def complete_json(self, system, user, **kw):
        self.calls.append(("review" if "denetçi" in system else "write", user))
        self.usage["calls"] += 1
        if "denetçi" in system:
            return copy.deepcopy(self.review)
        return copy.deepcopy(self.articles.pop(0) if len(self.articles) > 1 else self.articles[0])


class FakeWiki:
    def __init__(self, pg=None):
        self.pg = pg or page()

    def search(self, q, limit=50, offset=0):
        return [{"title": self.pg["title"], "pageid": self.pg["pageid"]}]

    def category_members(self, c, max_total=300):
        return []

    def page_infos(self, titles):
        return {self.pg["title"]: {"pageid": self.pg["pageid"], "title": self.pg["title"], "missing": False,
                                   "redirect": False, "disambiguation": False, "length": 22000,
                                   "revid": self.pg["revid"], "timestamp": "x", "url": self.pg["url"],
                                   "wikibase_item": "Q999001"}}

    def fetch_page(self, title):
        return copy.deepcopy(self.pg)

    def creation_info(self, pid):
        return {"created": "2012-03-04T00:00:00Z", "created_by": "Kullanici"}

    def rights(self):
        return {"text": "Creative Commons Attribution-ShareAlike 4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"}

    def latest_revisions(self, titles):
        return {t: {"revid": self.pg["revid"], "length": 22000, "pageid": self.pg["pageid"]} for t in titles}

    def commons_imageinfo(self, names, width=1200):
        return {"File:Aytas Feneri.jpg": {
            "url": "https://upload.wikimedia.org/wikipedia/commons/a/aa/Aytas_Feneri.jpg",
            "thumburl": image()["url"], "thumbwidth": 1200, "thumbheight": 800, "width": 3000, "height": 2000,
            "mime": "image/jpeg", "descriptionurl": "https://commons.wikimedia.org/wiki/File:Aytas_Feneri.jpg",
            "extmetadata": ext()}}

    def commons_search(self, q, limit=12, width=1200):
        return {}


class FakeHttp:
    """Doğrulayıcı API'leri ve görsel HEAD isteği için sahte HTTP."""
    def __init__(self, openalex_hits=3):
        self.count = 0
        self.hits = openalex_hits

    def get_json(self, url, params=None, headers=None, **kw):
        self.count += 1
        if "openalex" in url:
            res = []
            for i in range(self.hits):
                res.append({"id": f"https://openalex.org/W{i}", "doi": f"https://doi.org/10.9/{i}",
                            "title": f"Aytas Lighthouse and the Aegean sea routes {i}", "publication_year": 2015 + i,
                            "primary_location": {"source": {"display_name": "Maritime Heritage Review"}},
                            "abstract_inverted_index": {"Lighthouse": [0], "keepers": [1]}})
            return {"results": res}
        if "wikidata" in url:
            return {"entities": {"Q999001": {"labels": {"en": {"value": "Aytas Lighthouse"}}, "claims": {
                "P571": [{"mainsnak": {"datavalue": {"value": {"time": "+1891-00-00T00:00:00Z"}}}}]}}}}
        return {"message": {"items": []}}

    def head_ok(self, url):
        return {"ok": True, "status": 200, "content_type": "image/jpeg"}
