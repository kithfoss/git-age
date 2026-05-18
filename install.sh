#!/usr/bin/env bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
ln -sf "$SCRIPT_DIR/git_age.py" "$BIN_DIR/git-age"
chmod +x "$SCRIPT_DIR/git_age.py"
echo "git-age installed to $BIN_DIR/git-age"
echo "Make sure $BIN_DIR is in your PATH"
