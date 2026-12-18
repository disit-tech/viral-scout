import unittest
from datetime import date
from unittest import mock

from viral_scout.paid import pacing

CFG = {"name": "acme", "display_name": "Acme Agency", "publish": {"timezone": "UTC"},
       "economics": {"avg_order_value": 500, "lead_to_customer_rate": 0.25},
       "paid": {"monthly_cap_usd": 310, "accounts": {"meta": "act_1"},
                "plan": {"revenue_usd": 6200}}}


class Pacing(unittest.TestCase):
    def run_compute(self, meta=None, crm=None, manual=None):
        with mock.patch.object(pacing, "_meta_days", return_value=meta or {}), \
             mock.patch.object(pacing, "_manual_days", return_value=manual or {}), \
             mock.patch.object(pacing, "_crm_settings", return_value={"url": "https://x", "token": "t", "goal": None}), \
             mock.patch.object(pacing, "_crm_days", return_value=crm or {}), \
             mock.patch.object(pacing, "_tz", return_value=None):
            return pacing.compute(CFG, today=date(2026, 12, 4))

    def test_month_to_date_against_the_plan(self):
        p = self.run_compute(meta={"2026-12-01": {"spend": 4.0}, "2026-12-03": {"spend": 6.0, "clicks": 3}},
                             manual={"2026-12-02": 5.0},
                             crm={"2026-12-03": {"leads": 2, "ad_leads": 1, "visitors": 40, "sales": 1, "sales_usd": 500.0}})
        self.assertEqual(p["date"], "2026-12-03")
        self.assertEqual(p["days_gone"], 3)
        self.assertEqual(p["mtd"]["spend"], 15.0)
        self.assertEqual(p["mtd"]["cpl"], 7.5)
        self.assertEqual(p["yesterday"]["conversion"], 0.05)
        # 6200 goal ÷ $500 job = 12.4 sales ÷ 25% close = 49.6 leads; to date = 3/31 of it
        self.assertEqual(p["plan"]["sales"], 12.4)
        self.assertEqual(p["plan"]["leads"], 49.6)
        self.assertEqual(p["plan_to_date"]["revenue_usd"], 600.0)
        msg = pacing.text(CFG, p)
        self.assertIn("Sales $500 / plan $600 (83%)", msg)
        self.assertIn("Leads 2 / plan 4.8 (42%)", msg)

    def test_first_of_the_month_reports_the_previous_month(self):
        with mock.patch.object(pacing, "_meta_days", return_value={}), mock.patch.object(pacing, "_manual_days", return_value={}), \
             mock.patch.object(pacing, "_crm_settings", return_value=None), mock.patch.object(pacing, "_tz", return_value=None):
            p = pacing.compute(CFG, today=date(2027, 1, 1))
        self.assertEqual((p["month"], p["days_gone"]), ("2026-12", 31))
        self.assertTrue(any("no paid.crm" in n for n in p["notes"]))


if __name__ == "__main__":
    unittest.main()
