# CLAUDE.md

Operating rules for this repository. These rules override default behavior. Detailed rules live in `docs/`; read `docs/INDEX.md` first, then open only the file(s) relevant to the task.

## Prime Directives (in priority order)

1. **Correct and secure** over fast.
2. **Simple** over clever.
3. **Verified** over assumed.
4. **Documented** over remembered.
5. **Zero AI attribution**, ever (below).

If two rules conflict, the higher one wins. If still unclear, stop and ask.

## Always-on rules

- **Zero AI attribution.** No reference to Claude, Anthropic, or AI assistance anywhere in the repository or its history: commit messages (no `Co-Authored-By`, no "Generated with" tags), PR/MR text, code comments, docs, changelogs, branch names, tags, release notes. All work is authored as the repository owner. Scan every diff and commit message before committing.
- **Commit identity.** Always commit under the owner's name, Cyzie (`Cyzie <huangwenxin2323@gmail.com>`, the identity in the existing history). Pass it per commit with `git -c user.name="Cyzie" -c user.email="huangwenxin2323@gmail.com" commit`. Do not ask each time.
- Never hardcode or print secrets. A saved TikTok session is a secret: never commit it, log it, or show it.
- Never delete or weaken a failing test to make a build pass.
- Never force-push, rewrite published history, or run destructive commands without explicit confirmation.
- Ask before: adding dependencies, changing public APIs, modifying CI/CD, altering database schemas, or deleting files.
- Never claim something works without having run it. Report what was skipped or couldn't be verified.
- Clarification first: ask before coding, building or editing, and wait for approval before substantial changes.
- Do only what was asked. Report other problems instead of fixing them.
- Non-trivial change: plan before code. Trivial change: one sentence is enough.
- Delegation: heavy models research, design, and verify; light models implement the plan. Builders escalate instead of guessing. Read the subagents file before delegating.

## Where to find the rest

Read the matching file before starting that kind of work.

| When you are... | Read |
|---|---|
| Starting any task, reporting a result, or learning a new preference | [docs/rules/working-with-owner.md](docs/rules/working-with-owner.md) |
| Choosing a standard, linter, or convention | [docs/rules/standards.md](docs/rules/standards.md) |
| Writing code touching input, auth, secrets, crypto, dependencies, performance, or structure | [docs/rules/security-optimization-architecture.md](docs/rules/security-optimization-architecture.md) |
| Starting any non-trivial task | [docs/rules/workflow.md](docs/rules/workflow.md) |
| Tempted to add an abstraction, dependency, or refactor | [docs/rules/simplicity.md](docs/rules/simplicity.md) |
| Writing or updating anything under `docs/` | [docs/rules/documentation-system.md](docs/rules/documentation-system.md), templates in [docs/rules/doc-templates.md](docs/rules/doc-templates.md) |
| Writing tests or fixing a bug | [docs/rules/testing.md](docs/rules/testing.md) |
| Committing, branching, or pushing | [docs/rules/git.md](docs/rules/git.md) |
| Unsure about uncertainty, insecure requests, or what needs asking first | [docs/rules/communication-honesty.md](docs/rules/communication-honesty.md) |
| About to declare a task done | [docs/rules/definition-of-done.md](docs/rules/definition-of-done.md) |
| Delegating to subagents | [docs/rules/subagents.md](docs/rules/subagents.md) |
