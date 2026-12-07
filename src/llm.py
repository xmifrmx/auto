"""Ücretsiz GitHub Models istemcisi (OpenAI uyumlu uç nokta), model bazında yedekli.

Hiçbir harici API anahtarı gerekmez: yerleşik GITHUB_TOKEN kullanılır. Bir model hata verirse sıradaki
modele geçilir; kimlik/kota hatasında o model çalışma boyunca devre dışı kalır.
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


_GH = "https://models.github.ai/inference/chat/completions"
# Hepsi yerleşik GITHUB_TOKEN ile çalışır; ek anahtar gerekmez. Bir model hata verirse sıradakine geçilir.
_SPECS = [
    ("github-llama-3.3-70b", _GH, "GITHUB_MODEL_1", "meta/Llama-3.3-70B-Instruct", 5.0, 4000),
    ("github-llama-4-maverick", _GH, "GITHUB_MODEL_2", "meta/Llama-4-Maverick-17B-128E-Instruct-FP8", 5.0, 4000),
    ("github-llama-4-scout", _GH, "GITHUB_MODEL_3", "meta/Llama-4-Scout-17B-16E-Instruct", 5.0, 4000),
]


def build_providers(env=None):
    env = os.environ if env is None else env
    key = (env.get("GITHUB_MODELS_TOKEN") or "").strip()
    if not key:
        return []
    return [Provider(name, url, (env.get(model_env) or "").strip() or model, key, interval, max_tokens)
            for name, url, model_env, model, interval, max_tokens in _SPECS]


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
        headers = {"Authorization": f"Bearer {p.key}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}  # GitHub Models belgelerindeki başlıklar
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
