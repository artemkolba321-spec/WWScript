import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from src.cli import check_file, run_file


class CLITests(unittest.TestCase):
    def make_source(self, directory, name, source):
        path = Path(directory) / name
        path.write_text(source, encoding="utf-8")
        return str(path)

    def test_check_accepts_valid_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_source(directory, "valid.wws", "let answer = 42")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = check_file(path)
            self.assertEqual(result, 0)
            self.assertIn("Syntax OK", output.getvalue())

    def test_check_rejects_invalid_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_source(directory, "invalid.wws", "let =")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = check_file(path)
            self.assertEqual(result, 1)
            self.assertIn("wws:", errors.getvalue())

    def test_run_executes_source_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = 'import std.io\nio.print("Hello from WWScript")'
            path = self.make_source(directory, "hello.wws", source)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = run_file(path)
            self.assertEqual(result, 0)
            self.assertIn("Hello from WWScript", output.getvalue())

    def test_run_rejects_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = str(Path(directory) / "missing.wws")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = run_file(missing)
            self.assertEqual(result, 1)
            self.assertIn("not found", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
