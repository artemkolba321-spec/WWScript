# WWScript for Visual Studio Code

Initial language support for WWScript source files.

## Features

- Recognizes `.wws` files as WWScript.
- Syntax highlighting for the current keyword list.
- Highlighting for comments, strings, numbers, function calls, operators, and delimiters.
- Bracket matching and automatic closing pairs.

## Install locally

1. Open this `vscode-extension` directory in Visual Studio Code.
2. Press `F5` to launch an Extension Development Host.
3. Open a `.wws` file in the new window.

You can also package the extension with the VS Code Extension Manager (`vsce`) after installing it:

```sh
npm install --global @vscode/vsce
vsce package
```

Then install the generated `.vsix` file from the Extensions view using **Install from VSIX...**.

## Current language keywords

```text
import class fn const let mod for case match new if elif else Array async await
```

This first version provides editor grammar support only. Runtime diagnostics, completion, formatting, and debugger integration are not implemented yet.
