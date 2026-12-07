"""Ücretsiz LLM servisleri için yedekli istemci (OpenAI uyumlu uç noktalar).

Servis sırası: Gemini -> GitHub Models -> Groq -> OpenRouter. Anahtarı tanımlı olmayan servis atlanır.
Bir servis hata verirse sıradakine geçilir; kimlik/kota hatasında servis o çalışma boyunca devre dışı kalır.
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
    disabled: str = ""
    fails: int = 0
    next_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)


_SPECS = [
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
     "GEMINI_MODEL", "gemini-2.5-flash", "GEMINI_API_KEY", 6.0, 8000),
    ("github-models", "https://models.github.ai/inference/chat/completions",
     "GITHUB_MODELS_MODEL", "meta/Llama-3.3-70B-Instruct", "GITHUB_MODELS_TOKEN", 5.0, 4500),
    ("groq", "https://api.groq.com/openai/v1/chat/completions",
     "GROQ_MODEL", "llama-3.3-70b-versatile", "GROQ_API_KEY", 12.0, 4500),
    ("openrouter", "https://openrouter.ai/api/v1/chat/completions",
     "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free", "OPENROUTER_API_KEY", 8.0, 4500),
]


def build_providers(env=None):
    env = os.environ if env is None else env
    out = []
    for name, url, model_env, model, key_env, interval, max_tokens in _SPECS:
        key = (env.get(key_env) or "").strip()
        if key:
            out.append(Provider(name, url, (env.get(model_env) or "").strip() or model, key,
                                interval, max_tokens))
    return out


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
        payload = {"model": p.model, "messages": messages, "temperature": 0.6, "max_tokens": p.max_tokens}
        headers = {"Authorization": f"Bearer {p.key}"}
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
