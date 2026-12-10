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
wwp update
wwp update my-library
wwp list
wwp remove my-library
```

Project metadata is stored in `project.toml`. Installed dependencies are placed in
`.wwp/packages/`, and `wwp.lock` records the resolved package sources and Git commits.
WWPode currently supports local directory and Git dependencies. A public package registry
and package search are not configured yet.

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
import class fn const let mod for case match new if elif else Array async await
```

## Run tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

## Modules

WWScript imports built-in, standard-library, and project modules:

```wws
import sqlite3
import std.ext.rexexp
import std.{io, math}
```

- `sqlite3` is a standalone built-in module and does not use the `std` namespace.
- `rexexp` is provided by the standard extension namespace as `std.ext.rexexp`.
- Project and WWPode packages can be imported by package name. Their entry file is
  `main.wws` by default, or the `entry` value in the package's `project.toml`.

SQLite connections support `execute`, `executemany`, `executescript`, `commit`,
`rollback`, `cursor`, and `close`. Query cursors support `fetchone`, `fetchall`,
`rowcount`, and `lastrowid`. Rows are exposed as objects with named fields.

The `rexexp` module provides `match`, `search`, `findall`, `replace`, and `split`.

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
expression modules, local source-module loading, CLI, and initial WWPode package
management are implemented. WWPode supports local and Git package dependencies,
a project manifest, installation, updates, removal, listing, and a lockfile.

The public package registry/search workflow, full async execution, `for`, `case`,
`match`, return statements, complete type checking, and memory/reference management
remain future work. The exact language keyword list remains:

```text
import class fn const let mod for case match new if elif else Array async await
```
