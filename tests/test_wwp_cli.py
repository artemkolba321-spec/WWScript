import contextlib
import io
import json
import tempfile
import zipfile
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

from src.wwp_cli import (
    add_dependency,
    init_project,
    install_dependencies,
    install_registry_package,
    list_dependencies,
    publish_package,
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
                'import library\nio.print(library.hello())'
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


    def test_publish_uploads_project_archive_to_registry(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            self.assertEqual(init_project(str(target)), 0)
            (target / ".wwp").mkdir()
            (target / ".wwp" / "ignored.txt").write_text("private", encoding="utf-8")
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = json.dumps({
                "package": {"downloadUrl": "/api/packages/com.example.demo/download"}
            }).encode("utf-8")

            with patch("src.wwp_cli.urllib.request.urlopen", return_value=response) as urlopen:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    result = publish_package(target, "https://registry.example")

            self.assertEqual(result, 0)
            request = urlopen.call_args.args[0]
            self.assertEqual(request.full_url, "https://registry.example/api/packages")
            self.assertIn(b'filename="package.wwp"', request.data)
            self.assertIn(b"project.toml", request.data)
            self.assertIn(b"main.wws", request.data)
            self.assertNotIn(b"ignored.txt", request.data)
            self.assertIn("published com.example.demo@0.1.0", output.getvalue())

    def test_republish_replaces_an_existing_registry_version(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            self.assertEqual(init_project(str(target)), 0)
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = json.dumps({
                "package": {"downloadUrl": "/api/packages/com.example.demo/download"}
            }).encode("utf-8")

            with patch("src.wwp_cli.urllib.request.urlopen", return_value=response) as urlopen:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    result = publish_package(
                        target, "https://registry.example", replace=True
                    )

            self.assertEqual(result, 0)
            request = urlopen.call_args.args[0]
            self.assertEqual(request.get_method(), "PUT")
            self.assertEqual(request.full_url, "https://registry.example/api/packages")
            self.assertIn("republished com.example.demo@0.1.0", output.getvalue())

    def test_publish_rejects_missing_entry_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            self.assertEqual(init_project(str(target)), 0)
            (target / "main.wws").unlink()
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                result = publish_package(target, "https://registry.example")
            self.assertEqual(result, 1)
            self.assertIn("entry file", errors.getvalue())


    def test_install_registry_package_by_exact_id(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "app"
            self.assertEqual(init_project(str(app)), 0)
            archive_buffer = io.BytesIO()
            with zipfile.ZipFile(archive_buffer, "w") as archive:
                archive.writestr(
                    "project.toml",
                    '[project]\\nid = "org.example.cool-lib"\\nname = "cool-lib"\\nversion = "1.2.3"\\nentry = "main.wws"\\n\\n[dependencies]\\n',
                )
                archive.writestr("main.wws", 'fn hello() { "hello" }')
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = archive_buffer.getvalue()
            with patch("src.wwp_cli.urllib.request.urlopen", return_value=response) as urlopen:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    result = install_registry_package(
                        "org.example.cool-lib", app, "https://registry.example"
                    )
            self.assertEqual(result, 0)
            self.assertEqual(
                urlopen.call_args.args[0],
                "https://registry.example/api/packages/org.example.cool-lib/download",
            )
            installed = app / ".wwp" / "packages" / "cool-lib"
            self.assertTrue((installed / "main.wws").is_file())
            lock = json.loads((app / "wwp.lock").read_text(encoding="utf-8"))
            self.assertEqual(lock["packages"]["cool-lib"]["id"], "org.example.cool-lib")
            self.assertEqual(lock["packages"]["cool-lib"]["version"], "1.2.3")
            self.assertIn("import cool-lib", output.getvalue())

    def test_install_registry_rejects_mismatched_package_id(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "app"
            self.assertEqual(init_project(str(app)), 0)
            archive_buffer = io.BytesIO()
            with zipfile.ZipFile(archive_buffer, "w") as archive:
                archive.writestr(
                    "project.toml",
                    '[project]\\nid = "org.example.other"\\nname = "other"\\nversion = "1.0.0"\\nentry = "main.wws"\\n',
                )
                archive.writestr("main.wws", "")
            response = MagicMock()
            response.__enter__.return_value = response
            response.read.return_value = archive_buffer.getvalue()
            with patch("src.wwp_cli.urllib.request.urlopen", return_value=response):
                errors = io.StringIO()
                with contextlib.redirect_stderr(errors):
                    result = install_registry_package("org.example.requested", app)
            self.assertEqual(result, 1)
            self.assertIn("does not match", errors.getvalue())
            self.assertFalse((app / ".wwp" / "packages" / "other").exists())

    def test_install_with_no_dependencies_creates_lockfile(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "demo"
            self.assertEqual(init_project(str(target)), 0)
            self.assertEqual(install_dependencies(target), 0)
            self.assertTrue((target / "wwp.lock").is_file())


if __name__ == "__main__":
    unittest.main()
