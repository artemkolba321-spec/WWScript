"""WWScript lexer.

This module only tokenizes source code. It deliberately does not decide the
meaning of language constructs; that belongs to the parser and runtime.
"""

from dataclasses import dataclass


KEYWORDS = {
    "import", "class", "fn", "const", "let", "mod", "for", "case",
    "match", "new", "if", "elif", "else", "Array", "async", "await",
    "lambda", "legacy", "public", "private", "abstract", "return",
}

# Longest operators must be checked before their shorter prefixes.
OPERATORS = (
    "=>", "==", "!=", "<=", ">=", ":=", "&&", "||",
    "+", "-", "*", "/", "%", "<", ">", "=", "!", "^",
)

PUNCTUATION = set("{}()[],.:?")

@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int

    def __repr__(self):
        return f"Token({self.kind!r}, {self.value!r}, {self.line}, {self.column})"


class LexerError(Exception):
    """Raised when source text contains an unknown or unterminated token."""


class Lexer:
    def __init__(self, source: str):
        self.source = source
        self.position = 0
        self.line = 1
        self.column = 1
        self.tokens = []

    def _peek(self, offset=0):
        index = self.position + offset
        return self.source[index] if index < len(self.source) else ""

    def _advance(self):
        char = self._peek()
        if char:
            self.position += 1
            if char == "\n":
                self.line += 1
                self.column = 1
            else:
                self.column += 1
        return char

    def _emit(self, kind, value, line=None, column=None):
        self.tokens.append(Token(
            kind, value,
            self.line if line is None else line,
            self.column if column is None else column,
        ))

    def _read_string(self):
        quote = self._advance()
        start_line, start_column = self.line, self.column - 1
        chars = []
        while self._peek() and self._peek() != quote:
            char = self._advance()
            if char == "\\":
                escaped = self._peek()
                if not escaped:
                    break
                self._advance()
                escapes = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
                chars.append(escapes.get(escaped, escaped))
            else:
                chars.append(char)
        if self._peek() != quote:
            raise LexerError(f"Unterminated string at {start_line}:{start_column}")
        self._advance()
        self._emit("STRING", "".join(chars), start_line, start_column)

    def tokenize(self):
        while self._peek():
            char = self._peek()

            if char.isspace():
                self._advance()
                continue

            if char == "/" and self._peek(1) == "/":
                while self._peek() and self._peek() != "\n":
                    self._advance()
                continue

            if char in ("'", '"'):
                self._read_string()
                continue

            if char.isdigit():
                start_line, start_column = self.line, self.column
                chars = []
                while self._peek().isdigit() or self._peek() == "_":
                    chars.append(self._advance())
                # A decimal point is part of a number only when followed by a digit.
                if self._peek() == "." and self._peek(1).isdigit():
                    chars.append(self._advance())
                    while self._peek().isdigit() or self._peek() == "_":
                        chars.append(self._advance())
                self._emit("NUMBER", "".join(chars), start_line, start_column)
                continue

            if char.isalpha() or char == "_":
                start_line, start_column = self.line, self.column
                chars = []
                while self._peek().isalnum() or self._peek() == "_":
                    chars.append(self._advance())
                value = "".join(chars)
                self._emit("KEYWORD" if value in KEYWORDS else "IDENTIFIER",
                           value, start_line, start_column)
                continue

            operator = next((op for op in OPERATORS if self.source.startswith(op, self.position)), None)
            if operator is not None:
                start_line, start_column = self.line, self.column
                for _ in operator:
                    self._advance()
                self._emit("OPERATOR", operator, start_line, start_column)
                continue

            if char in PUNCTUATION:
                start_line, start_column = self.line, self.column
                self._advance()
                self._emit("PUNCTUATION", char, start_line, start_column)
                continue

            raise LexerError(f"Unexpected character {char!r} at {self.line}:{self.column}")

        self.tokens.append(Token("EOF", "", self.line, self.column))
        return self.tokens


def tokenize(source: str):
    """Convenience function returning the complete token list, including EOF."""
    return Lexer(source).tokenize()
