"""Command-line interface for WWPode."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

VERSION = "0.1.0"
PROJECT_ID_PATTERN = r"[A-Za-z][A-Za-z0-9-]*(\\.[A-Za-z][A-Za-z0-9-]*)+"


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
            'import std.{io}\n'
            '\n'
            'io.print("Hello from WWScript!")\n'
        ),
        "README.md": (
            f"# {project_name}\n\n"
            "A WWScript project managed with WWPode.\n\n"
            "Run the project with:\n\n"
            "```bash\n"
            "wws run main.wws\n"
            "```\n"
        ),
        ".gitignore": "__pycache__/\n*.py[cod]\n.venv/\n",
    }


def init_project(
    name: str | None = None,
    dry_run: bool = False,
    project_id: str | None = None,
) -> int:
    target = Path(name).expanduser() if name else Path.cwd()
    project_name = target.name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", project_name):
        print(
            "wwp: project name may contain only letters, numbers, '-' and '_' "
            "and must start with a letter or number",
            file=sys.stderr,
        )
        return 1

    resolved_id = project_id or f"com.example.{project_name}"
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wwp",
        description="WWPode package and project manager",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"WWPode {VERSION}",
    )
    commands = parser.add_subparsers(dest="command")
    init_command = commands.add_parser("init", help="create a WWScript project")
    init_command.add_argument("name", nargs="?", help="new project directory/name")
    init_command.add_argument(
        "--id",
        dest="project_id",
        help="project ID in reverse-DNS notation",
    )
    init_command.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be created without changing the filesystem",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(argv)
    if options.command == "init":
        return init_project(options.name, options.dry_run, options.project_id)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
