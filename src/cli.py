"""Command-line interface for WWScript."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .diagnostics import find_guide_by_code, format_diagnostic, format_guide

from .lexer import LexerError
from .linter import lint
from .parser import ParserError, parse
from .runtime import BackendError, Interpreter, WWSRuntimeError
from .self_update import update_tool

VERSION = "0.1.0"


def _read_source(path_text: str) -> tuple[Path, str]:
    path = Path(path_text).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"WWScript file not found: {path}")
    if not path.is_file():
        raise IsADirectoryError(f"Not a file: {path}")
    if path.suffix != ".wws":
        raise ValueError(f"Expected a .wws file, got: {path}")
    return path, path.read_text(encoding="utf-8")


def _print_wwc_warnings(program, source: str) -> None:
    for diagnostic in lint(program, source):
        print(
            f"{diagnostic.severity} {diagnostic.code}: {diagnostic.message}",
            file=sys.stderr,
        )


def run_file(path_text: str) -> int:
    try:
        path, source = _read_source(path_text)
        program = parse(source)
        buffered_output = []
        interpreter = Interpreter(
            output_function=buffered_output.append,
            module_paths=[path.parent / ".wwp" / "packages", path.parent]
        )
        interpreter.interpret(program)

        # Publish program output and style warnings only after successful execution.
        _print_wwc_warnings(program, source)
        for line in buffered_output:
            print(line)
        return 0
    except BackendError as error:
        print("wws: " + format_diagnostic(error, filename=path_text), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError, LexerError, ParserError,
            WWSRuntimeError, EOFError, KeyboardInterrupt) as error:
        print("wws: " + format_diagnostic(error, filename=path_text), file=sys.stderr)
        return 1


def check_file(path_text: str) -> int:
    try:
        path, source = _read_source(path_text)
        program = parse(source)
        _print_wwc_warnings(program, source)
        print(f"Syntax OK: {path}")
        return 0
    except (OSError, UnicodeError, ValueError, LexerError, ParserError) as error:
        print("wws: " + format_diagnostic(error, filename=path_text), file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wws",
        description="WWScript command-line tools",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"WWScript {VERSION}",
    )
    commands = parser.add_subparsers(dest="command")

    run_command = commands.add_parser("run", help="execute a .wws file")
    run_command.add_argument("file", help="path to the .wws file")

    check_command = commands.add_parser("check", help="check .wws syntax without running it")
    check_command.add_argument("file", help="path to the .wws file")

    explain_command = commands.add_parser(
        "explain", help="look up a WWScript diagnostic offline"
    )
    explain_command.add_argument("code", help="diagnostic code, for example WWS-SYN-001")

    commands.add_parser("upgrade", help="upgrade WWScript and WWPode to the latest release")
    downgrade_command = commands.add_parser("downgrade", help="choose another WWScript/WWPode release")
    downgrade_command.add_argument("version", help="exact Git tag to install, including the leading v (example: v1.2.0)")

    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)

    # Convenience form: wws main.wws
    if arguments and arguments[0].endswith(".wws"):
        arguments.insert(0, "run")

    parser = build_parser()
    options = parser.parse_args(arguments)

    if options.command == "run":
        return run_file(options.file)
    if options.command == "check":
        return check_file(options.file)
    if options.command == "explain":
        guide = find_guide_by_code(options.code)
        if guide is None:
            print(f"Unknown WWScript diagnostic code: {options.code}", file=sys.stderr)
            return 1
        print(format_guide(guide))
        return 0
    if options.command == "upgrade":
        return update_tool()
    if options.command == "downgrade":
        return update_tool(options.version, downgrade=True)

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
