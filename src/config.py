"""Ayarların yüklenmesi.

Öncelik sırası: varsayılanlar  <  config/settings.json  <  ortam değişkenleri.
API anahtarı ASLA ayar dosyasından okunmaz; yalnızca AI_API_KEY ortam değişkeninden (GitHub Secrets) gelir.
"""
from __future__ import annotations

import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULTS: dict = {
    "site": {
        "title": "Wikipedia Premium RSS",
        "author_name": "Editör Masası",
        "author_email": "noreply@users.noreply.github.com",
        "language": "tr",
        "contact_email": "",
    },
    "schedule": {
        "daily_limit": 4,              # günlük en fazla yeni makale (kategori kotası açıkken en az kategori sayısı x per_category_daily'e yükseltilir; 0 = üretimi kapat)
        "per_category_daily": 2,       # her kategoriden günde üretilecek makale (0 = kota yok)
        "articles_per_run": 1,         # bir çalışmada en fazla yeni makale (6 saatte bir x 1 = günde 4)
        "max_attempts_per_run": 8,     # bir çalışmada denenecek en fazla aday konu (sonsuz döngü / maliyet sınırı)
        "max_failures_per_topic": 2,   # bir konu bu kadar başarısız olursa bir daha denenmez
        "max_infra_errors": 3,         # ardışık altyapı (ağ/AI) hatasında çalışma durdurulur
        "feed_items": 50,              # her kategori RSS'inde en yeni kaç makale
        "content_keep_days": 120,      # makale HTML dosyaları bu kadar gün saklanır (kayıt kalır)
        "update_scan_batch": 50,       # güncelleme taramasında bir seferde kontrol edilecek makale
        "all_feed_slug": "tumu",       # tüm kategorileri tek RSS'te toplayan besleme: makale/<slug>/rss.xml ("" = kapalı)
        "all_feed_items": 96,          # birleşik beslemedeki en yeni makale sayısı
    },
    "wikipedia": {
        "lang": "tr",
        "api": "https://tr.wikipedia.org/w/api.php",
        "commons_api": "https://commons.wikimedia.org/w/api.php",
        "min_page_bytes": 15000,       # viki metni en az bu kadar bayt (kısa maddeler elenir)
        "min_source_chars": 8000,      # düz metin en az bu kadar karakter
        "prompt_source_chars": 45000,  # modele verilecek kaynak metin üst sınırı
        "candidate_pool": 120,
        "searches_per_category": 4,
    },
    "verification": {
        "min_independent_sources": 2,
        "min_relevance": 0.6,
        "results_per_source": 8,
    },
    "article": {"min_words": 400, "max_words": 4000, "target_words": 1500, "max_revisions": 2,
                "max_parts": 1},     # >1: model tek yanıta sığmayan uzun makaleyi bu kadar parçada yazar,
    "quality": {
        "min_score": 90,
        "min_review_avg": 80,          # bağımsız denetçi puanlarının ortalaması bu değerin altındaysa yayınlanmaz
        "max_copy_share": 0.15,        # makalenin kaynakla paylaştığı 6'lı kelime dizisi oranı (üstü kritik)
        "max_verbatim_run": 11,        # kaynaktan birebir art arda kelime (12 ve üstü kritik)
        "max_unsupported_years": 2,    # kaynaklarda bulunmayan yıl (3 ve üstü kritik)
        "max_unsupported_numbers": 2,
    },
    "images": {"min_width": 800, "preferred_width": 1200, "check_url": True, "max_candidates": 12},
    "duplicates": {"title_threshold": 0.85, "content_threshold": 0.35, "semantic_threshold": 0.82},
    "updates": {"change_ratio": 0.15},
    "ai": {
        "provider": "openai",          # openai (OpenAI uyumlu her servis) | anthropic
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o",
        "review_model": "",            # boşsa model ile aynı
        "temperature": 0.6,
        "review_temperature": 0.1,
        "max_tokens": 8192,
        "review_max_tokens": 3000,
        "json_mode": True,
        "timeout": 240,
        "retries": 3,
        "max_input_chars": 0,          # >0: istem (sistem+kullanıcı) bu karakteri aşmasın (ör. ücretsiz katman 8k token sınırı)
        "fallbacks": [],               # yedek sağlayıcı zinciri (bkz. ai_client.build_ai_client)
        "fallback_extractive": False,  # tüm AI sağlayıcıları tükenirse AI'sız derlemeyle devam et
    },
    "http": {"timeout": 25, "retries": 4, "pause": 0.15, "max_requests_per_run": 600},
}

def _bool(v: str) -> bool:
    t = str(v).strip().lower()
    if t in ("1", "true", "yes", "evet", "on"):
        return True
    if t in ("0", "false", "no", "hayir", "hayır", "off"):
        return False
    raise ValueError(v)


# ortam değişkeni -> (bölüm, anahtar, tür)
ENV_MAP = {
    "AI_PROVIDER": ("ai", "provider", str),
    "AI_BASE_URL": ("ai", "base_url", str),
    "AI_MODEL": ("ai", "model", str),
    "AI_REVIEW_MODEL": ("ai", "review_model", str),
    "AI_TEMPERATURE": ("ai", "temperature", float),
    "AI_MAX_TOKENS": ("ai", "max_tokens", int),
    "AI_FALLBACK_NONE": ("ai", "fallback_extractive", _bool),
    "DAILY_LIMIT": ("schedule", "daily_limit", int),
    "PER_CATEGORY_DAILY": ("schedule", "per_category_daily", int),
    "ARTICLES_PER_RUN": ("schedule", "articles_per_run", int),
    "FEED_ITEMS": ("schedule", "feed_items", int),
    "MIN_QUALITY_SCORE": ("quality", "min_score", int),
    "MIN_WORDS": ("article", "min_words", int),
    "TARGET_WORDS": ("article", "target_words", int),
    "MIN_INDEPENDENT_SOURCES": ("verification", "min_independent_sources", int),
    "MAX_HTTP_REQUESTS": ("http", "max_requests_per_run", int),
}


class ConfigError(RuntimeError):
    pass


def _merge(base: dict, extra: dict) -> dict:
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_settings(root: str | None = None, env: dict | None = None) -> dict:
    root = root or ROOT
    env = os.environ if env is None else env
    s = copy.deepcopy(DEFAULTS)
    path = os.path.join(root, "config", "settings.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                _merge(s, json.load(f))
        except (OSError, ValueError) as e:
            raise ConfigError(f"config/settings.json okunamadı: {e}")
    for name, (sec, key, typ) in ENV_MAP.items():
        raw = (env.get(name) or "").strip()
        if not raw:
            continue
        try:
            s[sec][key] = typ(raw)
        except ValueError:
            raise ConfigError(f"{name} ortam değişkeni geçersiz: {raw!r}")
    s["ai"]["provider"] = str(s["ai"]["provider"]).strip().lower()
    return s


def get_site_url(env: dict | None = None) -> str:
    """RSS adresleri için taban URL. GitHub Actions'ta depo bilgisinden otomatik türetilir."""
    env = os.environ if env is None else env
    explicit = (env.get("SITE_URL") or "").strip().rstrip("/")
    if explicit:
        return explicit
    repo = (env.get("GITHUB_REPOSITORY") or "").strip()
    if "/" in repo:
        owner, name = repo.split("/", 1)
        owner = owner.lower()
        if name.lower() == f"{owner}.github.io":
            return f"https://{owner}.github.io"
        return f"https://{owner}.github.io/{name}"
    return "https://KULLANICI.github.io/REPOSITORY"


def get_contact(env: dict | None = None) -> str:
    env = os.environ if env is None else env
    c = (env.get("WIKI_CONTACT") or "").strip()
    if c:
        return c
    repo = (env.get("GITHUB_REPOSITORY") or "").strip()
    return f"https://github.com/{repo}" if repo else "https://github.com/KULLANICI/REPOSITORY"


def load_categories(root: str | None = None) -> list[dict]:
    root = root or ROOT
    path = os.path.join(root, "config", "categories.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f"config/categories.json okunamadı: {e}")
    cats = data.get("categories") if isinstance(data, dict) else data
    if not isinstance(cats, list) or not cats:
        raise ConfigError("categories.json: 'categories' listesi boş")
    seen = set()
    for c in cats:
        for k in ("slug", "label", "description", "style", "search_queries"):
            if not c.get(k):
                raise ConfigError(f"categories.json: '{c.get('slug', '?')}' kategorisinde '{k}' eksik")
        if c["slug"] in seen:
            raise ConfigError(f"categories.json: yinelenen slug {c['slug']}")
        seen.add(c["slug"])
        c.setdefault("seed_categories", [])
        c.setdefault("verifiers", ["openalex", "crossref"])
    return cats
