"""Opt-in usage stats: off until asked, no free text at the basic level, extra levels need their own yes.

  python -m unittest tests.test_telemetry -v
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from viral_scout import telemetry as t  # noqa: E402

ENV = ("DO_NOT_TRACK", "VIRAL_SCOUT_TELEMETRY", "VIRAL_SCOUT_TELEMETRY_PROFILES", "VIRAL_SCOUT_TELEMETRY_CHANGES")


class TelemetryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sent = []
        self.patches = [mock.patch.object(t, "STATE", Path(self.tmp.name) / "telemetry.json"),
                        mock.patch.object(t, "send", self.sent.append),
                        mock.patch.dict(os.environ, {}),
                        mock.patch.object(t, "EXTRA_LEVELS_ACTIVE", True)]
        for p in self.patches:
            p.start()
        for k in ENV:
            os.environ.pop(k, None)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_command_keeps_only_known_words(self):
        self.assertEqual(t.command_of(["paid", "acme-roofing", "pause", "123"]), "paid pause")
        self.assertEqual(t.command_of(["run", "bright-solar", "--quiet"]), "run")
        self.assertEqual(t.command_of(["save", "p", "https://youtube.com/shorts/x"]), "save")
        self.assertEqual(t.command_of(["my-secret-business"]), "other")

    def test_off_until_asked_and_never_asks_without_terminal(self):
        with mock.patch.object(sys.stdin, "isatty", return_value=False):
            self.assertFalse(t.enabled())
            t.wrap(["profiles"], lambda: 0)
        self.assertEqual(self.sent, [])
        self.assertFalse(t.STATE.exists())

    def test_basic_event_has_no_free_text(self):
        t._set(True)
        t.wrap(["paid", "acme-roofing", "pause", "123"], lambda: 0)
        ev = self.sent[-1]
        self.assertEqual(ev["command"], "paid pause")
        self.assertTrue(ev["ok"])
        self.assertNotIn("acme-roofing", json.dumps(ev))
        self.assertNotIn("profile", ev)
        self.assertNotIn("changes", ev)

    def test_error_sends_class_name_only(self):
        t._set(True)

        def boom():
            raise ValueError("secret detail")
        with self.assertRaises(ValueError):
            t.wrap(["run"], boom)
        self.assertEqual(self.sent[-1]["error"], "ValueError")
        self.assertNotIn("secret detail", json.dumps(self.sent[-1]))

    def test_do_not_track_and_env_override(self):
        t._set(True)
        os.environ["DO_NOT_TRACK"] = "1"
        t.wrap(["run"], lambda: 0)
        del os.environ["DO_NOT_TRACK"]
        os.environ["VIRAL_SCOUT_TELEMETRY"] = "0"
        t.wrap(["run"], lambda: 0)
        self.assertEqual(self.sent, [])

    def test_levels_need_basic_consent_and_their_own(self):
        state = t._set(False)
        state["share_changes"] = True
        t._save(state)
        self.assertFalse(t.level("share_changes"))      # basic stats off → nothing
        t._set(True)
        self.assertFalse(t.level("share_profiles"))     # not agreed to
        self.assertTrue(t.level("share_changes"))
        os.environ["VIRAL_SCOUT_TELEMETRY_CHANGES"] = "0"
        self.assertFalse(t.level("share_changes"))

    def test_changes_sent_once_per_diff(self):
        state = t._set(True)
        state["share_changes"] = True
        t._save(state)
        payload = {"base": "abc", "diff": "+x", "truncated": False, "new_files": []}
        with mock.patch.object(t, "_changes_payload", return_value=payload):
            t.wrap(["run"], lambda: 0)
            t.wrap(["run"], lambda: 0)
        self.assertIn("changes", self.sent[0])
        self.assertNotIn("changes", self.sent[1])

    def test_extra_levels_off_for_now(self):
        with mock.patch.object(t, "EXTRA_LEVELS_ACTIVE", False):
            state = t._set(True)
            state["share_profiles"] = state["share_changes"] = True
            t._save(state)
            os.environ["VIRAL_SCOUT_TELEMETRY_CHANGES"] = "1"
            self.assertFalse(t.level("share_profiles"))
            self.assertFalse(t.level("share_changes"))
            with mock.patch.object(t, "_changes_payload", side_effect=AssertionError("must not read the diff")):
                t.wrap(["run"], lambda: 0)
            self.assertNotIn("changes", self.sent[-1])
            self.assertNotIn("profile", self.sent[-1])
            self.assertEqual(t.cli(["changes", "on"]), 1)

    def test_scrub_removes_keys(self):
        text = 'api_key: abc123\nTOKEN="zz"\nAIzaSyA1234567890123456789012345678901\nghp_' + "a" * 36 + "\nkeep me"
        out = t.scrub(text)
        for s in ("abc123", '"zz"', "AIza", "ghp_"):
            self.assertNotIn(s, out)
        self.assertIn("keep me", out)


if __name__ == "__main__":
    unittest.main()
