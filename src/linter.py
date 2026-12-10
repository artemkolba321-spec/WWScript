"""Static WWC style diagnostics for WWScript source code."""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any

from . import ast


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str
    message: str


def _walk(value: Any):
    if is_dataclass(value):
        yield value
        for item in fields(value):
            yield from _walk(getattr(value, item.name))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item)


def _is_string_literal(value: Any) -> bool:
    return isinstance(value, ast.Literal) and isinstance(value.value, str)


def lint(program: ast.Program, source: str) -> list[Diagnostic]:
    """Return non-fatal WWC style warnings for a parsed program."""
    diagnostics = []

    for node in _walk(program):
        if (
            isinstance(node, ast.BinaryExpression)
            and node.operator == "+"
            and (
                (_is_string_literal(node.left) and not _is_string_literal(node.right))
                or (_is_string_literal(node.right) and not _is_string_literal(node.left))
            )
        ):
            diagnostics.append(Diagnostic(
                "WWC.001",
                "WARNING",
                "Prefer reference interpolation such as ^(userName) inside a string "
                "instead of concatenating text and a value with '+'. "
                "This is a style warning, not a syntax error.",
            ))

    for line_number, line in enumerate(source.splitlines(), start=1):
        prefix = line[:len(line) - len(line.lstrip(" \t"))]
        if not prefix:
            continue
        if "\t" in prefix or len(prefix) % 4 != 0:
            diagnostics.append(Diagnostic(
                "WWC.002",
                "WARNING",
                f"Line {line_number}: indent with groups of four spaces; do not use tabs.",
            ))

    return diagnostics
