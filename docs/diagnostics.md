# WWScript diagnostic knowledge base

This document is the project reference for errors reported by the WWScript lexer,
parser, runtime, module loader, and command-line tools. It explains what each
diagnostic category means, how to investigate it, and what information to include
when reporting a defect.

WWScript also bundles a small offline guide index in `src/diagnostics.py`.
The `wws explain <CODE>` command reads that local index; it does not need an
internet connection.

## How to read a diagnostic

A formatted diagnostic has this structure:

```text
[Category] WWS-XXX-001
File: path/to/file.wws:LINE:COLUMN
Error: specific message from the interpreter
Possible cause: short explanation
Suggested fix: first troubleshooting step
Reference: documentation URL
Search: optional web search URL
```

- **Category** identifies the subsystem or kind of failure.
- **Code** is a stable identifier for the bundled help entry. Use it when
  searching documentation or reporting an issue.
- **File / line / column** identify the source location when the interpreter
  can determine it. A missing location does not necessarily mean the error
  happened outside the source program.
- **Error** is the concrete message. Prefer this message over guessing from
  the category alone.
- **Possible cause** and **Suggested fix** are general guidance, not a
  guaranteed diagnosis.
- **Reference** is printed even when offline. Open it later on a connected
  device if needed.

## Diagnostic code catalogue

The current offline knowledge index contains these general-purpose entries:

| Code | Category | Meaning |
|---|---|---|
| `WWS-SYN-001` | Syntax Error | The source tokens do not match the grammar supported by the parser. |
| `WWS-RUN-001` | Runtime Error | An operation failed while the interpreter was executing the program. |
| `WWS-IMP-001` | Import Error | A requested module could not be found or loaded. |
| `WWS-INP-001` | Input Error | An input or operating-system I/O operation failed. |
| `WWS-KEY-001` | Keyboard Error | Execution was interrupted by a keyboard interrupt. |
| `WWS-EOF-001` | EOF Error | The program attempted to read input after the input stream ended. |
| `WWS-BACK-001` | Backend Error | An unexpected internal interpreter failure occurred. |

These codes are broad help entries, not yet a unique code for every individual
error message. The concrete `Error:` text is essential when diagnosing a problem.
Do not invent a new code for an issue unless the diagnostic catalogue and
`src/diagnostics.py` are updated together.

## Categories and how to fix them

### Syntax Error — `WWS-SYN-001`

**What it means:** the lexer or parser could not interpret the source according
to the currently implemented WWScript grammar.

**Typical causes:**
- an unexpected character or an unterminated quoted string;
- a missing or extra `}`, `)`, or `]`;
- a missing expression, argument, or required identifier;
- a token placed where the grammar expects another construct;
- syntax that is planned or documented but not implemented in the current parser.

**How to investigate:**
1. Start with the first reported line and column; later errors may be consequences
   of the first malformed construct.
2. Check the statement immediately before the reported position as well as the
   reported line.
3. Match opening and closing delimiters and check commas and expression operators.
4. Reduce the code to the smallest statement that still produces the error.
5. Check the current language documentation and tests before assuming a feature
   is supported.

### Runtime Error — `WWS-RUN-001`

**What it means:** parsing succeeded, but evaluating a value, calling a function,
accessing an object, or performing an operation failed.

**Typical causes include:**
- using an undefined name or referencing a name outside its scope;
- declaring the same name twice in one scope;
- assigning to a constant;
- passing the wrong number of arguments;
- using an unsupported operation or unsupported runtime feature;
- accessing a missing class member or violating private-member access;
- assigning a value incompatible with a supported primitive field type.

**How to investigate:**
1. Read the full error message and identify the failing name, operation, or call.
2. Check declarations, spelling, scope, and whether the value can be `null`.
3. Check function and method argument counts.
4. For class fields, compare the assigned value with the declared type.
5. Trace the call path from the failing function back to its caller.
6. Make a minimal reproduction and add a regression test when fixing an interpreter bug.

### Import Error — `WWS-IMP-001`

**What it means:** the requested module could not be resolved or loaded.

**How to investigate:**
1. Check the exact spelling and dotted path in the `import` statement.
2. Confirm that the built-in or standard module exists in this WWScript version.
3. For project modules, check the file and module search location.
4. For WWPode packages, run `wwp list` and `wwp install` as appropriate.
5. Check the package's `project.toml`, configured entry file, and exported module name.
6. If the module exists but loading fails, preserve the complete error; the underlying
   cause may be a syntax or runtime error inside the imported file.

### Input Error — `WWS-INP-001`

**What it means:** an input or operating-system I/O operation failed. The category
currently includes operating-system errors classified by the diagnostic layer.

**How to investigate:**
1. Check the file or input source path and permissions.
2. Confirm that the file exists and is readable or writable as required.
3. Check whether another process has locked or removed the resource.
4. Validate user input before converting it or using it in an operation.
5. Keep the operating-system error text; it often identifies the actual cause.

### Keyboard Error — `WWS-KEY-001`

**What it means:** the process received a keyboard interruption, commonly when
the user interrupts a running command.

**How to investigate:** if the interruption was intentional, no code fix is
needed. Otherwise check the terminal, keyboard, remote session, or process
supervisor for an unintended interrupt.

### EOF Error — `WWS-EOF-001`

**What it means:** an input read was attempted after the input stream had ended.

**How to investigate:**
1. If input is redirected from a file or pipe, confirm that it contains all
   expected lines or values.
2. If the program is interactive, confirm that the user supplied the expected input.
3. Handle the possibility that input ends earlier than expected.
4. Reduce repeated reads to identify which read consumes the final input.

### Backend Error — `WWS-BACK-001`

**What it means:** an unexpected Python-side failure occurred inside the WWScript
interpreter. This is different from a Runtime Error raised because of a problem
in the interpreted program.

**What to do:**
1. Save the complete traceback and diagnostic output.
2. Record the WWScript version (`wws --version`) and Python version.
3. Include the smallest WWScript program that reproduces the failure.
4. Record the command used and relevant operating system details.
5. Report it to the maintainers as a probable interpreter defect.

Do not “fix” a Backend Error by changing unrelated user code unless a minimal
reproduction demonstrates that the source triggers a documented unsupported case.

## Finding help offline

Run:

```sh
wws explain WWS-SYN-001
wws explain WWS-RUN-001
```

Replace the example code with the code printed by the diagnostic. The command
looks up the bundled knowledge index. If a code is unknown to the local index,
check that the installed CLI is current and consult this document.

## Reporting a bug in WWScript

A useful bug report should include:

- the exact WWScript version from `wws --version`;
- Python version and operating system;
- the exact command used;
- the complete diagnostic, including code, file location, and traceback if present;
- a minimal `.wws` example that reproduces the issue;
- expected behavior and actual behavior;
- whether the issue also occurs on the latest stable release.

Remove passwords, access tokens, private source, and other secrets before sharing
logs or examples. Do not upload a whole project when a small reproduction is enough.

## Maintainer workflow for fixing a bug

1. Reproduce the report with the smallest possible WWScript source.
2. Identify the responsible layer:
   - `src/lexer.py`: tokenization and unexpected characters;
   - `src/parser.py`: grammar and syntax-tree construction;
   - `src/ast.py`: syntax-tree node definitions;
   - `src/runtime.py`: evaluation, scopes, functions, classes, and built-ins;
   - `src/diagnostics.py`: exception classification and offline help text;
   - `src/cli.py` / `src/wwp_cli.py`: command-line behavior.
3. Add a focused regression test in `tests/` before or alongside the fix.
4. Run the complete test suite:

   ```sh
   python -m unittest discover -s tests -v
   ```

5. Check that the change does not silently rename existing keywords or alter
   established WWScript syntax.
6. If the public diagnostic behavior changes, update this document and
   `src/diagnostics.py` together.
7. Confirm the GitHub Actions test workflow succeeds before publishing a release.

## Diagnostic implementation notes

The offline guide definitions live in `src/diagnostics.py` in the
`_GUIDES` collection. Each entry supplies a code, category, title, likely
cause, suggested fix, and reference URL. `classify_exception()` maps host
exceptions to public categories; `find_solution()` selects a general guide;
`format_diagnostic()` formats the report; and `find_guide_by_code()`
supports the `wws explain` lookup.

Keep these implementation details synchronized:
- code and category in `src/diagnostics.py`;
- the matching section and code in this document;
- tests covering classification, formatting, and code lookup;
- the documentation URL fragment embedded in each guide.

The bundled guidance must remain offline-first. Diagnostic reporting must not
send source code, environment variables, credentials, or file contents to
external services.
