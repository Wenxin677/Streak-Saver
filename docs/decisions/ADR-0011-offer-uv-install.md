# ADR-0011: The installer offers to install uv, after a yes
- Status: accepted
- Date: 2026-11-05
- Amends: [ADR-0006](ADR-0006-installer-autostart-pairing.md), [ADR-0007](ADR-0007-downloadable-installer.md)

## Context
ADR-0006 and ADR-0007 rejected installing `uv` for the owner because that runs downloaded code unasked, and left "`uv` must already be installed" as a known downside. It is the step non-technical owners stall on. The owner has now asked for it to be automatic.

## Decision
- When `uv` is not found, the Mac and Windows installers say what is missing, print the exact command they would run, and ask `Install uv now? [y/N]`. Only `y` runs it; anything else stops with the link to uv's page.
- The commands are uv's own published installers: `curl -LsSf https://astral.sh/uv/install.sh | sh` (Mac) and `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"` (Windows), constants in `inbox/laptop_install.py`. After it runs the installer looks for `uv` again (Mac: `~/.local/bin`; Windows: `%USERPROFILE%\.local\bin` put on `PATH`) and stops with a clear message if it is still not found.
- No new dependency in this repository and nothing runs without the answer.

## Alternatives considered
- Install silently: rejected, that is the "unasked" case ADR-0006 refused.
- Bundle Python and the packages (a packaged app): no `uv` step at all, but a build pipeline, signing and a new tool. Left for later.
- Pin a version or checksum of the uv installer: the installer is fetched live from astral.sh, so what runs is whatever Astral serves. Accepted for now; see below.

## Consequences
- Good: a laptop with nothing installed can go from the Settings page to a working helper with one file and one `y`.
- Bad: the owner trusts astral.sh at install time (T18-style supply risk, not pinned); a network that blocks astral.sh falls back to the old manual message.
- Bad: not run on a real Mac or Windows PC yet; Windows `PATH` pick-up in the same window is assumed from uv's documented install location.
