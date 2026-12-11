"""Command-line interface for WWPode project and package management."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import urllib.parse
import zipfile
from pathlib import Path

from .self_update import update_tool

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


VERSION = "0.2.0"
PROJECT_ID_PATTERN = r"[A-Za-z][A-Za-z0-9-]*(\.[A-Za-z][A-Za-z0-9-]*)+"
PACKAGE_NAME_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_-]*"


def _project_files(project_name: str, project_id: str) -> dict[str, str]:
    return {
        "project.toml": (
            "[project]\n"
            f'id = "{project_id}"\n'
            f'name = "{project_name}"\n'
            'version = "0.1.0"\n'
            'entry = "main.wws"\n'
            "\n"
            "[dependencies]\n"
        ),
        "main.wws": (
            "import std.{io}\n"
            "\n"
            'io.print("Hello from WWScript!")\n'
        ),
        "README.md": (
            f"# {project_name}\n\n"
            "A WWScript project managed with WWPode.\n\n"
            "Run the project with: wws run main.wws\n"
        ),
        ".gitignore": "__pycache__/\n*.py[cod]\n.venv/\n.wwp/\n",
    }


def _toml_value(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    raise ValueError(f"Unsupported TOML value: {type(value).__name__}")


def _serialize_manifest(manifest: dict) -> str:
    project = manifest.get("project")
    dependencies = manifest.get("dependencies", {})
    if not isinstance(project, dict) or not isinstance(dependencies, dict):
        raise ValueError("project.toml must contain [project] and [dependencies] tables")

    lines = ["[project]"]
    for key, value in project.items():
        lines.append(f"{key} = {_toml_value(value)}")

    lines.extend(["", "[dependencies]"])
    for name in sorted(dependencies):
        spec = dependencies[name]
        if isinstance(spec, dict):
            fields = [
                f"{key} = {_toml_value(value)}"
                for key, value in spec.items()
            ]
            rendered = "{ " + ", ".join(fields) + " }"
        else:
            rendered = _toml_value(spec)
        lines.append(f"{name} = {rendered}")
    return "\n".join(lines) + "\n"


def _read_manifest(project_dir: Path) -> dict:
    manifest_path = project_dir / "project.toml"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"project.toml not found in {project_dir}. Run 'wwp init' first."
        )
    try:
        return tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        raise ValueError(f"Cannot read project.toml: {error}") from error


def _write_manifest(project_dir: Path, manifest: dict):
    (project_dir / "project.toml").write_text(
        _serialize_manifest(manifest), encoding="utf-8"
    )


def init_project(
    name: str | None = None,
    dry_run: bool = False,
    project_id: str | None = None,
) -> int:
    target = Path(name).expanduser() if name else Path.cwd()
    project_name = target.name
    if not re.fullmatch(PACKAGE_NAME_PATTERN, project_name):
        print(
            "wwp: project name may contain only letters, numbers, '-' and '_' "
            "and must start with a letter or number",
            file=sys.stderr,
        )
        return 1

    resolved_id = project_id or f"com.example.{project_name.replace('_', '-')}"
    if not re.fullmatch(PROJECT_ID_PATTERN, resolved_id):
        print(
            "wwp: project ID must use reverse-DNS notation, "
            "for example com.example.my-project",
            file=sys.stderr,
        )
        return 1

    files = _project_files(project_name, resolved_id)
    conflicts = [
        str(target / filename)
        for filename in files
        if (target / filename).exists()
    ]
    if conflicts:
        print("wwp: refusing to overwrite existing files:", file=sys.stderr)
        for path in conflicts:
            print(f"  {path}", file=sys.stderr)
        return 1

    print(f"{'[dry-run] ' if dry_run else ''}Create WWPode project: {target}")
    print(f"  project ID: {resolved_id}")
    if not target.exists():
        print(f"  create directory: {target}")
    for filename in files:
        print(f"  create file: {target / filename}")

    if dry_run:
        print("Dry run complete. No files or directories were created.")
        return 0

    try:
        target.mkdir(parents=True, exist_ok=True)
        for filename, text in files.items():
            (target / filename).write_text(text, encoding="utf-8")
    except OSError as error:
        print(f"wwp: could not create project: {error}", file=sys.stderr)
        return 1

    print("Project created successfully.")
    print(f"Next: cd {target} && wws run main.wws")
    return 0


def _load_lock(project_dir: Path) -> dict:
    lock_path = project_dir / "wwp.lock"
    if not lock_path.is_file():
        return {"lock_version": 1, "packages": {}}
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot read wwp.lock: {error}") from error
    if not isinstance(lock, dict) or not isinstance(lock.get("packages", {}), dict):
        raise ValueError("wwp.lock has an invalid structure")
    lock.setdefault("lock_version", 1)
    lock.setdefault("packages", {})
    return lock


def _save_lock(project_dir: Path, lock: dict):
    (project_dir / "wwp.lock").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _safe_package_target(packages_dir: Path, name: str) -> Path:
    if not re.fullmatch(PACKAGE_NAME_PATTERN, name):
        raise ValueError(f"Invalid package name: {name!r}")
    root = packages_dir.resolve()
    target = (root / name).resolve()
    if target.parent != root:
        raise ValueError("Package path escapes the WWPode packages directory")
    return target


def _copy_local_package(source: Path, destination: Path):
    if not source.is_dir():
        raise FileNotFoundError(f"Local package directory not found: {source}")
    if not ((source / "project.toml").is_file() or (source / "main.wws").is_file()):
        raise ValueError(
            f"{source} is not a WWScript package (project.toml or main.wws missing)"
        )
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(
            ".git", ".wwp", ".venv", "__pycache__", "*.pyc"
        ),
    )


def _run_git(arguments: list[str], cwd: Path | None = None):
    try:
        result = subprocess.run(
            ["git", *arguments],
            cwd=str(cwd) if cwd else None,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except FileNotFoundError as error:
        raise RuntimeError("Git is required to install git-based packages") from error
    except subprocess.CalledProcessError as error:
        details = error.stderr.strip() or error.stdout.strip()
        raise RuntimeError(f"Git command failed: {details}") from error
    return result.stdout.strip()


def _install_one(
    project_dir: Path,
    packages_dir: Path,
    name: str,
    spec: dict,
    previous_lock: dict | None,
    update: bool,
) -> dict:
    destination = _safe_package_target(packages_dir, name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.is_symlink() or not destination.is_dir():
            raise ValueError(f"Refusing to replace non-directory package target: {destination}")
        shutil.rmtree(destination)

    if "path" in spec:
        source = Path(spec["path"]).expanduser()
        if not source.is_absolute():
            source = (project_dir / source).resolve()
        source = source.resolve()
        if (
            source == project_dir.resolve()
            or project_dir.resolve() in source.parents
            or source in project_dir.resolve().parents
        ):
            raise ValueError("A local dependency cannot contain or point inside the consuming project")
        _copy_local_package(source, destination)
        return {"type": "path", "path": str(spec["path"]), "resolved": str(source)}

    if "git" in spec:
        url = str(spec["git"])
        if not (url.startswith("https://") or url.startswith("ssh://") or url.startswith("git@")):
            raise ValueError("Git package URL must use https://, ssh://, or git@")
        ref = spec.get("ref")
        clone_args = ["clone", "--depth", "1"]
        if ref:
            clone_args.extend(["--branch", str(ref)])
        clone_args.extend([url, str(destination)])
        _run_git(clone_args)

        locked_commit = None
        if previous_lock and not update:
            locked_commit = previous_lock.get("commit")
        if locked_commit:
            _run_git(["fetch", "--depth", "1", "origin", str(locked_commit)], cwd=destination)
            _run_git(["checkout", "--detach", str(locked_commit)], cwd=destination)

        commit = _run_git(["rev-parse", "HEAD"], cwd=destination)
        if not ((destination / "project.toml").is_file() or (destination / "main.wws").is_file()):
            raise ValueError(f"Git repository {url} does not contain a WWScript package")
        return {
            "type": "git",
            "url": url,
            "ref": str(ref) if ref else None,
            "commit": commit,
        }

    raise ValueError(
        f"Dependency {name!r} must declare either 'path' or 'git' in project.toml"
    )



def install_registry_package(package_id: str, project_dir: Path | None = None,
                             registry_url: str | None = None) -> int:
    """Install the latest Registry version using the exact Package ID."""
    project_dir = (project_dir or Path.cwd()).expanduser().resolve()
    registry_url = (registry_url or os.environ.get("WWP_REGISTRY_URL")
                    or "https://wwpode.onrender.com").rstrip("/")
    if not re.fullmatch(PROJECT_ID_PATTERN, package_id):
        print("wwp: package ID must use reverse-DNS notation", file=sys.stderr)
        return 1
    packages_dir = project_dir / ".wwp" / "packages"
    try:
        _read_manifest(project_dir)
        packages_dir.mkdir(parents=True, exist_ok=True)
        url = registry_url + "/api/packages/" + urllib.parse.quote(package_id, safe="") + "/download"
        print(f"wwp: downloading {package_id}...")
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                data = response.read(50 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            try:
                details = json.loads(details).get("error", details)
            except json.JSONDecodeError:
                pass
            raise RuntimeError(f"Registry request failed (HTTP {error.code}): {details}") from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Could not connect to Registry: {error.reason}") from error
        if len(data) > 50 * 1024 * 1024:
            raise ValueError("Downloaded package exceeds the 50 MB limit")

        with tempfile.TemporaryDirectory(prefix="wwp-install-", dir=packages_dir) as temporary:
            staging = Path(temporary) / "package"
            staging.mkdir()
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > 1000:
                    raise ValueError("Package archive contains too many files")
                total = 0
                names = set()
                for info in entries:
                    name = info.filename
                    mode = (info.external_attr >> 16) & 0xFFFF
                    if (not name or name.startswith("/") or chr(92) in name
                            or re.match(r"^[A-Za-z]:", name)
                            or ".." in Path(name).parts
                            or (mode & 0o170000) == 0o120000 or name in names):
                        raise ValueError("Package archive contains an unsafe or duplicate path")
                    names.add(name)
                    total += info.file_size
                    if total > 100 * 1024 * 1024:
                        raise ValueError("Expanded package exceeds 100 MB")
                    target = (staging / name).resolve()
                    if target != staging.resolve() and staging.resolve() not in target.parents:
                        raise ValueError("Package archive contains an unsafe path")
                if "project.toml" not in names:
                    raise ValueError("Package archive must contain root project.toml")
                archive.extractall(staging)

            manifest = _read_manifest(staging)
            project = manifest.get("project")
            if not isinstance(project, dict) or project.get("id") != package_id:
                raise ValueError("Downloaded package ID does not match the requested ID")
            # The reverse-DNS ID is the package identity. Use its final
            # segment as the local import directory; display name is not an identifier.
            name = package_id.rsplit(".", 1)[-1]
            if not re.fullmatch(PACKAGE_NAME_PATTERN, name):
                raise ValueError("Package ID suffix cannot be used as a safe package directory")
            import_name = name.replace("-", "_")
            if import_name[0].isdigit():
                import_name = "_" + import_name
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", import_name):
                raise ValueError("Package ID suffix cannot be converted to a WWS import name")
            version = project.get("version")
            version_pattern = r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?"
            if not isinstance(version, str) or not re.fullmatch(version_pattern, version):
                raise ValueError("Downloaded package has an invalid version")
            entry = project.get("entry", "main.wws")
            if (not isinstance(entry, str) or not entry.endswith(".wws")
                    or Path(entry).is_absolute() or chr(92) in entry
                    or ".." in Path(entry).parts or not (staging / entry).is_file()
                    or not (staging / entry).resolve().is_relative_to(staging.resolve())):
                raise ValueError("Downloaded package has an invalid or missing entry file")

            destination = _safe_package_target(packages_dir, name)
            if destination.exists():
                if destination.is_symlink() or not destination.is_dir():
                    raise ValueError("Refusing to replace unsafe package target")
                shutil.rmtree(destination)
            shutil.copytree(staging, destination,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        lock = _load_lock(project_dir)
        lock.setdefault("packages", {})[name] = {
            "type": "registry", "id": package_id, "version": version,
            "registry": registry_url,
        }
        _save_lock(project_dir, lock)
        print(f"wwp: installed {package_id}@{version} as '{name}'")
        print(f"wwp: import it with: import {import_name}")
        return 0
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
        print(f"wwp: {error}", file=sys.stderr)
        return 1


def install_dependencies(
    project_dir: Path | None = None,
    update: bool = False,
    only: str | None = None,
) -> int:
    project_dir = (project_dir or Path.cwd()).expanduser().resolve()
    try:
        manifest = _read_manifest(project_dir)
        dependencies = manifest.get("dependencies", {})
        if not isinstance(dependencies, dict):
            raise ValueError("[dependencies] must be a TOML table")
        if only is not None and only not in dependencies:
            raise ValueError(f"Dependency {only!r} is not declared")
        lock = _load_lock(project_dir)
        previous_packages = lock.get("packages", {})
        packages_dir = project_dir / ".wwp" / "packages"
        packages_dir.mkdir(parents=True, exist_ok=True)

        installed = {} if only is None else dict(previous_packages)
        selected = dependencies.items() if only is None else [(only, dependencies[only])]
        for name, spec in selected:
            if not isinstance(spec, dict):
                raise ValueError(
                    f"Dependency {name!r} must use a {{ path = ... }} or {{ git = ... }} source"
                )
            print(f"wwp: installing {name}...")
            previous = previous_packages.get(name)
            installed[name] = _install_one(
                project_dir, packages_dir, name, spec, previous, update
            )
        lock["packages"] = installed
        _save_lock(project_dir, lock)
        print(f"wwp: installed {len(installed)} package(s)")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"wwp: {error}", file=sys.stderr)
        return 1


def add_dependency(
    name: str,
    path: str | None = None,
    git: str | None = None,
    ref: str | None = None,
    project_dir: Path | None = None,
) -> int:
    project_dir = (project_dir or Path.cwd()).expanduser().resolve()
    if not re.fullmatch(PACKAGE_NAME_PATTERN, name):
        print(f"wwp: invalid package name {name!r}", file=sys.stderr)
        return 1
    if bool(path) == bool(git):
        print("wwp: specify exactly one of --path or --git", file=sys.stderr)
        return 1
    if ref and not git:
        print("wwp: --ref can only be used with --git", file=sys.stderr)
        return 1

    try:
        manifest = _read_manifest(project_dir)
        dependencies = manifest.setdefault("dependencies", {})
        if name in dependencies:
            raise ValueError(f"Dependency {name!r} already exists")
        if path:
            source = Path(path).expanduser()
            if not source.is_absolute():
                source = (project_dir / source).resolve()
            if not source.is_dir():
                raise FileNotFoundError(f"Local package directory not found: {source}")
            spec = {"path": Path(path).as_posix()}
        else:
            spec = {"git": git}
            if ref:
                spec["ref"] = ref
        dependencies[name] = spec
        _write_manifest(project_dir, manifest)
        print(f"wwp: added dependency {name}")
        return install_dependencies(project_dir)
    except (OSError, ValueError) as error:
        print(f"wwp: {error}", file=sys.stderr)
        return 1


def remove_dependency(name: str, project_dir: Path | None = None) -> int:
    project_dir = (project_dir or Path.cwd()).expanduser().resolve()
    try:
        manifest = _read_manifest(project_dir)
        dependencies = manifest.setdefault("dependencies", {})
        if name not in dependencies:
            raise ValueError(f"Dependency {name!r} is not declared")
        del dependencies[name]
        _write_manifest(project_dir, manifest)

        packages_dir = project_dir / ".wwp" / "packages"
        target = _safe_package_target(packages_dir, name)
        if target.exists():
            if target.is_symlink() or not target.is_dir():
                raise ValueError(f"Refusing to remove unexpected package target: {target}")
            shutil.rmtree(target)
        lock = _load_lock(project_dir)
        lock.get("packages", {}).pop(name, None)
        _save_lock(project_dir, lock)
        print(f"wwp: removed dependency {name}")
        return 0
    except (OSError, ValueError) as error:
        print(f"wwp: {error}", file=sys.stderr)
        return 1


def list_dependencies(project_dir: Path | None = None) -> int:
    project_dir = (project_dir or Path.cwd()).expanduser().resolve()
    try:
        manifest = _read_manifest(project_dir)
        dependencies = manifest.get("dependencies", {})
        if not dependencies:
            print("No dependencies declared.")
            return 0
        lock = _load_lock(project_dir)
        installed = lock.get("packages", {})
        for name, spec in sorted(dependencies.items()):
            if isinstance(spec, dict):
                source = spec.get("path") or spec.get("git") or "unknown source"
            else:
                source = str(spec)
            status = "installed" if name in installed else "not installed"
            print(f"{name}  {source}  ({status})")
        return 0
    except (OSError, ValueError) as error:
        print(f"wwp: {error}", file=sys.stderr)
        return 1



def publish_package(
    project_dir: Path | None = None,
    registry_url: str | None = None,
    replace: bool = False,
) -> int:
    """Validate, archive, and publish or replace the current Registry version."""
    project_dir = (project_dir or Path.cwd()).expanduser().resolve()
    registry_url = (registry_url or os.environ.get("WWP_REGISTRY_URL") or "https://wwpode.onrender.com").rstrip("/")

    try:
        manifest = _read_manifest(project_dir)
        project = manifest.get("project")
        if not isinstance(project, dict):
            raise ValueError("project.toml must contain a [project] table")

        package_id = project.get("id")
        name = project.get("name")
        version = project.get("version")
        entry = project.get("entry", "main.wws")
        if not isinstance(package_id, str) or not re.fullmatch(PROJECT_ID_PATTERN, package_id):
            raise ValueError("project.id must use reverse-DNS notation")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("project.name must be a non-empty string")
        if not isinstance(version, str) or not re.fullmatch(
            r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?",
            version,
        ):
            raise ValueError("project.version must be a valid version such as 1.0.0")
        if (
            not isinstance(entry, str)
            or not entry.endswith(".wws")
            or Path(entry).is_absolute()
            or "\\" in entry
            or ".." in Path(entry).parts
        ):
            raise ValueError("project.entry must be a safe relative .wws path")
        entry_path = project_dir / entry
        if not entry_path.is_file() or not entry_path.resolve().is_relative_to(project_dir):
            raise ValueError(f"Package entry file not found or unsafe: {entry}")

        excluded_dirs = {".git", ".wwp", ".venv", "venv", "__pycache__", "node_modules"}
        archive_buffer = io.BytesIO()
        with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for current, directories, filenames in os.walk(project_dir, followlinks=False):
                current_path = Path(current)
                directories[:] = [
                    directory for directory in directories
                    if directory not in excluded_dirs
                    and not (current_path / directory).is_symlink()
                ]
                for filename in filenames:
                    file_path = current_path / filename
                    if file_path.is_symlink() or not file_path.is_file():
                        continue
                    relative = file_path.relative_to(project_dir).as_posix()
                    archive.write(file_path, relative)

        package_bytes = archive_buffer.getvalue()
        if len(package_bytes) > 50 * 1024 * 1024:
            raise ValueError("The .wwp archive exceeds the Registry upload limit of 50 MB")

        boundary = "----WWPodeBoundary7MA4YWxkTrZu0gW"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="package"; filename="package.wwp"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + package_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
        endpoint = registry_url + "/api/packages"
        request = urllib.request.Request(
            endpoint,
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="PUT" if replace else "POST",
        )

        action = "republishing" if replace else "publishing"
        print(f"wwp: {action} {package_id}@{version}...")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            try:
                details = json.loads(details).get("error", details)
            except json.JSONDecodeError:
                pass
            raise RuntimeError(f"Registry rejected the package (HTTP {error.code}): {details}") from error
        except urllib.error.URLError as error:
            raise RuntimeError(
                f"Could not connect to WWPode Registry at {registry_url}: {error.reason}"
            ) from error

        published = result.get("package", {})
        verb = "republished" if replace else "published"
        print(f"wwp: {verb} {package_id}@{version} successfully")
        if published.get("downloadUrl"):
            print(f"wwp: Registry download endpoint: {registry_url}{published['downloadUrl']}")
        return 0
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
        print(f"wwp: {error}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wwp",
        description="WWPode project and package manager",
    )
    parser.add_argument("--version", action="version", version=f"WWPode {VERSION}")
    commands = parser.add_subparsers(dest="command")

    init_command = commands.add_parser("init", help="create a WWScript project")
    init_command.add_argument("name", nargs="?", help="new project directory/name")
    init_command.add_argument("--id", dest="project_id", help="project ID in reverse-DNS notation")
    init_command.add_argument("--dry-run", action="store_true", help="preview without creating files")

    add_command = commands.add_parser("add", help="add and install a package dependency")
    add_command.add_argument("name", help="dependency name used by import")
    source = add_command.add_mutually_exclusive_group(required=True)
    source.add_argument("--path", help="local package directory")
    source.add_argument("--git", help="Git repository URL")
    add_command.add_argument("--ref", help="Git branch or tag")

    remove_command = commands.add_parser("remove", help="remove a package dependency")
    remove_command.add_argument("name")
    install_command = commands.add_parser("install", help="install dependencies or a Registry package by Package ID")
    install_command.add_argument("package_id", nargs="?", help="exact reverse-DNS Package ID")
    install_command.add_argument("--registry", help="Registry base URL (or set WWP_REGISTRY_URL)")
    publish_command = commands.add_parser("publish", help="publish a new package version to WWPode Registry")
    publish_command.add_argument("--registry", help="Registry base URL (or set WWP_REGISTRY_URL)")
    republish_command = commands.add_parser("republish", help="replace the already published package version")
    republish_command.add_argument("--registry", help="Registry base URL (or set WWP_REGISTRY_URL)")
    update_command = commands.add_parser("update", help="update dependencies to their selected refs")
    update_command.add_argument("name", nargs="?", help="optional dependency name")
    commands.add_parser("list", help="list declared and installed dependencies")
    commands.add_parser("upgrade", help="upgrade WWPode and WWScript to the latest release")
    downgrade_command = commands.add_parser("downgrade", help="choose another WWPode/WWScript release")
    downgrade_command.add_argument("version", help="exact Git tag to install, including the leading v (example: v1.2.0)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(argv)
    if options.command == "init":
        return init_project(options.name, options.dry_run, options.project_id)
    if options.command == "add":
        return add_dependency(options.name, options.path, options.git, options.ref)
    if options.command == "remove":
        return remove_dependency(options.name)
    if options.command == "install":
        if options.package_id:
            return install_registry_package(options.package_id, registry_url=options.registry)
        return install_dependencies()
    if options.command == "publish":
        return publish_package(registry_url=options.registry)
    if options.command == "republish":
        return publish_package(registry_url=options.registry, replace=True)
    if options.command == "update":
        if options.name:
            try:
                manifest = _read_manifest(Path.cwd())
                if options.name not in manifest.get("dependencies", {}):
                    raise ValueError(f"Dependency {options.name!r} is not declared")
            except (OSError, ValueError) as error:
                print(f"wwp: {error}", file=sys.stderr)
                return 1
        return install_dependencies(update=True, only=options.name)
    if options.command == "list":
        return list_dependencies()
    if options.command == "upgrade":
        return update_tool()
    if options.command == "downgrade":
        return update_tool(options.version, downgrade=True)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
