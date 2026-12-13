# Wikipedia Premium RSS

Türkçe Vikipedi'den yararlanarak 21 kategoride (13 genel + 7 teknoloji + Tarihte Bugün) Vikipedi metninden Türkçe makale derleyen ve her kategori için ayrı RSS 2.0 akışı yayınlayan, 12 saatte bir çalışan sistem. Hiçbir makale arşivi, veritabanı ya da `data/` klasörü yoktur; çıktı yalnızca GitHub Pages'e dağıtılan `rss.xml` dosyalarıdır.

## Kurulum
1. **Settings → Pages → Source: GitHub Actions** seçin.
2. Yapay zekâ ya da API anahtarı **gerekmez**: makaleler Vikipedi metninden yerel olarak derlenir.
3. Özel alan adı kullanıyorsanız `SITE_URL` adlı bir *Variable* tanımlayın (örn. `https://ornek.com`). Tanımlı değilse adres `https://<kullanıcı>.github.io/<depo>` olarak türetilir.
4. **Actions → RSS Yayını → Run workflow** ile ilk üretimi başlatın.

Akış adresleri: `<SITE_URL>/makale/<kategori-slug>/rss.xml`

## Yapı
- `src/config.py` – 21 kategori ve sabit ayarlar
- `src/wiki.py` – Vikipedi'den konu ve kaynak metin okuma
- `src/offline.py` – yapay zekâsız makale derleyici (Vikipedi bölümlerinden giriş + H2/H3 yapısı)
- `src/llm.py` – isteğe bağlı LLM istemcisi (yalnızca `GEMINI_API_KEY`/`GROQ_API_KEY`/`OPENROUTER_API_KEY` tanımlıysa kullanılır; varsayılan akışta kullanılmaz)
- `src/article.py` – istem, ayrıştırma, doğrulama (Türkçe, kopya, yıl/özel ad denetimi, SEO)
- `src/feed.py` – RSS 2.0 üretimi/okuma/doğrulama
- `src/pipeline.py` – akışın yönetimi
- `tests/` – çevrimdışı testler

Model adları ortam değişkenleriyle değiştirilebilir: `GEMINI_MODEL`, `GROQ_MODEL`, `OPENROUTER_MODEL`.

## Teknoloji kategorileri
`teknoloji`, `yapay-zeka`, `sosyal-medya`, `siber-guvenlik`, `yazilim-ve-programlama`, `donanim-ve-mobil`, `internet-ve-web`
(`/makale/<slug>/rss.xml`). Her çalışmada kategori başına 2 makale üretilir, akışta en çok 10 öğe tutulur
(`feed_max`), 36 saatten eski öğeler yeni makale varsa akıştan çıkar.

## Tarihte Bugün
`/makale/tarihte-bugun/rss.xml`: her çalışmada bugünün tarihindeki olaylardan 3 makale üretilir, akışta en çok 10 öğe
bulunur ve 24 saatten eski öğeler çıkar (akış her gün yenilenir). Bugünün olayına uygun madde bulunamazsa konu
uydurulmaz, o tur atlanır.

## Yoast SEO kuralları (tüm 21 kategori)
- Başlık 50-60 karakter (`SEO_TITLE_MIN/MAX`, hedef 55), odak anahtar kelime başta. Yerel modda başlık makalenin gerçek
  bölüm adlarından kurulur; 50-60 aralığına getirilemezse konu elenir ve başka konu denenir. Yapay zekâ modunda aynı
  kural istemde ve doğrulayıcıda uygulanır.
- Meta açıklama 120-155 karakter (`META_MIN/MAX`), odak anahtar kelimeyi içerir.
- Görsel alt metni konu adını içerir; görseller ortalanmış ve en çok 1920 px genişliktedir.
- Makale içinde bağlantı yoktur. CC BY-SA gereği kaynak/lisans notu yalnızca metin olarak eklenir
  (`ATTRIBUTION`, `ATTRIBUTION_LINK=False`). Bağlantılı kaynak notu isterseniz `ATTRIBUTION_LINK = True` yapın.

## Bilinen sınırlar
- Yerel mod Vikipedi bölümlerini derler, yeniden yazmaz. Özgün yeniden yazım için `GEMINI_API_KEY`, `GROQ_API_KEY`
  veya `OPENROUTER_API_KEY` tanımlayın; bu modda uzunluk, modelin token sınırıyla (yaklaşık 1200-1400 sözcük) sınırlıdır.
- Video gömme (iframe) yoktur: Vikipedi'den doğrulanmış video kaynağı alınamaz.

## Haber akışı (BirGün → özgün haber)
`/makale/gundem/rss.xml`, `/makale/spor/rss.xml`, `/makale/teknoloji/rss.xml` — her biri en güncel 50 haberi tutar; yeni haber
gelince en eski kayıt çıkar. `.github/workflows/haber.yml` yarım saatte bir `python3 -m src.news` çalıştırır (Vikipedi akışından
bağımsız, ayrı bir iş). Ek dosya/klasör oluşmaz; önceki durum depodaki `rss.xml` dosyalarından okunur.

- **Kaynaklar:** `config.NEWS_SOURCES` (`https://www.birgun.net/rss/home`, tüm haberler tek akıştan). `/rss` bir dizin
  sayfasıysa içindeki `/rss...` bağlantıları otomatik bulunur.
- **Kategori:** RSS kategorisi ve URL yoluna bakılır, yoksa başlıktaki anahtar sözcüklere; eşleşmeyen haber Gündem'e gider.
  Köşe yazıları ve galeriler atlanır.
- **Yazım:** haber metni yapay zekâ ile yazılır. `GEMINI_API_KEY`, `GROQ_API_KEY` veya `OPENROUTER_API_KEY` (depo gizli anahtarı)
  tanımlıysa o kullanılır. Hiçbiri yoksa anahtarsız ücretsiz uç nokta (`NEWS_FREE_URL`, varsayılan Pollinations) devreye girer;
  bu servis daha yavaş ve daha az kararlıdır, doğrulamadan geçmeyen haber yayınlanmaz. Kaynak metin hiçbir durumda kopyalanmaz.
- **Doğrulama:** başlık 50-60 karakter ve `? ! ; : ' " ` işaretsiz; meta 120-155; odak anahtar kelime başlık, giriş, ara başlık ve
  açıklamada; sayı/yıl/özel ad kaynakta olmalı; kalıp ifade, tekrar, kopya ve uzun cümle denetimi. Geçmezse model geri bildirimle
  yeniden dener, olmazsa haber atlanır.
- **Tam içerik, sınır yok:** haber sayfasının metni kırpılmadan alınır. Kısa haber (≤900 sözcük) tek istekte, daha uzunu
  ~650 sözcüklük bölümlere ayrılıp sırayla yazılır (1. bölüm başlık/açıklama/anahtar kelimeyi de üretir), sonra tek makale olarak
  birleştirilip kaynağın tamamına karşı doğrulanır. Yazı en az kaynağın %75'i kadar uzun olmalı, kaynaktaki sayıların ve özel
  adların çoğu aktarılmalıdır; üst sınır yoktur. Metin birebir kopyalanmaz, kendi cümlelerle yeniden yazılır.
- **Görsel/video:** haber sayfasındaki `og:image` ortalanmış, tam genişlikte eklenir; yalnızca YouTube/Vimeo videosu iframe ile eklenir.
- **Adres değişikliği:** `/makale/teknoloji/` artık haber akışıdır. Vikipedi tabanlı eski "Teknoloji" kategorisi
  `/makale/teknoloji-rehberi/` adresine taşındı.

## Yerel yapay zekâ (Ollama) ile başlık

`haber.yml`, GitHub çalıştırıcısına Ollama kurar (anahtar ve kota gerekmez; model önbelleğe alınır). Model yalnızca **başlığı** üretir,
haber metni kaynaktan olduğu gibi alınır. Başlık 50-60 karakter, yalnızca harf-rakam-boşluk olmak zorundadır; metinde geçmeyen özel ad
veya sayı içeren başlık reddedilir (uydurma yok). Model yoksa ya da başlık geçersizse kural tabanlı başlığa düşülür.

- Repo değişkenleri: `NEWS_OLLAMA=off` (Ollama'yı kapatır), `OLLAMA_MODEL` (varsayılan `llama3.2:3b`), `NEWS_AI=1` (Ollama varken bulut servisleri de önce dener).
- Ollama varken bulut servisler (Gemini/Groq/OpenRouter) varsayılan olarak kapalıdır.

## Rüya tabirleri (günde 3 kez) — `/makale/ruyatabirleri/rss.xml`

`ruya.yml` her gün 3 kez çalışır (05:17, 13:17, 21:17 Türkiye saati). Diyadinnet'in rüya listesini (`/Ruya-Tabirleri` ve arşiv sayfaları)
okur, her tabirin sayfasından başlığı, görseli ve metni alıp akışı kurar.

- Akışta **100** tabir bulunur; yeniler üstte, eskiler altta. Her çalışmada `RUYA_PER_RUN` (10) yeni tabir üste eklenir, en alttakiler çıkar.
  İlk çalıştırmada akış 100'e tamamlanır.
- **Sitedeki tüm tabirler** sırayla dolaşılır: ana liste her seferinde (yeni tabirler hemen yakalanır), arşiv sayfaları ise kaldığı
  yerden (imleç). Yayınlanan her tabir `data/ruya-durum.txt` dosyasına yazılır; arşiv bitince döngü baştan başlar. Bu dosyayı silmeyin.
- Başlık 50-60 karakterdir ve yalnızca harf, rakam, boşluk içerir (nokta, virgül, ünlem, soru, iki nokta, tire, artı, alt çizgi, diyez, yıldız, tırnak yok).
  Başlık `Rüyada ... Görmek` + sabit bir anlatım kalıbından kurulur; hiçbir bilgi uydurulmaz. Sığmayan tabir atlanır.
- Makalede büyük ve ortalı görsel, başlıklar ve paragraflar vardır; bağlantı, URL, reklam, paylaşım ve yorum alanı yoktur.
- `pubDate` yayınlandığı andır (en yeni üstte); arşivden gelen eski tabirler de okuyucu için yeni görünür.
- Ayarlar: `src/config.py` içinde `RUYA_*` değerleri. Elle çalıştırmak için Actions > Rüya Tabirleri RSS > Run workflow.

## Temiz makale ve Blogger uyumu

- `src/sanitize.py`: haber ve rüya makalelerinden `Editör : ...`, `Yayınlanma : ...`, tarih-saat, `18 dakika okuma süresi`, `Güncelleme`,
  `Fotoğraf :`, `Paylaş` gibi künye ve paylaşım satırlarını ayıklar. Gerçek haber cümleleri korunur.
- Görsel, Blogger editörünün kendi kalıbıyla (`div.separator` + ortalı `img`, büyük boy) üretilir; metin yalnızca `p` ve `h2` etiketlerinden oluşur.
- `NEWS_IMAGE_CREDIT = False` (config.py) yapılırsa haberlerde "Görsel: BirGün" satırı da kalkar.

