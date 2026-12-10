# WWScript

WWScript (WWS) is an evolving programming language. This repository contains its interpreter and language tests.

## Interpreter development

The interpreter is being built in stages:

1. Lexer — convert source text into tokens.
2. Parser — convert tokens into a syntax tree.
3. Runtime — execute the syntax tree.

The lexer, an initial recursive-descent parser, and the first tree-walking runtime are implemented. Language syntax is defined by the project author; keywords are not renamed or expanded without agreement.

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

Early development. The lexer and a growing subset of the parser are implemented. Runtime execution and module loading are still pending.
