"""Kategori başına günlük kota testleri (mantık testi; gerçek servis çağrılmaz)."""
import os
import shutil
import unittest
from collections import Counter
from unittest import mock

from src import pipeline as P
from tests.test_pipeline import NOW, make_root, pipe


class QuotaTests(unittest.TestCase):
    def setUp(self):
        self.root = make_root()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_quota(self, env, **kw):
        p = pipe(self.root, env=env)
        n = [0]

        def fake_process(cat, cand):
            n[0] += 1
            p.arts.append({"category": cat["slug"], "pub": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "date": NOW.strftime("%Y-%m-%d"), "guid": f"g{n[0]}", "pageid": n[0]})
            p.stats["published"] += 1
            return "published"

        cand = lambda *a, **k: [{"title": "T", "pageid": 1, "length": 99999, "source": ""}]
        with mock.patch.object(p, "process", side_effect=fake_process), \
                mock.patch.object(P.topic_discovery, "discover", side_effect=cand):
            p.generate(kw.get("limit"), kw.get("only"))
        return p

    def test_two_per_category_per_day_with_enough_run_capacity(self):
        p = self.run_quota({"AI_API_KEY": "k", "ARTICLES_PER_RUN": "200", "DAILY_LIMIT": "1000", "PER_CATEGORY_DAILY": "2"})
        cnt = Counter(a["category"] for a in p.arts)
        self.assertEqual(len(cnt), len(p.cats))
        self.assertTrue(all(v == 2 for v in cnt.values()), cnt)

    def test_one_per_category_per_day_covers_every_category(self):
        p = self.run_quota({"AI_API_KEY": "k", "ARTICLES_PER_RUN": "1000", "PER_CATEGORY_DAILY": "1"})
        cnt = Counter(a["category"] for a in p.arts)
        self.assertEqual(len(cnt), len(p.cats))          # her kategori için en az bir makale
        self.assertTrue(all(v == 1 for v in cnt.values()), cnt)

    def test_never_more_than_quota_per_category(self):
        p = self.run_quota({"AI_API_KEY": "k", "ARTICLES_PER_RUN": "100", "DAILY_LIMIT": "1000", "PER_CATEGORY_DAILY": "2"})
        self.assertLessEqual(max(Counter(a["category"] for a in p.arts).values()), 2)

    def test_small_run_spreads_over_categories_first(self):
        p = self.run_quota({"AI_API_KEY": "k", "ARTICLES_PER_RUN": "5"})
        cnt = Counter(a["category"] for a in p.arts)
        self.assertEqual((len(p.arts), len(cnt)), (5, 5))

    def test_explicit_zero_daily_limit_still_disables_generation(self):
        p = self.run_quota({"AI_API_KEY": "k", "DAILY_LIMIT": "0"})
        self.assertEqual(p.arts, [])

    def test_quota_disabled_keeps_single_pass_behavior(self):
        p = self.run_quota({"AI_API_KEY": "k", "ARTICLES_PER_RUN": "100", "PER_CATEGORY_DAILY": "0"})
        self.assertEqual(len(p.arts), len(p.cats))


if __name__ == "__main__":
    unittest.main()
