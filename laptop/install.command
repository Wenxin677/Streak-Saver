#!/bin/bash
# Double-click on a Mac, once. Sets everything up: the laptop packages, starting
# the helper at every login, the screenshots the bot needs, and opens the
# Settings page so its Connect button works. Run it again any time to repair.
cd "$(dirname "$0")/.." || exit 1
if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed. See https://docs.astral.sh/uv/ and try again."
  read -r -p "Press Enter to close. " _
  exit 1
fi
uv run --group laptop python laptop/helper.py install
read -r -p "Press Enter to close. " _
