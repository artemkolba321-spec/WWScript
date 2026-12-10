import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from src.wwp_cli import (
    add_dependency,
    init_project,
    install_dependencies,
    list_dependencies,
    remove_dependency,
)
from src.parser import parse
from src.runtime import Interpreter


class WWPodeCLITests(unittest.TestCase):
    def test_init_creates_project_files_and_default_id(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = init_project(str(target))
            self.assertEqual(result, 0)
            self.assertTrue((target / "project.toml").is_file())
            self.assertTrue((target / "main.wws").is_file())
            manifest = (target / "project.toml").read_text(encoding="utf-8")
            self.assertIn('id = "com.example.demo"', manifest)
            self.assertIn('name = "demo"', manifest)

    def test_init_accepts_custom_project_id(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            result = init_project(str(target), project_id="org.example.demo")
            self.assertEqual(result, 0)
            manifest = (target / "project.toml").read_text(encoding="utf-8")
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

    def test_add_install_list_and_remove_local_dependency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            library = root / "library"
            self.assertEqual(init_project(str(app)), 0)
            self.assertEqual(init_project(str(library)), 0)
            (library / "main.wws").write_text(
                'fn hello() { "hello from installed package" }',
                encoding="utf-8",
            )

            self.assertEqual(
                add_dependency("library", path="../library", project_dir=app),
                0,
            )
            installed = app / ".wwp" / "packages" / "library"
            self.assertTrue((installed / "main.wws").is_file())
            self.assertTrue((app / "wwp.lock").is_file())

            runtime_output = []
            Interpreter(
                output_function=runtime_output.append,
                module_paths=[app / ".wwp" / "packages"],
            ).interpret(parse(
                'import library\\nio.print(library.hello())'
            ))
            self.assertEqual(runtime_output, ["hello from installed package"])

            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(list_dependencies(app), 0)
            self.assertIn("installed", output.getvalue())

            self.assertEqual(remove_dependency("library", project_dir=app), 0)
            self.assertFalse(installed.exists())
            self.assertNotIn(
                "library",
                (app / "project.toml").read_text(encoding="utf-8"),
            )

    def test_install_with_no_dependencies_creates_lockfile(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            self.assertEqual(init_project(str(target)), 0)
            self.assertEqual(install_dependencies(target), 0)
            self.assertTrue((target / "wwp.lock").is_file())


if __name__ == "__main__":
    unittest.main()
