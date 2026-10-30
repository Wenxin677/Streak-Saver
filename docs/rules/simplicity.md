# Simplicity Rules

- Solve the stated problem, not hypothetical future ones (YAGNI).
- No new dependency, abstraction layer, or design pattern unless it removes more complexity than it adds.
- Prefer standard library over third-party; boring, proven tech over novel.
- Functions should be readable without scrolling. Deep nesting is a signal to refactor.
- If a solution needs a long explanation, look for a simpler one first.
- Don't refactor unrelated code in the same change. Note it in `docs/backlog.md` instead.
