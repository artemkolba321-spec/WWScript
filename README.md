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

WWPode provides the `wwp` project and package-management command.

After installing the project in editable mode, create a project with:

```bash
wwp init my-project
```

Preview the files that would be created without changing the filesystem:

```bash
wwp init my-project --dry-run
```

The initial project contains `project.toml`, `main.wws`, `README.md`, and `.gitignore`.
Package installation and dependency management commands will be added in later stages.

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

## Module syntax

Named module declarations are parsed with `mod`:

```wws
mod math {
    fn round(number) {
        number
    }
}
```

This stage adds the module declaration to the syntax tree. Module loading, symbol scopes, and execution are not implemented yet.

## Status

The lexer, initial recursive-descent parser, tree-walking runtime, and first CLI are implemented. The runtime currently supports variables/constants, expressions, functions, classes and instances, if/elif/else, object and collection literals, callbacks, Array construction, basic std.io/std.math access, and simple string interpolation. Full module loading, async/await, for/case/match, return statements, complete type checking, and memory/reference management are not implemented yet.
