# ADR-0020: Never send a chat twice, even when the send cannot be confirmed
- Status: accepted
- Date: 2026-12-25

## Context
A send was confirmed only by the message count growing (`MESSAGE_ITEM`, unverified). Messages that did arrive were reported failed, then retried or followed by the fallback flame, so people got duplicates.

## Decision
After Enter with an empty box, or once the sticker may have been clicked, the chat counts as sent. No retry, no fallback. Text still in the box is still a failure.

## Alternatives considered
- Keep retrying until confirmed: duplicates, the reported bug.
- A third "unconfirmed" result: needs changes to the helper result, the site and the page.

## Consequences (good and bad)
- Good: no duplicate from an unconfirmed send.
- Bad: a send TikTok silently refused shows as sent; only a line in `helper.log` says it was not confirmed.
