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
        payload = None
        for _ in range(3):      # bazı yeni OpenAI modelleri max_tokens/temperature yerine farklı parametre ister
            try:
                if self.provider == "anthropic":
                    base = "https://api.anthropic.com/v1" if "api.openai.com" in self.base else self.base
                    d = self.http.post_json(base + "/messages", {
                        "model": model, "max_tokens": mt, "temperature": temp, "system": system,
                        "messages": [{"role": "user", "content": user}]},
                        headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"}, **kw)
                    text = "".join(b.get("text", "") for b in d.get("content") or [] if b.get("type") == "text")
                    truncated = d.get("stop_reason") == "max_tokens"
                    u = d.get("usage") or {}
                    self._count(u.get("input_tokens"), u.get("output_tokens"))
                else:
                    if payload is None:
                        payload = {"model": model, "temperature": temp, "max_tokens": mt,
                                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
                        if jm:
                            payload["response_format"] = {"type": "json_object"}
                    d = self.http.post_json(f"{self.base}/chat/completions", payload,
                                            headers={"Authorization": f"Bearer {self.key}"}, **kw)
                    choice = (d.get("choices") or [{}])[0]
                    text = (choice.get("message") or {}).get("content") or ""
                    truncated = choice.get("finish_reason") == "length"
                    u = d.get("usage") or {}
                    self._count(u.get("prompt_tokens"), u.get("completion_tokens"))
                break
            except HttpError as e:
                msg = str(e)
                if self.provider == "openai" and payload is not None and e.status == 400:
                    if "max_completion_tokens" in msg and "max_tokens" in payload:
                        payload["max_completion_tokens"] = payload.pop("max_tokens")
                        continue
                    if "temperature" in msg and "temperature" in payload:
                        payload.pop("temperature")
                        continue
                if e.status in (400, 404, 422):
                    raise AiError(f"AI isteği reddedildi (HTTP {e.status}); model/parametre ayarlarını kontrol edin: {msg[-220:]}")
                hint = ""
                if e.status == 429:
                    hint = " [429: hesapta kredi/kota yok ya da istek sınırı aşıldı; sağlayıcı panelinden faturalandırma ve limitleri kontrol edin]"
                elif e.status in (401, 403):
                    hint = " [yetki hatası: AI_API_KEY geçersiz ya da bu modele erişim yok]"
                raise AiInfraError(f"AI servisine ulaşılamadı: {msg}{hint}")
        else:
            raise AiError("AI isteği parametre uyumsuzluğu nedeniyle tamamlanamadı")
        if truncated:
            raise AiError("model yanıtı token sınırında kesildi (yarım makale); AI_MAX_TOKENS değerini artırın")
        if not text.strip():
            raise AiError("model boş yanıt döndürdü")
        return text

    def ping(self) -> None:
        """Çok küçük bir istekle anahtarı, modeli ve kotayı doğrular (başarısızsa hızlıca durmak için)."""
        self.complete("Kısa yanıt ver.", "Yalnızca 'tamam' yaz.", max_tokens=16, temperature=0, json_mode=False)

    def complete_json(self, system: str, user: str, **kw) -> dict:
        return extract_json(self.complete(system, user, **kw))

    def _count(self, i, o):
        self.usage["calls"] += 1
        self.usage["input_tokens"] += int(i or 0)
        self.usage["output_tokens"] += int(o or 0)


class FallbackAiClient:
    """Sağlayıcı zinciri: birincil + yedekler (ör. Groq -> Groq başka model -> OpenRouter).

    Bir sağlayıcı altyapı hatası verirse (429 kota, 401/403, 5xx, ağ) o çalışma boyunca devre dışı bırakılır ve sıradaki
    denenir. Hepsi tükenirse AiInfraError atılır (pipeline AI'sız derlemeye geçebilir). İçerik hataları (AiError)
    zincire girmez: aynı makale için yeniden denenir. Her çalışmada zincir yeniden kurulur; kota sıfırlanınca birincil
    sağlayıcı otomatik olarak yeniden kullanılır.
    """

    def __init__(self, entries: list, log=print):
        # entries: [{"name": str, "client": AiClient, "review_model": str}]
        if not entries:
            raise AiConfigError("sağlayıcı zinciri boş")
        self.entries, self.log = entries, log
        self.dead: set[int] = set()
        self.last_model = ""

    @property
    def usage(self) -> dict:
        tot = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        for e in self.entries:
            for k in tot:
                tot[k] += int(e["client"].usage.get(k, 0))
        return tot

    def _alive(self):
        return [(i, e) for i, e in enumerate(self.entries) if i not in self.dead]

    def _kill(self, i: int, err: Exception) -> None:
        self.dead.add(i)
        self.log(f"::warning::AI sağlayıcısı devre dışı ({self.entries[i]['name']}): {str(err)[:160]}")

    def complete(self, system: str, user: str, *, model: str | None = None, **kw) -> str:
        last = None
        for i, e in self._alive():
            # model verilmişse (denetçi çağrısı): birincilde o model, yedeklerde kendi denetçi/varsayılan modelleri
            m = model if i == 0 else ((e.get("review_model") or None) if model else None)
            try:
                text = e["client"].complete(system, user, model=m, **kw)
                self.last_model = m or e["client"].cfg["model"]
                return text
            except AiInfraError as err:
                last = err
                self._kill(i, err)
        raise AiInfraError(f"tüm AI sağlayıcıları tükendi/erişilemiyor: {last}" if last else "kullanılabilir AI sağlayıcısı yok")

    def complete_json(self, system: str, user: str, **kw) -> dict:
        return extract_json(self.complete(system, user, **kw))

    def ping(self) -> None:
        """İlk çalışan sağlayıcıyı bulur; bozuk/kotası bitmiş olanları devre dışı bırakır."""
        last = None
        for i, e in self._alive():
            try:
                e["client"].ping()
                return
            except AiError as err:      # AiInfraError de AiError alt sınıfı
                last = err
                self._kill(i, err)
        raise AiInfraError(f"tüm AI sağlayıcıları tükendi/erişilemiyor: {last}" if last else "kullanılabilir AI sağlayıcısı yok")


def build_ai_client(settings: dict, http: HttpClient, env: dict, log=print):
    """Ayarda `ai.fallbacks` yoksa tek AiClient (eski davranış); varsa FallbackAiClient döndürür.

    Her yedek: {"name", "provider", "base_url", "model", "review_model", "json_mode", "key_env"}. key_env boşsa
    AI_API_KEY kullanılır. Anahtarı tanımlı olmayan yedek atlanır (hata değildir).
    """
    primary = AiClient(settings, http, env)
    fallbacks = list(settings["ai"].get("fallbacks") or [])
    if not fallbacks:
        return primary
    entries = [{"name": f"{primary.provider}:{primary.cfg['model']}", "client": primary,
                "review_model": settings["ai"].get("review_model") or ""}]
    for fb in fallbacks:
        key_env = (fb.get("key_env") or "AI_API_KEY").strip()
        if not (env.get(key_env) or "").strip():
            log(f"::notice::yedek AI atlandı ({fb.get('name') or fb.get('model')}): {key_env} tanımlı değil")
            continue
        cfg = {**settings["ai"], **{k: v for k, v in fb.items() if k not in ("name", "key_env", "review_model") and v not in (None, "")}}
        cfg["fallbacks"] = []
        sub_env = {**env, "AI_API_KEY": env[key_env]}
        try:
            client = AiClient({**settings, "ai": cfg}, http, sub_env)
        except AiConfigError as e:
            log(f"::warning::yedek AI atlandı ({fb.get('name') or fb.get('model')}): {e}")
            continue
        entries.append({"name": fb.get("name") or f"{client.provider}:{cfg['model']}", "client": client,
                        "review_model": fb.get("review_model") or ""})
    return FallbackAiClient(entries, log) if len(entries) > 1 else primary
