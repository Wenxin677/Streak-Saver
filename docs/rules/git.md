# Git Practices

- Conventional Commits: `type(scope): imperative summary` (≤ 72 chars).
- One logical change per commit.
- Never commit secrets, `.env` files, build artifacts, or large binaries.
- Never force-push to shared branches, rewrite published history, or run destructive commands (`rm -rf`, `DROP`, `reset --hard`) without explicit confirmation.
- Before every commit, scan the diff and message for AI attribution (root rules file, "Zero AI attribution").

For the `communication` branch rules, see [agent-communication.md](agent-communication.md).
