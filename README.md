# Wikipedia Premium RSS

Türkçe Vikipedi'den yararlanarak 13 kategoride özgün Türkçe makale üreten ve her kategori için ayrı RSS 2.0 akışı yayınlayan, 12 saatte bir çalışan sistem. Hiçbir makale arşivi, veritabanı ya da `data/` klasörü yoktur; çıktı yalnızca GitHub Pages'e dağıtılan `rss.xml` dosyalarıdır.

## Kurulum
1. **Settings → Pages → Source: GitHub Actions** seçin.
2. **Settings → Secrets and variables → Actions → Secrets** altına en az `GEMINI_API_KEY` ekleyin (ücretsiz: aistudio.google.com/apikey). İsteğe bağlı yedekler: `GROQ_API_KEY`, `OPENROUTER_API_KEY`. (GitHub Models 30 Temmuz 2026'da kapatıldı.)
3. Özel alan adı kullanıyorsanız `SITE_URL` adlı bir *Variable* tanımlayın (örn. `https://ornek.com`). Tanımlı değilse adres `https://<kullanıcı>.github.io/<depo>` olarak türetilir.
4. **Actions → RSS Yayını → Run workflow** ile ilk üretimi başlatın.

Akış adresleri: `<SITE_URL>/makale/<kategori-slug>/rss.xml`

## Yapı
- `src/config.py` – 13 kategori ve sabit ayarlar
- `src/wiki.py` – Vikipedi'den konu ve kaynak metin okuma
- `src/llm.py` – yedekli ücretsiz LLM istemcisi (Gemini → Groq Llama 3.3 70B → OpenRouter Llama 3.3 70B; anahtarı olan servisler kullanılır)
- `src/article.py` – istem, ayrıştırma, doğrulama (Türkçe, kopya, yıl/özel ad denetimi, SEO)
- `src/feed.py` – RSS 2.0 üretimi/okuma/doğrulama
- `src/pipeline.py` – akışın yönetimi
- `tests/` – çevrimdışı testler

Model adları ortam değişkenleriyle değiştirilebilir: `GEMINI_MODEL`, `GROQ_MODEL`, `OPENROUTER_MODEL`.
