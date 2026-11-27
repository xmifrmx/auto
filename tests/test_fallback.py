"""Sağlayıcı zinciri ve AI'sız derlemeye otomatik geçiş testleri (sahte istemcilerle; gerçek servis testi DEĞİLDİR)."""
import json
import os
import shutil
import unittest

from src.ai_client import AiClient, AiError, AiInfraError, FallbackAiClient, build_ai_client
from src.config import load_settings
from src.http_client import HttpClient
from tests import fixtures as F
from tests.test_extractive import long_page
from tests.test_pipeline import CAT, PingFailAi, FailingAi, make_root, pipe


class Stub:
    """AiClient yerine geçen sahte sağlayıcı."""
    def __init__(self, model="m", *, fail=None, text="{}"):
        self.fail, self.text, self.calls, self.models = fail, text, 0, []
        self.cfg = {"model": model}
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}

    def complete(self, system, user, *, model=None, **kw):
        self.calls += 1
        self.models.append(model)
        if self.fail:
            raise self.fail
        return self.text

    def ping(self):
        if self.fail:
            raise self.fail


def chain(*stubs, review=("", "")):
    return FallbackAiClient([{"name": f"p{i}", "client": s, "review_model": review[i] if i < len(review) else ""}
                             for i, s in enumerate(stubs)], log=lambda *a: None)


class ChainTests(unittest.TestCase):
    def test_uses_primary_when_healthy(self):
        a, b = Stub("a"), Stub("b")
        c = chain(a, b)
        c.complete("s", "u")
        self.assertEqual((a.calls, b.calls), (1, 0))

    def test_infra_error_moves_to_next_and_primary_stays_dead_for_run(self):
        a, b = Stub("a", fail=AiInfraError("429")), Stub("b")
        c = chain(a, b)
        c.complete("s", "u")
        c.complete("s", "u")
        self.assertEqual((a.calls, b.calls), (1, 2))      # birincil bir kez denendi, sonra atlandı
        self.assertEqual(c.last_model, "b")

    def test_all_exhausted_raises_infra_error(self):
        c = chain(Stub(fail=AiInfraError("429")), Stub(fail=AiInfraError("429")))
        with self.assertRaises(AiInfraError):
            c.complete("s", "u")
        with self.assertRaises(AiInfraError):
            c.complete("s", "u")

    def test_content_error_does_not_switch_provider(self):
        a, b = Stub(fail=AiError("kesildi")), Stub()
        with self.assertRaises(AiError):
            chain(a, b).complete("s", "u")
        self.assertEqual(b.calls, 0)

    def test_review_model_mapping(self):
        a, b = Stub("a", fail=AiInfraError("429")), Stub("b")
        c = chain(a, b, review=("", "denetci-b"))
        c.complete("s", "u", model="denetci-a")
        self.assertEqual(a.models, ["denetci-a"])
        self.assertEqual(b.models, ["denetci-b"])

    def test_ping_skips_bad_provider(self):
        a, b = Stub(fail=AiError("404 model yok")), Stub()
        c = chain(a, b)
        c.ping()
        c.complete("s", "u")
        self.assertEqual((a.calls, b.calls), (0, 1))

    def test_ping_all_bad_raises(self):
        with self.assertRaises(AiInfraError):
            chain(Stub(fail=AiError("x")), Stub(fail=AiInfraError("y"))).ping()

    def test_usage_is_summed(self):
        a, b = Stub(), Stub()
        a.usage["calls"], b.usage["calls"] = 2, 3
        self.assertEqual(chain(a, b).usage["calls"], 5)


class BuilderTests(unittest.TestCase):
    def s(self, **fb):
        s = F.settings()
        s["ai"]["fallbacks"] = [{"name": "or", "provider": "openai", "base_url": "https://openrouter.ai/api/v1",
                                 "model": "x:free", "key_env": "OPENROUTER_API_KEY", "json_mode": False, **fb}]
        return s

    def http(self):
        return HttpClient("t", retries=0, pause=0)

    def test_no_fallbacks_returns_plain_client(self):
        c = build_ai_client(F.settings(), self.http(), {"AI_API_KEY": "k"})
        self.assertIsInstance(c, AiClient)

    def test_missing_fallback_key_is_skipped_not_error(self):
        c = build_ai_client(self.s(), self.http(), {"AI_API_KEY": "k"}, log=lambda *a: None)
        self.assertIsInstance(c, AiClient)

    def test_fallback_with_key_builds_chain_with_own_key_and_settings(self):
        c = build_ai_client(self.s(), self.http(), {"AI_API_KEY": "k1", "OPENROUTER_API_KEY": "k2"}, log=lambda *a: None)
        self.assertIsInstance(c, FallbackAiClient)
        second = c.entries[1]["client"]
        self.assertEqual((second.key, second.cfg["model"], second.cfg["json_mode"]), ("k2", "x:free", False))
        self.assertEqual(c.entries[0]["client"].key, "k1")

    def test_primary_key_still_required(self):
        from src.ai_client import AiConfigError
        with self.assertRaises(AiConfigError):
            build_ai_client(self.s(), self.http(), {"OPENROUTER_API_KEY": "k2"})


class ShippedSettingsTests(unittest.TestCase):
    def test_shipped_chain_is_keyless_github_models_first(self):
        s = load_settings(None, {})
        self.assertTrue(s["ai"]["fallback_extractive"])
        self.assertEqual(s["ai"]["base_url"], "https://models.github.ai/inference")
        self.assertTrue(s["ai"]["model"].lower().startswith("meta/llama"))
        self.assertGreater(s["ai"]["max_input_chars"], 0)
        # yalnızca yerleşik token (AI_API_KEY): GitHub Models üyeleri kurulur, isteğe bağlı Groq/OpenRouter atlanır
        c = build_ai_client(s, HttpClient("t", retries=0, pause=0), {"AI_API_KEY": "gh"}, log=lambda *a: None)
        self.assertIsInstance(c, FallbackAiClient)
        self.assertEqual(len(c.entries), 3)
        self.assertTrue(all("models.github.ai" in e["client"].base for e in c.entries))
        # isteğe bağlı anahtarlar eklenirse zincir uzar
        env = {"AI_API_KEY": "gh", "GROQ_API_KEY": "g", "OPENROUTER_API_KEY": "o"}
        c2 = build_ai_client(s, HttpClient("t", retries=0, pause=0), env, log=lambda *a: None)
        self.assertEqual(len(c2.entries), 5)


class PipelineFallbackTests(unittest.TestCase):
    def setUp(self):
        self.root = make_root()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def articles(self):
        with open(os.path.join(self.root, "data", "articles.json"), encoding="utf-8") as f:
            return json.load(f)["articles"]

    ENV_ON = {"AI_API_KEY": "k", "AI_FALLBACK_NONE": "true"}

    def test_ping_failure_falls_back_to_extractive_and_publishes_with_exit_0(self):
        p = pipe(self.root, ai=PingFailAi(), wiki=F.FakeWiki(long_page()), env=self.ENV_ON)
        self.assertEqual(p.run(only=CAT), 0)
        a = self.articles()
        self.assertEqual(len(a), 1)
        self.assertEqual((a[0]["mode"], a[0]["ai"]["provider"]), ("extractive", "none"))

    def test_mid_run_exhaustion_falls_back_and_publishes(self):
        p = pipe(self.root, ai=FailingAi(), wiki=F.FakeWiki(long_page()), env=self.ENV_ON)
        self.assertEqual(p.run(only=CAT), 0)
        self.assertEqual(self.articles()[0]["mode"], "extractive")

    def test_without_flag_behaviour_is_unchanged(self):
        p = pipe(self.root, ai=PingFailAi(), wiki=F.FakeWiki(long_page()), env={"AI_API_KEY": "k"})
        self.assertEqual(p.run(only=CAT), 1)
        self.assertEqual(self.articles(), [])

    def test_healthy_ai_is_not_replaced_by_extractive(self):
        p = pipe(self.root, ai=F.FakeAi(), env=self.ENV_ON)
        p.run(only=CAT)
        self.assertEqual(self.articles()[0]["mode"], "ai")

    def test_bool_env_parsing(self):
        self.assertTrue(load_settings(None, {"AI_FALLBACK_NONE": "evet"})["ai"]["fallback_extractive"])
        self.assertFalse(load_settings(None, {"AI_FALLBACK_NONE": "false"})["ai"]["fallback_extractive"])


if __name__ == "__main__":
    unittest.main()


class PromptBudgetTests(unittest.TestCase):
    """Ücretsiz katman 8k token giriş sınırı: istem bütçeye sığmalı, şema sonda kalmalı."""

    def engine(self, budget):
        from src.article_engine import ArticleEngine
        s = F.settings()
        s["ai"]["max_input_chars"] = budget
        return ArticleEngine(F.FakeAi(), s, lambda *a: None), s

    def dossier(self):
        d = F.dossier()
        d = dict(d)
        d["prompt_text"] = "\n\n".join(f"Bölüm {i}. " + "Kelime örneği cümlesi. " * 30 for i in range(80))
        return d

    def prompt(self, eng, **kw):
        return eng.build_user_prompt(dossier=self.dossier(), verification=F.verification(), category=F.CATEGORY if hasattr(F, "CATEGORY") else {"label": "L", "description": "D", "style": "S", "slug": "x"},
                                     image=F.image(), hints=kw.get("hints", {"openings": ["a" * 200] * 8, "closings": ["b" * 200] * 8, "titles": ["t" * 60] * 30}),
                                     feedback=kw.get("feedback"), previous=kw.get("previous"))

    def test_no_budget_keeps_old_behaviour(self):
        eng, s = self.engine(0)
        self.assertGreater(len(self.prompt(eng)), 16000)

    def test_budget_is_respected_and_schema_survives(self):
        from src.article_engine import SYSTEM_WRITER
        eng, s = self.engine(16000)
        p = self.prompt(eng)
        self.assertLessEqual(len(SYSTEM_WRITER) + len(p), 16000)
        self.assertTrue(p.rstrip().endswith("}"))
        self.assertIn("ÇIKTI ŞEMASI", p)

    def test_budget_with_retry_feedback_still_fits(self):
        from src.article_engine import SYSTEM_WRITER
        eng, s = self.engine(16000)
        prev = {"title": "T", "body": [{"type": "p", "text": "x" * 20000}]}
        p = self.prompt(eng, feedback=["sorun 1", "sorun 2"], previous=prev)
        self.assertLessEqual(len(SYSTEM_WRITER) + len(p), 16000)
        self.assertIn("sorun 1", p)

    def test_review_prompt_respects_budget(self):
        from src.article_engine import SYSTEM_REVIEWER
        eng, s = self.engine(16000)
        seen = {}

        class Cap:
            def complete_json(self_, system, user, **kw):
                seen["n"] = len(system) + len(user)
                return {"scores": {"factual": 90, "scientific": 90, "language": 90, "naturalness": 90, "originality": 90, "structure": 90},
                        "unsupported_claims": [], "issues": [], "verdict": "approve"}
        eng.ai = Cap()
        art = F.article()
        eng.review(article=art, dossier=self.dossier(), verification=F.verification())
        self.assertLessEqual(seen["n"], 16000 + 600)
