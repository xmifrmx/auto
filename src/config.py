"""Sabit ayarlar ve kategori tanımları: 13 genel + 7 teknoloji + Tarihte Bugün + Avcılık (toplam 22); hepsinde Yoast başlık/açıklama sınırları geçerli."""
import os
import re
from datetime import timedelta, timezone

TR_TZ = timezone(timedelta(hours=3))  # Türkiye kalıcı olarak UTC+3
SITE_TITLE = "Wikipedia Premium RSS"
AUTHOR = "Editör Masası"
LANG = "tr"
LICENSE_TEXT = ("Makaleler Türkçe Vikipedi içeriğinden derlenmiştir; "
                "kaynak madde bağlantısı her makalede verilir. Vikipedi metni CC BY-SA 4.0 lisanslıdır.")

# Üretim sınırları
FEED_AGE_HOURS = 36        # yeni makale varsa bundan eski öğeler akıştan çıkar
MIN_WORDS, MAX_WORDS = 1200, 10 ** 9   # üst sınır fiilen yok: madde ne kadar uzunsa makale de o kadar uzun olur
SOURCE_CHARS = 9000        # modele verilen kaynak metin üst sınırı (ücretsiz TPM kotaları için)
WORKERS = 3
TOPIC_TRIES = 2            # bir makale için denenecek en çok konu
OFFLINE_TOPIC_TRIES = 8    # yerel (LLM'siz) modda yetersiz maddeler elendiği için daha çok konu denenir
OFFLINE_SOURCE_CHARS = 10 ** 9  # yerel modda kaynak metin kırpılmaz (sınırsız)
LLM_TRIES = 3              # bir konu için en çok üretim denemesi
MAX_LLM_CALLS = 90         # tek çalışmadaki toplam model isteği üst sınırı
RUN_DEADLINE_SECONDS = 20 * 60  # bu süreden sonra yeni üretim başlatılmaz
SEO_TITLE_MIN, SEO_TITLE_MAX, SEO_TITLE_TARGET = 50, 60, 55  # Yoast başlık sınırları (seo_title=True kategoriler)
ATTRIBUTION = False          # makale sonuna Vikipedi kaynak/lisans notu eklenir (yalnızca metin; bağlantı yok)
ATTRIBUTION_LINK = False    # True: kaynak notuna Vikipedi bağlantısı da eklenir (makale içinde dış bağlantı istenmiyorsa False)
META_MIN, META_MAX = 120, 155   # Yoast meta açıklama sınırları (yeşil aralık 120-156)

_TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def slugify(text: str) -> str:
    text = text.translate(_TR_MAP).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def site_url() -> str:
    explicit = os.environ.get("SITE_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        host = f"https://{owner.lower()}.github.io"
        return host if name.lower() == f"{owner.lower()}.github.io" else f"{host}/{name}"
    return "http://localhost:8000"


def _cat(name, desc, seeds, style, person=False, per_run=2, feed_max=10, seo_title=True, today=False, age_hours=None,
         slug=None, require=None, offset_max=60, pinned=None):
    return {"name": name, "slug": slug or slugify(name), "desc": desc, "seeds": seeds, "style": style,
            "person": person, "per_run": per_run, "feed_max": feed_max, "seo_title": seo_title,
            "today": today, "age_hours": age_hours, "require": require, "offset_max": offset_max, "pinned": pinned}


def _tech(name, desc, seeds, style, slug=None):
    """Teknoloji kategorisi: varsayılan ayarlarla (çalışma başına 2 makale, akışta en çok 10 öğe) aynıdır."""
    return _cat(name, desc, seeds, style, slug=slug)


# Avcılık kategorisi için ilgi süzgeci (yalnızca av sporları, balık avı, av tüfekleri, av tarihi, Türkiye'de av, av ekipmanı):
# madde metninde bu sözcükler en az 12 kez geçmeli ve girişte (ilk 600 karakter) bulunmalı; genel "balıkçı", "yaban hayatı" vb. sayılmaz.
AVCILIK_ILGI = re.compile(
    r"\b(?:av|avı|avın|avda|avdan|ava|avlar\w*|avcı\w*|avlan\w*|avla\w*|olta\w*|balık avı\w*|"
    r"av tüfe\w*|av sahas\w*|deniz balıkçılığ\w*)\b", re.I)


CATEGORIES = [
    _cat("Bilim ve Doğa", "Doğa bilimleri, canlılar, gezegenler ve doğa olayları üzerine makaleler.",
         ["fizik", "kimya", "biyoloji", "astronomi", "ekoloji", "jeoloji", "meteoroloji", "evrim",
          "hayvan türü", "bitki türü", "iklim", "gezegen", "kimyasal element", "ekosistem"],
         "Kavramı önce somut bir örnekle tanıt, sonra işleyişi ve kanıtları adım adım anlat."),
    _cat("Coğrafya ve Yerler", "Şehirler, doğal oluşumlar, bölgeler ve ülkeler hakkında makaleler.",
         ["şehir", "nehir", "dağ", "ada", "göl", "ülke", "bölge", "milli park", "boğaz", "çöl",
          "antik kent", "ilçe", "yarımada", "deniz"],
         "Yeri okuyucunun gözünde canlandır: konum, doğa, tarih ve yaşam; sıralı bir gezi akışı kur."),
    _cat("Din ve İnanç", "Dinler, inanç sistemleri, ritüeller ve dinî kurumlar üzerine tarafsız makaleler.",
         ["dinler tarihi", "mezhep", "ibadet", "kutsal kitap", "mitoloji", "tasavvuf", "tapınak",
          "peygamber", "inanç sistemi", "dinî bayram", "hac", "manastır", "ritüel", "ruhban sınıfı"],
         "Tarafsız ve betimleyici ol; hiçbir inancı yüceltme ya da küçümseme, inanç iddialarını "
         "'inanılır', 'kabul edilir' kalıplarıyla aktar."),
    _cat("Felsefe ve Düşünce", "Felsefe akımları, düşünürler ve temel sorular üzerine makaleler.",
         ["felsefe akımı", "filozof", "etik", "epistemoloji", "metafizik", "varoluşçuluk", "stoacılık",
          "siyaset felsefesi", "estetik", "bilim felsefesi", "ütopya", "rasyonalizm", "empirizm", "ahlak felsefesi"],
         "Düşünceyi bir soru etrafında kur; görüşleri ve karşı görüşleri dengeli aktar."),
    _cat("İnsan ve Toplum", "Toplum, kültür, ekonomi, hukuk ve insan davranışı üzerine makaleler.",
         ["sosyoloji", "antropoloji", "göç", "kentleşme", "aile", "eğitim sistemi", "toplumsal hareket",
          "ekonomi", "hukuk", "demografi", "psikoloji", "dil bilimi", "gelenek", "sivil toplum"],
         "Olguyu örneklerle ve kavramlarla açıkla; toplumsal etkilerini sakin bir dille değerlendir."),
    _cat("Kültür ve Sanat", "Sanat dalları, edebiyat, müzik, sinema ve geçmişten gelen kültürel miras.",
         ["resim", "heykel", "sinema", "edebiyat", "müzik türü", "mimari", "tiyatro", "fotoğrafçılık",
          "nostalji", "klasik film", "opera", "el sanatı", "festival", "roman"],
         "Eserin ya da akımın dönemini, üslubunu ve etkisini anlat; nostaljik konularda sıcak ama abartısız ol."),
    _cat("Matematik ve Mantık", "Matematik, mantık ve hesaplama üzerine anlaşılır makaleler.",
         ["teorem", "geometri", "cebir", "olasılık", "sayı teorisi", "mantık", "kümeler kuramı", "istatistik",
          "analiz", "asal sayı", "topoloji", "algoritma", "hesaplama kuramı", "kombinatorik"],
         "Sezgiyi önce kur, sonra tanımlara geç; her kavramı küçük bir örnekle pekiştir."),
    _cat("Sağlık ve Tıp", "Hastalıklar, tıp tarihi, vücut ve halk sağlığı üzerine bilgilendirici makaleler.",
         ["hastalık", "tıp tarihi", "aşı", "beslenme", "anatomi", "organ", "tedavi yöntemi",
          "bağışıklık sistemi", "psikiyatri", "eczacılık", "vitamin", "salgın", "cerrahi", "halk sağlığı"],
         "Yalnızca bilgilendir; kişiye özel tanı ya da tedavi önerisi verme, ilaç dozu yazma."),
    _cat("Spor ve Oyunlar", "Spor dalları, turnuvalar, geleneksel oyunlar ve video oyunları.",
         ["futbol", "basketbol", "olimpiyat oyunları", "satranç", "spor dalı", "dünya kupası", "atletizm",
          "geleneksel oyun", "video oyunu", "masa oyunu", "yüzme", "tenis", "güreş", "eski oyunlar"],
         "Kuralları, tarihçeyi ve unutulmaz anları canlı bir anlatımla ver."),
    _cat("Tarih ve Olaylar", "Tarihî olaylar, dönemler ve 'tarihte bugün' yıldönümü yazıları.",
         ["savaş", "devrim", "antlaşma", "imparatorluk", "medeniyet", "isyan", "keşifler", "Osmanlı",
          "Roma", "Orta Çağ", "Soğuk Savaş", "arkeoloji", "krallık", "tarihî olay"],
         "Olayı nedenleri, akışı ve sonuçlarıyla kronolojik anlat; yorumları olgulardan ayır.",
         ),
    _cat("Teknoloji ve Uygulamalı Bilimler", "Mühendislik, bilişim, enerji ve icatlar üzerine makaleler.",
         ["bilgisayar", "yapay zekâ", "mühendislik", "enerji", "internet", "uzay araştırmaları", "robotik",
          "telekomünikasyon", "malzeme bilimi", "otomobil", "havacılık", "yenilenebilir enerji",
          "yarı iletken", "icat"],
         "Teknolojinin çözdüğü sorunu, çalışma mantığını ve etkisini sade bir dille anlat."),
    _cat("Yaşam ve Biyografi", "Sporcu, sanatçı, kâşif ve girişimcilerin yaşam öyküleri.",
         ["Türk sporcu", "Amerikalı girişimci", "İngiliz kâşif", "Türk oyuncu", "Türk gazeteci",
          "İtalyan seyyah", "Amerikalı astronot", "Türk yönetmen", "Japon mimar", "Fransız şef",
          "Türk fotoğrafçı", "Amerikalı yazar", "Türk müzisyen", "Brezilyalı futbolcu"],
         "Kişinin yaşamını dönüm noktalarıyla anlat; yaşam öyküsünü kişinin çevresi ve dönemiyle ilişkilendir.",
         person=True),
    _cat("Biografiler", "Bilim, siyaset, edebiyat ve düşünce dünyasından önemli kişilerin biyografileri.",
         ["Alman fizikçi", "İngiliz yazar", "Fransız ressam", "Osmanlı devlet adamı", "Türk şair",
          "İtalyan mucit", "Rus besteci", "Yunan filozof", "Amerikalı matematikçi", "Türk mimar",
          "Arap hekim", "Türk bilim insanı", "Polonyalı astronom", "Osmanlı sultanı"],
         "Kişinin yaşamını ve katkısını kronolojik, abartısız ve tarafsız biçimde anlat.",
         person=True),
    # ---- Teknoloji kategorileri (mevcut 13 kategoriye dokunmadan eklenmiştir) ----
    # /makale/teknoloji/rss.xml adresi artık haber akışına (src/news.py) ayrıldı; Vikipedi tabanlı bu kategori
    # içerik ve işleyişi değişmeden yeni adreste yayınlanır.
    _tech("Teknoloji Rehberi", "Güncel teknolojiler, dijital dönüşüm, akıllı cihazlar ve yeni nesil çözümler üzerine makaleler.",
          ["teknoloji şirketi", "akıllı telefon", "dijital dönüşüm", "bulut bilişim", "nesnelerin interneti", "5G",
           "elektrikli araç", "sanal gerçeklik", "artırılmış gerçeklik", "blok zinciri", "kuantum bilgisayar",
           "giyilebilir teknoloji", "akıllı ev", "yarı iletken üretimi"],
          "Teknolojinin neyi mümkün kıldığını somut bir kullanım örneğiyle anlat; işleyişi ve etkisini sade bir dille aç.",
          slug="teknoloji-rehberi"),
    _tech("Yapay Zekâ", "Yapay zekâ, makine öğrenimi, dil modelleri ve akıllı sistemler üzerine makaleler.",
          ["yapay zekâ", "makine öğrenimi", "derin öğrenme", "büyük dil modeli", "sinir ağı", "doğal dil işleme",
           "bilgisayarla görme", "üretken yapay zekâ", "ChatGPT", "pekiştirmeli öğrenme", "yapay zekâ etiği",
           "konuşma tanıma", "öneri sistemi", "yapay genel zekâ"],
          "Kavramı gündelik bir örnekle tanıt; çalışma mantığını, sınırlarını ve tartışma noktalarını dengeli anlat."),
    _tech("Sosyal Medya", "Sosyal ağlar, içerik üreticiliği ve dijital iletişim platformları üzerine makaleler.",
          ["sosyal medya", "sosyal ağ", "Instagram", "TikTok", "YouTube", "Facebook", "Twitter", "Telegram",
           "WhatsApp", "LinkedIn", "Reddit", "Discord", "içerik üreticisi", "influencer"],
          "Platformun ortaya çıkışını, kullanım biçimini ve topluma etkisini kronolojik ve tarafsız anlat."),
    _tech("Siber Güvenlik", "Bilgi güvenliği, siber saldırılar, şifreleme ve dijital korunma yöntemleri.",
          ["bilgi güvenliği", "siber saldırı", "kötü amaçlı yazılım", "fidye yazılımı", "şifreleme", "güvenlik duvarı",
           "kimlik avı", "sızma testi", "açık anahtarlı şifreleme", "sıfır gün açığı", "VPN", "kimlik doğrulama",
           "botnet", "veri ihlali"],
          "Tehdidi ve korunma ilkelerini anlat; saldırı yöntemlerini adım adım uygulanabilir bir kılavuza dönüştürme."),
    _tech("Yazılım ve Programlama", "Programlama dilleri, yazılım geliştirme yöntemleri ve açık kaynak dünyası.",
          ["programlama dili", "yazılım mühendisliği", "algoritma", "Python", "JavaScript", "açık kaynak",
           "işletim sistemi", "veri tabanı", "web geliştirme", "sürüm kontrol sistemi",
           "nesne yönelimli programlama", "yazılım mimarisi", "Linux", "uygulama programlama arayüzü"],
          "Aracın hangi sorunu çözdüğünü, nasıl çalıştığını ve nerede kullanıldığını bir geliştiricinin gözünden anlat."),
    _tech("Donanım ve Mobil", "İşlemciler, mobil cihazlar, bellek ve bilgisayar donanımı üzerine makaleler.",
          ["mikroişlemci", "grafik işlem birimi", "tablet bilgisayar", "bilgisayar belleği", "anakart", "ekran teknolojisi",
           "kablosuz iletişim", "bilgisayar donanımı", "pil teknolojisi", "Android", "iOS", "işlemci mimarisi",
           "sabit disk", "akıllı saat"],
          "Donanımın iç yapısını ve performansa etkisini sade anlat; teknik terimleri ilk geçtiği yerde açıkla."),
    _tech("İnternet ve Web", "İnternetin altyapısı, web teknolojileri, arama motorları ve dijital hizmetler.",
          ["internet", "web tarayıcısı", "arama motoru", "e-ticaret", "bulut depolama", "alan adı", "web sitesi",
           "dijital medya", "akış hizmeti", "e-posta", "internet protokolü", "içerik yönetim sistemi",
           "dijital pazarlama", "çevrimiçi hizmet"],
          "Hizmetin ya da altyapının arka planını, tarihçesini ve günlük kullanımdaki yerini anlaşılır biçimde anlat."),
    # ---- Tarihte Bugün: yalnızca bugünün yıldönümü olaylarından; akış 24 saatte yenilenir ----
    _cat("Tarihte Bugün", "Bugünün tarihinde yaşanmış olaylar, doğumlar ve dönüm noktaları üzerine makaleler.",
         ["savaş", "devrim", "antlaşma", "imparatorluk", "keşif", "isyan", "Osmanlı", "arkeoloji", "krallık", "tarihî olay"],
         "Olayı nedenleri, akışı ve sonuçlarıyla kronolojik anlat; bugünün tarihini girişte an, yorumları olgulardan ayır.",
         per_run=3, feed_max=10, seo_title=True, today=True, age_hours=24),
    # ---- Avcılık (mevcut kategorilere dokunmadan eklenmiştir): /makale/avcilik/rss.xml, diğerleriyle aynı işleyiş ----
    # Konu dışı madde gelmesin diye yalnızca bu kategori için "require" (ilgi süzgeci) ve dar arama aralığı kullanılır.
    _cat("Avcılık", "Av sporları, deniz balık avı, av tüfekleri, av tarihi, Türkiye'de av keşfi ve av için gerekli ekipmanlar.",
         ["av sporları", "avcılık sporu", "deniz balık avı", "olta ile balık avı", "deniz balıkçılığı", "av tüfeği",
          "pompalı tüfek", "çifte av tüfeği", "avcılık tarihi", "tarih öncesi avcılık", "Türkiye'de avcılık",
          "av turizmi", "av ekipmanları", "av malzemeleri"],
         "Yalnızca avcılıkla ilgili anlat: av sporları, deniz balık avı, av tüfekleri, av tarihi, Türkiye'de av ve "
         "av ekipmanları; tarihsel ve kültürel bağlamı, yasal kuralları ve etik ilkeleri gözet, konudan sapma.",
         slug="avcilik", require=(AVCILIK_ILGI, 12, 600), offset_max=20,
         # KESİN KURAL: Avcılık'ta serbest Vikipedi araması yoktur; adaylar yalnızca bu madde adlarından ve kategorilerden gelir.
         pinned={"titles": ["Avcılık", "Av", "Balık avı", "Olta balıkçılığı", "Olta", "Balıkçılık", "Av tüfeği",
                            "Pompalı tüfek", "Çifte tüfek", "Av köpeği", "Doğancılık", "Av turizmi", "Av sezonu",
                            "Av ruhsatı", "Trap (spor)", "Skeet", "Atıcılık", "Okçuluk", "Tuzak", "Spor avcılığı",
                            "Yaban hayatı yönetimi", "Kuş avı", "Balık tutma", "Zıpkınla balık avı", "Dalış avcılığı",
                            "Ateşli silah", "Avcılık tarihi", "Av silahı"],
                 "categories": ["Avcılık", "Balık avı", "Balıkçılık", "Av tüfekleri", "Av silahları", "Olta",
                                "Avcılık ekipmanları", "Avcılık tarihi", "Türkiye'de avcılık", "Av sporları",
                                "Av hayvanları", "Av köpekleri", "Doğancılık"]}),
]


# ---------------------------------------------------------------------------
# Konu süzgeci (tüm Vikipedi kategorileri; "Tarihte Bugün" hariç): Vikipedi araması bazen alakasız madde getirir.
# Madde metninde kategoriyle ilgili sözcükler yeterince geçmeli ve girişte (ilk ~450 karakter) bulunmalı; aksi halde atlanır.
# Sözcüklerde sonu "$" olanlar tam sözcük (kısa/yanıltıcı kökler), diğerleri kök olarak aranır. Metin küçük harfe çevrilir.
# ---------------------------------------------------------------------------
_SUF = r"(?:lar|ler|ın|in|un|ün|ı|i|u|ü|da|de|ta|te|dan|den|tan|ten|nın|nin|ya|ye|a|e)?"


def _rx(*words):
    parts = [(re.escape(w[:-1]) + _SUF + r"\b") if w.endswith("$") else (re.escape(w) + r"\w*") for w in words]
    return re.compile(r"\b(?:" + "|".join(parts) + ")")


_BIO_LEAD = re.compile(r"\bd\.\s|\bö\.\s|\bdoğ|\böl|\bmö\b|\bms\b|\d{3,4}\s*[–—-]\s*\d{0,4}")
_BIO_WORDS = _rx("doğ", "öl", "hayat", "yaşam", "eğitim", "evlen", "çocuk", "kariyer", "eser", "kitap", "çalışma",
                 "genç", "aile", "yaşa", "ölüm", "babası", "annesi", "kurdu", "yazdı", "ünlü", "dönem")
_BIO_REJECT = re.compile(r"(savaşı|savaşları|antlaşması|imparatorluğu|krallığı|devleti|şehri|kenti|ilçesi|tarihi|"
                         r"üniversite|cumhuriyeti|hanedanı|ordusu|dünyası|istanbul|konstantinopolis)")

_LEAD_NOT_TECH = re.compile(r"(video oyun|bilgisayar oyun|konsol oyun|oyunudur|oyunu\)|filmdir|dizisidir|albümü)")
REQUIRE_SPECS = {
    "bilim-ve-doga": (_rx("fizik", "kimya", "biyolo", "astronom", "gezegen", "evrim", "ekolo", "ekosistem", "jeolo",
                          "meteoroloji", "iklim", "element", "molekül", "atom", "hücre", "bitki", "hayvan", "canlı",
                          "yıldız", "galaksi", "uydu", "deprem", "volkan", "atmosfer", "kütle", "organizma", "enerji",
                          "doğa", "bilim"), 12, 450, None, None),
    "cografya-ve-yerler": (_rx("şehir", "nehir", "ırmak", "boğaz", "yarımada", "ilçe", "nüfus", "iklim", "kıyı",
                               "coğraf", "yüzölçüm", "rakım", "başkent", "belediye", "harita", "milli park", "vadi",
                               "deniz$", "ülke", "köy", "kent", "dağ$", "göl$", "ada$", "ova$"), 12, 450,
                               _rx("şehir", "nehir", "ırmak", "boğaz", "yarımada", "ilçe", "göl$", "dağ$", "ada$", "ova$",
                                   "vadi", "kıyı", "ülke", "başkent", "coğraf", "köy", "kent", "milli park", "bölgesi",
                                   "denizi$", "denizi", "il$", "adası", "dağı", "gölü", "nehri", "yarımadası"), None),
    "din-ve-inanc": (_rx("dinî", "dini", "dinler", "dinsel", "inanç", "tanrı", "kutsal", "ibadet", "mezhep", "peygamber",
                         "ritüel", "tapınak", "kilise", "cami", "mitoloji", "tasavvuf", "ruhban", "rahip", "kurban",
                         "vahiy", "hristiyan", "islam", "yahudi", "budi", "hindu", "şaman", "cennet", "azize", "mabet",
                         "ahit", "mistik"), 10, 450, None, None),
    "felsefe-ve-dusunce": (_rx("felsef", "filozof", "düşünür", "etik$", "epistemoloji", "metafizik", "varoluş", "ontolo",
                               "ahlak", "rasyonal", "empiriz", "ampiriz", "stoa", "mantık", "ütopya", "estetik",
                               "idealiz", "materyaliz", "bilinç", "hakikat", "düşünce"), 10, 450,
                           _rx("felsef", "filozof", "düşünür", "etik$", "etiğ", "epistemoloji", "metafizik", "varoluş",
                               "ontolo", "ahlak", "rasyonal", "empiriz", "ampiriz", "stoa", "mantık", "ütopya",
                               "idealiz", "materyaliz", "düşünce", "akım"), None),
    "insan-ve-toplum": (_rx("sosyolo", "antropolo", "toplum", "kültür", "göçmen", "kentleş", "aile", "eğitim",
                            "ekonomi", "hukuk", "demografi", "psikolo", "davranış", "sosyal", "gelenek", "dil bilim",
                            "nüfus", "sınıf$"), 12, 450, None, None),
    "kultur-ve-sanat": (_rx("sanat", "ressam", "resim", "heykel", "sinema", "film", "edebiyat", "roman", "şiir", "müzik",
                            "besteci", "mimari", "mimar", "tiyatro", "opera", "fotoğraf", "festival", "eser", "kültür",
                            "tasarım", "sergi", "galeri", "yönetmen", "oyuncu", "yazar", "şair"), 12, 450, None, None,
                        re.compile(r"(güreşçi|futbolcu|basketbolcu|voleybolcu|siyasetçi|politikacı|profesyonel güreş)")),
    "matematik-ve-mantik": (_rx("matematik", "teorem", "ispat", "geometri", "cebir", "olasılık", "sayı", "küme",
                                "mantık", "istatistik", "analiz", "fonksiyon", "denklem", "algoritma", "topoloji",
                                "sonsuz", "kombinatorik", "aksiyom", "önerme", "hesaplama", "formül", "matris",
                                "vektör"), 12, 450, None, None),
    "saglik-ve-tip": (_rx("hastalık", "tedavi", "tıp", "tıbbi", "hasta", "semptom", "belirti", "aşı", "bağışıklık",
                          "enfeksiyon", "virüs", "bakteri", "ilaç", "cerrah", "doktor", "hekim", "vitamin", "beslenme",
                          "organ", "anatomi", "sağlık", "tanı$", "klinik", "kanser", "salgın", "psikiyat", "ameliyat"),
                      12, 450, None, None),
    "spor-ve-oyunlar": (_rx("spor", "futbol", "basketbol", "oyun", "maç", "takım", "turnuva", "şampiyon", "lig$",
                            "olimpiyat", "antrenör", "satranç", "kupa", "skor", "hakem", "atlet", "yarış", "müsabaka"),
                        12, 450, None, None),
    "tarih-ve-olaylar": (_rx("savaş", "antlaşma", "devrim", "imparatorluk", "krallık", "isyan", "dönem", "tarih", "sultan",
                             "hanedan", "cumhuriyet", "işgal", "medeniyet", "padişah", "ordu", "askeri", "siyasi",
                             "sefer", "kuşatma", "fetih", "yüzyıl", "mö$", "ms$"), 12, 450, None, None),
    "teknoloji-ve-uygulamali-bilimler": (_rx("teknoloji", "mühendis", "bilgisayar", "enerji", "makine", "sistem",
                                             "yazılım", "donanım", "cihaz", "elektrik", "elektronik", "otomobil", "uçak",
                                             "havacılık", "uzay", "robot", "internet", "yarı iletken", "malzeme",
                                             "üretim", "icat", "patent", "motor", "telekomünikasyon", "santral"),
                                         12, 450, None, None),
    "yasam-ve-biyografi": (_BIO_WORDS, 8, 400, _BIO_LEAD, _BIO_REJECT),
    "biografiler": (_BIO_WORDS, 8, 400, _BIO_LEAD, _BIO_REJECT),
    "teknoloji-rehberi": (_rx("teknoloji", "dijital", "akıllı", "telefon", "cihaz", "bulut", "nesnelerin interneti", "5g",
                              "elektrikli", "sanal gerçeklik", "artırılmış", "blok zincir", "kuantum", "giyilebilir",
                              "şirket", "uygulama", "platform", "yazılım", "donanım", "internet", "bilgisayar"),
                          12, 450, _rx("teknoloji", "dijital", "akıllı", "telefon", "cihaz", "bulut", "internet", "5g",
                                       "elektrikli", "sanal gerçeklik", "artırılmış", "blok zincir", "kuantum",
                                       "giyilebilir", "bilgisayar", "yazılım", "donanım"), None, _LEAD_NOT_TECH),
    "yapay-zeka": (_rx("yapay zek", "makine öğren", "derin öğren", "sinir ağ", "dil model", "algoritma", "veri", "model",
                       "öğrenme", "bilgisayarla görme", "doğal dil", "chatgpt", "gpt", "robot", "otomasyon", "tahmin",
                       "sınıflandır", "nöron", "openai"),
                   12, 450, _rx("yapay zek", "makine öğren", "derin öğren", "sinir ağ", "dil model", "doğal dil",
                                "bilgisayarla görme", "öğrenme", "chatgpt", "gpt", "yapay sinir"), None, _LEAD_NOT_TECH),
    "sosyal-medya": (_rx("sosyal medya", "sosyal ağ", "instagram", "tiktok", "youtube", "facebook", "twitter", "telegram",
                         "whatsapp", "linkedin", "reddit", "discord", "snapchat", "kullanıcı", "paylaşım", "platform",
                         "içerik üretici", "influencer", "takipçi", "abone", "hesap", "mesajlaş", "video"),
                     12, 450, _rx("sosyal medya", "sosyal ağ", "instagram", "tiktok", "youtube", "facebook", "twitter",
                                  "telegram", "whatsapp", "linkedin", "reddit", "discord", "snapchat", "x$",
                                  "içerik üretici", "influencer", "mesajlaşma", "platform"), None),
    "siber-guvenlik": (_rx("güvenlik", "siber", "saldırı", "şifre", "kötü amaçlı", "virüs", "fidye", "kimlik avı",
                           "zafiyet", "hacker", "korsan", "veri ihlali", "sızma", "botnet", "kimlik doğrulama",
                           "kriptograf", "vpn", "antivirüs", "parola", "bilgisayar ağ"),
                       12, 450, _rx("güvenlik", "siber", "saldırı", "şifrele", "kriptograf", "kötü amaçlı", "botnet",
                                    "virüs", "kimlik doğrulama", "kimlik avı", "vpn", "hacker", "korsan", "e-posta"),
                       None),
    "yazilim-ve-programlama": (_rx("yazılım", "programla", "kod$", "algoritma", "derleyici", "açık kaynak",
                                   "işletim sistemi", "veri tabanı", "python", "javascript", "linux", "api$", "sürüm",
                                   "geliştirici", "fonksiyon", "değişken", "kütüphane", "framework", "hata ayıkla"),
                              12, 450, _rx("yazılım", "programla", "kod$", "derleyici", "işletim sistemi", "veri tabanı",
                                           "linux", "python", "javascript", "açık kaynak", "dosya sistemi", "protokol",
                                           "dil$"), None),
    "donanim-ve-mobil": (_rx("donanım", "işlemci", "bellek", "mikroişlemci", "anakart", "ekran", "mobil", "telefon",
                             "tablet", "pil$", "batarya", "depolama", "disk", "çip$", "devre", "bilgisayar", "kablosuz",
                             "android", "ios$", "akıllı saat", "bayt", "mimari"),
                         12, 450, _rx("donanım", "işlemci", "bellek", "anakart", "ekran", "telefon", "tablet", "pil$",
                                      "depolama", "disk", "çip$", "bilgisayar", "cihaz", "bayt", "mimari", "android",
                                      "ios$"), None),
    "internet-ve-web": (_rx("internet", "web", "tarayıcı", "arama motoru", "e-ticaret", "bulut", "alan adı", "site$",
                            "e-posta", "protokol", "sunucu", "bağlantı", "dns$", "http", "çevrimiçi", "çevrim içi",
                            "bant genişliği", "hizmet", "dijital"),
                        12, 450, _rx("internet", "web", "tarayıcı", "arama motoru", "e-ticaret", "bulut", "alan adı",
                                     "e-posta", "protokol", "çevrimiçi", "çevrim içi", "akış hizmet", "dijital",
                                     "sunucu", "vpn", "ipv"), None),
}


# Avcılık: yalnızca av sporları, balık avı, av tüfekleri, av tarihi, Türkiye'de av, av ekipmanı. Başlıkta avcılık sözcüğü,
# girişte (ilk 450 karakter) kesin avcılık ifadeleri bulunmalı; halk/film/oyun/böcek gibi maddeler reddedilir.
_AV_TITLE = re.compile(r"\b(?:av|avı|avcı\w*|avlan\w*|tüfek\w*|olta\w*|balık avı\w*|balıkçılık\w*|balıkçı|tuzak\w*|"
                       r"doğancılık|atış\w*|tabanca\w*|trap|skeet|keklik\w*|ruhsat\w*|silah\w*)")
_AV_LEAD = _rx("avcılık", "av tüfe", "balık avı", "olta", "avlanma", "av sezon", "av spor", "av malzeme", "av ekipman",
               "av köpe", "doğancılık", "balıkçılık", "av belge", "av ruhsat", "avlanır", "avlanılan", "avlanan",
               "avlanıl", "av$")
_AV_NOT = re.compile(r"(film|dizi|oyun|roman|albüm|halkı|halkları|kabile|uygarlık|devrim|böcek|örümcek|familya|cinsi)")

for _c in CATEGORIES:   # Avcılık kendi süzgecini taşır; "Tarihte Bugün" günün olayına bağlı olduğundan süzülmez
    if not _c.get("require") and _c["slug"] in REQUIRE_SPECS:
        _c["require"] = REQUIRE_SPECS[_c["slug"]]
    if _c["slug"] == "avcilik":
        _c["require"] = (AVCILIK_ILGI, 12, 450, _AV_LEAD, None, _AV_NOT, _AV_TITLE)


# ---------------------------------------------------------------------------
# Haber akışı (src/news.py): BirGün RSS -> özgün haber makalesi -> kategori bazlı rss.xml
# Vikipedi akışından bağımsızdır; yalnızca /makale/{gundem,spor,teknoloji}/rss.xml dosyalarını yazar.
# ---------------------------------------------------------------------------
NEWS_SOURCES = ["https://www.birgun.net/rss/home"]   # tüm haberler tek akıştan; /rss yalnızca HTML dizin sayfasıdır
NEWS_SOURCE_NAME = "BirGün"
NEWS_SITE_TITLE = "Haber Masası"
NEWS_COPYRIGHT = ("Haberler, kamuya açık kaynaklardaki bilgiler esas alınarak özgün biçimde yeniden yazılmıştır; "
                  "her haberde kaynak belirtilir.")
NEWS_FEED_MAX = 50           # her akışta en güncel 50 haber; yenisi gelince en eski çıkar
NEWS_TTL_MINUTES = 30
NEWS_MAX_AGE_HOURS = 48      # bundan eski kaynak haberler işlenmez
NEWS_MAX_LLM_CALLS = 80      # tek çalışmadaki toplam model isteği (uzun haberler bölümlere ayrılır, her bölüm bir istektir)
NEWS_DEADLINE_SECONDS = 28 * 60
NEWS_WORKERS = 3
NEWS_LLM_TRIES = 3
NEWS_CANDIDATE_FACTOR = 4    # bir yer için en çok per_run x 4 aday denenir (kaynak metni yetersiz olanlar elenir)
NEWS_MIN_SOURCE_CHARS = 600  # bundan az kaynak bilgi varsa haber uydurulmaz, atlanır
NEWS_SOURCE_CHARS = 10 ** 9  # kaynak metin kırpılmaz: haberin tamamı alınır
NEWS_MIN_WORDS, NEWS_MAX_WORDS = 380, 10 ** 9   # üst sınır yok: haber ne kadar uzunsa yazı da o kadar uzun olur
NEWS_SINGLE_CALL_WORDS = 900  # bundan uzun kaynak bölümlere ayrılıp sırayla yazılır, sonunda tek makale olarak birleştirilir
NEWS_CHUNK_WORDS = 650        # bir bölümün kaynak sözcük sayısı
NEWS_COVER_RATIO = 0.75      # yazı, kaynak metnin en az bu oranı kadar uzun olmalı (haber özetlenmez)
NEWS_FETCH_TIMEOUT = 25
NEWS_IMAGE_CREDIT = True   # görselin altına "Görsel: BirGün" yazısı eklenir; False yaparsanız hiçbir kredi satırı kalmaz
NEWS_LOCAL_MAX_WORDS = 10 ** 9   # sınır yok: yapay zekâsız modda kaynak haberin tamamı alınır (küçültmek için örn. 110 yazın)
NEWS_OLLAMA_MAX_CALLS = 200   # yerel Ollama ile başlık üretiminde çalışma başına en çok istek
NEWS_AI_GIVE_UP = 8          # yapay zekâ üst üste bu kadar haberde kabul edilmezse çalışma boyunca yerel derlemeye geçilir
NEWS_LOCAL_STRICT = False    # True: yalnızca kusursuz (50-60 karakter, odak kelime başta) başlık kurulabilen haberler yazılır
NEWS_LOCAL_MIN_WORDS = 25    # bundan az kaynak bilgisi varsa yerel haber yazılmaz
NEWS_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
NEWS_UA_ALT = "Mozilla/5.0 (compatible; HaberMasasi/1.0; +https://github.com/%s)" % (os.environ.get("GITHUB_REPOSITORY") or "local")   # 403'te ikinci deneme


def _news_cat(name, slug, desc, per_run):
    return {"name": name, "slug": slug, "desc": desc, "per_run": per_run, "feed_max": NEWS_FEED_MAX,
            "channel_title": f"{name} Haberleri | {NEWS_SITE_TITLE}", "copyright": NEWS_COPYRIGHT,
            "generator": "haber-masasi-rss", "ttl": NEWS_TTL_MINUTES}


NEWS_CATEGORIES = [
    _news_cat("Gündem", "gundem", "Türkiye ve dünyadan güncel gelişmeler, siyaset, ekonomi ve toplum haberleri.", 4),
    _news_cat("Spor", "spor", "Futbol başta olmak üzere spor dünyasından son dakika gelişmeleri ve maç haberleri.", 2),
    _news_cat("Teknoloji", "teknoloji", "Teknoloji, bilim ve dijital dünyadan güncel haberler.", 2),
]

# Anahtar tanımlı değilse haber sistemi bu ücretsiz, anahtarsız OpenAI uyumlu uç noktayı kullanır (yalnızca haberler için).
NEWS_FREE_URL = os.environ.get("NEWS_FREE_URL", "").strip() or "https://text.pollinations.ai/openai"
NEWS_FREE_MODEL = os.environ.get("NEWS_FREE_MODEL", "").strip() or "openai"
NEWS_FREE_INTERVAL = 16.0    # anonim kullanımda istek aralığı (sn)

# ---------------------------------------------------------------- Rüya tabirleri (günde 3 kez)
RUYA_SITE = "https://www.diyadinnet.com"
RUYA_LIST_URL = RUYA_SITE + "/Ruya-Tabirleri"
RUYA_FEED_MAX = 100          # akışta en çok 100 tabir: yeniler üstte, eskiler altta; yenisi gelince en alttaki çıkar
RUYA_PER_RUN = 10            # her çalışmada eklenen tabir sayısı (günde 3 çalışma = 30 tabir); ilk kurulumda akış 100'e tamamlanır
RUYA_MAX_PAGES_PER_RUN = 12  # bir çalışmada en çok bu kadar liste sayfası okunur (sayfa başına ~30 tabir)
RUYA_FETCH_DELAY = 0.7       # sayfalar arası bekleme (sn): siteyi yormamak için
RUYA_TTL_MINUTES = 480       # 8 saat
RUYA_STATE_FILE = os.environ.get("RUYA_STATE_FILE", "").strip() or "data/ruya-durum.txt"   # yayınlanan tabirlerin kaydı
RUYA_CATEGORY = {
    "name": "Rüya Tabirleri", "slug": "ruyatabirleri", "feed_max": RUYA_FEED_MAX, "ttl": RUYA_TTL_MINUTES,
    "desc": "Rüyada görülen kişi, nesne, hayvan ve olayların İslami ve geleneksel kaynaklara göre tabirleri ve anlamları.",
    "channel_title": f"Rüya Tabirleri | {NEWS_SITE_TITLE}", "generator": "ruya-tabirleri-rss",
    "copyright": "Rüya tabirleri Diyadinnet Rüya Tabirleri sayfasındaki içeriklerden derlenmiştir.",
}

# ---------------------------------------------------------------- Hikayeler (günde 2 kez 3 hikaye)
HIKAYE_FEED_MAX = 50          # akışta en çok 50 hikaye; yenisi üste eklenir, en alttaki silinir
HIKAYE_PER_RUN = 3            # her çalışmada eklenen hikaye (akış 50'ye dolana kadar eksik kadar eklenir)
HIKAYE_MIN_WORDS = 2500       # alt sınır; üst sınır yoktur
HIKAYE_SEARCH_PAGES = 10      # her arama sorgusunda en çok taranacak sonuç sayfası (sayfa başına 50 madde)
HIKAYE_FETCH_DELAY = 0.5      # Vikipedi istekleri arası bekleme (sn)
HIKAYE_DEADLINE_SECONDS = 30 * 60
HIKAYE_TTL_MINUTES = 720
HIKAYE_STATE_FILE = os.environ.get("HIKAYE_STATE_FILE", "").strip() or "data/hikaye-durum.txt"
HIKAYE_CATEGORY = {
    "name": "Hikayeler", "slug": "hikayeler", "feed_max": HIKAYE_FEED_MAX, "ttl": HIKAYE_TTL_MINUTES,
    "desc": "Eski Türk savaşları, kahramanlık öyküleri, Osmanlı, Selçuklu ve Anadolu tarihi, efsaneler ve uzun hikayeler.",
}
