"""Gemini video breakdowns: request shape, big files via the Files API, retired models, cache, run step, output.

  python -m unittest tests.test_breakdown -v
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from viral_scout import breakdown, swipe, usage  # noqa: E402
from viral_scout.db import Store  # noqa: E402
from viral_scout.models import Item  # noqa: E402

BD = {"concept": "Dirty gutter vs clean in 10 s", "format": "before-after, hands only",
      "hook": {"visual": "gloved hand pulls a black clump", "on_screen_text": "THIS was in your gutter",
               "audio": "no speech, crunch sound", "why": "disgust + curiosity"},
      "on_screen_text": ["0s: THIS was in your gutter"], "beats": [{"t": "0-2s", "what": "clump pulled out"}],
      "retention": ["reveal at 8s"], "editing": {"cuts_per_10s": 4, "captions": "none", "sound": "ASMR", "people": "hands"},
      "reward": {"type": "entertainment", "what": "satisfying clean"}, "ending": "clean gutter, no CTA",
      "sound_off": "yes, all visual", "borrow": "film our own before/after pulls, hands only"}


class Resp:
    def __init__(self, status=200, data=None, text="", headers=None):
        self.status_code, self._data, self.headers = status, data, headers or {}
        self.text = text or json.dumps(data or {})
        self.ok = status < 400

    def json(self):
        return self._data


def answer(bd=BD, tokens=1200):
    return Resp(data={"candidates": [{"content": {"parts": [{"text": json.dumps(bd)}]}}],
                      "usageMetadata": {"totalTokenCount": tokens}})


def item(**kw):
    return Item(platform="instagram", id=kw.pop("id", "abc123"), url="https://www.instagram.com/reel/abc123/", **kw)


class AskTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "v.mp4"
        self.video.write_bytes(b"\0" * 1000)
        os.environ["GEMINI_API_KEY"] = "test-key"
        breakdown._MODEL.clear()
        usage.reset()

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("GEMINI_API_KEY", None)

    def test_small_video_goes_inline_with_json_mode(self):
        with mock.patch.object(breakdown.requests, "post", return_value=answer()) as post:
            bd, used = breakdown.ask(self.video, "prompt", {"fps": 2})
        self.assertEqual(bd["hook"]["on_screen_text"], "THIS was in your gutter")
        self.assertEqual(used, breakdown.DEFAULT_MODEL)
        url = post.call_args.args[0]
        body = post.call_args.kwargs["json"]
        self.assertIn(f"models/{breakdown.DEFAULT_MODEL}:generateContent", url)
        self.assertNotIn("test-key", url)                       # the key travels in a header, never in the URL
        self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "test-key")
        part = body["contents"][0]["parts"][0]
        self.assertEqual(part["inline_data"]["mime_type"], "video/mp4")
        self.assertEqual(part["video_metadata"], {"fps": 2})
        self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        self.assertIn("data to describe", body["system_instruction"]["parts"][0]["text"])
        self.assertEqual(usage.snapshot(), {"gemini_videos": 1, "gemini_tokens": 1200})

    def test_big_video_uses_files_api_and_deletes_it(self):
        calls = []

        def post(url, **kw):
            calls.append(url)
            if url.endswith("/upload/v1beta/files"):
                return Resp(headers={"x-goog-upload-url": "https://upload.example/session"})
            if url == "https://upload.example/session":
                return Resp(data={"file": {"name": "files/x1", "uri": "https://g/files/x1", "state": "ACTIVE"}})
            return answer()

        with mock.patch.object(breakdown, "INLINE_MAX", 10), \
                mock.patch.object(breakdown.requests, "post", side_effect=post) as p, \
                mock.patch.object(breakdown.requests, "delete") as delete:
            bd, _ = breakdown.ask(self.video, "prompt", {})
        self.assertEqual(bd["format"], BD["format"])
        part = p.call_args.kwargs["json"]["contents"][0]["parts"][0]
        self.assertEqual(part["file_data"]["file_uri"], "https://g/files/x1")
        self.assertNotIn("video_metadata", part)                # fps unset → no frame rate sent
        delete.assert_called_once()
        self.assertTrue(delete.call_args.args[0].endswith("/v1beta/files/x1"))

    def test_retired_model_switches_to_newest_flash(self):
        models = {"models": [
            {"name": "models/gemini-3.0-flash", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.1-flash", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.1-flash-lite", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.1-flash-tts", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.5-pro", "supportedGenerationMethods": ["generateContent"]}]}
        with mock.patch.object(breakdown.requests, "post", side_effect=[Resp(404, {}, "not found"), answer()]) as post, \
                mock.patch.object(breakdown.requests, "get", return_value=Resp(data=models)):
            _, used = breakdown.ask(self.video, "prompt", {})
        self.assertEqual(used, "gemini-3.1-flash")
        self.assertIn("gemini-3.1-flash:generateContent", post.call_args.args[0])
        self.assertEqual(breakdown.model({}), "gemini-3.1-flash")  # remembered for the rest of the run

    def test_quota_stops_the_run(self):
        with mock.patch.object(breakdown.requests, "post", return_value=Resp(429, {}, "quota")), \
                mock.patch.object(breakdown.time, "sleep"):
            with self.assertRaises(breakdown.Unavailable):
                breakdown.ask(self.video, "prompt", {})

    def test_json_inside_text_is_found(self):
        self.assertEqual(breakdown._parse('```json\n{"concept": "x"}\n```'), {"concept": "x"})


class RunStepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.sqlite"))
        breakdown._MODEL.clear()

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()
        os.environ.pop("GEMINI_API_KEY", None)

    def test_no_key_is_one_skipped_line(self):
        os.environ.pop("GEMINI_API_KEY", None)
        with mock.patch.dict(os.environ, {"GOOGLE_API_KEY": ""}):
            skipped = []
            self.assertEqual(breakdown.run({}, self.store, [item()], [], skipped, log=lambda m: None), 0)
        self.assertEqual(len(skipped), 1)
        self.assertIn("GEMINI_API_KEY", skipped[0])

    def test_switched_off(self):
        skipped = []
        self.assertEqual(breakdown.run({"breakdown": False}, self.store, [item()], [], skipped), 0)
        self.assertEqual(skipped, [])

    def test_watches_top_posts_once_and_never_our_own(self):
        os.environ["GEMINI_API_KEY"] = "k"
        posts = [item(id=f"p{n}") for n in range(4)]
        posts[0].own = True
        for p in posts:
            self.store.save(p)

        def fake(it, cfg, errors, opts=None):
            it.breakdown = dict(BD, date="2026-12-06")
            return True

        cfg = {"breakdown": {"max_per_run": 2}}
        with mock.patch.object(breakdown, "analyze", side_effect=fake) as an:
            self.assertEqual(breakdown.run(cfg, self.store, posts, [], [], log=lambda m: None), 2)
        self.assertEqual([c.args[0].id for c in an.call_args_list], ["p1", "p2"])
        self.assertEqual(self.store.breakdown("instagram:p1")["concept"], BD["concept"])

        # Next run: cached ones come from the DB, only the rest is watched.
        fresh = [item(id=f"p{n}") for n in range(4)]
        fresh[0].own = True
        with mock.patch.object(breakdown, "analyze", side_effect=fake) as an:
            breakdown.run(cfg, self.store, fresh, [], [], log=lambda m: None)
        self.assertEqual([c.args[0].id for c in an.call_args_list], ["p3"])
        self.assertEqual(fresh[1].breakdown["concept"], BD["concept"])

    def test_free_run_skips(self):
        os.environ["GEMINI_API_KEY"] = "k"
        skipped = []
        with mock.patch.object(breakdown, "analyze") as an:
            breakdown.run({}, self.store, [item()], [], skipped, free=True)
        an.assert_not_called()
        self.assertIn("free run", skipped[0])

    def test_quota_stops_after_first_failure(self):
        os.environ["GEMINI_API_KEY"] = "k"
        posts = [item(id=f"p{n}") for n in range(3)]
        skipped = []
        with mock.patch.object(breakdown, "analyze", side_effect=breakdown.Unavailable("quota")) as an:
            breakdown.run({}, self.store, posts, [], skipped, log=lambda m: None)
        self.assertEqual(an.call_count, 1)
        self.assertIn("quota", skipped[0])

    def test_too_long_is_not_downloaded(self):
        with mock.patch.object(breakdown, "download") as dl:
            self.assertFalse(breakdown.analyze(item(duration=900), {}, []))
        dl.assert_not_called()


class CliTest(unittest.TestCase):
    def test_one_post_on_demand_updates_db_and_latest_json(self):
        from viral_scout.sources import links
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"name": "t", "db": str(Path(tmp) / "t.sqlite")}
            store = Store(cfg["db"])
            store.save(item())
            store.commit()
            store.db.close()
            latest = Path(tmp) / "t-latest.json"
            latest.write_text(json.dumps({"items": [{"platform": "instagram", "id": "abc123"}]}), encoding="utf-8")

            def fake(it, cfg, errors, opts=None):
                self.assertGreaterEqual(opts["max_seconds"], 600)   # on demand allows longer videos
                it.breakdown = dict(BD)
                return True

            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}), \
                    mock.patch.object(links, "fetch", return_value=item()), \
                    mock.patch.object(breakdown, "analyze", side_effect=fake) as an, \
                    mock.patch("builtins.print"):
                self.assertEqual(breakdown.cli(cfg, "abc123"), 0)
                self.assertEqual(breakdown.cli(cfg, "abc123"), 0)          # second time: cached, not watched again
            self.assertEqual(an.call_count, 1)
            self.assertEqual(json.loads(latest.read_text(encoding="utf-8"))["items"][0]["breakdown"]["concept"],
                             BD["concept"])
            s = Store(cfg["db"])
            self.assertEqual(s.breakdown("instagram:abc123")["format"], BD["format"])
            s.db.close()


class OutputTest(unittest.TestCase):
    def test_render(self):
        md = "\n".join(breakdown.render(BD))
        self.assertIn('text: "THIS was in your gutter"', md)
        self.assertIn("- `0-2s` clump pulled out", md)
        self.assertIn("4 cuts/10 s", md)
        self.assertIn("**Borrow for us:**", md)
        self.assertEqual(breakdown.render({}), [])

    def test_swipe_note_gets_on_screen_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"name": "t", "swipe_dir": tmp}
            it = item(title="Gutter pull", channel="someone")
            path = swipe.write(cfg, it)
            self.assertNotIn("## On screen", path.read_text(encoding="utf-8"))
            it.breakdown = dict(BD, date="2026-12-06")
            path = swipe.write(cfg, it)                        # existing note: section is added, nothing else changes
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("## On screen"), 1)
            self.assertIn("**Borrow for us:**", text)
            swipe.write(cfg, it)
            self.assertEqual(path.read_text(encoding="utf-8").count("## On screen"), 1)


if __name__ == "__main__":
    unittest.main()
