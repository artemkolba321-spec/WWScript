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

    def test_wwc_001_is_warning_not_syntax_error(self):
        with tempfile.TemporaryDirectory() as directory:
            source = 'name := "Ada"\nio.print("Hello " + name)'
            path = self.make_source(directory, "style.wws", source)
            errors = io.StringIO()
            output = io.StringIO()
            with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(output):
                result = check_file(path)
            self.assertEqual(result, 0)
            self.assertIn("WWC.001", errors.getvalue())
            self.assertIn("WARNING", errors.getvalue())
            self.assertIn("Syntax OK", output.getvalue())

    def test_explain_command_looks_up_diagnostic_offline(self):
        from src.cli import main

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = main(["explain", "WWS-SYN-001"])
        self.assertEqual(result, 0)
        self.assertIn("Syntax Error", output.getvalue())
        self.assertIn("Reference: https://", output.getvalue())

    def test_run_executes_source_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = 'import std.io\nio.print("Hello from WWScript")'
            path = self.make_source(directory, "hello.wws", source)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = run_file(path)
            self.assertEqual(result, 0)
            self.assertIn("Hello from WWScript", output.getvalue())

    def test_run_imports_module_exported_by_installed_wwp_package(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            package_root = project / ".wwp" / "packages" / "my-project"
            package_root.mkdir(parents=True)
            (package_root / "project.toml").write_text(
                '[project]\n'
                'id = "com.example.my-project"\n'
                'name = "my-project"\n'
                'version = "1.0.0"\n'
                'entry = "main.wws"\n',
                encoding="utf-8",
            )
            (package_root / "main.wws").write_text(
                'import std.{io}\n'
                'mod test { fn main() { io.print("WWP hello") } }',
                encoding="utf-8",
            )
            main_path = self.make_source(
                directory,
                "main.wws",
                "import test\ntest.main()",
            )

            output = io.StringIO()
            errors = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = run_file(main_path)

            self.assertEqual(result, 0, errors.getvalue())
            self.assertEqual(output.getvalue().strip(), "WWP hello")

    def test_run_discards_partial_output_when_runtime_error_occurs(self):
        with tempfile.TemporaryDirectory() as directory:
            source = (
                'io.print("this must not appear")\n'
                'missingName'
            )
            path = self.make_source(directory, "runtime_error.wws", source)
            output = io.StringIO()
            errors = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = run_file(path)
            self.assertEqual(result, 1)
            self.assertEqual(output.getvalue(), "")
            self.assertIn("[Runtime Error] WWS-RUN-001", errors.getvalue())

    def test_run_reports_unexpected_token_as_syntax_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_source(
                directory, "invalid.wws", "let value = 1 unexpected token"
            )
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = run_file(path)
            self.assertEqual(result, 1)
            self.assertIn("[Syntax Error] WWS-SYN-001", errors.getvalue())
            self.assertNotIn("[Runtime Error]", errors.getvalue())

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
