"""Değiştirilebilir yapay zekâ istemcisi.

Sağlayıcılar:
* openai     -> OpenAI uyumlu her servis (OpenAI, Groq, OpenRouter, DeepSeek, Mistral, Gemini'nin OpenAI uyumlu
                uç noktası, yerel sunucular ...). base_url + model ayardan gelir.
* anthropic  -> Anthropic Messages API.

API anahtarı yalnızca AI_API_KEY ortam değişkeninden (GitHub Secrets) okunur. Anahtar yoksa AiConfigError atılır;
hiçbir koşulda sahte/yedek içerik üretilmez. Kesilmiş (max_tokens) ya da geçersiz JSON çıktısı hata sayılır.
"""
from __future__ import annotations

import json
import re

from .http_client import HttpClient, HttpError


class AiError(RuntimeError):
    """Model yanıtı kullanılamaz (kesilmiş, boş, geçersiz JSON). İçerik hatası: yeniden denenebilir."""


class AiInfraError(AiError):
    """Servis erişilemiyor / yetkisiz: konu başarısızlığı sayılmaz."""


class AiConfigError(RuntimeError):
    pass


def extract_json(text: str) -> dict:
    """Metindeki ilk dengeli JSON nesnesini çıkarır (``` çitlerini ve ön/son açıklamaları tolere eder)."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    start = t.find("{")
    if start < 0:
        raise AiError("yanıtta JSON nesnesi yok")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        ch = t[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(t[start:i + 1])
                except ValueError as e:
                    raise AiError(f"geçersiz JSON: {e}")
                if not isinstance(obj, dict):
                    raise AiError("JSON bir nesne değil")
                return obj
    raise AiError("JSON tamamlanmamış (yanıt yarım kalmış)")


class AiClient:
    def __init__(self, settings: dict, http: HttpClient, env: dict):
        self.cfg = settings["ai"]
        self.http = http
        self.key = (env.get("AI_API_KEY") or "").strip()
        self.provider = self.cfg["provider"]
        if self.provider not in ("openai", "anthropic"):
            raise AiConfigError(f"bilinmeyen AI_PROVIDER: {self.provider} (openai | anthropic)")
        if not self.key:
            raise AiConfigError("AI_API_KEY tanımlı değil. Settings → Secrets and variables → Actions → "
                                "New repository secret ile ekleyin. Sahte içerik üretilmeyecek.")
        base = str(self.cfg["base_url"]).rstrip("/")
        if not base.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise AiConfigError("AI_BASE_URL https:// ile başlamalı")
        self.base = base
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    # ------------------------------------------------------------ çağrı
    def complete(self, system: str, user: str, *, model: str | None = None, temperature: float | None = None,
                 max_tokens: int | None = None, json_mode: bool | None = None) -> str:
        model = model or self.cfg["model"]
        temp = self.cfg["temperature"] if temperature is None else temperature
        mt = int(max_tokens or self.cfg["max_tokens"])
        jm = self.cfg["json_mode"] if json_mode is None else json_mode
        kw = {"timeout": float(self.cfg["timeout"]), "retries": int(self.cfg["retries"])}
        try:
            if self.provider == "anthropic":
                base = "https://api.anthropic.com/v1" if "api.openai.com" in self.base else self.base
                url = base + "/messages"
                d = self.http.post_json(url, {"model": model, "max_tokens": mt, "temperature": temp,
                                              "system": system, "messages": [{"role": "user", "content": user}]},
                                        headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"}, **kw)
                text = "".join(b.get("text", "") for b in d.get("content") or [] if b.get("type") == "text")
                finish = d.get("stop_reason")
                truncated = finish == "max_tokens"
                u = d.get("usage") or {}
                self._count(u.get("input_tokens"), u.get("output_tokens"))
            else:
                payload = {"model": model, "temperature": temp, "max_tokens": mt,
                           "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
                if jm:
                    payload["response_format"] = {"type": "json_object"}
                d = self.http.post_json(f"{self.base}/chat/completions", payload,
                                        headers={"Authorization": f"Bearer {self.key}"}, **kw)
                choice = (d.get("choices") or [{}])[0]
                text = (choice.get("message") or {}).get("content") or ""
                finish = choice.get("finish_reason")
                truncated = finish == "length"
                u = d.get("usage") or {}
                self._count(u.get("prompt_tokens"), u.get("completion_tokens"))
        except HttpError as e:
            if e.status in (400, 404, 422):
                raise AiError(f"AI isteği reddedildi (HTTP {e.status}); model/parametre ayarlarını kontrol edin")
            raise AiInfraError(f"AI servisine ulaşılamadı: {e}")
        if truncated:
            raise AiError("model yanıtı token sınırında kesildi (yarım makale); AI_MAX_TOKENS değerini artırın")
        if not text.strip():
            raise AiError("model boş yanıt döndürdü")
        return text

    def complete_json(self, system: str, user: str, **kw) -> dict:
        return extract_json(self.complete(system, user, **kw))

    def _count(self, i, o):
        self.usage["calls"] += 1
        self.usage["input_tokens"] += int(i or 0)
        self.usage["output_tokens"] += int(o or 0)
