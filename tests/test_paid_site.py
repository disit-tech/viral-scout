import unittest
import unittest.mock

from viral_scout.paid import site

S = {"lead": site.LEAD_EVENTS, "contact": site.CONTACT_EVENTS}


def sess(page, sm, ad="(not set)", n=10, engaged=4, avg=10.0, camp="c"):
    return {"landingPage": page, "sessionSourceMedium": sm, "sessionManualAdContent": ad, "sessionCampaignName": camp,
            "sessions": n, "engagedSessions": engaged, "averageSessionDuration": avg}


def ev(name, page, sm, ad="(not set)", n=1):
    return {"eventName": name, "landingPage": page, "sessionSourceMedium": sm, "sessionManualAdContent": ad, "eventCount": n}


class SiteTest(unittest.TestCase):
    def test_kind(self):
        self.assertEqual(site.kind("facebook / paid_social"), "paid")
        self.assertEqual(site.kind("google / cpc"), "paid")
        self.assertEqual(site.kind("m.facebook.com / referral"), "social_untagged")
        self.assertEqual(site.kind("google / organic"), "other")
        self.assertEqual(site.kind("(direct) / (none)"), "other")

    def test_totals_pages_and_ads(self):
        rows = [sess("/a", "facebook / paid_social", ad="111", n=8, engaged=4, avg=50),
                sess("/b", "facebook / paid", n=12, engaged=3, avg=5),
                sess("/a", "m.facebook.com / referral", n=6),
                sess("/", "(direct) / (none)", n=3)]
        evs = [ev("click_to_call", "/a", "facebook / paid_social", ad="111"), ev("form_start", "/", "(direct) / (none)"),
               ev("section_view", "/a", "facebook / paid_social", n=9)]
        d = site.analyze(rows, evs, ["purchase"], S, "2026-11-07", "2026-12-04")
        t = d["totals"]["paid"]
        self.assertEqual((t["sessions"], t["contacts"], t["starts"], t["leads"]), (20, 1, 0, 0))
        self.assertEqual(d["totals"]["social_untagged"]["sessions"], 6)
        self.assertEqual(d["pages"][0]["page"], "/b")                     # most ad visits first
        a = d["ads"]["111"]
        self.assertEqual((a["sessions"], a["avg_seconds"], a["contacts"], a["pages"]), (8, 50.0, 1, {"/a": 8}))
        titles = [f["title"] for f in d["findings"]]
        self.assertEqual(d["findings"][0]["level"], "fix")
        self.assertIn("Google Analytics doesn't count leads", titles)
        self.assertIn("Nobody from the ads reaches the form", titles)
        self.assertIn("/b loses people", titles)
        self.assertIn("/a holds attention best", titles)
        self.assertIn("Mixed utm_medium on facebook", titles)
        self.assertIn("Social visits without UTMs", titles)
        self.assertIn("No lead event in the whole period", titles)
        fix = next(f for f in d["findings"] if f["title"] == "Google Analytics doesn't count leads")["fix"]
        self.assertIn("click_to_call", fix)                              # the events that fire are the ones to mark

    def test_leads_counted_when_key_events_set(self):
        rows = [sess("/a", "facebook / paid_social", ad="1", n=25)]
        evs = [ev("generate_lead", "/a", "facebook / paid_social", ad="1", n=2), ev("form_start", "/a", "facebook / paid_social", ad="1", n=3)]
        d = site.analyze(rows, evs, ["generate_lead"], S, "x", "y")
        self.assertEqual(d["totals"]["paid"]["leads"], 2)
        self.assertEqual(d["ads"]["1"]["leads"], 2)
        titles = [f["title"] for f in d["findings"]]
        self.assertNotIn("Google Analytics doesn't count leads", titles)
        self.assertNotIn("Nobody from the ads reaches the form", titles)

    def test_unknown_key_events_no_claim(self):
        d = site.analyze([], [], None, S, "x", "y")
        self.assertNotIn("Google Analytics doesn't count leads", [f["title"] for f in d["findings"]])

    def test_pull_without_property_or_login(self):
        self.assertEqual(site.pull({"paid": {}})["missing"], "property")
        with unittest.mock.patch.object(site, "available", return_value=False):
            self.assertEqual(site.pull({"paid": {"site": {"ga4_property": "1"}}})["missing"], "login")



if __name__ == "__main__":
    unittest.main()
