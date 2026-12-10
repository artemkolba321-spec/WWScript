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
- `Backend Error`: an internal WWScript interpreter component failed. This is uncommon and normally indicates a defect or incompatible change in the interpreter itself, not an error in the user's WWScript program.

Backend errors remain part of the diagnostic system, but are primarily useful to WWScript developers and maintainers. Ordinary language users should rarely encounter them.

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

## Backend errors

A `Backend Error` means an internal part of the WWScript interpreter failed while starting
or executing a program. It is distinct from a `Runtime Error`, which describes a failure
caused by the program being interpreted.

This category is expected to be rare. If it occurs, preserve the complete traceback and
diagnostic code, note the WWScript version, and report a minimal reproduction to the
interpreter maintainers. The message should not imply that the user's source code is
necessarily at fault.

Reference: [WWScript backend diagnostics](#backend-errors).
