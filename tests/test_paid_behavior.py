import unittest
from datetime import timezone

from viral_scout.paid import behavior


def sess(sid, source="facebook", device="mobile", city="Springfield", country="US", path="/a", fs=0, sub=0, tap=0, visitor=None,
         at="2026-12-01T12:00:00+00:00"):
    return [sid, source, device, city, visitor, at, 1, fs, sub, tap, 0, path, country]


class BehaviorTest(unittest.TestCase):
    def run_it(self, sessions, sections=(), leads=(), area=("Springfield",), first_seen=()):
        return behavior.analyze(sessions, list(sections), list(first_seen), list(leads), [], list(area), timezone.utc,
                                "2026-11-07", "2026-12-04")

    def test_crawlers_left_out(self):
        rows = [sess("a"), sess("b", city="Prineville"), sess("c", city="Luleå", country="SE"), sess("d", city="Madrid", country="ES")]
        d = self.run_it(rows)
        self.assertEqual(d["crawlers"], {"facebook": 3})
        self.assertEqual(d["ads"]["visits"], 1)
        self.assertTrue(behavior.is_crawler("Fort Worth", "US"))
        self.assertFalse(behavior.is_crawler("Springfield", "US"))

    def test_sources_and_form_reach(self):
        rows = [sess(f"f{i}") for i in range(10)] + [sess("g1", source="chatgpt.com", sub=1, tap=1)] + [sess(f"g{i}", source="chatgpt.com") for i in range(2, 6)]
        sections = [("f0", "/a", "prices"), ("f1", "/a", "prices"), ("f1", "/a", "quote"), ("g1", "/", "contact")]
        d = self.run_it(rows, sections)
        fb = next(s for s in d["sources"] if s["source"] == "facebook")
        self.assertEqual((fb["visits"], fb["reached_form"], fb["mobile"]), (10, 0.1, 1.0))
        page = d["ads"]["pages"][0]
        self.assertEqual((page["page"], page["visits"], page["reached_form"], page["saw_nothing"]), ("/a", 10, 0.1, 0.8))
        self.assertEqual(page["sections"][0], {"section": "prices", "share": 0.2})
        titles = [f["title"] for f in d["findings"]]
        self.assertIn("Ad visitors don't get to the form on /a", titles)
        self.assertIn("Half the ad visits to /a leave before scrolling", titles)
        self.assertIn("Ad visitors are on phones", titles)
        self.assertIn("Visitors from chatgpt.com act most", titles)

    def test_area_and_leads_by_ad(self):
        rows = [sess(f"x{i}", city="Capital City") for i in range(8)] + [sess(f"n{i}") for i in range(2)]
        leads = [("facebook", "paid_social", None, "120", "/a?x=1", 2), ("google", "organic", None, None, "/", 1),
                 ("", "", '{"fbclid":"1"}', "121", "/b", 1)]
        d = self.run_it(rows, leads=leads)
        self.assertEqual(d["ads"]["geo"]["in_area_share"], 0.2)
        self.assertIn("Many ad visitors are outside the service area", [f["title"] for f in d["findings"]])
        self.assertEqual(d["leads"], {"all": 4, "meta": 3, "by_ad": {"120": 2, "121": 1}, "by_page": {"/a": 2, "/": 1, "/b": 1}})

    def test_no_area_no_judgement(self):
        d = self.run_it([sess(f"x{i}", city="Capital City") for i in range(12)], area=())
        self.assertIsNone(d["ads"]["geo"]["in_area_share"])

    def test_returning(self):
        d = self.run_it([sess("a", visitor="v1"), sess("b", visitor="v2")], first_seen=[("v1", "2026-11-01T00:00:00Z"), ("v2", "2026-12-01T12:00:00+00:00")])
        self.assertEqual(d["ads"]["returning"], 0.5)

    def test_clarity_sum(self):
        day = {"totals": {"Traffic.totalSessionCount": 10, "RageClickCount.sessionsWithMetricPercentage": 10,
                          "DeadClickCount.sessionsWithMetricPercentage": 20, "ScrollDepth.averageScrollDepth": 40},
               "lists": {"Browser": [{"key": "FacebookApp", "sessionsCount": 5}, {"key": "Chrome", "sessionsCount": 5}]}}
        c = behavior.clarity_sum([day, day])
        self.assertEqual((c["sessions"], c["rage"], c["dead"], c["scroll_depth"], c["in_app"]), (20, 2, 4, 40.0, 0.5))
        self.assertIsNone(behavior.clarity_sum([]))

    def test_pull_without_crm(self):
        self.assertEqual(behavior.pull({"paid": {}})["missing"], "crm")


if __name__ == "__main__":
    unittest.main()
