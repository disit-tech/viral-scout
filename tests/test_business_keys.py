"""Per-business keys: a business's own Facebook sign-in and ads tokens win over the shared .env (no network).

python -m unittest tests.test_business_keys -v
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from viral_scout.publish import connect


class R:
    def __init__(self, d):
        self._d = d

    def json(self):
        return self._d


class BusinessKeys(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "keys.env"
        self.cfg = {"name": "biz", "publish": {"env_file": str(self.file), "handles": {"instagram": "@biz"}}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_meta_uses_the_business_own_sign_in(self):
        self.file.write_text("META_USER_TOKEN=own-token\n", encoding="utf-8")
        seen = []

        def fake_get(url, params=None, timeout=None):
            seen.append(params.get("access_token"))
            if url.endswith("/me/accounts"):
                return R({"data": [{"id": "1", "name": "Biz", "access_token": "page-token",
                                    "instagram_business_account": {"id": "9", "username": "biz"}}]})
            return R({"data": []})

        with mock.patch.dict(os.environ, {"META_USER_TOKEN": "shared-token"}), \
                mock.patch.object(connect.config, "load_env"), mock.patch.object(connect.requests, "get", fake_get):
            connect.meta(self.cfg)
        self.assertEqual(set(seen), {"own-token"})
        self.assertIn("INSTAGRAM_ACCESS_TOKEN=page-token", self.file.read_text(encoding="utf-8"))

    def test_apply_own_puts_only_the_business_values(self):
        self.file.write_text("META_ADS_TOKEN=own-ads\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"META_ADS_TOKEN": "shared-ads", "TIKTOK_ADS_TOKEN": "shared-tt"}):
            used = connect.apply_own(self.cfg)
            self.assertEqual(used, ["META_ADS_TOKEN"])
            self.assertEqual(os.environ["META_ADS_TOKEN"], "own-ads")
            self.assertEqual(os.environ["TIKTOK_ADS_TOKEN"], "shared-tt")


if __name__ == "__main__":
    unittest.main()
