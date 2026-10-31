# Docs Index

Read this first, then open only the files relevant to the task. Directory layout and conventions: [rules/documentation-system.md](rules/documentation-system.md).

## Operating rules (`rules/`)

- [rules/standards.md](rules/standards.md): standards table; linter and convention rules.
- [rules/security-optimization-architecture.md](rules/security-optimization-architecture.md): security, optimization and architecture rules.
- [rules/workflow.md](rules/workflow.md): Understand, Plan, Simulate, Stress test, Implement, Verify, Document.
- [rules/simplicity.md](rules/simplicity.md): YAGNI, dependency and abstraction limits.
- [rules/documentation-system.md](rules/documentation-system.md), [rules/doc-templates.md](rules/doc-templates.md): docs layout and templates.
- [rules/testing.md](rules/testing.md), [rules/git.md](rules/git.md), [rules/communication-honesty.md](rules/communication-honesty.md), [rules/definition-of-done.md](rules/definition-of-done.md), [rules/subagents.md](rules/subagents.md).

These rules were carried over from the Computer Science A project, with its agent-communication branch left out (this repo has none).

## Architecture (`architecture/`)

- [architecture/overview.md](architecture/overview.md): what the app does, stack, apps, layout, the one daily flow.
- [architecture/components/inbox.md](architecture/components/inbox.md): the TikTok connection (paste cookie or saved session), Test connection, the browser connector, inbox checks, streak detection.
- [architecture/components/streaks.md](architecture/components/streaks.md): Send now, the schedule (off by default), the daily send rules, the optional `streak_run` worker.
- [architecture/components/deployment.md](architecture/components/deployment.md): Render (free web service, optional worker), env vars, connecting TikTok on a server.

## Decisions (`decisions/`)

- [decisions/ADR-0001-tiktok-via-browser.md](decisions/ADR-0001-tiktok-via-browser.md): TikTok has no inbox API, so a signed-in headless browser does the work.
- [decisions/ADR-0002-worker-on-render.md](decisions/ADR-0002-worker-on-render.md): a separate always-on worker sends at the set time (partly superseded by ADR-0003).
- [decisions/ADR-0004-paste-cookie-connect.md](decisions/ADR-0004-paste-cookie-connect.md): connect TikTok by pasting the login cookie on the Settings page; OAuth and a remote browser rejected.
- [decisions/ADR-0003-send-now-free-hosting.md](decisions/ADR-0003-send-now-free-hosting.md): Send now on the free web service; the schedule waits for a worker.

## Security, testing

- [security/threat-model.md](security/threat-model.md): assets, threats, mitigations, accepted risks.
- [testing/strategy.md](testing/strategy.md): what is tested and what cannot be without a real account.
- [backlog.md](backlog.md): deferred items, each with a trigger.

## Changes (`changes/`)

- [changes/2026/2026-10-31-connect-from-settings.md](changes/2026/2026-10-31-connect-from-settings.md): Settings page with a guided paste-cookie connect and Test connection.
- [changes/2026/2026-10-31-send-now.md](changes/2026/2026-10-31-send-now.md): Send now button, schedule behind Coming soon, free Render deploy.
- [changes/2026/2026-10-30-initial-build.md](changes/2026/2026-10-30-initial-build.md): first build, copied from the Computer Science A project.
