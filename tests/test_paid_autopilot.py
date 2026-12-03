"""Paid ads autopilot: verdicts, cap-checked scaling, pausing, A/B test trigger (fake accounts, no network).

python -m unittest tests.test_paid_autopilot -v
"""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from viral_scout.paid import autopilot, core


def camp(cid, spend, results, daily=5.0, running=True):
    return {"id": cid, "name": f"c{cid}", "running": running, "month_spend": spend, "results": results,
            "cost_per_result": round(spend / results, 2) if results else None, "daily_budget": daily,
            "budget_level": "campaign", "created": "2026-11-01T00:00:00+0000"}


class FakeMeta:
    def __init__(self):
        self.calls = []

    def set_status(self, acc, cid, active):
        self.calls.append(("status", cid, active))

    def set_daily_budget(self, acc, cid, usd):
        self.calls.append(("budget", cid, usd))


class Autopilot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = {"name": "biz", "paid": {"monthly_cap_usd": 500, "platforms": ["meta"], "accounts": {"meta": "act_1"},
                                            "autopilot": {"enabled": True, "target_cost_usd": 40, "tests": True}}}
        self.patch_dir = mock.patch.object(core, "folder", lambda: Path(self.tmp.name))
        self.patch_dir.start()

    def tearDown(self):
        self.patch_dir.stop()
        self.tmp.cleanup()

    def snap(self, *camps):
        return {"platforms": {"meta": {"ok": True, "currency": "USD", "month_spend": sum(c["month_spend"] for c in camps),
                                       "campaigns": list(camps)}}}

    def go(self, snap, **kw):
        fake, asked, sent = FakeMeta(), [], []
        with mock.patch("viral_scout.paid.cli.pull", lambda cfg, quiet=False: snap), \
                mock.patch.dict("viral_scout.paid.cli.MODS", {"meta": fake}):
            lines = autopilot.run(self.cfg, ask=lambda cfg, extra: asked.append(extra), send=lambda *a: sent.append(a),
                                  today=date(2026, 12, 1), **kw)
        return fake.calls, asked, lines

    def test_verdicts(self):
        a = autopilot.settings(self.cfg)
        self.assertEqual(autopilot.verdict(camp(1, 10, 0), a)[0], "wait")
        self.assertEqual(autopilot.verdict(camp(1, 90, 0), a)[0], "pause")
        self.assertEqual(autopilot.verdict(camp(1, 100, 1), a)[0], "pause")
        self.assertEqual(autopilot.verdict(camp(1, 50, 2), a)[0], "scale")
        self.assertEqual(autopilot.verdict(camp(1, 70, 2), a)[0], "keep")

    def test_zero_result_limit_for_short_tests(self):
        a = {**autopilot.settings(self.cfg), "zero_result_usd": 20}
        self.assertEqual(autopilot.verdict(camp(1, 19, 0), a)[0], "wait")        # below min_spend
        self.assertEqual(autopilot.verdict(camp(1, 21, 0), a)[0], "pause")       # $20+ and nothing
        self.assertEqual(autopilot.verdict(camp(1, 30, 1), a)[0], "keep")        # one result keeps it alive

    def test_pauses_a_loser_and_scales_a_winner_within_the_cap(self):
        calls, _, _ = self.go(self.snap(camp(1, 90, 0, daily=3), camp(2, 50, 2, daily=2)))
        self.assertIn(("status", 1, False), calls)
        self.assertIn(("budget", 2, 2.4), calls)
        self.assertTrue(any(e["action"] == "pause" and e["by"] == "autopilot" for e in core.read_log(self.cfg)))

    def test_one_raise_per_learning_period(self):
        core.log(self.cfg, "budget", "c2: $2.00 → $2.40/day", "autopilot", "meta", "2")   # raised just now
        calls, _, lines = self.go(self.snap(camp(2, 50, 2, daily=2.4)))
        self.assertFalse(any(c[0] == "budget" for c in calls))
        self.assertTrue(any("waiting 4 days" in l for l in lines))

    def test_no_raise_above_the_cap(self):
        calls, _, lines = self.go(self.snap(camp(2, 50, 2, daily=13)))   # $13→$15.6 × 31 days > the $500 cap
        self.assertFalse(any(c[0] == "budget" for c in calls))
        self.assertTrue(any("not raised" in l for l in lines))

    def test_asks_for_one_ab_test_when_there_is_room(self):
        _, asked, _ = self.go(self.snap())
        self.assertEqual(len(asked), 1)
        self.assertIn("A/B TEST", asked[0])

    def test_off_means_report_only(self):
        self.cfg["paid"]["autopilot"]["enabled"] = False
        calls, asked, lines = self.go(self.snap(camp(1, 90, 0)))
        self.assertEqual((calls, asked), ([], []))
        self.assertIn("report only", lines[0])


    def test_ad_verdicts_compare_siblings(self):
        a = autopilot.settings(self.cfg)
        c = camp(1, 30, 0)
        c["ads"] = [ad("a", 12, 2000, 40, lpv=20), ad("b", 12, 2000, 30, lpv=4), ad("c", 1, 200, 1, lpv=0)]
        v = autopilot.ad_verdicts(c, a)
        self.assertEqual(v["a"][0], "keep")              # $0.60 per page view: the best, never paused
        self.assertEqual(v["b"][0], "pause")             # $3.00 per page view > 2 × $0.60
        self.assertEqual(v["c"][0], "wait")              # 200 impressions: too early

    def test_ad_verdicts_leads_beat_page_views_and_ctr(self):
        a = autopilot.settings(self.cfg)
        c = camp(1, 60, 1)
        c["ads"] = [ad("a", 30, 3000, 10, lpv=5, results=1), ad("b", 30, 3000, 90, lpv=60)]
        v = autopilot.ad_verdicts(c, a)
        self.assertEqual(v["a"][0], "keep")              # the only lead wins over b's clicks and page views
        self.assertEqual(v["b"][0], "pause")

    def test_ad_verdicts_click_rate_when_nothing_else(self):
        a = autopilot.settings(self.cfg)
        c = camp(1, 10, 0)
        c["ads"] = [ad("a", 5, 1000, 20), ad("b", 5, 1000, 5), ad("solo", 0, 0, 0, running=False)]
        v = autopilot.ad_verdicts(c, a)
        self.assertEqual((v["a"][0], v["b"][0]), ("keep", "pause"))
        self.assertNotIn("solo", v)                       # paused ads aren't judged

    def test_one_running_ad_is_left_to_the_campaign(self):
        c = camp(1, 10, 0)
        c["ads"] = [ad("a", 10, 5000, 1)]
        self.assertEqual(autopilot.ad_verdicts(c, autopilot.settings(self.cfg))["a"][0], "keep")

    def test_run_pauses_the_weak_ad_not_the_campaign(self):
        c = camp(1, 15, 0)                                # campaign: wait ($15 < $20 min spend)
        c["ads"] = [ad("a", 10, 2000, 40, lpv=20), ad("b", 5, 2000, 10, lpv=1)]
        calls, _, lines = self.go(self.snap(c))
        self.assertIn(("status", "b", False), calls)
        self.assertNotIn(("status", 1, False), calls)
        self.assertTrue(any("ad · b: pause" in x for x in lines))


def ad(aid, spend, impressions, clicks, lpv=None, results=None, running=True):
    return {"id": aid, "title": aid, "running": running, "spend": spend, "impressions": impressions,
            "link_clicks": clicks, "landing_page_views": lpv, "results": results}


if __name__ == "__main__":
    unittest.main()
