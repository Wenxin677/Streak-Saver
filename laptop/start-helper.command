#!/bin/bash
# Double-click on a Mac to start the laptop helper. Leave the window open.
# The first time it asks for your site address, then remembers it.
cd "$(dirname "$0")/.." || exit 1
if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not installed. See https://docs.astral.sh/uv/ and try again."
  read -r -p "Press Enter to close. " _
  exit 1
fi
uv run --group laptop python laptop/helper.py
read -r -p "The helper has stopped. Press Enter to close. " _
