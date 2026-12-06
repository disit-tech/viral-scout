"""Storage: settings, folder backups with pruning, Turso backup dedup, usage stats → Markdown.

  python -m unittest tests.test_storage -v
"""
import json
import sqlite3
import sys
import tempfile
import time
import unittest
import zlib
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from viral_scout import storage  # noqa: E402


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data = root / "data"
        self.data.mkdir()
        db = sqlite3.connect(self.data / "acme.sqlite")
        db.execute("CREATE TABLE items (id TEXT)")
        db.execute("INSERT INTO items VALUES ('a')")
        db.commit()
        db.close()
        (self.data / "acme-latest.json").write_text('{"items": []}')
        (self.data / "telemetry.json").write_text("{}")
        self.patches = [mock.patch.object(storage, "DATA", self.data),
                        mock.patch.object(storage, "SETTINGS", self.data / "storage.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_settings_validate(self):
        self.assertTrue(storage.set_field("backup_turso", "on")["backup_turso"])
        self.assertEqual(storage.set_field("keep", "3")["keep"], 3)
        with self.assertRaises(ValueError):
            storage.set_field("keep", "0")
        with self.assertRaises(ValueError):
            storage.set_field("nope", "x")

    def test_backup_needs_a_target(self):
        with self.assertRaises(RuntimeError):
            storage.backup(quiet=True)

    def test_folder_backup_copies_and_prunes(self):
        dest = Path(self.tmp.name) / "bk"
        storage.set_field("backup_dir", str(dest))
        storage.set_field("keep", "2")
        for _ in range(3):
            storage.backup(quiet=True)
            time.sleep(1.05)                       # folder names have seconds
        copies = sorted(dest.iterdir())
        self.assertEqual(len(copies), 2)
        names = sorted(p.name for p in copies[-1].iterdir())
        self.assertEqual(names, ["acme-latest.json", "acme.sqlite"])   # telemetry.json is not business data
        db = sqlite3.connect(copies[-1] / "acme.sqlite")
        try:
            self.assertEqual(db.execute("SELECT id FROM items").fetchone(), ("a",))
        finally:
            db.close()

    def test_turso_backup_uploads_only_changed_files(self):
        stored = {}

        def fake_query(conn, statements):
            out = []
            for sql, args in statements:
                if sql.startswith("SELECT name, sha256"):
                    out.append([{"name": n, "sha256": s} for n, (s, _) in stored.items()])
                else:
                    if sql.startswith("INSERT"):
                        stored[args[1]] = (args[2], zlib.decompress(args[4]))
                    out.append([])
            return out
        with mock.patch.object(storage, "_db", return_value=("u", "t")), mock.patch.object(storage, "query", fake_query):
            files = [("a.json", b"one"), ("b.sqlite", b"two")]
            self.assertEqual(storage._backup_turso(files, 5, datetime.now()), 2)
            self.assertEqual(storage._backup_turso(files, 5, datetime.now()), 0)
            self.assertEqual(storage._backup_turso([("a.json", b"changed")], 5, datetime.now()), 1)
        self.assertEqual(stored["a.json"][1], b"changed")

    def test_stats_markdown(self):
        ev = {"received_at": datetime.now().isoformat(), "install_id": "abcdef123456", "command": "run", "ok": 1,
              "exit_code": 0, "error": None, "seconds": 2.0, "posts": 3, "platforms": "youtube", "version": "x", "os": "Linux"}
        files = storage.render_stats(
            [ev, {**ev, "ok": 0, "error": "ValueError", "command": "paid pause"}],
            [{"install_id": "abcdef123456", "name": "bright-solar", "yaml": "name: x", "received_at": ev["received_at"],
              "results": json.dumps([{"platform": "youtube", "views": 5, "title": "a|b", "url": "u"}])}],
            [{"id": 7, "install_id": "abcdef123456", "received_at": ev["received_at"], "base": "abc", "diff": "+x",
              "truncated": 0, "new_files": "[]"}])
        self.assertIn("| run | 1 | 1 | 100% | 2.0 |", files["summary.md"])
        self.assertIn("| paid pause | ValueError | 1 |", files["summary.md"])
        self.assertIn("```yaml\nname: x\n```", files["profiles/abcdef12-bright-solar.md"])
        self.assertIn("a\\|b", files["profiles/abcdef12-bright-solar.md"])
        self.assertTrue(any(k.startswith("changes/abcdef12/") for k in files))


if __name__ == "__main__":
    unittest.main()
