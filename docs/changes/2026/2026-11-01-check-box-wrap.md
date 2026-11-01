# Check inbox box: text wrap and spacing
- Date: 2026-11-01
- Type: fix
- Related: assets/css/app.css, templates/inbox/_check_panel.html

## Problem
On the Streaks page the "Checking your inbox..." box was a shrink-wrapped centered grid item with no gap, so the status text wrapped tightly and touched the button.

## Approach
`#inbox-check` is a centered grid with a 12 px gap; its status line is centered, inline (spinner beside the text) and balanced (`text-wrap: balance`). CSS only.

## Verification
- Rendered the panel in Chromium at 1000 px and 360 px wide and looked at the screenshots: spinner inline, break after "inbox...", spacing above the button.
- Not verified: the live Streaks page with a real check running.
