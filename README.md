# Wikipedia Premium RSS

Türkçe Vikipedi'den yararlanarak 13 kategoride Vikipedi metninden Türkçe makale derleyen ve her kategori için ayrı RSS 2.0 akışı yayınlayan, 12 saatte bir çalışan sistem. Hiçbir makale arşivi, veritabanı ya da `data/` klasörü yoktur; çıktı yalnızca GitHub Pages'e dağıtılan `rss.xml` dosyalarıdır.

## Kurulum
1. **Settings → Pages → Source: GitHub Actions** seçin.
2. Yapay zekâ ya da API anahtarı **gerekmez**: makaleler Vikipedi metninden yerel olarak derlenir.
3. Özel alan adı kullanıyorsanız `SITE_URL` adlı bir *Variable* tanımlayın (örn. `https://ornek.com`). Tanımlı değilse adres `https://<kullanıcı>.github.io/<depo>` olarak türetilir.
4. **Actions → RSS Yayını → Run workflow** ile ilk üretimi başlatın.

Akış adresleri: `<SITE_URL>/makale/<kategori-slug>/rss.xml`

## Yapı
- `src/config.py` – 13 kategori ve sabit ayarlar
- `src/wiki.py` – Vikipedi'den konu ve kaynak metin okuma
- `src/offline.py` – yapay zekâsız makale derleyici (Vikipedi bölümlerinden giriş + H2/H3 yapısı)
- `src/llm.py` – isteğe bağlı LLM istemcisi (yalnızca `GEMINI_API_KEY`/`GROQ_API_KEY`/`OPENROUTER_API_KEY` tanımlıysa kullanılır; varsayılan akışta kullanılmaz)
- `src/article.py` – istem, ayrıştırma, doğrulama (Türkçe, kopya, yıl/özel ad denetimi, SEO)
- `src/feed.py` – RSS 2.0 üretimi/okuma/doğrulama
- `src/pipeline.py` – akışın yönetimi
- `tests/` – çevrimdışı testler

Model adları ortam değişkenleriyle değiştirilebilir: `GEMINI_MODEL`, `GROQ_MODEL`, `OPENROUTER_MODEL`.
