"""Command-line interface for WWPode."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

VERSION = "0.1.0"


def _project_files(project_name: str) -> dict[str, str]:
    return {
        "wwp.toml": (
            "[project]\n"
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


def init_project(name: str | None = None, dry_run: bool = False) -> int:
    project_name = name or Path.cwd().name
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", project_name):
        print(
            "wwp: project name may contain only letters, numbers, '-' and '_' "
            "and must start with a letter or number",
            file=sys.stderr,
        )
        return 1

    target = Path(name).expanduser() if name else Path.cwd()
    files = _project_files(project_name)

    conflicts = [str(target / filename) for filename in files if (target / filename).exists()]
    if conflicts:
        print("wwp: refusing to overwrite existing files:", file=sys.stderr)
        for path in conflicts:
            print(f"  {path}", file=sys.stderr)
        return 1

    print(f"{'[dry-run] ' if dry_run else ''}Create WWPode project: {target}")
    if not target.exists():
        print(f"  create directory: {target}")
    for filename in files:
        print(f"  create file: {target / filename}")

    if dry_run:
        print("Dry run complete. No files or directories were created.")
        return 0

    try:
        target.mkdir(parents=True, exist_ok=True)
        for filename, content in files.items():
            (target / filename).write_text(content, encoding="utf-8")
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
        "--dry-run",
        action="store_true",
        help="show what would be created without changing the filesystem",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    options = build_parser().parse_args(argv)
    if options.command == "init":
        return init_project(options.name, options.dry_run)
    build_parser().print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
