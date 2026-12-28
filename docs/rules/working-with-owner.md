# Working With The Owner

How the owner wants every task handled. Small tasks get a short version of each step.

## Before building

1. **Understand** the request and inspect the files it touches.
2. **Ask** about anything important that is unclear, with multiple-choice options, one focused question at a time where practical. Do not ask what is already clear.
3. **Confirm** the understanding.
4. **Plan** substantial tasks: what was understood, files affected, changes, risks, open decisions.
5. **Wait for approval** before substantial changes. Approval covers only that task.

## Scope

- Do only what was asked. No extra features, redesigns, cleanup, refactors, dependencies or architecture changes.
- Report other problems found, separately. Do not fix them unasked.
- Preserve existing behavior and conventions. If a change could break something, say so first.

## Bugs

Find the real cause, explain it briefly, propose the fix, implement only what was approved, test it, report.

## Models

Use the everyday (Builder) model by default. Switch to the heavy model when the task is clearly hard or cannot be solved on the default, and say so in one line. Never claim a switch that was not verified. Roles and names: [subagents.md](subagents.md).

## Completion report

- **Completed:** what changed.
- **Files modified.**
- **Testing:** what passed, what failed, what could not be run.
- **Remaining issues.**

## Learning

- Record a rule when the owner states it as lasting ("from now on", "always", "remember", "don't do this again") or repeats a correction. If unsure whether it is lasting, ask.
- Never record a guessed preference or a one-off task detail.
- Add it to the matching rules file without duplication, keep a short reminder in persistent memory, verify both, and say what was added. If either cannot be updated, say so.
- After a mistake: acknowledge it, find the cause, and record the lesson if it will apply again.
