# WWScript

WWScript (WWS) is an evolving programming language. This repository contains its interpreter, command-line interface, and language tests.

## Install

Requires Python 3.10 or newer.

**Linux / macOS (curl):**

```sh
curl -fsSL https://raw.githubusercontent.com/artemkolba321-spec/WWScript/main/install.sh | sh
```

**Windows PowerShell (curl):**

```powershell
curl.exe -fsSL https://raw.githubusercontent.com/artemkolba321-spec/WWScript/main/install.ps1 | Out-String | Invoke-Expression
```

Both installers install the `wws` and `wwp` commands in a dedicated virtual environment. They do not modify the system Python installation. On Linux/macOS, the installer automatically adds its binary directory to common shell startup files (`.profile`, `.bash_profile`, `.bashrc`, `.zprofile`, and `.zshrc`). Open a new terminal after installation. On Windows, the installer adds its Scripts directory to your user PATH.

### Install the CLI for development

From the repository root:

```bash
python -m pip install -e .
```

This installs both commands in editable mode, so changes to the interpreter are immediately available.

## Use the CLI

Run a program:

```bash
wws run main.wws
```

Short form:

```bash
wws main.wws
```

Check syntax without executing the program:

```bash
wws check main.wws
```

Show the installed version:

```bash
wws --version
```

Upgrade the WWScript toolchain (both `wws` and `wwp` are shipped together):

```bash
wws upgrade
wwp upgrade
```

Choose another published toolchain release (interactive list, or pass a version such as `0.1.0` or `v0.1.0`):

```bash
wws downgrade
wws downgrade 0.1.0
wwp downgrade
wwp downgrade 0.1.0
```

These commands update the installed WWScript/WWPode command-line tools from assets attached to stable GitHub Releases in this repository. The `wws` and `wwp` commands are shipped in the same Python distribution, so upgrading either command updates both. Downgrade accepts version numbers with or without a leading `v`. These commands do not update project dependencies; `wwp update` remains the dependency-update command. Releases need an installable `.whl` or `.tar.gz` asset. If GitHub publishes a SHA-256 digest, the updater verifies it before installation.

The latest published release is **0.2.2**: [GitHub Releases](https://github.com/artemkolba321-spec/WWScript/releases).

Look up a diagnostic code without an internet connection:

```bash
wws explain WWS-SYN-001
```

WWScript diagnostics include a local explanation, a suggested fix, a documentation
URL, and a web-search URL that can be copied and opened later on a phone with internet.
The local explanation works offline; opening external links requires a connection.
The diagnostic catalogue also includes a rare `Backend Error` for failures inside the
WWScript interpreter itself; it is distinct from errors in user programs.


You can also run the CLI without installing it:

```bash
python -m src.cli run main.wws
```

## WWPode CLI

WWPode provides project scaffolding and dependency management through the `wwp` command.

Create a project:

```bash
wwp init my-project
```

Add a local package or a Git-hosted package:

```bash
wwp add my-library --path ../my-library
wwp add my-library --git https://github.com/example/my-library.git --ref main
```

Manage dependencies:

```bash
wwp install
wwp install org.example.my-package
wwp publish
wwp republish
wwp update
wwp update my-library
wwp list
wwp remove my-library
```

Project metadata is stored in `project.toml`. Installed dependencies are placed in
`.wwp/packages/`, and `wwp.lock` records the resolved package sources and Git commits.
WWPode supports local directory and Git dependencies, plus direct Registry installation by exact reverse-DNS Package ID. The command `wwp install org.example.my-package` downloads the latest version from the hosted Registry, validates the archive and manifest, installs it under `.wwp/packages/`, and records the Package ID and version in `wwp.lock`. The local package directory uses the final segment of the Package ID. For WWS imports, hyphens in that segment are converted to underscores: for example, `com.example.cool-lib` is stored in `.wwp/packages/cool-lib` and imported as `import cool_lib`. Registry lookup always uses the exact `project.id`. A package entry file can also export named `mod` declarations, which can be imported directly (for example, `import test` when the entry file declares `mod test { ... }`). To publish the current project, run:

```bash
wwp publish
```

The command uses the hosted WWPode Registry at `https://wwpode.onrender.com` by default.
You can override the Registry URL with `WWP_REGISTRY_URL` or pass `--registry` for one
command. It validates `project.toml` and the configured entry file, creates a `.wwp` ZIP
archive (excluding `.git`, `.wwp`, virtual environments, caches, and `node_modules`), and
uploads it to `POST /api/packages`. The Registry validates the package and makes a successful
publication immediately public. If you need to upload changed files without incrementing
`project.version`, run `wwp republish`; it replaces the archive for the same Package ID
and version. The Registry accepts this replacement only when that exact version already
exists. Ordinary `wwp publish` continues to reject duplicate ID/version pairs. For local
development, set `WWP_REGISTRY_URL` to your local server address. Author authentication
is not yet implemented.

## Visual Studio Code

An initial WWScript language extension is available in [`vscode-extension/`](vscode-extension/README.md). It provides `.wws` file recognition, syntax highlighting, bracket matching, and automatic closing pairs. See its README for local testing and packaging instructions.

## Interpreter development

The interpreter is being built in stages:

1. Lexer — convert source text into tokens.
2. Parser — convert tokens into a syntax tree.
3. Runtime — execute the syntax tree.
4. CLI — expose the interpreter through the `wws` command.

Language syntax is defined by the project author; keywords are not renamed or expanded without agreement.

## Current keyword list

```text
import class fn const let mod for case match new if elif else Array async await lambda legacy public private abstract
```

## Run tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

## Lambda functions and conditional expressions

Anonymous functions use the `lambda` keyword and `=>`. A single parameter may be written without parentheses; multiple parameters use parentheses. Expression bodies return their value automatically. A block body evaluates to its final expression:

```wws
square := lambda x => x * x
add := lambda (a, b) => a + b

calculate := lambda (x) => {
    result := x * 2
    result
}
```

Conditional expressions use the ternary `? :` operator. They can span multiple lines:

```wws
status := age >= 18
    ? "Adult"
    : "Minor"
```

Only the selected branch of a conditional expression is evaluated. Existing `fn` declarations and `=>` callback syntax remain supported.


## Object-oriented programming

WWScript classes support constructors, fields, methods, access control, inheritance,
method overriding, and abstract classes.

- Declare a constructor as `fn Init(...)` (capital `I`). Create instances with
  `new ClassName(...)`.
- Declare every field with `public` or `private` and an explicit type after
  `:`, such as `public name: ^str` or `private password: i8`. A field
  without an initializer starts as `null`. Assignments are checked against
  supported primitive field types at runtime.
- Use `this.field` to read or assign a field from an instance method. To replace a variable or field explicitly, use `std.result(target).replace(value)`; this replaces the stored value and may require additional memory.
- Inheritance uses `class Child legacy Parent`.
- Methods are public by default; prefix a method with `private` to restrict it to
  methods of the class that declares it. Private fields follow the same rule.
- A child class overrides an inherited method by declaring a method with the same name.
  Calls resolve to the most-derived implementation (dynamic dispatch).
- Abstract classes use `abstract class`; abstract methods use
  `abstract fn methodName(...)` without a body. A concrete subclass must implement
  every inherited abstract method before it can be instantiated.
- WWScript intentionally has no `protected`, `super`, or static class members.

Example:

```wws
class Animal {
    public name: ^str

    fn Init(name) {
        this.name = name
    }

    fn speak() {
        io.print(this.name)
    }
}

class Dog legacy Animal {
    fn speak() {
        io.print("Woof!")
    }
}

dog := new Dog("Buddy")
dog.speak()
```

Abstract class example:

```wws
abstract class Shape {
    abstract fn area()
}

class Square legacy Shape {
    public side: i8 = 4

    fn area() {
        this.side * this.side
    }
}
```

## Modules

WWScript imports built-in, standard-library, and project modules:

```wws
import sqlite3
import std.ext.rexexp
import std.ext.json
import std.fs
import std.net.http
import std.{io, math}
```

- `sqlite3` is a standalone built-in module and does not use the `std` namespace.
- `rexexp` is available as `std.ext.rexexp`.
- `json` is available as `std.ext.json`.
- Filesystem utilities are available as `std.fs`.
- HTTP requests are available as `std.net.http`.
- Project and WWPode packages can be imported by package name. Their entry file is
  `main.wws` by default, or the `entry` value in the package's `project.toml`.

SQLite connections support `execute`, `executemany`, `executescript`, `commit`,
`rollback`, `cursor`, and `close`. Query cursors support `fetchone`, `fetchall`,
`rowcount`, and `lastrowid`. Rows are exposed as objects with named fields.

The `rexexp` module provides `match`, `search`, `findall`, `replace`, and `split`.
The JSON module provides `parse` and `stringify`. The filesystem module provides
`readFile`, `writeFile`, `appendFile`, `exists`, `isFile`, `isDir`, `mkdir`,
`listDir`, `remove`, `copy`, `move`, and `join`. The HTTP module provides
`request`, `get`, `post`, `put`, `patch`, and `delete`; responses expose
`status`, `ok`, `headers`, and `body`.

WWC conventions and diagnostics are documented in [WWC.md](WWC.md). String
concatenation where a value is inserted into text triggers a non-fatal `WWC.001`
warning; use reference interpolation such as `^(userName)` instead.

Named module declarations use `mod`:

```wws
mod math {
    fn round(number) {
        number
    }
}
```

## WWC

The WWC code-writing conventions are documented in [WWC.md](WWC.md). WWC is a
language style and coding-rules document, not a command-line executable.

## Status

The lexer, parser, tree-walking runtime, standard modules, native SQLite and regular
expression modules, local source-module loading, CLI, function and method return
statements, and initial WWPode package management are implemented. WWPode supports
local and Git package dependencies, a project manifest, installation, updates,
removal, listing, and a lockfile.

Registry publishing through `wwp publish`, replacing an existing publication through
`wwp republish`, and direct Registry installation by Package ID through
`wwp install <package-id>` are implemented. Full async execution, `for`, `case`,
`match`, complete type checking, and memory/reference management remain future work.
The current keyword list includes:

```text
import class fn const let mod for case match new if elif else Array async await lambda legacy public private abstract return
```

`this` is also available inside instance methods to access the current object.
