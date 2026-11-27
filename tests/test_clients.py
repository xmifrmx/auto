import io
import json
import urllib.error
import unittest

from src.ai_client import AiClient, AiConfigError, AiError, AiInfraError, extract_json
from src.http_client import BudgetExceeded, HttpClient, HttpError, safe_url
from src.wikipedia_api import WikipediaClient, WikiError
from tests import fixtures as F


class Resp:
    def __init__(self, body, status=200, headers=None):
        self.body, self.status, self.headers = body if isinstance(body, bytes) else json.dumps(body).encode(), status, headers or {}

    def read(self):
        return self.body

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Opener:
    """Sıralı yanıt/istisna döndüren sahte urllib açıcı."""
    def __init__(self, *items):
        self.items, self.requests = list(items), []

    def __call__(self, req, timeout=None):
        self.requests.append((req.full_url, req.get_method(), req.data, dict(req.header_items())))
        it = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(it, Exception):
            raise it
        return it


def http_error(code, retry_after=None):
    h = {"Retry-After": str(retry_after)} if retry_after else {}
    return urllib.error.HTTPError("http://x", code, "err", h, io.BytesIO(b""))


def client(opener, **kw):
    sleeps = []
    c = HttpClient("test-agent (contact)", opener=opener, sleep=sleeps.append, pause=0, **kw)
    c.sleeps = sleeps
    return c


class HttpTests(unittest.TestCase):
    def test_retries_transient_then_succeeds_and_honors_retry_after(self):
        op = Opener(http_error(503, retry_after=7), urllib.error.URLError("boom"), Resp({"ok": 1}))
        c = client(op)
        self.assertEqual(c.get_json("https://x/api"), {"ok": 1})
        self.assertEqual(len(op.requests), 3)
        self.assertIn(7, c.sleeps)

    def test_permanent_error_not_retried(self):
        op = Opener(http_error(404))
        with self.assertRaises(HttpError) as cm:
            client(op).get_json("https://x/api")
        self.assertEqual(cm.exception.status, 404)
        self.assertFalse(cm.exception.transient)
        self.assertEqual(len(op.requests), 1)

    def test_gives_up_after_retries_no_infinite_loop(self):
        op = Opener(http_error(500))
        with self.assertRaises(HttpError) as cm:
            client(op, retries=2).get_json("https://x/api")
        self.assertTrue(cm.exception.transient)
        self.assertEqual(len(op.requests), 3)

    def test_request_budget_enforced(self):
        c = client(Opener(Resp({"a": 1})), max_requests=2)
        c.get_json("https://x/1")
        c.get_json("https://x/2")
        with self.assertRaises(BudgetExceeded):
            c.get_json("https://x/3")

    def test_user_agent_sent_and_secrets_masked(self):
        op = Opener(Resp({"a": 1}))
        client(op).get_json("https://x/api", params={"q": "ş"})
        self.assertEqual(op.requests[0][3]["User-agent"], "test-agent (contact)")
        self.assertNotIn("SECRET", safe_url("https://x/api?key=SECRET&q=1"))

    def test_invalid_json_is_transient_error(self):
        with self.assertRaises(HttpError):
            client(Opener(Resp(b"<html>nope</html>"))).get_json("https://x")

    def test_head_ok_falls_back_to_ranged_get(self):
        op = Opener(http_error(405), Resp(b"x", status=206, headers={"Content-Type": "image/jpeg"}))
        r = client(op).head_ok("https://x/a.jpg")
        self.assertTrue(r["ok"])
        self.assertEqual(r["content_type"], "image/jpeg")
        self.assertEqual(op.requests[1][1], "GET")


class WikipediaTests(unittest.TestCase):
    def wiki(self, *items):
        return WikipediaClient(client(Opener(*items)), lang="tr", sleep=lambda s: None, log=lambda *a: None)

    def router(self, fn):
        """URL'ye göre yanıt üreten sahte açıcı; istekleri kaydeder."""
        class R:
            requests = []

            def __call__(self, req, timeout=None):
                self.requests.append(req.full_url)
                return Resp(fn(req.full_url))
        r = R()
        r.requests = []
        return WikipediaClient(client(r), lang="tr", sleep=lambda s: None, log=lambda *a: None), r

    def test_page_text_and_lists_fetched_separately_with_continuation(self):
        def fn(url):
            if "prop=extracts" in url:
                return {"query": {"pages": [{"pageid": 1, "title": "A", "extract": "Giriş\n== Bölüm ==\nmetin", "fullurl": "u", "length": 99,
                                             "revisions": [{"revid": 5, "timestamp": "t"}], "langlinks": [{"lang": "en", "title": "A en"}]}]}}
            if "prop=categories" in url:
                if "clcontinue" in url:
                    return {"query": {"pages": [{"pageid": 1, "title": "A", "categories": [{"title": "Kategori:Y"}]}]}}
                return {"query": {"pages": [{"pageid": 1, "title": "A", "categories": [{"title": "Kategori:X"}]}]},
                        "continue": {"clcontinue": "c1", "continue": "||"}}
            if "prop=extlinks" in url:
                return {"query": {"pages": [{"pageid": 1, "title": "A", "extlinks": [{"url": "https://k.org/1"}, {"url": "https://k.org/1"}]}]}}
            return {"query": {"pages": [{"pageid": 1, "title": "A", "images": [{"title": "Dosya:x.jpg"}]}]}}
        w, r = self.router(fn)
        page = w.fetch_page("A")
        self.assertEqual(page["text"], "Giriş\n== Bölüm ==\nmetin")
        self.assertEqual(page["categories"], ["Kategori:X", "Kategori:Y"])
        self.assertEqual(page["external_links"], ["https://k.org/1"])
        self.assertEqual((page["revid"], page["en_title"], page["images"]), (5, "A en", ["Dosya:x.jpg"]))
        self.assertEqual(len(r.requests), 5)          # metin + 3 liste (kategori 2 istek)
        self.assertTrue(all("extract" not in u for u in r.requests[1:]))   # metin liste isteklerinde yeniden istenmez

    def test_server_repeating_same_extract_does_not_duplicate_or_loop(self):
        """Canlı çalışmada görülen hata: devam belirteci sınırı aşılıyordu."""
        n = {"i": 0}

        def fn(url):
            if "prop=extracts" not in url:
                return {"query": {"pages": [{"pageid": 1, "title": "A"}]}}
            n["i"] += 1
            return {"query": {"pages": [{"pageid": 1, "title": "A", "extract": "Aynı metin " * 50, "revisions": [{"revid": 1}]}]},
                    "continue": {"excontinue": n["i"], "continue": "||"}}
        w, r = self.router(fn)
        page = w.fetch_page("A")
        self.assertEqual(page["text"], "Aynı metin " * 50)
        self.assertLessEqual(len(r.requests), 6)

    def test_identical_continue_token_breaks_loop(self):
        def fn(url):
            return {"query": {"pages": [{"pageid": 1, "title": "A", "categories": [{"title": "K"}]}]},
                    "continue": {"clcontinue": "ayni", "continue": "||"}}
        w, r = self.router(fn)
        w.query_all({"action": "query", "titles": "A", "prop": "categories"})
        self.assertLessEqual(len(r.requests), 3)

    def test_distinct_extract_chunks_are_still_joined(self):
        def fn(url):
            if "excontinue=1" in url:
                return {"query": {"pages": [{"pageid": 1, "title": "A", "extract": "ikinci parça"}]}}
            return {"query": {"pages": [{"pageid": 1, "title": "A", "extract": "birinci parça "}]},
                    "continue": {"excontinue": 1, "continue": "||"}}
        w, _ = self.router(fn)
        got = w.query_all({"action": "query", "titles": "A", "prop": "extracts"})
        self.assertEqual(got[1]["extract"], "birinci parça ikinci parça")

    def test_continuation_has_hard_limit(self):
        loop = {"query": {"pages": [{"pageid": 1, "title": "A", "extract": "x"}]}, "continue": {"excontinue": 1, "continue": "||"}}
        w = self.wiki(Resp(loop))
        w.fetch_page("A")
        self.assertLessEqual(len(w.http.open.requests), 45)

    def test_missing_page_raises(self):
        w = self.wiki(Resp({"query": {"pages": [{"title": "Yok", "missing": True}]}}))
        with self.assertRaises(WikiError):
            w.fetch_page("Yok")

    def test_api_error_and_maxlag_retry(self):
        w = self.wiki(Resp({"error": {"code": "maxlag", "info": "x"}}), Resp({"query": {"pages": []}}))
        self.assertEqual(w.api({"action": "query"}), {"query": {"pages": []}})
        with self.assertRaises(WikiError):
            self.wiki(Resp({"error": {"code": "badtitle", "info": "x"}})).api({"action": "query"})

    def test_search_paginates(self):
        a = {"query": {"search": [{"title": "A", "pageid": 1}] * 50}, "continue": {"sroffset": 50}}
        b = {"query": {"search": [{"title": "B", "pageid": 2}] * 10}}
        res = self.wiki(Resp(a), Resp(b)).search("x", limit=60)
        self.assertEqual(len(res), 60)

    def test_page_infos_flags(self):
        d = {"query": {"pages": [
            {"pageid": 1, "title": "Anlam", "pageprops": {"disambiguation": ""}, "length": 10, "revisions": [{"revid": 2}]},
            {"pageid": 2, "title": "Yön", "redirect": True, "length": 5},
            {"title": "Yok", "missing": True}]}}
        r = self.wiki(Resp(d)).page_infos(["Anlam", "Yön", "Yok"])
        self.assertTrue(r["Anlam"]["disambiguation"])
        self.assertTrue(r["Yön"]["redirect"])
        self.assertTrue(r["Yok"]["missing"])


class AiTests(unittest.TestCase):
    ENV = {"AI_API_KEY": "sk-test-123"}

    def ai(self, provider, *items, env=None):
        s = F.settings()
        s["ai"]["provider"] = provider
        s["ai"]["retries"] = 0
        return AiClient(s, client(Opener(*items)), env or self.ENV)

    def test_missing_key_raises_config_error_no_fake_content(self):
        with self.assertRaises(AiConfigError):
            AiClient(F.settings(), client(Opener(Resp({}))), {})
        with self.assertRaises(AiConfigError):
            AiClient(F.settings(), client(Opener(Resp({}))), {"AI_API_KEY": "  "})

    def test_unknown_provider_and_insecure_url_rejected(self):
        s = F.settings()
        s["ai"]["provider"] = "xyz"
        with self.assertRaises(AiConfigError):
            AiClient(s, client(Opener(Resp({}))), self.ENV)
        s = F.settings()
        s["ai"]["base_url"] = "http://evil.example.com/v1"
        with self.assertRaises(AiConfigError):
            AiClient(s, client(Opener(Resp({}))), self.ENV)

    def test_openai_request_shape_and_json_parse(self):
        resp = {"choices": [{"message": {"content": "```json\n{\"a\": 1}\n```"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
        ai = self.ai("openai", Resp(resp))
        self.assertEqual(ai.complete_json("sys", "user"), {"a": 1})
        url, method, data, hdrs = ai.http.open.requests[0]
        self.assertTrue(url.endswith("/chat/completions"))
        self.assertEqual(hdrs["Authorization"], "Bearer sk-test-123")
        self.assertNotIn("sk-test-123", url)
        body = json.loads(data)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(ai.usage["output_tokens"], 5)

    def test_anthropic_request_shape(self):
        resp = {"content": [{"type": "text", "text": "{\"b\": 2}"}], "stop_reason": "end_turn", "usage": {"input_tokens": 3, "output_tokens": 4}}
        ai = self.ai("anthropic", Resp(resp))
        self.assertEqual(ai.complete_json("sys", "user", model="claude-x"), {"b": 2})
        url, _, data, hdrs = ai.http.open.requests[0]
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(hdrs["X-api-key"], "sk-test-123")
        self.assertEqual(json.loads(data)["system"], "sys")

    def test_truncated_response_detected(self):
        r1 = {"choices": [{"message": {"content": "{\"a\": "}, "finish_reason": "length"}]}
        with self.assertRaises(AiError) as cm:
            self.ai("openai", Resp(r1)).complete_json("s", "u")
        self.assertIn("kesildi", str(cm.exception))
        r2 = {"content": [{"type": "text", "text": "{"}], "stop_reason": "max_tokens"}
        with self.assertRaises(AiError):
            self.ai("anthropic", Resp(r2)).complete_json("s", "u")

    def test_invalid_empty_and_incomplete_json_detected(self):
        for text in ("", "düz metin", "{\"a\": 1", "[1,2]", "{\"a\": }"):
            r = {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}
            with self.subTest(text):
                with self.assertRaises(AiError):
                    self.ai("openai", Resp(r)).complete_json("s", "u")

    def test_429_gives_actionable_hint_and_body_reason_without_key(self):
        err = urllib.error.HTTPError("http://x", 429, "e", {}, io.BytesIO(
            b'{"error": {"message": "You exceeded your current quota. key sk-proj-ABCDEF123456", "type": "insufficient_quota"}}'))
        with self.assertRaises(AiInfraError) as cm:
            self.ai("openai", err).complete("s", "u")
        msg = str(cm.exception)
        self.assertIn("kredi/kota", msg)
        self.assertIn("exceeded your current quota", msg)
        self.assertNotIn("ABCDEF123456", msg)

    def test_new_openai_models_param_fallback(self):
        e1 = urllib.error.HTTPError("http://x", 400, "e", {}, io.BytesIO(
            b'{"error": {"message": "Unsupported parameter: max_tokens is not supported with this model. Use max_completion_tokens instead."}}'))
        e2 = urllib.error.HTTPError("http://x", 400, "e", {}, io.BytesIO(
            b'{"error": {"message": "Unsupported value: temperature does not support 0.6 with this model."}}'))
        ok = {"choices": [{"message": {"content": "{\"a\": 1}"}, "finish_reason": "stop"}]}
        ai = self.ai("openai", e1, e2, Resp(ok))
        self.assertEqual(ai.complete_json("s", "u"), {"a": 1})
        last = json.loads(ai.http.open.requests[-1][2])
        self.assertIn("max_completion_tokens", last)
        self.assertNotIn("max_tokens", last)
        self.assertNotIn("temperature", last)

    def test_wrong_model_is_content_error_with_reason(self):
        err = urllib.error.HTTPError("http://x", 404, "e", {}, io.BytesIO(b'{"error": {"message": "The model xyz does not exist"}}'))
        with self.assertRaises(AiError) as cm:
            self.ai("openai", err).complete("s", "u")
        self.assertIn("does not exist", str(cm.exception))

    def test_ping_makes_one_tiny_request(self):
        ok = {"choices": [{"message": {"content": "tamam"}, "finish_reason": "stop"}]}
        ai = self.ai("openai", Resp(ok))
        ai.ping()
        body = json.loads(ai.http.open.requests[0][2])
        self.assertEqual(body["max_tokens"], 16)
        self.assertNotIn("response_format", body)

    def test_auth_and_server_failures_are_infra_errors(self):
        with self.assertRaises(AiInfraError):
            self.ai("openai", http_error(401)).complete("s", "u")
        with self.assertRaises(AiInfraError):
            self.ai("openai", http_error(500)).complete("s", "u")
        with self.assertRaises(AiError) as cm:
            self.ai("openai", http_error(400)).complete("s", "u")
        self.assertNotIsInstance(cm.exception, AiInfraError)

    def test_extract_json_handles_prose_and_braces_in_strings(self):
        self.assertEqual(extract_json('Tamam:\n{"a": "x } y", "b": {"c": 1}}\nbitti'), {"a": "x } y", "b": {"c": 1}})


if __name__ == "__main__":
    unittest.main()
