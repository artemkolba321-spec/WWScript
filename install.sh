#!/bin/sh
set -eu

REPO_ARCHIVE="https://codeload.github.com/artemkolba321-spec/WWScript/tar.gz/refs/heads/main"
INSTALL_ROOT="${WWSCRIPT_HOME:-$HOME/.local/share/wwscript}"
BIN_DIR="${WWSCRIPT_BIN_DIR:-$HOME/.local/bin}"
VENV="$INSTALL_ROOT/venv"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT HUP INT TERM

find_python() {
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

add_to_path_startup() {
    # Quote the directory as a shell literal so spaces and special characters work.
    escaped_dir=$(printf '%s' "$BIN_DIR" | sed "s/'/'\\\\''/g")
    path_line="export PATH='$escaped_dir':\"\$PATH\""

    for startup_file in \
        "$HOME/.profile" \
        "$HOME/.bash_profile" \
        "$HOME/.bashrc" \
        "$HOME/.zprofile" \
        "$HOME/.zshrc"
    do
        touch "$startup_file"
        if ! grep -Fqx "$path_line" "$startup_file"; then
            printf '\n# WWScript CLI\n%s\n' "$path_line" >> "$startup_file"
        fi
    done
}

if ! PYTHON="$(find_python)"; then
    echo "WWScript requires Python 3.10 or newer. Install Python and run this installer again." >&2
    exit 1
fi

if ! command -v curl >/dev/null 2>&1 || ! command -v tar >/dev/null 2>&1; then
    echo "This installer requires curl and tar." >&2
    exit 1
fi

echo "Downloading WWScript..."
curl -fsSL "$REPO_ARCHIVE" | tar -xz -C "$TMP_DIR" --strip-components=1

mkdir -p "$INSTALL_ROOT" "$BIN_DIR"
if [ ! -x "$VENV/bin/python" ]; then
    "$PYTHON" -m venv "$VENV"
fi

echo "Installing WWScript and WWPode..."
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install --upgrade "$TMP_DIR"

ln -sf "$VENV/bin/wws" "$BIN_DIR/wws"
ln -sf "$VENV/bin/wwp" "$BIN_DIR/wwp"

add_to_path_startup

echo ""
echo "WWScript and WWPode were installed."
echo "Commands: wws, wwp"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        echo "Added $BIN_DIR to your shell startup files."
        echo "Open a new terminal (or run: . ~/.profile) to use wws and wwp."
        ;;
esac
