# Wikipedia Premium RSS – Ultra Quality Article Engine

Vikipedi (Türkçe) maddelerini araştırıp, bağımsız akademik/kurumsal kaynaklarla karşılaştırarak **özgün, profesyonel Türkçe makalelere** dönüştüren ve bunları **kategori bazlı, tam içerikli RSS 2.0 dosyaları** olarak GitHub Pages üzerinden yayınlayan otomasyon sistemidir. Çıktıları Blogger'a aktarılabilecek temiz HTML içerir.

> **Bu proje bir web sitesi ya da blog değildir.** Yalnızca RSS üretim ve yayın altyapısıdır. `index.html`, `sitemap.xml` veya RSS dışı hiçbir sayfa üretilmez; üretilirse çalışma hata verir.

---

## İçindekiler
1. [Nasıl çalışır](#nasıl-çalışır)
   · [Ücretsiz sağlayıcılar](#ücretsiz--alternatif-yapay-zekâ-sağlayıcıları) · [AI'sız mod](#aisiz-derleme-mod) · [Sorun giderme](#sorun-giderme)
2. [Kurulum (adım adım)](#kurulum-adım-adım)
3. [GitHub Secrets ve Variables](#github-secrets-ve-variables)
4. [GitHub Pages'i etkinleştirme](#github-pagesi-etkinleştirme)
5. [Otomatik çalışma ve manuel çalıştırma](#otomatik-çalışma-ve-manuel-çalıştırma)
6. [Kategori RSS adresleri](#kategori-rss-adresleri)
7. [Ayarlar](#ayarlar)
8. [Kalite denetimi](#kalite-denetimi)
9. [Lisans ve atıf](#lisans-ve-atıf)
10. [Güvenlik ve kararlılık](#güvenlik-ve-kararlılık)
11. [Yerelde çalıştırma ve testler](#yerelde-çalıştırma-ve-testler)
12. [Test durumu: neyin doğrulandığı, neyin doğrulanmadığı](#test-durumu-neyin-doğrulandığı-neyin-doğrulanmadığı)
13. [Bilinen sınırlar](#bilinen-sınırlar)
14. [Dosya yapısı](#dosya-yapısı)

---

## Nasıl çalışır

Her aday konu şu sırayla işlenir; **herhangi bir aşamada başarısız olan konu yayınlanmaz** ve nedeniyle birlikte `data/failed_jobs.json` dosyasına yazılır.

1. **Konu keşfi** (`topic_discovery.py`): kategorinin arama sorguları ve seed kategorilerinden aday havuzu kurulur; anlam ayrımı, yönlendirme, liste, çok kısa maddeler ve daha önce yayımlananlar elenir.
2. **Sayfa toplama** (`wikipedia_api.py`): MediaWiki API ile tam metin (bölüm başlıklarıyla), kategoriler, görseller, kaynakça bağlantıları, revizyon kimliği, güncelleme/oluşturulma tarihi alınır. Uzun sayfalarda `continue` belirteçleri sonuna kadar izlenir.
3. **Çözümleme** (`content_analyzer.py`): bölümler, yıllar, özel isim adayları, kaynakça alan adları ve modele verilecek kaynak dosyası çıkarılır.
4. **Tekrar ön kontrolü** (`duplicate_checker.py`): sayfa kimliği, kaynak URL'si ve normalleştirilmiş konu adı **tüm kategorilerde** denetlenir (yapay zekâ maliyeti oluşmadan önce).
5. **Bağımsız kaynak doğrulama** (`source_verifier.py`): OpenAlex, Crossref (hakemli yayınlar), The Met (müze), NASA, Library of Congress ve Wikidata (tarih çapraz kontrolü) sorgulanır. Yeterli sayıda alakalı bağımsız kaynak yoksa **makale üretilmez**.
6. **Görsel ve lisans** (`image_engine.py`, `license_manager.py`): Wikimedia Commons'tan lisansı doğrulanmış, yüksek çözünürlüklü, erişilebilir görsel seçilir. Bulunamazsa makale üretilmez.
7. **Makale üretimi** (`article_engine.py`): yapay zekâ **ham HTML değil, yapılandırılmış JSON** döndürür; yalnızca verilen kaynaklardaki bilgileri kullanması, kopyalamaması ve çelişkileri temkinle yazması istenir.
8. **SEO ve HTML** (`seo_engine.py`, `html_builder.py`): SEO alanları sınırlara oturtulur, Blogger uyumlu HTML kod tarafından üretilir (etiketler her zaman doğru kapanır, metin kaçırılır).
9. **Kalite denetimi** (`quality_control.py`): 18 başlıkta 100 puan + ikinci, bağımsız bir yapay zekâ çağrısı olan **denetçi**. Kritik hata varsa puan ne olursa olsun yayınlanmaz. Sorun varsa en fazla 2 revizyon turu yapılır.
10. **Kayıt ve yayın** (`storage.py`, `rss_generator.py`, `publisher.py`): yalnızca tüm denetimleri geçen makale kaydedilir; RSS dosyaları **kayıtlardan** kurulur, XML ve RSS doğrulaması geçilirse **atomik** olarak yazılır. Yapay zekâ çıktısı hiçbir zaman doğrudan RSS'e yazılmaz.

## Kurulum (adım adım)

1. Bu klasörün içeriğini yeni bir GitHub deposuna yükleyin (depo **public** olmalı ya da hesabınız özel depolarda Pages'i desteklemeli).
2. Bir yapay zekâ sağlayıcısından API anahtarı alın (OpenAI uyumlu bir servis ya da Anthropic).
3. Aşağıdaki [Secrets ve Variables](#github-secrets-ve-variables) adımlarını uygulayın.
4. [GitHub Pages'i](#github-pagesi-etkinleştirme) etkinleştirin.
5. **Actions** sekmesinde *Wikipedia Premium RSS* iş akışını seçip **Run workflow** ile ilk çalıştırmayı elle başlatın ve günlüğü izleyin.
6. İlk makale yayımlandığında ilgili kategori RSS adresi çalışmaya başlar.

> Önerilen: önce `--check-categories` komutunu yerelde çalıştırın (aşağıya bakın). Kategori tanımlarındaki Vikipedi kategori adları ağ erişimi olmayan ortamda doğrulanamadığı için sınanmamıştır.

## GitHub Secrets ve Variables

**Settings → Secrets and variables → Actions**

**Secret (zorunlu)**

| Ad | Açıklama |
|---|---|
| `AI_API_KEY` | Yapay zekâ sağlayıcısının API anahtarı. **Kaynak koda, ayar dosyasına veya loglara yazılmaz.** Tanımlı değilse sistem hata verir ve sahte içerik üretmez. |

**Variables (isteğe bağlı; boşsa `config/settings.json` değerleri geçerlidir)**

| Ad | Varsayılan | Açıklama |
|---|---|---|
| `AI_PROVIDER` | `openai` | `openai` (OpenAI uyumlu **her** servis) veya `anthropic` |
| `AI_BASE_URL` | `https://api.openai.com/v1` | Sağlayıcı adresi (Groq, OpenRouter, DeepSeek, Mistral, yerel sunucu vb. için değiştirin) |
| `AI_MODEL` | `gpt-4o` | Yazar model. **Kendi sağlayıcınızdaki geçerli model adını yazın.** |
| `AI_REVIEW_MODEL` | (aynı model) | Bağımsız denetçi için farklı bir model (önerilir) |
| `AI_TEMPERATURE` | `0.6` | Yazım sıcaklığı |
| `AI_MAX_TOKENS` | `8192` | Çıktı token sınırı (kesilen yanıt hata sayılır; 2.000+ kelimelik makaleler için artırın) |
| `DAILY_LIMIT` | `40` | Günlük en fazla yeni makale (kategori kotası açıkken en az `kategori sayısı × PER_CATEGORY_DAILY` olur; `0` = üretimi kapatır) |
| `PER_CATEGORY_DAILY` | `2` | Her kategoriden günde üretilecek makale; bugün en az üretilen kategori önce işlenir (`0` = kota yok) |
| `ARTICLES_PER_RUN` | `1` | Çalışma başına yeni makale (6 saatte bir × 1 = günde 4) |
| `FEED_ITEMS` | `50` | Her RSS'te tutulan en yeni makale sayısı |
| `MIN_QUALITY_SCORE` | `90` | Minimum yayın puanı |
| `MIN_INDEPENDENT_SOURCES` | `2` | Gerekli bağımsız kaynak sayısı |
| `WIKI_CONTACT` | depo adresi | Wikimedia API'sine gönderilen User-Agent iletişim bilgisi (e-posta/URL önerilir) |

Anthropic için örnek: `AI_PROVIDER=anthropic`, `AI_MODEL=<geçerli model adı>` (`AI_BASE_URL` boş kalabilir).

## Ücretsiz / alternatif yapay zekâ sağlayıcıları

Sistem OpenAI'ye bağlı değildir; OpenAI uyumlu her servisle çalışır. Ücretsiz katmanı olan servislerde **yalnızca Variables ve Secret değişir**, kod aynıdır. Aşağıdaki adresler ve model adları sağlayıcıların belgelerine göre yazıldı, **sınanmadı**; model adlarını sağlayıcının güncel listesinden doğrulayın.

| Sağlayıcı | `AI_PROVIDER` | `AI_BASE_URL` | `AI_MODEL` örneği |
|---|---|---|---|
| Google Gemini (ücretsiz katman) | `openai` | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-2.5-flash` |
| Groq (ücretsiz katman) | `openai` | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| OpenRouter (`:free` modeller) | `openai` | `https://openrouter.ai/api/v1` | sitedeki bir `...:free` model |

`AI_API_KEY` secret'ına o servisin anahtarını yazın. Ücretsiz katmanların dakikalık/günlük sınırları vardır (makale başına 2-6 çağrı yapılır; günde 4 makale genelde sığar). Ücretsiz katmanlarda gönderdiğiniz metnin sağlayıcı tarafından kullanılabileceğini koşullarından kontrol edin. Küçük/ücretsiz modellerde Türkçe kalite ve kaynaktan sapmama oranı düşebilir; kalite kapısı bu yüzden daha çok makaleyi reddedebilir. `AI_REVIEW_MODEL` ile denetçiyi farklı bir modele verebilirsiniz.

## AI'sız (derleme) mod

Yapay zekâ anahtarı yoksa ya da istenmiyorsa: **Settings → Secrets and variables → Actions → Variables** altında `AI_PROVIDER` = `none` tanımlayın. `AI_API_KEY` gerekmez, hiçbir yapay zekâ çağrısı yapılmaz.

Bu modda sistem makaleyi **yazmaz, Vikipedi metninden derler**: giriş ve bölümler sırayla alınır; kaynakça, kısa satırlar, URL içeren satırlar çıkarılır; uzun paragraflar bölünür; SEO alanları (başlık, meta açıklama, anahtar kelimeler, ALT metni) metinden türetilir. Sonuç yine tam içerikli RSS 2.0'dır.

**Bilmeniz gerekenler (dürüst sınırlar):**

* Metin **özgün değildir**; Vikipedi'nin derlemesidir. Gövdedeki atıf bu yüzden "yeniden yazılmıştır" yerine **"derlenmiştir"** der ve RSS `dc:rights` alanı "özgün yazım değildir" notunu taşır. CC BY-SA 4.0 atıf ve aynı lisansla paylaşım zorunluluğu sürer.
* Aynı metin Vikipedi'de de bulunduğu için arama motorları **yinelenen içerik** sayabilir; Blogger/reklam politikaları kopya içeriği kısıtlayabilir. Kendi sitenizde gelir veya sıralama beklentisi varsa bu modu kullanmadan önce bunu değerlendirin.
* Bu modda **uygulanmayan** kapılar: bağımsız kaynak sayısı, kaynaktan kopya denetimi, yapay zekâ denetçisi, özgünlük ve doğal anlatım puanları (puan, uygulanan bileşenler üzerinden 100'e ölçeklenir). Bağımsız kaynaklar yine aranır ve kayda yazılır, ama yayını engellemez.
* **Yine uygulanan** kapılar: en az 400 kelime ve 3 bölüm, geçerli HTML, meta açıklama ≤160 karakter, lisanslı ve erişilebilir görsel, atıf metni, RSS geçerliliği, tekrar (yinelenen konu) kontrolü, başlık/SEO kuralları.
* Sonuç kalitesi kaynak maddenin kalitesine bağlıdır; bölümleri az veya parçalı maddeler reddedilir.

Kayıtlarda (`data/articles.json`) bu makaleler `"mode": "extractive"` ile işaretlenir.

## Sorun giderme

| Günlükte gördüğünüz | Anlamı | Çözüm |
|---|---|---|
| `AI ön kontrolü başarısız ... HTTP 429` | Hesapta kredi/kota yok ya da istek sınırı aşıldı | Sağlayıcı panelinde faturalandırma/bakiyeyi kontrol edin ya da ücretsiz sağlayıcıya geçin |
| `... HTTP 401/403` | `AI_API_KEY` yanlış ya da modele erişim yok | Secret'ı yeniden girin, model adını kontrol edin |
| `... HTTP 404/400 ... model` | Model adı geçersiz | `AI_MODEL` değişkenini düzeltin |
| `AI_API_KEY tanımlı değil` | Secret eklenmemiş | [Secrets](#github-secrets-ve-variables) adımı |

Çalışma başında küçük bir **ön kontrol** isteği yapılır; anahtar, model veya kota sorunluysa Vikipedi/doğrulama istekleri harcanmadan çalışma hemen durur.

## Özel depo + Cloudflare Pages ile yayınlama

Depo **private** kalabilir; RSS dosyaları (`public/`) Cloudflare Pages'ten yayınlanır, GitHub Pages gerekmez.

1. Cloudflare'de bir Pages projesi oluşturun (Direct Upload): `npx wrangler pages project create PROJE_ADI --production-branch=main`
2. Cloudflare'de **Account → API Tokens**'tan *Cloudflare Pages — Edit* yetkili bir token üretin.
3. GitHub deposunda **Settings → Secrets and variables → Actions**:
   * Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`
   * Variables: `CLOUDFLARE_PROJECT` (proje adı), `SITE_URL` (ör. `https://PROJE_ADI.pages.dev` ya da özel alan adınız)
4. **Actions → Wikipedia Premium RSS → Run workflow** ile `rebuild_only` seçeneğini işaretleyip bir kez çalıştırın; RSS adresleri yeni adresle yeniden kurulur.

## GitHub Pages'i etkinleştirme

1. **Settings → Pages**
2. **Build and deployment → Source: GitHub Actions** seçin.
3. İş akışı her başarılı çalışmada `public/` klasörünü otomatik yayınlar. Adres biçimi:
   `https://KULLANICI.github.io/REPOSITORY/makale/<kategori>/rss.xml`

RSS adresleri **depo bilgisinden otomatik türetilir** (`GITHUB_REPOSITORY`); elle ayar gerekmez. Özel alan adı kullanıyorsanız `SITE_URL` ortam değişkenini tanımlayın.

Ayrıca **Settings → Actions → General → Workflow permissions** altında *Read and write permissions* seçili olmalıdır (kayıtları depoya işlemek için).

## Otomatik çalışma ve manuel çalıştırma

* **Zamanlama:** her 6 saatte bir (`17 */6 * * *`, UTC; ayda en fazla 124 çalışma × 15 dk zaman aşımı = 1.860 dk, özel depo ücretsiz Actions kotası olan 2.000 dk'nın altında). Çalışma başına 1 makale üretilir; günlük sınıra ulaşıldığında çalışma yapay zekâya hiç gitmez. Kategori kotası (`PER_CATEGORY_DAILY`) açıkken sıra, bugün en az makale üretilmiş kategoriden başlar.
* **Kategori dengesi:** en az makalesi olan kategori önce işlenir.
* **Manuel:** *Actions → Wikipedia Premium RSS → Run workflow*. Girdiler: makale sayısı, tek kategori (slug), yalnızca RSS'i yeniden kur.
* **Eşzamanlılık:** aynı anda tek çalışma (`concurrency`), kayıtlar çakışmaz.
* **Hata durumunda:** hata günlüğü ve `failed_jobs.json` *Artifacts* olarak yüklenir; başarısız çalışma **yayın yapmaz**, önceki geçerli RSS'ler yayında kalır.
* **Kalıcılık:** `data/` ve `public/` her çalışmadan sonra depoya işlenir (geçmiş ve son geçerli RSS depoda durur).

> GitHub, uzun süre etkinlik olmayan depolarda zamanlanmış iş akışlarını durdurabilir. İş akışı bir süre sonra çalışmıyorsa Actions sekmesinden yeniden etkinleştirin.

## Kategori RSS adresleri

`KULLANICI` ve `REPOSITORY` yerine kendi GitHub kullanıcı adınızı ve depo adınızı yazın. Her adres bağımsızdır. **İlk makalesi yayımlanmamış kategorinin dosyası henüz yoktur** (boş RSS yayınlanmaz).

| Kategori | Dosya | Adres |
|---|---|---|
| Bilim | `makale/bilim/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/bilim/rss.xml` |
| Teknoloji | `makale/teknoloji/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/teknoloji/rss.xml` |
| Uzay ve Astronomi | `makale/uzay-astronomi/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/uzay-astronomi/rss.xml` |
| Tarih | `makale/tarih/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/tarih/rss.xml` |
| Antik Uygarlıklar | `makale/antik-uygarliklar/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/antik-uygarliklar/rss.xml` |
| Arkeoloji | `makale/arkeoloji/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/arkeoloji/rss.xml` |
| Coğrafya | `makale/cografya/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/cografya/rss.xml` |
| Doğa | `makale/doga/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/doga/rss.xml` |
| Hayvanlar | `makale/hayvanlar/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/hayvanlar/rss.xml` |
| İnsanlık Tarihi | `makale/insanlik-tarihi/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/insanlik-tarihi/rss.xml` |
| Buluşlar | `makale/buluslar/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/buluslar/rss.xml` |
| Mühendislik | `makale/muhendislik/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/muhendislik/rss.xml` |
| Mimari | `makale/mimari/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/mimari/rss.xml` |
| Kültür ve Sanat | `makale/kultur-sanat/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/kultur-sanat/rss.xml` |
| Mitoloji | `makale/mitoloji/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/mitoloji/rss.xml` |
| Biyografiler | `makale/biyografiler/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/biyografiler/rss.xml` |
| Coğrafi Keşifler | `makale/cografi-kesifler/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/cografi-kesifler/rss.xml` |
| Tarihi Yapılar | `makale/tarihi-yapilar/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/tarihi-yapilar/rss.xml` |
| Dünya Mirası | `makale/dunya-mirasi/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/dunya-mirasi/rss.xml` |
| Bilimsel Keşifler | `makale/bilimsel-kesifler/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/bilimsel-kesifler/rss.xml` |
| Önemli Olaylar | `makale/onemli-olaylar/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/onemli-olaylar/rss.xml` |
| İlginç Tarihsel Gerçekler | `makale/ilginc-tarihsel-gercekler/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/ilginc-tarihsel-gercekler/rss.xml` |
| Rüya Tabirleri | `makale/ruya-tabirleri/rss.xml` | `https://KULLANICI.github.io/REPOSITORY/makale/ruya-tabirleri/rss.xml` |

## Ayarlar

Tüm ayarlar `config/settings.json` içindedir; ortam değişkenleri (Variables) bunları ezer. Önemli bölümler:

* `schedule`: günlük sınır, çalışma başına makale, deneme sınırları, RSS'te tutulan öğe sayısı.
* `wikipedia`: API adresleri, minimum kaynak uzunluğu, modele verilecek kaynak boyutu.
* `verification`: minimum bağımsız kaynak sayısı ve alaka eşiği.
* `article`: minimum/maksimum kelime (400 / 4000), varsayılan hedef (1500), revizyon sayısı. Hedef konunun kapsamına göre kademelenir: kısa konular 400–800, orta kapsamlı 1.000–1.500, kapsamlı tarih ve bilim 1.500–2.500, çok kapsamlı araştırmalar 2.500–4.000 kelime.
* `quality`: yayın puanı (90), denetçi ortalaması (80), kopya ve uydurma sayı/yıl toleransları.
* `images`: minimum genişlik (800 px), tercih edilen genişlik (1200 px), URL doğrulaması.
* `duplicates`: başlık/içerik/anlamsal benzerlik eşikleri.
* `ai`: sağlayıcı, adres, model, sıcaklık, token sınırı, zaman aşımı, yeniden deneme.
* `http`: zaman aşımı, yeniden deneme, çalışma başına istek bütçesi (varsayılan 600).

`config/categories.json`: kategori başına açıklama, **anlatım stratejisi**, arama sorguları, seed kategoriler ve doğrulayıcılar.

## Kalite denetimi

Puan 100 üzerindendir, varsayılan yayın eşiği **90**'dır. Bileşen ağırlıkları:

| Bileşen | Puan | Bileşen | Puan |
|---|---|---|---|
| Kaynak yeterliliği | 6 | Tekrar kontrolü | 4 |
| Bilgi doğruluğu | 10 | Başlık kalitesi | 4 |
| Tarih doğruluğu | 6 | SEO kalitesi | 6 |
| İsim doğruluğu | 5 | Meta açıklama (≤160) | 3 |
| Sayısal veri doğruluğu | 4 | HTML geçerliliği | 6 |
| Bilimsel tutarlılık | 5 | Görsel uygunluğu | 5 |
| Türkçe dil kalitesi | 8 | Lisans uygunluğu | 5 |
| Doğal anlatım | 6 | RSS uyumluluğu | 5 |
| Özgünlük | 8 | Paragraf bütünlüğü | 4 |

**Kritik hatalar (puan ne olursa olsun yayın yok):** 400 kelimenin altı · yetersiz bağımsız kaynak · kaynaktan 12+ kelimelik birebir kopya ya da yüksek ortak ifade oranı · kaynaklarda bulunmayan yıllar/sayılar/çok sayıda isim · meta açıklama >160 karakter · geçersiz HTML (yasak etiket, URL, markdown kalıntısı) · görsel yok / lisansı kabul edilemez / URL'si erişilemez · atıf metni eksik · RSS öğesi geçersiz · yinelenen içerik · denetçi raporu yok, denetçi kritik sorun buldu ya da makaleyi reddetti · denetçi puan ortalaması düşük.

**Temellendirme (grounding):** makaledeki her yıl, sayı ve özel isim, Vikipedi metninde ve bağımsız kanıtlarda aranır; bulunmayanlar "uydurma riski" sayılır. Bu, yapay zekânın kendi belleğinden bilgi eklemesini yakalamak için kural tabanlı bir güvencedir.

Her makalenin puan dökümü `data/articles.json` içindeki `quality` alanında, reddedilenlerin nedenleri `data/failed_jobs.json` içindedir.

## Lisans ve atıf

* Vikipedi metni **CC BY-SA 4.0** altındadır. Üretilen makaleler Vikipedi'den türetilmiş eser kabul edilir; bu nedenle **muhafazakâr yaklaşımla** aynı lisansla (CC BY-SA 4.0) ve atıfla paylaşılır. Bu hukuki tavsiye değildir; ticari kullanım planlıyorsanız bir hukukçuya danışın.
* Atıf iki yerdedir: (1) makale gövdesinin sonunda bağlantısız düz metin atıf, (2) RSS metadata'sında (`<source url>`, `<dc:rights>`, kanal `<copyright>`). Gövdeye dış bağlantı eklenmez.
* **Görseller:** yalnızca CC0, kamu malı, CC BY ve CC BY-SA kabul edilir. NC/ND, GFDL-tek, serbest olmayan, kısıtlı ya da lisansı belirsiz görseller reddedilir. Yazar/lisans bilgisi gövdede düz metin, RSS'te `media:credit`, `media:copyright`, `media:license` alanlarında verilir.
* Dahili kayıt: `data/licenses.json` (sayfa adı, sayfa kimliği, URL, erişim tarihi, revizyon kimliği, lisans, bağımsız kaynaklar, editoryal değişiklikler, görsel lisansı).

## Güvenlik ve kararlılık

* API anahtarı yalnızca `AI_API_KEY` Secret'ından okunur; URL'ler günlüklerde maskelenir; anahtar HTTP başlığıyla gönderilir.
* Tüm HTTP isteklerinde zaman aşımı, üstel geri çekilme, `Retry-After` desteği ve çalışma başına istek bütçesi vardır; sonsuz döngü yoktur (aday, deneme, devam belirteci ve revizyon sınırları).
* XML: tüm metinler kaçırılır, kontrol karakterleri temizlenir, `content:encoded` CDATA içindedir (`]]>` güvenle bölünür).
* Dosya yazma işlemleri atomiktir (geçici dosya + `os.replace`); veri dosyaları `.bak` yedeğiyle tutulur.
* Doğrulamadan geçmeyen RSS yazılmaz; **önceki geçerli dosya olduğu gibi kalır**.
* Altyapı sorunları (ağ, yapay zekâ servisi) konuyu başarısız saymaz; art arda 3 altyapı hatasında çalışma durur.
* Kaynak sayfası sonradan önemli ölçüde değişirse (varsayılan ≥%15 boyut farkı) yeni makale üretilmez, konu `data/update_queue.json` içinde **güncelleme kuyruğuna** alınır.

## Yerelde çalıştırma ve testler

Python 3.10+ yeterlidir; harici bağımlılık yoktur.

```bash
# testler (ağ gerektirmez)
python -m unittest discover -s tests -t .

# kategori tanımlarını canlı Vikipedi API'sinde sına (ağ gerekir)
python -m src.pipeline --check-categories

# gerçek çalıştırma (ağ + API anahtarı gerekir)
export AI_API_KEY="..."            # ve gerekirse AI_PROVIDER / AI_MODEL / AI_BASE_URL
export WIKI_CONTACT="eposta@ornek.com"
python -m src.pipeline --count 1 --category tarih

# yalnızca RSS'leri kayıtlardan yeniden kur (anahtar gerekmez)
python -m src.pipeline --rebuild-only
```

Çıkış kodları: `0` başarılı · `1` üretim/yayın hatası · `2` yapılandırma hatası (örn. API anahtarı yok).

## Test durumu: neyin doğrulandığı, neyin doğrulanmadığı

**Doğrulandı (çevrimdışı, sahte API'lerle, `python -m unittest discover -s tests -t .`):** HTTP yeniden deneme/bütçe/`Retry-After` · MediaWiki `continue` belirteçlerinin birleştirilmesi · konu süzme · bağımsız kaynak mantığı (alaka, çelişki, kısmi hata) · görsel lisans kuralları · HTML üretimi ve doğrulaması · RSS 2.0 yapısı, RFC 822 tarihleri, GUID benzersizliği, CDATA/XML enjeksiyon güvenliği · tekrar kontrolü · kalite puanlama ve kritik hata kuralları · AI istemcisi (OpenAI/Anthropic istek biçimi, kesilme/geçersiz JSON tespiti) · uçtan uca akış (yayın, her ret yolu, altyapı hataları, önceki RSS'in korunması, atomik yazma) · iş akışı YAML'ının sözdizimi.

**Doğrulanmadı (geliştirme ortamında ağ erişimi yoktu):**

* **Gerçek Vikipedi/Commons API bağlantısı.** İstek parametreleri ve yanıt alanları MediaWiki belgelerine göre yazıldı, canlı yanıtla sınanmadı.
* **Gerçek yapay zekâ bağlantısı.** Hiçbir gerçek model çağrılmadı; makale kalitesi, modelin bu istemlere verdiği gerçek yanıtlarla ölçülmedi. Testlerdeki makale **kurgusal** bir konudur ve elle yazılmıştır.
* **Bağımsız kaynak API'lerinin (OpenAlex, Crossref, Met, NASA, LOC, Wikidata) gerçek yanıt biçimleri.**
* **`categories.json` içindeki Vikipedi kategori adları ve arama sorgularının verimi.** Tolerans vardır (bulunamayan kategori atlanır) ama doğrulanmadı: `--check-categories` ile sınayın.
* **GitHub Actions çalışması ve GitHub Pages yayını** (workflow yalnızca sözdizimi olarak doğrulandı).
* **Blogger'a aktarım.** RSS standarda uygun ve tam içeriklidir, ancak bir Blogger içe aktarma yolu ile denenmedi.

İlk gerçek çalıştırmada günlüğü dikkatle izleyin; olası ilk sorunlar büyük olasılıkla API alan adları, model adı ve kategori adlarındadır.

## Bilinen sınırlar

* **Anlamsal benzerlik** gömme modeliyle değil, kök-tabanlı TF-IDF ile yaklaşıklanır. Asıl tekrar güvencesi sayfa kimliği, URL ve normalleştirilmiş konu adıdır.
* **Türkçe dil/doğallık** denetimi kural tabanlı sezgiler + yapay zekâ denetçisidir; kusursuz Türkçe garantisi vermez. Denetçi yazarla aynı modelse kör noktaları paylaşır: `AI_REVIEW_MODEL` ile farklı bir model önerilir.
* **Doğrulama katı olduğu için** bağımsız akademik kaynağı az olan konular (yerel/ güncel / niş maddeler) çoğunlukla reddedilir; bu bilinçli bir tercihtir (`MIN_INDEPENDENT_SOURCES` ile gevşetilebilir).
* Bağımsız kaynaklar çoğunlukla İngilizce başlık/özetle eşleştirilir; makalenin ayrıntılı iddiaları bu özetlerle değil, Vikipedi metniyle denetlenir. Akademik özetler yalnızca **konunun varlığını ve bağlamını** destekler.
* Sayı ve yıl temellendirmesi yalnızca rakamla yazılanları denetler; yazıyla yazılan sayılar kontrol dışıdır.
* Görsel seçimi sayfanın ana görseline dayanır; Türkçe Vikipedi'de yerel (Commons'ta olmayan) görseller kullanılamaz.

## Dosya yapısı

```
wikipedia-premium-rss/
├── .github/workflows/update-rss.yml   # zamanlama, test, üretim, kayıt, Pages
├── src/
│   ├── pipeline.py          # orkestratör + CLI
│   ├── config.py            # ayarlar, ortam değişkenleri, site URL'si
│   ├── http_client.py       # ortak HTTP istemcisi
│   ├── wikipedia_api.py     # MediaWiki API
│   ├── topic_discovery.py   # aday konu keşfi
│   ├── content_analyzer.py  # çözümleme, kaynak dosyası, temellendirme
│   ├── source_verifier.py   # bağımsız kaynak doğrulama
│   ├── article_engine.py    # istemler, şema, yazar + denetçi
│   ├── extractive_engine.py # AI'sız derleme modu (AI_PROVIDER=none)
│   ├── ai_client.py         # değiştirilebilir AI sağlayıcısı
│   ├── seo_engine.py        # SEO alanları
│   ├── html_builder.py      # Blogger uyumlu HTML + doğrulama
│   ├── image_engine.py      # Commons görsel motoru
│   ├── license_manager.py   # lisans ve atıf
│   ├── duplicate_checker.py # tekrar kontrolü
│   ├── quality_control.py   # 100 puanlık denetim
│   ├── rss_generator.py     # RSS 2.0 + doğrulama
│   ├── publisher.py         # kategori RSS yayını
│   ├── storage.py           # atomik JSON kayıtları
│   └── update_queue.py      # kaynak güncelleme kuyruğu
├── config/  settings.json · categories.json
├── data/    history.json · articles.json · failed_jobs.json · licenses.json · update_queue.json · content/
├── public/  makale/<kategori>/rss.xml          # yalnızca RSS
├── tests/   test_extractive · test_rss · test_html · test_duplicates · test_quality · test_licenses · test_clients · test_pipeline
├── requirements.txt · README.md · .gitignore
```
