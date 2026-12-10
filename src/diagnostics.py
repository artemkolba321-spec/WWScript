"""Offline-first error knowledge base and diagnostic formatting for WWScript."""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import quote_plus

DOCS_BASE = "https://github.com/artemkolba321-spec/WWScript/blob/main/docs/diagnostics.md"


@dataclass(frozen=True)
class ErrorGuide:
    code: str
    category: str
    title: str
    cause: str
    fix: str
    reference_url: str


_GUIDES = (
    ErrorGuide(
        "WWS-SYN-001", "Syntax Error", "Unexpected or missing token",
        "The parser found a token that does not fit the expected WWScript grammar.",
        "Check the reported line and column, then verify braces, parentheses, commas, and expressions.",
        DOCS_BASE + "#syntax-errors",
    ),
    ErrorGuide(
        "WWS-RUN-001", "Runtime Error", "Execution failed",
        "A value, operation, or function failed while the program was executing.",
        "Inspect the error message and call stack, then check the values and operations at the failing location.",
        DOCS_BASE + "#runtime-errors",
    ),
    ErrorGuide(
        "WWS-IMP-001", "Import Error", "Module could not be imported",
        "The requested module may be misspelled, unavailable, or outside the module search paths.",
        "Check the import path, package installation, and the module entry file.",
        DOCS_BASE + "#import-errors",
    ),
    ErrorGuide(
        "WWS-INP-001", "Input Error", "Input could not be read",
        "The input operation failed or received data in an unexpected form.",
        "Check the input source and validate the value before using it.",
        DOCS_BASE + "#input-errors",
    ),
    ErrorGuide(
        "WWS-KEY-001", "Keyboard Error", "Keyboard operation was interrupted",
        "The process received a keyboard interruption while it was running.",
        "If this was intentional, restart the command. Otherwise check the terminal or input device.",
        DOCS_BASE + "#keyboard-errors",
    ),
    ErrorGuide(
        "WWS-EOF-001", "EOF Error", "Unexpected end of input",
        "The program expected more input, but the input stream ended.",
        "Provide the required input or handle the end-of-input condition.",
        DOCS_BASE + "#eof-errors",
    ),
    ErrorGuide(
        "WWS-BACK-001", "Backend Error", "WWScript interpreter failure",
        "An internal interpreter component failed. This usually indicates a defect in WWScript itself or an incompatible internal change, not an ordinary mistake in the user's program.",
        "Save the full diagnostic and report it to the WWScript maintainers with the interpreter version and a minimal reproduction. Do not treat it as a normal user-code runtime error.",
        DOCS_BASE + "#backend-errors",
    ),
)


def classify_exception(error: BaseException) -> str:
    """Map host exceptions to the public WWScript diagnostic categories."""
    if type(error).__name__ == "BackendError":
        return "Backend Error"
    if isinstance(error, EOFError):
        return "EOF Error"
    if isinstance(error, KeyboardInterrupt):
        return "Keyboard Error"
    if isinstance(error, (ImportError, ModuleNotFoundError)):
        return "Import Error"
    if type(error).__name__ in {"LexerError", "ParserError"} or isinstance(error, SyntaxError):
        return "Syntax Error"
    if "import" in str(error).casefold() or "module" in str(error).casefold():
        return "Import Error"
    if isinstance(error, OSError):
        return "Input Error"
    return "Runtime Error"


def find_solution(error_text: str, category: str | None = None) -> ErrorGuide:
    """Search the bundled offline guide index; never requires network access."""
    text = error_text.casefold()
    if category == "Syntax Error":
        return _GUIDES[0]
    if category == "Import Error" or "module" in text or "import" in text:
        return _GUIDES[2]
    if category == "Input Error":
        return _GUIDES[3]
    if category == "Keyboard Error":
        return _GUIDES[4]
    if category == "EOF Error":
        return _GUIDES[5]
    if category == "Backend Error":
        return _GUIDES[6]
    if "undefined name" in text or "not defined" in text:
        return _GUIDES[1]
    if category == "Runtime Error":
        return _GUIDES[1]
    if category == "Backend Error":
        return _GUIDES[6]
    return _GUIDES[0]


def format_diagnostic(error: BaseException, *, filename: str = "<input>",
                      line: int | None = None, column: int | None = None) -> str:
    """Render a concise error report with an offline fix and an external reference."""
    category = classify_exception(error)
    guide = find_solution(str(error), category)
    if line is None:
        match = re.search(r"\bat (\d+):(\d+)\b", str(error))
        if match:
            line, column = int(match.group(1)), int(match.group(2))
    location = filename
    if line is not None:
        location += f":{line}"
        if column is not None:
            location += f":{column}"
    return "\n".join((
        f"[{category}] {guide.code}",
        f"File: {location}",
        f"Error: {error}",
        f"Possible cause: {guide.cause}",
        f"Suggested fix: {guide.fix}",
        f"Reference: {guide.reference_url}",
        f"Search: {web_search_url(guide.code + ' ' + guide.title)}",
    ))


def web_search_url(error_text: str) -> str:
    """Return a URL that can be opened later on a connected phone or computer."""
    query = quote_plus("WWScript " + error_text)
    return "https://www.google.com/search?q=" + query


def find_guide_by_code(code: str) -> ErrorGuide | None:
    """Look up a diagnostic by its stable WWScript code."""
    normalized = code.strip().upper()
    return next((guide for guide in _GUIDES if guide.code == normalized), None)


def format_guide(guide: ErrorGuide) -> str:
    """Render a local help entry suitable for the wws explain command."""
    return "\n".join((
        f"{guide.category} [{guide.code}]: {guide.title}",
        f"Possible cause: {guide.cause}",
        f"Suggested fix: {guide.fix}",
        f"Reference: {guide.reference_url}",
    ))
