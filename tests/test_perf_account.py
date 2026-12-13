"""Account-level daily stats (perf/account.py): Facebook page insights parsing, storage, summary and findings."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from viral_scout.perf import account as A


class FakeResp:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def fb_api(views_by_day, paid_by_day, posts):
    """A fake Graph API: daily page metrics, the is_from_ads breakdown, published posts, followers."""
    def get(url, params=None, timeout=None):
        p = params or {}
        if url.endswith("/insights") and p.get("breakdown") == "is_from_ads":
            vals = []
            for d, v in views_by_day.items():
                end = str(date.fromisoformat(d) + timedelta(days=1)) + "T08:00:00+0000"
                vals += [{"value": v - paid_by_day.get(d, 0), "end_time": end, "is_from_ads": "0"},
                         {"value": paid_by_day.get(d, 0), "end_time": end, "is_from_ads": "1"}]
            return FakeResp({"data": [{"name": "page_media_view", "values": vals}]})
        if url.endswith("/insights"):
            m = p["metric"]
            src = views_by_day if m == "page_media_view" else {d: 1000 for d in views_by_day} if m == "page_video_view_time" else {}
            if m == "page_impressions":
                return FakeResp({"error": {"message": "(#100) The value must be a valid insights metric"}})
            vals = [{"value": v, "end_time": str(date.fromisoformat(d) + timedelta(days=1)) + "T08:00:00+0000"} for d, v in src.items()]
            return FakeResp({"data": [{"name": m, "period": "day", "values": vals}]})
        if url.endswith("/published_posts"):
            return FakeResp({"data": posts, "paging": {}})
        return FakeResp({"followers_count": 12})
    return get


class FacebookTest(unittest.TestCase):
    def test_daily_metrics_split_and_posts(self):
        d1, d2 = str(date.today() - timedelta(days=2)), str(date.today() - timedelta(days=1))
        posts = [{"id": "1", "created_time": f"{d2}T18:00:00+0000", "status_type": "added_video"},
                 {"id": "2", "created_time": f"{d2}T19:00:00+0000", "status_type": "mobile_status_update"}]
        env = {"FB_PAGE_TOKEN": "t", "FB_PAGE_ID": "p"}
        with mock.patch.dict("os.environ", env), mock.patch.object(A.requests, "get", fb_api({d1: 400, d2: 50}, {d1: 380}, posts)):
            errors = []
            rows = A.facebook(5, errors)
        self.assertEqual(rows[d1]["views"], 400)                     # end_time is the END of the day: the day before
        self.assertEqual((rows[d1]["views_paid"], rows[d1]["views_organic"]), (380, 20))
        self.assertEqual(rows[d1]["watch_time_s"], 1.0)              # ms → s
        self.assertEqual((rows[d2]["posts"], rows[d2]["posts_video"]), (2, 1))
        self.assertEqual(rows[d1]["posts"], 0)
        self.assertEqual(rows[str(date.today())]["followers"], 12)


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.db = str(Path(tempfile.mkdtemp()) / "t.sqlite")

    def test_store_summary_and_findings(self):
        today = date(2026, 12, 12)
        rows = {}
        for i in range(1, 31):
            d = str(today - timedelta(days=i))
            paid = 300 if 5 <= i <= 11 else 0
            rows[d] = {"views": 40 + paid, "views_organic": 40, "views_paid": paid, "video_views_3s": 4,
                       "watch_time_s": 60, "posts": 2 if i % 7 == 0 else (1 if i % 3 == 0 else 0)}
        rows[str(today - timedelta(days=45))] = {"views": 61}
        A.save(self.db, "facebook", rows)
        A.save(self.db, "facebook", {str(today - timedelta(days=1)): {"views": 45}})   # a re-pull overwrites
        s = A.summary(self.db, 30, today)["facebook"]
        self.assertEqual(s["last"]["views"], 30 * 40 + 7 * 300 + 5)
        self.assertEqual(s["prev"]["views"], 61)
        self.assertEqual(len(s["daily"]), 31)
        text = " ".join(s["signals"])
        self.assertIn("came from ads", text)
        self.assertIn("lasted 3 seconds", text)
        self.assertIn("1-post days vs", text)

    def test_our_publishing_log(self):
        cfg = {"name": "demo"}
        d = Path(tempfile.mkdtemp())
        (d / "published.jsonl").write_text(
            '{"time":"2026-12-10T01:12:00Z","platform":"facebook","video":"a.mp4"}\n'
            '{"time":"2026-12-10T01:13:00Z","platform":"facebook","video":"b.mp4"}\n'
            '{"time":"2026-12-11T16:00:00Z","platform":"facebook","post":"p.md"}\n', encoding="utf-8")
        with mock.patch("viral_scout.publish.auto.data_dir", lambda c: d), \
                mock.patch.object(A, "date", wraps=date) as dt:
            dt.today.return_value = date(2026, 12, 12)
            out = A.ours(cfg, 30)
        fb = out["facebook"]
        self.assertEqual(sum(v["our_films"] for v in fb.values()), 2)
        self.assertEqual(sum(v["our_posts"] for v in fb.values()), 1)


if __name__ == "__main__":
    unittest.main()
