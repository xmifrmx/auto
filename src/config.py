"""Sabit ayarlar ve 13 kategorinin tanımı. Başka kategori eklenmez."""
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
ATTRIBUTION = False         # makale sonuna Vikipedi kaynak notu eklenir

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


def _cat(name, desc, seeds, style, person=False, per_run=1, feed_max=3):
    return {"name": name, "slug": slugify(name), "desc": desc, "seeds": seeds, "style": style,
            "person": person, "per_run": per_run, "feed_max": feed_max}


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
         per_run=2, feed_max=4),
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
]
