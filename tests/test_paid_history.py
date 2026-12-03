"""Ad history: every ad kept after it stops, deleted ones included, owner notes kept across pulls.

python -m unittest tests.test_paid_history -v
"""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from viral_scout.paid import core, history


def snap(ads, gone=()):
    return {"platforms": {"meta": {"ok": True, "campaigns": [{"id": "c1", "name": "lights", "objective": "OUTCOME_TRAFFIC", "ads": ads}],
                                   "gone_ads": list(gone)}}}


def ad(aid, spend, imp, lpv=0, res=0, status="ACTIVE", **kw):
    return {"id": aid, "name": aid, "title": f"title {aid}", "body": "line one\nline two", "status": status,
            "lifetime": {"spend": spend, "impressions": imp, "link_clicks": imp // 50, "landing_page_views": lpv, "results": res}, **kw}


class History(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(core, "folder", lambda: Path(self.tmp.name))
        self.p.start()
        self.cfg = {"name": "biz"}

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_keeps_stopped_and_deleted_ads_and_notes(self):
        history.update(self.cfg, snap([ad("a", 10, 1000, lpv=10), ad("b", 20, 1000, res=2)]), today=date(2026, 12, 1))
        self.assertTrue(history.note(self.cfg, "a", "ugly for ads"))
        # next pull: a is gone from the campaign view but comes back as a deleted ad; b is still there
        history.update(self.cfg, snap([ad("b", 30, 2000, res=3)], gone=[{**ad("a", 10, 1000, lpv=10, status="DELETED"),
                                                                          "campaign_id": "c1", "campaign": "lights"}]),
                       today=date(2026, 12, 5))
        h = history.load(self.cfg)
        self.assertEqual(h["a"]["status"], "DELETED")
        self.assertEqual(h["a"]["note"], "ugly for ads")
        self.assertEqual(h["a"]["first_seen"], "2026-12-01")
        self.assertEqual(h["b"]["totals"]["spend"], 30)

    def test_summary_puts_the_cheapest_lead_first(self):
        history.update(self.cfg, snap([ad("pricey", 100, 5000, res=1), ad("cheap", 30, 2000, res=3), ad("none", 5, 300)]))
        text = history.summary(self.cfg)
        self.assertLess(text.index("title cheap"), text.index("title pricey"))
        self.assertLess(text.index("title pricey"), text.index("title none"))
        self.assertIn("($10.00 each)", text)

    def test_tags_auto_manual_and_by_tag(self):
        ads = [ad(f"l{i}", 10, 1500, lpv=10, res=i % 2, body="Skip the ladder. Holiday lights from $199, takedown is free.") for i in range(6)]
        ads += [ad(f"g{i}", 20, 1500, lpv=4, body="Black grout? Free quote by photo.") for i in range(4)]
        history.update(self.cfg, snap(ads))
        h = history.load(self.cfg)
        self.assertIn("service:lights", h["l0"]["tags"])
        self.assertIn("offer:free-takedown", h["l0"]["tags"])
        self.assertNotIn("service:lights", h["g0"]["tags"])
        self.assertEqual(history.tag(self.cfg, "g0", ["+offer:photo-quote", "-offer:free-quote"]).count("offer:free-quote"), 0)
        text = history.by_tag(history.load(self.cfg))
        self.assertIn("By tag (10 ads", text)
        self.assertLess(text.index("service:lights"), text.index("service:grout"))   # lights brought leads, grout none

    def test_by_tag_waits_for_enough_ads(self):
        history.update(self.cfg, snap([ad("a", 10, 5000, res=1)]))
        self.assertIn("waits for 10 ads", history.by_tag(history.load(self.cfg)))

    def test_unknown_ad_note_is_refused(self):
        self.assertFalse(history.note(self.cfg, "nope", "x"))


if __name__ == "__main__":
    unittest.main()
