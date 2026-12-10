import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from src.wwp_cli import init_project


class WWPodeCLITests(unittest.TestCase):
    def test_init_creates_project_files_and_default_id(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = init_project(str(target))
            self.assertEqual(result, 0)
            self.assertTrue((target / "wwp.toml").is_file())
            self.assertTrue((target / "main.wws").is_file())
            self.assertTrue((target / "README.md").is_file())
            manifest = (target / "wwp.toml").read_text(encoding="utf-8")
            self.assertIn('id = "com.example.demo"', manifest)
            self.assertIn('name = "demo"', manifest)

    def test_init_accepts_custom_project_id(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            result = init_project(str(target), project_id="org.example.demo")
            self.assertEqual(result, 0)
            manifest = (target / "wwp.toml").read_text(encoding="utf-8")
            self.assertIn('id = "org.example.demo"', manifest)

    def test_init_rejects_invalid_project_id(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = init_project(str(target), project_id="demo")
            self.assertEqual(result, 1)
            self.assertFalse(target.exists())
            self.assertIn("reverse-DNS", errors.getvalue())

    def test_dry_run_does_not_create_files(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = init_project(str(target), dry_run=True)
            self.assertEqual(result, 0)
            self.assertFalse(target.exists())
            self.assertIn("com.example.demo", output.getvalue())
            self.assertIn("Dry run complete", output.getvalue())

    def test_init_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            target.mkdir()
            (target / "main.wws").write_text("keep me", encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = init_project(str(target))
            self.assertEqual(result, 1)
            self.assertEqual((target / "main.wws").read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
