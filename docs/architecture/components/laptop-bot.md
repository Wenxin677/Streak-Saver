# Laptop bot (pyautogui)

- Status: experimental, not yet run on a real screen
- Last updated: 2026-11-02

## What it is
`laptop/streak_bot.py` runs on the owner's laptop, outside the server. It opens TikTok's Messages page in the default browser (already signed in), finds chats with a streak flame by matching a picture on the screen, and clicks the chat, the sticker button and the sticker. It does not touch the Django app or its database.

## Why
The server's headless browser may be refused by TikTok (datacenter address, headless browser). A real browser on the owner's own screen avoids that. Trade-off: it is slower and more fragile than Playwright, and takes over the mouse while it runs.

## Setup
1. Install the optional `laptop` group (pyautogui, opencv-python, Pillow; approved by the owner): `uv sync --group laptop`. Plain `uv sync`, the Dockerfile and CI do not install it.
2. Cut three small screenshots from your own screen into `laptop/images/`: `streak.png` (the flame beside a chat name), `sticker_button.png`, `sticker.png`. Cut them at the same browser zoom and screen scaling you run with.
3. Sign in to tiktok.com in your default browser.
4. `uv run --group laptop python laptop/streak_bot.py --dry-run` first (sends nothing), then without the flag.

## Safety
Push the mouse into a screen corner to stop it (pyautogui fail-safe). Once a day at most (ADR-0001). The pictures in `laptop/images/` may show contact names: do not commit them.

## Tests
`DEBUG=1 uv run python manage.py test laptop` drives the logic with a fake screen. The real screen, matching confidence and waits are unverified.
