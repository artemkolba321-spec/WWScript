# WWScript diagnostics

WWScript diagnostics are designed to work offline first. The interpreter ships with a small
local knowledge index, so common errors can show a likely cause and a suggested fix without
an internet connection.

Every diagnostic should show its category, source location when available, a human-readable
message, a likely cause, a suggested fix, and a reference URL. The URL is printed even when
the machine is offline; a developer can open or copy it later from a phone or another
internet-connected device.

The local guide is advisory. It must not claim certainty when the cause is unknown, and it
must never upload source code, environment variables, credentials, or file contents to a
search service. Online lookup is an optional later enhancement, not a requirement for error
reporting.

## Diagnostic categories

- `Warning`: non-fatal advisory; editor presentation uses a yellow underline.
- `Syntax Error`: source does not match the language grammar.
- `Runtime Error`: execution failed.
- `Import Error`: a module could not be resolved or loaded.
- `Input Error`: an input operation failed.
- `Keyboard Error`: execution was interrupted by a keyboard operation.
- `EOF Error`: input ended before the program had received what it expected.

Backend implementation failures are not part of the public language diagnostic catalogue.

## Syntax errors

Check the token and source position reported by the parser. Verify matching braces and
parentheses, separators, and expression structure.

Reference: [WWScript syntax diagnostics](#syntax-errors).

## Runtime errors

Check the variable or function named in the message, its declaration, and the scope in which
it is used. Inspect the call stack from the innermost failing call outward.

Reference: [WWScript runtime diagnostics](#runtime-errors).

## Import errors

Check the exact module path, whether the module exists, whether WWPode installed the package,
and whether its entry file is present.

Reference: [WWScript import diagnostics](#import-errors).

## Input errors

Check the source of input and validate values before using them.

Reference: [WWScript input diagnostics](#input-errors).

## Keyboard errors

Check whether the process was interrupted intentionally and whether the terminal or input
device is behaving correctly.

Reference: [WWScript keyboard diagnostics](#keyboard-errors).

## EOF errors

The input stream ended before the program received the expected data. Check redirected input,
interactive input, and code that reads until a value is available.

Reference: [WWScript EOF diagnostics](#eof-errors).

## Offline lookup and external links

The bundled index provides immediate guidance without a network connection. Each report also
prints a stable documentation URL. A future online lookup can add search results from external
documentation, but must remain optional and must not block local diagnostics.
