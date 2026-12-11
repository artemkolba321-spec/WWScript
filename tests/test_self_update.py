import contextlib
import io
import unittest
from unittest.mock import patch

from src.self_update import _choose_release, update_tool


class SelfUpdateTests(unittest.TestCase):
    def test_selects_latest_stable_release_for_upgrade(self):
        releases = [
            {"tag_name": "2.0.0", "draft": False, "prerelease": False},
            {"tag_name": "1.0.0", "draft": False, "prerelease": False},
        ]
        self.assertEqual(_choose_release(releases, None, False)["tag_name"], "2.0.0")

    def test_selects_requested_release_for_downgrade(self):
        releases = [{"tag_name": "1.2.0"}, {"tag_name": "1.0.0"}]
        self.assertEqual(_choose_release(releases, "1.0.0", False)["tag_name"], "1.0.0")

    def test_downgrade_accepts_plain_semver_tag(self):
        releases = [{"tag_name": "1.0.0"}]
        self.assertEqual(_choose_release(releases, "1.0.0", False)["tag_name"], "1.0.0")

    def test_downgrade_accepts_v_prefixed_version(self):
        releases = [{"tag_name": "1.0.0"}]
        self.assertEqual(_choose_release(releases, "v1.0.0", False)["tag_name"], "1.0.0")

    def test_downgrade_matches_v_prefixed_release_tag(self):
        releases = [{"tag_name": "v1.0.0"}]
        self.assertEqual(_choose_release(releases, "1.0.0", False)["tag_name"], "v1.0.0")

    def test_downgrade_requires_explicit_tag(self):
        with self.assertRaisesRegex(ValueError, "exact tag"):
            _choose_release([{"tag_name": "1.0.0"}], None, True)

    def test_rejects_unknown_release_version(self):
        with self.assertRaisesRegex(ValueError, "was not found"):
            _choose_release([{"tag_name": "1.0.0"}], "9.9.9", False)

    def test_reports_when_no_releases_exist(self):
        with patch("src.self_update._stable_releases", return_value=[]):
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = update_tool()
        self.assertEqual(result, 1)
        self.assertIn("No stable GitHub Releases", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
