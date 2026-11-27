"""Uzun makale: çok parçalı yazım ve parçalı denetim testleri (sahte AI; gerçek servis testi DEĞİLDİR)."""
import copy
import unittest

from src.article_engine import ArticleEngine, ArticleFormatError, split_text, target_range
from tests import fixtures as F


def small_ai_settings(**art):
    s = F.settings()
    s["ai"].update(max_tokens=4000, max_input_chars=16000)
    s["article"].update(min_words=700, max_words=4000, max_parts=3, **art)
    return s


def big_dossier(words=15000):
    d = copy.deepcopy(F.dossier())
    d["word_count"] = words
    d["prompt_text"] = "\n\n".join(f"Paragraf {i} " + "kelime " * 120 for i in range(120))
    return d


class ScriptedAi:
    def __init__(self, dup_heading=False):
        self.calls, self.dup = [], dup_heading
        self.n = 0

    def complete_json(self, system, user, **kw):
        if "denetçi" in system:
            self.calls.append("review")
            r = copy.deepcopy(F.REVIEW)
            return r
        self.calls.append("write")
        if "şimdi" in user and "parçayı yazıyorsun" in user:
            self.n += 1
            head = "Bölüm A" if self.dup else f"Yeni bölüm {self.n}"
            return {"body": [{"type": "h2", "text": head}, {"type": "p", "text": "Yeni bilgi " * 40}]}
        return copy.deepcopy(F.article())


class LongFormTests(unittest.TestCase):
    def kw(self, d):
        return dict(dossier=d, verification=F.verification(), category={"label": "K", "description": "d", "style": "s"},
                    image=F.image(), hints={}, feedback=None, previous=None)

    def test_plan_single_part_when_model_fits(self):
        s = F.settings(article__max_parts=1)                  # max_parts=1: eski tek çağrılı davranış
        self.assertEqual(ArticleEngine(ScriptedAi(), s).plan_parts(big_dossier())[0], 1)
        self.assertEqual(ArticleEngine(ScriptedAi(), F.settings()).plan_parts(big_dossier(1800))[0], 1)

    def test_plan_multiple_parts_for_small_output_limit(self):
        e = ArticleEngine(ScriptedAi(), small_ai_settings())
        n, per = e.plan_parts(big_dossier())
        self.assertGreaterEqual(n, 2)
        self.assertLessEqual(n, 3)
        self.assertLessEqual(per, 1565)

    def test_small_source_stays_single_part(self):
        e = ArticleEngine(ScriptedAi(), small_ai_settings())
        self.assertEqual(e.plan_parts(big_dossier(1800))[0], 1)

    def test_multi_part_merges_bodies(self):
        ai = ScriptedAi()
        e = ArticleEngine(ai, small_ai_settings(), log=lambda *a: None)
        art = e.write(**self.kw(big_dossier()))
        heads = [b["text"] for b in art["body"] if b["type"] == "h2"]
        self.assertGreater(ai.calls.count("write"), 1)
        self.assertTrue(any(h.startswith("Yeni bölüm") for h in heads))
        self.assertEqual(len(heads), len(set(heads)))

    def test_duplicate_heading_in_continuation_is_rejected(self):
        e = ArticleEngine(ScriptedAi(dup_heading=True), small_ai_settings(), log=lambda *a: None)
        with self.assertRaises(ArticleFormatError):
            e.write(**self.kw(big_dossier()))

    def test_long_article_review_is_chunked_and_merged(self):
        ai = ScriptedAi()
        e = ArticleEngine(ai, small_ai_settings(), log=lambda *a: None)
        art = copy.deepcopy(F.article())
        art["body"] = art["body"] + [{"type": "p", "text": "Uzun paragraf. " * 400} for _ in range(6)]
        rv = e.review(article=art, dossier=big_dossier(), verification=F.verification())
        self.assertGreater(ai.calls.count("review"), 1)
        self.assertEqual(rv["verdict"], "approve")
        self.assertTrue(all(0 <= v <= 100 for v in rv["scores"].values()))

    def test_short_article_review_is_single_call(self):
        ai = ScriptedAi()
        e = ArticleEngine(ai, small_ai_settings())
        e.review(article=F.article(), dossier=F.dossier(), verification=F.verification())
        self.assertEqual(ai.calls.count("review"), 1)

    def test_target_range_consistent(self):
        for sw in (500, 1500, 4000, 8000, 20000):
            for cap in (None, 800, 1565):
                lo, hi = target_range(sw, 700, 4000, cap)
                self.assertLessEqual(lo, hi)
                self.assertGreaterEqual(lo, 700)

    def test_split_text_covers_everything(self):
        t = "\n\n".join(f"p{i} " + "x" * 50 for i in range(30))
        parts = split_text(t, 3)
        self.assertEqual(len(parts), 3)
        self.assertEqual("\n\n".join(parts), t)


if __name__ == "__main__":
    unittest.main()
