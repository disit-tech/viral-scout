import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from viral_scout import config
from viral_scout.paid import cli, core

TODAY = date(2026, 11, 21)          # 10 days left in November, today included


def snap(spend=50.0, campaigns=None, currency="USD", **plat):
    return {"pulled": "x", "platforms": {"meta": {"ok": True, "currency": currency, "month_spend": spend,
                                                  "campaigns": campaigns or []}, **plat}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        p = mock.patch.object(config, "ROOT", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        self.cfg = {"name": "demo", "paid": {"monthly_cap_usd": 300, "accounts": {"meta": "act_1"}}}


class CapTest(Base):

    def test_days_left_counts_today(self):
        self.assertEqual(core.days_left(TODAY), 10)
        self.assertEqual(core.days_left(date(2026, 11, 30)), 1)

    def test_projection_counts_only_the_days_a_campaign_runs_this_month(self):
        s = snap(0, [{"id": "1", "name": "ends", "running": True, "daily_budget": 4, "stop": "2026-11-25T23:59:00-0600"},
                     {"id": "2", "name": "next month", "running": True, "daily_budget": 4, "start": "2026-12-02T07:00:00-0600"},
                     {"id": "3", "name": "starts later", "running": True, "daily_budget": 4, "start": "2026-11-28"}])
        # Nov 21–25 = 5 days, December = 0, Nov 28–30 = 3 days
        self.assertEqual(core.committed(s, TODAY)[:2], (0.0, 32.0))

    def test_a_changed_budget_counts_only_until_the_campaign_ends(self):
        s = snap(0, [{"id": "1", "name": "ends", "running": True, "daily_budget": 4, "stop": "2026-11-25T23:59:00-0600"}])
        c = s["platforms"]["meta"]["campaigns"][0]
        ok, _, n = core.check(self.cfg, s, daily_usd=50, skip=("meta", "1"), today=TODAY, days=core.days_running(c, TODAY))
        self.assertEqual(n["new"], 250.0)                 # $50 × Nov 21–25, not × 10 days
        self.assertTrue(ok)

    def test_projection_counts_running_daily_and_lifetime_budgets(self):
        s = snap(50, [{"id": "1", "name": "a", "running": True, "daily_budget": 10},
                      {"id": "2", "name": "b", "running": True, "budget_remaining": 40},
                      {"id": "3", "name": "c", "running": False, "daily_budget": 99}])
        self.assertEqual(core.committed(s, TODAY)[:2], (50.0, 140.0))     # 10×10 + 40; the paused one doesn't count
        ok, msg, n = core.check(self.cfg, s, daily_usd=11, today=TODAY)   # 50 + 140 + 110 = 300
        self.assertTrue(ok, msg)
        ok, msg, n = core.check(self.cfg, s, daily_usd=12, today=TODAY)   # 310 > 300
        self.assertFalse(ok)
        self.assertIn("over the cap", msg)

    def test_changing_a_running_campaign_leaves_its_old_budget_out(self):
        s = snap(50, [{"id": "1", "name": "a", "running": True, "daily_budget": 20}])
        ok, _, n = core.check(self.cfg, s, daily_usd=25, skip=("meta", "1"), today=TODAY)
        self.assertEqual(n["projected"], 300.0)
        self.assertTrue(ok)

    def test_refuses_without_cap_snapshot_usd_or_a_readable_account(self):
        self.assertFalse(core.check({"name": "demo", "paid": {}}, snap(), today=TODAY)[0])
        self.assertFalse(core.check(self.cfg, None, today=TODAY)[0])
        self.assertIn("isn't USD", core.check(self.cfg, snap(currency="EUR"), today=TODAY)[1])
        broken = snap(tiktok={"ok": False, "error": "token"})
        cfg = {"name": "demo", "paid": {"monthly_cap_usd": 300, "accounts": {"meta": "act_1", "tiktok": "7"}}}
        self.assertIn("couldn't read tiktok", core.check(cfg, broken, today=TODAY)[1])

    def test_accounts_fall_back_to_perf_ids_never_to_env(self):
        with mock.patch.dict("os.environ", {"META_AD_ACCOUNT_ID": "act_other"}):
            s = core.settings({"name": "x", "perf": {"meta_ad_account_id": "act_9"}})
            self.assertEqual(s["accounts"], {"meta": "act_9"})
            self.assertEqual(core.settings({"name": "x"})["accounts"], {})

    def test_resume_over_cap_is_refused_and_logged_pause_always_works(self):
        camp = {"id": "1", "name": "a", "running": False, "daily_budget": 40, "budget_level": "campaign"}
        fake = mock.Mock()
        with mock.patch.object(cli, "pull", return_value=snap(50, [camp])), mock.patch.dict(cli.MODS, {"meta": fake}), \
                mock.patch.object(core, "days_left", return_value=10):
            code, msg = cli.change(self.cfg, "resume", "meta", "1", by="test")   # 50 + 400 > 300
            self.assertEqual(code, 3)
            fake.set_status.assert_not_called()
            code, msg = cli.change(self.cfg, "pause", "meta", "1", by="test")
            self.assertEqual(code, 0)
            fake.set_status.assert_called_once_with("act_1", "1", False)
        log = core.read_log(self.cfg)
        self.assertEqual([r["action"] for r in log], ["pause", "refused"])
        self.assertEqual(log[0]["by"], "test")


class BackstopTest(Base):
    def test_pauses_only_campaigns_created_during_the_run_newest_first(self):
        from datetime import datetime, timezone
        from viral_scout.paid import ask
        old = {"id": "1", "name": "old", "running": True, "daily_budget": 10, "created": "2026-11-01T10:00:00+0000"}
        new1 = {"id": "2", "name": "new1", "running": True, "daily_budget": 30, "created": "2026-11-21T10:01:00+0000"}
        new2 = {"id": "3", "name": "new2", "running": True, "daily_budget": 30, "created": "2026-11-21T10:02:00+0000"}
        snaps = [snap(50, [old, new1, new2]), snap(50, [old, new1, dict(new2, running=False)])]
        fake = mock.Mock()
        with mock.patch("viral_scout.paid.cli.pull", side_effect=snaps + snaps[-1:] * 3),                 mock.patch.dict("viral_scout.paid.cli.MODS", {"meta": fake}), mock.patch.object(core, "days_left", return_value=10):
            paused = ask.enforce(self.cfg, datetime(2026, 11, 21, 10, 0, tzinfo=timezone.utc))
        # 50 + 700 > 300 → new2 paused; 50 + 400 still > 300 → new1 paused too; "old" is never touched
        self.assertEqual(paused, ["new2", "new1"])
        self.assertEqual([c.args[1] for c in fake.set_status.call_args_list], ["3", "2"])

    def test_nothing_paused_when_under_the_cap(self):
        from datetime import datetime, timezone
        from viral_scout.paid import ask
        s = snap(10, [{"id": "2", "name": "n", "running": True, "daily_budget": 5, "created": "2026-11-21T10:01:00+0000"}])
        with mock.patch("viral_scout.paid.cli.pull", return_value=s), mock.patch.object(core, "days_left", return_value=10):
            self.assertEqual(ask.enforce(self.cfg, datetime(2026, 11, 21, 10, 0, tzinfo=timezone.utc)), [])

    def test_headless_tools_are_narrow(self):
        from viral_scout.paid import ask
        t = ask.tools("demo")
        self.assertIn("Bash(python -m viral_scout paid demo:*)", t)
        self.assertNotIn("Bash", t)
        self.assertFalse([x for x in t if x.startswith("Bash(") and "paid demo" not in x])



class GoogleTest(unittest.TestCase):
    def test_pull_counts_a_shared_budget_once_and_reads_micros(self):
        from viral_scout.paid import google
        cust = [{"customer": {"descriptiveName": "Demo", "currencyCode": "USD"}}]
        camps = [
            {"campaign": {"id": "1", "name": "a", "status": "ENABLED"}, "campaignBudget": {"id": "9", "amountMicros": "20000000", "explicitlyShared": True}},
            {"campaign": {"id": "2", "name": "b", "status": "ENABLED"}, "campaignBudget": {"id": "9", "amountMicros": "20000000", "explicitlyShared": True}},
            {"campaign": {"id": "3", "name": "c", "status": "PAUSED"}, "campaignBudget": {"id": "8", "amountMicros": "5000000"}},
        ]
        mets = [{"campaign": {"id": "1"}, "metrics": {"costMicros": "12500000", "clicks": "10", "conversions": 2.0}},
                {"campaign": {"id": "1"}, "metrics": {"costMicros": "2500000", "clicks": "5"}}]
        with mock.patch.object(google, "_headers", return_value={}),                 mock.patch.object(google, "_search", side_effect=[cust, camps, mets]):
            a = google.pull("123-456-7890")
        by = {c["id"]: c for c in a["campaigns"]}
        self.assertEqual(a["account"], "1234567890")
        self.assertEqual((by["1"]["daily_budget"], by["2"]["daily_budget"]), (20.0, None))   # shared: once
        self.assertEqual(by["3"]["daily_budget"], 5.0)
        self.assertEqual((by["1"]["month_spend"], by["1"]["clicks"], by["1"]["cost_per_result"]), (15.0, 15, 7.5))
        self.assertEqual(a["month_spend"], 15.0)
        self.assertEqual(by["1"]["budget_level"], "shared budget")                      # no Budget button
        self.assertEqual(core.committed({"platforms": {"google": a}}, TODAY)[1], 200.0)  # 20/day × 10 days, once

    def test_an_account_google_has_not_enabled_counts_as_zero_and_does_not_block_the_cap(self):
        from viral_scout.paid import google
        err = RuntimeError("Google Ads: The customer account can't be accessed because it is not yet enabled or has been deactivated.")
        with mock.patch.object(google, "_headers", return_value={}), mock.patch.object(google, "_search", side_effect=err):
            a = google.pull("555-000-1111")
        self.assertTrue(a["ok"])
        self.assertEqual((a["month_spend"], a["campaigns"], a["account_status"]), (0.0, [], "NOT_ENABLED"))
        cfg = {"name": "demo", "paid": {"monthly_cap_usd": 150, "accounts": {"meta": "act_1", "google": "555-000-1111"}}}
        ok, msg, _ = core.check(cfg, snap(0, google=a), daily_usd=5, today=TODAY)
        self.assertTrue(ok, msg)

    def test_other_google_errors_still_raise(self):
        from viral_scout.paid import google
        with mock.patch.object(google, "_headers", return_value={}), \
                mock.patch.object(google, "_search", side_effect=RuntimeError("Google Ads: permission denied")):
            with self.assertRaises(RuntimeError):
                google.pull("1")


class ManualTest(Base):
    def test_estimate_counts_days_before_today_and_the_cap_counts_the_days_left(self):
        rows = [{"id": "m1", "platform": "nextdoor", "name": "towns", "daily_usd": 1.0, "start": "2026-11-15", "stop": None}]
        m = core.manual_snapshot(rows, TODAY)
        c = m["campaigns"][0]
        self.assertEqual((m["month_spend"], c["running"], c["daily_budget"]), (6.0, True, 1.0))   # Nov 15-20
        self.assertEqual(core.committed({"platforms": {"manual": m}}, TODAY)[:2], (6.0, 10.0))

    def test_reported_spend_wins_and_a_stopped_one_adds_nothing_ahead(self):
        rows = [{"id": "m1", "platform": "yelp", "name": "x", "daily_usd": 5.0, "start": "2026-10-20", "stop": "2026-11-05",
                 "spent": {"2026-11": 18.5}}]
        m = core.manual_snapshot(rows, TODAY)
        self.assertEqual((m["month_spend"], m["campaigns"][0]["running"]), (18.5, False))
        self.assertEqual(core.committed({"platforms": {"manual": m}}, TODAY)[:2], (18.5, 0.0))
        rows[0]["spent"] = {}
        self.assertEqual(core.manual_snapshot(rows, TODAY)["month_spend"], 25.0)   # Nov 1-5 × $5, nothing from October

    def test_add_is_refused_over_the_cap_and_recorded_under_it(self):
        self.cfg["paid"]["monthly_cap_usd"] = 100
        base = snap(50)
        with mock.patch.object(cli, "pull", side_effect=lambda cfg, quiet=False: {**base, "platforms": {
                **base["platforms"], **({"manual": core.manual_snapshot(core.manual_list(cfg))} if core.manual_list(cfg) else {})}}), \
                mock.patch.object(cli, "export"):
            code, msg = cli.manual(self.cfg, ["add", "nextdoor", "99", "too much"])
            self.assertEqual(code, 3, msg)
            self.assertEqual(core.manual_list(self.cfg), [])
            code, msg = cli.manual(self.cfg, ["add", "nextdoor", "1", "towns"])
            self.assertEqual(code, 0, msg)
            self.assertEqual(core.manual_list(self.cfg)[0]["daily_usd"], 1.0)
            code, msg = cli.manual(self.cfg, ["spent", "m1", "3.25"])
            self.assertEqual(code, 0, msg)
            code, msg = cli.manual(self.cfg, ["stop", "m1"])
            self.assertEqual(code, 0, msg)
            self.assertTrue(core.manual_list(self.cfg)[0]["stop"])
            self.assertEqual(cli.manual(self.cfg, ["add", "myspace", "1", "x"])[0], 2)


class MetaOnTest(unittest.TestCase):
    def test_in_process_and_review_count_as_running(self):
        from viral_scout.paid import meta
        for st in ("ACTIVE", "IN_PROCESS", "PENDING_REVIEW", "PREAPPROVED", "WITH_ISSUES"):
            self.assertTrue(meta._on({"effective_status": st}), st)
        for st in ("PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "DELETED", "ARCHIVED", "DISAPPROVED", None):
            self.assertFalse(meta._on({"effective_status": st}), st)


if __name__ == "__main__":
    unittest.main()
