#!/usr/bin/env bash
# Remove the petros-makris-vscode extension from VS Code.
#
# Note: this does not clean up any markdown.styles entries the extension
# may have added to your VS Code user settings. Edit settings.json if
# you want to remove them.

set -euo pipefail

if ! command -v code >/dev/null 2>&1; then
  echo "Error: 'code' CLI not in PATH." >&2
  exit 1
fi

# Read whole first: a grep that stops at its match kills `code` on its next line, and pipefail
# would read that as "not installed".
EXTENSIONS=$(code --list-extensions 2>/dev/null || true)
if grep -q '^petros-makris\.petros-makris-vscode$' <<<"$EXTENSIONS"; then
  code --uninstall-extension petros-makris.petros-makris-vscode >/dev/null
  echo "  removed petros-makris.petros-makris-vscode"
else
  echo "  not installed; nothing to do"
fi
