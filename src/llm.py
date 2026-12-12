"""Ücretsiz katmanı olan OpenAI uyumlu servisler için yedekli istemci (Gemini → Groq → OpenRouter).

GitHub Models 30 Temmuz 2026'da kapatıldığı için servisler artık depo gizli anahtarlarıyla çalışır; yalnızca
anahtarı tanımlı olanlar etkinleşir (en az biri yeterli). Bir servis hata verirse sıradakine geçilir;
kimlik/kota hatasında o servis çalışma boyunca devre dışı kalır.
"""
import os
import re
import threading
import time
from dataclasses import dataclass, field

from . import config, http


class LLMError(Exception):
    pass


class LLMUnavailable(LLMError):
    """Hiçbir servis kullanılamıyor (anahtar yok, kota bitti, çağrı sınırı doldu)."""


@dataclass
class Provider:
    name: str
    url: str
    model: str
    key: str
    min_interval: float
    max_tokens: int
    extra: dict = field(default_factory=dict)
    disabled: str = ""
    fails: int = 0
    next_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)


# (ad, uç nokta, anahtar ortam değişkeni, model ortam değişkeni, varsayılan model, istek aralığı sn, max_tokens, ek alanlar)
_SPECS = [
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY",
     "GEMINI_MODEL", "gemini-flash-latest", 6.0, 8000, {"reasoning_effort": "low"}),
    ("groq-llama-3.3-70b", "https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY",
     "GROQ_MODEL", "openai/gpt-oss-120b", 20.0, 6000, {"reasoning_effort": "low"}),   # llama-3.3-70b-versatile 16 Ağu 2026'da kapandı
    ("openrouter-llama-3.3-70b", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY",
     "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free", 15.0, 4000, {}),
]


def build_providers(env=None):
    env = os.environ if env is None else env
    out = []
    for name, url, key_env, model_env, model, interval, max_tokens, extra in _SPECS:
        key = (env.get(key_env) or "").strip()
        if key:
            out.append(Provider(name, url, (env.get(model_env) or "").strip() or model, key, interval,
                                max_tokens, dict(extra)))
    return out


def build_ollama(env=None):
    """GitHub çalıştırıcısında yerel çalışan Ollama (anahtarsız, kotasız). OLLAMA_HOST tanımlıysa etkinleşir."""
    env = os.environ if env is None else env
    host = (env.get("OLLAMA_HOST") or "").strip().rstrip("/")
    if not host:
        return None
    if not host.startswith("http"):
        host = "http://" + host
    model = (env.get("OLLAMA_MODEL") or "").strip() or "llama3.2:3b"
    return Provider("ollama", host + "/v1/chat/completions", model, "", 0.0, 300, {"temperature": 0.2})   # 0.0 = istek aralığı yok, 300 = max_tokens (başlık JSON'u için fazlasıyla yeter)


class LLMPool:
    def __init__(self, providers, max_calls=config.MAX_LLM_CALLS, sleep=time.sleep):
        self.providers = providers
        self.max_calls = max_calls
        self.calls = 0
        self._lock = threading.Lock()
        self._sleep = sleep

    def active(self):
        return [p for p in self.providers if not p.disabled]

    def _count(self):
        with self._lock:
            if self.calls >= self.max_calls:
                raise LLMUnavailable("model isteği üst sınırına ulaşıldı")
            self.calls += 1

    def complete(self, messages, avoid=()):
        """(metin, servis_adı) döndürür. `avoid` içindeki servisler en sona bırakılır."""
        order = sorted(self.active(), key=lambda p: p.name in avoid)
        if not order:
            raise LLMUnavailable("kullanılabilir yapay zekâ servisi yok")
        errors = []
        for p in order:
            if p.disabled:
                continue
            try:
                return self._call(p, messages), p.name
            except LLMUnavailable:
                raise
            except LLMError as e:
                errors.append(f"{p.name}: {e}")
        raise LLMError("; ".join(errors) or "tüm servisler başarısız")

    def _disable(self, p, why):
        p.disabled = why
        print(f"::warning::{p.name} bu çalışma için devre dışı: {why}", flush=True)

    def _call(self, p, messages):
        payload = {"model": p.model, "messages": messages, "temperature": 0.6, "max_tokens": p.max_tokens, **p.extra}
        headers = {"Authorization": f"Bearer {p.key}"} if p.key else {}
        last = "bilinmeyen hata"
        for attempt in range(3):
            self._count()
            with p.lock:  # servis başına istek aralığı (dakikalık kota koruması)
                wait = p.next_at - time.monotonic()
                if wait > 0:
                    self._sleep(wait)
                p.next_at = time.monotonic() + p.min_interval
            try:
                data = http.post_json(p.url, payload, headers, timeout=150)
            except http.HttpError as e:
                last = str(e)
                if e.status in (401, 403, 404):
                    self._disable(p, f"kimlik/model hatası ({e.status})")
                    raise LLMError(last)
                if e.status == 429:
                    if attempt < 2:
                        self._sleep(min(e.retry_after or 20 * (attempt + 1), 45))
                        continue
                    self._disable(p, "kota/oran sınırı (429)")
                    raise LLMError(last)
                if 400 <= e.status < 500:
                    raise LLMError(last)
                self._sleep(2 * (2 ** attempt))  # 5xx, zaman aşımı, bağlantı kopması
                continue
            try:
                choice = data["choices"][0]
                text = choice["message"]["content"]
            except (KeyError, IndexError, TypeError):
                raise LLMError("geçersiz yanıt yapısı")
            if choice.get("finish_reason") == "length":
                raise LLMError("yanıt token sınırında kesildi")
            text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
            if not text:
                raise LLMError("boş yanıt")
            p.fails = 0
            return text
        p.fails += 1
        if p.fails >= 3:
            self._disable(p, "art arda bağlantı/sunucu hatası")
        raise LLMError(last)
