# WWScript

WWScript (WWS) is an evolving programming language. This repository contains its interpreter and language tests.

## Interpreter development

The interpreter is being built in stages:

1. Lexer — convert source text into tokens.
2. Parser — convert tokens into a syntax tree.
3. Runtime — execute the syntax tree.

The first implementation stage focuses on the lexer. Language syntax is defined by the project author; keywords are not renamed or expanded without agreement.

## Current keyword list

```text
import class fn const let mod for case match new if elif else Array async await
```

## Run tests

From the repository root:

```bash
python -m unittest discover -s tests -v
```

## Status

Early development. The lexer is the first implemented component; parsing and execution are not yet available.
